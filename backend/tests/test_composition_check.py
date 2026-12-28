"""Підтвердження перевірки складу препаратів, коли в тварини є алергії."""

import pytest

from app.models import Prescription, TreatmentPlan

MEDICATION = {"kind": "MEDICATION", "name": "Амоксицилін", "dosage": "50 мг", "interval_hours": 12, "duration_days": 7, "first_dose_at": "2027-01-10T08:00:00Z"}
VACCINATION = {"kind": "VACCINATION", "name": "Нобівак", "first_dose_at": "2027-01-11T08:00:00Z"}
PROCEDURE = {"kind": "PROCEDURE", "name": "Перев'язка", "first_dose_at": "2027-01-12T08:00:00Z"}
URL = "/api/treatment-plans"


@pytest.fixture
def allergic(clinical, db):
    clinical.pet.allergies = ["пеніцилін", "курка"]
    db.commit()
    return clinical


def create(client, world, prescriptions, **extra):
    body = {"medical_record_id": world.record.id, "title": "Лікування", "start_date": "2027-01-10", "prescriptions": prescriptions}
    return client.post(URL, json=body | extra, headers=world.auth["vet"])


@pytest.mark.parametrize("item", [MEDICATION, VACCINATION])
def test_drug_for_allergic_pet_needs_confirmation(client, allergic, db, item):
    response = create(client, allergic, [PROCEDURE, item])
    assert response.status_code == 422
    assert "пеніцилін, курка" in response.json()["detail"]
    assert db.query(TreatmentPlan).count() == 0

    response = create(client, allergic, [PROCEDURE, item], composition_checked=True)
    assert response.status_code == 201, response.text
    # підтвердження ніде не зберігається і не повертається
    assert "composition_checked" not in response.json()
    assert not hasattr(TreatmentPlan, "composition_checked") and not hasattr(Prescription, "composition_checked")


def test_procedures_only_or_no_allergies_need_nothing(client, clinical, db):
    # без алергій — як раніше
    assert create(client, clinical, [MEDICATION]).status_code == 201
    clinical.pet.allergies = ["пеніцилін"]
    db.commit()
    # лише процедури — склад перевіряти нічого
    assert create(client, clinical, [PROCEDURE]).status_code == 201
    assert create(client, clinical, []).status_code == 201


def test_explicit_false_is_rejected(client, allergic):
    assert create(client, allergic, [MEDICATION], composition_checked=False).status_code == 422


@pytest.fixture
def plan(client, allergic):
    response = create(client, allergic, [PROCEDURE])
    assert response.status_code == 201, response.text
    return response.json()


def test_add_prescription(client, allergic, plan):
    url = f"{URL}/{plan['id']}/prescriptions"
    headers = allergic.auth["vet"]
    assert client.post(url, json=MEDICATION, headers=headers).status_code == 422
    assert client.post(url, json=VACCINATION | {"composition_checked": False}, headers=headers).status_code == 422
    assert client.post(url, json=PROCEDURE | {"first_dose_at": "2027-01-13T08:00:00Z"}, headers=headers).status_code == 201
    response = client.post(url, json=MEDICATION | {"composition_checked": True}, headers=headers)
    assert response.status_code == 201, response.text
    assert "composition_checked" not in response.json()


def test_update_prescription_name_or_kind(client, allergic, plan, db):
    headers = allergic.auth["vet"]
    procedure = plan["prescriptions"][0]
    url = f"{URL}/{plan['id']}/prescriptions/{procedure['id']}"

    # процедура стає вакциною — потрібне підтвердження
    assert client.patch(url, json={"kind": "VACCINATION"}, headers=headers).status_code == 422
    response = client.patch(url, json={"kind": "VACCINATION", "composition_checked": True}, headers=headers)
    assert response.status_code == 200, response.text
    # інша назва препарату — знову
    assert client.patch(url, json={"name": "Біокан"}, headers=headers).status_code == 422
    assert client.patch(url, json={"name": "Біокан", "composition_checked": True}, headers=headers).status_code == 200
    # та сама назва, нотатки, час — без підтвердження
    assert client.patch(url, json={"name": "Біокан", "notes": "після їжі"}, headers=headers).status_code == 200
    # назва процедури без алергенів — без підтвердження
    assert client.patch(url, json={"kind": "PROCEDURE", "name": "Огляд швів"}, headers=headers).status_code == 200
    db.expire_all()
    assert db.get(Prescription, procedure["id"]).name == "Огляд швів"


def test_rejected_update_changes_nothing(client, allergic, plan, db):
    procedure = plan["prescriptions"][0]
    url = f"{URL}/{plan['id']}/prescriptions/{procedure['id']}"
    assert client.patch(url, json={"kind": "MEDICATION", "name": "Амоксицилін"}, headers=allergic.auth["vet"]).status_code == 422
    db.expire_all()
    saved = db.get(Prescription, procedure["id"])
    assert (saved.kind, saved.name) == ("PROCEDURE", "Перев'язка")


def test_not_null(client, allergic, plan):
    procedure = plan["prescriptions"][0]
    url = f"{URL}/{plan['id']}/prescriptions/{procedure['id']}"
    assert client.patch(url, json={"composition_checked": None}, headers=allergic.auth["vet"]).status_code == 422
