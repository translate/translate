from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest

from translate.convert import (
    _po_lookup,  # ruff: ignore[import-private-name]
    asciidoc2po,
    md2po,
    mdx2po,
    po2asciidoc,
    po2md,
    po2mdx,
    po2txt,
    txt2po,
)
from translate.storage import markdown, po


@pytest.mark.parametrize("absolute_template", [False, True])
@pytest.mark.parametrize(
    ("extension", "extract", "render"),
    [
        ("md", md2po.main, po2md.main),
        ("mdx", mdx2po.main, po2mdx.main),
        ("adoc", asciidoc2po.main, po2asciidoc.main),
        ("txt", txt2po.main, po2txt.main),
    ],
)
def test_reordered_contexts(
    tmp_path, monkeypatch, extension, extract, render, absolute_template
) -> None:
    monkeypatch.chdir(tmp_path)
    template = Path("docs") / f"template.{extension}"
    catalog = Path("messages.po")
    output = Path(f"output.{extension}")
    template.parent.mkdir()
    template.write_text("Review.\n\nReview.\n", encoding="utf-8")
    extract([str(template.resolve()), str(catalog)])

    store = po.pofile(catalog.read_bytes())
    expected = [f"{template}:1", f"{template}:3"]
    assert [unit.getcontext() for unit in store.units[1:]] == expected
    assert [unit.getlocations() for unit in store.units[1:]] == [
        [location] for location in expected
    ]
    store.units[1].target = "Check."
    store.units[2].target = "Approve."
    store.units[1:] = reversed(store.units[1:])
    catalog.write_bytes(bytes(store))

    # The catalog recorded a relative name. The template can be opened by its
    # absolute name without losing the distinction between its occurrences.
    template_path = template.resolve() if absolute_template else template
    render(["-t", str(template_path), str(catalog), str(output)])
    assert output.read_text(encoding="utf-8").splitlines() == [
        "Check.",
        "",
        "Approve.",
    ]


@pytest.mark.parametrize(
    ("includefuzzy", "expected"), [(False, "Review."), (True, "Check.")]
)
def test_context_precedes_shared_target(tmp_path, includefuzzy, expected) -> None:
    template = tmp_path / "page.md"
    template.write_text("Review.\n\nReview.\n\nReview.\n", encoding="utf-8")
    store = po.pofile()
    shared = store.addsourceunit("Review.")
    shared.target = "Shared."
    fuzzy = store.addsourceunit("Review.")
    fuzzy.setcontext(f"{template}:1")
    fuzzy.target = "Check."
    fuzzy.markfuzzy()
    empty = store.addsourceunit("Review.")
    empty.setcontext(f"{template}:3")

    output = BytesIO()
    po2md.MarkdownTranslator(store, includefuzzy, None, 0).translate(
        template.open("rb"), output
    )
    assert output.getvalue().decode() == f"{expected}\n\nReview.\n\nShared.\n"


def test_legacy_markdown_lookup_respects_context() -> None:
    source = "See [docs](https://example.com)."
    store = po.pofile()
    for context, prefix in ((":3", "Consult"), (":1", "Read")):
        unit = store.addsourceunit(source)
        unit.setcontext(context)
        unit.target = f"{prefix} [docs](https://example.com)."

    output = BytesIO()
    po2md.MarkdownTranslator(store, False, None, 0).translate(
        BytesIO(f"{source}\n\n{source}\n".encode()), output
    )
    assert output.getvalue().decode() == (
        "Read [docs](https://example.com).\n\nConsult [docs](https://example.com).\n"
    )


