"""An issued invoice is never rebuilt by re-saving its period's meters.

Once an invoice has been sent (or paid), the amount on it is what the tenant was
told. Re-saving the period's readings used to rewrite its lines, total and due
date underneath that, so the save is refused instead — and refused before the
readings themselves are written, so the grid never shows numbers the invoice
does not match.
"""

from datetime import UTC, datetime
from typing import Any

import pytest
from bson import ObjectId
from fastapi import status
from fastapi.testclient import TestClient

from app.common.exceptions import ConflictError
from app.core.config import settings
from app.core.constants import (
    Collection,
    ContractStatus,
    Field,
    InvoiceStatus,
    QueryParam,
    Route,
)
from app.core.messages import ErrorMessage
from app.db import mongo
from app.services.invoice import invoice_service
from tests.conftest import API
from tests.factories import create_contract, create_room, save_reading

PERIOD = "2026-06"
MOVE_OUT = "2026-06-15"


def _occupied(client: TestClient, auth: dict[str, str]) -> tuple[str, str]:
    room = create_room(client, auth)
    contract = create_contract(client, auth, room["id"])
    return room["id"], contract["id"]


def _invoice_for(client: TestClient, auth: dict[str, str], period: str) -> dict[str, Any]:
    response = client.get(
        f"{API}{Route.INVOICES}", params={QueryParam.PERIOD: period}, headers=auth
    )
    [invoice] = response.json()["data"]
    result: dict[str, Any] = invoice
    return result


def _send(client: TestClient, auth: dict[str, str], invoice_id: str) -> None:
    sent = client.post(f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice_id)}", headers=auth)
    assert sent.status_code == status.HTTP_200_OK, sent.text


def _pay(client: TestClient, auth: dict[str, str], invoice_id: str, amount: float) -> None:
    paid = client.patch(
        f"{API}{Route.INVOICE_PAYMENT.format(invoice_id=invoice_id)}",
        json={"paid_amount": amount},
        headers=auth,
    )
    assert paid.status_code == status.HTTP_200_OK, paid.text


def _reading(mongo_database: Any, room_id: str, period: str) -> Any:
    return mongo_database[Collection.METER_READINGS].find_one(
        {Field.ROOM_ID: room_id, Field.PERIOD: period}
    )


def _stored_invoice(mongo_database: Any, room_id: str, period: str) -> Any:
    return mongo_database[Collection.INVOICES].find_one(
        {Field.ROOM_ID: room_id, Field.PERIOD: period}
    )


@pytest.mark.parametrize(
    "settle", [InvoiceStatus.UNPAID, InvoiceStatus.PARTIALLY_PAID, InvoiceStatus.PAID]
)
def test_resaving_the_meters_of_an_issued_invoice_is_refused(
    client: TestClient, auth: dict[str, str], mongo_database: Any, settle: str
) -> None:
    room_id, _ = _occupied(client, auth)
    save_reading(client, auth, room_id, PERIOD, 150, 12)
    draft = _invoice_for(client, auth, PERIOD)
    _send(client, auth, draft["id"])
    if settle == InvoiceStatus.PARTIALLY_PAID:
        _pay(client, auth, draft["id"], 1_000_000)
    elif settle == InvoiceStatus.PAID:
        _pay(client, auth, draft["id"], draft["total"])

    invoice_before = _stored_invoice(mongo_database, room_id, PERIOD)
    reading_before = _reading(mongo_database, room_id, PERIOD)
    assert invoice_before[Field.STATUS] == settle

    response = save_reading(client, auth, room_id, PERIOD, 200, 20)

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["error"]["message"] == ErrorMessage.INVOICE_PERIOD_ISSUED
    assert _stored_invoice(mongo_database, room_id, PERIOD) == invoice_before
    assert _reading(mongo_database, room_id, PERIOD) == reading_before


