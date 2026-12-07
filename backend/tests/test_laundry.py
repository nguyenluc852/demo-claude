"""The shared washing machine: a per-room fixed fee billed only to contracts that tick it."""

from typing import Any

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.core.constants import (
    Collection,
    Field,
    QueryParam,
    Route,
    ServiceCategory,
    ServiceCode,
    ServiceUnit,
)
from app.services.service_setting import service_applies
from tests.conftest import API
from tests.factories import (
    building_services,
    create_contract,
    create_room,
    default_building_id,
    save_reading,
)

PERIOD = "2026-08"
LAUNDRY_PRICE = 100_000


def _contract_url(contract_id: str) -> str:
    return f"{API}{Route.CONTRACT_DETAIL.format(contract_id=contract_id)}"


def _invoice_for(
    client: TestClient, auth: dict[str, str], period: str, room_id: str
) -> dict[str, Any]:
    response = client.get(
        f"{API}{Route.INVOICES}", params={QueryParam.PERIOD: period}, headers=auth
    )
    [invoice] = [i for i in response.json()["data"] if i[Field.ROOM_ID] == room_id]
    result: dict[str, Any] = invoice
    return result


def _laundry_lines(invoice: dict[str, Any]) -> list[dict[str, Any]]:
    return [line for line in invoice["lines"] if line["code"] == ServiceCode.LAUNDRY]


def _billed_invoice(
    client: TestClient,
    auth: dict[str, str],
    *,
    uses_laundry: bool,
    room_number: str = "101",
    email: str = "tenant@example.com",
) -> dict[str, Any]:
    room = create_room(client, auth, room_number)
    create_contract(
        client, auth, room["id"], tenant_email=email, **{Field.USES_LAUNDRY: uses_laundry}
    )
    saved = save_reading(client, auth, room["id"], PERIOD, 150, 12)
    assert saved.status_code == 200, saved.text
    return _invoice_for(client, auth, PERIOD, room["id"])


def test_default_laundry_service_exists_per_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    services = building_services(client, auth, default_building_id(client, auth))
    [laundry] = [s for s in services if s["code"] == ServiceCode.LAUNDRY]
    assert laundry["unit_price"] == LAUNDRY_PRICE
    assert laundry["unit"] == ServiceUnit.PER_ROOM
    assert laundry["category"] == ServiceCategory.FIXED
    assert laundry["active"] is True


def test_invoice_has_laundry_line_only_when_ticked(
    client: TestClient, auth: dict[str, str]
) -> None:
    ticked = _billed_invoice(client, auth, uses_laundry=True)
    [line] = _laundry_lines(ticked)
    assert line["quantity"] == 1
    assert line["unit_price"] == LAUNDRY_PRICE
    assert line["amount"] == LAUNDRY_PRICE

    unticked = _billed_invoice(
        client, auth, uses_laundry=False, room_number="102", email="other@example.com"
    )
    assert _laundry_lines(unticked) == []
    assert ticked["total"] == unticked["total"] + LAUNDRY_PRICE


def test_contract_defaults_to_no_laundry(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth)
    contract = create_contract(client, auth, room["id"])
    assert contract[Field.USES_LAUNDRY] is False


def test_untick_is_saved(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth)
    contract = create_contract(client, auth, room["id"], **{Field.USES_LAUNDRY: True})
    assert contract[Field.USES_LAUNDRY] is True

    response = client.patch(
        _contract_url(contract["id"]), json={Field.USES_LAUNDRY: False}, headers=auth
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"][Field.USES_LAUNDRY] is False

    reread = client.get(_contract_url(contract["id"]), headers=auth)
    assert reread.json()["data"][Field.USES_LAUNDRY] is False


def test_legacy_contract_without_field_reads_false(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    room = create_room(client, auth)
    contract = create_contract(client, auth, room["id"], **{Field.USES_LAUNDRY: True})
    mongo_database[Collection.CONTRACTS].update_one(
        {Field.ID: ObjectId(contract["id"])}, {"$unset": {Field.USES_LAUNDRY: ""}}
    )

    reread = client.get(_contract_url(contract["id"]), headers=auth)
    assert reread.status_code == 200, reread.text
    assert reread.json()["data"][Field.USES_LAUNDRY] is False

    save_reading(client, auth, room["id"], PERIOD, 150, 12)
    assert _laundry_lines(_invoice_for(client, auth, PERIOD, room["id"])) == []


def test_inactive_laundry_service_adds_no_line(
    client: TestClient, auth: dict[str, str]
) -> None:
    services = building_services(client, auth, default_building_id(client, auth))
    laundry = next(s for s in services if s["code"] == ServiceCode.LAUNDRY)
    switched_off = client.patch(
        f"{API}{Route.SERVICE_DETAIL.format(service_id=laundry['id'])}",
        json={Field.ACTIVE: False},
        headers=auth,
    )
    assert switched_off.status_code == 200, switched_off.text

    invoice = _billed_invoice(client, auth, uses_laundry=True)
    assert _laundry_lines(invoice) == []


def test_final_invoice_prorates_laundry(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth)
    contract = create_contract(client, auth, room["id"], **{Field.USES_LAUNDRY: True})

    response = client.post(
        f"{API}{Route.CONTRACT_FINAL_INVOICE.format(contract_id=contract['id'])}",
        # 2026-06 has 30 days: moving out on the 15th bills half the month.
        json={"move_out_date": "2026-06-15", "electric_new": 100, "water_new": 10},
        headers=auth,
    )
    assert response.status_code == 201, response.text
    invoice = response.json()["data"]
    assert invoice["days_stayed"] == 15
    assert invoice["days_in_period"] == 30
    [line] = _laundry_lines(invoice)
    assert line["unit_price"] == LAUNDRY_PRICE
    assert line["quantity"] == 1
    assert line["amount"] == LAUNDRY_PRICE // 2


@pytest.mark.parametrize(
    ("code", "unit", "electric_vehicles", "uses_laundry", "expected"),
    [
        (ServiceCode.EV_CHARGING, ServiceUnit.PER_EV, 0, False, False),
        (ServiceCode.EV_CHARGING, ServiceUnit.PER_EV, 0, True, False),
        (ServiceCode.EV_CHARGING, ServiceUnit.PER_EV, 2, False, True),
        (ServiceCode.LAUNDRY, ServiceUnit.PER_ROOM, 0, False, False),
        (ServiceCode.LAUNDRY, ServiceUnit.PER_ROOM, 2, False, False),
        (ServiceCode.LAUNDRY, ServiceUnit.PER_ROOM, 0, True, True),
        (ServiceCode.INTERNET, ServiceUnit.PER_ROOM, 0, False, True),
        (ServiceCode.ELECTRICITY, ServiceUnit.PER_KWH, 0, False, True),
        (ServiceCode.SANITATION, ServiceUnit.PER_MONTH, 2, True, True),
    ],
)
def test_service_applies_rules(
    code: str, unit: str, electric_vehicles: int, uses_laundry: bool, expected: bool
) -> None:
    assert (
        service_applies(
            code, unit, electric_vehicles=electric_vehicles, uses_laundry=uses_laundry
        )
        is expected
    )
