"""Recording a payment mails the tenant a confirmation, best-effort.

The mailer is swapped in only after the invoice has been sent, so every message
recorded here is a payment confirmation and never the invoice itself.
"""

from typing import Any

from fastapi.testclient import TestClient

from app.common.exceptions import EmailDeliveryError
from app.core.constants import Collection, Field, InvoiceStatus, Route
from app.core.messages import EmailTemplate
from app.services import invoice as invoice_module
from tests.conftest import API
from tests.factories import create_contract, create_room, save_reading

PERIOD = "2026-08"
PART_PAYMENT = 1_000_000
TENANT_EMAIL = "tenant@example.com"

Sent = list[tuple[str, str, str]]


def _recording_mailer(monkeypatch: Any) -> Sent:
    sent: Sent = []

    async def record(to: str, subject: str, html_body: str) -> None:
        sent.append((to, subject, html_body))

    monkeypatch.setattr(invoice_module, "send_email", record)
    return sent


def _broken_mailer(monkeypatch: Any) -> None:
    async def refuse(*_: Any, **__: Any) -> None:
        raise EmailDeliveryError

    monkeypatch.setattr(invoice_module, "send_email", refuse)


def _sent_invoice(client: TestClient, auth: dict[str, str]) -> dict[str, Any]:
    """One issued invoice, mailed with the default (logging) mailer."""
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    response = save_reading(client, auth, room["id"], PERIOD, 200, 16)
    assert response.status_code == 200, response.text
    listed: list[dict[str, Any]] = client.get(f"{API}{Route.INVOICES}", headers=auth).json()[
        "data"
    ]
    invoice = next(row for row in listed if row[Field.PERIOD] == PERIOD)
    response = client.post(
        f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice['id'])}", headers=auth
    )
    assert response.status_code == 200, response.text
    sent: dict[str, Any] = response.json()["data"]
    return sent


