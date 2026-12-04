"""The tenant side: same data, but only their own contract, and never `occupants`."""

from typing import Any

from fastapi import status
from fastapi.testclient import TestClient

from app.core.constants import AuthScheme, Collection, ContractStatus, Field, Header, Route
from app.core.messages import ErrorMessage
from app.schemas.household import ResidentInput, ResidentUpdate, VehicleInput, VehicleUpdate
from tests.conftest import API
from tests.factories import create_contract, create_room

PHONE = "0912345678"  # the factory's default tenant phone, which is the first password
RESIDENT = {"full_name": "Tran Thi B", "id_card": "001111111"}
PLATE = "29A1-123.45"


def _tenant(
    client: TestClient, mongo_database: Any, auth: dict[str, str], email: str, room: str
) -> tuple[dict[str, str], str]:
    """Sign a contract and log its tenant in; returns (auth header, contract id)."""
    room_doc = create_room(client, auth, room_number=room)
    contract = create_contract(client, auth, room_doc["id"], tenant_email=email, occupants=3)
    mongo_database[Collection.USERS].update_one(
        {Field.EMAIL: email}, {"$set": {"email_verified": True}}
    )
    login = client.post(f"{API}{Route.AUTH_LOGIN}", json={"email": email, "password": PHONE})
    token = login.json()["data"]["access_token"]
    return {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}, contract["id"]


def _url(route: str, **ids: str) -> str:
    return f"{API}{route.format(**ids)}"