def test_resaving_a_draft_still_recalculates_it(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id, _ = _occupied(client, auth)
    save_reading(client, auth, room_id, PERIOD, 150, 12)
    first = _invoice_for(client, auth, PERIOD)

    response = save_reading(client, auth, room_id, PERIOD, 200, 12)

    assert response.status_code == status.HTTP_200_OK, response.text
    again = _invoice_for(client, auth, PERIOD)
    assert again["id"] == first["id"]
    assert again["status"] == InvoiceStatus.DRAFT
    assert again["total"] > first["total"]


def test_a_sent_final_invoice_is_locked_on_the_meter_grid_too(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    room_id, contract_id = _occupied(client, auth)
    issued = client.post(
        f"{API}{Route.CONTRACT_FINAL_INVOICE.format(contract_id=contract_id)}",
        json={"move_out_date": MOVE_OUT, "electric_new": 100, "water_new": 10},
        headers=auth,
    )
    assert issued.status_code == status.HTTP_201_CREATED, issued.text
    _send(client, auth, issued.json()["data"]["id"])
    invoice_before = _stored_invoice(mongo_database, room_id, PERIOD)
    reading_before = _reading(mongo_database, room_id, PERIOD)

    response = save_reading(client, auth, room_id, PERIOD, 120, 12)

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["error"]["message"] == ErrorMessage.INVOICE_PERIOD_ISSUED
    after = _stored_invoice(mongo_database, room_id, PERIOD)
    assert after == invoice_before
    assert after[Field.TOTAL] == invoice_before[Field.TOTAL]
    assert after[Field.DAYS_STAYED] == 15
    assert _reading(mongo_database, room_id, PERIOD) == reading_before


# --- The second line of defence -------------------------------------------------


@pytest.fixture
async def connected() -> Any:
    assert settings.mongodb_db.endswith("_test"), settings.mongodb_db
    await mongo.connect()
    yield
    await mongo.close()


async def test_upsert_for_period_refuses_to_rewrite_an_issued_invoice(
    mongo_database: Any, connected: None
) -> None:
    """Every caller should have checked already; if one forgets, the invoice
    service itself still will not overwrite what the tenant was sent."""
    room_id = ObjectId()
    contract_id = ObjectId()
    issued = {
        Field.ROOM_ID: str(room_id),
        Field.CONTRACT_ID: str(contract_id),
        Field.PERIOD: PERIOD,
        "room_charge": 3_000_000.0,
        "lines": [],
        Field.TOTAL: 3_000_000.0,
        Field.PAID_AMOUNT: 0.0,
        Field.STATUS: InvoiceStatus.UNPAID,
        Field.DUE_DATE: datetime(2026, 7, 5, tzinfo=UTC),
        Field.CREATED_AT: datetime(2026, 6, 30, tzinfo=UTC),
    }
    mongo_database[Collection.INVOICES].insert_one(dict(issued))
    before = _stored_invoice(mongo_database, str(room_id), PERIOD)

    with pytest.raises(ConflictError) as raised:
        await invoice_service.upsert_for_period(
            room={Field.ID: room_id, Field.BUILDING_ID: str(ObjectId()), "base_price": 9},
            contract={Field.ID: contract_id, "occupants": 1},
            period=PERIOD,
            electric_usage=999,
            water_usage=999,
            meters={},
        )

    assert raised.value.message == ErrorMessage.INVOICE_PERIOD_ISSUED
    assert _stored_invoice(mongo_database, str(room_id), PERIOD) == before


# --- One period of one room belongs to one contract -------------------------------

NEXT_PERIOD = "2026-07"
SECOND_TENANT = {
    "tenant_name": "Tran Thi B",
    "tenant_id_card": "009876543",
    "tenant_phone": "0987654321",
    "tenant_email": "second@example.com",
    "start_date": "2026-06-16T00:00:00Z",
}


def _rent_again_mid_month(
    client: TestClient, auth: dict[str, str], send_final: bool
) -> tuple[str, str, str]:
    """A moves out on the 15th with a final invoice, B moves in on the 16th."""
    room_id, first_id = _occupied(client, auth)
    issued = client.post(
        f"{API}{Route.CONTRACT_FINAL_INVOICE.format(contract_id=first_id)}",
        json={"move_out_date": MOVE_OUT, "electric_new": 100, "water_new": 10},
        headers=auth,
    )
    assert issued.status_code == status.HTTP_201_CREATED, issued.text
    if send_final:
        _send(client, auth, issued.json()["data"]["id"])
    ended = client.patch(
        f"{API}{Route.CONTRACT_DETAIL.format(contract_id=first_id)}",
        json={Field.STATUS: ContractStatus.TERMINATED},
        headers=auth,
    )
    assert ended.status_code == status.HTTP_200_OK, ended.text
    second = create_contract(client, auth, room_id, **SECOND_TENANT)
    return room_id, first_id, second["id"]


@pytest.mark.parametrize("send_final", [True, False])
def test_the_next_tenant_cannot_bill_the_period_of_the_previous_ones_final_invoice(
    client: TestClient, auth: dict[str, str], mongo_database: Any, send_final: bool
) -> None:
    room_id, first_id, _ = _rent_again_mid_month(client, auth, send_final)
    invoice_before = _stored_invoice(mongo_database, room_id, PERIOD)
    reading_before = _reading(mongo_database, room_id, PERIOD)

    response = save_reading(client, auth, room_id, PERIOD, 180, 18)

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["error"]["message"] == ErrorMessage.INVOICE_PERIOD_OTHER_CONTRACT
    after = _stored_invoice(mongo_database, room_id, PERIOD)
    assert after == invoice_before
    assert after[Field.CONTRACT_ID] == first_id
    assert after[Field.DAYS_STAYED] == 15
    assert after[Field.DAYS_IN_PERIOD] == 30
    assert _reading(mongo_database, room_id, PERIOD) == reading_before
    assert mongo_database[Collection.INVOICES].count_documents({Field.ROOM_ID: room_id}) == 1


def test_the_next_tenant_bills_the_following_period_normally(
    client: TestClient, auth: dict[str, str]
) -> None:
    room_id, _, second_id = _rent_again_mid_month(client, auth, send_final=True)

    response = save_reading(client, auth, room_id, NEXT_PERIOD, 150, 15)

    assert response.status_code == status.HTTP_200_OK, response.text  # PUT, not a create
    invoice = _invoice_for(client, auth, NEXT_PERIOD)
    assert invoice["contract_id"] == second_id
    assert invoice["days_stayed"] is None
