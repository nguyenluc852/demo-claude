"""The printed rental contract: the owner's Word template, blanks filled in.

Only blanks the system has data for are filled; every other blank keeps its
dots so it can be written in by hand. What goes where is the table in
`_fields`. Rent is the room's `base_price`, the same field an invoice bills the
rent line from (`invoice_service.upsert_for_period`) — a contract has no price
of its own.

A price-list line is filled only when its unit is the one the template prints
next to it: the template prices wifi per person, and writing a per-room price
there would state the wrong amount. There is no price-list code for the
template's "Phí dịch vụ chung" (lift, cleaning, rubbish per person), so that
line is never filled.
"""

import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.common.docx_fill import DocxTemplate, FieldFill
from app.common.money import group_thousands, to_vnd, to_words_vi
from app.core.constants import (
    ContractDocument,
    DocxField,
    Field,
    FillMode,
    Pagination,
    ServiceCode,
    ServiceUnit,
)
from app.core.messages import ContractDocText
from app.schemas.contract import ContractSchema
from app.services.contract import contract_service
from app.services.household import household_service
from app.services.room import room_service
from app.services.service_setting import service_setting_service

_TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1] / ContractDocument.TEMPLATE_DIR
    / ContractDocument.TEMPLATE_FILE
)

# (label, price-list code, the unit the template prints after the blank)
_PRICE_LINES: tuple[tuple[str, str, str], ...] = (
    (DocxField.ELECTRICITY, ServiceCode.ELECTRICITY, ServiceUnit.PER_KWH),
    (DocxField.WATER, ServiceCode.WATER, ServiceUnit.PER_CUBIC_METER),
    (DocxField.INTERNET, ServiceCode.INTERNET, ServiceUnit.PER_PERSON),
)

_FILENAME_UNSAFE = re.compile(r"[^A-Za-z0-9.]+")
# NFKD splits accents off every Vietnamese letter except đ, which is its own letter.
_D_STROKE = str.maketrans({"đ": "d", "Đ": "D"})


def _day_parts(moment: date | datetime) -> tuple[str, str, str]:
    return f"{moment.day:02d}", f"{moment.month:02d}", f"{moment.year}"


def _months(start: datetime, end: datetime) -> int:
    days = (end - start).days
    return max(ContractDocument.MIN_MONTHS, round(days / ContractDocument.DAYS_PER_MONTH))


def _area(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ContractDocText.DECIMAL_SEPARATOR)


def _money_or_none(amount: float) -> str | None:
    return group_thousands(amount) if amount > 0 else None


def _slug(value: str) -> str:
    plain = unicodedata.normalize("NFKD", value.translate(_D_STROKE))
    ascii_only = plain.encode("ascii", errors="ignore").decode("ascii")
    return _FILENAME_UNSAFE.sub("-", ascii_only).strip("-")


class ContractDocumentService:
    def template(self) -> bytes:
        """Read on every call, so replacing the file needs no restart."""
        return _TEMPLATE_PATH.read_bytes()

    async def render(self, contract_id: str) -> tuple[ContractSchema, bytes]:
        contract = await contract_service.get(contract_id)
        room = await room_service.get_document(contract.room_id)
        fields = await self._fields(contract, room)
        return contract, DocxTemplate(self.template()).fill(fields)

    def filename(self, contract: ContractSchema) -> str:
        return ContractDocText.FILENAME.format(
            room_number=_slug(contract.room_number or ""),
            tenant=_slug(contract.tenant_name) or ContractDocText.FILENAME_FALLBACK,
        )

    async def _fields(self, contract: ContractSchema, room: dict[str, Any]) -> list[FieldFill]:
        residents, _ = await household_service.list_residents(
            contract.id, 0, ContractDocument.RESIDENT_LINES
        )
        vehicles, vehicle_count = await household_service.list_vehicles(
            contract.id, 0, Pagination.GRID_SIZE
        )
        # Rounded once, so the figure and the amount in words are the same number.
        rent = to_vnd(float(room.get(Field.BASE_PRICE, 0)))
        today = _day_parts(date.today())

        party_b = (DocxField.TENANT_SECTION_START, DocxField.TENANT_SECTION_END)
        fields = [
            FieldFill(DocxField.SIGNED_ON, today[:2]),
            FieldFill(DocxField.TENANT_NAME, (contract.tenant_name,), region=party_b),
            FieldFill(DocxField.TENANT_ID_CARD, (contract.tenant_id_card,), region=party_b),
            FieldFill(DocxField.TENANT_PHONE, (contract.tenant_phone,), region=party_b),
            FieldFill(
                DocxField.MOTORBIKES,
                (str(vehicle_count) if vehicle_count else None,),
                region=party_b,
            ),
            FieldFill(
                DocxField.PLATES,
                (ContractDocText.LIST_SEPARATOR.join(v.plate for v in vehicles) or None,),
                region=party_b,
            ),
            FieldFill(
                DocxField.OCCUPANTS,
                (str(contract.occupants),),
                mode=FillMode.BLANK,
                region=party_b,
            ),
            *(
                FieldFill(
                    DocxField.RESIDENT,
                    (r.full_name,),
                    occurrence=i,
                    mode=FillMode.BLANK,
                    region=party_b,
                )
                for i, r in enumerate(residents)
            ),
            FieldFill(
                DocxField.ROOM_AND_FLOOR,
                (str(room.get(Field.ROOM_NUMBER, "")) or None, str(room.get(Field.FLOOR, ""))),
            ),
            FieldFill(
                DocxField.AREA,
                (_area(float(room[Field.AREA])) if room.get(Field.AREA) else None,),
            ),
            FieldFill(
                DocxField.TERM,
                (
                    str(_months(contract.start_date, contract.end_date)),
                    *_day_parts(contract.start_date),
                    *_day_parts(contract.end_date),
                ),
            ),
            FieldFill(DocxField.RENT, (_money_or_none(rent),)),
            FieldFill(
                DocxField.RENT_IN_WORDS,
                (
                    ContractDocText.AMOUNT_IN_WORDS.format(words=to_words_vi(int(rent)))
                    if rent > 0
                    else None,
                ),
            ),
            FieldFill(DocxField.DEPOSIT, (_money_or_none(contract.deposit),)),
        ]
        fields += await self._price_fields(contract, room)
        return fields

    async def _price_fields(
        self, contract: ContractSchema, room: dict[str, Any]
    ) -> list[FieldFill]:
        building_id = room.get(Field.BUILDING_ID)
        if building_id is None:
            return []
        prices = await service_setting_service.active_map(str(building_id))

        def price_of(code: str, unit: str) -> float | None:
            row = prices.get(code)
            if row is None or row.get(Field.UNIT) != unit:
                return None
            return float(row.get(Field.UNIT_PRICE, 0))

        fields = [
            FieldFill(label, (group_thousands(price),))
            for label, code, unit in _PRICE_LINES
            if (price := price_of(code, unit)) is not None
        ]
        ev_price = price_of(ServiceCode.EV_CHARGING, ServiceUnit.PER_EV)
        if contract.electric_vehicles > 0 and ev_price is not None:
            fields.append(
                FieldFill(
                    DocxField.EV_FEE,
                    (
                        ContractDocText.EV_FEE.format(
                            price=group_thousands(ev_price), count=contract.electric_vehicles
                        ),
                    ),
                )
            )
        return fields


contract_document_service = ContractDocumentService()
