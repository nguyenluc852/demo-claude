"""Payment instructions shared by invoice exports."""

from secrets import token_urlsafe

from app.common.vietqr import account_transfer_payload
from app.core.constants import VietQr
from app.core.messages import EmailTemplate
from app.schemas.invoice import InvoicePaymentSnapshot, InvoiceSchema
from app.services.building import building_service, default_payment


async def payment_snapshot_for(building_id: str | None) -> InvoicePaymentSnapshot:
    payment = (await building_service.settings_for(building_id)).payment or default_payment()
    return InvoicePaymentSnapshot(
        bank_name=payment.bank_name,
        bank_bin=payment.bank_bin,
        account_number=payment.account_number,
        account_holder=payment.account_holder,
        qr_payload=account_transfer_payload(payment),
        qr_token=token_urlsafe(VietQr.TOKEN_BYTES),
    )


def bank_lines(invoice: InvoiceSchema, snapshot: InvoicePaymentSnapshot | None) -> tuple[str, ...]:
    reference = {"room_number": invoice.room_number or "", "period": invoice.period}
    if snapshot is None:
        return tuple(line.format(**reference) for line in EmailTemplate.INVOICE_BANK_LINES)
    return tuple(
        line.format(
            **reference,
            bank_name=snapshot.bank_name,
            account_number=snapshot.account_number,
            account_holder=snapshot.account_holder,
        )
        for line in EmailTemplate.INVOICE_CONFIGURED_BANK_LINES
    )
