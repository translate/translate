#
# Copyright 2023 Anders Kaplan
#
# This file is part of the Translate Toolkit.
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, see <https://www.gnu.org/licenses/>.

"""Tests for the Markdown classes."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event
from unittest import TestCase

import pytest
from markdown_it.ruler import Ruler

from translate.storage import base, markdown
from translate.storage.mdxfile import MDXFile


@pytest.mark.parametrize("store_class", [markdown.MarkdownFile, MDXFile])
def test_concurrent_markdown_parses_compile_rules_independently(
    monkeypatch, store_class: type[markdown.MarkdownFile]
) -> None:
    compiling_rules = Event()
    finish_compiling = Event()
    compile_rules = Ruler.__compile__

    def interrupt_rule_compilation(ruler):
        if not compiling_rules.is_set():
            # Pause at the point where MarkdownIt publishes its empty rule cache.
            ruler.__cache__ = {}
            compiling_rules.set()
            assert finish_compiling.wait(5)
        compile_rules(ruler)

    def parse_document(label: str):
        document = f"Read [{label}][ref].\n\n[ref]: /{label}\n"
        return store_class.parsefile(BytesIO(document.encode()))

    monkeypatch.setattr(Ruler, "__compile__", interrupt_rule_compilation)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(parse_document, "alpha")
        try:
            assert compiling_rules.wait(5)
            second = executor.submit(parse_document, "beta").result(5)
        finally:
            finish_compiling.set()
        first = first.result(5)

    assert first.filesrc == "Read [alpha][ref].\n\n[ref]: /alpha\n"
    assert second.filesrc == "Read [beta][ref].\n\n[ref]: /beta\n"
    assert [unit.source for unit in first.units] == ["ref", "Read [alpha]{1}.", "ref"]
    assert [unit.source for unit in second.units] == ["ref", "Read [beta]{1}.", "ref"]


@pytest.mark.parametrize("no_placeholders", [False, True])
def test_reference_syntax_order_and_body_locations(no_placeholders: bool) -> None:
    source = """\
---
title: Untouched
---

[first
 label]:
   <résumé here> 'title'
[second]: /other

> 3. See [the guide][first label] and [inline](<résumé here> (caption)).
>    - Next
>
> 7. Done
"""
    store = markdown.MarkdownFile(
        BytesIO(source.encode()),
        extract_frontmatter=False,
        no_placeholders=no_placeholders,
    )
    paragraph_path = "blockquote[1]/li[1]/p[1]"
    if no_placeholders:
        expected = [
            (
                "See [the guide][first label] and [inline](<résumé here> (caption)).",
                [":6"],
                paragraph_path,
            ),
        ]
    else:
        expected = [
            ("first\n label", [":1"], "link-ref-def[1]"),
            ("title", [":1"], "link-ref-def[1]"),
            ("second", [":1"], "link-ref-def[1]"),
            ("first label", [":6"], paragraph_path),
            ("caption", [":6"], paragraph_path),
            ("See [the guide]{1} and [inline]{2}.", [":6"], paragraph_path),
        ]
    expected.extend(
        [
            ("Next", [":6"], "blockquote[1]/li[1]/li[1]/p[1]"),
            ("Done", [":6"], "blockquote[1]/li[2]/p[1]"),
        ]
    )
    assert [
        (unit.source, unit.getlocations(), unit.getdocpath()) for unit in store.units
    ] == expected
    assert store.filesrc == source.replace(
        "[first\n label]:\n   <résumé here> 'title'",
        "[first\n label]: <résumé here> 'title'",
    ).replace("\n>\n", "\n> \n")


@pytest.mark.parametrize(
    ("no_placeholders", "source_key", "target"),
    [
        (False, "Read [the guide]{1}.", "Lire [le guide]{1}."),
        (True, "Read [the guide][Guide].", "Lire [le guide][Guide]."),
    ],
)
def test_forward_reference_survives_inline_translation(
    no_placeholders: bool, source_key: str, target: str
) -> None:
    source = "Read [the guide][Guide].\n\n[Guide]: <guide path> 'Title'\n"

    def translate(text: str) -> str:
        return target if text == source_key else text

    store = markdown.MarkdownFile(
        BytesIO(source.encode()),
        callback=translate,
        no_placeholders=no_placeholders,
    )
    assert source_key in [unit.source for unit in store.units]
    assert store.filesrc == "Lire [le guide][Guide].\n\n[Guide]: <guide path> 'Title'\n"


def test_tables_keep_pipes_and_surplus_cells_on_reparse() -> None:
    source = r"""| Name | Example |
