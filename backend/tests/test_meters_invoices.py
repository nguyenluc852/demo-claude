"""The meter-to-invoice pipeline: the calculation the whole system hangs on."""

from typing import Any

from bson import ObjectId
from fastapi.testclient import TestClient

from app.common.periods import current_period
from app.core.constants import (
    Collection,
    Field,
    InvoiceStatus,
    MeterFilter,
    QueryParam,
    Route,
    ServiceCode,
    ServiceUnit,
)
from app.core.messages import ErrorCode
from tests.conftest import API
from tests.factories import (
    create_building,
    create_contract,
    create_room,
    save_reading,
    set_service_price,
)

PERIOD = "2026-08"
NEXT_PERIOD = "2026-09"

# Rent 3,000,000 + 150kWh x 3,500 + 12m3 x 25,000 + 100,000 + 50,000 + 30,000
EXPECTED_TOTAL = 4_005_000


def _occupied_room(client: TestClient, auth: dict[str, str]) -> str:
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    room_id: str = room["id"]
    return room_id


def test_grid_lists_every_occupied_room(client: TestClient, auth: dict[str, str]) -> None:
    _occupied_room(client, auth)
    response = client.get(f"{API}{Route.METERS}", headers=auth)
    assert response.status_code == 200
    row = response.json()["data"][0]
    assert row["tenant_name"] == "Nguyen Van A"
    assert row["electric_new"] is None


def test_a_vacant_room_has_no_meter_row(client: TestClient, auth: dict[str, str]) -> None:
    create_room(client, auth)
    response = client.get(f"{API}{Route.METERS}", headers=auth)
    assert response.json()["data"] == []


def test_saving_both_meters_issues_the_invoice(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id = _occupied_room(client, auth)
    response = save_reading(client, auth, room_id, PERIOD, 150, 12)
    assert response.status_code == 200
    assert response.json()["data"]["invoice_id"]

    invoices = client.get(f"{API}{Route.INVOICES}", headers=auth).json()["data"]
    assert len(invoices) == 1
    invoice = invoices[0]
    assert invoice["total"] == EXPECTED_TOTAL
    assert invoice["status"] == InvoiceStatus.DRAFT

    by_code = {line["code"]: line for line in invoice["lines"]}
    assert by_code[ServiceCode.ELECTRICITY]["quantity"] == 150
    assert by_code[ServiceCode.ELECTRICITY]["amount"] == 525_000
    assert by_code[ServiceCode.WATER]["amount"] == 300_000


def test_one_meter_alone_does_not_issue_an_invoice(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id = _occupied_room(client, auth)
    response = save_reading(client, auth, room_id, PERIOD, 150, None)
    assert response.status_code == 200
    assert response.json()["data"]["invoice_id"] is None
    assert client.get(f"{API}{Route.INVOICES}", headers=auth).json()["meta"]["total"] == 0


def test_a_reading_below_the_previous_one_is_rejected(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id = _occupied_room(client, auth)
    save_reading(client, auth, room_id, PERIOD, 150, 12)
    response = save_reading(client, auth, room_id, NEXT_PERIOD, 100, 20)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == ErrorCode.BAD_REQUEST


def test_last_period_closing_becomes_this_period_opening(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id = _occupied_room(client, auth)
    save_reading(client, auth, room_id, PERIOD, 150, 12)
    response = save_reading(client, auth, room_id, NEXT_PERIOD, 260, 20)
    assert response.status_code == 200
    row = response.json()["data"]
    assert row["electric_old"] == 150
    assert row["water_old"] == 12

    invoices = client.get(
        f"{API}{Route.INVOICES}?{QueryParam.PERIOD}={NEXT_PERIOD}", headers=auth
    ).json()["data"]
    electric = next(
        line for line in invoices[0]["lines"] if line["code"] == ServiceCode.ELECTRICITY
    )
    assert electric["quantity"] == 110


def test_resaving_a_period_updates_rather_than_duplicates(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id = _occupied_room(client, auth)
    save_reading(client, auth, room_id, PERIOD, 150, 12)
    save_reading(client, auth, room_id, PERIOD, 200, 12)
    invoices = client.get(f"{API}{Route.INVOICES}", headers=auth).json()
    assert invoices["meta"]["total"] == 1
    assert invoices["data"][0]["total"] == EXPECTED_TOTAL + 50 * 3_500


def test_tabs_filter_the_grid(client: TestClient, auth: dict[str, str]) -> None:
    room_id = _occupied_room(client, auth)
    missing = client.get(
        f"{API}{Route.METERS}?{QueryParam.FILTER}={MeterFilter.MISSING_ELECTRIC}", headers=auth
    )
    assert len(missing.json()["data"]) == 1

    save_reading(client, auth, room_id, current_period(), 150, 12)
    complete = client.get(
        f"{API}{Route.METERS}?{QueryParam.FILTER}={MeterFilter.COMPLETE}", headers=auth
    )
    assert len(complete.json()["data"]) == 1
    still_missing = client.get(
        f"{API}{Route.METERS}?{QueryParam.FILTER}={MeterFilter.MISSING_WATER}", headers=auth
    )
    assert still_missing.json()["data"] == []


def test_search_matches_room_number_and_tenant(
    client: TestClient, auth: dict[str, str]
) -> None:
    _occupied_room(client, auth)
    assert len(
        client.get(f"{API}{Route.METERS}?{QueryParam.SEARCH}=101", headers=auth).json()["data"]
    ) == 1
    assert len(
        client.get(f"{API}{Route.METERS}?{QueryParam.SEARCH}=nguyen", headers=auth).json()["data"]
    ) == 1
    assert client.get(
        f"{API}{Route.METERS}?{QueryParam.SEARCH}=zzz", headers=auth
    ).json()["data"] == []


def _issued_invoice(client: TestClient, auth: dict[str, str]) -> str:
    room_id = _occupied_room(client, auth)
    save_reading(client, auth, room_id, PERIOD, 150, 12)
    invoice_id: str = client.get(f"{API}{Route.INVOICES}", headers=auth).json()["data"][0]["id"]
    return invoice_id


def test_sending_marks_the_invoice_unpaid(client: TestClient, auth: dict[str, str]) -> None:
    invoice_id = _issued_invoice(client, auth)
    response = client.post(
        f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice_id)}", headers=auth
    )
    assert response.status_code == 200
    assert response.json()["data"]["status"] == InvoiceStatus.UNPAID
    assert response.json()["data"]["sent_at"] is not None


def test_a_resend_leaves_the_payment_state_alone(
    client: TestClient, auth: dict[str, str]
) -> None:
    invoice_id = _issued_invoice(client, auth)
    client.post(f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice_id)}", headers=auth)
    client.patch(
        f"{API}{Route.INVOICE_PAYMENT.format(invoice_id=invoice_id)}",
        json={"paid_amount": EXPECTED_TOTAL},
        headers=auth,
    )
    response = client.post(
        f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice_id)}", headers=auth
    )
    assert response.json()["data"]["status"] == InvoiceStatus.PAID


