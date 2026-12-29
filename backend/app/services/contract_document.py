"""The printed rental contract: the owner's Word template, blanks filled in.

Only blanks the system has data for are filled; every other blank keeps its
dots so it can be written in by hand. What goes where is the table in
`_fields`. Rent is the room's `base_price`, the same field an invoice bills the
rent line from (`invoice_service.upsert_for_period`) — a contract has no price
of its own.

Section 5.1 reads the building's price list. A line is filled only when its
unit is one the template can state: electricity per kWh and water per m³. Wifi is
printed per person; a per-room price (the default) is filled too, with "Người"
reworded to "Phòng" so the line still states the right amount. "Phí dịch vụ
chung" (lift, cleaning, rubbish) takes the sanitation fee, a per-room amount in
the default list, so "người" becomes "phòng" there too. The EV line is the
invoice formula: the rate per vehicle times the contract's count.
"""

import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.common.building_access import BuildingAccess
from app.common.docx_fill import DocxTemplate, ExtraLine, ExtraLines, FieldFill
from app.common.exceptions import NotFoundError
from app.common.money import group_thousands, to_vnd, to_words_vi
from app.core.config import settings
from app.core.constants import (
    BuildingTemplateId,
    ContractDocument,
    DocxField,
    Field,
    FillMode,
    Pagination,
    ServiceCategory,
    ServiceCode,
    ServiceUnit,
)
from app.core.messages import ContractDocText, ErrorMessage
from app.schemas.building import ContractSettingsSnapshot
from app.schemas.contract import ContractSchema
from app.services.building import default_payment
from app.services.contract import contract_service
from app.services.household import household_service
from app.services.room import room_service
from app.services.service_setting import service_applies, service_setting_service

_TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / ContractDocument.TEMPLATE_DIR
    / ContractDocument.TEMPLATE_FILE
)

_NO_REWORD: tuple[tuple[str, str], ...] = ()
# (label, price-list code, {unit it may be priced in: words to reword after the blank})
_PRICE_LINES: tuple[tuple[str, str, dict[str, tuple[tuple[str, str], ...]]], ...] = (
    (DocxField.ELECTRICITY, ServiceCode.ELECTRICITY, {ServiceUnit.PER_KWH: _NO_REWORD}),
    (DocxField.WATER, ServiceCode.WATER, {ServiceUnit.PER_CUBIC_METER: _NO_REWORD}),
    (
        DocxField.INTERNET,
        ServiceCode.INTERNET,
        {
            ServiceUnit.PER_PERSON: _NO_REWORD,
            ServiceUnit.PER_ROOM: ((DocxField.INTERNET_PERSON_UNIT, ContractDocText.ROOM_UNIT),),
        },
    ),
    (
        # The template names cleaning and rubbish; the price list's sanitation fee.
        DocxField.COMMON_FEE,
        ServiceCode.SANITATION,
        {
            ServiceUnit.PER_PERSON: _NO_REWORD,
            ServiceUnit.PER_MONTH: (
                (DocxField.COMMON_FEE_PERSON_UNIT, ContractDocText.ROOM_UNIT_LOWER),
            ),
            ServiceUnit.PER_ROOM: (
                (DocxField.COMMON_FEE_PERSON_UNIT, ContractDocText.ROOM_UNIT_LOWER),
            ),
        },
    ),
)

# Fixed services the template has its own line for; any other active fixed service
# gets a line added to 5.1.
_TEMPLATE_SERVICES = (ServiceCode.INTERNET, ServiceCode.SANITATION, ServiceCode.EV_CHARGING)
_RATE_TEXT = {
    ServiceUnit.PER_MONTH: ContractDocText.RATE_PER_MONTH,
    ServiceUnit.PER_ROOM: ContractDocText.RATE_PER_ROOM,
    ServiceUnit.PER_PERSON: ContractDocText.RATE_PER_PERSON,
    ServiceUnit.PER_EV: ContractDocText.RATE_PER_EV,
}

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


def _date_or_none(moment: datetime | None) -> str | None:
    return ContractDocText.DATE.format(*_day_parts(moment)) if moment else None


def _money_or_none(amount: float) -> str | None:
    return group_thousands(amount) if amount > 0 else None


