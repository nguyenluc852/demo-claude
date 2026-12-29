"""Outbound mail: the HTML invoice and the tenant verification link.

Delivery goes through the Brevo HTTP API. With no API key configured the
mailer logs the message instead of sending it, so a dev machine needs no mail
account to exercise the flows that trigger email.
"""

import logging
from html import escape

import httpx
from fastapi import status

from app.common.exceptions import EmailDeliveryError, EmailRejectedError
from app.core.config import settings
from app.core.constants import (
    ApiPrefix,
    Brevo,
    Email,
    Header,
    InvoiceStatus,
    Route,
    ServiceCode,
)
from app.core.messages import EmailTemplate
from app.schemas.invoice import (
    InvoiceLine,
    InvoicePaymentSnapshot,
    InvoiceSchema,
    InvoiceSettlement,
)
from app.services.invoice_payment import bank_lines

logger = logging.getLogger(__name__)

_STYLE_PAGE = (
    "margin:0;padding:24px;background:#f1f5f9;"
    "font-family:'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#0f172a;"
)
_STYLE_CARD = (
    "max-width:640px;margin:0 auto;background:#ffffff;border-radius:16px;"
    "overflow:hidden;box-shadow:0 10px 30px rgba(15,23,42,.12);"
)
_STYLE_HEADER = (
    # Warm header to match the app. The solid colour is declared first as a
    # fallback: several mail clients drop background-image entirely, and a
    # header that falls back to transparent would leave dark text on white
    # with no band at all.
    "padding:28px 32px;color:#23190f;"
    "background:#fde4cf;"
    "background:linear-gradient(135deg,#f8c9a1 0%,#fde4cf 45%,#ffffff 100%);"
)
_STYLE_BODY = "padding:28px 32px;"
_STYLE_TABLE = "width:100%;border-collapse:collapse;margin:18px 0;font-size:14px;"
_STYLE_TH = (
    "text-align:left;padding:10px 12px;background:#f1f5f9;"
    "border-bottom:2px solid #e2e8f0;font-weight:600;"
)
_STYLE_TD = "padding:10px 12px;border-bottom:1px solid #e2e8f0;"
_STYLE_TD_NUM = _STYLE_TD + "text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;"
_STYLE_WORK = "color:#64748b;font-size:12px;margin-top:3px;font-variant-numeric:tabular-nums;"
_STYLE_TOTAL = (
    "margin:20px 0;padding:18px 20px;border-radius:12px;background:#ecfeff;"
    "border:1px solid #a5f3fc;"
)
_STYLE_BANK = (
    "margin-top:20px;padding:16px 20px;border-radius:12px;"
    "background:#fffbeb;border:1px solid #fde68a;font-size:14px;"
)
_STYLE_BUTTON = (
    # Dark label on a pale wash, never white: white on this orange family
    # reads about 2.3:1. The border is what keeps it looking like a control
    # once the gradient lands on an almost-white card.
    "display:inline-block;padding:13px 26px;border-radius:10px;"
    "background:#f8c9a1;"
    "background:linear-gradient(135deg,#f8c9a1 0%,#fdf3ea 100%);"
    "border:1px solid #ef944f;"
    "color:#23190f;text-decoration:none;font-weight:600;"
)
_STYLE_FOOTER = "padding:18px 32px;background:#f8fafc;color:#64748b;font-size:12px;"

def _money(amount: float) -> str:
    return f"{amount:,.0f}{EmailTemplate.CURRENCY_SUFFIX}"


def _number(value: float | None) -> str:
    return "—" if value is None else f"{value:,.0f}"


