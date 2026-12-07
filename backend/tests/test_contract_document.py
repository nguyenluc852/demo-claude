"""GET /contracts/{id}/document: the owner's Word template, blanks filled from the contract."""

import io
import re
import zipfile
from datetime import date
from typing import Any
from xml.etree import ElementTree

import pytest
from bson import ObjectId
from fastapi import status
from fastapi.testclient import TestClient

from app.common.money import group_thousands, to_words_vi
from app.core.constants import (
    AuthScheme,
    Collection,
    DocxField,
    Field,
    Header,
    MediaType,
    Route,
    ServiceCode,
    ServiceUnit,
)
from app.core.messages import ContractDocText, ErrorCode, ErrorMessage
from app.services.contract_document import contract_document_service
from tests.conftest import API
from tests.docx_helpers import (
    DOCUMENT_XML,
    bold_texts,
    document_xml,
    entries,
    full_text,
    paragraph_texts,
    paragraph_with,
    structure_only,
    template_bytes,
)
from tests.factories import building_services, create_contract, create_room

START = "2026-01-01T00:00:00Z"
END = "2026-06-30T00:00:00Z"
# The template's own "Họ tên" lines, before anything is filled in.
TEMPLATE_RESIDENT_LINES = [t for t in paragraph_texts(template_bytes()) if t.startswith("Họ tên")]


def _url(contract_id: str) -> str:
    return f"{API}{Route.CONTRACT_DOCUMENT.format(contract_id=contract_id)}"


def _download(client: TestClient, auth: dict[str, str], contract_id: str) -> bytes:
    response = client.get(_url(contract_id), headers=auth)
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.content


def _contract(
    client: TestClient, auth: dict[str, str], room: dict[str, Any] | None = None, **overrides: Any
) -> dict[str, Any]:
    room = room or create_room(client, auth)
    payload: dict[str, Any] = {"start_date": START, "end_date": END, **overrides}
    return create_contract(client, auth, room["id"], **payload)


def _add_resident(client: TestClient, auth: dict[str, str], contract_id: str, name: str) -> None:
    response = client.post(
        f"{API}{Route.CONTRACT_RESIDENTS.format(contract_id=contract_id)}",
        json={"full_name": name, "id_card": f"0{abs(hash(name)) % 10**9:09d}"},
        headers=auth,
    )
    assert response.status_code == status.HTTP_201_CREATED, response.text


def _add_vehicle(client: TestClient, auth: dict[str, str], contract_id: str, plate: str) -> None:
    response = client.post(
        f"{API}{Route.CONTRACT_VEHICLES.format(contract_id=contract_id)}",
        json={"plate": plate},
        headers=auth,
    )
    assert response.status_code == status.HTTP_201_CREATED, response.text


def _set_service(
    client: TestClient, auth: dict[str, str], building_id: str, code: str, **changes: Any
) -> None:
    service = next(s for s in building_services(client, auth, building_id) if s["code"] == code)
    response = client.patch(
        f"{API}{Route.SERVICE_DETAIL.format(service_id=service['id'])}", json=changes, headers=auth
    )
    assert response.status_code == status.HTTP_200_OK, response.text


def _residents(data: bytes) -> list[str]:
    return [t for t in paragraph_texts(data) if t.startswith("Họ tên")]


