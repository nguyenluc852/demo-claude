"""The template filler: fills the dotted blanks, touches nothing else."""

import io
import os
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree

import pytest

from app.common.docx_fill import DocxTemplate, ExtraLine, ExtraLines, FieldFill
from app.core.constants import FillMode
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

NEW_ADDRESS = "1 ngách 75/8 Phú Đô"
OLD_ADDRESS = "8/11/36/89"
# Where the untouched original of the owner's template can be found, if anywhere.
ORIGINAL_ENV = "CONTRACT_TEMPLATE_ORIGINAL"


@pytest.fixture(autouse=True)
def clean_database() -> Iterator[None]:
    """Overrides the suite-wide fixture: nothing here touches the database."""
    yield


def _fill(*fields: FieldFill) -> bytes:
    return DocxTemplate(template_bytes()).fill(fields)


def test_untouched_parts_identical() -> None:
    original = template_bytes()
    filled = _fill(FieldFill(anchor="Họ và tên:", values=("Nguyễn Văn A",)))

    before, after = entries(original), entries(filled)
    assert list(before) == list(after)
    for name, data in before.items():
        if name != DOCUMENT_XML:
            assert after[name] == data, name
    assert structure_only(document_xml(filled)) == structure_only(document_xml(original))
    assert document_xml(filled) != document_xml(original)


def test_fills_span_across_runs() -> None:
    filled = _fill(
        FieldFill(
            anchor="3.1. Thời hạn thuê:",
            values=("6", "01", "01", "2026", "30", "06", "2026"),
        )
    )
    text = paragraph_with(filled, "3.1. Thời hạn thuê:")
    assert text.startswith("3.1. Thời hạn thuê: 6 tháng, từ 01/01/2026 đến hết 30/06/2026")
    assert "…" not in text.split("(")[0]

    # The value sits in the run that held the first dot, with that run's formatting.
    xml = document_xml(filled)
    paragraph = next(p for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S) if "3.1. Thời" in p)
    first_value_run = re.search(r"<w:r>(<w:rPr>.*?</w:rPr>)<w:t[^>]*>6</w:t></w:r>", paragraph)
    assert first_value_run is not None
    assert '<w:lang w:val="en-US"/>' in first_value_run.group(1)


def test_none_keeps_dots() -> None:
    filled = _fill(FieldFill(anchor="Hôm nay, ngày", values=(None, "12")))
    text = paragraph_with(filled, "Hôm nay, ngày")
    assert text.startswith("Hôm nay, ngày ….. tháng 12 năm")


def test_missing_anchor_is_skipped() -> None:
    original = template_bytes()
    filled = _fill(FieldFill(anchor="Không có nhãn này:", values=("x",)))
    assert entries(filled) == entries(original)


def test_occurrence_picks_the_nth_paragraph() -> None:
    filled = _fill(
        FieldFill(anchor="Họ tên:", values=("Trần Thị B",), mode=FillMode.BLANK, occurrence=1)
    )
    assert "Trần Thị B" in paragraph_with(filled, "Họ tên", 1)
    assert "Trần Thị B" not in paragraph_with(filled, "Họ tên", 0)


def test_blank_mode_keeps_the_rest_of_the_line() -> None:
    filled = _fill(
        FieldFill(anchor="Họ tên:", values=("Lê C",), mode=FillMode.BLANK),
        FieldFill(anchor="Số người ở:", values=("3",), mode=FillMode.BLANK),
    )
    resident = paragraph_with(filled, "Họ tên")
    assert re.match(r"Họ tên : Lê C {4,}Sinh năm : $", resident)
    assert paragraph_with(filled, "Số người ở") == "Số người ở : 3"


def test_dots_mode_skips_spaces_before_the_dots() -> None:
    filled = _fill(FieldFill(anchor="4.2. Tiền đặt cọc:", values=("3.000.000",)))
    assert "4.2. Tiền đặt cọc:  3.000.000  VNĐ" in paragraph_with(filled, "4.2. Tiền đặt cọc:")


def test_value_does_not_fuse_with_the_next_word() -> None:
    filled = _fill(FieldFill(anchor="● Điện:", values=("3.500",)))
    assert paragraph_with(filled, "● Điện:") == "● Điện: 3.500 VNĐ/kWh;"


def _with_extra_lines(before: str, labels: tuple[str, ...]) -> bytes:
    """The template with copies of the lines starting with `labels` inserted just
    before the paragraph containing `before`, the way an owner might type them."""
    source = template_bytes()
    xml = document_xml(source)
    paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)

    def text(paragraph: str) -> str:
        return "".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", paragraph))

    copies = "".join(
        next(p for p in paragraphs if text(p).startswith(label)) for label in labels
    )
    target = next(p for p in paragraphs if before in text(p))
    return _rezip(source, xml.replace(target, copies + target, 1))


def _rezip(source: bytes, xml: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(source)) as archive, zipfile.ZipFile(buffer, "w") as out:
        for info in archive.infolist():
            content = xml.encode() if info.filename == DOCUMENT_XML else archive.read(info)
            out.writestr(info, content)
    return buffer.getvalue()


REGION = ("2. BÊN THUÊ (BÊN B)", "Hai Bên thống nhất giao kết")


