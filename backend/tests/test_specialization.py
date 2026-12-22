"""Спеціалізація лікарів: послуги й види тварин; фільтр лікарів і перевірка запису."""

import pytest
from sqlalchemy import select

from app.models import Pet, Service, User
from app.services import specialization, users

START = "2027-01-11T09:00:00Z"  # понеділок, 11:00 за Києвом


def svc(db, name):
    return db.scalar(select(Service).where(Service.name == name))


def vets(client, world, service, pet, role="owner"):
    response = client.get(f"/api/users/vets?service_id={service.id}&pet_id={pet.id}", headers=world.auth[role])
    assert response.status_code == 200, response.text
    return {item["full_name"] for item in response.json()["items"]}


@pytest.fixture
def parrot(db, world):
    pet = Pet(owner_id=world.owner.id, name="Жако", species="Папуга хвилястий")
    dog = Pet(owner_id=world.owner.id, name="Рекс", species="Німецька вівчарка собака")
    db.add_all([pet, dog])
    db.commit()
    world.parrot, world.dog = pet, dog
    return world


def test_species_groups():
    assert [specialization.species_group(value) for value in ("Кіт", "кішка", "Собака", "Папуга", "Хом'як", "Морська свинка", "Змія", "Кролик")] == [
        "кіт", "кіт", "собака", "птах", "гризун", "гризун", "інше", "гризун",
    ]


def test_seed_specializations(db, client, world):
    vets_by_email = {
        email: users.get_by_email(db, email) for email in ("vet@example.com", "surgeon@example.com", "exotic@example.com")
    }
    # тести в `world` розширюють лікаря vet на все, тож перевіряємо двох інших
    surgeon, exotic = vets_by_email["surgeon@example.com"], vets_by_email["exotic@example.com"]
    assert (surgeon.specialization, surgeon.vet_species) == ("Хірург-стоматолог", ["кіт", "собака"])
    assert sorted(service.name for service in surgeon.provided_services) == ["УЗД", "Чистка зубів"]
    assert (exotic.specialization, exotic.vet_species) == ("Екзотолог", ["птах", "гризун", "інше"])
    assert "УЗД" not in [service.name for service in exotic.provided_services]


def test_vets_filter_by_service_and_species(client, db, parrot):
    exam, scan = svc(db, "Профілактичний огляд"), svc(db, "УЗД")
    # vet і vet2 у тестах приймають усе, екзотолог — огляд птахів, хірург — лише УЗД для котів і собак
    assert vets(client, parrot, exam, parrot.parrot) == {"Андрій Мельник", "other_vet", "Наталія Гончар"}
    assert vets(client, parrot, exam, parrot.dog) == {"Андрій Мельник", "other_vet"}
    assert vets(client, parrot, scan, parrot.dog) == {"Андрій Мельник", "other_vet", "Олег Савчук"}
    assert vets(client, parrot, scan, parrot.parrot) == {"Андрій Мельник", "other_vet"}
    teeth = svc(db, "Чистка зубів")
    assert vets(client, parrot, teeth, parrot.parrot) == {"Андрій Мельник", "other_vet"}


def test_vets_without_filter_return_all_with_specialization(client, world):
    items = client.get("/api/users/vets?limit=100", headers=world.auth["owner"]).json()["items"]
    assert {item["specialization"] for item in items} >= {"Хірург-стоматолог", "Екзотолог"}


def test_foreign_pet_in_vets_filter_is_404(client, db, world):
    exam = svc(db, "Профілактичний огляд")
    response = client.get(f"/api/users/vets?service_id={exam.id}&pet_id={world.other_pet.id}", headers=world.auth["owner"])
    assert response.status_code == 404


def book(client, world, vet, service, pet, role="owner"):
    body = {"pet_id": pet.id, "vet_id": vet.id, "service_id": service.id, "starts_at": START}
    return client.post("/api/appointments", json=body, headers=world.auth[role])


