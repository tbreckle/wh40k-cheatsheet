"""Flattens a content document into one comparable entry per statement on the sheet.

Layout-only blocks (`page_break`, `column_reset`, `section`) produce no entry, and markup is
reduced to plain text, so that only wording differences show up when two revisions are compared.
"""

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

_INLINE_TAG = re.compile(r"</?(?:b|i|u|em|strong)>")
_RULE_NUMBER = re.compile(r"\s*\(\d{2}\.\d{2}(?:\s*[/,]\s*\d{2}\.\d{2})*\)")
_HEADINGS = ("phase", "subphase", "spanning_headline")
_LAYOUT = ("page_break", "column_reset", "section")
_STRATAGEM_FIELDS = ("when", "target", "effect", "restrictions")
_GROUP_SEPARATOR = " › "  # noqa: RUF001  # reason: shown in the PDF, not code


@dataclass(frozen=True, slots=True)
class Entry:
    """One statement on the sheet.

    Attributes:
        kind: `"heading"`, `"text"` or `"row"`; only entries of the same kind are compared.
        group: The headings the statement sits under, for display.
        text: The statement as plain text.
        key: A stable identity (e.g. a glossary term without its rule number) that pairs a
            statement across revisions however much its wording changed, or `None`.
    """

    kind: str
    group: str
    text: str
    key: str | None = None


class _TextExtractor(HTMLParser):
    """Collects the text of an HTML fragment, keeping list items and breaks on their own lines."""

    def __init__(self) -> None:
        """Start with no collected text."""
        super().__init__()
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:  # noqa: ARG002  # reason: HTMLParser's signature
        """Start a new line for list items and line breaks.

        Args:
            tag: The opened tag's name.
            attrs: The tag's attributes (unused).
        """
        if tag == "li":
            self.parts.append("\n• ")
        elif tag == "br":
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        """Collect a run of text.

        Args:
            data: The text between two tags.
        """
        self.parts.append(data)


def _tidy(value: str) -> str:
    """Collapse runs of spaces and drop blank lines.

    Args:
        value: Text that may contain irregular whitespace.

    Returns:
        The same text with single spaces and no empty lines.
    """
    lines = (" ".join(line.split()) for line in value.split("\n"))
    return "\n".join(line for line in lines if line)


def _from_html(value: str) -> str:
    """Reduce an HTML fragment to plain text.

    Args:
        value: A pre-authored `html`/`*_html` content value.

    Returns:
        The fragment's text.
    """
    extractor = _TextExtractor()
    extractor.feed(value)
    extractor.close()
    return _tidy("".join(extractor.parts))


def _value(item: Any, plain: str = "text", rich: str = "html") -> str:
    """Read a content value that may be a bare string, a plain field, or its HTML variant.

    Args:
        item: A content block or list item.
        plain: The plain-text field's name.
        rich: The HTML field's name, preferred when present.

    Returns:
        The value as plain text, or `""` if the item has neither field.
    """
    if not isinstance(item, dict):
        # A comparison sign such as "S < T" must survive, so only known inline tags are removed.
        return _tidy(_INLINE_TAG.sub("", str(item)))
    if rich in item:
        return _from_html(str(item[rich]))
    return _value(item[plain]) if plain in item else ""


def _identity(title: str) -> str:
    """Normalize a title so renumbering its rule reference does not change its identity.

    Args:
        title: A stratagem title, glossary term, or key/value label.

    Returns:
        The title without rule numbers, case-folded.
    """
    return _RULE_NUMBER.sub("", title).strip().casefold()


def _list_entries(block: dict[str, Any], group: str) -> list[Entry]:
    """Build the entries of a `list` block, sub-items included.

    Args:
        block: The list block.
        group: The headings the list sits under.

    Returns:
        One entry per item and per sub-item.
    """
    entries: list[Entry] = []
    for item in block.get("items", []):
        entries.append(Entry("text", group, _value(item)))
        if isinstance(item, dict):
            entries.extend(Entry("text", group, f"- {_value(sub)}") for sub in item.get("sub", []))
    return entries


