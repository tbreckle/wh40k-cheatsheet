from wh40k_cheatsheet.history import Entry, diff_entries


def _changes(old, new):
    return [change for group in diff_entries(old, new) for change in group.changes]


def _text(spans):
    return "".join(span.text for span in spans)


def _marked(spans):
    return [span.text for span in spans if span.changed]


def _entry(text, group="G", key=None, kind="text"):
    return Entry(kind, group, text, key)


def test_identical_documents_have_no_changes():
    entries = [_entry("One"), _entry("Two")]

    assert diff_entries(entries, list(entries)) == []


def test_reordering_is_not_a_change():
    assert diff_entries([_entry("One"), _entry("Two")], [_entry("Two"), _entry("One")]) == []


def test_reworded_statement_marks_only_the_new_words():
    changes = _changes([_entry("Set up wholly within 6 inches.")], [_entry("Set up wholly within 3 inches.")])

    assert [change.kind for change in changes] == ["changed"]
    assert _marked(changes[0].old) == ["6"]
    assert _marked(changes[0].new) == ["3"]
    assert _text(changes[0].new) == "Set up wholly within 3 inches."


def test_added_punctuation_leaves_the_neighbouring_word_unmarked():
    changes = _changes([_entry("move through enemy models")], [_entry("move through enemy models; then roll")])

    assert _marked(changes[0].new) == ["; then roll"]


def test_same_key_pairs_completely_rewritten_statements():
    changes = _changes([_entry("Old wording", key="term:x")], [_entry("Entirely different", key="term:x")])

    assert [change.kind for change in changes] == ["changed"]


def test_unrelated_statements_are_one_removed_and_one_added():
    old = [_entry("Kept"), _entry("Charge rolls cannot exceed twelve.")]
    new = [_entry("Kept"), _entry("Transports may carry passengers.")]

    assert sorted(change.kind for change in _changes(old, new)) == ["added", "removed"]


def test_removed_statement_is_listed_after_its_predecessor():
    old = [_entry("First"), _entry("Gone entirely"), _entry("Last one here")]
    new = [_entry("First"), _entry("Last one here"), _entry("Brand new sentence, appended")]

    assert [change.kind for change in _changes(old, new)] == ["removed", "added"]


def test_entries_of_different_kinds_are_never_paired():
    old = [_entry("Movement phase", kind="heading")]
    new = [_entry("Movement phase rules", kind="text")]

    assert sorted(change.kind for change in _changes(old, new)) == ["added", "removed"]


def test_changes_are_grouped_by_heading():
    groups = diff_entries([], [_entry("a", "A"), _entry("b", "A"), _entry("c", "B")])

    assert [(group.title, len(group.changes)) for group in groups] == [("A", 2), ("B", 1)]
