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
_RUN = re.compile(r"<w:r[ >].*?</w:r>", re.S)
_RUN_CLOSE = "</w:r>"
_RPR = re.compile(r"<w:rPr>.*?</w:rPr>|<w:rPr/>", re.S)
_EMPTY_RPR = "<w:rPr/>"
_RPR_LEAD = re.compile(r"(?:<w:rStyle\b[^>]*/>)?(?:<w:rFonts\b[^>]*/>)?")
_BOLD = re.compile(r"<w:b(?:\s[^>]*)?/>")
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
    # (old, new) pairs: fixed words after the blank, reworded once it is filled.
    reword: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class ExtraLine:
    """One line to add: `label` and `suffix` as the template writes them, with
    `value` between them in bold."""

    label: str
    value: str
    suffix: str


@dataclass(frozen=True)
class ExtraLines:
    """New paragraphs inserted right after the paragraph holding `anchor`, each a
    copy of that paragraph's own formatting (its paragraph properties and its
    first run's font), so an added line looks like the lines around it. Nothing
    is inserted when the anchor is not in the template."""

    anchor: str
    lines: tuple[ExtraLine, ...]


@dataclass(frozen=True)
class _Span:
    """Text replacing `[start, end)`: `value` is what the system filled in (set
    in bold), `lead` and `trail` are the spacing around it."""

    start: int
    end: int
    value: str
    lead: str = ""
    trail: str = ""
    # Reworded template text rather than a filled value (a unit label), so plain.
    plain: bool = False

    @property
    def text(self) -> str:
        return f"{self.lead}{self.value}{self.trail}"


# One run's new content: (text, is a filled value).
_Segments = list[tuple[str, bool]]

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
            return [_Span(start, end, value, lead=" ")]
        padding = max(_PAD_MIN, end - start - 1 - _LETTER_IN_SPACES * len(value))
        return [_Span(start, end, value, lead=" ", trail=" " * padding)]

    blanks = [m for m in _DOT_RUN.finditer(text, start) if _is_dot_blank(m.group())]
    spans = [
        _spaced(text, blank.start(), blank.end(), value)
        for blank, value in zip(blanks, values, strict=False)
        if value is not None
    ]
    if spans:
        spans += _rewordings(text, blanks[0].end(), fill)
    return spans


def _rewordings(text: str, start: int, fill: FieldFill) -> list[_Span]:
    """Fixed words after a filled blank that no longer describe it (the unit)."""
    spans: list[_Span] = []
    for old, new in fill.reword:
        at = text.find(old, start)
        if at >= 0:
            spans.append(_Span(at, at + len(old), new, plain=True))
    return spans


def _spaced(text: str, start: int, end: int, value: str) -> _Span:
    """Dots can run straight into a word ("……VNĐ/kWh"); a value there needs a
    space so it does not fuse with it. Slashes and closing punctuation stay tight,
    as in a date "01/01/2026" or "…, tầng"."""
    before = text[start - 1] if start > 0 else ""
    after = text[end] if end < len(text) else ""
    lead = " " if before and not before.isspace() and before not in _TIGHT_BEFORE else ""
    trail = " " if after and not after.isspace() and after not in _TIGHT_AFTER else ""
    return _Span(start, end, value, lead=lead, trail=trail)


def _emit(span: _Span, out: _Segments) -> None:
    if span.lead:
        out.append((span.lead, False))
    out.append((span.value, not span.plain))
    if span.trail:
        out.append((span.trail, False))


def _rewrite_texts(texts: list[str], spans: list[_Span]) -> list[_Segments]:
    """Apply spans (offsets into the joined text) back onto the individual runs."""
    by_start = {span.start: span for span in spans}
    result: list[_Segments] = []
    position = 0
    skip_until = -1
    for text in texts:
        out: _Segments = []
        plain: list[str] = []
        for char in text:
            span = by_start.get(position)
            if span is not None:
                if plain:
                    out.append(("".join(plain), False))
                    plain = []
                _emit(span, out)
                skip_until = span.end
            if position >= skip_until:
                plain.append(char)
            position += 1
        if plain or not out:
            out.append(("".join(plain), False))
        result.append(out)
    # A blank at the very end of the paragraph (nothing after the label) is an
    # insertion past the last character.
    tail = by_start.get(position)
    if tail is not None and result:
        _emit(tail, result[-1])
    return result


