import asyncio
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event
from typing import Any
from urllib.parse import urlsplit

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from PIL import Image

from app.common.exceptions import EmailDeliveryError, EmailRejectedError
from app.common.vietqr import account_transfer_payload, qr_png
from app.core.constants import Collection, Field, InvoiceStatus, MediaType, Route
from app.schemas.building import BuildingPayment
from app.services import invoice as invoice_module
from app.services.email import qr_url
from app.services.pdf import render_invoice_pdf
from tests.conftest import API
from tests.factories import create_building, create_contract, create_room, save_reading
from tests.test_building_settings import configured_settings, settings_path
from tests.test_invoice_email_qr import PERIOD, _recording_mailer

_EXPECTED_VIETQR = (
    "00020101021138530010A0000007270123000697043601090000012340208QRIBFTTA" "53037045802VN63041FDC"
)


def test_static_vietqr_account_only() -> None:
    payment = BuildingPayment.model_validate(configured_settings()["payment"])
    payload = account_transfer_payload(payment)
    assert payload == _EXPECTED_VIETQR
    with Image.open(BytesIO(qr_png(payload))) as image:
        assert image.format == "PNG"
        assert image.width == image.height
        assert image.getpixel((0, 0)) == 255
        assert image.getextrema() == (0, 255)


def _draft(client: TestClient, auth: dict[str, str], room: dict[str, Any], email: str) -> str:
    create_contract(client, auth, room["id"], tenant_email=email)
    response = save_reading(client, auth, room["id"], PERIOD, 200, 16)
    assert response.status_code == 200, response.text
    invoice_id: str = response.json()["data"]["invoice_id"]
    return invoice_id


def test_issued_invoice_keeps_bank_and_qr_after_settings_change(
    client: TestClient, auth: dict[str, str], mongo_database: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    a = create_building(client, auth, "Invoices A")["id"]
    b = create_building(client, auth, "Invoices B")["id"]
    room_a = create_room(client, auth, building_id=a)
    room_b = create_room(client, auth, building_id=b, room_number="102")
    invoice = _draft(client, auth, room_a, "tenant-a@example.com")
    other = _draft(client, auth, room_b, "tenant-b@example.com")
    send_url = f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice)}"
    pdf_url = f"{API}{Route.INVOICE_PDF.format(invoice_id=invoice)}"
    rows = mongo_database[Collection.INVOICES]
    invoice_filter = {Field.ID: ObjectId(invoice)}
    assert Field.PAYMENT_SNAPSHOT not in rows.find_one(invoice_filter)

    # The bank at issue may differ from the one present when the draft was made.
    payload = configured_settings()
    assert client.put(settings_path(a), headers=auth, json=payload).status_code == 200
    sent = _recording_mailer(monkeypatch)
    assert client.post(send_url, headers=auth).status_code == 200
    original = rows.find_one(invoice_filter)[Field.PAYMENT_SNAPSHOT]
    assert original[Field.QR_PAYLOAD] == _EXPECTED_VIETQR
    path = Route.PUBLIC_INVOICE_QR.format(invoice_id=invoice, token=original[Field.QR_TOKEN])
    qr_path = urlsplit(qr_url(path)).path
    assert qr_url(path) in sent[-1][2]
    assert "FIXTURE ACCOUNT HOLDER" in sent[-1][2]
    qr = client.get(qr_path)
    assert qr.headers["content-type"] == MediaType.PNG
    assert qr.content == qr_png(_EXPECTED_VIETQR)
    assert client.get(qr_path, params={"account_number": "invalid"}).content == qr.content
    assert client.get(qr_path.replace(invoice, other)).status_code == 404
    assert client.get(qr_path.replace(original[Field.QR_TOKEN], "A" * 32)).status_code == 404
    assert client.get(pdf_url, headers=auth).content.startswith(b"%PDF")

    # Other buildings still use the global account, now frozen with their own QR.
    other_send = f"{API}{Route.INVOICE_SEND.format(invoice_id=other)}"
    assert client.post(other_send, headers=auth).status_code == 200
    assert "FIXTURE ACCOUNT HOLDER" not in sent[-1][2]
    assert qr_url() not in sent[-1][2]
    # Remove the snapshot to represent a historical invoice issued before this feature.
    rows.update_one({Field.ID: ObjectId(other)}, {"$unset": {Field.PAYMENT_SNAPSHOT: ""}})
    assert client.post(other_send, headers=auth).status_code == 200
    legacy_html = sent[-1][2]
    assert qr_url() in legacy_html

    payload["payment"]["account_number"] = "000000999"
    payload["payment"]["account_holder"] = "NEW HOLDER"
    assert client.put(settings_path(a), headers=auth, json=payload).status_code == 200
    assert client.put(settings_path(b), headers=auth, json=payload).status_code == 200

    # Observe what the PDF route supplies to the renderer after settings change.
    from app.api.v1 import invoices as invoices_api

    pdf_snapshots = []

    def capture_pdf(*args: Any) -> bytes:
        pdf_snapshots.append(args[2].model_dump() if args[2] else None)
        return render_invoice_pdf(*args)

    monkeypatch.setattr(invoices_api, "render_invoice_pdf", capture_pdf)
    assert client.get(pdf_url, headers=auth).status_code == 200
    assert (
        client.get(f"{API}{Route.INVOICE_PDF.format(invoice_id=other)}", headers=auth).status_code
        == 200
    )
    assert pdf_snapshots == [original, None]
    assert client.post(send_url, headers=auth).status_code == 200
    assert sent[-1][2] == sent[0][2]
    assert client.get(qr_path).content == qr.content
    assert rows.find_one(invoice_filter)[Field.PAYMENT_SNAPSHOT] == original
    assert client.post(other_send, headers=auth).status_code == 200
    assert sent[-1][2] == legacy_html


