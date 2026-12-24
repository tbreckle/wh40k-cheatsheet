from wh40k_cheatsheet.history import extract_entries


def _texts(blocks, i18n=None):
    return [entry.text for entry in extract_entries({"blocks": blocks}, i18n)]


def test_layout_blocks_produce_no_entries():
    blocks = [{"type": "section", "id": "core-rules"}, {"type": "page_break"}, {"type": "column_reset"}]

    assert extract_entries({"blocks": blocks}) == []


def test_entries_are_grouped_under_their_headings():
    blocks = [
        {"type": "phase", "title": "MOVEMENT"},
        {"type": "subsection", "title": "Embarking"},
        {"type": "paragraph", "text": "After a move."},
        {"type": "phase", "title": "SHOOTING"},
        {"type": "paragraph", "text": "Shoot."},
    ]

    groups = {entry.text: entry.group for entry in extract_entries({"blocks": blocks})}

    assert groups["After a move."] == "MOVEMENT \u203a Embarking"
    assert groups["Shoot."] == "SHOOTING"


def test_markup_is_reduced_to_text_without_losing_comparison_signs():
    blocks = [
        {"type": "paragraph", "html": "<b>Roll</b> 2D6 &gt; 6"},
        {"type": "table", "columns": ["S vs T", "Need"], "rows": [["S < T", "5+"]]},
        {"type": "list", "items": ["<b>Bold</b> in a plain string", {"text": "Top", "sub": ["Nested"]}]},
    ]

    assert _texts(blocks) == [
        "Roll 2D6 > 6",
        "S vs T | Need",
        "S < T | 5+",
        "Bold in a plain string",
        "Top",
        "- Nested",
    ]


def test_html_lists_keep_one_line_per_item():
    blocks = [{"type": "stratagem", "title": "A", "effect_html": "Pick:<ul><li>One</li><li>Two</li></ul>"}]

    assert "EFFECT: Pick:\n• One\n• Two" in _texts(blocks)


def test_stratagem_labels_come_from_the_given_ui_strings():
    blocks = [{"type": "stratagem", "title": "A", "cost": "1CP", "when": "Now", "timing": "your"}]

    texts = _texts(blocks, {"label_cost": "KOSTEN", "label_when": "WANN", "timing_your": "DEIN ZUG"})

    assert texts == ["A", "KOSTEN: 1CP", "DEIN ZUG", "WANN: Now"]


def test_renumbered_titles_keep_their_identity():
    def keys(title):
        return [entry.key for entry in extract_entries({"blocks": [{"type": "stratagem", "title": title}]})]

    assert keys("Explosives (15.05)") == keys("Explosives (15.06)")
    assert keys("Explosives (15.05)") != keys("Smokescreen (15.05)")