def _table_entries(block: dict[str, Any], group: str) -> list[Entry]:
    """Build the entries of a `table` block.

    Args:
        block: The table block.
        group: The headings the table sits under.

    Returns:
        One entry for the header (if any), the column titles, and each row.
    """
    entries = [Entry("heading", group, _value(block["header"]))] if "header" in block else []
    rows = ([block["columns"]] if "columns" in block else []) + block.get("rows", [])
    entries.extend(Entry("row", group, " | ".join(_value(cell) for cell in row)) for row in rows)
    return entries


def _keyvals_entries(block: dict[str, Any], group: str) -> list[Entry]:
    """Build the entries of a `keyvals` block.

    Args:
        block: The key/value block.
        group: The headings the block sits under.

    Returns:
        One entry for the title (if any) and one per label/value pair.
    """
    entries = [Entry("heading", group, _value(block["title"]))] if "title" in block else []
    for item in block.get("items", []):
        label, text = str(item.get("label", "")), _value(item)
        entries.append(Entry("text", group, f"{label}: {text}" if text else label, f"label:{_identity(label)}"))
    return entries


def _glossary_entries(block: dict[str, Any], group: str) -> list[Entry]:
    """Build the entries of a `glossary` block.

    Args:
        block: The glossary block.
        group: The glossary's own title.

    Returns:
        One entry for the title and one per term.
    """
    entries = [Entry("heading", group, group)]
    for term in block.get("terms", []):
        name = str(term.get("term", ""))
        entries.append(Entry("text", group, f"{name}: {_value(term)}", f"term:{_identity(name)}"))
    return entries


def _stratagem_entries(block: dict[str, Any], parent: str, i18n: dict[str, str]) -> list[Entry]:
    """Build the entries of one `stratagem` card: title, cost, timing and body fields.

    Args:
        block: The stratagem block.
        parent: The headline the card sits under.
        i18n: The document's UI strings, for field labels and timing names.

    Returns:
        One entry per part of the card that the block declares.
    """
    title = str(block.get("title", ""))
    group = _GROUP_SEPARATOR.join(part for part in (parent, title) if part)
    key = f"stratagem:{_identity(title)}"
    entries = [Entry("heading", group, title, f"{key}:title")]
    if "cost" in block:
        label = i18n.get("label_cost", "COST")
        entries.append(Entry("text", group, f"{label}: {block['cost']}", f"{key}:cost"))
    timing = block.get("timing", "either")
    defaults = {"your": "YOUR TURN", "opponent": "OPPONENT'S TURN", "either": "EITHER PLAYER'S TURN"}
    entries.append(Entry("text", group, i18n.get(f"timing_{timing}", defaults.get(timing, timing)), f"{key}:timing"))
    for field in _STRATAGEM_FIELDS:
        value = _value(block, field, f"{field}_html")
        if value:
            label = i18n.get(f"label_{field}", field.upper())
            entries.append(Entry("text", group, f"{label}: {value}", f"{key}:{field}"))
    return entries


def extract_entries(document: dict[str, Any], i18n: dict[str, str] | None = None) -> list[Entry]:
    """Flatten one content document into its statements, in sheet order.

    Args:
        document: The `document` mapping of a `content.yaml`.
        i18n: UI strings naming the stratagem fields and timings; defaults to the document's own.
            Pass one set to both sides of a comparison so that a newly translated label is not
            reported as a change.

    Returns:
        The document's entries.
    """
    if i18n is None:
        i18n = document.get("i18n") or {}
    entries: list[Entry] = []
    top = sub = ""
    for block in document.get("blocks", []):
        kind = block.get("type", "paragraph")
        if kind in _LAYOUT:
            continue
        if kind in _HEADINGS:
            top, sub = _value(block.get("title", "")), ""
            entries.append(Entry("heading", top, top))
            continue
        if kind == "glossary":
            top, sub = _value(block.get("title", "Core Abilities")), ""
            entries.extend(_glossary_entries(block, top))
            continue
        if kind == "subsection":
            sub = _value(block.get("title", ""))
        group = _GROUP_SEPARATOR.join(part for part in (top, sub) if part)
        if kind == "subsection":
            entries.append(Entry("heading", group, sub))
        elif kind == "list":
            entries.extend(_list_entries(block, group))
        elif kind == "table":
            entries.extend(_table_entries(block, group))
        elif kind == "keyvals":
            entries.extend(_keyvals_entries(block, group))
        elif kind == "stratagem":
            entries.extend(_stratagem_entries(block, top, i18n))
        else:
            entries.append(Entry("text", group, _value(block)))
    return entries
