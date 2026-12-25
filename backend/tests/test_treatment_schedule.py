from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models import TreatmentProcedure
from app.services import scheduling, treatment_schedule


pytestmark = pytest.mark.usefixtures("clinical")  # план створюється із запису `world.record`


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def rx(**changes):
    # 08:00 UTC = 10:00 за Києвом взимку
    return {
        "kind": "MEDICATION",
        "name": "Амоксицилін",
        "interval_hours": 12,
        "duration_days": 7,
        "first_dose_at": "2027-01-10T08:00:00Z",
    } | changes


def preview(client, world, *items):
    body = {"pet_id": world.pet.id, "prescriptions": list(items)}
    response = client.post("/api/treatment-plans/preview", json=body, headers=world.auth["vet"])
    assert response.status_code == 200, response.text
    return response.json()


def times(result):
    return [datetime.fromisoformat(p["scheduled_at"]) for p in result["procedures"]]


def create(client, world, *items):
    body = {
        "medical_record_id": world.record.id,
        "title": "Курс",
        "start_date": "2027-01-10",
        "prescriptions": list(items),
    }
    response = client.post("/api/treatment-plans", json=body, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    return response.json()


def procedures(client, world, role="vet", query=""):
    response = client.get(
        f"/api/treatment-procedures?limit=100{query}", headers=world.auth[role]
    )
    assert response.status_code == 200, response.text
    return response.json()["items"]


def test_series_count(client, world):
    result = preview(client, world, rx())
    assert len(result["procedures"]) == 14
    assert times(result)[:2] == [utc("2027-01-10T08:00"), utc("2027-01-10T20:00")]
    assert len(preview(client, world, rx(interval_hours=None))["procedures"]) == 1


def test_weekly_for_four_weeks(client, world):
    # форма: «1 тиждень» × «4 тижні» → 168 год і 28 днів
    result = preview(client, world, rx(interval_hours=168, duration_days=28))
    assert times(result) == [utc("2027-01-10T08:00") + timedelta(weeks=week) for week in range(4)]


@pytest.mark.parametrize("interval,days,count", [(10, 1, 2), (7, 2, 6), (48, 1, 1)])
def test_duration_not_divisible_by_interval(interval, days, count):
    assert len(treatment_schedule.series(utc("2027-01-10T08:00"), interval, days)) == count


def test_interval_without_duration_warns(client, world):
    result = preview(client, world, rx(duration_days=None))
    assert len(result["procedures"]) == 1 and "тривалість" in result["warnings"][0]


def test_too_long_course_is_rejected(client, world):
    body = {"pet_id": world.pet.id, "prescriptions": [rx(interval_hours=1, duration_days=3650)]}
    response = client.post("/api/treatment-plans/preview", json=body, headers=world.auth["vet"])
    assert response.status_code == 422


def test_crossing_midnight_and_night_shift(client, world):
    # 22:30 за Києвом — ще день, 00:30 і 06:59 — ніч, 07:00 — вже день
    result = preview(
        client, world, rx(first_dose_at="2027-01-10T20:30:00Z", interval_hours=2, duration_days=1)
    )
    assert times(result)[0] == utc("2027-01-10T20:30")
    assert times(result)[1] == utc("2027-01-11T05:00")
    assert result["procedures"][1]["rescheduled"] is True
    assert result["procedures"][0]["rescheduled"] is False
    for local, moved in [("20:59", False), ("21:00", True), ("04:59", True), ("05:00", False)]:
        assert bool(treatment_schedule.night_end_for(utc(f"2027-01-10T{local}"))) is moved
    # вечір переноситься на ранок наступної доби
    assert treatment_schedule.night_end_for(utc("2027-01-10T21:30")) == utc("2027-01-11T05:00")


def test_night_duplicates_are_merged(client, world):
    result = preview(
        client, world, rx(first_dose_at="2027-01-10T21:00:00Z", interval_hours=4, duration_days=1)
    )
    # 23:00 та 03:00 переносяться на 07:00, ще одна 07:00 — своя
    assert times(result).count(utc("2027-01-11T05:00")) == 1
    assert len(result["procedures"]) == len(set(times(result))) == 4
    assert result["procedures"][0]["rescheduled"] is True
    assert "дублікатів: 2" in result["warnings"][0]


def test_conflicts_are_reported_not_applied(client, world):
    once = rx(interval_hours=None)
    other = rx(name="Краплі", interval_hours=None, first_dose_at="2027-01-10T08:10:00Z")
    result = preview(client, world, once, other)
    assert times(result) == [utc("2027-01-10T08:00"), utc("2027-01-10T08:10")]
    [conflict] = result["conflicts"]
    assert conflict["gap_minutes"] == 10 and conflict["shift_minutes"] == 20
    assert datetime.fromisoformat(conflict["suggested_at"]) == utc("2027-01-10T08:30")
    far = other | {"first_dose_at": "2027-01-10T08:30:00Z"}
    assert preview(client, world, once, far)["conflicts"] == []
    # серія одного призначення сама з собою не конфліктує
    assert preview(client, world, rx(interval_hours=1, duration_days=1))["conflicts"] == []


def test_conflict_with_saved_plan_and_evening_suggestion(client, world):
    create(client, world, rx(interval_hours=None, first_dose_at="2027-01-10T20:40:00Z"))
    new = rx(name="Краплі", interval_hours=None, first_dose_at="2027-01-10T20:45:00Z")
    [conflict] = preview(client, world, new)["conflicts"]
    # пізніше вже ніч, тому пропонується раніший час
    assert datetime.fromisoformat(conflict["suggested_at"]) == utc("2027-01-10T20:10")
    assert conflict["move"]["name"] == "Краплі"
    assert len(procedures(client, world)) == 1  # preview нічого не зберігає


def set_weight(client, world, weight):
    response = client.patch(
        f"/api/pets/{world.pet.id}", json={"weight_kg": weight}, headers=world.auth["vet"]
    )
    assert response.status_code == 200


def test_dose_formula_and_rounding(client, world):
    set_weight(client, world, 4.8)
    item = preview(client, world, rx(dose_mg_per_kg=15))["procedures"][0]
    assert Decimal(item["dose_mg"]) == 72
    assert item["dose_formula"] == "4,8 кг × 15 мг/кг = 72 мг"
    set_weight(client, world, 3.5)
    item = preview(client, world, rx(dose_mg_per_kg=0.1))["procedures"][0]
    assert Decimal(item["dose_mg"]) == Decimal("0.35")  # менша за 1 мг — до 0,01
    assert item["dose_formula"] == "3,5 кг × 0,1 мг/кг = 0,35 мг"
    set_weight(client, world, 5.6)
    item = preview(client, world, rx(dose_mg_per_kg=0.05))["procedures"][0]
    assert item["dose_formula"] == "5,6 кг × 0,05 мг/кг = 0,28 мг"
    item = preview(client, world, rx(dose_mg_per_kg=0.205))["procedures"][0]
    assert item["dose_formula"] == "5,6 кг × 0,205 мг/кг = 1,1 мг"  # від 1 мг — до 0,1
    assert preview(client, world, rx())["procedures"][0]["dose_mg"] is None


def test_missing_weight(client, world):
    set_weight(client, world, None)
    result = preview(client, world, rx(dose_mg_per_kg=15))
    assert result["procedures"][0]["dose_mg"] is None
    assert result["procedures"][0]["dose_formula"] is None
    assert "вага" in result["warnings"][0]


def test_saved_schedule_and_day_filter(client, world):
    set_weight(client, world, 4.8)
    create(client, world, rx(dose_mg_per_kg=15, dosage="1 таблетка"))
    items = procedures(client, world, "owner")
    assert len(items) == 14
    assert items[0]["dose_formula"] == "4,8 кг × 15 мг/кг = 72 мг"
    assert items[0]["pet_id"] == world.pet.id and items[0]["dosage"] == "1 таблетка"
    assert len(procedures(client, world, "owner", "&date=2027-01-10")) == 2
    assert procedures(client, world, "other_owner") == []


def test_weight_change_recalculates_future_doses(client, world, monkeypatch):
    set_weight(client, world, 4.8)
    create(client, world, rx(dose_mg_per_kg=15), rx(name="Без норми", interval_hours=None))
    dosed = [row for row in procedures(client, world) if row["name"] == "Амоксицилін"]
    done, overdue = dosed[1]["id"], dosed[0]["id"]  # done — вечірня, відмічена раніше того ж дня
    monkeypatch.setattr(scheduling, "now", lambda: utc("2027-01-10T12:00"))
    client.patch(
        f"/api/treatment-procedures/{done}", json={"status": "DONE"}, headers=world.auth["owner"]
    )

    def doses():
        return {row["id"]: row for row in procedures(client, world)}

    set_weight(client, world, 6)
    after = doses()
    for kept in (done, overdue):
        assert after[kept]["dose_formula"] == "4,8 кг × 15 мг/кг = 72 мг"
    assert after[dosed[2]["id"]]["dose_formula"] == "6 кг × 15 мг/кг = 90 мг"
    assert [r["dose_mg"] for r in after.values() if r["name"] == "Без норми"] == [None]
    # вагу прибрали — майбутні без дози; повернули — доза знову є
    set_weight(client, world, None)
    assert doses()[dosed[2]["id"]]["dose_mg"] is None
    assert doses()[done]["dose_mg"] is not None
    set_weight(client, world, 4)
    assert Decimal(doses()[dosed[2]["id"]]["dose_mg"]) == 60


def test_change_keeps_history(client, world, db, monkeypatch):
    plan = create(client, world, rx())
    first, second, third = procedures(client, world)[:3]
    # «зараз» — після другої дози: вона прострочена, але не майбутня
    monkeypatch.setattr(scheduling, "now", lambda: utc("2027-01-11T00:00"))
    for row, status in ((first, "DONE"), (third, "SKIPPED")):
        response = client.patch(
            f"/api/treatment-procedures/{row['id']}",
            json={"status": status},
            headers=world.auth["owner"],
        )
        assert response.status_code == 200, response.text
    url = f"/api/treatment-plans/{plan['id']}/prescriptions/{plan['prescriptions'][0]['id']}"
    changed = client.patch(url, json={"interval_hours": 24}, headers=world.auth["vet"])
    assert changed.status_code == 200
    after = {row["id"]: row for row in procedures(client, world)}
    assert after[first["id"]]["status"] == "DONE"
    assert after[second["id"]]["status"] == "PLANNED"
    assert after[third["id"]]["status"] == "SKIPPED"
    future = [
        row for row in after.values() if row["id"] not in (first["id"], second["id"], third["id"])
    ]
    assert [
        datetime.fromisoformat(r["scheduled_at"]).astimezone(timezone.utc).hour for r in future
    ] == [8] * 5  # 11.01 08:00 уже пропущено
    assert client.delete(url, headers=world.auth["vet"]).status_code == 409
    plan_url = f"/api/treatment-plans/{plan['id']}"
    # адміністратор лише переглядає
    assert client.delete(plan_url, headers=world.auth["admin"]).status_code == 403


def test_notes_change_does_not_regenerate(client, world):
    plan = create(client, world, rx())
    before = [row["id"] for row in procedures(client, world)]
    url = f"/api/treatment-plans/{plan['id']}/prescriptions/{plan['prescriptions'][0]['id']}"
    client.patch(url, json={"notes": "Після їжі"}, headers=world.auth["vet"])
    assert [row["id"] for row in procedures(client, world)] == before


def test_mark_permissions(client, world, db, monkeypatch):
    create(client, world, rx(interval_hours=None))
    monkeypatch.setattr(scheduling, "now", lambda: utc("2027-01-10T09:00"))
    url = f"/api/treatment-procedures/{db.scalar(select(TreatmentProcedure.id))}"
    done = {"status": "DONE"}
    assert client.patch(url, json=done).status_code == 401
    assert client.patch(url, json=done, headers=world.auth["other_owner"]).status_code == 404
    # лікар, у якого тварина не пацієнт, процедури не бачить; адміністратор лише переглядає
    assert client.patch(url, json=done, headers=world.auth["other_vet"]).status_code == 404
    assert client.patch(url, json=done, headers=world.auth["admin"]).status_code == 403
    # препарат — «вдома»: лікар (навіть пацієнтський) відмічати не може, власник може
    assert client.patch(url, json=done, headers=world.auth["vet"]).status_code == 403
    response = client.patch(url, json=done, headers=world.auth["owner"])
    assert response.status_code == 200 and response.json()["completed_at"]
    owner = world.auth["owner"]
    at = "2026-11-30T10:00:00Z"
    response = client.patch(url, json={"status": "SKIPPED", "completed_at": at}, headers=owner)
    assert datetime.fromisoformat(response.json()["completed_at"]) == utc("2026-11-30T10:00")
    for bad in (
        {"status": "PLANNED", "completed_at": at},
        {"status": "DONE", "completed_at": "2027-05-01T00:00:00Z"},
        {"status": "DONE", "name": "X"},
    ):
        assert client.patch(url, json=bad, headers=owner).status_code == 422
    assert client.post("/api/treatment-plans/preview", json={}, headers=owner).status_code == 403


PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


def upload(client, world, content, role="owner", pet=None):
    return client.post(
        f"/api/pets/{(pet or world.pet).id}/photo",
        files={"file": ("../x.exe", content, "text/html")},
        headers=world.auth[role],
    )


def test_photo_upload(client, world):
    folder = get_settings().media_dir / "pets"
    for content, extension in (
        (PNG, "png"),
        (b"\xff\xd8\xff" + b"0" * 9, "jpg"),
        (b"RIFF0000WEBPxxxx", "webp"),
    ):
        response = upload(client, world, content)
        assert response.status_code == 200, response.text
        url = response.json()["photo_url"]
        assert url.startswith("/media/pets/") and url.endswith(extension)
        served = client.get(url)
        assert served.content == content
        assert served.headers["content-type"] == f"image/{'jpeg' if extension == 'jpg' else extension}"
    assert len(list(folder.iterdir())) == 1  # старі файли видалено


def test_photo_rejected(client, world):
    assert upload(client, world, b"<html>").status_code == 422
    assert upload(client, world, PNG + b"0" * (5 * 1024 * 1024)).status_code == 422
    assert upload(client, world, PNG, pet=world.other_pet).status_code == 404


def test_photo_remove(client, world):
    folder = get_settings().media_dir / "pets"
    before = set(folder.iterdir()) if folder.exists() else set()
    assert upload(client, world, PNG).status_code == 200
    assert len(set(folder.iterdir()) - before) == 1
    url = f"/api/pets/{world.pet.id}/photo"
    # чужа тварина й чужа роль не можуть прибрати фото
    assert client.delete(f"/api/pets/{world.other_pet.id}/photo", headers=world.auth["owner"]).status_code == 404
    response = client.delete(url, headers=world.auth["owner"])
    assert response.status_code == 200 and response.json()["photo_url"] is None
    assert set(folder.iterdir()) == before
    # повторне видалення без фото не помилка
    assert client.delete(url, headers=world.auth["owner"]).status_code == 200


def test_fixed_dose_is_stored_as_text_without_calculation(client, world):
    set_weight(client, world, 4.8)
    plan = create(client, world, rx(dosage="3 см пасти", duration_days=1))
    assert plan["prescriptions"][0]["dosage"] == "3 см пасти"
    assert plan["prescriptions"][0]["dose_mg_per_kg"] is None
    items = procedures(client, world, "owner")
    assert len(items) == 2
    assert all(i["dosage"] == "3 см пасти" and i["dose_mg"] is None and i["dose_formula"] is None for i in items)