| ---- | ------- |
| x \| y | `x\|y` | Extra |
After the table.
"""
    store = markdown.MarkdownFile(BytesIO(source.encode()))
    expected = [
        ("Name", "table[1]/r[1]/c[1]"),
        ("Example", "table[1]/r[1]/c[2]"),
        ("x | y", "table[1]/r[2]/c[1]"),
        ("`x|y`", "table[1]/r[2]/c[2]"),
        ("Extra", "table[1]/r[2]/c[3]"),
        ("After the table.", "p[1]"),
    ]
    assert [(unit.source, unit.getdocpath()) for unit in store.units] == expected
    assert r"x \| y" in store.filesrc
    assert r"`x\|y`" in store.filesrc
    reparsed = markdown.MarkdownFile(BytesIO(store.filesrc.encode()))
    assert [(unit.source, unit.getdocpath()) for unit in reparsed.units] == expected


def test_excessive_block_nesting_preserves_document_source() -> None:
    source = "Introduction\n\n" + "> " * 25 + "Quoted text.\n\nConclusion.\n"
    store = markdown.MarkdownFile(BytesIO(source.encode()))
    assert store.filesrc == source
    assert not store.units


def test_ignored_hard_breaks_keep_their_original_markers() -> None:
    source = "<!-- translate:off -->\nOne  \nTwo\\\nThree\n<!-- translate:on -->\n"
    store = markdown.MarkdownFile(BytesIO(source.encode()))
    assert store.filesrc == source
    assert not store.units


@pytest.mark.parametrize(
    ("no_placeholders", "inline"),
    [(False, "{1}the guide{2}"), (True, "<em>the guide</em>")],
)
def test_soft_breaks_next_to_html_are_word_wrapped(
    no_placeholders: bool, inline: str
) -> None:
    store = markdown.MarkdownFile(
        BytesIO(b"Read\n<em>the guide</em>\nagain.  \nNext line.\n"),
        no_placeholders=no_placeholders,
    )
    assert [unit.source for unit in store.units] == [
        f"Read {inline} again.\nNext line."
    ]
    assert store.filesrc == "Read <em>the guide</em> again.\\\nNext line.\n"


class TestMarkdownTranslationUnitExtractionAndTranslation(TestCase):
    def test_empty_document(self) -> None:
        store = self.parse("")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == []
        translated_output = self.get_translated_output(store)
        assert translated_output == ""

    def test_plain_text_paragraph(self) -> None:
        input = [
            " A single paragraph. Slightly indented.\n",
            " Two lines.\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["A single paragraph. Slightly indented. Two lines."]
        assert store.units[0].getlocations()[0].endswith("1")
        translated_output = self.get_translated_output(store)
        assert (
            translated_output == "(A single paragraph. Slightly indented. Two lines.)\n"
        )

    def test_paragraph_with_basic_markup(self) -> None:
        input = [
            " *A* **single** _paragraph_. __Slightly__ ~~indented~~.\n",
            " **With *nested* markup**.\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == [
            "*A* **single** _paragraph_. __Slightly__ ~~indented~~. **With *nested* markup**."
        ]
        translated_output = self.get_translated_output(store)
        assert (
            translated_output
            == "(*A* **single** _paragraph_. __Slightly__ ~~indented~~. **With *nested* markup**.)\n"
        )

    def test_html_character_entities(self) -> None:
        input = "f&ouml;&ouml;"
        store = self.parse(input)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["föö"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(föö)\n"

    def test_hard_line_break(self) -> None:
        input = [
            "alpha\n",
            "beta\\\n",
            "gamma  \n",
            "delta\n",
            "epsilon\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        # both types of hard line breaks are rendered as a single '\n' in the TU
        assert unit_sources == ["alpha beta\ngamma\ndelta epsilon"]
        translated_output = self.get_translated_output(store)
        # a '\n' in the translation gets rendered as '\\\n' in the markdown
        assert translated_output == "(alpha beta\\\ngamma\\\ndelta epsilon)\n"

    def test_escaped_character(self) -> None:
        store = self.parse("\\*escaped, not emphasized\\*\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["\\*escaped, not emphasized\\*"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(\\*escaped, not emphasized\\*)\n"

    def test_html_span(self) -> None:
        store = self.parse("now <p>hear ye</p> all\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["now {1}hear ye{2} all"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(now <p>hear ye</p> all)\n"

    def test_code_span(self) -> None:
        store = self.parse("inline `code` span\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["inline `code` span"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(inline `code` span)\n"

    def test_plain_image(self) -> None:
        store = self.parse('![foo](/url "title")\n')
        unit_sources = self.get_translation_unit_sources(store)
        self.assertCountEqual(
            unit_sources,
            [
                "![foo]{1}",  # structurally important placeholder may not be removed even if it's at the end of the translation unit
                "title",
            ],
        )
        translated_output = self.get_translated_output(store)
        assert translated_output == '(![foo](/url "(title)"))\n'
        # location: link title
        locations = [tu.getlocations()[0] for tu in store.units if tu.source == "title"]
        assert len(locations) == 1
        assert locations[0].endswith("1")

    def test_plain_image_no_title(self) -> None:
        store = self.parse("![foo](/url)\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert (
            unit_sources
            == [
                "![foo]{1}"  # structurally important placeholder may not be removed even if it's at the end of the translation unit
            ]
        )
        translated_output = self.get_translated_output(store)
        assert translated_output == "(![foo](/url))\n"

    def test_plain_link(self) -> None:
        store = self.parse('[link](/url "title \\"&quot;")\n')
        unit_sources = self.get_translation_unit_sources(store)
        self.assertCountEqual(
            unit_sources,
            [
                "[link]{1}",  # structurally important placeholder may not be removed even if it's at the end of the translation unit
                'title ""',
            ],
        )
        translated_output = self.get_translated_output(store)
        assert translated_output == '([link](/url "(title "")"))\n'

    def test_autolink(self) -> None:
        store = self.parse("what's the <http://autolink> problem?\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["what's the {1} problem?"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(what's the <http://autolink> problem?)\n"

    def test_atx_heading(self) -> None:
        store = self.parse("\n##  sweet *potato*  ##\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["sweet *potato*"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "\n## (sweet *potato*) ##\n"
        assert store.units[0].getlocations()[0].endswith("2")

    def test_atx_heading_with_mdx_explicit_id(self) -> None:
        store = self.parse("### Anonymous learners {/* #anonymous */}\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Anonymous learners"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "### (Anonymous learners) {/* #anonymous */}\n"

    def test_atx_heading_strips_explicit_id_from_migrated_translation(self) -> None:
        inputfile = BytesIO(b"### Anonymous learners {/* #anonymous */}\n")
        store = markdown.MarkdownFile(
            inputfile=inputfile,
            callback=lambda text: (
                "Anonyme Lernende {/* #anonymous */}"
                if text == "Anonymous learners"
                else text
            ),
        )

        assert store.filesrc == "### Anonyme Lernende {/* #anonymous */}\n"

    def test_atx_heading_with_classic_explicit_id(self) -> None:
        store = self.parse("### Anonymous *learners* {#anonymous} ###\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Anonymous *learners*"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "### (Anonymous *learners*) {#anonymous} ###\n"

    def test_setext_heading_with_explicit_id(self) -> None:
        store = self.parse("Anonymous learners {/* #anonymous */}\n----------\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Anonymous learners"]
        translated_output = self.get_translated_output(store)
        assert translated_output == (
            "(Anonymous learners) {/* #anonymous */}\n----------\n"
        )

    def test_heading_with_malformed_explicit_id(self) -> None:
        store = self.parse("### Anonymous learners {/* #anonymous /*}\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Anonymous learners {/* #anonymous /*}"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "### (Anonymous learners {/* #anonymous /*})\n"

    def test_empty_atx_heading(self) -> None:
        input = [
            "## \n",
            "#\n",
            "### ###\n",
            "## \t  #### \t\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == []
        assert self.get_translated_output(store) == "##\n#\n### ###\n## ####\n"

    def test_setext_heading(self) -> None:
        store = self.parse("mm potatoes\n-----------\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["mm potatoes"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(mm potatoes)\n-----------\n"
        assert store.units[0].getlocations()[0].endswith("1")

    def test_nested_list(self) -> None:
        input = [
            "* 1. something\n",
            "  2. *or other*\n",
            "* the end.\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        self.assertCountEqual(unit_sources, ["something", "*or other*", "the end."])
        translated_output = self.get_translated_output(store)
        expected = [
            "* 1. (something)\n",
            "  2. (*or other*)\n",
            "* (the end.)\n",
        ]
        assert translated_output == "".join(expected)
        assert store.units[0].getlocations()[0].endswith("1")

    def test_empty_list_item(self) -> None:
        input = [
            "1. foo\n",
            "2.\n",
            "3. bar\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        self.assertCountEqual(unit_sources, ["foo", "bar"])

    def test_code_block(self) -> None:
        input = [
            "    a simple\n",
            "      indented code block\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["a simple\n  indented code block"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "    (a simple\n      indented code block)\n"

    def test_code_block_not_extracted(self) -> None:
        input = [
            "    a simple\n",
            "      indented code block\n",
        ]
        inputfile = BytesIO("".join(input).encode())
        store = markdown.MarkdownFile(
            inputfile=inputfile,
            callback=lambda x: f"({x})",
            extract_code_blocks=False,
        )
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == []

    def test_fenced_code_block(self) -> None:
        input = [
            "```\n",
            "fenced code block\n",
            "```\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["fenced code block"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "```\n(fenced code block)\n```\n"

    def test_fenced_code_block_with_language(self) -> None:
        input = [
            "```python\n",
            "print('hello')\n",
            "```\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["print('hello')"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "```python\n(print('hello'))\n```\n"

    def test_frontmatter_is_normal_translation_unit(self) -> None:
        inputfile = BytesIO(
            b"---\ntitle: Example\nauthor: John Smith\n---\n\n# Heading\nBody text.\n"
        )
        inputfile.name = "file.md"
        store = markdown.MarkdownFile(
            inputfile=inputfile,
            callback=lambda x: f"({x})",
        )
        assert self.get_translation_unit_sources(store) == [
            "---\ntitle: Example\nauthor: John Smith\n---\n\n",
            "Heading",
            "Body text.",
        ]
        assert not store.units[0].isheader()
        assert store.units[0].getlocations() == ["file.md:1"]
        assert store.units[0].getdocpath() == "frontmatter[1]"
        assert (
            self.get_translated_output(store)
            == """(---
title: Example
author: John Smith
---

)# (Heading)
(Body text.)
"""
        )

    def test_frontmatter_not_extracted_when_disabled(self) -> None:
        inputfile = BytesIO(
            b"---\ntitle: Example\nauthor: John Smith\n---\n\n# Heading\nBody text.\n"
        )
        store = markdown.MarkdownFile(
            inputfile=inputfile,
            callback=lambda x: f"({x})",
            extract_frontmatter=False,
        )
        assert self.get_translation_unit_sources(store) == ["Heading", "Body text."]
        assert (
            self.get_translated_output(store)
            == """---