def test_fills_known_fields(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth, room_number="203", floor=2, area=25.5, base_price=3_500_000)
    contract = _contract(client, auth, room, occupants=3)
    _add_resident(client, auth, contract["id"], "Trần Thị B")
    _add_resident(client, auth, contract["id"], "Lê Văn C")
    _add_vehicle(client, auth, contract["id"], "29A1-123.45")

    data = _download(client, auth, contract["id"])
    today = date.today()

    assert paragraph_with(data, DocxField.SIGNED_ON).startswith(
        f"Hôm nay, ngày {today.day:02d} tháng {today.month:02d} năm"
    )
    assert f"{DocxField.TENANT_NAME} {contract['tenant_name']}" in full_text(data)
    assert paragraph_with(data, DocxField.TENANT_ID_CARD).startswith(
        f"{DocxField.TENANT_ID_CARD} {contract['tenant_id_card']} Cấp"
    )
    assert f"{DocxField.TENANT_PHONE} {contract['tenant_phone']}" in full_text(data)
    # The template spaces these labels "Số xe máy :", unlike the constants.
    assert paragraph_with(data, "Số xe máy") == "Số xe máy : 1"
    assert paragraph_with(data, "Biển số xe") == "Biển số xe : 29A112345"
    assert paragraph_with(data, "Số người ở") == "Số người ở : 3"
    residents = _residents(data)
    assert "Trần Thị B" in residents[0] and "Lê Văn C" in residents[1]
    assert residents[2:] == TEMPLATE_RESIDENT_LINES[2:]
    assert "số phòng 203, tầng 2, " in full_text(data)
    assert "diện tích sử dụng 25,5 m²" in full_text(data)
    assert paragraph_with(data, DocxField.TERM).startswith(
        f"{DocxField.TERM} 6 tháng, từ 01/01/2026 đến hết 30/06/2026 (“Thời Hạn Thuê”)."
    )
    assert paragraph_with(data, DocxField.RENT).startswith(
        f"{DocxField.RENT} {group_thousands(3_500_000)} VNĐ/tháng"
    )
    words = ContractDocText.AMOUNT_IN_WORDS.format(words=to_words_vi(3_500_000))
    assert f"{DocxField.RENT_IN_WORDS} {words})." in full_text(data)
    assert f"{DocxField.DEPOSIT}  {group_thousands(3_000_000)}  VNĐ" in full_text(data)
    # Default price list of the building the room is in; units are template text.
    assert f"{DocxField.ELECTRICITY} {group_thousands(3_500)} VNĐ/kWh;" in full_text(data)
    assert f"{DocxField.WATER} {group_thousands(25_000)} VNĐ/m³;" in full_text(data)


def test_fractional_rent_number_and_words_agree(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth, base_price=3_500_000.6)
    contract = _contract(client, auth, room)
    data = _download(client, auth, contract["id"])

    assert paragraph_with(data, DocxField.RENT).startswith(
        f"{DocxField.RENT} {group_thousands(3_500_001)} VNĐ/tháng"
    )
    words = ContractDocText.AMOUNT_IN_WORDS.format(words=to_words_vi(3_500_001))
    assert f"{DocxField.RENT_IN_WORDS} {words})." in full_text(data)


def test_unknown_fields_left_blank(client: TestClient, auth: dict[str, str]) -> None:
    contract = _contract(client, auth)
    data = _download(client, auth, contract["id"])
    original = paragraph_texts(template_bytes())

    for label in ("(Số: ", "Ngày sinh:", "Nghề nghiệp:", "Địa chỉ thường trú:", "Phí gửi xe:"):
        assert paragraph_with(data, label) == next(t for t in original if label in t)
    assert "Cấp ngày: ………………...  Nơi cấp: ……" in full_text(data)
    assert "Sinh năm : " in full_text(data)


def test_common_fee_takes_the_sanitation_price(client: TestClient, auth: dict[str, str]) -> None:
    data = _download(client, auth, _contract(client, auth)["id"])
    assert (
        f"{DocxField.COMMON_FEE} {group_thousands(30_000)} VNĐ/phòng/tháng (Thang máy"
        in full_text(data)
    )


def test_common_fee_priced_per_person_keeps_template_unit(
    client: TestClient, auth: dict[str, str]
) -> None:
    room = create_room(client, auth)
    _set_service(
        client, auth, room["building_id"], ServiceCode.SANITATION,
        unit=ServiceUnit.PER_PERSON, unit_price=20_000,
    )
    data = _download(client, auth, _contract(client, auth, room)["id"])
    assert f"{DocxField.COMMON_FEE} {group_thousands(20_000)} VNĐ/người/tháng" in full_text(data)


def _added_lines(data: bytes) -> list[str]:
    """The lines 5.1 gained for services the template has no line of its own for."""
    texts = paragraph_texts(data)
    start = next(i for i, t in enumerate(texts) if t.startswith(DocxField.EV_FEE))
    end = next(i for i, t in enumerate(texts) if t.startswith("Phí gửi xe"))
    return texts[start + 1 : end]


