import shutil
from pathlib import Path

import yaml

from wh40k_cheatsheet.cli import main

REPO_ROOT = Path(__file__).resolve().parents[2]
_FIRST, _SECOND, _THIRD = "2026-06-01-00", "2026-12-09-00", "2027-06-01-00"


def _write_revision(root: Path, revision: str, language: str, text: str) -> None:
    directory = root / "editions" / "11e" / revision / language
    directory.mkdir(parents=True)
    document = {
        "title": "Sheet",
        "edition": "11e",
        "revision": revision,
        "language": language,
        "blocks": [{"type": "phase", "title": "PHASE"}, {"type": "paragraph", "text": text}],
    }
    (directory / "content.yaml").write_text(yaml.safe_dump({"document": document}), encoding="utf-8")


def _project_root(tmp_path: Path, revisions: dict[str, str], languages: tuple[str, ...] = ("en",)) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    shutil.copytree(REPO_ROOT / "templates", root / "templates")
    declared = "".join(f"      {language}: {{}}\n" for language in languages)
    (root / "project.yaml").write_text(
        f"editions:\n  11e:\n    template: cheatsheet.html.j2\n    languages:\n{declared}", encoding="utf-8"
    )
    for revision, text in revisions.items():
        for language in languages:
            _write_revision(root, revision, language, text)
    return root


def _history(root: Path, *args: str) -> int:
    return main(["--project-root", str(root), "history", "--edition", "11e", *args])


def _html(root: Path, first: str, last: str, name: str = "en.html") -> str:
    return (root / "out" / "11e" / "history" / f"{first}_{last}" / name).read_text(encoding="utf-8")


def test_history_covers_every_step_between_first_and_last_revision(tmp_path, capsys):
    revisions = {_THIRD: "Move 8 inches.", _FIRST: "Move 6 inches.", _SECOND: "Move 7 inches."}
    root = _project_root(tmp_path, revisions)

    assert _history(root) == 0

    html = _html(root, _FIRST, _THIRD)
    assert html.index(f"{_FIRST} → {_SECOND}<span") < html.index(f"{_SECOND} → {_THIRD}<span")
    assert "<del>6</del>" in html
    assert "<ins>8</ins>" in html
    pdf = root / "out" / "11e" / "history" / f"{_FIRST}_{_THIRD}" / "en.pdf"
    assert pdf.read_bytes().startswith(b"%PDF")
    assert capsys.readouterr().out.strip() == f"11e / {_FIRST} -> {_THIRD} / en -> {pdf}"


def test_from_and_to_limit_the_range(tmp_path):
    revisions = {_FIRST: "Move 6 inches.", _SECOND: "Move 7 inches.", _THIRD: "Move 8 inches."}
    root = _project_root(tmp_path, revisions)

    assert _history(root, "--from", _SECOND, "--to", _THIRD) == 0

    html = _html(root, _SECOND, _THIRD)
    assert _FIRST not in html
    assert "<del>7</del>" in html


def test_unchanged_step_says_so(tmp_path):
    root = _project_root(tmp_path, {_FIRST: "Same.", _SECOND: "Same."})

    assert _history(root) == 0

    assert "No content changes." in _html(root, _FIRST, _SECOND)


def test_print_friendly_adds_a_second_file(tmp_path):
    root = _project_root(tmp_path, {_FIRST: "One.", _SECOND: "Two."})

    assert _history(root, "--print-friendly") == 0

    assert "#f7e0e0" in _html(root, _FIRST, _SECOND)
    assert "#f7e0e0" not in _html(root, _FIRST, _SECOND, "en-print.html")


def test_single_revision_is_an_error(tmp_path, capsys):
    root = _project_root(tmp_path, {_FIRST: "Only."})

    assert _history(root) == 1

    assert "at least two revisions" in capsys.readouterr().err
    assert not (root / "out").exists()


def test_reversed_range_is_an_error(tmp_path, capsys):
    root = _project_root(tmp_path, {_FIRST: "One.", _SECOND: "Two."})

    assert _history(root, "--from", _SECOND, "--to", _FIRST) == 1

    assert "oldest first" in capsys.readouterr().err


def test_unknown_revision_is_an_error(tmp_path, capsys):
    root = _project_root(tmp_path, {_FIRST: "One.", _SECOND: "Two."})

    assert _history(root, "--from", "2020-01-01-00") == 1

    assert "2020-01-01-00" in capsys.readouterr().err


def test_missing_language_content_writes_nothing(tmp_path, capsys):
    root = _project_root(tmp_path, {_FIRST: "One.", _SECOND: "Two."}, languages=("en", "de"))
    shutil.rmtree(root / "editions" / "11e" / _FIRST / "de")

    assert _history(root) == 1

    assert "missing content" in capsys.readouterr().err
    assert not (root / "out").exists()


def test_shipped_content_reports_the_december_changes(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    shutil.copy(REPO_ROOT / "project.yaml", root / "project.yaml")
    shutil.copytree(REPO_ROOT / "editions", root / "editions")
    shutil.copytree(REPO_ROOT / "templates", root / "templates")

    assert _history(root, "--from", _FIRST, "--to", _SECOND) == 0

    english = _html(root, _FIRST, _SECOND)
    assert "[IGNORES COVER] (24.18)" in english
    assert "STEALTH" in english
    german = _html(root, _FIRST, _SECOND, "de.html")
    assert "Änderungsverlauf" in german
    # A label translated only in the newer revision is not a rules change.
    assert "COST" not in german