def test_booking_with_wrong_service_is_422(client, db, parrot):
    exotic = users.get_by_email(db, "exotic@example.com")
    response = book(client, parrot, exotic, svc(db, "УЗД"), parrot.parrot)
    assert response.status_code == 422
    assert "не надає послугу" in response.json()["detail"]


def test_booking_with_wrong_species_is_422(client, db, parrot):
    surgeon = users.get_by_email(db, "surgeon@example.com")
    response = book(client, parrot, surgeon, svc(db, "УЗД"), parrot.parrot)
    assert response.status_code == 422
    assert "не приймає тварин виду" in response.json()["detail"]
    # той самий лікар приймає собаку; адмін обходу не має
    assert book(client, parrot, surgeon, svc(db, "УЗД"), parrot.dog).status_code == 201
    assert book(client, parrot, surgeon, svc(db, "Чистка зубів"), parrot.parrot, role="admin").status_code == 422


def test_matching_vet_books(client, db, parrot):
    exotic = users.get_by_email(db, "exotic@example.com")
    assert book(client, parrot, exotic, svc(db, "Вакцинація"), parrot.parrot).status_code == 201


def test_changing_vet_or_service_is_checked_but_existing_untouched(client, db, parrot):
    exotic = users.get_by_email(db, "exotic@example.com")
    surgeon = users.get_by_email(db, "surgeon@example.com")
    created = book(client, parrot, exotic, svc(db, "Вакцинація"), parrot.parrot).json()
    url = f"/api/appointments/{created['id']}"
    assert client.patch(url, json={"vet_id": surgeon.id}, headers=parrot.auth["admin"]).status_code == 422
    assert client.patch(url, json={"service_id": svc(db, "УЗД").id}, headers=parrot.auth["admin"]).status_code == 422
    # лише час і статус перевірку лікаря не запускають
    assert client.patch(url, json={"reason": "x"}, headers=parrot.auth["admin"]).status_code == 200
    assert client.patch(url, json={"status": "CANCELLED"}, headers=parrot.auth["owner"]).status_code == 200


def test_admin_sets_specialization(client, db, world):
    admin = world.auth["admin"]
    exam, scan = svc(db, "Профілактичний огляд"), svc(db, "УЗД")
    created = client.post(
        "/api/users",
        json={
            "email": "new@example.com", "password": "Password1!", "full_name": "Новий Лікар",
            "specialization": "Кардіолог", "service_ids": [exam.id, scan.id, exam.id], "vet_species": ["собака", "кіт", "собака"],
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert (body["specialization"], body["service_ids"], body["vet_species"]) == ("Кардіолог", [exam.id, scan.id], ["кіт", "собака"])
    url = f"/api/users/{body['id']}"
    changed = client.patch(url, json={"service_ids": [scan.id], "vet_species": [], "specialization": None}, headers=admin).json()
    assert (changed["specialization"], changed["service_ids"], changed["vet_species"]) == (None, [scan.id], [])
    # поле, яке не передали, не змінюється
    kept = client.patch(url, json={"full_name": "Інше Ім'я"}, headers=admin).json()
    assert kept["service_ids"] == [scan.id]


def test_specialization_validation(client, db, world):
    admin = world.auth["admin"]
    base = {"email": "bad@example.com", "password": "Password1!", "full_name": "Лікар"}
    def attempt(n, **extra):
        return client.post("/api/users", json=base | {"email": f"bad{n}@example.com"} | extra, headers=admin)

    assert attempt(1, vet_species=["слон"]).status_code == 422
    assert attempt(2, service_ids=[999999]).status_code == 422
    assert attempt(3, specialization="").status_code == 422
    # не лікареві спеціалізація не задається
    assert attempt(4, role="ADMIN", specialization="Терапевт").status_code == 422
    owner_url = f"/api/users/{world.owner.id}"
    assert client.patch(owner_url, json={"service_ids": [svc(db, "УЗД").id]}, headers=admin).status_code == 422
    # лише адміністратор
    assert client.patch(f"/api/users/{world.vet.id}", json={"specialization": "X"}, headers=world.auth["vet"]).status_code == 403