def _new_service(
    client: TestClient, auth: dict[str, str], building_id: str, **fields: Any
) -> None:
    payload = {"building_id": building_id, "active": True, "category": "fixed", **fields}
    response = client.post(f"{API}{Route.SERVICES}", json=payload, headers=auth)
    assert response.status_code == status.HTTP_201_CREATED, response.text


def test_fixed_services_without_a_template_line_are_added(
    client: TestClient, auth: dict[str, str]
) -> None:
    """The default list has a security fee the template has no line for; a service
    added in settings follows it, per room or per person. The washing machine is
    in the default list too, but this contract did not tick it."""
    room = create_room(client, auth)
    _new_service(
        client, auth, room["building_id"],
        code="gym", name="Phí phòng gym", unit_price=40_000, unit=ServiceUnit.PER_PERSON,
    )
    data = _download(client, auth, _contract(client, auth, room)["id"])

    assert _added_lines(data) == [
        f"● Phí an ninh & PCCC: {group_thousands(50_000)} {ContractDocText.RATE_PER_MONTH};",
        f"● Phí phòng gym: {group_thousands(40_000)} {ContractDocText.RATE_PER_PERSON};",
    ]


def test_laundry_line_in_word_only_when_ticked(
    client: TestClient, auth: dict[str, str]
) -> None:
    laundry = f"● Phí máy giặt chung: {group_thousands(100_000)} {ContractDocText.RATE_PER_ROOM};"
    ticked = _contract(client, auth, uses_laundry=True)
    room = create_room(client, auth, room_number="102")
    unticked = _contract(client, auth, room, tenant_email="b@example.com")

    assert laundry in _added_lines(_download(client, auth, ticked["id"]))
    assert laundry not in _added_lines(_download(client, auth, unticked["id"]))


def test_laundry_line_absent_when_service_is_off(
    client: TestClient, auth: dict[str, str]
) -> None:
    room = create_room(client, auth)
    _set_service(client, auth, room["building_id"], ServiceCode.LAUNDRY, active=False)
    data = _download(client, auth, _contract(client, auth, room, uses_laundry=True)["id"])
    assert not any("máy giặt" in line for line in _added_lines(data))


def test_inactive_and_metered_services_are_not_added(
    client: TestClient, auth: dict[str, str]
) -> None:
    room = create_room(client, auth)
    _set_service(client, auth, room["building_id"], "security", active=False)
    _new_service(
        client, auth, room["building_id"], code="sauna", name="Phí xông hơi",
        unit_price=1, unit=ServiceUnit.PER_KWH, category="metered",
    )
    data = _download(client, auth, _contract(client, auth, room)["id"])
    assert _added_lines(data) == []


def test_added_lines_look_like_the_line_they_follow(
    client: TestClient, auth: dict[str, str]
) -> None:
    data = _download(client, auth, _contract(client, auth)["id"])
    xml = document_xml(data)
    paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)
    model = next(p for p in paragraphs if "Phí xe" in p)
    added = next(p for p in paragraphs if p.startswith("<w:p>"))
    props = re.compile(r"<w:pPr>.*?</w:pPr>", re.S)
    assert props.search(added).group() == props.search(model).group()  # type: ignore[union-attr]
    ElementTree.fromstring(xml)


def test_internet_filled_when_priced_per_room(client: TestClient, auth: dict[str, str]) -> None:
    """The default list prices wifi per room: the amount is filled and the
    template's "Người" becomes "Phòng", so the line does not say per person."""
    contract = _contract(client, auth)
    data = _download(client, auth, contract["id"])
    unit = ContractDocText.ROOM_UNIT
    assert f"{DocxField.INTERNET} {group_thousands(100_000)} VNĐ/{unit}/tháng;" in full_text(data)


def test_internet_left_blank_for_other_units(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth)
    _set_service(
        client, auth, room["building_id"], ServiceCode.INTERNET, unit=ServiceUnit.PER_MONTH
    )
    data = _download(client, auth, _contract(client, auth, room)["id"])
    label = DocxField.INTERNET
    original = paragraph_texts(template_bytes())
    assert paragraph_with(data, label) == next(t for t in original if label in t)


