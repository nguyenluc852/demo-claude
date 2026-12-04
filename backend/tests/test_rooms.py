from typing import Any

from bson import ObjectId
from fastapi.testclient import TestClient

from app.core.constants import ContractStatus, Field, QueryParam, RoomStatus, Route
from app.core.messages import ErrorCode, ErrorMessage
from tests.conftest import API
from tests.factories import create_building, create_contract, create_room, save_reading

ROOM_BODY: dict[str, Any] = {
    "room_number": "201",
    "floor": 2,
    "room_type": "studio",
    "area": 20.0,
    "base_price": 2_000_000,
}


def test_create_and_read_room(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth)
    response = client.get(f"{API}{Route.ROOM_DETAIL.format(room_id=room['id'])}", headers=auth)
    assert response.status_code == 200
    assert response.json()["data"]["room_number"] == "101"
    assert response.json()["data"]["status"] == RoomStatus.AVAILABLE


def test_room_number_must_be_unique(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth, room_number="201")
    response = client.post(
        f"{API}{Route.ROOMS}",
        json={**ROOM_BODY, Field.BUILDING_ID: room[Field.BUILDING_ID]},
        headers=auth,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == ErrorCode.CONFLICT


def test_update_replaces_the_image_gallery(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth)
    images = ["https://example.com/a.jpg", "https://example.com/b.jpg"]
    response = client.patch(
        f"{API}{Route.ROOM_DETAIL.format(room_id=room['id'])}",
        json={"images": images},
        headers=auth,
    )
    assert response.status_code == 200
    assert response.json()["data"]["images"] == images


def test_unknown_id_reads_as_not_found(client: TestClient, auth: dict[str, str]) -> None:
    response = client.get(f"{API}{Route.ROOM_DETAIL.format(room_id='not-an-id')}", headers=auth)
    assert response.status_code == 404


def test_occupied_room_cannot_be_deleted(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    response = client.delete(
        f"{API}{Route.ROOM_DETAIL.format(room_id=room['id'])}", headers=auth
    )
    assert response.status_code == 409


def test_grid_carries_the_current_tenant(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    response = client.get(f"{API}{Route.ROOMS_GRID}", headers=auth)
    assert response.status_code == 200
    entry = response.json()["data"][0]
    assert entry["status"] == RoomStatus.OCCUPIED
    assert entry["occupancy"]["tenant_name"] == "Nguyen Van A"


def _numbers(response: Any) -> list[str]:
    assert response.status_code == 200, response.text
    return sorted(row[Field.ROOM_NUMBER] for row in response.json()["data"])


def test_same_room_number_in_two_buildings_is_allowed(
    client: TestClient, auth: dict[str, str]
) -> None:
    first = create_building(client, auth, name="Toa A")
    second = create_building(client, auth, name="Toa B")
    in_a = create_room(client, auth, room_number="101", building_id=first["id"])
    in_b = create_room(client, auth, room_number="101", building_id=second["id"])
    assert in_a[Field.BUILDING_ID] == first["id"]
    assert in_b[Field.BUILDING_ID] == second["id"]

    again = client.post(
        f"{API}{Route.ROOMS}",
        json={**ROOM_BODY, Field.ROOM_NUMBER: "101", Field.BUILDING_ID: first["id"]},
        headers=auth,
    )
    assert again.status_code == 409
    assert again.json()["error"]["message"] == ErrorMessage.ROOM_NUMBER_TAKEN


def test_renumbering_checks_only_the_rooms_own_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    other = create_building(client, auth, name="Toa B")
    create_room(client, auth, room_number="101", building_id=other["id"])
    create_room(client, auth, room_number="102")
    room = create_room(client, auth, room_number="103")
    detail = f"{API}{Route.ROOM_DETAIL.format(room_id=room['id'])}"

    # "101" lives in the other building only, so it is free here.
    assert client.patch(detail, json={Field.ROOM_NUMBER: "101"}, headers=auth).status_code == 200
    taken = client.patch(detail, json={Field.ROOM_NUMBER: "102"}, headers=auth)
    assert taken.status_code == 409
    # Moving into the other building collides with its own "101".
    moved = client.patch(detail, json={Field.BUILDING_ID: other["id"]}, headers=auth)
    assert moved.status_code == 409
    assert moved.json()["error"]["message"] == ErrorMessage.ROOM_NUMBER_TAKEN


def test_room_creation_needs_an_existing_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    for unknown in (str(ObjectId()), "not-an-id"):
        response = client.post(
            f"{API}{Route.ROOMS}",
            json={**ROOM_BODY, Field.BUILDING_ID: unknown},
            headers=auth,
        )
        assert response.status_code == 404
        assert response.json()["error"]["message"] == ErrorMessage.BUILDING_NOT_FOUND


def test_room_creation_needs_a_building(client: TestClient, auth: dict[str, str]) -> None:
    response = client.post(f"{API}{Route.ROOMS}", json=ROOM_BODY, headers=auth)
    assert response.status_code == 422


def test_room_list_and_grid_filter_by_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    first = create_building(client, auth, name="Toa A")
    second = create_building(client, auth, name="Toa B")
    create_room(client, auth, room_number="101", building_id=first["id"])
    create_room(client, auth, room_number="102", building_id=first["id"])
    create_room(client, auth, room_number="201", building_id=second["id"])

    for route in (Route.ROOMS, Route.ROOMS_GRID):
        url = f"{API}{route}"
        only_a = client.get(url, params={QueryParam.BUILDING_ID: first["id"]}, headers=auth)
        assert _numbers(only_a) == ["101", "102"], route
        assert only_a.json()["meta"]["total"] == 2, route
        only_b = client.get(url, params={QueryParam.BUILDING_ID: second["id"]}, headers=auth)
        assert _numbers(only_b) == ["201"], route
        assert _numbers(client.get(url, headers=auth)) == ["101", "102", "201"], route


def test_room_building_cannot_change_once_it_had_a_contract(
    client: TestClient, auth: dict[str, str]
) -> None:
    other = create_building(client, auth, name="Toa B")
    room = create_room(client, auth)
    contract = create_contract(client, auth, room["id"])
    # Ended leases count too: their invoices still carry the old building.
    ended = client.patch(
        f"{API}{Route.CONTRACT_DETAIL.format(contract_id=contract['id'])}",
        json={Field.STATUS: ContractStatus.TERMINATED},
        headers=auth,
    )
    assert ended.status_code == 200

    response = client.patch(
        f"{API}{Route.ROOM_DETAIL.format(room_id=room['id'])}",
        json={Field.BUILDING_ID: other["id"]},
        headers=auth,
    )
    assert response.status_code == 409
    assert response.json()["error"]["message"] == ErrorMessage.ROOM_BUILDING_LOCKED


def test_room_without_a_contract_can_move_to_an_existing_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    other = create_building(client, auth, name="Toa B")
    room = create_room(client, auth)
    detail = f"{API}{Route.ROOM_DETAIL.format(room_id=room['id'])}"

    missing = client.patch(detail, json={Field.BUILDING_ID: str(ObjectId())}, headers=auth)
    assert missing.status_code == 404
    moved = client.patch(detail, json={Field.BUILDING_ID: other["id"]}, headers=auth)
    assert moved.status_code == 200
    assert moved.json()["data"][Field.BUILDING_ID] == other["id"]


def test_public_rooms_show_the_building_name(client: TestClient, auth: dict[str, str]) -> None:
    other = create_building(client, auth, name="Toa B")
    create_room(client, auth, room_number="101")
    create_room(client, auth, room_number="101", building_id=other["id"])

    response = client.get(f"{API}{Route.PUBLIC_ROOMS}")
    assert response.status_code == 200
    rows = response.json()["data"]
    assert sorted(row["building_name"] for row in rows) == sorted(
        [row["name"] for row in client.get(f"{API}{Route.BUILDINGS}", headers=auth).json()["data"]]
    )
    assert all(Field.BUILDING_ID not in row for row in rows)


def test_room_building_stays_locked_after_its_contract_is_deleted(
    client: TestClient, auth: dict[str, str]
) -> None:
    """The invoice outlives the contract and still carries the old building."""
    other = create_building(client, auth, name="Toa B")
    room = create_room(client, auth)
    contract = create_contract(client, auth, room["id"])
    assert save_reading(client, auth, room["id"], "2026-08", 150, 12).status_code == 200
    deleted = client.delete(
        f"{API}{Route.CONTRACT_DETAIL.format(contract_id=contract['id'])}", headers=auth
    )
    assert deleted.status_code == 204

    response = client.patch(
        f"{API}{Route.ROOM_DETAIL.format(room_id=room['id'])}",
        json={Field.BUILDING_ID: other["id"]},
        headers=auth,
    )
    assert response.status_code == 409
    assert response.json()["error"]["message"] == ErrorMessage.ROOM_BUILDING_LOCKED
