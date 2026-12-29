from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.common.validators import matches_format, one_of
from app.core.constants import Business, InvoiceStatus, Limits
from app.core.messages import ErrorMessage


class InvoiceLine(BaseModel):
    """A frozen copy of one charge.

    The unit price is snapshotted at issue time so editing master data later
    never rewrites the history of an already-issued invoice.
    """

    code: str
    name: str
    unit: str
    unit_price: float
    quantity: float
    amount: float
    meter_old: float | None = None
    meter_new: float | None = None


class InvoiceSchema(BaseModel):
    id: str
    room_id: str
    room_number: str | None = None
    contract_id: str
    # Copied from the room when the invoice is first written.
    building_id: str | None = None
    tenant_name: str | None = None
    tenant_email: str | None = None
    period: str
    room_charge: float
    lines: list[InvoiceLine]
    total: float
    paid_amount: float
    status: str
    due_date: datetime
    sent_at: datetime | None
    created_at: datetime
    # Set only on a final invoice, which bills rent and fixed fees for the days
    # stayed out of the days in the period.
    days_stayed: int | None = None
    days_in_period: int | None = None


class InvoicePaymentSnapshot(BaseModel):
    """Internal bank details for the first issue of an invoice."""

    bank_name: str
    bank_bin: str
    account_number: str
    account_holder: str
    qr_payload: str
    qr_token: str


class FinalInvoiceInput(BaseModel):
    """The move-out day plus the meters read on it."""

    move_out_date: str
    electric_new: float = Field(ge=0, le=Limits.METER_MAX)
    water_new: float = Field(ge=0, le=Limits.METER_MAX)

    @field_validator("move_out_date")
    @classmethod
    def _valid_date(cls, value: str) -> str:
        if not matches_format(value, Business.DATE_FORMAT):
            raise ValueError(ErrorMessage.DATE_FORMAT_INVALID)
        return value


class InvoiceSettlement(BaseModel):
    """What the tenant must actually transfer for one invoice, right now.

    Kept out of `InvoiceSchema` on purpose: that model is a snapshot of one
    document, while these numbers are derived from several. Folding them in
    would make every list endpoint compute them N times over.

    The four amounts constrain each other (`amount_due = invoice_due +
    previous_due`), so they travel together rather than as loose floats a caller
    could pass in the wrong order.
    """

    invoice_total: float
    paid_amount: float
    invoice_due: float
    previous_due: float
    amount_due: float
    earliest_due_date: datetime | None = None


class InvoicePayment(BaseModel):
    paid_amount: float = Field(ge=0, le=Limits.MONEY_MAX)


class InvoiceDispatchResult(BaseModel):
    """What one dispatch run did.

    `failed` exists so a run where every send was refused cannot look like a run
    with nothing to do — both would otherwise report sent=0 and a green cron.
    """

    sent: int
    failed: int = 0


class InvoiceStatusUpdate(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def _valid_status(cls, value: str) -> str:
        return one_of(value, InvoiceStatus.ALL)