@pytest.mark.parametrize("issue_by_payment", [False, True])
def test_non_email_issue_captures_payment(
    client: TestClient, auth: dict[str, str], mongo_database: Any, issue_by_payment: bool
) -> None:
    room = create_room(client, auth)
    invoice_id = _draft(client, auth, room, "manual-issue@example.com")
    payload = configured_settings()
    assert (
        client.put(settings_path(room["building_id"]), headers=auth, json=payload).status_code
        == 200
    )
    if issue_by_payment:
        url = f"{API}{Route.INVOICE_PAYMENT.format(invoice_id=invoice_id)}"
        issued = client.patch(url, headers=auth, json={Field.PAID_AMOUNT: 500})
    else:
        url = f"{API}{Route.INVOICE_DETAIL.format(invoice_id=invoice_id)}"
        issued = client.patch(url, headers=auth, json={Field.STATUS: InvoiceStatus.SENT})
    assert issued.status_code == 200, issued.text
    document = mongo_database[Collection.INVOICES].find_one({Field.ID: ObjectId(invoice_id)})
    assert document[Field.PAYMENT_SNAPSHOT][Field.QR_PAYLOAD] == _EXPECTED_VIETQR
    assert Field.PAYMENT_SNAPSHOT not in issued.json()["data"]


@pytest.mark.parametrize("confirmed_rejection", [False, True])
def test_send_claim_prevents_concurrent_delivery_and_meter_write(
    client: TestClient,
    auth: dict[str, str],
    mongo_database: Any,
    monkeypatch: pytest.MonkeyPatch,
    confirmed_rejection: bool,
) -> None:
    room = create_room(client, auth)
    invoice_id = _draft(client, auth, room, "concurrent@example.com")
    url = f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice_id)}"
    assert (
        client.put(
            settings_path(room["building_id"]), headers=auth, json=configured_settings()
        ).status_code
        == 200
    )

    in_flight = Event()
    finish = Event()

    async def fail_email(*_: Any, **__: Any) -> None:
        in_flight.set()
        await asyncio.to_thread(finish.wait, 5)
        if confirmed_rejection:
            raise EmailRejectedError
        raise EmailDeliveryError

    monkeypatch.setattr(invoice_module, "send_email", fail_email)
    with ThreadPoolExecutor(max_workers=1) as pool:
        issue = pool.submit(client.post, url, headers=auth)
        try:
            assert in_flight.wait(5)
            assert client.post(url, headers=auth).status_code == 409
            assert save_reading(client, auth, room["id"], PERIOD, 201, 17).status_code == 409
        finally:
            finish.set()
        assert issue.result().status_code == 502

    document = mongo_database[Collection.INVOICES].find_one({Field.ID: ObjectId(invoice_id)})
    assert document[Field.STATUS] == InvoiceStatus.DRAFT
    changed = configured_settings()
    changed["payment"]["account_number"] = "987654321"
    updated = client.put(settings_path(room["building_id"]), headers=auth, json=changed)
    assert updated.status_code == 200
    assert Field.INVOICE_WRITE_CLAIM not in document
    meters = mongo_database[Collection.METER_READINGS].find_one({Field.ROOM_ID: room["id"]})
    assert meters["electric_new"] == 200
    reading = save_reading(client, auth, room["id"], PERIOD, 201, 17)
    sent = _recording_mailer(monkeypatch)
    if confirmed_rejection:
        assert Field.PAYMENT_SNAPSHOT not in document
        assert reading.status_code == 200
        assert client.post(url, headers=auth).status_code == 200
        assert "987654321" in sent[-1][2]
        return

    assert reading.status_code == 409
    frozen = document[Field.PAYMENT_SNAPSHOT]
    qr = Route.PUBLIC_INVOICE_QR.format(invoice_id=invoice_id, token=frozen[Field.QR_TOKEN])
    path = urlsplit(qr_url(qr)).path
    assert client.get(path).content == qr_png(frozen[Field.QR_PAYLOAD])
    assert client.post(url, headers=auth).status_code == 200
    assert frozen["account_number"] in sent[-1][2]
    assert "987654321" not in sent[-1][2]
    assert qr_url(qr) in sent[-1][2]
