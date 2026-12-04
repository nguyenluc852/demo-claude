"""The final invoice: the period a tenant moves out in, billed by the days stayed."""

from datetime import date
from typing import Any

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.common.money import to_vnd
from app.common.periods import Proration, proration_for
from app.core.constants import (
    AuthScheme,
    Collection,
    ContractStatus,
    Field,
    Header,
    InvoiceStatus,
    QueryParam,
    Route,
    ServiceCategory,
    ServiceCode,
)
from app.core.messages import ErrorMessage
from tests.conftest import API
from tests.factories import create_contract, create_room, save_reading

PERIOD = "2026-06"  # 30 days
MOVE_OUT = "2026-06-15"
PREVIOUS = "2026-05"
BASE_PRICE = 3_000_000
ELECTRIC_PRICE = 3_500
EV_PRICE = 100_000
PHONE = "0912345678"  # the factory's default tenant phone, which is the first password

# Rent 3,000,000 + 150kWh x 3,500 + 12m3 x 25,000 + 100,000 + 50,000 + 30,000
FULL_MONTH_TOTAL = 4_005_000


# --- Proration arithmetic -------------------------------------------------------

LAST_MONTH_START = date(2026, 1, 1)


def test_proration_for_counts_the_move_out_day() -> None:
    proration = proration_for(date(2026, 6, 15), LAST_MONTH_START)
    assert proration == Proration(15, 30)
    assert proration.ratio == 0.5


@pytest.mark.parametrize(
    "move_out", [date(2026, 6, 30), date(2026, 7, 31), date(2027, 2, 28)]
)
def test_proration_on_the_last_day_of_month_is_a_full_month(move_out: date) -> None:
    assert proration_for(move_out, LAST_MONTH_START).ratio == 1.0


def test_proration_uses_real_february_length() -> None:
    assert proration_for(date(2028, 2, 29), LAST_MONTH_START) == Proration(29, 29)
    assert proration_for(date(2027, 2, 14), LAST_MONTH_START) == Proration(14, 28)


def test_proration_in_the_start_month_counts_from_the_start_day() -> None:
    assert proration_for(date(2026, 6, 20), date(2026, 6, 10)) == Proration(11, 30)


def test_proration_rejects_a_date_before_the_start() -> None:
    with pytest.raises(ValueError):
        proration_for(date(2026, 6, 9), date(2026, 6, 10))


# --- The HTTP route --------------------------------------------------------------


def _url(contract_id: str) -> str:
    return f"{API}{Route.CONTRACT_FINAL_INVOICE.format(contract_id=contract_id)}"


def _occupied(
    client: TestClient, auth: dict[str, str], **contract: Any
) -> tuple[str, str]:
    room = create_room(client, auth)
    signed = create_contract(client, auth, room["id"], **contract)
    return room["id"], signed["id"]


def _issue(
    client: TestClient,
    auth: dict[str, str],
    contract_id: str,
    move_out: str = MOVE_OUT,
    electric: float = 100,
    water: float = 10,
) -> Any:
    return client.post(
        _url(contract_id),
        json={"move_out_date": move_out, "electric_new": electric, "water_new": water},
        headers=auth,
    )


def _invoices_of(client: TestClient, auth: dict[str, str], period: str) -> list[dict[str, Any]]:
    response = client.get(
        f"{API}{Route.INVOICES}", params={QueryParam.PERIOD: period}, headers=auth
    )
    invoices: list[dict[str, Any]] = response.json()["data"]
    return invoices


def _fixed_codes(client: TestClient, auth: dict[str, str]) -> set[str]:
    services = client.get(f"{API}{Route.SERVICES}", headers=auth).json()["data"]
    return {s["code"] for s in services if s["category"] == ServiceCategory.FIXED}


