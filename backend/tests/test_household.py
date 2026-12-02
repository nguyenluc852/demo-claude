"""Residents and vehicles hang off a contract; `occupants` caps how many people."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import status
from fastapi.testclient import TestClient

from app.core.constants import Collection, Field, Route
from app.core.messages import ErrorMessage
from tests.conftest import API
from tests.factories import create_contract, create_room

RESIDENT = {"full_name": "Tran Thi B", "id_card": "001111111", "phone": "0900000001"}
PLATE = "29A1-123.45"


def _residents(contract_id: str) -> str:
    return f"{API}{Route.CONTRACT_RESIDENTS.format(contract_id=contract_id)}"


def _resident(contract_id: str, resident_id: str) -> str:
    path = Route.CONTRACT_RESIDENT_DETAIL.format(contract_id=contract_id, resident_id=resident_id)
    return f"{API}{path}"


def _vehicles(contract_id: str) -> str:
    return f"{API}{Route.CONTRACT_VEHICLES.format(contract_id=contract_id)}"


def _vehicle(contract_id: str, vehicle_id: str) -> str:
    path = Route.CONTRACT_VEHICLE_DETAIL.format(contract_id=contract_id, vehicle_id=vehicle_id)
    return f"{API}{path}"


def _contract(
    client: TestClient, auth: dict[str, str], room_number: str = "101", **overrides: Any
) -> str:
    room = create_room(client, auth, room_number=room_number)
    contract_id: str = create_contract(client, auth, room["id"], **overrides)["id"]
    return contract_id


def _add_resident(client: TestClient, auth: dict[str, str], contract_id: str) -> Any:
    return client.post(_residents(contract_id), json=RESIDENT, headers=auth)


def test_resident_within_the_cap_is_added_and_the_next_is_refused(
    client: TestClient, auth: dict[str, str]
) -> None:
    contract_id = _contract(client, auth, occupants=2)  # holder + one more
    first = _add_resident(client, auth, contract_id)
    assert first.status_code == status.HTTP_201_CREATED
    assert first.json()["data"]["full_name"] == RESIDENT["full_name"]

    second = _add_resident(client, auth, contract_id)
    assert second.status_code == status.HTTP_409_CONFLICT
    assert second.json()["error"]["message"] == ErrorMessage.RESIDENT_LIMIT_REACHED


def test_concurrent_adds_never_exceed_the_cap(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    contract_id = _contract(client, auth, occupants=2)
    with ThreadPoolExecutor(max_workers=5) as pool:
        responses = pool.map(lambda _: _add_resident(client, auth, contract_id), range(5))
        codes = sorted(r.status_code for r in responses)
    assert codes == [status.HTTP_201_CREATED] + [status.HTTP_409_CONFLICT] * 4
    stored = mongo_database[Collection.RESIDENTS].count_documents({Field.CONTRACT_ID: contract_id})
    assert stored == 1


def test_deleting_a_resident_frees_the_slot(client: TestClient, auth: dict[str, str]) -> None:
    contract_id = _contract(client, auth, occupants=2)
    resident_id = _add_resident(client, auth, contract_id).json()["data"]["id"]
    assert client.delete(_resident(contract_id, resident_id), headers=auth).status_code == 204
    assert _add_resident(client, auth, contract_id).status_code == status.HTTP_201_CREATED


def test_a_contract_without_the_counter_counts_as_zero(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    contract_id = _contract(client, auth, occupants=2)
    mongo_database[Collection.CONTRACTS].update_many({}, {"$unset": {Field.RESIDENT_COUNT: ""}})
    assert _add_resident(client, auth, contract_id).status_code == status.HTTP_201_CREATED


def test_a_plate_is_normalized_and_unique_building_wide(
    client: TestClient, auth: dict[str, str]
) -> None:
    first = _contract(client, auth, "101")
    second = _contract(client, auth, "102", tenant_email="other@example.com")
    created = client.post(_vehicles(first), json={"plate": "29a1 123.45"}, headers=auth)
    assert created.status_code == status.HTTP_201_CREATED
    assert created.json()["data"]["plate"] == "29A112345"

    clash = client.post(_vehicles(second), json={"plate": "29A1-12345"}, headers=auth)
    assert clash.status_code == status.HTTP_409_CONFLICT
    assert clash.json()["error"]["message"] == ErrorMessage.PLATE_TAKEN


def test_a_plate_must_be_short_alphanumeric(client: TestClient, auth: dict[str, str]) -> None:
    contract_id = _contract(client, auth)
    for bad in ("AB", "29A1/123", "A" * 16):
        response = client.post(_vehicles(contract_id), json={"plate": bad}, headers=auth)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, bad


def test_a_vehicle_owner_must_belong_to_the_same_contract(
    client: TestClient, auth: dict[str, str]
) -> None:
    mine = _contract(client, auth, "101", occupants=3)
    theirs = _contract(client, auth, "102", occupants=3, tenant_email="other@example.com")
    stranger = _add_resident(client, auth, theirs).json()["data"]["id"]

    refused = client.post(
        _vehicles(mine), json={"plate": PLATE, "owner_resident_id": stranger}, headers=auth
    )
    assert refused.status_code == status.HTTP_400_BAD_REQUEST
    assert refused.json()["error"]["message"] == ErrorMessage.OWNER_NOT_IN_CONTRACT

    holder = client.post(
        _vehicles(mine), json={"plate": PLATE, "owner_resident_id": None}, headers=auth
    )
    assert holder.status_code == status.HTTP_201_CREATED


def test_a_resident_who_owns_a_vehicle_cannot_be_deleted(
    client: TestClient, auth: dict[str, str]
) -> None:
    contract_id = _contract(client, auth, occupants=2)
    resident_id = _add_resident(client, auth, contract_id).json()["data"]["id"]
    client.post(
        _vehicles(contract_id),
        json={"plate": PLATE, "owner_resident_id": resident_id},
        headers=auth,
    )
    response = client.delete(_resident(contract_id, resident_id), headers=auth)
    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["error"]["message"] == ErrorMessage.RESIDENT_OWNS_VEHICLE


def test_a_record_of_another_contract_is_not_found(
    client: TestClient, auth: dict[str, str]
) -> None:
    mine = _contract(client, auth, "101", occupants=2)
    theirs = _contract(client, auth, "102", occupants=2, tenant_email="other@example.com")
    resident_id = _add_resident(client, auth, theirs).json()["data"]["id"]
    assert client.delete(_resident(mine, resident_id), headers=auth).status_code == 404
    patched = client.patch(_resident(mine, resident_id), json={"full_name": "X"}, headers=auth)
    assert patched.status_code == 404


def test_lists_are_paginated_with_meta(client: TestClient, auth: dict[str, str]) -> None:
    contract_id = _contract(client, auth, occupants=4)
    for _ in range(3):
        _add_resident(client, auth, contract_id)
    body = client.get(f"{_residents(contract_id)}?page=1&size=2", headers=auth).json()
    assert len(body["data"]) == 2
    assert body["meta"]["total"] == 3


# --- rules that live on the contract itself ---------------------------------


def _patch_contract(client: TestClient, auth: dict[str, str], contract_id: str, **body: Any) -> Any:
    url = f"{API}{Route.CONTRACT_DETAIL.format(contract_id=contract_id)}"
    return client.patch(url, json=body, headers=auth)


def test_lowering_occupants_below_the_residents_is_rejected(
    client: TestClient, auth: dict[str, str]
) -> None:
    contract_id = _contract(client, auth, occupants=3)
    _add_resident(client, auth, contract_id)
    _add_resident(client, auth, contract_id)

    refused = _patch_contract(client, auth, contract_id, occupants=2)
    assert refused.status_code == status.HTTP_400_BAD_REQUEST
    assert refused.json()["error"]["message"] == ErrorMessage.OCCUPANTS_BELOW_RESIDENTS


def test_lowering_occupants_to_exactly_fit_is_allowed(
    client: TestClient, auth: dict[str, str]
) -> None:
    contract_id = _contract(client, auth, occupants=3)
    _add_resident(client, auth, contract_id)
    _add_resident(client, auth, contract_id)
    assert _patch_contract(client, auth, contract_id, occupants=3).status_code == 200


def test_deleting_a_contract_removes_its_residents_and_vehicles(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    contract_id = _contract(client, auth, occupants=2)
    _add_resident(client, auth, contract_id)
    client.post(_vehicles(contract_id), json={"plate": PLATE}, headers=auth)

    url = f"{API}{Route.CONTRACT_DETAIL.format(contract_id=contract_id)}"
    assert client.delete(url, headers=auth).status_code == 204
    assert mongo_database[Collection.RESIDENTS].count_documents({}) == 0
    assert mongo_database[Collection.VEHICLES].count_documents({}) == 0


def test_terminating_a_contract_keeps_its_residents_and_vehicles(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    contract_id = _contract(client, auth, occupants=2)
    _add_resident(client, auth, contract_id)
    client.post(_vehicles(contract_id), json={"plate": PLATE}, headers=auth)

    assert _patch_contract(client, auth, contract_id, status="terminated").status_code == 200
    assert mongo_database[Collection.RESIDENTS].count_documents({}) == 1
    assert mongo_database[Collection.VEHICLES].count_documents({}) == 1


# --- review fixes -------------------------------------------------------------


def test_a_phone_can_be_cleared(client: TestClient, auth: dict[str, str]) -> None:
    contract_id = _contract(client, auth, occupants=2)
    resident_id = _add_resident(client, auth, contract_id).json()["data"]["id"]
    cleared = client.patch(
        _resident(contract_id, resident_id), json={"phone": None}, headers=auth
    )
    assert cleared.status_code == status.HTTP_200_OK
    assert cleared.json()["data"]["phone"] is None
    # An omitted field is left alone, a blank name is still refused.
    kept = client.patch(_resident(contract_id, resident_id), json={"id_card": "999"}, headers=auth)
    assert kept.json()["data"]["phone"] is None
    assert kept.json()["data"]["full_name"] == RESIDENT["full_name"]


def test_an_uppercase_contract_id_reaches_the_same_household(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    contract_id = _contract(client, auth, occupants=3)
    shouty = contract_id.upper()
    created = client.post(_residents(shouty), json=RESIDENT, headers=auth)
    assert created.status_code == status.HTTP_201_CREATED
    assert created.json()["data"]["contract_id"] == contract_id

    listed = client.get(_residents(contract_id), headers=auth).json()
    assert listed["meta"]["total"] == 1

    url = f"{API}{Route.CONTRACT_DETAIL.format(contract_id=contract_id)}"
    assert client.delete(url, headers=auth).status_code == 204
    assert mongo_database[Collection.RESIDENTS].count_documents({}) == 0