def test_shared_catalog_keeps_same_named_templates_distinct(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    templates = Path("docs")
    for directory in ("first", "second"):
        template = templates / directory / "page.md"
        template.parent.mkdir(parents=True)
        template.write_text("Review.\n", encoding="utf-8")
    catalog = Path("messages.po")
    md2po.main(["--multifile=onefile", str(templates.resolve()), str(catalog)])
    store = po.pofile(catalog.read_bytes())
    targets = {"first": "Check.", "second": "Approve."}
    assert {unit.getcontext() for unit in store.units[1:]} == {
        f"{templates / name / 'page.md'}:1" for name in targets
    }
    for unit in store.units[1:]:
        unit.target = targets[Path(unit.getcontext()).parent.name]
    catalog.write_bytes(bytes(store))
    new_template = templates / "third" / "page.md"
    new_template.parent.mkdir()
    new_template.write_text("Review.\n", encoding="utf-8")

    po2md.main(["-t", str(templates.resolve()), "messages.po", "output"])

    for directory, target in (
        ("first", "Check."),
        ("second", "Approve."),
        ("third", "Review."),
    ):
        assert (Path("output") / directory / "page.md").read_text(
            encoding="utf-8"
        ) == f"{target}\n"


@pytest.mark.parametrize(
    ("extension", "extract"),
    [("md", md2po.main), ("mdx", mdx2po.main), ("adoc", asciidoc2po.main)],
)
def test_extraction_with_absolute_source_template(
    tmp_path, monkeypatch, extension, extract
) -> None:
    monkeypatch.chdir(tmp_path)
    template = tmp_path / f"source.{extension}"
    translation = tmp_path / f"translation.{extension}"
    template.write_text("Review.\n\nReview.\n", encoding="utf-8")
    translation.write_text("Check.\n\nApprove.\n", encoding="utf-8")
    catalog = tmp_path / "messages.po"
    extract(["-t", str(template), str(translation), str(catalog)])
    store = po.pofile(catalog.read_bytes())
    assert [(unit.getcontext(), unit.getlocations()) for unit in store.units[1:]] == [
        (f"source.{extension}:{line}", [f"source.{extension}:{line}"])
        for line in (1, 3)
    ]


def test_resolved_aliases_and_absolute_contexts(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    template = Path("page.md")
    template.write_text("Review.\n", encoding="utf-8")
    alias = Path("alias.md")
    other_alias = Path("other.md")
    try:
        alias.symlink_to(template)
        other_alias.symlink_to(template)
    except (OSError, NotImplementedError):
        pytest.skip("Symbolic links are unavailable")

    store = po.pofile()
    unit = store.addsourceunit("Review.")
    unit.setcontext(f"{template.resolve()}:1")
    unit.target = "Check."
    lookup = _po_lookup.POTranslationLookup(store, False)
    assert lookup("Review.", "page.md:1", filename="page.md") == "Check."
    assert lookup("Review.", "alias.md:1", filename="alias.md") == "Check."

    unit = store.addsourceunit("Review.")
    unit.setcontext("alias.md:1")
    unit.target = "Approve."
    unit = store.addsourceunit("Review.")
    unit.target = "Shared."
    lookup = _po_lookup.POTranslationLookup(store, False)
    assert lookup("Review.", "alias.md:1", filename="alias.md") == "Approve."
    assert lookup("Review.", "other.md:1", filename=str(other_alias)) == "Shared."


def test_resolved_context_index_is_reused(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    filename = str(tmp_path / "page.md")
    store = po.pofile()
    for line in range(1, 10):
        unit = store.addsourceunit("Review.")
        unit.setcontext(f"page.md:{line}")
        unit.target = str(line)
    lookup = _po_lookup.POTranslationLookup(store, False)
    assert lookup("Review.", f"{filename}:1", filename=filename) == "1"
    monkeypatch.setattr(_po_lookup, "_LOCATION_BOUNDARY", None)
    assert lookup("Review.", f"{filename}:9", filename=filename) == "9"


def test_resolved_frontmatter_location_with_punctuation(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    template = tmp_path / "page.md"
    template.write_text(
        '---\n"topic: issue[2]/details:7": Review\n---\n', encoding="utf-8"
    )
    store = po.pofile()
    invalid = store.addsourceunit("Review")
    invalid.setcontext("invalid\0path.md:7")
    invalid.target = "Ignore"
    unit = store.addsourceunit("Review")
    unit.setcontext("page.md:frontmatter.topic: issue[2]/details:7")
    unit.target = "Check"
    output = BytesIO()
    po2md.MarkdownTranslator(store, False, None, 0).translate(
        template.open("rb"), output, frontmatter_translate_values=True
    )
    assert (
        output.getvalue().decode() == '---\n"topic: issue[2]/details:7": Check\n---\n'
    )


@pytest.mark.parametrize("merge_duplicates", [False, True])
def test_markdown_filename_free_frontmatter(tmp_path, merge_duplicates) -> None:
    template = tmp_path / "page.md"
    contents = b"---\nfirst: Review\nsecond: Review\n---\n\nReview\n\nReview\n"
    template.write_bytes(contents)
    extracted = markdown.MarkdownFile(
        BytesIO(contents), frontmatter_translate_values=True
    )
    store = po.pofile()
    for unit in extracted.units:
        store.addsourceunit(unit.source).addlocations(unit.getlocations())
    store.removeduplicates("merge" if merge_duplicates else "msgctxt")
    targets = ["Shared"] if merge_duplicates else ["Check", "Approve", "Read", "Edit"]
    for unit, target in zip(store.units[1:], targets, strict=True):
        unit.target = target

    output = BytesIO()
    po2md.MarkdownTranslator(store, False, None, 0).translate(
        template.open("rb"),
        output,
        frontmatter_translate_values=True,
        location_filename="",
    )
    first, second, paragraph, last = targets * 4 if merge_duplicates else targets
    assert output.getvalue().decode() == (
        f"---\nfirst: {first}\nsecond: {second}\n---\n\n{paragraph}\n\n{last}\n"
    )


def test_mdx_contexts_across_markdown_and_jsx(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    template = Path("page.mdx")
    catalog = Path("messages.po")
    output = Path("output.mdx")
    template.write_text(
        '### Name {#first}\n\n<Card label="Name">\n  Name\n</Card>\n\n'
        "### Name {#second}\n",
        encoding="utf-8",
    )
    mdx2po.main([str(template), str(catalog)])
    store = po.pofile(catalog.read_bytes())
    assert [unit.getcontext() for unit in store.units[1:]] == [
        "page.mdx:1",
        "page.mdx:3",
        "page.mdx:4",
        "page.mdx:7",
    ]
    for unit, target in zip(
        store.units[1:], ["Translated", "Label", "Body", "Name"], strict=True
    ):
        unit.target = target
    store.units[1:] = reversed(store.units[1:])
    catalog.write_bytes(bytes(store))

    po2mdx.main(["-t", str(template), str(catalog), str(output)])
    assert output.read_text(encoding="utf-8") == (
        '### Translated {#first}\n\n<Card label="Label">\n  Body\n</Card>\n\n'
        "### Name {#second}\n"
    )
