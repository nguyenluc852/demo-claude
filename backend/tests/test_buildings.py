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
    QueryParam,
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
from tests.factories import create_building, create_room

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


# --- ids arrive in any hex case; they must be stored and compared canonically ---


def test_uppercase_building_id_cannot_delete_a_building_that_has_rooms(
    client: TestClient, auth: dict[str, str]
) -> None:
    building = create_building(client, auth, "Toa B")
    create_room(client, auth, "101", building_id=building["id"])

    refused = client.delete(
        f"{API}{Route.BUILDING_DETAIL.format(building_id=building['id'].upper())}",
        headers=auth,
    )

    assert refused.status_code == 409
    assert refused.json()["error"]["message"] == ErrorMessage.BUILDING_HAS_ROOMS


def test_room_created_with_uppercase_building_id_is_stored_canonically(
    client: TestClient, auth: dict[str, str]
) -> None:
    building = create_building(client, auth, "Toa B")

    room = create_room(client, auth, "101", building_id=building["id"].upper())

    assert room["building_id"] == building["id"]
    for scope in (building["id"], building["id"].upper()):
        listed = client.get(
            f"{API}{Route.ROOMS}", params={QueryParam.BUILDING_ID: scope}, headers=auth
        ).json()["data"]
        assert [r["id"] for r in listed] == [room["id"]]


def test_service_created_with_uppercase_building_id_is_stored_canonically(
    client: TestClient, auth: dict[str, str]
) -> None:
    building = create_building(client, auth, "Toa B")

    response = client.post(
        f"{API}{Route.SERVICES}",
        json={
            "building_id": building["id"].upper(),
            "code": "pytest_parking",
            "name": "Gui xe",
            "unit_price": 1000,
            "unit": ServiceUnit.PER_MONTH,
            "category": ServiceCategory.FIXED,
        },
        headers=auth,
    )

    assert response.status_code == 201, response.text
    assert response.json()["data"]["building_id"] == building["id"]


# --- building names ---


def test_building_name_must_not_be_blank(client: TestClient, auth: dict[str, str]) -> None:
    for name in ("", "   "):
        response = client.post(f"{API}{Route.BUILDINGS}", json={"name": name}, headers=auth)
        assert response.status_code == 422
    building = create_building(client, auth, "Toa B")
    blank = client.put(
        f"{API}{Route.BUILDING_DETAIL.format(building_id=building['id'])}",
        json={"name": "   "},
        headers=auth,
    )
    assert blank.status_code == 422


def test_building_name_is_unique_ignoring_case_and_padding(
    client: TestClient, auth: dict[str, str]
) -> None:
    create_building(client, auth, "Toa B")

    for clash in ("toa b", "  TOA B  "):
        response = client.post(f"{API}{Route.BUILDINGS}", json={"name": clash}, headers=auth)
        assert response.status_code == 409
        assert response.json()["error"]["message"] == ErrorMessage.BUILDING_NAME_TAKEN

    other = create_building(client, auth, "Toa C")
    renamed = client.put(
        f"{API}{Route.BUILDING_DETAIL.format(building_id=other['id'])}",
        json={"name": "TOA b"},
        headers=auth,
    )
    assert renamed.status_code == 409
    assert renamed.json()["error"]["message"] == ErrorMessage.BUILDING_NAME_TAKEN


def test_renaming_a_building_to_its_own_name_is_not_a_clash(
    client: TestClient, auth: dict[str, str]
) -> None:
    building = create_building(client, auth, "Toa B")

    response = client.put(
        f"{API}{Route.BUILDING_DETAIL.format(building_id=building['id'])}",
        json={"name": "  toa b ", "address": "1 Le Loi"},
        headers=auth,
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"]["name"] == "toa b"
