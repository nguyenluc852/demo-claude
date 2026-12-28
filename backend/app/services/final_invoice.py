"""The final invoice: the period a tenant moves out in, billed by the days stayed.

It is the same invoice the period's meter reading would produce, so it goes
through the same `meter_service.save` path and replaces that period's draft
rather than adding a second invoice. Ending the contract stays a separate step,
taken afterwards: meters can only be recorded while the contract is live.
"""

from datetime import datetime

from app.common.building_access import BuildingAccess
from app.common.exceptions import BadRequestError, ConflictError, NotFoundError
from app.common.periods import current_period, format_period, proration_for
from app.core.constants import Business, ContractStatus, Field, InvoiceStatus
from app.core.messages import ErrorMessage
from app.schemas.invoice import FinalInvoiceInput, InvoiceSchema
from app.schemas.meter import MeterReadingSave
from app.services.contract import contract_service
from app.services.invoice import invoice_service
from app.services.meter import meter_service


class FinalInvoiceService:
    async def issue(
        self, contract_id: str, payload: FinalInvoiceInput, access: BuildingAccess
    ) -> InvoiceSchema:
        contract = await contract_service.authorize(contract_id, access, write=True)
        if contract[Field.STATUS] not in ContractStatus.LIVE:
            raise NotFoundError(ErrorMessage.METER_NO_ACTIVE_CONTRACT)

        move_out = datetime.strptime(payload.move_out_date, Business.DATE_FORMAT).date()
        try:
            proration = proration_for(move_out, contract[Field.START_DATE].date())
        except ValueError as exc:
            raise BadRequestError(ErrorMessage.FINAL_INVOICE_DATE_INVALID) from exc

        room_id = str(contract[Field.ROOM_ID])
        period = format_period(move_out)
        # A date in a future period would bill readings that cannot exist yet.
        if period > current_period():
            raise BadRequestError(ErrorMessage.FINAL_INVOICE_DATE_FUTURE)
        # Checked before anything is written: an issued invoice is never rebuilt.
        existing = await invoice_service.find_for_period(room_id, period)
        if existing and existing.get(Field.BUILDING_ID) != contract.get(Field.BUILDING_ID):
            raise NotFoundError(ErrorMessage.INVOICE_NOT_FOUND)
        if existing is not None and existing[Field.STATUS] != InvoiceStatus.DRAFT:
            raise ConflictError(ErrorMessage.FINAL_INVOICE_ALREADY_ISSUED)

        await meter_service.save(
            room_id,
            MeterReadingSave(
                period=period, electric_new=payload.electric_new, water_new=payload.water_new
            ),
            proration,
            access=access,
            expected_contract_id=str(contract[Field.ID]),
        )
        invoice = await invoice_service.find_for_period(room_id, period)
        if invoice is None:  # pragma: no cover — save() always bills both meters
            raise NotFoundError(ErrorMessage.INVOICE_NOT_FOUND)
        return await invoice_service.get(str(invoice[Field.ID]), access=access, write=True)


final_invoice_service = FinalInvoiceService()