def test_payment_state_follows_the_amount(client: TestClient, auth: dict[str, str]) -> None:
    invoice_id = _issued_invoice(client, auth)
    path = f"{API}{Route.INVOICE_PAYMENT.format(invoice_id=invoice_id)}"

    partial = client.patch(path, json={"paid_amount": 1_000_000}, headers=auth)
    assert partial.json()["data"]["status"] == InvoiceStatus.PARTIALLY_PAID

    settled = client.patch(path, json={"paid_amount": EXPECTED_TOTAL}, headers=auth)
    assert settled.json()["data"]["status"] == InvoiceStatus.PAID


def test_overpayment_is_rejected(client: TestClient, auth: dict[str, str]) -> None:
    invoice_id = _issued_invoice(client, auth)
    response = client.patch(
        f"{API}{Route.INVOICE_PAYMENT.format(invoice_id=invoice_id)}",
        json={"paid_amount": EXPECTED_TOTAL + 1},
        headers=auth,
    )
    assert response.status_code == 400


def test_pdf_export_returns_a_pdf(client: TestClient, auth: dict[str, str]) -> None:
    invoice_id = _issued_invoice(client, auth)
    response = client.get(
        f"{API}{Route.INVOICE_PDF.format(invoice_id=invoice_id)}", headers=auth
    )
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")