async def send_email(
    to: str, subject: str, html_body: str, *, sensitive: bool = False
) -> None:
    """Deliver one message, or log it when no mail credential is configured."""
    if not settings.email_enabled:
        if sensitive:
            return
        # Name the missing half. Guessing which one is unset costs a deploy cycle.
        missing = "BREVO_API_KEY" if not settings.brevo_api_key else "EMAIL_FROM"
        logger.info(
            "Email disabled (%s not set) — message to %s not sent. Subject: %s",
            missing,
            to,
            subject,
        )
        logger.debug("Body:\n%s", html_body)
        return

    payload = {
        Brevo.FIELD_SENDER: {Brevo.FIELD_EMAIL: settings.email_from},
        Brevo.FIELD_TO: [{Brevo.FIELD_EMAIL: to}],
        Brevo.FIELD_SUBJECT: subject,
        Brevo.FIELD_HTML: html_body,
    }
    headers = {Header.API_KEY: settings.brevo_api_key}

    try:
        async with httpx.AsyncClient(timeout=Brevo.TIMEOUT_SECONDS) as client:
            response = await client.post(Brevo.API_URL, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        # Network-level failure. The key lives in a header, so nothing secret
        # reaches the log here.
        if not sensitive:
            logger.error("Mail provider unreachable for %s: %s", to, exc)
        raise EmailDeliveryError from exc

    if response.is_error:
        if not sensitive:
            logger.error(
                "Mail provider rejected the message to %s: %s %s",
                to,
                response.status_code,
                response.text,
            )
        if response.is_client_error and response.status_code != status.HTTP_408_REQUEST_TIMEOUT:
            raise EmailRejectedError
        raise EmailDeliveryError


def _shell(header_title: str, header_subtitle: str, body: str) -> str:
    """The branded card. An empty subtitle drops the line, for a mail whose body
    already opens with the same sentence."""
    subtitle = (
        f'<div style="opacity:.9;margin-top:6px;">{header_subtitle}</div>'
        if header_subtitle
        else ""
    )
    return (
        f'<div style="{_STYLE_PAGE}"><div style="{_STYLE_CARD}">'
        f'<div style="{_STYLE_HEADER}">'
        f'<div style="font-size:22px;font-weight:700;">{header_title}</div>'
        f"{subtitle}"
        f"</div>"
        f'<div style="{_STYLE_BODY}">{body}</div>'
        f'<div style="{_STYLE_FOOTER}">{EmailTemplate.INVOICE_FOOTER}</div>'
        f"</div></div>"
    )


def render_verification_email(verify_url: str) -> str:
    body = (
        f"<p>{EmailTemplate.VERIFY_INTRO}</p>"
        f'<p style="margin:24px 0;">'
        f'<a href="{verify_url}" style="{_STYLE_BUTTON}">{EmailTemplate.VERIFY_ACTION}</a>'
        f"</p>"
        f'<p style="color:#475569;font-size:14px;">'
        f"{EmailTemplate.VERIFY_CREDENTIALS_NOTE}</p>"
    )
    # The subtitle is display copy, never the URL: the link belongs to the
    # button alone, so the token does not sit in the open on screen.
    return _shell(
        EmailTemplate.VERIFY_HEADING, EmailTemplate.VERIFY_SUBTITLE, body
    )


def render_intake_email(link: str) -> str:
    body = (
        f"<p>{EmailTemplate.INTAKE_INTRO}</p>"
        f'<p><a href="{escape(link)}" style="{_STYLE_BUTTON}">'
        f"{EmailTemplate.INTAKE_ACTION}</a></p>"
    )
    return _shell(EmailTemplate.INTAKE_HEADING, "", body)


def _work(line: InvoiceLine, invoice: InvoiceSchema) -> str:
    """The arithmetic behind one line, in words."""
    is_metered = line.code in (ServiceCode.ELECTRICITY, ServiceCode.WATER)
    if is_metered:
        return EmailTemplate.WORK_METERED.format(
            old=_number(line.meter_old),
            new=_number(line.meter_new),
            usage=_number(line.quantity),
            unit=line.unit,
            price=_money(line.unit_price),
        )
    if invoice.days_in_period is not None:
        return EmailTemplate.WORK_FIXED_PRORATED.format(
            quantity=_number(line.quantity),
            price=_money(line.unit_price),
            days_stayed=invoice.days_stayed,
            days_in_period=invoice.days_in_period,
        )
    return EmailTemplate.WORK_FIXED.format(
        quantity=_number(line.quantity), price=_money(line.unit_price)
    )


def _row(name: str, work: str, amount: float) -> str:
    """Two columns, never six: a phone cannot scroll an email sideways, so the
    readings and the unit price fold under the name instead of beside it."""
    return (
        f'<tr><td style="{_STYLE_TD}">'
        f'<div style="font-weight:600;">{name}</div>'
        f'<div style="{_STYLE_WORK}">{work}</div></td>'
        f'<td style="{_STYLE_TD_NUM}"><b>{_money(amount)}</b></td></tr>'
    )


def _meter_rows(invoice: InvoiceSchema) -> str:
    rent_work = (
        EmailTemplate.WORK_RENT
        if invoice.days_in_period is None
        else EmailTemplate.WORK_RENT_PRORATED.format(
            days_stayed=invoice.days_stayed, days_in_period=invoice.days_in_period
        )
    )
    rows = [_row(EmailTemplate.ROW_RENT, rent_work, invoice.room_charge)]
    rows.extend(
        _row(line.name, _work(line, invoice), line.amount) for line in invoice.lines
    )
    return "".join(rows)


def _settlement_rows(settlement: InvoiceSettlement) -> str:
    """The breakdown above the headline, shown only when it says something.

    With nothing paid and nothing carried over the headline already equals the
    invoice total, so the rows would just restate it.
    """
    if settlement.previous_due <= 0 and settlement.paid_amount <= 0:
        return ""

    rows = [(EmailTemplate.INVOICE_TOTAL_LABEL, settlement.invoice_total)]
    if settlement.paid_amount > 0:
        rows.append((EmailTemplate.INVOICE_PAID_LABEL, settlement.paid_amount))
    if settlement.previous_due > 0:
        rows.append((EmailTemplate.INVOICE_PREVIOUS_DUE_LABEL, settlement.previous_due))

    cells = "".join(
        f'<tr><td style="{_STYLE_TD}">{label}</td>'
        f'<td style="{_STYLE_TD_NUM}">{_money(amount)}</td></tr>'
        for label, amount in rows
    )
    note = (
        f'<div style="{_STYLE_WORK}">{EmailTemplate.INVOICE_CARRY_OVER_NOTE}</div>'
        if settlement.previous_due > 0
        else ""
    )
    return f'<table style="{_STYLE_TABLE}"><tbody>{cells}</tbody></table>{note}'


def render_invoice_email(
    invoice: InvoiceSchema,
    settlement: InvoiceSettlement,
    snapshot: InvoicePaymentSnapshot | None = None,
) -> str:
    headers = "".join(
        f'<th style="{_STYLE_TH}">{label}</th>'
        for label in (EmailTemplate.COL_DESCRIPTION, EmailTemplate.COL_AMOUNT)
    )
    room_number = invoice.room_number or ""
    bank = "<br>".join(escape(line) for line in bank_lines(invoice, snapshot))
    qr_path = (
        Route.PUBLIC_INVOICE_QR.format(invoice_id=invoice.id, token=snapshot.qr_token)
        if snapshot is not None
        else None
    )

    subtitle = EmailTemplate.INVOICE_INTRO.format(
        room_number=room_number, period=invoice.period
    )
    body = (
        f"<p>{EmailTemplate.INVOICE_GREETING.format(tenant_name=invoice.tenant_name or '')}</p>"
        f"<p>{subtitle}</p>"
        f'<table style="{_STYLE_TABLE}"><thead><tr>{headers}</tr></thead>'
        f"<tbody>{_meter_rows(invoice)}</tbody></table>"
        f"{_settlement_rows(settlement)}"
        f'<div style="{_STYLE_TOTAL}">'
        f'<div style="color:#0e7490;font-size:13px;">'
        f"{EmailTemplate.INVOICE_AMOUNT_DUE_LABEL}</div>"
        f'<div style="font-size:28px;font-weight:800;color:#0f172a;">'
        f"{_money(settlement.amount_due)}</div>"
        f'<div style="color:#475569;font-size:13px;margin-top:6px;">'
        f"{EmailTemplate.INVOICE_DUE_LABEL}: {invoice.due_date:%d/%m/%Y}</div>"
        f"</div>"
        f'<div style="{_STYLE_BANK}">'
        f'<table role="presentation" style="width:100%;border-collapse:collapse;"><tr>'
        f'<td style="vertical-align:top;padding-right:12px;">'
        f'<div style="font-weight:700;margin-bottom:8px;">'
        f"{EmailTemplate.INVOICE_BANK_HEADING}</div>{bank}</td>"
        f"{_qr_cell(qr_url(qr_path))}</tr></table></div>"
    )
    return _shell(EmailTemplate.INVOICE_HEADING, subtitle, body)


def render_payment_email(invoice: InvoiceSchema, settlement: InvoiceSettlement) -> str:
    """Confirm what was collected; a part payment also states this period's rest.

    The remainder is `invoice_due`, never `amount_due`: the latter folds in
    earlier periods' debt, which this payment did not touch.
    """
    room_number = invoice.room_number or ""
    is_paid = invoice.status == InvoiceStatus.PAID
    heading = (
        EmailTemplate.PAYMENT_HEADING_PAID if is_paid else EmailTemplate.PAYMENT_HEADING_PARTIAL
    )
    intro = (
        EmailTemplate.PAYMENT_INTRO_PAID if is_paid else EmailTemplate.PAYMENT_INTRO_PARTIAL
    ).format(room_number=room_number, period=invoice.period)

    rows = [(EmailTemplate.PAYMENT_RECEIVED_LABEL, settlement.paid_amount)]
    if not is_paid:
        rows.append((EmailTemplate.PAYMENT_REMAINING_LABEL, settlement.invoice_due))
    cells = "".join(
        f'<tr><td style="{_STYLE_TD}">{label}</td>'
        f'<td style="{_STYLE_TD_NUM}"><b>{_money(amount)}</b></td></tr>'
        for label, amount in rows
    )
    body = (
        f"<p>{EmailTemplate.INVOICE_GREETING.format(tenant_name=invoice.tenant_name or '')}</p>"
        f"<p>{intro}</p>"
        f'<table style="{_STYLE_TABLE}"><tbody>{cells}</tbody></table>'
    )
    # The body opens with the same sentence, so the header carries only the title.
    return _shell(heading, "", body)


def qr_url(path: str | None = None) -> str:
    """Where a mail client fetches the QR: the API route, on the public origin."""
    base = f"{settings.public_base_url.rstrip('/')}{ApiPrefix.ROOT}{ApiPrefix.V1}"
    return (
        f"{base}{path}"
        if path
        else f"{base}{Route.PUBLIC_PAYMENT_QR}?v={Email.PAYMENT_QR_VERSION}"
    )


def _qr_cell(src: str) -> str:
    """The bank's QR in its own table cell, beside the transfer details.

    Linked by public URL rather than embedded: mail clients drop base64 images in
    HTML, so the image has to live somewhere the recipient's client can fetch it.
    On a local run `PUBLIC_BASE_URL` is localhost and the image shows broken; the
    bank lines beside it still carry everything needed to transfer.
    """
    return (
        f'<td style="vertical-align:top;width:{Email.PAYMENT_QR_WIDTH}px;text-align:center;">'
        f'<img src="{src}" alt="{EmailTemplate.INVOICE_QR_ALT}" '
        f'width="{Email.PAYMENT_QR_WIDTH}" style="display:block;width:100%;height:auto;">'
        f'<div style="{_STYLE_WORK}">{EmailTemplate.INVOICE_QR_HINT}</div>'
        f"</td>"
    )

