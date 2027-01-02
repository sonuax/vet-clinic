"""Довідник препаратів: збіг складу з алергіями, пошук, права, preview плану."""

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import AllergenGroup, Drug, Prescription
from app.services.drugs import EXCIPIENTS, GROUP, SUBSTANCE, allergen_matches
from app.db.seed import DEMO_DRUGS

URL = "/api/drugs"
PROBIOTIC = "Пробіотик (Пробіо-Вет)"


def drug(**fields):
    values = {"name": "Тест", "active_substance": "речовина", "excipients": None, "allergen_groups": []}
    return SimpleNamespace(**(values | fields))


def pet(*allergies):
    return SimpleNamespace(allergies=list(allergies))


def pairs(matches):
    return [(match["allergy"], match["reason"]) for match in matches]


# --- allergen_matches ---


def test_match_by_allergen_group():
    matches = allergen_matches(pet("злаки"), drug(allergen_groups=[AllergenGroup.CEREALS]))
    assert pairs(matches) == [("злаки", "група алергенів препарату")]
    assert matches[0]["found"] == "злаки"


def test_group_label_parts_match():
    # «молочні (лактоза)»: збігається і повний підпис, і кожна з частин
    dairy = drug(allergen_groups=[AllergenGroup.DAIRY])
    for allergy in ("лактоза", "молочні", "Молочні (лактоза)"):
        assert pairs(allergen_matches(pet(allergy), dairy)) == [(allergy, "група алергенів препарату")]


def test_match_by_substring_both_ways():
    probiotic = drug(active_substance="Enterococcus faecium", excipients="крохмаль (пшениця), молочна сироватка")
    matches = allergen_matches(pet("пшениця"), probiotic)
    assert pairs(matches) == [("пшениця", "допоміжні речовини")]
    assert matches[0]["found"] == "крохмаль (пшениця)"
    # навпаки: речовина входить у текст алергії
    amoxicillin = drug(active_substance="амоксицилін")
    assert pairs(allergen_matches(pet("амоксицилін і цефалоспорини"), amoxicillin)) == [
        ("амоксицилін і цефалоспорини", "діюча речовина")
    ]


def test_case_and_spaces_are_ignored():
    matches = allergen_matches(pet("  ЗЛАКИ "), drug(allergen_groups=["CEREALS"]))
    assert pairs(matches) == [("  ЗЛАКИ ", "група алергенів препарату")]
    assert pairs(allergen_matches(pet("ПШЕНИЦЯ"), drug(excipients="Крохмаль (Пшениця)"))) == [
        ("ПШЕНИЦЯ", "допоміжні речовини")
    ]


def test_no_match():
    probiotic = drug(active_substance="Enterococcus faecium", excipients="декстроза", allergen_groups=["DAIRY"])
    assert allergen_matches(pet("курка", "пеніцилін"), probiotic) == []
    assert allergen_matches(pet(), probiotic) == []
    # надто короткий текст алергії не збігається підрядком з усім підряд
    assert allergen_matches(pet("за"), drug(excipients="декстроза")) == []


# --- API: пошук, створення, зміна ---


def demo(name):
    """Препарат з демо-довідника (seed) зі складом і групами, як у клініці."""
    title, substance, excipients, groups = next(item for item in DEMO_DRUGS if item[0] == name)
    return drug(name=title, active_substance=substance, excipients=excipients, allergen_groups=[g.value for g in groups])


SYNULOX = "Амоксицилін/клавуланат (Синулокс)"


def test_group_matches_by_word_stem():
    # однина й множина: «пеніцилін» ↔ «пеніциліни», «злак» ↔ «злаки», «курк» ↔ «курка»
    assert ("пеніцилін", GROUP) in pairs(allergen_matches(pet("пеніцилін"), demo(SYNULOX)))
    assert ("злак", GROUP) in pairs(allergen_matches(pet("злак"), demo(PROBIOTIC)))
    assert pairs(allergen_matches(pet("курк"), drug(allergen_groups=["CHICKEN"]))) == [("курк", GROUP)]
    found = allergen_matches(pet("пеніцилін"), demo(SYNULOX))[0]["found"]
    assert found == "пеніциліни"