def _slug(value: str) -> str:
    plain = unicodedata.normalize("NFKD", value.translate(_D_STROKE))
    ascii_only = plain.encode("ascii", errors="ignore").decode("ascii")
    return _FILENAME_UNSAFE.sub("-", ascii_only).strip("-")


class ContractDocumentService:
    def template(self) -> bytes:
        """Load the bundled Room Rental v1 template."""
        return _TEMPLATE_PATH.read_bytes()

    async def render(
        self, contract_id: str, access: BuildingAccess
    ) -> tuple[ContractSchema, bytes]:
        contract, snapshot = await contract_service.for_export(contract_id, access)
        legacy_path = settings.legacy_contract_template_path if snapshot is None else None
        room = await room_service.get_document(contract.room_id)
        if not access.admin and contract.building_id != room.get(Field.BUILDING_ID):
            raise NotFoundError(ErrorMessage.ROOM_NOT_FOUND)
        snapshot = snapshot or ContractSettingsSnapshot(
            party_a=settings.legacy_contract_party_a,
            contact_phone=settings.legacy_contract_contact_phone,
            zalo_phone=settings.legacy_contract_zalo_phone,
            payment=default_payment(),
        )
        an_cu_home = snapshot.contract_template_id == BuildingTemplateId.AN_CU_HOME
        if legacy_path is not None:
            template = legacy_path.read_bytes()
        elif an_cu_home:
            template = _TEMPLATE_PATH.with_name(ContractDocument.AN_CU_HOME_FILE).read_bytes()
        else:
            template = self.template()

        signed_on = (
            _day_parts(date.today())[:2]
            if legacy_path is not None
            else _day_parts(contract.created_at)
        )
        fields = await self._fields(contract, room, signed_on, an_cu_home=an_cu_home)
        if legacy_path is None:
            fields += self._settings_fields(snapshot)
        extras = await self._extra_services(contract, an_cu_home=an_cu_home)
        return contract, DocxTemplate(template).fill(fields, extras)

    @staticmethod
    def _settings_fields(snapshot: ContractSettingsSnapshot) -> list[FieldFill]:
        party = snapshot.party_a
        payment = snapshot.payment
        party_a = (DocxField.PARTY_A_SECTION, DocxField.TENANT_SECTION_START)
        phones = dict.fromkeys(
            phone for phone in (snapshot.contact_phone, snapshot.zalo_phone) if phone
        )
        contact = ContractDocText.CONTACT_SEPARATION.join(phones) or None
        return [
            FieldFill(DocxField.PARTY_A_NAME, (party.name if party else None,), region=party_a),
            FieldFill(DocxField.PARTY_A_ID, (party.id_number if party else None,), region=party_a),
            FieldFill(
                DocxField.PARTY_A_ADDRESS, (party.address if party else None,), region=party_a
            ),
            FieldFill(DocxField.PARTY_A_CONTACT, (contact,), region=party_a),
            FieldFill(
                DocxField.PARTY_A_ACCOUNT,
                (ContractDocText.BANK_ACCOUNT.format(**payment.model_dump()) if payment else None,),
                region=party_a,
            ),
            FieldFill(DocxField.PREMISES_ADDRESS, (snapshot.building_address,)),
            FieldFill(DocxField.HANDOVER_ADDRESS, (snapshot.building_address,)),
            FieldFill(DocxField.RULES_ADDRESS, (snapshot.building_address,)),
        ]

    def filename(self, contract: ContractSchema) -> str:
        return ContractDocText.FILENAME.format(
            room_number=_slug(contract.room_number or ""),
            tenant=_slug(contract.tenant_name) or ContractDocText.FILENAME_FALLBACK,
        )

    async def _fields(
        self,
        contract: ContractSchema,
        room: dict[str, Any],
        signed_on: tuple[str, ...],
        *,
        an_cu_home: bool,
    ) -> list[FieldFill]:
        residents, _ = await household_service.list_residents(
            contract.id, 0, ContractDocument.RESIDENT_LINES
        )
        vehicles, vehicle_count = await household_service.list_vehicles(
            contract.id, 0, Pagination.GRID_SIZE
        )
        # Rounded once, so the figure and the amount in words are the same number.
        rent = to_vnd(float(room.get(Field.BASE_PRICE, 0)))

        party_b = (DocxField.TENANT_SECTION_START, DocxField.TENANT_SECTION_END)
        fields = [
            FieldFill(DocxField.SIGNED_ON, signed_on),
            FieldFill(DocxField.TENANT_NAME, (contract.tenant_name,), region=party_b),
            FieldFill(
                DocxField.TENANT_ID_CARD,
                (
                    contract.tenant_id_card,
                    _date_or_none(contract.tenant_id_card_date),
                    contract.tenant_id_card_place,
                ),
                region=party_b,
            ),
            FieldFill(
                DocxField.TENANT_BIRTH_DATE,
                (_date_or_none(contract.tenant_birth_date),),
                region=party_b,
            ),
            FieldFill(DocxField.TENANT_OCCUPATION, (contract.tenant_occupation,), region=party_b),
            FieldFill(DocxField.TENANT_ADDRESS, (contract.tenant_address,), region=party_b),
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
        fields += await self._price_fields(contract, an_cu_home=an_cu_home)
        return fields

    async def _extra_services(
        self, contract: ContractSchema, *, an_cu_home: bool
    ) -> list[ExtraLines]:
        """Active fixed services the template has no line for, one line each,
        placed after the electric-vehicle line that ends the template's list.
        Only services that concern this contract (`service_applies`): the
        washing machine is printed only when the contract ticks it."""
        building_id = contract.building_id
        if building_id is None:
            return []
        prices = await service_setting_service.active_map(str(building_id))
        rows = sorted(
            (
                row
                for code, row in prices.items()
                if (code not in _TEMPLATE_SERVICES or (an_cu_home and code == ServiceCode.INTERNET))
                and row.get(Field.CATEGORY) == ServiceCategory.FIXED
                and row.get(Field.UNIT) in _RATE_TEXT
                and service_applies(
                    code,
                    str(row.get(Field.UNIT)),
                    electric_vehicles=contract.electric_vehicles,
                    uses_laundry=contract.uses_laundry,
                )
            ),
            key=lambda row: str(row.get(Field.NAME, "")),
        )
        lines = tuple(
            ExtraLine(
                ContractDocText.EXTRA_LABEL.format(name=row[Field.NAME]),
                group_thousands(float(row.get(Field.UNIT_PRICE, 0))),
                ContractDocText.EXTRA_SUFFIX.format(rate=_RATE_TEXT[str(row[Field.UNIT])]),
            )
            for row in rows
            if row.get(Field.NAME)
        )
        anchor = DocxField.AN_CU_HOME_LAST_FEE if an_cu_home else DocxField.EV_FEE
        return [ExtraLines(anchor, lines)]

    async def _price_fields(
        self, contract: ContractSchema, *, an_cu_home: bool
    ) -> list[FieldFill]:
        building_id = contract.building_id
        if building_id is None:
            return []
        prices = await service_setting_service.active_map(str(building_id))

        def price_of(code: str, unit: str) -> float | None:
            row = prices.get(code)
            if row is None or row.get(Field.UNIT) != unit:
                return None
            return float(row.get(Field.UNIT_PRICE, 0))

        fields = [
            FieldFill(label, (group_thousands(price),), reword=reword)
            for label, code, units in _PRICE_LINES
            if not (an_cu_home and code == ServiceCode.INTERNET)
            for unit, reword in units.items()
            if (price := price_of(code, unit)) is not None
        ]
        ev_price = price_of(ServiceCode.EV_CHARGING, ServiceUnit.PER_EV)
        if ev_price is not None:
            # The invoice formula: the rate per vehicle times the contract's count.
            # With no vehicle yet the rate alone is printed, as the price list has it.
            text = (
                ContractDocText.EV_FEE.format(
                    price=group_thousands(ev_price), count=contract.electric_vehicles
                )
                if contract.electric_vehicles > 0
                else ContractDocText.EV_RATE.format(price=group_thousands(ev_price))
            )
            if an_cu_home:
                # This layout prints the unit itself and has a separate, unpriced
                # commercial EV category. The system rate is for ordinary EVs.
                fields.append(FieldFill(DocxField.AN_CU_HOME_EV_FEE, (group_thousands(ev_price),)))
            else:
                fields.append(FieldFill(DocxField.EV_FEE, (text,)))
        return fields


contract_document_service = ContractDocumentService()
