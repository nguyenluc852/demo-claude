"""Fill the blanks of a Word template without changing anything else in it.

The template is the owner's own contract, and the hard rule is that its
formatting survives byte for byte. So this does not load the document into an
object model and save it back (that rewrites the whole XML); it edits the raw
`word/document.xml` string, and only the text inside the `<w:t>` elements of the
paragraphs it fills. Every other zip entry is copied through unchanged.

A blank is found by its label, matched on the paragraph's joined text: Word
splits a line into many runs, often in the middle of a row of dots
(`……|….|../…`), so a label or a blank rarely sits in a single run. A filled
value goes into the run that held the blank's first character, keeping that
run's formatting; the rest of the blank is cut from the runs after it.

A label that is not in the template is skipped, not an error: the owner updates
the template by replacing the file, and a missing line must not break printing.

A label can be confined to a region: the paragraphs strictly between the first
one matching the start anchor and the next one matching the end anchor. "Họ và
tên:" belongs to Bên B; if the owner types the same label into Bên A, the
tenant must not land there. A region whose anchors are gone is skipped too.
"""

import html
import io
import re
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from xml.sax.saxutils import escape

from app.core.constants import FillMode

DOCUMENT_ENTRY = "word/document.xml"

_PARAGRAPH = re.compile(r"<w:p[ >].*?</w:p>", re.S)
_TEXT = re.compile(r"(<w:t(?:\s[^>]*)?>)([^<]*)(</w:t>)")
_PRESERVE_OPEN = '<w:t xml:space="preserve">'
_PRESERVE_ATTR = "xml:space"
_DOT_RUN = re.compile(r"[.…]+")
_ELLIPSIS = "…"
_SPACES = re.compile(r"\s*")
# A blank of spaces holds the value plus padding, so the text after it (the
# "Sinh năm" column) stays on the line. A letter is about two spaces wide.
_LETTER_IN_SPACES = 2
_PAD_MIN = 4
_TIGHT_BEFORE = "/("
_TIGHT_AFTER = "/,.;:)"
# A blank is one line inside one `<w:t>`: a line break or tab there reads as a space.
_WHITESPACE_CONTROL = re.compile(r"[\t\n\r]")
# Characters XML 1.0 does not allow at all; one would make document.xml unreadable.
_NOT_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


@dataclass(frozen=True)
class FieldFill:
    """One labelled blank (or row of blanks) in the template.

    `values[i]` goes into the i-th blank after `anchor`; `None` leaves that
    blank as it is. `occurrence` picks the n-th paragraph the anchor matches.
    `region` is (start anchor, end anchor): only paragraphs between them count.
    """

    anchor: str
    values: tuple[str | None, ...]
    occurrence: int = 0
    mode: str = FillMode.DOTS
    region: tuple[str, str] | None = None


@dataclass(frozen=True)
class _Span:
    start: int
    end: int
    text: str


def _anchor_pattern(anchor: str) -> re.Pattern[str]:
    """Spaces in a label match any run of spaces, and a colon may have a space
    before it: the template writes both "Họ tên:" and "Họ tên :"."""
    escaped = re.escape(anchor).replace(r"\ ", r"\s+").replace(":", r"\s*:")
    return re.compile(escaped)


def _is_dot_blank(run: str) -> bool:
    # A lone "…" is a blank; a lone "." is the end of a sentence or "4.1.".
    return _ELLIPSIS in run or len(run) > 1


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = _NOT_XML.sub("", _WHITESPACE_CONTROL.sub(" ", value))
    # Nothing left to write: keep the blank, as for a value that is not there.
    return cleaned if cleaned.strip() else None


def _spans(text: str, start: int, fill: FieldFill) -> list[_Span]:
    values = [_clean(value) for value in fill.values]
    if fill.mode == FillMode.BLANK:
        value = values[0] if values else None
        if value is None:
            return []
        gap = _SPACES.match(text, start)
        end = gap.end() if gap else start
        if end >= len(text):
            return [_Span(start, end, f" {value}")]
        padding = max(_PAD_MIN, end - start - 1 - _LETTER_IN_SPACES * len(value))
        return [_Span(start, end, f" {value}{' ' * padding}")]

    blanks = [m for m in _DOT_RUN.finditer(text, start) if _is_dot_blank(m.group())]
    return [
        _Span(blank.start(), blank.end(), _spaced(text, blank.start(), blank.end(), value))
        for blank, value in zip(blanks, values, strict=False)
        if value is not None
    ]


