"""Compares two revisions' entries and reports added, removed and reworded statements.

Statements that only moved (reordered cards, a different column) are not reported: they are
matched by their wording first, wherever they are on the sheet.
"""

import re
from collections import defaultdict
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import groupby

from wh40k_cheatsheet.history.entries import Entry

#: Minimum similarity for two differently worded statements to count as one reworded statement.
_SIMILARITY_THRESHOLD = 0.55
#: Added to the similarity of two statements under the same headings.
_SAME_GROUP_BONUS = 0.1
#: Words (keeping `05.04` or `re-roll` whole) and single punctuation marks, so that added punctuation
#: does not mark the word next to it as changed.
_TOKEN = re.compile(r"\s+|\w+(?:[.'-]\w+)*|[^\w\s]")


@dataclass(frozen=True, slots=True)
class Span:
    """A run of a statement's text.

    Attributes:
        text: The run's text.
        changed: Whether this run differs from the other revision.
    """

    text: str
    changed: bool


@dataclass(frozen=True, slots=True)
class Change:
    """One difference between two revisions.

    Attributes:
        kind: `"changed"`, `"added"` or `"removed"`.
        group: The headings the statement sits under.
        old: The earlier wording, empty for an added statement.
        new: The later wording, empty for a removed statement.
    """

    kind: str
    group: str
    old: tuple[Span, ...]
    new: tuple[Span, ...]


@dataclass(frozen=True, slots=True)
class ChangeGroup:
    """Consecutive changes that share the same headings.

    Attributes:
        title: The headings.
        changes: The changes, in sheet order.
    """

    title: str
    changes: tuple[Change, ...]


def _match_equal(
    old: list[Entry],
    new: list[Entry],
    matches: dict[int, int],
    signature: Callable[[Entry], Hashable | None],
) -> None:
    """Pair not-yet-matched entries whose signatures are equal, in sheet order.

    Args:
        old: The earlier revision's entries.
        new: The later revision's entries.
        matches: Mapping of new index to old index; extended in place.
        signature: What must be equal for two entries to pair; `None` excludes an entry.
    """
    used = set(matches.values())
    candidates: dict[Hashable, list[int]] = defaultdict(list)
    for index, entry in enumerate(old):
        value = signature(entry)
        if index not in used and value is not None:
            candidates[value].append(index)
    for index, entry in enumerate(new):
        value = signature(entry)
        if index not in matches and candidates.get(value):
            matches[index] = candidates[value].pop(0)


def _match_similar(old: list[Entry], new: list[Entry], matches: dict[int, int]) -> None:
    """Pair the remaining entries by wording similarity, most similar first.

    Args:
        old: The earlier revision's entries.
        new: The later revision's entries.
        matches: Mapping of new index to old index; extended in place.
    """
    used = set(matches.values())
    scored: list[tuple[float, int, int]] = []
    for new_index, after in enumerate(new):
        if new_index in matches:
            continue
        for old_index, before in enumerate(old):
            if old_index in used or before.kind != after.kind:
                continue
            score = SequenceMatcher(None, before.text, after.text, autojunk=False).ratio()
            if before.group == after.group:
                score += _SAME_GROUP_BONUS
            if score >= _SIMILARITY_THRESHOLD:
                scored.append((score, new_index, old_index))
    for _, new_index, old_index in sorted(scored, key=lambda item: (-item[0], item[1], item[2])):
        if new_index not in matches and old_index not in used:
            matches[new_index] = old_index
            used.add(old_index)


def _match(old: list[Entry], new: list[Entry]) -> dict[int, int]:
    """Pair each later entry with the earlier entry it came from.

    Args:
        old: The earlier revision's entries.
        new: The later revision's entries.

    Returns:
        Mapping of new index to old index; unpaired entries are absent.
    """
    matches: dict[int, int] = {}
    # Identical wording first, from the strictest notion of "same place" to "anywhere".
    _match_equal(old, new, matches, lambda e: (e.kind, e.key, e.group, e.text))
    _match_equal(old, new, matches, lambda e: (e.kind, e.key, e.text))
    _match_equal(old, new, matches, lambda e: (e.kind, e.group, e.text))
    _match_equal(old, new, matches, lambda e: (e.kind, e.text))
    # Then reworded statements: by identity where there is one, else by similarity.
    _match_equal(old, new, matches, lambda e: (e.kind, e.key) if e.key else None)
    _match_similar(old, new, matches)
    return matches


def _append(spans: list[Span], text: str, changed: bool) -> None:
    """Add a run of text, merging it into the previous run if both are marked alike.

    Args:
        spans: The runs collected so far; modified in place.
        text: The run to add; ignored if empty.
        changed: Whether the run differs from the other wording.
    """
    if not text:
        return
    if spans and spans[-1].changed == changed:
        spans[-1] = Span(spans[-1].text + text, changed)
    else:
        spans.append(Span(text, changed))


def _word_diff(old: str, new: str) -> tuple[tuple[Span, ...], tuple[Span, ...]]:
    """Mark the words that differ between two wordings.

    Args:
        old: The earlier wording.
        new: The later wording.

    Returns:
        The earlier and later wording, each split into changed and unchanged spans.
    """
    old_tokens, new_tokens = _TOKEN.findall(old), _TOKEN.findall(new)
    opcodes = SequenceMatcher(None, old_tokens, new_tokens, autojunk=False).get_opcodes()
    old_spans: list[Span] = []
    new_spans: list[Span] = []
    for position, (tag, old_start, old_end, new_start, new_end) in enumerate(opcodes):
        before = "".join(old_tokens[old_start:old_end])
        # A lone space between two edits is highlighted with them, so a phrase reads as one edit.
        changed = tag != "equal" or (0 < position < len(opcodes) - 1 and before.isspace())
        _append(old_spans, before, changed)
        _append(new_spans, "".join(new_tokens[new_start:new_end]), changed)
    return tuple(old_spans), tuple(new_spans)


def _removed(old: list[Entry], matches: dict[int, int]) -> list[tuple[float, int, Change]]:
    """Report the earlier entries that have no counterpart, positioned after their predecessor.

    Args:
        old: The earlier revision's entries.
        matches: Mapping of new index to old index.

    Returns:
        `(sheet position, tie-breaker, change)` for each removed statement.
    """
    new_index_of = {old_index: new_index for new_index, old_index in matches.items()}
    removed: list[tuple[float, int, Change]] = []
    anchor = -1
    for old_index, before in enumerate(old):
        if old_index in new_index_of:
            anchor = new_index_of[old_index]
            continue
        change = Change("removed", before.group, (Span(before.text, True),), ())
        removed.append((anchor + 0.5, old_index, change))
    return removed


def diff_entries(old: list[Entry], new: list[Entry]) -> list[ChangeGroup]:
    """Report every difference between two revisions' entries.

    Args:
        old: The earlier revision's entries.
        new: The later revision's entries.

    Returns:
        The changes grouped by heading, in the later revision's sheet order; a removed statement
        appears after the statement that preceded it. Empty if nothing differs.
    """
    matches = _match(old, new)
    positioned = _removed(old, matches)

    for new_index, after in enumerate(new):
        if new_index not in matches:
            change = Change("added", after.group, (), (Span(after.text, True),))
            positioned.append((new_index, 0, change))
        elif (before := old[matches[new_index]]).text != after.text:
            positioned.append((new_index, 0, Change("changed", after.group, *_word_diff(before.text, after.text))))

    ordered = [change for _, _, change in sorted(positioned, key=lambda item: (item[0], item[1]))]
    return [ChangeGroup(title, tuple(changes)) for title, changes in groupby(ordered, key=lambda c: c.group)]