def test_group_matches_by_synonym_both_ways():
    # алергія на речовину знаходить групу препарату
    assert pairs(allergen_matches(pet("амоксицилін"), drug(name="Пеніцилін Х", allergen_groups=["PENICILLINS"]))) == [
        ("амоксицилін", GROUP)
    ]
    assert ("кетопрофен", GROUP) in pairs(allergen_matches(pet("кетопрофен"), drug(allergen_groups=["NSAIDS"])))
    # алергія на групу знаходить речовину-синонім у складі, навіть якщо група в препараті не вказана
    no_groups = demo(PROBIOTIC)
    no_groups.allergen_groups = []
    assert pairs(allergen_matches(pet("злаки"), no_groups)) == [("злаки", EXCIPIENTS)]
    assert pairs(allergen_matches(pet("пеніциліни"), drug(active_substance="ампіцилін"))) == [("пеніциліни", SUBSTANCE)]
    assert pairs(allergen_matches(pet("молочні"), no_groups)) == [("молочні", EXCIPIENTS)]


def test_short_words_do_not_match():
    # основа коротша за 4 літери не дає збігів ні з групою, ні зі складом
    drugs = [demo(item[0]) for item in DEMO_DRUGS] + [drug(allergen_groups=[g.value for g in AllergenGroup])]
    for item in drugs:
        assert allergen_matches(pet("кіт", "пес", "ок"), item) == []


def test_unrelated_allergy_does_not_match():
    assert allergen_matches(pet("цефалексин"), demo(SYNULOX)) == []
    assert allergen_matches(pet("пеніцилін"), demo(PROBIOTIC)) == []
    assert allergen_matches(pet("мелоксикам"), demo(PROBIOTIC)) == []


def test_search_by_name_or_substance(client, world):
    headers = world.auth["vet"]
    names = [item["name"] for item in client.get(URL, params={"query": "пробіо"}, headers=headers).json()]
    assert names == [PROBIOTIC]
    by_substance = client.get(URL, params={"query": "МЕЛОКСИКАМ"}, headers=headers).json()
    assert [item["active_substance"] for item in by_substance] == ["мелоксикам"]
    assert by_substance[0]["created_by_name"] == "Ірина Бондар"


def test_search_returns_active_only_and_at_most_20(client, world, db):
    for number in range(25):
        db.add(Drug(name=f"Препарат {number:02}", active_substance="тест-речовина", created_by_id=world.admin.id))
    db.scalar(select(Drug).where(Drug.name == PROBIOTIC)).is_active = False
    db.commit()
    headers = world.auth["vet"]
    assert len(client.get(URL, params={"query": "тест-речовина"}, headers=headers).json()) == 20
    assert client.get(URL, params={"query": "пробіо"}, headers=headers).json() == []
    # адміністратор бачить усю таблицю, з деактивованими
    everything = client.get(URL, params={"include_inactive": True}, headers=world.auth["admin"]).json()
    assert len(everything) == 12 + 25
    assert any(item["name"] == PROBIOTIC and not item["is_active"] for item in everything)
    assert client.get(URL, params={"include_inactive": True}, headers=headers).status_code == 403


def test_search_with_pet_returns_matches(client, clinical, db):
    clinical.pet.allergies = ["злаки"]
    db.commit()
    params = {"query": "пробіо", "pet_id": clinical.pet.id}
    [found] = client.get(URL, params=params, headers=clinical.auth["vet"]).json()
    assert found["matches"] == [{"allergy": "злаки", "reason": "група алергенів препарату", "found": "злаки"}]
    # чужий пацієнт — як неіснуючий
    params["pet_id"] = clinical.other_pet.id
    assert client.get(URL, params=params, headers=clinical.auth["vet"]).status_code == 404


BODY = {
    "name": "Фуросемід",
    "active_substance": "фуросемід",
    "excipients": "лактози моногідрат, крохмаль",
    "allergen_groups": ["DAIRY", "DAIRY"],
    "instruction_url": "https://example.com/furosemide",
}


