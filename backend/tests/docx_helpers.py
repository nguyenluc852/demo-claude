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
TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1] / "app" / "templates" / "contract_room_rental_v1.docx"
)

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


_ADDED_PARAGRAPH = re.compile(r"<w:p>.*?</w:p>", re.S)
_EQUAL_NEIGHBOURS = re.compile(r"(<w:r(?: [^>]*)?>(?:(?!</w:r>).)*</w:r>)(?:\1)+", re.S)


def structure_only(xml: str) -> str:
    """The XML with only formatting left to compare.

    Each run's text is removed. Bold is dropped, and neighbouring runs that then
    look the same are merged: a filled value is set in bold, which splits its
    run into several. Both spellings of the opening tag collapse to one too: the
    filler may add `xml:space="preserve"` to a run whose new text starts or ends
    with a space, and that attribute says how to read the text, not how to format it.
    """
    # Lines the filler adds to a list (no `w14:paraId`, unlike every template
    # paragraph) are new content, not formatting that changed.
    without_added = _ADDED_PARAGRAPH.sub("", xml)
    bare = _TEXT.sub("<w:t></w:t>", without_added).replace("<w:b/>", "")
    return _EQUAL_NEIGHBOURS.sub(r"\1", bare)


def bold_texts(data: bytes) -> list[str]:
    """The text of every run that is in bold."""
    return [
        "".join(html.unescape(text) for text in _TEXT.findall(run))
        for run in re.findall(r"<w:r[ >].*?</w:r>", document_xml(data), re.S)
        if "<w:b/>" in run
    ]
