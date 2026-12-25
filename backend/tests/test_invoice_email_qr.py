"""The invoice email carries the bank's QR code next to the transfer details.

The image is a static file the frontend serves, so the email can only point at
it by public URL: mail clients strip base64 images embedded in HTML.
"""

from typing import Any

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.constants import Email, Field, Route
from app.core.messages import EmailTemplate
from app.services import invoice as invoice_module
from tests.conftest import API
from tests.factories import create_contract, create_room, save_reading

PERIOD = "2026-08"


def _recording_mailer(monkeypatch: Any) -> list[tuple[str, str, str]]:
    sent: list[tuple[str, str, str]] = []

    async def record(to: str, subject: str, html_body: str) -> None:
        sent.append((to, subject, html_body))

    monkeypatch.setattr(invoice_module, "send_email", record)
    return sent


def test_invoice_email_carries_the_qr(
    client: TestClient, auth: dict[str, str], monkeypatch: Any
) -> None:
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    response = save_reading(client, auth, room["id"], PERIOD, 200, 16)
    assert response.status_code == 200, response.text
    listed: list[dict[str, Any]] = client.get(f"{API}{Route.INVOICES}", headers=auth).json()[
        "data"
    ]
    invoice = next(row for row in listed if row[Field.PERIOD] == PERIOD)

    sent = _recording_mailer(monkeypatch)
    response = client.post(
        f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice['id'])}", headers=auth
    )
    assert response.status_code == 200, response.text

    assert len(sent) == 1
    html = sent[0][2]
    qr_url = f"{settings.public_base_url.rstrip('/')}{Email.PAYMENT_QR_PATH}"
    assert f'src="{qr_url}"' in html
    assert EmailTemplate.INVOICE_QR_HINT in html
    assert f'alt="{EmailTemplate.INVOICE_QR_ALT}"' in html
