"""Read a .docx back the way the tests need it: paragraph text, and structure only.

Stdlib only — the runtime filler is stdlib too, so the tests do not lean on a
library the deployment does not have.
"""

import html
import io
import re
import zipfile
from pathlib import Path

DOCUMENT_XML = "word/document.xml"
TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "app" / "templates" / "contract_template.docx"

_PARAGRAPH = re.compile(r"<w:p[ >].*?</w:p>", re.S)
_TEXT = re.compile(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>")


def template_bytes() -> bytes:
    return TEMPLATE_PATH.read_bytes()


def entries(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {info.filename: archive.read(info.filename) for info in archive.infolist()}


def document_xml(data: bytes) -> str:
    return entries(data)[DOCUMENT_XML].decode("utf-8")


def paragraph_texts(data: bytes) -> list[str]:
    """Every paragraph's text, runs joined, entities decoded."""
    return [
        "".join(html.unescape(text) for text in _TEXT.findall(paragraph))
        for paragraph in _PARAGRAPH.findall(document_xml(data))
    ]


def full_text(data: bytes) -> str:
    return "\n".join(paragraph_texts(data))


def paragraph_with(data: bytes, needle: str, occurrence: int = 0) -> str:
    matches = [text for text in paragraph_texts(data) if needle in text]
    return matches[occurrence]


def structure_only(xml: str) -> str:
    """The XML with every run's text removed, so only formatting is left to compare.

    Both spellings of the opening tag collapse to one: the filler may add
    `xml:space="preserve"` to a run whose new text starts or ends with a space,
    and that attribute says how to read the text, not how to format it.
    """
    return _TEXT.sub("<w:t></w:t>", xml)
