"""GET /tenant/services: the price list that applies to the tenant's own contract."""

from typing import Any

from fastapi import status
from fastapi.testclient import TestClient

from app.core.constants import (
    AuthScheme,
    Collection,
    Field,
    Header,
    Route,
    ServiceCode,
    ServiceUnit,
)
from app.core.messages import ErrorMessage
from tests.conftest import API
from tests.factories import (
    building_services,
    create_building,
    create_contract,
    create_room,
    set_service_price,
)

PHONE = "0912345678"  # the factory's default tenant phone, which is the first password
URL = f"{API}{Route.TENANT_SERVICES}"
# The default list's fixed services without a constant of their own.
SECURITY = "security"


def _tenant(
    client: TestClient,
    mongo_database: Any,
    auth: dict[str, str],
    email: str = "tenant@example.com",
    room_number: str = "101",
    building_id: str | None = None,
    **contract: Any,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Sign a contract and log its tenant in; returns (auth header, contract)."""
    room = create_room(client, auth, room_number=room_number, building_id=building_id)
    signed = create_contract(client, auth, room["id"], tenant_email=email, **contract)
    mongo_database[Collection.USERS].update_one(
        {Field.EMAIL: email}, {"$set": {"email_verified": True}}
    )
    login = client.post(f"{API}{Route.AUTH_LOGIN}", json={"email": email, "password": PHONE})
    token = login.json()["data"]["access_token"]
    return {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}, signed


def _services(client: TestClient, headers: dict[str, str]) -> list[dict[str, Any]]:
    response = client.get(URL, headers=headers)
    assert response.status_code == status.HTTP_200_OK, response.text
    body = response.json()
    assert body["meta"]["total"] == len(body["data"])
    services: list[dict[str, Any]] = body["data"]
    return services


def _by_code(services: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {s["code"]: s for s in services}


def test_tenant_sees_services_that_apply(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    headers, _ = _tenant(client, mongo_database, auth)
    services = _services(client, headers)
    codes = {s["code"] for s in services}

    assert {
        ServiceCode.ELECTRICITY,
        ServiceCode.WATER,
        ServiceCode.INTERNET,
        ServiceCode.SANITATION,
        SECURITY,
    } <= codes
    assert ServiceCode.EV_CHARGING not in codes
    assert ServiceCode.LAUNDRY not in codes
    # Metered first, then by name; no internal fields leak.
    assert {s["code"] for s in services[:2]} == {ServiceCode.ELECTRICITY, ServiceCode.WATER}
    fixed = [s["name"] for s in services[2:]]
    assert fixed == sorted(fixed)
    assert set(services[0]) == {"code", "name", "unit_price", "unit", "category"}


def test_tenant_sees_laundry_when_ticked_and_ev_when_has_vehicle(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    headers, _ = _tenant(
        client, mongo_database, auth, uses_laundry=True, electric_vehicles=1
    )
    services = _by_code(_services(client, headers))

    assert services[ServiceCode.LAUNDRY]["unit_price"] == 100_000
    assert services[ServiceCode.LAUNDRY]["unit"] == ServiceUnit.PER_ROOM
    assert ServiceCode.EV_CHARGING in services


def test_tenant_sees_updated_price(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    headers, contract = _tenant(client, mongo_database, auth)
    set_service_price(client, auth, contract["building_id"], ServiceCode.ELECTRICITY, 4_200)

    services = _by_code(_services(client, headers))
    assert services[ServiceCode.ELECTRICITY]["unit_price"] == 4_200


def test_tenant_does_not_see_other_building_prices(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    first, contract_a = _tenant(client, mongo_database, auth, "a@example.com", "101")
    building_b = create_building(client, auth, name="Toa B")
    second, _ = _tenant(
        client, mongo_database, auth, "b@example.com", "201", building_id=building_b["id"]
    )
    set_service_price(client, auth, contract_a["building_id"], ServiceCode.ELECTRICITY, 3_000)
    set_service_price(client, auth, building_b["id"], ServiceCode.ELECTRICITY, 4_000)

    assert _by_code(_services(client, first))[ServiceCode.ELECTRICITY]["unit_price"] == 3_000
    services_b = _services(client, second)
    assert [s for s in services_b if s["code"] == ServiceCode.ELECTRICITY] == [
        _by_code(services_b)[ServiceCode.ELECTRICITY]
    ]
    assert _by_code(services_b)[ServiceCode.ELECTRICITY]["unit_price"] == 4_000


def test_inactive_service_hidden(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    headers, contract = _tenant(client, mongo_database, auth, uses_laundry=True)
    for service in building_services(client, auth, contract["building_id"]):
        if service["code"] in (ServiceCode.INTERNET, ServiceCode.LAUNDRY):
            response = client.patch(
                f"{API}{Route.SERVICE_DETAIL.format(service_id=service['id'])}",
                json={"active": False},
                headers=auth,
            )
            assert response.status_code == status.HTTP_200_OK, response.text

    codes = {s["code"] for s in _services(client, headers)}
    assert ServiceCode.INTERNET not in codes
    assert ServiceCode.LAUNDRY not in codes


def test_contract_without_building_gets_empty_list(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    """Very old contracts were signed before buildings existed."""
    headers, contract = _tenant(client, mongo_database, auth)
    mongo_database[Collection.CONTRACTS].update_many({}, {"$unset": {Field.BUILDING_ID: ""}})
    detail = client.get(
        f"{API}{Route.CONTRACT_DETAIL.format(contract_id=contract['id'])}", headers=auth
    )
    assert detail.json()["data"]["building_id"] is None

    assert _services(client, headers) == []


def test_tenant_services_auth(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    assert client.get(URL).status_code == status.HTTP_401_UNAUTHORIZED
    assert client.get(URL, headers=auth).status_code == status.HTTP_403_FORBIDDEN

    headers, _ = _tenant(client, mongo_database, auth)
    mongo_database[Collection.USERS].update_one(
        {Field.EMAIL: "tenant@example.com"}, {"$set": {Field.CONTRACT_ID: None}}
    )
    response = client.get(URL, headers=headers)
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["error"]["message"] == ErrorMessage.TENANT_NO_CONTRACT
