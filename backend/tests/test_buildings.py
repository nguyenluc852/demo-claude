"""Buildings: the admin-only catalogue and the start-up migration into "Tòa 1".

`ensure_default` is async and the app's Motor client belongs to the loop the
TestClient portal runs, so the migration cases hand the coroutine to that loop
(the same pattern as `test_invoice_settlement._settlement`).
"""

from typing import Any

from bson import ObjectId
from fastapi.testclient import TestClient

from app.core.constants import (
    AuthScheme,
    Business,
    Collection,
    Field,
    Header,
    Route,
    ServiceCategory,
    ServiceCode,
    ServiceUnit,
    UserRole,
)
from app.core.messages import ErrorMessage
from app.services.building import building_service
from app.services.service_setting import service_setting_service
from tests.conftest import API

MANAGER_EMAIL = "manager@motel.example.com"
MANAGER_PASSWORD = "pytest-fixture-only"

ORPHAN_SERVICE_CODE = "pytest_orphan_service"
# A price an operator set before buildings existed; the seeded default differs.
LEGACY_ELECTRICITY_PRICE = 3_900.0


def _manager_headers(client: TestClient, auth: dict[str, str]) -> dict[str, str]:
    """Registration always makes an admin, so demote the second account."""
    registered = client.post(
        f"{API}{Route.AUTH_REGISTER}",
        json={"username": "manager", "email": MANAGER_EMAIL, "password": MANAGER_PASSWORD},
    )
    assert registered.status_code == 201, registered.text
    user_id = registered.json()["data"]["user"]["id"]
    demoted = client.patch(
        f"{API}{Route.USER_DETAIL.format(user_id=user_id)}",
        json={"role": UserRole.MANAGER},
        headers=auth,
    )
    assert demoted.status_code == 200, demoted.text
    login = client.post(
        f"{API}{Route.AUTH_LOGIN}",
        json={"email": MANAGER_EMAIL, "password": MANAGER_PASSWORD},
    )
    assert login.status_code == 200, login.text
    return {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {login.json()['data']['access_token']}"}


def _ensure_default(client: TestClient) -> str:
    portal: Any = client.portal
    result: str = portal.call(building_service.ensure_default)
    return result


def test_staff_can_list_but_not_create_buildings(
    client: TestClient, auth: dict[str, str]
) -> None:
    manager = _manager_headers(client, auth)

    assert client.get(f"{API}{Route.BUILDINGS}", headers=manager).status_code == 200
    refused = client.post(
        f"{API}{Route.BUILDINGS}", json={"name": "Toa B"}, headers=manager
    )
    assert refused.status_code == 403

    created = client.post(
        f"{API}{Route.BUILDINGS}",
        json={"name": "Toa B", "address": "12 Ngo Quyen"},
        headers=auth,
    )
    assert created.status_code == 201, created.text
    listed = client.get(f"{API}{Route.BUILDINGS}", headers=manager).json()
    assert created.json()["data"]["id"] in [row["id"] for row in listed["data"]]
    assert listed["meta"]["total"] == len(listed["data"])


def test_manager_cannot_rename_or_delete_a_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    manager = _manager_headers(client, auth)
    building = client.post(
        f"{API}{Route.BUILDINGS}", json={"name": "Toa B"}, headers=auth
    ).json()["data"]
    detail = f"{API}{Route.BUILDING_DETAIL.format(building_id=building['id'])}"

    assert client.put(detail, json={"name": "X"}, headers=manager).status_code == 403
    assert client.delete(detail, headers=manager).status_code == 403

    renamed = client.put(detail, json={"name": "Toa C"}, headers=auth)
    assert renamed.status_code == 200
    assert renamed.json()["data"][Field.NAME] == "Toa C"


def test_buildings_need_a_token(client: TestClient) -> None:
    assert client.get(f"{API}{Route.BUILDINGS}").status_code == 401


def test_unknown_building_reads_as_not_found(
    client: TestClient, auth: dict[str, str]
) -> None:
    response = client.put(
        f"{API}{Route.BUILDING_DETAIL.format(building_id=str(ObjectId()))}",
        json={"name": "X"},
        headers=auth,
    )
    assert response.status_code == 404
    assert response.json()["error"]["message"] == ErrorMessage.BUILDING_NOT_FOUND


def test_cannot_delete_a_building_that_still_has_rooms(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    building = client.post(
        f"{API}{Route.BUILDINGS}", json={"name": "Toa B"}, headers=auth
    ).json()["data"]
    mongo_database[Collection.ROOMS].insert_one(
        {Field.ROOM_NUMBER: "901", Field.BUILDING_ID: building["id"]}
    )
    detail = f"{API}{Route.BUILDING_DETAIL.format(building_id=building['id'])}"

    response = client.delete(detail, headers=auth)
    assert response.status_code == 409
    assert response.json()["error"]["message"] == ErrorMessage.BUILDING_HAS_ROOMS

    mongo_database[Collection.ROOMS].delete_many({Field.BUILDING_ID: building["id"]})
    assert mongo_database[Collection.SERVICES].count_documents(
        {Field.BUILDING_ID: building["id"]}
    )
    assert client.delete(detail, headers=auth).status_code == 204
    # Its price list goes with it rather than lingering as rows no screen shows.
    assert mongo_database[Collection.SERVICES].count_documents(
        {Field.BUILDING_ID: building["id"]}
    ) == 0


def test_ensure_default_creates_one_building_and_adopts_old_records(
    client: TestClient, mongo_database: Any
) -> None:
    mongo_database[Collection.BUILDINGS].delete_many({})
    orphans = {
        Collection.ROOMS: {Field.ROOM_NUMBER: "pytest-orphan"},
        Collection.CONTRACTS: {Field.ROOM_ID: "orphan"},
        Collection.METER_READINGS: {Field.ROOM_ID: "orphan", Field.PERIOD: "2001-01"},
        Collection.INVOICES: {Field.ROOM_ID: "orphan", Field.PERIOD: "2001-01"},
        Collection.SERVICES: {Field.CODE: ORPHAN_SERVICE_CODE, Field.ACTIVE: False},
    }
    ids = {name: mongo_database[name].insert_one(doc).inserted_id for name, doc in orphans.items()}

    default_id = _ensure_default(client)

    buildings = list(mongo_database[Collection.BUILDINGS].find({}))
    assert len(buildings) == 1
    assert buildings[0][Field.NAME] == Business.DEFAULT_BUILDING_NAME
    assert str(buildings[0][Field.ID]) == default_id
    for name, inserted in ids.items():
        adopted = mongo_database[name].find_one({Field.ID: inserted})
        assert adopted[Field.BUILDING_ID] == default_id, name


def test_migration_keeps_the_old_price_list_instead_of_colliding_with_defaults(
    client: TestClient, mongo_database: Any
) -> None:
    """A database from before buildings: services carry the reserved codes but
    no building. Creating the default building must not seed its own copy first,
    or adopting the old rows would collide on the (building_id, code) index."""
    mongo_database[Collection.BUILDINGS].delete_many({})
    mongo_database[Collection.SERVICES].delete_many({})
    mongo_database[Collection.SERVICES].insert_one(
        {
            Field.CODE: ServiceCode.ELECTRICITY,
            Field.NAME: "Tien dien",
            "unit_price": LEGACY_ELECTRICITY_PRICE,
            "unit": ServiceUnit.PER_KWH,
            Field.CATEGORY: ServiceCategory.METERED,
            Field.ACTIVE: True,
        }
    )

    default_id = _ensure_default(client)
    portal: Any = client.portal
    portal.call(service_setting_service.ensure_defaults)

    electricity = list(
        mongo_database[Collection.SERVICES].find(
            {Field.BUILDING_ID: default_id, Field.CODE: ServiceCode.ELECTRICITY}
        )
    )
    assert len(electricity) == 1
    assert electricity[0]["unit_price"] == LEGACY_ELECTRICITY_PRICE
    # The rest of the standard list is filled in around the kept row.
    assert mongo_database[Collection.SERVICES].count_documents(
        {Field.BUILDING_ID: default_id, Field.CODE: ServiceCode.WATER}
    ) == 1


def test_ensure_default_is_idempotent(client: TestClient, mongo_database: Any) -> None:
    first = _ensure_default(client)
    elsewhere = str(ObjectId())
    placed = mongo_database[Collection.ROOMS].insert_one(
        {Field.ROOM_NUMBER: "pytest-placed", Field.BUILDING_ID: elsewhere}
    ).inserted_id

    second = _ensure_default(client)

    assert second == first
    assert mongo_database[Collection.BUILDINGS].count_documents({}) == 1
    room = mongo_database[Collection.ROOMS].find_one({Field.ID: placed})
    assert room[Field.BUILDING_ID] == elsewhere