def test_tenant_details_filled(client: TestClient, auth: dict[str, str]) -> None:
    contract = _contract(
        client,
        auth,
        tenant_birth_date="1995-03-07",
        tenant_occupation="Kỹ sư",
        tenant_address="12 Trần Duy Hưng, Cầu Giấy, Hà Nội",
        tenant_id_card_date="2021-04-15",
        tenant_id_card_place="Cục CSQLHC về TTXH",
    )
    text = full_text(_download(client, auth, contract["id"]))
    place = contract["tenant_id_card_place"]
    assert re.search(rf"Cấp ngày: 15/04/2021\s+Nơi cấp: {re.escape(place)}", text)
    assert f"{DocxField.TENANT_BIRTH_DATE} 07/03/1995" in text
    assert f"{DocxField.TENANT_OCCUPATION} Kỹ sư" in text
    assert f"{DocxField.TENANT_ADDRESS} 12 Trần Duy Hưng, Cầu Giấy, Hà Nội" in text


def test_tenant_details_missing_keep_dots(client: TestClient, auth: dict[str, str]) -> None:
    data = _download(client, auth, _contract(client, auth)["id"])
    original = paragraph_texts(template_bytes())
    for label in (DocxField.TENANT_BIRTH_DATE, DocxField.TENANT_OCCUPATION, "Địa chỉ thường trú:"):
        assert paragraph_with(data, label) == next(t for t in original if label in t)
    # Issue date and place stay blank; only the number is filled.
    line = paragraph_with(data, DocxField.TENANT_ID_CARD)
    assert line.count("…") > 20 and "Cấp ngày: …" in line


def test_blank_tenant_details_are_stored_as_missing(
    client: TestClient, auth: dict[str, str]
) -> None:
    contract = _contract(client, auth, tenant_occupation="  ", tenant_address="")
    assert contract["tenant_occupation"] is None and contract["tenant_address"] is None


def test_filled_values_are_bold_and_nothing_else(
    client: TestClient, auth: dict[str, str]
) -> None:
    contract = _contract(client, auth, tenant_occupation="Kỹ sư")
    data = _download(client, auth, contract["id"])
    added = [t for t in bold_texts(data) if t not in bold_texts(template_bytes())]
    assert contract["tenant_name"] in "".join(added)
    assert "Kỹ sư" in added
    # Labels, dots and the words around a value are never bold.
    assert not any(DocxField.TENANT_NAME in t or "…" in t for t in added)
    # Bold is the only formatting a fill adds.
    assert structure_only(document_xml(data)) == structure_only(document_xml(template_bytes()))


def test_internet_filled_when_priced_per_person(
    client: TestClient, auth: dict[str, str]
) -> None:
    room = create_room(client, auth)
    _set_service(
        client, auth, room["building_id"], ServiceCode.INTERNET,
        unit=ServiceUnit.PER_PERSON, unit_price=50_000,
    )
    contract = _contract(client, auth, room)
    data = _download(client, auth, contract["id"])
    assert f"{DocxField.INTERNET} {group_thousands(50_000)} VNĐ/Người/tháng;" in full_text(data)


def test_no_vehicles_no_residents_keep_dots(client: TestClient, auth: dict[str, str]) -> None:
    contract = _contract(client, auth, deposit=0)
    data = _download(client, auth, contract["id"])
    original = paragraph_texts(template_bytes())

    for label in ("Số xe máy", "Biển số xe", DocxField.DEPOSIT):
        assert paragraph_with(data, label) == next(t for t in original if label in t)
    assert _residents(data) == TEMPLATE_RESIDENT_LINES
    assert "None" not in full_text(data)


def test_more_than_four_residents(client: TestClient, auth: dict[str, str]) -> None:
    contract = _contract(client, auth, occupants=6)
    names = ["Người Một", "Người Hai", "Người Ba", "Người Bốn", "Người Năm"]
    for name in names:
        _add_resident(client, auth, contract["id"], name)

    data = _download(client, auth, contract["id"])
    residents = _residents(data)
    assert len(residents) == len(TEMPLATE_RESIDENT_LINES)
    for line, name in zip(residents, names[:4], strict=True):
        assert name in line
    assert names[4] not in full_text(data)
    added = len(_added_lines(data))
    assert len(paragraph_texts(data)) == len(paragraph_texts(template_bytes())) + added