def test_final_invoice_prorates_rent_and_fixed_fees_but_not_meters(
    client: TestClient, auth: dict[str, str]
) -> None:
    _, contract_id = _occupied(client, auth)

    response = _issue(client, auth, contract_id)

    assert response.status_code == status.HTTP_201_CREATED, response.text
    invoice = response.json()["data"]
    assert invoice["period"] == PERIOD
    assert invoice["status"] == InvoiceStatus.DRAFT
    assert invoice["days_stayed"] == 15
    assert invoice["days_in_period"] == 30
    assert invoice["room_charge"] == BASE_PRICE / 2

    fixed = _fixed_codes(client, auth)
    by_code = {line["code"]: line for line in invoice["lines"]}
    assert by_code[ServiceCode.ELECTRICITY]["amount"] == 100 * ELECTRIC_PRICE
    for code, line in by_code.items():
        if code in fixed:
            assert line["amount"] == to_vnd(line["unit_price"] * line["quantity"] * 0.5)
    assert any(code in fixed for code in by_code)
    assert invoice["total"] == invoice["room_charge"] + sum(
        line["amount"] for line in invoice["lines"]
    )


def test_final_invoice_on_the_last_day_equals_the_full_month(
    client: TestClient, auth: dict[str, str]
) -> None:
    _, contract_id = _occupied(client, auth)

    invoice = _issue(client, auth, contract_id, "2026-06-30", 150, 12).json()["data"]

    assert invoice["days_stayed"] == invoice["days_in_period"] == 30
    assert invoice["total"] == FULL_MONTH_TOTAL


def test_final_invoice_in_the_start_month_counts_from_the_start_day(
    client: TestClient, auth: dict[str, str]
) -> None:
    _, contract_id = _occupied(client, auth, start_date="2026-06-10T00:00:00Z")

    invoice = _issue(client, auth, contract_id, "2026-06-20").json()["data"]

    assert (invoice["days_stayed"], invoice["days_in_period"]) == (11, 30)
    assert invoice["room_charge"] == to_vnd(BASE_PRICE * 11 / 30)


def test_final_invoice_prorates_the_electric_vehicle_fee(
    client: TestClient, auth: dict[str, str]
) -> None:
    _, contract_id = _occupied(client, auth, **{Field.ELECTRIC_VEHICLES: 2})

    invoice = _issue(client, auth, contract_id).json()["data"]

    [line] = [line for line in invoice["lines"] if line["code"] == ServiceCode.EV_CHARGING]
    assert line["quantity"] == 2
    assert line["unit_price"] == EV_PRICE
    assert line["amount"] == EV_PRICE