def test_a_tenant_manages_their_own_household(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, contract_id = _tenant(client, mongo_database, auth, "a@example.com", "101")
    created = client.post(_url(Route.TENANT_RESIDENTS), json=RESIDENT, headers=tenant)
    assert created.status_code == status.HTTP_201_CREATED
    resident_id = created.json()["data"]["id"]
    assert created.json()["data"]["contract_id"] == contract_id

    listed = client.get(_url(Route.TENANT_RESIDENTS), headers=tenant).json()
    assert [row["id"] for row in listed["data"]] == [resident_id]

    bike = client.post(
        _url(Route.TENANT_VEHICLES),
        json={"plate": PLATE, "owner_resident_id": resident_id},
        headers=tenant,
    )
    assert bike.status_code == status.HTTP_201_CREATED

    renamed = client.patch(
        _url(Route.TENANT_RESIDENT_DETAIL, resident_id=resident_id),
        json={"full_name": "Tran Thi C"},
        headers=tenant,
    )
    assert renamed.json()["data"]["full_name"] == "Tran Thi C"

    vehicle_id = bike.json()["data"]["id"]
    gone = client.delete(_url(Route.TENANT_VEHICLE_DETAIL, vehicle_id=vehicle_id), headers=tenant)
    assert gone.status_code == status.HTTP_204_NO_CONTENT


def test_a_tenant_cannot_touch_another_contracts_records(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    alice, _ = _tenant(client, mongo_database, auth, "a@example.com", "101")
    bob, bob_contract = _tenant(client, mongo_database, auth, "b@example.com", "102")
    made = client.post(_url(Route.TENANT_RESIDENTS), json=RESIDENT, headers=bob)
    bobs = made.json()["data"]["id"]
    bike = client.post(_url(Route.TENANT_VEHICLES), json={"plate": PLATE}, headers=bob)
    bike_id = bike.json()["data"]["id"]

    assert client.get(_url(Route.TENANT_RESIDENTS), headers=alice).json()["data"] == []
    one = _url(Route.TENANT_RESIDENT_DETAIL, resident_id=bobs)
    assert client.delete(one, headers=alice).status_code == status.HTTP_404_NOT_FOUND
    patched = client.patch(one, json={"full_name": "X"}, headers=alice)
    assert patched.status_code == status.HTTP_404_NOT_FOUND
    two = _url(Route.TENANT_VEHICLE_DETAIL, vehicle_id=bike_id)
    assert client.delete(two, headers=alice).status_code == status.HTTP_404_NOT_FOUND
    # Bob's data is untouched.
    still = client.get(_url(Route.TENANT_RESIDENTS), headers=bob).json()["data"]
    assert [row["contract_id"] for row in still] == [bob_contract]


def test_a_tenant_cannot_change_occupants_or_pick_the_contract(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    alice, alice_contract = _tenant(client, mongo_database, auth, "a@example.com", "101")
    _, bob_contract = _tenant(client, mongo_database, auth, "b@example.com", "102")
    sneaky = {**RESIDENT, "occupants": 99, "contract_id": bob_contract}
    created = client.post(_url(Route.TENANT_RESIDENTS), json=sneaky, headers=alice)
    assert created.status_code == status.HTTP_201_CREATED
    assert created.json()["data"]["contract_id"] == alice_contract

    contracts = mongo_database[Collection.CONTRACTS]
    assert {doc["occupants"] for doc in contracts.find()} == {3}


def test_a_tenant_cannot_change_electric_vehicles(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    """Like `occupants`, the EV count is billed, so only staff set it."""
    alice, contract_id = _tenant(client, mongo_database, auth, "a@example.com", "101")

    refused = client.patch(
        _url(Route.CONTRACT_DETAIL, contract_id=contract_id),
        json={Field.ELECTRIC_VEHICLES: 5},
        headers=alice,
    )
    assert refused.status_code == status.HTTP_403_FORBIDDEN

    # The self-service bodies have no such field, so it cannot ride along either.
    for schema in (ResidentInput, ResidentUpdate, VehicleInput, VehicleUpdate):
        assert Field.ELECTRIC_VEHICLES not in schema.model_fields, schema.__name__
    sneaky = {**RESIDENT, Field.ELECTRIC_VEHICLES: 5}
    assert client.post(_url(Route.TENANT_RESIDENTS), json=sneaky, headers=alice).status_code == 201
    contract = mongo_database[Collection.CONTRACTS].find_one({})
    assert contract.get(Field.ELECTRIC_VEHICLES, 0) == 0


def test_a_tenant_is_blocked_on_a_terminated_contract_but_staff_can_still_clear_a_plate(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, contract_id = _tenant(client, mongo_database, auth, "a@example.com", "101")
    bike = client.post(_url(Route.TENANT_VEHICLES), json={"plate": PLATE}, headers=tenant)
    vehicle_id = bike.json()["data"]["id"]
    ended = client.patch(
        _url(Route.CONTRACT_DETAIL, contract_id=contract_id),
        json={"status": ContractStatus.TERMINATED},
        headers=auth,
    )
    assert ended.status_code == status.HTTP_200_OK

    blocked = client.post(_url(Route.TENANT_VEHICLES), json={"plate": "30B2-99999"}, headers=tenant)
    assert blocked.status_code == status.HTTP_403_FORBIDDEN
    assert blocked.json()["error"]["message"] == ErrorMessage.CONTRACT_NOT_EDITABLE
    # Reading stays open.
    assert client.get(_url(Route.TENANT_VEHICLES), headers=tenant).status_code == status.HTTP_200_OK

    freed = client.delete(
        _url(Route.CONTRACT_VEHICLE_DETAIL, contract_id=contract_id, vehicle_id=vehicle_id),
        headers=auth,
    )
    assert freed.status_code == status.HTTP_204_NO_CONTENT


def test_roles_are_enforced_on_both_sides(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, contract_id = _tenant(client, mongo_database, auth, "a@example.com", "101")
    assert client.get(_url(Route.TENANT_RESIDENTS)).status_code == status.HTTP_401_UNAUTHORIZED
    # A tenant cannot use the staff routes, even for their own contract.
    staff_url = _url(Route.CONTRACT_RESIDENTS, contract_id=contract_id)
    assert client.get(staff_url, headers=tenant).status_code == status.HTTP_403_FORBIDDEN
    # Staff are not tenants: no contract is bound to them.
    assert client.get(_url(Route.TENANT_RESIDENTS), headers=auth).status_code == 403