def test_ev_fee_is_rate_times_count(client: TestClient, auth: dict[str, str]) -> None:
    with_ev = _contract(client, auth, electric_vehicles=2)
    room = create_room(client, auth, room_number="102")
    without_ev = _contract(client, auth, room, tenant_email="b@example.com")
    price = group_thousands(100_000)

    assert (
        paragraph_with(_download(client, auth, with_ev["id"]), DocxField.EV_FEE)
        == f"{DocxField.EV_FEE} " + ContractDocText.EV_FEE.format(price=price, count=2)
    )
    # No vehicle: the rate from the price list alone, not a total of zero.
    assert (
        paragraph_with(_download(client, auth, without_ev["id"]), DocxField.EV_FEE)
        == f"{DocxField.EV_FEE} " + ContractDocText.EV_RATE.format(price=price)
    )


def test_special_characters_in_name(client: TestClient, auth: dict[str, str]) -> None:
    # "ễ" as base letter plus combining marks, the way some keyboards send it.
    name = "Nguŷ̃n & <Ánh> \"B\""
    contract = _contract(client, auth, tenant_name=name)
    data = _download(client, auth, contract["id"])

    ElementTree.fromstring(document_xml(data))
    assert f"Họ và tên: {name}" in full_text(data)


def test_control_characters_in_name(client: TestClient, auth: dict[str, str]) -> None:
    contract = _contract(client, auth, tenant_name="Bad\x0bName")
    data = _download(client, auth, contract["id"])

    ElementTree.fromstring(document_xml(data))
    assert paragraph_with(data, DocxField.TENANT_NAME) == f"{DocxField.TENANT_NAME} BadName"


def test_short_contract_months_at_least_one(client: TestClient, auth: dict[str, str]) -> None:
    contract = _contract(client, auth, start_date=START, end_date="2026-01-10T00:00:00Z")
    data = _download(client, auth, contract["id"])
    assert paragraph_with(data, DocxField.TERM).startswith(
        "3.1. Thời hạn thuê: 1 tháng, từ 01/01/2026 đến hết 10/01/2026"
    )


def test_untouched_formatting_end_to_end(client: TestClient, auth: dict[str, str]) -> None:
    contract = _contract(client, auth, electric_vehicles=1, occupants=3)
    _add_resident(client, auth, contract["id"], "Trần Thị B")
    _add_vehicle(client, auth, contract["id"], "29A1-123.45")
    data = _download(client, auth, contract["id"])
    original = template_bytes()

    before, after = entries(original), entries(data)
    assert list(before) == list(after)
    for name, content in before.items():
        if name != DOCUMENT_XML:
            assert after[name] == content, name
    assert structure_only(document_xml(data)) == structure_only(document_xml(original))