def _pay(
    client: TestClient, auth: dict[str, str], invoice: dict[str, Any], amount: float
) -> str:
    response = client.patch(
        f"{API}{Route.INVOICE_PAYMENT.format(invoice_id=invoice['id'])}",
        json={"paid_amount": amount},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    status: str = response.json()["data"][Field.STATUS]
    return status


def _subject(template: str, invoice: dict[str, Any]) -> str:
    return template.format(room_number=invoice[Field.ROOM_NUMBER], period=PERIOD)


def test_full_payment_sends_one_paid_email(
    client: TestClient, auth: dict[str, str], monkeypatch: Any
) -> None:
    invoice = _sent_invoice(client, auth)
    sent = _recording_mailer(monkeypatch)

    assert _pay(client, auth, invoice, invoice[Field.TOTAL]) == InvoiceStatus.PAID

    assert len(sent) == 1
    to, subject, html = sent[0]
    assert to == TENANT_EMAIL
    assert subject == _subject(EmailTemplate.PAYMENT_SUBJECT_PAID, invoice)
    assert EmailTemplate.PAYMENT_HEADING_PAID in html
    # The intro sentence is printed once, in the body, not again in the header.
    intro = EmailTemplate.PAYMENT_INTRO_PAID.format(
        room_number=invoice[Field.ROOM_NUMBER], period=PERIOD
    )
    assert html.count(intro) == 1
    assert EmailTemplate.PAYMENT_REMAINING_LABEL not in html


def test_part_payment_email_states_what_is_left(
    client: TestClient, auth: dict[str, str], monkeypatch: Any
) -> None:
    invoice = _sent_invoice(client, auth)
    sent = _recording_mailer(monkeypatch)

    assert _pay(client, auth, invoice, PART_PAYMENT) == InvoiceStatus.PARTIALLY_PAID

    assert len(sent) == 1
    _, subject, html = sent[0]
    assert subject == _subject(EmailTemplate.PAYMENT_SUBJECT_PARTIAL, invoice)
    assert EmailTemplate.PAYMENT_REMAINING_LABEL in html
    assert f"{invoice[Field.TOTAL] - PART_PAYMENT:,.0f}" in html
    assert f"{PART_PAYMENT:,.0f}" in html


def test_paying_the_rest_sends_a_second_paid_email(
    client: TestClient, auth: dict[str, str], monkeypatch: Any
) -> None:
    invoice = _sent_invoice(client, auth)
    sent = _recording_mailer(monkeypatch)

    _pay(client, auth, invoice, PART_PAYMENT)
    assert _pay(client, auth, invoice, invoice[Field.TOTAL]) == InvoiceStatus.PAID

    assert [subject for _, subject, _ in sent] == [
        _subject(EmailTemplate.PAYMENT_SUBJECT_PARTIAL, invoice),
        _subject(EmailTemplate.PAYMENT_SUBJECT_PAID, invoice),
    ]


def test_same_amount_twice_sends_once(
    client: TestClient, auth: dict[str, str], monkeypatch: Any
) -> None:
    invoice = _sent_invoice(client, auth)
    sent = _recording_mailer(monkeypatch)

    _pay(client, auth, invoice, invoice[Field.TOTAL])
    _pay(client, auth, invoice, invoice[Field.TOTAL])

    assert len(sent) == 1


def test_zeroing_the_payment_sends_nothing(
    client: TestClient, auth: dict[str, str], monkeypatch: Any
) -> None:
    invoice = _sent_invoice(client, auth)
    _pay(client, auth, invoice, PART_PAYMENT)
    sent = _recording_mailer(monkeypatch)

    assert _pay(client, auth, invoice, 0) == InvoiceStatus.SENT

    assert sent == []


def test_lowering_the_payment_sends_nothing(
    client: TestClient, auth: dict[str, str], monkeypatch: Any
) -> None:
    """Staff correcting the figure down is not money arriving."""
    invoice = _sent_invoice(client, auth)
    _pay(client, auth, invoice, invoice[Field.TOTAL])
    sent = _recording_mailer(monkeypatch)

    assert _pay(client, auth, invoice, PART_PAYMENT) == InvoiceStatus.PARTIALLY_PAID

    assert sent == []


def test_refused_mail_still_records_the_payment(
    client: TestClient, auth: dict[str, str], monkeypatch: Any
) -> None:
    invoice = _sent_invoice(client, auth)
    _broken_mailer(monkeypatch)

    assert _pay(client, auth, invoice, invoice[Field.TOTAL]) == InvoiceStatus.PAID

    response = client.get(
        f"{API}{Route.INVOICE_DETAIL.format(invoice_id=invoice['id'])}", headers=auth
    )
    assert response.json()["data"][Field.PAID_AMOUNT] == invoice[Field.TOTAL]


def test_invoice_without_tenant_email_still_records_payment(
    client: TestClient, auth: dict[str, str], mongo_database: Any, monkeypatch: Any
) -> None:
    invoice = _sent_invoice(client, auth)
    result = mongo_database[Collection.CONTRACTS].update_one(
        {Field.TENANT_EMAIL: TENANT_EMAIL}, {"$unset": {Field.TENANT_EMAIL: ""}}
    )
    assert result.matched_count == 1
    sent = _recording_mailer(monkeypatch)

    assert _pay(client, auth, invoice, invoice[Field.TOTAL]) == InvoiceStatus.PAID

    assert sent == []


def test_notify_false_records_the_payment_without_mailing(
    client: TestClient, auth: dict[str, str], monkeypatch: Any
) -> None:
    """The seed script records payments this way: demo data must never mail anyone."""
    invoice = _sent_invoice(client, auth)
    sent = _recording_mailer(monkeypatch)
    portal: Any = client.portal

    result = portal.call(
        lambda: invoice_module.invoice_service.record_payment(
            invoice["id"], invoice[Field.TOTAL], notify=False
        )
    )

    assert result.status == InvoiceStatus.PAID
    assert sent == []
