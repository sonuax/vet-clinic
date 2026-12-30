"""«План не потрібен»: автор запису знімає «потрібен план лікування» з «Потребують дій»."""

from datetime import datetime, timezone

import pytest

from app.services import scheduling

pytestmark = pytest.mark.usefixtures("clinical")  # `world.record` — запис лікаря `vet` про `world.pet`

LONG_AGO = datetime(2026, 11, 20, 10, 30, tzinfo=timezone.utc)  # строк редагування давно минув


@pytest.fixture
def record(world, db):
    world.record.needs_treatment_plan = True
    world.record.created_at = LONG_AGO
    db.commit()
    return world.record


def no_plan(client, world, record_id, role="vet"):
    return client.patch(f"/api/medical-records/{record_id}/no-plan", headers=world.auth[role])


def need_plan(client, world):
    items = client.get("/api/patients/attention/items", headers=world.auth["vet"]).json()["need_plan"]
    count = client.get("/api/patients/attention", headers=world.auth["vet"]).json()["patients_need_plan"]
    return [item["record_id"] for item in items], count


def test_author_marks_no_plan_and_it_leaves_attention(client, world, record):
    assert need_plan(client, world) == ([record.id], 1)
    response = no_plan(client, world, record.id)
    assert response.status_code == 200, response.text
    assert response.json()["needs_treatment_plan"] is False
    assert need_plan(client, world) == ([], 0)
    # повторно — уже нема чого знімати
    assert no_plan(client, world, record.id).status_code == 409


def test_works_after_edit_window(client, world, record):
    """Звичайне редагування поза строком — 422, а «План не потрібен» — працює."""
    assert scheduling.now() > LONG_AGO
    edit = client.patch(f"/api/medical-records/{record.id}", json={"notes": "пізно"}, headers=world.auth["vet"])
    assert edit.status_code == 422
    assert no_plan(client, world, record.id).status_code == 200


def test_other_vet_gets_404_and_others_are_forbidden(client, world, record):
    assert no_plan(client, world, record.id, role="other_vet").status_code == 404
    assert no_plan(client, world, 999_999).status_code == 404
    for role in ("owner", "admin"):
        assert no_plan(client, world, record.id, role=role).status_code == 403
    assert need_plan(client, world) == ([record.id], 1)


def test_record_with_plan_conflicts(client, world, record):
    body = {
        "medical_record_id": record.id,
        "title": "Курс",
        "start_date": "2027-01-10",
        "prescriptions": [
            {"kind": "MEDICATION", "name": "Паста", "interval_hours": 12, "duration_days": 1, "first_dose_at": "2027-01-10T08:00:00Z"}
        ],
    }
    assert client.post("/api/treatment-plans", json=body, headers=world.auth["vet"]).status_code == 201
    response = no_plan(client, world, record.id)
    assert response.status_code == 409
    assert "план" in response.json()["detail"]