def _bolded(rpr: str) -> str:
    """The run properties with bold on, the new element in schema order (after
    rStyle and rFonts) because Word is strict about the order inside rPr."""
    if not rpr or rpr == _EMPTY_RPR:
        return "<w:rPr><w:b/></w:rPr>"
    if _BOLD.search(rpr):
        return _BOLD.sub("<w:b/>", rpr, count=1)
    head = len("<w:rPr>")
    insert = head + _RPR_LEAD.match(rpr, head).end() - head  # type: ignore[union-attr]
    return f"{rpr[:insert]}<w:b/>{rpr[insert:]}"


def _split_run(run: str, segments: _Segments) -> str | None:
    """Rebuild one run as several, the filled value in its own bold run; the
    other pieces keep the run's formatting. `None` when the run has no single
    plain `<w:t>` to split."""
    open_end = run.index(">") + 1
    inner = run[open_end : -len(_RUN_CLOSE)]
    lead = _RPR.match(inner)
    rpr = lead.group() if lead else ""
    rest = inner[len(rpr) :]
    texts = list(_TEXT.finditer(rest))
    if len(texts) != 1:
        return None
    t = texts[0]
    pieces = [(text, bold) for text, bold in segments if text]
    parts: list[str] = []
    for index, (text, bold) in enumerate(pieces):
        before = rest[: t.start()] if index == 0 else ""
        after = rest[t.end() :] if index == len(pieces) - 1 else ""
        parts.append(
            run[:open_end]
            + (_bolded(rpr) if bold else rpr)
            + before
            + _open_tag(t.group(1), text)
            + escape(text)
            + t.group(3)
            + after
            + _RUN_CLOSE
        )
    return "".join(parts)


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
    new_segments = _rewrite_texts(texts, spans)
    runs = list(_RUN.finditer(paragraph))

    pieces: list[str] = []
    cursor = 0
    for match, old, segments in zip(matches, texts, new_segments, strict=True):
        new = "".join(text for text, _ in segments)
        if new == old:
            continue
        start, end, replacement = match.start(), match.end(), None
        if any(bold for _, bold in segments):
            run = next((r for r in runs if r.start() <= match.start() < r.end()), None)
            if run is not None and (split := _split_run(run.group(), segments)) is not None:
                start, end, replacement = run.start(), run.end(), split
        if replacement is None:
            replacement = _open_tag(match.group(1), new) + escape(new) + match.group(3)
        pieces.append(paragraph[cursor:start])
        pieces.append(replacement)
        cursor = end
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


_PARAGRAPH_PROPERTIES = re.compile(r"<w:pPr>.*?</w:pPr>", re.S)


def _clone_run(rpr: str, text: str, bold: bool) -> str:
    return (
        f"<w:r>{_bolded(rpr) if bold else rpr}"
        f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'
    )


def _insert_lines(xml: str, extra: ExtraLines) -> str:
    """Add the lines after the anchor's paragraph. The copy has no `w14:paraId`,
    which Word wants unique per paragraph."""
    anchor = _anchor_pattern(extra.anchor)
    for paragraph in _PARAGRAPH.finditer(xml):
        if not anchor.search(_joined(paragraph.group())):
            continue
        model = paragraph.group()
        ppr = _PARAGRAPH_PROPERTIES.search(model)
        run = _RUN.search(model)
        rpr_match = _RPR.search(run.group()) if run else None
        rpr = rpr_match.group() if rpr_match else ""
        properties = ppr.group() if ppr else ""
        added = "".join(
            "<w:p>"
            + properties
            + _clone_run(rpr, line.label, False)
            + _clone_run(rpr, line.value, True)
            + _clone_run(rpr, line.suffix, False)
            + "</w:p>"
            for line in extra.lines
        )
        return xml[: paragraph.end()] + added + xml[paragraph.end() :]
    return xml


class DocxTemplate:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def fill(
        self, fields: Sequence[FieldFill], extras: Sequence[ExtraLines] = ()
    ) -> bytes:
        with zipfile.ZipFile(io.BytesIO(self._data)) as source:
            original = source.read(DOCUMENT_ENTRY).decode("utf-8")
            xml = original
            for field in fields:
                xml = _apply(xml, field)
            for extra in extras:
                if extra.lines:
                    xml = _insert_lines(xml, extra)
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