def test_final_invoice_replaces_the_months_draft_instead_of_adding_a_second(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id, contract_id = _occupied(client, auth)
    save_reading(client, auth, room_id, PERIOD, 80, 8)
    [draft] = _invoices_of(client, auth, PERIOD)
    assert draft["days_in_period"] is None

    issued = _issue(client, auth, contract_id).json()["data"]

    [only] = _invoices_of(client, auth, PERIOD)
    assert only["id"] == draft["id"] == issued["id"]
    assert only["days_in_period"] == 30


@pytest.mark.parametrize("pay", [False, True])
def test_final_invoice_refuses_a_period_already_sent_or_paid(
    client: TestClient, auth: dict[str, str], mongo_database: Any, pay: bool
) -> None:
    room_id, contract_id = _occupied(client, auth)
    save_reading(client, auth, room_id, PERIOD, 80, 8)
    [draft] = _invoices_of(client, auth, PERIOD)
    sent = client.post(f"{API}{Route.INVOICE_SEND.format(invoice_id=draft['id'])}", headers=auth)
    assert sent.status_code == status.HTTP_200_OK
    if pay:
        client.patch(
            f"{API}{Route.INVOICE_PAYMENT.format(invoice_id=draft['id'])}",
            json={"paid_amount": draft["total"]},
            headers=auth,
        )
    [before] = _invoices_of(client, auth, PERIOD)
    reading_before = mongo_database[Collection.METER_READINGS].find_one({Field.ROOM_ID: room_id})

    response = _issue(client, auth, contract_id)

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["error"]["message"] == ErrorMessage.FINAL_INVOICE_ALREADY_ISSUED
    [after] = _invoices_of(client, auth, PERIOD)
    assert after == before
    reading_after = mongo_database[Collection.METER_READINGS].find_one({Field.ROOM_ID: room_id})
    assert reading_after == reading_before


def test_final_invoice_needs_a_live_contract(client: TestClient, auth: dict[str, str]) -> None:
    _, contract_id = _occupied(client, auth)
    ended = client.patch(
        f"{API}{Route.CONTRACT_DETAIL.format(contract_id=contract_id)}",
        json={"status": ContractStatus.TERMINATED},
        headers=auth,
    )
    assert ended.status_code == status.HTTP_200_OK

    response = _issue(client, auth, contract_id)

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["error"]["message"] == ErrorMessage.METER_NO_ACTIVE_CONTRACT
    assert _invoices_of(client, auth, PERIOD) == []


def test_final_invoice_of_an_unknown_contract_is_404(
    client: TestClient, auth: dict[str, str]
) -> None:
    response = _issue(client, auth, "6a8697eaac0cb310611df81d")
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["error"]["message"] == ErrorMessage.CONTRACT_NOT_FOUND


def test_final_invoice_rejects_a_date_before_the_contract_started(
    client: TestClient, auth: dict[str, str]
) -> None:
    _, contract_id = _occupied(client, auth)

    response = _issue(client, auth, contract_id, "2025-12-20")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["error"]["message"] == ErrorMessage.FINAL_INVOICE_DATE_INVALID


def test_final_invoice_rejects_a_date_after_the_current_period(
    client: TestClient, auth: dict[str, str]
) -> None:
    _, contract_id = _occupied(client, auth)
    far_future = "2062-06-15"

    response = _issue(client, auth, contract_id, far_future)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["error"]["message"] == ErrorMessage.FINAL_INVOICE_DATE_INVALID
    assert _invoices_of(client, auth, far_future[:7]) == []


def test_final_invoice_accepts_a_date_in_the_current_period(
    client: TestClient, auth: dict[str, str]
) -> None:
    _, contract_id = _occupied(client, auth)
    today = date.today().isoformat()

    response = _issue(client, auth, contract_id, today)

    assert response.status_code == status.HTTP_201_CREATED


@pytest.mark.parametrize("bad", ["2026-6-15", "15/06/2026", "2026-02-30", ""])
def test_final_invoice_rejects_a_malformed_date(
    client: TestClient, auth: dict[str, str], bad: str
) -> None:
    _, contract_id = _occupied(client, auth)
    assert _issue(client, auth, contract_id, bad).status_code == 422


def test_final_invoice_rejects_a_reading_below_the_previous_one(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id, contract_id = _occupied(client, auth)
    save_reading(client, auth, room_id, PREVIOUS, 200, 20)

    response = _issue(client, auth, contract_id, electric=100, water=30)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["error"]["message"] == ErrorMessage.METER_BELOW_PREVIOUS


def test_resaving_the_meter_keeps_the_final_invoice_proration(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id, contract_id = _occupied(client, auth)
    _issue(client, auth, contract_id)

    resaved = save_reading(client, auth, room_id, PERIOD, 120, 12)
    assert resaved.status_code == status.HTTP_200_OK

    [invoice] = _invoices_of(client, auth, PERIOD)
    assert invoice["days_stayed"] == 15
    assert invoice["days_in_period"] == 30
    assert invoice["room_charge"] == BASE_PRICE / 2
    by_code = {line["code"]: line for line in invoice["lines"]}
    assert by_code[ServiceCode.ELECTRICITY]["amount"] == 120 * ELECTRIC_PRICE


def test_final_invoice_accepts_an_upper_case_contract_id(
    client: TestClient, auth: dict[str, str]
) -> None:
    _, contract_id = _occupied(client, auth)

    response = _issue(client, auth, contract_id.upper())

    assert response.status_code == status.HTTP_201_CREATED, response.text
    assert response.json()["data"]["contract_id"] == contract_id


def test_final_invoice_is_staff_only(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    _, contract_id = _occupied(client, auth)
    body = {"move_out_date": MOVE_OUT, "electric_new": 100, "water_new": 10}

    assert client.post(_url(contract_id), json=body).status_code == status.HTTP_401_UNAUTHORIZED

    mongo_database[Collection.USERS].update_one(
        {Field.EMAIL: "tenant@example.com"}, {"$set": {"email_verified": True}}
    )
    login = client.post(
        f"{API}{Route.AUTH_LOGIN}", json={"email": "tenant@example.com", "password": PHONE}
    )
    tenant = {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {login.json()['data']['access_token']}"}
    response = client.post(_url(contract_id), json=body, headers=tenant)
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert _invoices_of(client, auth, PERIOD) == []