def test_requires_staff(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    contract = _contract(client, auth)
    assert client.get(_url(contract["id"])).status_code == status.HTTP_401_UNAUTHORIZED

    mongo_database[Collection.USERS].update_one(
        {Field.EMAIL: contract["tenant_email"]}, {"$set": {"email_verified": True}}
    )
    login = client.post(
        f"{API}{Route.AUTH_LOGIN}",
        json={"email": contract["tenant_email"], "password": contract["tenant_phone"]},
    )
    tenant = {
        Header.AUTHORIZATION: f"{AuthScheme.BEARER} {login.json()['data']['access_token']}"
    }
    assert client.get(_url(contract["id"]), headers=tenant).status_code == (
        status.HTTP_403_FORBIDDEN
    )


@pytest.mark.parametrize("contract_id", [str(ObjectId()), "not-an-id"])
def test_unknown_contract_404(client: TestClient, auth: dict[str, str], contract_id: str) -> None:
    response = client.get(_url(contract_id), headers=auth)
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["error"] == {
        "code": ErrorCode.NOT_FOUND,
        "message": ErrorMessage.CONTRACT_NOT_FOUND,
    }


def test_response_headers(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth, room_number="P.301")
    contract = _contract(client, auth, room, tenant_name="Nguyễn Văn Đức")
    response = client.get(_url(contract["id"]), headers=auth)

    assert response.headers["content-type"] == MediaType.DOCX
    disposition = response.headers[Header.CONTENT_DISPOSITION]
    disposition.encode("ascii")
    match = re.fullmatch(r'attachment; filename="([^"]+)"', disposition)
    assert match is not None
    assert match.group(1) == ContractDocText.FILENAME.format(
        room_number="P.301", tenant="Nguyen-Van-Duc"
    )


def test_missing_label_in_template_is_skipped(
    client: TestClient, auth: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The owner replaces the template; a label that is gone is skipped, the rest fill."""
    original = template_bytes()
    xml = document_xml(original).replace("Họ và tên:", "Tên khách:")
    altered = _rezip(original, xml)
    monkeypatch.setattr(contract_document_service, "template", lambda: altered)

    contract = _contract(client, auth)
    data = _download(client, auth, contract["id"])
    assert paragraph_with(data, "Tên khách:").startswith("Tên khách: ………")
    assert "Nguyen Van A" not in paragraph_with(data, "Tên khách:")
    assert "CMND/CCCD số: 001234567" in full_text(data)


_TENANT_LABELS = (DocxField.TENANT_NAME, DocxField.TENANT_ID_CARD, DocxField.TENANT_PHONE)


def _paragraphs(xml: str) -> list[tuple[str, str]]:
    """(raw paragraph XML, its joined text) for every paragraph."""
    paragraph = re.compile(r"<w:p[ >].*?</w:p>", re.S)
    text = re.compile(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>")
    return [(p, "".join(text.findall(p))) for p in paragraph.findall(xml)]


def test_tenant_lines_fill_party_b_even_if_party_a_has_them(
    client: TestClient, auth: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The owner may type "Họ và tên:" etc. into Bên A; the tenant still lands in Bên B."""
    original = template_bytes()
    xml = document_xml(original)
    paragraphs = _paragraphs(xml)
    copies = "".join(
        next(p for p, t in paragraphs if t.startswith(label)) for label in _TENANT_LABELS
    )
    party_b = next(p for p, t in paragraphs if DocxField.TENANT_SECTION_START in t)
    altered = _rezip(original, xml.replace(party_b, copies + party_b, 1))
    monkeypatch.setattr(contract_document_service, "template", lambda: altered)

    contract = _contract(client, auth)
    data = _download(client, auth, contract["id"])
    template_lines = paragraph_texts(original)
    for label in _TENANT_LABELS:
        party_a_line = paragraph_with(data, label, 0)
        assert party_a_line == next(t for t in template_lines if t.startswith(label))
    assert paragraph_with(data, DocxField.TENANT_NAME, 1) == (
        f"{DocxField.TENANT_NAME} {contract['tenant_name']}"
    )
    assert paragraph_with(data, DocxField.TENANT_ID_CARD, 1).startswith(
        f"{DocxField.TENANT_ID_CARD} {contract['tenant_id_card']} Cấp"
    )
    assert paragraph_with(data, DocxField.TENANT_PHONE, 1) == (
        f"{DocxField.TENANT_PHONE} {contract['tenant_phone']}"
    )


def test_missing_party_b_heading_skips_tenant_lines(
    client: TestClient, auth: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    original = template_bytes()
    xml = document_xml(original).replace("BÊN THUÊ (BÊN B)", "BÊN THUÊ")
    altered = _rezip(original, xml)
    monkeypatch.setattr(contract_document_service, "template", lambda: altered)

    contract = _contract(client, auth)
    data = _download(client, auth, contract["id"])
    template_lines = paragraph_texts(altered)
    for label in _TENANT_LABELS:
        assert paragraph_with(data, label) == next(t for t in template_lines if t.startswith(label))
    # Lines outside the region still fill.
    assert paragraph_with(data, DocxField.TERM).startswith(f"{DocxField.TERM} 6 tháng")


def _rezip(source: bytes, xml: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(source)) as archive, zipfile.ZipFile(buffer, "w") as out:
        for info in archive.infolist():
            content = xml.encode() if info.filename == DOCUMENT_XML else archive.read(info)
            out.writestr(info, content)
    return buffer.getvalue()