title: Example
author: John Smith
---

# (Heading)
(Body text.)
"""
        )

    def test_fenced_code_block_not_extracted(self) -> None:
        input = [
            "```python\n",
            "print('hello')\n",
            "```\n",
        ]
        inputfile = BytesIO("".join(input).encode())
        store = markdown.MarkdownFile(
            inputfile=inputfile,
            callback=lambda x: f"({x})",
            extract_code_blocks=False,
        )
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == []

    def test_html_block(self) -> None:
        input = [
            '<i class="foo">\n',
            "*bar*\n",
            "</i>\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == []

    def test_standalone_br_does_not_swallow_following_block(self) -> None:
        cases = [
            (
                "<br>\n> With the Cyber Resilience Act.\n",
                ["With the Cyber Resilience Act."],
                "<br>\n> (With the Cyber Resilience Act.)\n",
            ),
            (
                "<br />\n> Quoted line.\n",
                ["Quoted line."],
                "<br />\n> (Quoted line.)\n",
            ),
            (
                "<br>\nPlain text line.\n",
                ["Plain text line."],
                "<br>\n(Plain text line.)\n",
            ),
            (
                "> <br>\n> Nested quote.\n",
                ["Nested quote."],
                "> <br>\n> (Nested quote.)\n",
            ),
            (
                '<BR class="gap">\n> Uppercase br.\n',
                ["Uppercase br."],
                '<BR class="gap">\n> (Uppercase br.)\n',
            ),
            (
                "<br>\n\n> Separated quote.\n",
                ["Separated quote."],
                "<br>\n\n> (Separated quote.)\n",
            ),
        ]
        for src, expected_units, expected_output in cases:
            with self.subTest(src=src):
                store = self.parse(src)
                assert self.get_translation_unit_sources(store) == expected_units
                assert self.get_translated_output(store) == expected_output

    def test_block_quote(self) -> None:
        input = [
            "> # Foo\n",
            "> bar\n",
            "> baz\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        self.assertCountEqual(unit_sources, ["Foo", "bar baz"])
        locations = [
            tu.getlocations()[0] for tu in store.units if tu.source == "bar baz"
        ]
        assert len(locations) == 1
        assert locations[0].endswith("1")

    def test_link_reference_definition_and_full_reference_link(self) -> None:
        input = [
            '[foo *bar*]: train.jpg "train & tracks"\n',
            "[railroad link][foo *bar*] hello\n",
        ]
        store = self.parse("".join(input))
        self.assertCountEqual(
            self.get_translation_unit_sources(store),
            [
                "foo *bar*",
                "train & tracks",
                "[railroad link]{1} hello",
                "foo *bar*",
            ],
        )
        expected = [
            '[(foo *bar*)]: train.jpg "(train & tracks)"\n',
            "([railroad link][(foo *bar*)] hello)\n",
        ]
        assert self.get_translated_output(store) == "".join(expected)
        # location: link title
        locations = [
            tu.getlocations()[0] for tu in store.units if tu.source == "train & tracks"
        ]
        assert len(locations) == 1
        assert locations[0].endswith("1")
        # location: link label
        locations = [
            tu.getlocations()[0] for tu in store.units if tu.source == "foo *bar*"
        ]
        assert len(locations) == 2
        assert all(loc.endswith(str(i)) for i, loc in enumerate(locations, start=1))

    def test_link_reference_definition_and_shortcut_reference_link(self) -> None:
        store = self.parse('[foo *bar*]: train.jpg "train & tracks"\n![foo *bar*]\n')
        unit_sources = self.get_translation_unit_sources(store)
        self.assertCountEqual(
            unit_sources, ["foo *bar*", "train & tracks", "![foo *bar*]"]
        )
        translated_output = self.get_translated_output(store)
        assert (
            translated_output
            == '[(foo *bar*)]: train.jpg "(train & tracks)"\n(![foo *bar*])\n'
        )

    def test_link_reference_definition_and_collapsed_reference_link(self) -> None:
        store = self.parse('[foo *bar*]: train.jpg "train & tracks"\n![foo *bar*][]\n')
        unit_sources = self.get_translation_unit_sources(store)
        self.assertCountEqual(
            unit_sources, ["foo *bar*", "train & tracks", "![foo *bar*][]"]
        )
        translated_output = self.get_translated_output(store)
        assert (
            translated_output
            == '[(foo *bar*)]: train.jpg "(train & tracks)"\n(![foo *bar*][])\n'
        )

    def test_table_with_header(self) -> None:
        input = [
            "| First cell | Second cell |\n",
            "| ---------- | ----------- |\n",
            "| Third      | Fourth      |\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        self.assertCountEqual(
            unit_sources, ["First cell", "Second cell", "Third", "Fourth"]
        )
        translated_output = self.get_translated_output(store)
        expected = [
            "| (First cell) | (Second cell) |\n",
            "| ------------ | ------------- |\n",
            "| (Third)      | (Fourth)      |\n",
        ]
        assert translated_output == "".join(expected)
        # location: table header cell
        locations = [
            tu.getlocations()[0] for tu in store.units if tu.source == "First cell"
        ]
        assert len(locations) == 1
        assert locations[0].endswith("1")
        # location: regular table cell
        locations = [
            tu.getlocations()[0] for tu in store.units if tu.source == "Fourth"
        ]
        assert len(locations) == 1
        assert locations[0].endswith("1")

    def test_thematic_break(self) -> None:
        store = self.parse("*******\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == []
        translated_output = self.get_translated_output(store)
        assert translated_output == "*******\n"

    def test_nested_block_tokens(self) -> None:
        input = [
            "> text\n",
            "> 1. list item\n",
            ">\n",
            "> more text\n",
        ]
        store = self.parse("".join(input))
        unit_sources = self.get_translation_unit_sources(store)
        self.assertCountEqual(unit_sources, ["text", "list item", "more text"])
        translated_output = self.get_translated_output(store)
        expected = [
            "> (text)\n",
            "> 1. (list item)\n",
            "> \n",
            "> (more text)\n",
        ]
        assert translated_output == "".join(expected)

    def test_merging_of_adjacent_placeholders(self) -> None:
        store = self.parse("now hear ye</p> <h1> all\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["now hear ye{1} all"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(now hear ye</p> <h1> all)\n"

    def test_remove_placeholders_from_both_ends_of_translation_units(self) -> None:
        store = self.parse("<http://autolink> <h1> yeah </h1> <http://autolink>\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["yeah"]
        translated_output = self.get_translated_output(store)
        assert (
            translated_output
            == "<http://autolink> <h1> (yeah) </h1> <http://autolink>\n"
        )

    def test_paragraph_with_only_whitespace_and_placeholders(self) -> None:
        store = self.parse("<http://autolink> <p> <p> <p>\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == []
        translated_output = self.get_translated_output(store)
        assert translated_output == "<http://autolink> <p> <p> <p>\n"

    def test_image_embedded_in_link(self) -> None:
        store = self.parse(
            "[*embedded image* ![moon](moon.jpg \"the moon y'all\")](/uri 'link title')\n"
        )
        unit_sources = self.get_translation_unit_sources(store)
        self.assertCountEqual(
            unit_sources,
            [
                "[*embedded image* ![moon]{1}]{2}",
                "the moon y'all",
                "link title",
            ],
        )
        translated_output = self.get_translated_output(store)
        assert (
            translated_output
            == "([*embedded image* ![moon](moon.jpg \"(the moon y'all)\")](/uri '(link title)'))\n"
        )

    def test_identity_lookup_preserves_duplicate_occurrences(self) -> None:
        """Presence checks must not consume the next translation occurrence."""
        source = "See [docs]{1}."
        targets = iter([source, "Read [docs]{1}."])

        def callback(text: str) -> str:
            return next(targets) if text == source else text

        store = markdown.MarkdownFile(
            inputfile=BytesIO(b"See [docs](url).\n\nSee [docs](url).\n"),
            callback=callback,
        )

        assert store.filesrc == "See [docs](url).\n\nRead [docs](url).\n"

    def test_identity_lookup_keeps_primary_translation(self) -> None:
        """The presence lookup must not replace a context-selected identity."""
        store = markdown.MarkdownFile(
            inputfile=BytesIO(b"See [docs](url).\n"),
            callback=lambda text: text,
            lookup_callback=lambda text: "Other [docs]{1}.",
        )

        assert store.filesrc == "See [docs](url).\n"

    def test_placeholder_trimming(self) -> None:
        fragments = [
            markdown.Fragment("a", placeholder_content=[markdown.Fragment("")]),
            markdown.Fragment(" "),
            markdown.Fragment("b"),
            markdown.Fragment(" "),
            markdown.Fragment("c", placeholder_content=[markdown.Fragment("")]),
        ]
        (
            leader,
            content,
            trailer,
        ) = markdown.TranslatingMarkdownRenderer.trim_flanking_placeholders(fragments)
        assert leader == fragments[0:2]
        assert content == fragments[2:3]
        assert trailer == fragments[3:5]

        fragments[0].important = True
        fragments[4].important = True
        (
            leader,
            content,
            trailer,
        ) = markdown.TranslatingMarkdownRenderer.trim_flanking_placeholders(fragments)
        assert leader == []
        assert content == fragments
        assert trailer == []

    def test_parse_without_callback_no_duplicate_units(self) -> None:
        """Parsing with default callback should not create duplicate units for links."""
        md = "Click [here](https://example.com) for more info.\n"
        inputfile = BytesIO(md.encode())
        store = markdown.MarkdownFile(inputfile=inputfile)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Click [here]{1} for more info."]
        assert store.units[0].getdocpath() == "p[1]"

    def test_parse_without_callback_multiple_links(self) -> None:
        """Parsing with default callback uses placeholder markers for links."""
        md = "See [a](http://a.com) and [b](http://b.com).\n"
        inputfile = BytesIO(md.encode())
        store = markdown.MarkdownFile(inputfile=inputfile)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["See [a]{1} and [b]{2}."]

    @staticmethod
    def parse(md):
        inputfile = BytesIO(md.encode())
        return markdown.MarkdownFile(inputfile=inputfile, callback=lambda x: f"({x})")

    @staticmethod
    def get_translation_unit_sources(store):
        return [tu.source for tu in store.units]

    @staticmethod
    def get_translated_output(store):
        return store.filesrc


class TestMarkdownNoPlaceholders(TestMarkdownTranslationUnitExtractionAndTranslation):
    """
    Tests for no_placeholders=True mode.

    In this mode inline elements (links, images, autolinks, HTML spans) are
    rendered verbatim in translation units — no {n} marker substitution occurs
    and no sub-attribute extraction (e.g. link titles) is performed.
    """

    def test_html_span(self) -> None:
        store = self.parse("now <p>hear ye</p> all\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["now <p>hear ye</p> all"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(now <p>hear ye</p> all)\n"

    def test_plain_image(self) -> None:
        store = self.parse('![foo](/url "title")\n')
        unit_sources = self.get_translation_unit_sources(store)
        # title is NOT extracted as a separate unit; the whole link is one unit
        assert unit_sources == ['![foo](/url "title")']
        translated_output = self.get_translated_output(store)
        assert translated_output == '(![foo](/url "title"))\n'

    def test_plain_image_no_title(self) -> None:
        store = self.parse("![foo](/url)\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["![foo](/url)"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(![foo](/url))\n"

    def test_plain_link(self) -> None:
        store = self.parse('[link](/url "title \\"&quot;")\n')
        unit_sources = self.get_translation_unit_sources(store)
        # title is NOT extracted as a separate unit; HTML entity &quot; is decoded
        # by the parser and the base renderer re-encodes it as a plain " character
        assert unit_sources == ['[link](/url "title """)']
        translated_output = self.get_translated_output(store)
        assert translated_output == '([link](/url "title """))\n'

    def test_link_reference_definition_and_full_reference_link(self) -> None:
        input = [
            '[foo *bar*]: train.jpg "train & tracks"\n',
            "[railroad link][foo *bar*] hello\n",
        ]
        store = self.parse("".join(input))
        # In no_placeholders mode, the definition is NOT extracted as translation
        # units at all (no separate label or title units) — it is rendered verbatim
        # so that inline reference links keep the same original label and resolve.
        self.assertCountEqual(
            self.get_translation_unit_sources(store),
            [
                "[railroad link][foo *bar*] hello",
            ],
        )
        expected = [
            '[foo *bar*]: train.jpg "train & tracks"\n',
            "([railroad link][foo *bar*] hello)\n",
        ]
        assert self.get_translated_output(store) == "".join(expected)

    def test_link_reference_definition_and_shortcut_reference_link(self) -> None:
        store = self.parse('[foo *bar*]: train.jpg "train & tracks"\n![foo *bar*]\n')
        unit_sources = self.get_translation_unit_sources(store)
        # definition is verbatim; only the shortcut reference is translated
        self.assertCountEqual(unit_sources, ["![foo *bar*]"])
        translated_output = self.get_translated_output(store)
        assert (
            translated_output
            == '[foo *bar*]: train.jpg "train & tracks"\n(![foo *bar*])\n'
        )

    def test_link_reference_definition_and_collapsed_reference_link(self) -> None:
        store = self.parse('[foo *bar*]: train.jpg "train & tracks"\n![foo *bar*][]\n')
        unit_sources = self.get_translation_unit_sources(store)
        # definition is verbatim; only the collapsed reference is translated
        self.assertCountEqual(unit_sources, ["![foo *bar*][]"])
        translated_output = self.get_translated_output(store)
        assert (
            translated_output
            == '[foo *bar*]: train.jpg "train & tracks"\n(![foo *bar*][])\n'
        )

    def test_remove_placeholders_from_both_ends_of_translation_units(self) -> None:
        # In no_placeholders mode, inline elements are not trimmed from the ends
        # of translation units — the whole content is extracted verbatim.
        store = self.parse("<http://autolink> <h1> yeah </h1> <http://autolink>\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["<http://autolink> <h1> yeah </h1> <http://autolink>"]
        translated_output = self.get_translated_output(store)
        assert (
            translated_output
            == "(<http://autolink> <h1> yeah </h1> <http://autolink>)\n"
        )

    def test_paragraph_with_only_whitespace_and_placeholders(self) -> None:
        # In no_placeholders mode, all inline content is rendered verbatim so
        # paragraphs consisting only of inline elements ARE extracted.
        store = self.parse("<http://autolink> <p> <p> <p>\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["<http://autolink> <p> <p> <p>"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(<http://autolink> <p> <p> <p>)\n"

    def test_autolink(self) -> None:
        store = self.parse("what's the <http://autolink> problem?\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["what's the <http://autolink> problem?"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(what's the <http://autolink> problem?)\n"

    def test_merging_of_adjacent_placeholders(self) -> None:
        # In no_placeholders mode there are no placeholder fragments to merge;
        # the content is rendered verbatim.
        store = self.parse("now hear ye</p> <h1> all\n")
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["now hear ye</p> <h1> all"]
        translated_output = self.get_translated_output(store)
        assert translated_output == "(now hear ye</p> <h1> all)\n"

    def test_image_embedded_in_link(self) -> None:
        store = self.parse(
            "[*embedded image* ![moon](moon.jpg \"the moon y'all\")](/uri 'link title')\n"
        )
        unit_sources = self.get_translation_unit_sources(store)
        # Only one unit — titles/nested images are not extracted separately
        assert unit_sources == [
            "[*embedded image* ![moon](moon.jpg \"the moon y'all\")](/uri 'link title')"
        ]
        translated_output = self.get_translated_output(store)
        assert (
            translated_output
            == "([*embedded image* ![moon](moon.jpg \"the moon y'all\")](/uri 'link title'))\n"
        )

    def test_parse_without_callback_no_duplicate_units(self) -> None:
        """In no_placeholders mode, full link syntax is preserved in unit sources."""
        md = "Click [here](https://example.com) for more info.\n"
        inputfile = BytesIO(md.encode())
        store = markdown.MarkdownFile(inputfile=inputfile, no_placeholders=True)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Click [here](https://example.com) for more info."]
        assert store.units[0].getdocpath() == "p[1]"

    def test_parse_without_callback_multiple_links(self) -> None:
        """In no_placeholders mode, multiple links are preserved verbatim."""
        md = "See [a](http://a.com) and [b](http://b.com).\n"
        inputfile = BytesIO(md.encode())
        store = markdown.MarkdownFile(inputfile=inputfile, no_placeholders=True)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["See [a](http://a.com) and [b](http://b.com)."]

    @staticmethod
    def parse(md):
        inputfile = BytesIO(md.encode())
        return markdown.MarkdownFile(
            inputfile=inputfile,
            callback=lambda x: f"({x})",
            no_placeholders=True,
        )


class TestMarkdownRendering:
    def test_legacy_explicit_heading_id_translation(self) -> None:
        source = "### Anonymous learners {/* #anonymous */}\n"
        legacy_source = "Anonymous learners {/* #anonymous */}"

        for legacy_target in (
            "Anonyme Lernende",
            "Anonyme Lernende {/* #anonymous */}",
            "Anonyme Lernende {#translated-anchor}",
        ):
            inputfile = BytesIO(source.encode())
            store = markdown.MarkdownFile(
                inputfile=inputfile,
                callback=lambda text, target=legacy_target: (
                    target if text == legacy_source else text
                ),
            )

            assert [unit.source for unit in store.units] == ["Anonymous learners"]
            assert store.filesrc == "### Anonyme Lernende {/* #anonymous */}\n"

    def test_hard_line_break_in_translation_unit(self) -> None:
        input = "yes box\n"
        inputfile = BytesIO(input.encode())
        store = markdown.MarkdownFile(
            inputfile=inputfile, callback=lambda x: x.replace(" ", "\n")
        )
        assert store.filesrc == "yes\\\nbox\n"

    def test_missing_placeholder(self) -> None:
        input = "yes <http://autolink> box\n"
        inputfile = BytesIO(input.encode())
        store = markdown.MarkdownFile(
            inputfile=inputfile, callback=lambda x: x.replace("{1}", "??")
        )
        assert store.filesrc == "yes ?? box\n"

    def test_duplicate_placeholder(self) -> None:
        input = "yes <http://autolink> box\n"
        inputfile = BytesIO(input.encode())
        store = markdown.MarkdownFile(
            inputfile=inputfile, callback=lambda x: x.replace("{1}", "{1}{1}")
        )
        assert store.filesrc == "yes <http://autolink><http://autolink> box\n"

    def test_extraneous_placeholder(self) -> None:
        input = "yes <http://autolink> box\n"
        inputfile = BytesIO(input.encode())
        store = markdown.MarkdownFile(
            inputfile=inputfile, callback=lambda x: x.replace("{1}", "{1}{2}")
        )
        assert store.filesrc == "yes <http://autolink>{2} box\n"

    def test_reordered_placeholders(self) -> None:
        input = "yes <http://autolink> box <hr> all right\n"
        inputfile = BytesIO(input.encode())
        store = markdown.MarkdownFile(
            inputfile=inputfile, callback=lambda x: "all {2} messed up {1}!"
        )
        assert store.filesrc == "all <hr> messed up <http://autolink>!\n"

    def test_invalid_markdown_in_translation(self) -> None:
        # The translated text is processed by removing leading and trailing
        # whitespace, converting line breaks to hard line breaks, and replacing
        # placeholders. Nothing else. Therefore it's quite possible to produce
        # invalid markdown, or rather, unexpected markdown this way.
        # This is by design.
        input = "whatever\n"
        inputfile = BytesIO(input.encode())
        store = markdown.MarkdownFile(
            inputfile=inputfile,
            callback=lambda x: "\t1.  ---  \n|  yeah  |\n|  whatever |  ",
        )
        assert store.filesrc == "1.  ---  \\\n|  yeah  |\\\n|  whatever |\n"


class TestMarkdownTranslationIgnore:
    def test_ignore_section_basic(self) -> None:
        """Test that content between translate:off and translate:on is not extracted."""
        input = """Translate this

<!-- translate:off -->

Don't translate this

<!-- translate:on -->

Translate this too
"""
        store = self.parse(input)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Translate this", "Translate this too"]
        translated_output = self.get_translated_output(store)
        expected = """(Translate this)

<!-- translate:off -->

Don't translate this

<!-- translate:on -->

(Translate this too)
"""
        assert translated_output == expected

    def test_ignore_section_with_markup(self) -> None:
        """Test that ignored content preserves its markup."""
        input = """Before

<!-- translate:off -->

**Bold** and *italic* text with [links](https://example.com)

<!-- translate:on -->

After
"""
        store = self.parse(input)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Before", "After"]
        translated_output = self.get_translated_output(store)
        expected = """(Before)

<!-- translate:off -->

**Bold** and *italic* text with [links](https://example.com)

<!-- translate:on -->

(After)
"""
        assert translated_output == expected

    def test_ignore_section_with_code_block(self) -> None:
        """Test ignoring sections with code blocks."""
        input = """Text before

<!-- translate:off -->

```python
def hello():
    print("world")
```

<!-- translate:on -->

Text after
"""
        store = self.parse(input)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Text before", "Text after"]

    def test_multiple_ignore_sections(self) -> None:
        """Test multiple ignore sections in the same document."""
        input = """First

<!-- translate:off -->

Ignore A

<!-- translate:on -->

Second

<!-- translate:off -->

Ignore B

<!-- translate:on -->

Third
"""
        store = self.parse(input)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["First", "Second", "Third"]

    def test_ignore_at_start(self) -> None:
        """Test that ignore section at start of document works."""
        input = """<!-- translate:off -->

Ignored

<!-- translate:on -->

Translated
"""
        store = self.parse(input)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Translated"]

    def test_ignore_at_end(self) -> None:
        """Test that ignore section at end of document works."""
        input = """Translated

<!-- translate:off -->

Ignored
"""
        store = self.parse(input)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Translated"]

    def test_nested_structures_in_ignore(self) -> None:
        """Test that nested structures like lists and quotes are ignored."""
        input = """Before

<!-- translate:off -->

> Block quote
> - List item 1
> - List item 2

<!-- translate:on -->

After
"""
        store = self.parse(input)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Before", "After"]

    def test_link_references_in_ignore(self) -> None:
        """Test that link reference definitions in ignored sections are not extracted."""
        input = """Text

<!-- translate:off -->

[Reference 1]: https://example.com "Title 1"
[Reference 2]: https://example.org

<!-- translate:on -->

More text
"""
        store = self.parse(input)
        unit_sources = self.get_translation_unit_sources(store)
        assert unit_sources == ["Text", "More text"]
        # Verify the link references are preserved in output
        assert "[Reference 1]: https://example.com" in store.filesrc
        assert "[Reference 2]: https://example.org" in store.filesrc

    def test_docpath_heading_hierarchy(self) -> None:
        """Test logical document path with heading hierarchy."""
        input = "# Chapter 1\n\nFirst paragraph.\n\nSecond paragraph.\n\n## Section 1.1\n\nThird paragraph.\n\n# Chapter 2\n\nFourth paragraph.\n"
        store = self.parse(input)
        docpaths = [tu.getdocpath() for tu in store.units]
        assert docpaths == [
            "h1[1]",
            "h1[1]/p[1]",
            "h1[1]/p[2]",
            "h1[1]/h2[1]",
            "h1[1]/h2[1]/p[1]",
            "h1[2]",
            "h1[2]/p[1]",
        ]

    def test_docpath_no_initial_heading(self) -> None:
        """Test docpath for content before any heading."""
        input = "Introduction.\n\n# Title\n\nContent.\n"
        store = self.parse(input)
        assert store.units[0].getdocpath() == "p[1]"
        assert store.units[1].getdocpath() == "h1[1]"
        assert store.units[2].getdocpath() == "h1[1]/p[1]"

    def test_docpath_list_items(self) -> None:
        """Test docpath for list items."""
        input = "# Title\n\n- Item 1\n- Item 2\n- Item 3\n"
        store = self.parse(input)
        docpaths = [tu.getdocpath() for tu in store.units]
        assert docpaths == [
            "h1[1]",
            "h1[1]/li[1]/p[1]",
            "h1[1]/li[2]/p[1]",
            "h1[1]/li[3]/p[1]",
        ]

    def test_docpath_blockquote(self) -> None:
        """Test docpath for blockquotes."""
        input = "# Title\n\n> A quote\n\nParagraph.\n"
        store = self.parse(input)
        docpaths = [tu.getdocpath() for tu in store.units]
        assert docpaths == [
            "h1[1]",
            "h1[1]/blockquote[1]/p[1]",
            "h1[1]/p[1]",
        ]

    def test_docpath_table(self) -> None:
        """Test docpath for tables."""
        input = "# Title\n\nParagraph.\n\n| A | B |\n|---|---|\n| 1 | 2 |\n"
        store = self.parse(input)
        assert store.units[0].getdocpath() == "h1[1]"
        assert store.units[1].getdocpath() == "h1[1]/p[1]"
        # Each table cell gets a unique docpath
        docpaths = [tu.getdocpath() for tu in store.units[2:]]
        assert docpaths == [
            "h1[1]/table[1]/r[1]/c[1]",
            "h1[1]/table[1]/r[1]/c[2]",
            "h1[1]/table[1]/r[2]/c[1]",
            "h1[1]/table[1]/r[2]/c[2]",
        ]

    def test_docpath_setext_headings(self) -> None:
        """Test docpath with setext-style headings."""
        input = "Chapter 1\n=========\n\nContent.\n\nSection 1.1\n-----------\n\nMore content.\n"
        store = self.parse(input)
        docpaths = [tu.getdocpath() for tu in store.units]
        assert docpaths == [
            "h1[1]",
            "h1[1]/p[1]",
            "h1[1]/h2[1]",
            "h1[1]/h2[1]/p[1]",
        ]

    @staticmethod
    def parse(md):
        inputfile = BytesIO(md.encode())
        return markdown.MarkdownFile(inputfile=inputfile, callback=lambda x: f"({x})")

    @staticmethod
    def get_translation_unit_sources(store):
        return [tu.source for tu in store.units]

    @staticmethod
    def get_translated_output(store):
        return store.filesrc


class TestMarkdownFrontmatterTranslateValues(TestCase):
    """Tests for the value-only front matter mode (frontmatter_translate_values=True)."""

    @staticmethod
    def alias_frontmatter(depth: int, leaf: str = "value") -> str:
        body = f"a0: &a0 [{leaf}]\n" + "".join(
            f"a{index}: &a{index} [*a{index - 1}, *a{index - 1}]\n"
            for index in range(1, depth + 1)
        )
        return f"---\n{body}---\n"

    def test_alias_node_limit_without_units(self) -> None:
        with pytest.raises(base.ParseError, match="10 node extraction limit"):
            self.parse(
                self.alias_frontmatter(6, leaf=""),
                max_yaml_nodes=10,
                max_yaml_units=None,
            )

    def test_alias_unit_limit(self) -> None:
        with pytest.raises(base.ParseError, match="10 unit extraction limit"):
            self.parse(
                self.alias_frontmatter(6),
                max_yaml_nodes=None,
                max_yaml_units=10,
            )

    # A realistic fixture resembling the pro6pp news front matter: literal block
    # scalars, single-quoted scalars, a block sequence and a nested mapping.
    REALISTIC_FRONT_MATTER = (
        "---\n"
        "metaTitle: |\n"
        "  Discover the best deals\n"
        "  in your neighborhood.\n"
        "metaDescription: |\n"
        "  Save money every day\n"
        "  with local offers.\n"
        "heading: 'Discover Amazing Deals'\n"
        "date: '2024-07-25'\n"
        "draft: false\n"
        "order: 3\n"
        "authors:\n"
        "  - 'Kees'\n"
        "  - 'Jan'\n"
        "seo:\n"
        "  description: 'Nested deals'\n"
        "  keywords:\n"
        "    - 'deals'\n"
        "    - 'local'\n"
        "---\n"
    )

    @staticmethod
    def parse(md, callback=None, **kwargs):
        inputfile = BytesIO(md.encode())
        inputfile.name = "file.md"
        return markdown.MarkdownFile(
            inputfile=inputfile,
            callback=callback or (lambda x: f"({x})"),
            frontmatter_translate_values=True,
            **kwargs,
        )

    @staticmethod
    def sources(store):
        return [tu.source for tu in store.units]

    @staticmethod
    def front_matter_of(text):
        """Return the front matter block (fences included, body excluded)."""
        return text.split("\n---\n", 1)[0] + "\n---\n"

    def test_keys_preserved_values_translated(self) -> None:
        store = self.parse(
            "---\nmetaTitle: Welcome\npublisherName: ACME\n---\n\n# Heading\n"
        )
        # One unit per scalar value, plus the heading.
        assert self.sources(store) == ["Welcome", "ACME", "Heading"]
        # Keys are preserved; only the values are wrapped by the callback.
        assert store.filesrc == (
            "---\nmetaTitle: (Welcome)\npublisherName: (ACME)\n---\n\n# (Heading)\n"
        )

    def test_location_and_docpath_use_key_path(self) -> None:
        store = self.parse("---\nmetaTitle: Welcome\n---\nBody\n")
        unit = store.units[0]
        assert unit.source == "Welcome"
        assert unit.getlocations() == ["file.md:frontmatter.metaTitle"]
        assert unit.getdocpath() == "frontmatter.metaTitle"

    def test_non_string_scalars_not_translated(self) -> None:
        store = self.parse("---\ntitle: Hi\ndraft: false\norder: 3\n---\nBody\n")
        # bool and int values are left untouched.
        assert self.sources(store) == ["Hi", "Body"]
        assert "draft: false" in store.filesrc
        assert "order: 3" in store.filesrc

    def test_nested_map_and_list(self) -> None:
        store = self.parse(
            "---\nauthors:\n  - Alice\n  - Bob\nseo:\n  description: Deals\n---\nBody\n"
        )
        assert self.sources(store) == ["Alice", "Bob", "Deals", "Body"]
        docpaths = [tu.getdocpath() for tu in store.units[:3]]
        assert docpaths == [
            "frontmatter.authors[0]",
            "frontmatter.authors[1]",
            "frontmatter.seo.description",
        ]

    def test_quoting_style_preserved(self) -> None:
        store = self.parse("---\ndouble: \"Hello\"\nsingle: 'World'\n---\nBody\n")
        assert 'double: "(Hello)"' in store.filesrc
        assert "single: '(World)'" in store.filesrc

    def test_comments_preserved(self) -> None:
        store = self.parse("---\n# a comment\ntitle: Hi\n---\nBody\n")
        assert "# a comment" in store.filesrc
        assert "title: (Hi)" in store.filesrc

    def test_empty_front_matter_emits_no_unit(self) -> None:
        # Empty front matter must not serialize a synthetic ``null`` document.
        store = self.parse("---\n---\nBody\n")
        assert self.sources(store) == ["Body"]
        assert "null" not in store.filesrc
        assert self.front_matter_of(store.filesrc) == "---\n---\n"

    def test_comment_only_front_matter_preserved(self) -> None:
        # Comment-only front matter has no scalar values: emit no unit, keep the
        # comment, and do not serialize a synthetic ``null`` document.
        store = self.parse("---\n# just a comment\n---\nBody\n")
        assert self.sources(store) == ["Body"]
        assert "null" not in store.filesrc
        assert self.front_matter_of(store.filesrc) == "---\n# just a comment\n---\n"

    def test_empty_string_value_preserved_without_unit(self) -> None:
        # An empty scalar value is preserved verbatim but emits no unit.
        store = self.parse("---\ntitle: ''\nname: Hi\n---\nBody\n")
        assert self.sources(store) == ["Hi", "Body"]
        assert "title: ''" in store.filesrc
        assert "name: (Hi)" in store.filesrc

    def test_malformed_yaml_falls_back_to_blob(self) -> None:
        # An unterminated quote is invalid YAML; the whole block becomes one unit.
        store = self.parse('---\ntitle: "unterminated\nheading: x\n---\nBody\n')
        assert store.units[0].getdocpath() == "frontmatter[1]"
        assert store.units[0].source.startswith("---\n")
        assert self.sources(store)[1:] == ["Body"]

    def test_no_frontmatter_is_noop(self) -> None:
        store = self.parse("# Heading\nBody text.\n")
        assert self.sources(store) == ["Heading", "Body text."]

    def test_default_mode_keeps_blob_behavior(self) -> None:
        # Without the flag the front matter is still a single opaque unit.
        inputfile = BytesIO(b"---\ntitle: Example\n---\n\nBody\n")
        store = markdown.MarkdownFile(inputfile=inputfile, callback=lambda x: f"({x})")
        assert store.units[0].getdocpath() == "frontmatter[1]"
        assert store.units[0].source == "---\ntitle: Example\n---\n\n"

    def test_identity_round_trip_is_byte_identical(self) -> None:
        """An identity translation reproduces the front matter byte-for-byte."""
        store = self.parse(
            self.REALISTIC_FRONT_MATTER + "\n# Body\n", callback=lambda x: x
        )
        assert self.front_matter_of(store.filesrc) == self.REALISTIC_FRONT_MATTER

    def test_translation_changes_only_values(self) -> None:
        """
        Translating wraps every value but touches nothing else.

        Verified by a reversible marker translation: wrapping each value in
        sentinels and then stripping the sentinels from the serialized output
        must reproduce the byte-identical identity round-trip. Any change to a
        key, fence, quote, comment, block-scalar style or list indentation would
        survive the strip and break the comparison.
        """
        open_marker, close_marker = "QQOPEN_", "_CLOSEQQ"
        store = self.parse(
            self.REALISTIC_FRONT_MATTER + "\n# Body\n",
            callback=lambda x: f"{open_marker}{x}{close_marker}",
        )
        stripped = (
            self.front_matter_of(store.filesrc)
            .replace(open_marker, "")
            .replace(close_marker, "")
        )
        assert stripped == self.REALISTIC_FRONT_MATTER

    def test_block_scalar_is_single_translatable_unit(self) -> None:
        """A literal block scalar is one unit with its newlines intact."""
        store = self.parse(self.REALISTIC_FRONT_MATTER + "\n# Body\n")
        meta_title = store.units[0]
        assert meta_title.getdocpath() == "frontmatter.metaTitle"
        assert meta_title.source == "Discover the best deals\nin your neighborhood."

    def test_block_scalar_style_and_chomping_preserved(self) -> None:
        """Literal/folded style and the clip/strip/keep indicator survive."""
        front_matter = (
            "---\n"
            "clip: |\n"
            "  one\n"
            "  two\n"
            "strip: |-\n"
            "  trimmed\n"
            "folded: >\n"
            "  fold me\n"
            "  please\n"
            "---\n"
        )
        store = self.parse(front_matter + "\nBody\n")
        out = self.front_matter_of(store.filesrc)
        assert "clip: |\n" in out
        assert "strip: |-\n" in out
        assert "folded: >\n" in out
        # The clip indicator survives a translation that wraps the value.
        assert "  (one\n  two)\n" in out
        assert "strip: |-\n  (trimmed)\n" in out

    def test_short_folded_scalar_translation_drops_fold_positions(self) -> None:
        """Source fold offsets do not break serialization of shorter text."""
        front_matter = (
            "---\n"
            "summary: >\n"
            "  A long source sentence with enough words to establish a fold.\n"
            "  Another source line makes the recorded offset even larger.\n"
            "---\n"
        )
        translation = "进行 SAFETAG 评估可以评估工具。"
        store = self.parse(front_matter, callback=lambda text: translation)
        assert self.front_matter_of(store.filesrc) == (
            f"---\nsummary: >\n  {translation}\n---\n"
        )

    def test_changed_folded_scalar_ignores_in_range_fold_positions(self) -> None:
        """Changed text is not folded at an applicable source offset."""
        front_matter = "---\nsummary: >\n  0123456789\n  source text\n---\n"
        translation = "abcdefghij translated text"
        store = self.parse(front_matter, callback=lambda text: translation)
        assert self.front_matter_of(store.filesrc) == (
            f"---\nsummary: >\n  {translation}\n---\n"
        )

    def test_kept_block_scalar_trailing_blank_lines_preserved(self) -> None:
        """A trailing ``|+`` keep block scalar round-trips its blank lines."""
        front_matter = (
            "---\ntitle: Hello\nnotes: |+\n  first line\n  second line\n\n\n---\n"
        )
        store = self.parse(front_matter + "\nBody\n", callback=lambda x: x)
        out = self.front_matter_of(store.filesrc)
        # No spurious document-end marker leaks in, and the kept blank lines
        # survive byte-for-byte on an identity translation.
        assert "..." not in out
        assert out == front_matter

    def test_quoted_block_sequence_indentation_preserved(self) -> None:
        """Block sequence dashes keep their two-space source indentation."""
        store = self.parse(
            "---\nauthors:\n  - 'Kees'\n  - 'Jan'\n---\nBody\n", callback=lambda x: x
        )
        out = self.front_matter_of(store.filesrc)
        assert out == "---\nauthors:\n  - 'Kees'\n  - 'Jan'\n---\n"