def test_vet_creates_drug(client, world):
    response = client.post(URL, json=BODY, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["allergen_groups"] == ["DAIRY"]
    assert created["created_by_id"] == world.vet.id and created["is_active"]


@pytest.mark.parametrize("name", ["Фуросемід", "  фуросемід ", "ФУРОСЕМІД"])
def test_duplicate_name_is_409(client, world, name):
    assert client.post(URL, json=BODY, headers=world.auth["admin"]).status_code == 201
    response = client.post(URL, json=BODY | {"name": name}, headers=world.auth["vet"])
    assert response.status_code == 409


@pytest.mark.parametrize(
    "change",
    [{"allergen_groups": ["PEANUTS"]}, {"instruction_url": "javascript:alert(1)"}, {"active_substance": " "}],
)
def test_invalid_drug_is_422(client, world, change):
    assert client.post(URL, json=BODY | change, headers=world.auth["vet"]).status_code == 422


def test_permissions(client, world, db):
    drug_id = db.scalar(select(Drug.id).where(Drug.name == PROBIOTIC))
    owner = world.auth["owner"]
    assert client.get(URL, headers=owner).status_code == 403
    assert client.post(URL, json=BODY, headers=owner).status_code == 403
    assert client.patch(f"{URL}/{drug_id}", json={"is_active": False}, headers=owner).status_code == 403
    # лікар додає, але не змінює
    assert client.patch(f"{URL}/{drug_id}", json={"is_active": False}, headers=world.auth["vet"]).status_code == 403
    assert client.get(URL).status_code == 401


def test_admin_edits_and_deactivates(client, world, db):
    drug_id = db.scalar(select(Drug.id).where(Drug.name == PROBIOTIC))
    headers = world.auth["admin"]
    response = client.patch(f"{URL}/{drug_id}", json={"excipients": "декстроза", "is_active": False}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["excipients"] == "декстроза" and not response.json()["is_active"]
    # перейменування в наявну назву — 409, у неіснуючий препарат — 404
    assert client.patch(f"{URL}/{drug_id}", json={"name": "омепразол"}, headers=headers).status_code == 409
    assert client.patch(f"{URL}/999999", json={"is_active": True}, headers=headers).status_code == 404
    # не видаляється: маршруту видалення немає
    assert client.delete(f"{URL}/{drug_id}", headers=headers).status_code == 405


# --- перевірка складу адміністратором ---


def test_seed_drugs_are_verified(db):
    assert db.scalars(select(Drug)).all() and all(drug.verified for drug in db.scalars(select(Drug)))


def test_vet_drug_needs_review_admin_drug_is_verified(client, world):
    by_vet = client.post(URL, json=BODY, headers=world.auth["vet"]).json()
    assert by_vet["verified"] is False
    by_admin = client.post(URL, json=BODY | {"name": "Тестовий препарат А"}, headers=world.auth["admin"]).json()
    assert by_admin["verified"] is True
    # лікар не може сам позначити препарат перевіреним: поле verified у створенні не приймається
    forced = client.post(URL, json=BODY | {"name": "Тестовий препарат Б", "verified": True}, headers=world.auth["vet"])
    assert forced.status_code == 422


def test_admin_confirms_vet_drug(client, world):
    drug_id = client.post(URL, json=BODY, headers=world.auth["vet"]).json()["id"]
    # лікар не підтверджує й не змінює (ні свій, ні підтверджений)
    assert client.patch(f"{URL}/{drug_id}", json={"verified": True}, headers=world.auth["vet"]).status_code == 403
    assert client.patch(f"{URL}/{drug_id}", json={"excipients": "вода"}, headers=world.auth["vet"]).status_code == 403
    confirmed = client.patch(f"{URL}/{drug_id}", json={"verified": True}, headers=world.auth["admin"])
    assert confirmed.status_code == 200 and confirmed.json()["verified"] is True
    assert client.patch(f"{URL}/{drug_id}", json={"excipients": "вода"}, headers=world.auth["vet"]).status_code == 403
    # у пошуку лікаря видно, що склад перевірено
    found = client.get(f"{URL}?query=Фуросемід", headers=world.auth["vet"]).json()
    assert [item["verified"] for item in found] == [True]


# --- призначення і preview плану ---


def rx(drug_id, **changes):
    return {
        "kind": "MEDICATION",
        "name": PROBIOTIC,
        "drug_id": drug_id,
        "interval_hours": 24,
        "duration_days": 3,
        "first_dose_at": "2027-01-10T08:00:00Z",
    } | changes


@pytest.fixture
def probiotic(db):
    return db.scalar(select(Drug).where(Drug.name == PROBIOTIC))


def test_preview_returns_composition_and_matches(client, clinical, db, probiotic):
    clinical.pet.allergies = ["злаки"]
    db.commit()
    body = {"pet_id": clinical.pet.id, "prescriptions": [rx(None, name="Вітаміни"), rx(probiotic.id)]}
    response = client.post("/api/treatment-plans/preview", json=body, headers=clinical.auth["vet"])
    assert response.status_code == 200, response.text
    result = response.json()
    [linked] = result["drugs"]
    assert linked["prescription_index"] == 1
    assert linked["drug"]["excipients"] == probiotic.excipients
    assert linked["matches"] == [{"allergy": "злаки", "reason": "група алергенів препарату", "found": "злаки"}]
    assert any("«злаки»" in warning and PROBIOTIC in warning for warning in result["warnings"])


def test_preview_without_catalog_is_unchanged(client, clinical):
    body = {"pet_id": clinical.pet.id, "prescriptions": [rx(None, name="Вітаміни")]}
    result = client.post("/api/treatment-plans/preview", json=body, headers=clinical.auth["vet"]).json()
    assert result["drugs"] == [] and result["warnings"] == []


def plan_body(world, prescriptions, **extra):
    return {
        "medical_record_id": world.record.id,
        "title": "Курс",
        "start_date": "2027-01-10",
        "prescriptions": prescriptions,
    } | extra


def test_composition_confirmation_still_required(client, clinical, db, probiotic):
    """Довідник не скасовує перевірку складу лікарем: його склад може бути неповним."""
    clinical.pet.allergies = ["злаки"]
    db.commit()
    headers = clinical.auth["vet"]
    response = client.post("/api/treatment-plans", json=plan_body(clinical, [rx(probiotic.id)]), headers=headers)
    assert response.status_code == 422 and "Підтвердьте" in response.json()["detail"]
    # навіть якщо збігів зі складом немає
    clinical.pet.allergies = ["курка"]
    db.commit()
    response = client.post("/api/treatment-plans", json=plan_body(clinical, [rx(probiotic.id)]), headers=headers)
    assert response.status_code == 422
    body = plan_body(clinical, [rx(probiotic.id)], composition_checked=True)
    response = client.post("/api/treatment-plans", json=body, headers=headers)
    assert response.status_code == 201, response.text
    [prescription] = response.json()["prescriptions"]
    assert prescription["drug_id"] == probiotic.id
    assert prescription["drug"]["allergen_groups"] == ["CEREALS", "DAIRY"]


def test_plan_without_catalog_works_as_before(client, clinical):
    response = client.post("/api/treatment-plans", json=plan_body(clinical, [rx(None)]), headers=clinical.auth["vet"])
    assert response.status_code == 201, response.text
    assert response.json()["prescriptions"][0]["drug"] is None


def test_inactive_missing_or_wrong_kind_is_422(client, clinical, db, probiotic):
    headers = clinical.auth["vet"]
    for item in (rx(999999), rx(probiotic.id, kind="PROCEDURE", interval_hours=None, duration_days=None)):
        assert client.post("/api/treatment-plans", json=plan_body(clinical, [item]), headers=headers).status_code == 422
    probiotic.is_active = False
    db.commit()
    assert client.post("/api/treatment-plans", json=plan_body(clinical, [rx(probiotic.id)]), headers=headers).status_code == 422


def test_changing_drug_rechecks_composition(client, clinical, db, probiotic):
    headers = clinical.auth["vet"]
    plan = client.post("/api/treatment-plans", json=plan_body(clinical, [rx(None, name="Пробіотик")]), headers=headers).json()
    clinical.pet.allergies = ["злаки"]
    db.commit()
    url = f"/api/treatment-plans/{plan['id']}/prescriptions/{plan['prescriptions'][0]['id']}"
    assert client.patch(url, json={"drug_id": probiotic.id}, headers=headers).status_code == 422
    response = client.patch(url, json={"drug_id": probiotic.id, "composition_checked": True}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["drug"]["name"] == PROBIOTIC
    # деактивований згодом препарат лишається в призначенні; інші зміни працюють
    probiotic.is_active = False
    db.commit()
    assert client.patch(url, json={"notes": "після їжі"}, headers=headers).status_code == 200
    # відв'язати від довідника можна; склад тоді не перевіряється заново
    response = client.patch(url, json={"drug_id": None}, headers=headers)
    assert response.status_code == 200 and response.json()["drug_id"] is None
    assert db.get(Prescription, plan["prescriptions"][0]["id"]).drug_id is None