def test_region_skips_same_label_before_it() -> None:
    template = _with_extra_lines("2. BÊN THUÊ (BÊN B)", ("Họ và tên:",))
    filled = DocxTemplate(template).fill(
        [FieldFill(anchor="Họ và tên:", values=("Nguyễn Văn A",), region=REGION)]
    )
    assert "Nguyễn Văn A" not in paragraph_with(filled, "Họ và tên:", 0)
    assert paragraph_with(filled, "Họ và tên:", 0).startswith("Họ và tên: ……")
    assert paragraph_with(filled, "Họ và tên:", 1) == "Họ và tên: Nguyễn Văn A"


def test_region_skips_same_label_after_it() -> None:
    template = _with_extra_lines("ĐIỀU 1. GIẢI THÍCH", ("Họ và tên:",))
    # The copy sits after the region's end; only an occurrence past the region's
    # one line would reach it, and the region must stop it.
    filled = DocxTemplate(template).fill(
        [FieldFill(anchor="Họ và tên:", values=("Nguyễn Văn A",), occurrence=1, region=REGION)]
    )
    assert "Nguyễn Văn A" not in full_text(filled)


def test_missing_region_anchor_fills_nothing() -> None:
    source = template_bytes()
    template = _rezip(source, document_xml(source).replace("BÊN THUÊ (BÊN B)", "BÊN THUÊ"))
    filled = DocxTemplate(template).fill(
        [FieldFill(anchor="Họ và tên:", values=("Nguyễn Văn A",), region=REGION)]
    )
    assert filled == template


def test_missing_region_end_fills_nothing() -> None:
    source = template_bytes()
    xml = document_xml(source).replace("Hai Bên thống nhất giao kết", "Hai Bên giao kết")
    template = _rezip(source, xml)
    filled = DocxTemplate(template).fill(
        [FieldFill(anchor="Họ và tên:", values=("Nguyễn Văn A",), region=REGION)]
    )
    assert filled == template


def test_escapes_xml() -> None:
    filled = _fill(FieldFill(anchor="Họ và tên:", values=("A & B <x>",)))
    root = ElementTree.fromstring(document_xml(filled))
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    texts = "".join(node.text or "" for node in root.iter(f"{namespace}t"))
    assert "Họ và tên: A & B <x>" in texts


def test_control_characters_are_cleaned() -> None:
    """XML 1.0 has no place for most control characters; a line break or tab in a
    one-line blank reads as a space."""
    filled = _fill(FieldFill(anchor="Họ và tên:", values=("A\x00B\x0bC\x1fD\tE\nF\r\nG",)))
    ElementTree.fromstring(document_xml(filled))
    assert paragraph_with(filled, "Họ và tên:") == "Họ và tên: ABCD E F  G"


def test_value_cleaned_to_nothing_keeps_dots() -> None:
    original = template_bytes()
    assert _fill(FieldFill(anchor="Họ và tên:", values=("\x0b\n",))) == original


def test_output_is_valid_docx() -> None:
    filled = _fill(FieldFill(anchor="Họ và tên:", values=("Nguyễn Văn A",)))
    with zipfile.ZipFile(io.BytesIO(filled)) as archive:
        assert archive.testzip() is None
        ElementTree.fromstring(archive.read(DOCUMENT_XML))


def test_template_has_new_address() -> None:
    text = full_text(template_bytes())
    assert NEW_ADDRESS in paragraph_with(template_bytes(), "Phòng Thuê” là căn phòng")
    assert NEW_ADDRESS in paragraph_with(template_bytes(), "Hôm nay, ngày")
    assert NEW_ADDRESS in paragraph_with(template_bytes(), "Địa điểm:")
    assert NEW_ADDRESS in paragraph_with(template_bytes(), "Sử dụng thống nhất")
    assert OLD_ADDRESS not in text
    # "số Số nhà" would read as a typo on the printed page.
    assert "số Số nhà" not in text and "số nhà Số nhà" not in text


def test_template_only_text_changed_vs_original() -> None:
    original_path = os.environ.get(ORIGINAL_ENV)
    if not original_path or not Path(original_path).is_file():
        pytest.skip(f"set {ORIGINAL_ENV} to the owner's original template to run this")
    original = Path(original_path).read_bytes()
    current = template_bytes()

    before, after = entries(original), entries(current)
    assert list(before) == list(after)
    for name, data in before.items():
        if name != DOCUMENT_XML:
            assert after[name] == data, name
    assert structure_only(document_xml(current)) == structure_only(document_xml(original))


def test_extra_lines_inserted_after_anchor_without_touching_the_rest() -> None:
    original = template_bytes()
    filled = DocxTemplate(original).fill(
        [], [ExtraLines("● Phí xe điện:", (ExtraLine("● Phí giặt: ", "40.000", " VNĐ/tháng;"),))]
    )
    texts = paragraph_texts(filled)
    at = next(i for i, t in enumerate(texts) if t.startswith("● Phí xe điện:"))
    assert texts[at + 1] == "● Phí giặt: 40.000 VNĐ/tháng;"
    assert len(texts) == len(paragraph_texts(original)) + 1
    assert structure_only(document_xml(filled)) == structure_only(document_xml(original))
    assert "40.000" in bold_texts(filled)


def test_extra_lines_skipped_when_anchor_is_missing() -> None:
    original = template_bytes()
    filled = DocxTemplate(original).fill(
        [], [ExtraLines("không có nhãn này", (ExtraLine("a", "b", "c"),))]
    )
    assert filled == original