def test_contract_meter_and_invoice_carry_the_rooms_building(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    building = create_building(client, auth, name="Toa B")
    room = create_room(client, auth, building_id=building["id"])
    contract = create_contract(client, auth, room["id"])
    assert save_reading(client, auth, room["id"], PERIOD, 150, 12).status_code == 200

    stored_contract = mongo_database[Collection.CONTRACTS].find_one(
        {Field.ID: ObjectId(contract["id"])}
    )
    reading = mongo_database[Collection.METER_READINGS].find_one(
        {Field.ROOM_ID: room["id"], Field.PERIOD: PERIOD}
    )
    invoice = mongo_database[Collection.INVOICES].find_one(
        {Field.ROOM_ID: room["id"], Field.PERIOD: PERIOD}
    )
    for document in (stored_contract, reading, invoice):
        assert document is not None
        assert document[Field.BUILDING_ID] == building["id"]


def test_contract_meter_and_invoice_lists_filter_by_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    other = create_building(client, auth, name="Toa B")
    here = create_room(client, auth, room_number="101")
    there = create_room(client, auth, room_number="101", building_id=other["id"])
    create_contract(client, auth, here["id"])
    create_contract(client, auth, there["id"], tenant_email="there@example.com")
    for room in (here, there):
        assert save_reading(client, auth, room["id"], PERIOD, 150, 12).status_code == 200

    for route, extra in (
        (Route.METERS, {QueryParam.PERIOD: PERIOD}),
        (Route.INVOICES, {}),
    ):
        url = f"{API}{route}"
        scoped = client.get(
            url, params={**extra, QueryParam.BUILDING_ID: other["id"]}, headers=auth
        ).json()
        assert [row[Field.ROOM_ID] for row in scoped["data"]] == [there["id"]], route
        assert scoped["meta"]["total"] == 1, route
        everything = client.get(url, params=extra, headers=auth).json()
        assert sorted(row[Field.ROOM_ID] for row in everything["data"]) == sorted(
            [here["id"], there["id"]]
        ), route

    invoice = client.get(
        f"{API}{Route.INVOICES}", params={QueryParam.BUILDING_ID: other["id"]}, headers=auth
    ).json()["data"][0]
    assert invoice[Field.BUILDING_ID] == other["id"]


def test_invoice_uses_the_price_of_the_rooms_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    first = create_building(client, auth, name="Toa A")
    second = create_building(client, auth, name="Toa B")
    set_service_price(client, auth, first["id"], ServiceCode.ELECTRICITY, 3_500)
    set_service_price(client, auth, second["id"], ServiceCode.ELECTRICITY, 4_000)

    for building in (first, second):
        room = create_room(client, auth, building_id=building["id"])
        create_contract(client, auth, room["id"])
        assert save_reading(client, auth, room["id"], PERIOD, 150, 12).status_code == 200

    def electricity_of(building_id: str) -> dict[str, Any]:
        invoices = client.get(
            f"{API}{Route.INVOICES}", params={QueryParam.BUILDING_ID: building_id}, headers=auth
        ).json()["data"]
        assert len(invoices) == 1
        line: dict[str, Any] = next(
            row for row in invoices[0]["lines"] if row["code"] == ServiceCode.ELECTRICITY
        )
        return line

    assert electricity_of(first["id"])["amount"] == 150 * 3_500
    assert electricity_of(second["id"])["amount"] == 150 * 4_000
    assert electricity_of(second["id"])["unit_price"] == 4_000


EV_PRICE = 100_000


def _ev_room(client: TestClient, auth: dict[str, str], vehicles: int) -> tuple[str, str]:
    """An occupied room whose contract declares `vehicles` electric vehicles."""
    room = create_room(client, auth)
    contract = create_contract(client, auth, room["id"], **{Field.ELECTRIC_VEHICLES: vehicles})
    return room["id"], contract["id"]


def _ev_lines(invoice: dict[str, Any]) -> list[dict[str, Any]]:
    return [line for line in invoice["lines"] if line["code"] == ServiceCode.EV_CHARGING]


def _invoice_for(client: TestClient, auth: dict[str, str], period: str) -> dict[str, Any]:
    invoices = client.get(
        f"{API}{Route.INVOICES}", params={QueryParam.PERIOD: period}, headers=auth
    ).json()["data"]
    assert len(invoices) == 1
    invoice: dict[str, Any] = invoices[0]
    return invoice


def test_invoice_charges_per_electric_vehicle(client: TestClient, auth: dict[str, str]) -> None:
    room_id, _ = _ev_room(client, auth, vehicles=2)
    save_reading(client, auth, room_id, PERIOD, 150, 12)

    invoice = _invoice_for(client, auth, PERIOD)
    [line] = _ev_lines(invoice)
    assert line["unit"] == ServiceUnit.PER_EV
    assert line["unit_price"] == EV_PRICE
    assert line["quantity"] == 2
    assert line["amount"] == 2 * EV_PRICE
    assert invoice["total"] == EXPECTED_TOTAL + 2 * EV_PRICE


def test_invoice_has_no_ev_line_without_electric_vehicles(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id, _ = _ev_room(client, auth, vehicles=0)
    save_reading(client, auth, room_id, PERIOD, 150, 12)

    invoice = _invoice_for(client, auth, PERIOD)
    assert _ev_lines(invoice) == []
    assert invoice["total"] == EXPECTED_TOTAL


def test_changing_electric_vehicles_does_not_rewrite_an_issued_invoice(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id, contract_id = _ev_room(client, auth, vehicles=1)
    save_reading(client, auth, room_id, PERIOD, 150, 12)
    issued = _invoice_for(client, auth, PERIOD)
    sent = client.post(f"{API}{Route.INVOICE_SEND.format(invoice_id=issued['id'])}", headers=auth)
    assert sent.status_code == 200, sent.text

    changed = client.patch(
        f"{API}{Route.CONTRACT_DETAIL.format(contract_id=contract_id)}",
        json={Field.ELECTRIC_VEHICLES: 3},
        headers=auth,
    )
    assert changed.status_code == 200, changed.text

    unchanged = _invoice_for(client, auth, PERIOD)
    assert unchanged["lines"] == issued["lines"]
    assert unchanged["total"] == issued["total"]

    save_reading(client, auth, room_id, NEXT_PERIOD, 300, 24)
    [line] = _ev_lines(_invoice_for(client, auth, NEXT_PERIOD))
    assert line["quantity"] == 3
    assert line["amount"] == 3 * EV_PRICE