def _spaced(text: str, start: int, end: int, value: str) -> str:
    """Dots can run straight into a word ("……VNĐ/kWh"); a value there needs a
    space so it does not fuse with it. Slashes and closing punctuation stay tight,
    as in a date "01/01/2026" or "…, tầng"."""
    before = text[start - 1] if start > 0 else ""
    after = text[end] if end < len(text) else ""
    lead = " " if before and not before.isspace() and before not in _TIGHT_BEFORE else ""
    trail = " " if after and not after.isspace() and after not in _TIGHT_AFTER else ""
    return f"{lead}{value}{trail}"


def _rewrite_texts(texts: list[str], spans: list[_Span]) -> list[str]:
    """Apply spans (offsets into the joined text) back onto the individual runs."""
    by_start = {span.start: span for span in spans}
    result: list[str] = []
    position = 0
    skip_until = -1
    for text in texts:
        out: list[str] = []
        for char in text:
            span = by_start.get(position)
            if span is not None:
                out.append(span.text)
                skip_until = span.end
            if position >= skip_until:
                out.append(char)
            position += 1
        result.append("".join(out))
    # A blank at the very end of the paragraph (nothing after the label) is an
    # insertion past the last character.
    tail = by_start.get(position)
    if tail is not None and result:
        result[-1] += tail.text
    return result


def _open_tag(original: str, text: str) -> str:
    if _PRESERVE_ATTR in original or text == text.strip():
        return original
    return _PRESERVE_OPEN


def _joined(paragraph: str) -> str:
    return "".join(html.unescape(m.group(2)) for m in _TEXT.finditer(paragraph))


def _bounds(xml: str, region: tuple[str, str] | None) -> tuple[int, int] | None:
    """Offsets of the XML between the region's two anchor paragraphs, or the
    whole document when there is no region; `None` when an anchor is missing."""
    if region is None:
        return 0, len(xml)
    start_anchor, end_anchor = (_anchor_pattern(a) for a in region)
    start: int | None = None
    for paragraph in _PARAGRAPH.finditer(xml):
        text = _joined(paragraph.group())
        if start is None:
            if start_anchor.search(text):
                start = paragraph.end()
        elif end_anchor.search(text):
            return start, paragraph.start()
    return None


def _fill_paragraph(paragraph: str, fill: FieldFill, anchor: re.Pattern[str]) -> str | None:
    matches = list(_TEXT.finditer(paragraph))
    texts = [html.unescape(m.group(2)) for m in matches]
    joined = "".join(texts)
    found = anchor.search(joined)
    if found is None:
        return None
    spans = _spans(joined, found.end(), fill)
    if not spans:
        return paragraph
    new_texts = _rewrite_texts(texts, spans)

    pieces: list[str] = []
    cursor = 0
    for match, old, new in zip(matches, texts, new_texts, strict=True):
        if new == old:
            continue
        pieces.append(paragraph[cursor : match.start()])
        pieces.append(_open_tag(match.group(1), new) + escape(new) + match.group(3))
        cursor = match.end()
    pieces.append(paragraph[cursor:])
    return "".join(pieces)


def _apply(xml: str, fill: FieldFill) -> str:
    bounds = _bounds(xml, fill.region)
    if bounds is None:
        return xml
    anchor = _anchor_pattern(fill.anchor)
    seen = 0
    for paragraph in _PARAGRAPH.finditer(xml, *bounds):
        filled = _fill_paragraph(paragraph.group(), fill, anchor)
        if filled is None:
            continue
        if seen < fill.occurrence:
            seen += 1
            continue
        return xml[: paragraph.start()] + filled + xml[paragraph.end() :]
    return xml


class DocxTemplate:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def fill(self, fields: Sequence[FieldFill]) -> bytes:
        with zipfile.ZipFile(io.BytesIO(self._data)) as source:
            original = source.read(DOCUMENT_ENTRY).decode("utf-8")
            xml = original
            for field in fields:
                xml = _apply(xml, field)
            if xml == original:
                return self._data

            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as target:
                # Same entries, same order, same per-entry metadata; only the
                # document body differs.
                for info in source.infolist():
                    data = (
                        xml.encode("utf-8")
                        if info.filename == DOCUMENT_ENTRY
                        else source.read(info.filename)
                    )
                    target.writestr(info, data)
            return buffer.getvalue()
