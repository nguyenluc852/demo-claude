"""Builders for the documents most tests need before they can assert anything."""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

from app.core.constants import PaymentCycle, QueryParam, RoomType, Route
from tests.conftest import API

# A contract that must read as "active" has to end well beyond the 30-day
# expiring window. A literal end date silently crosses that window as the
# calendar moves, so derive it from today instead.
LONG_TERM_END = (datetime.now(UTC) + timedelta(days=365)).strftime("%Y-%m-%dT00:00:00Z")


def create_building(
    client: TestClient, auth: dict[str, str], name: str = "Toa A", **overrides: Any
) -> dict[str, Any]:
    response = client.post(
        f"{API}{Route.BUILDINGS}", json={"name": name, **overrides}, headers=auth
    )
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()["data"]
    return result


def default_building_id(client: TestClient, auth: dict[str, str]) -> str:
    """The building the start-up migration made. Each test starts with exactly
    one, since the buildings collection is wiped before the app starts."""
    response = client.get(f"{API}{Route.BUILDINGS}", headers=auth)
    assert response.status_code == 200, response.text
    building_id: str = response.json()["data"][0]["id"]
    return building_id


def create_room(
    client: TestClient,
    auth: dict[str, str],
    room_number: str = "101",
    building_id: str | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "building_id": building_id or default_building_id(client, auth),
        "room_number": room_number,
        "floor": 1,
        "room_type": RoomType.STUDIO,
        "area": 25.0,
        "base_price": 3_000_000,
        "amenities": ["Dieu hoa"],
        "images": ["https://example.com/room.jpg"],
        **overrides,
    }
    response = client.post(f"{API}{Route.ROOMS}", json=payload, headers=auth)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()["data"]
    return result


def create_contract(
    client: TestClient, auth: dict[str, str], room_id: str, **overrides: Any
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "room_id": room_id,
        "tenant_name": "Nguyen Van A",
        "tenant_id_card": "001234567",
        "tenant_phone": "0912345678",
        "tenant_email": "tenant@example.com",
        "start_date": "2026-01-01T00:00:00Z",
        "end_date": LONG_TERM_END,
        "deposit": 3_000_000,
        "payment_cycle": PaymentCycle.MONTHLY,
        "occupants": 2,
        **overrides,
    }
    response = client.post(f"{API}{Route.CONTRACTS}", json=payload, headers=auth)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()["data"]
    return result


def save_reading(
    client: TestClient,
    auth: dict[str, str],
    room_id: str,
    period: str,
    electric: float | None,
    water: float | None,
) -> Any:
    return client.put(
        f"{API}{Route.METER_DETAIL.format(room_id=room_id)}",
        json={"period": period, "electric_new": electric, "water_new": water},
        headers=auth,
    )


def building_services(
    client: TestClient, auth: dict[str, str], building_id: str
) -> list[dict[str, Any]]:
    """The price list of one building, as staff see it."""
    response = client.get(
        f"{API}{Route.SERVICES}", params={QueryParam.BUILDING_ID: building_id}, headers=auth
    )
    assert response.status_code == 200, response.text
    services: list[dict[str, Any]] = response.json()["data"]
    return services


def set_service_price(
    client: TestClient, auth: dict[str, str], building_id: str, code: str, unit_price: float
) -> None:
    """Reprice one service of one building; every other building keeps its own."""
    service = next(s for s in building_services(client, auth, building_id) if s["code"] == code)
    response = client.patch(
        f"{API}{Route.SERVICE_DETAIL.format(service_id=service['id'])}",
        json={"unit_price": unit_price},
        headers=auth,
    )
    assert response.status_code == 200, response.text
