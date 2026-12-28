"""Сортування списків адміністратора: користувачі й прийоми (параметри sort, order)."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import Appointment, AppointmentStatus, Service, UserRole
from app.services import users

DAY = datetime(2027, 3, 1, 10, 0, tzinfo=timezone(timedelta(hours=2)))
# українська абетка: ґ після г, є — після е, і та ї — після и
NAMES = ["Андрій Тест", "Гліб Тест", "Ґанна Тест", "Євген Тест", "Ірина Тест", "Їжак Тест"]


def get(client, world, url, role="admin"):
    return client.get(url, headers=world.auth[role])


@pytest.fixture
def people(db):
    """Шість власників з однаковим «sortx» в email, створені не за абеткою; у половини немає телефону."""
    created = []
    for index in (3, 0, 5, 1, 4, 2):
        user = users.create_user(
            db, email=f"sortx{index}@example.com", password="Password1!", full_name=NAMES[index], role=UserRole.OWNER
        )
        user.phone = f"+38050000000{index}" if index % 2 else None
        created.append(user)
    db.commit()
    return created


def names(response):
    return [item["full_name"] for item in response.json()["items"]]


def test_users_sorted_by_name_both_ways(client, world, people):
    url = "/api/users?search=sortx&limit=100&sort=name"
    assert names(get(client, world, url)) == NAMES
    assert names(get(client, world, url + "&order=desc")) == NAMES[::-1]


def test_default_user_order_unchanged(client, world, people):
    items = get(client, world, "/api/users?search=sortx").json()["items"]
    assert [item["id"] for item in items] == sorted(item["id"] for item in items)


def test_user_sort_with_filter_and_pages(client, world, people):
    """Сортування разом із фільтром за роллю й пошуком; сторінки складаються в той самий порядок без повторів."""
    url = "/api/users?search=sortx&role=OWNER&sort=name&order=desc&limit=4"
    first = get(client, world, url + "&offset=0").json()
    second = get(client, world, url + "&offset=4").json()
    assert first["total"] == 6
    assert [item["full_name"] for item in first["items"] + second["items"]] == NAMES[::-1]


def test_empty_phone_last_in_both_directions(client, world, people):
    for order in ("asc", "desc"):
        phones = [item["phone"] for item in get(client, world, f"/api/users?search=sortx&sort=phone&order={order}").json()["items"]]
        filled = [phone for phone in phones if phone]
        assert phones == filled + [None] * 3
        assert filled == sorted(filled, reverse=order == "desc")


def test_users_sorted_by_role_and_access(client, world, db, people):
    roles = [item["role"] for item in get(client, world, "/api/users?limit=100&sort=role").json()["items"]]
    assert roles == sorted(roles, key=["ADMIN", "OWNER", "VET"].index)  # Адміністратор, Власник, Лікар

    blocked, deactivated = people[0], people[1]
    blocked.is_active = False
    deactivated.is_active = False
    deactivated.deactivated_at = DAY
    db.commit()
    items = get(client, world, "/api/users?search=sortx&sort=access&order=desc").json()["items"]
    # за спаданням: Заблокований, Деактивовано власником, далі активні
    assert [item["id"] for item in items[:2]] == [blocked.id, deactivated.id]
    assert all(item["is_active"] for item in items[2:])


@pytest.mark.parametrize("query", ["sort=email", "sort=name;drop", "sort=name&order=up", "order=DESC"])
def test_unknown_sort_is_rejected(client, world, query):
    assert get(client, world, f"/api/users?{query}").status_code == 422
    assert get(client, world, f"/api/reports/appointments?{query}").status_code == 422


@pytest.mark.parametrize("url", ["/api/users?sort=name", "/api/reports/appointments?sort=pet&order=desc"])
def test_sorting_is_for_admin_only(client, world, url):
    assert client.get(url).status_code == 401
    for role in ("owner", "vet"):
        assert get(client, world, url, role).status_code == 403


@pytest.fixture
def visits(db, world):
    """Прийоми різних тварин, власників, лікарів і статусів; один без послуги."""
    exam = db.scalar(select(Service).where(Service.name == "Профілактичний огляд"))
    vaccine = db.scalar(select(Service).where(Service.name == "Вакцинація"))
    rows = [
        (world.pet, world.vet, exam, AppointmentStatus.SCHEDULED, 3),
        (world.other_pet, world.other_vet, vaccine, AppointmentStatus.COMPLETED, 1),
        (world.pet, world.other_vet, None, AppointmentStatus.NO_SHOW, 0),
        (world.other_pet, world.vet, exam, AppointmentStatus.CANCELLED, 4),
        (world.pet, world.vet, vaccine, AppointmentStatus.COMPLETED, 2),
    ]
    for pet, vet, service, status, hour in rows:
        db.add(
            Appointment(
                pet_id=pet.id,
                vet_id=vet.id,
                service_id=service.id if service else None,
                starts_at=DAY + timedelta(hours=hour),
                ends_at=DAY + timedelta(hours=hour, minutes=30),
                status=status,
            )
        )
    db.commit()


APPOINTMENTS = "/api/reports/appointments?limit=100"


def uk_sorted(values, reverse=False):
    """Як українська ICU-колація для цих простих імен: кирилиця раніше за латиницю."""
    return sorted(values, key=lambda value: (not "\u0400" <= value[0] <= "\u04ff", value), reverse=reverse)


def column(client, world, query, key):
    return [item[key] for item in get(client, world, f"{APPOINTMENTS}&{query}").json()["items"]]


def test_default_appointment_order_unchanged(client, world, visits):
    """Без sort — новіші першими, як і раніше (і на дашборді)."""
    starts = column(client, world, "", "starts_at")
    assert starts == sorted(starts, reverse=True)


def test_appointments_sorted_by_date_both_ways(client, world, visits):
    starts = column(client, world, "sort=date", "starts_at")
    assert starts == sorted(starts)
    assert column(client, world, "sort=date&order=desc", "starts_at") == starts[::-1]


@pytest.mark.parametrize("sort,key", [("pet", "pet_name"), ("owner", "owner_name"), ("vet", "vet_name")])
def test_appointments_sorted_by_names(client, world, visits, sort, key):
    values = column(client, world, f"sort={sort}", key)
    assert values == uk_sorted(values) and len(set(values)) == 2
    assert column(client, world, f"sort={sort}&order=desc", key) == uk_sorted(values, reverse=True)


def test_appointment_without_service_is_last(client, world, visits):
    for order in ("asc", "desc"):
        services = column(client, world, f"sort=service&order={order}", "service_name")
        assert services[-1] is None
        assert services[:-1] == sorted(services[:-1], reverse=order == "desc")


def test_appointments_sorted_by_status_label(client, world, visits):
    # Завершено, Заплановано, Неявка, Скасовано
    assert column(client, world, "sort=status", "status") == ["COMPLETED", "COMPLETED", "SCHEDULED", "NO_SHOW", "CANCELLED"]
    assert column(client, world, "sort=status&order=desc", "status")[0] == "CANCELLED"


def test_appointment_sort_with_filter_and_pages(client, world, visits):
    url = f"/api/reports/appointments?vet_id={world.vet.id}&sort=date&order=desc&limit=2"
    first = get(client, world, url + "&offset=0").json()
    second = get(client, world, url + "&offset=2").json()
    assert first["total"] == 3
    starts = [item["starts_at"] for item in first["items"] + second["items"]]
    assert starts == sorted(starts, reverse=True) and len(set(starts)) == 3
    assert {item["vet_name"] for item in first["items"] + second["items"]} == {world.vet.full_name}
