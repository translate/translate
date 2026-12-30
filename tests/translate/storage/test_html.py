#
# Copyright 2010 Zuza Software Foundation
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

"""Tests for the HTML classes."""

import subprocess
import sys

from pytest import mark, raises

from translate.storage import base, html


def test_html_import_preserves_stdlib_processing_instructions() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import importlib
from html.parser import HTMLParser

class Probe(HTMLParser):
    def handle_pi(self, data):
        self.pi = data

before = Probe()
before.feed("<? code > zero ?>")
importlib.import_module("translate.storage.html")
after = Probe()
after.feed("<? code > zero ?>")
assert after.pi == before.pi
""",
        ],
        check=True,
        timeout=10,
    )


def test_processing_instruction_split_across_feeds() -> None:
    store = html.htmlfile()
    store.feed("<?php if ($x > 1) { echo '<p>hidden</p>'; } ?")
    store.feed("><p>Visible</p>")
    # HTMLParser may buffer short chunks until the end of the stream.
    store.close()
    assert [unit.source for unit in store.units] == ["Visible"]
    assert (
        store.filesrc == "<?php if ($x > 1) { echo '<p>hidden</p>'; } ?><p>Visible</p>"
    )


def test_nesting_limit_allows_shallow_siblings_and_void_tags() -> None:
    store = html.htmlfile(max_nesting_depth=2)
    store.feed("<main><br><br><p>Visible</p></main>")
    store.close()
    assert [unit.source for unit in store.units] == ["Visible"]

    limited = html.htmlfile(max_nesting_depth=2)
    with raises(html.HTMLLimitError, match="nesting exceeds 2"):
        limited.feed("<main><section><br /></section></main>")


def test_default_nesting_limit() -> None:
    store = html.htmlfile()
    with raises(html.HTMLLimitError, match="nesting exceeds 256"):
        store.feed("<section>" * (html.DEFAULT_MAX_NESTING_DEPTH + 1))


def test_metadata_budget_preserves_paths_and_context() -> None:
    source = '<main id="přehled"><img alt="Ikona" /><p>Text</p></main>'
    store = html.htmlfile(max_metadata_bytes=2048)
    store.feed(source)
    store.close()
    assert store.filesrc == source
    assert [unit.getdocpath() for unit in store.units] == [
        "main[1]/img[1][alt]",
        "main[1]/p[1]",
    ]

    limited = html.htmlfile(max_metadata_bytes=150)
    with raises(html.HTMLLimitError, match="metadata exceeds"):
        limited.feed(source)


def test_metadata_budget_counts_inherited_comments() -> None:
    note = "Poznámka " * 60
    source = (
        f'<p data-translate-comment="{note}">Before'
        "<!-- translate:off -->Unchanged<!-- translate:on -->After</p>"
    )
    store = html.htmlfile(max_metadata_bytes=None)
    store.feed(source)
    store.close()
    assert [unit.source for unit in store.units] == ["Before", "After"]
    assert all(unit.getnotes() == note for unit in store.units)

    limited = html.htmlfile(max_metadata_bytes=3200)
    with raises(html.HTMLLimitError, match="metadata exceeds"):
        limited.feed(source)


@mark.parametrize("ending", ["></widget>", "/>"])
def test_metadata_budget_counts_duplicate_id_positions(ending) -> None:
    source = f'<widget id="item"></widget>\n   <widget id="item"{ending}'
    # Charge both raw IDs, both context hints, and the duplicate ancestor label.
    characters = len("item" * 2 + "None:item" + "None+item:2-4" + "item:2-4")
    budget = 4 * characters
    store = html.htmlfile(max_metadata_bytes=budget)
    store.feed(source)
    store.close()

    limited = html.htmlfile(max_metadata_bytes=budget - 1)
    with raises(html.HTMLLimitError, match="metadata exceeds"):
        limited.feed(source)


def test_empty_translation_comment_preserves_blank_note() -> None:
    store = html.htmlfile()
    store.feed(
        '<p data-translate-context="Greeting" data-translate-comment="Note">Hi</p>'
        '<p data-translate-context="Greeting" data-translate-comment="">Hi</p>'
        '<p data-translate-context="Greeting" data-translate-comment>Hi</p>'
    )
    store.close()
    assert len(store.units) == 1
    assert store.units[0].getnotes() == "Note\n"


def test_guess_encoding() -> None:
    """Read an encoding header to guess the encoding correctly."""
    h = html.htmlfile()
    assert (
        h.guess_encoding(
            b"""<META HTTP-EQUIV="CONTENT-TYPE" CONTENT="text/html; charset=UTF-8">"""
        )
        == "UTF-8"
    )
    assert (
        h.guess_encoding(
            b"""<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.0 Transitional//EN" "http://www.w3.org/TR/REC-html40/loose.dtd"><html><head><meta http-equiv="Content-Type" content="text/html; charset=ISO-8859-1"><!-- base href="http://home.online.no/~rut-aane/linux.html" --><link rel="shortcut icon" href="http://home.online.no/~rut-aane/peng16x16a.gif"><meta http-equiv="Content-Type" content="text/html; charset=iso-8859-1"><meta name="Description" content="Linux newbie stuff and a little about Watching TV under Linux"><meta name="MSSmartTagsPreventParsing" content="TRUE"><meta name="GENERATOR" content="Mozilla/4.7 [en] (X11; I; Linux 2.2.5-15 i586) [Netscape]"><title>Some Linux for beginners</title><style type="text/css">"""
        )
        == "iso-8859-1"
    )
    assert (
        h.guess_encoding(
            b'<meta content="text/html; charset=windows-1250" http-equiv="content-type">'
        )
        == "windows-1250"
    )
    assert (
        h.guess_encoding(b'<meta charset="UTF-8"><meta data-charset="windows-1252">')
        == "UTF-8"
    )


class TestHTMLParsing:
    h = html.htmlfile

    def test_mismatched_tags(self) -> None:
        with raises(base.ParseError):
            self.h.parsestring("<h3><p>Some text<p></h3>")
        # First <tr> is not closed
        with raises(base.ParseError):
            self.h.parsestring(
                "<html><head></head><body><table><tr><th>Heading One</th><th>Heading Two</th><tr><td>One</td><td>Two</td></tr></table></body></html>"
            )
        # <tr> is not closed in <thead>
        with raises(base.ParseError):
            self.h.parsestring(
                """<table summary="This is the summary"><caption>A caption</caption><thead><tr><th abbr="Head 1">Heading One</th><th>Heading Two</th></thead><tfoot><tr><td>Foot One</td><td>Foot Two</td></tr></tfoot><tbody><tr><td>One</td><td>Two</td></tr></tbody></table>"""
            )

    def test_self_closing_tags(self) -> None:
        h = html.htmlfile()
        store = h.parsestring("<h3>Some text <img><br><img></h3>")
        assert len(store.units) == 1

    def test_escaping_script_and_pre(self) -> None:
        """
        <script> and <pre> can contain < and > and these should not be
        interpreted as tags.
        """
        h = html.htmlfile()
        store = h.parsestring(
            "<p>We are here</p><script>Some </tag>like data<script></p>"
        )
        print(store.units[0].source)
        assert len(store.units) == 1


class TestHTMLExtraction:
    h = html.htmlfile

    @staticmethod
    def strip_html(str):
        h = html.htmlfile()
        store = h.parsestring(str)
        return "\n".join(u.source for u in store.units)

    def test_strip_html(self) -> None:
        assert self.strip_html("<p><a>Something</a></p>") == "Something"
        assert (
            self.strip_html("<p>You are <a>Something</a></p>")
            == "You are <a>Something</a>"
        )
        assert (
            self.strip_html("<p><b>You</b> are <a>Something</a></p>")
            == "<b>You</b> are <a>Something</a>"
        )
        assert (
            self.strip_html(
                '<p><strong><font class="headingwhite">Projects</font></strong></p>'
            )
            == "Projects"
        )
        assert (
            self.strip_html("<p><strong>Something</strong> else.</p>")
            == "<strong>Something</strong> else."
        )
        assert (
            self.strip_html("<h1><strong>Something</strong> else.</h1>")
            == "<strong>Something</strong> else."
        )
        assert (
            self.strip_html(
                '<h1 id="moral"><strong>We believe</strong> that the internet should be public, open and accessible.</h1>'
            )
            == "<strong>We believe</strong> that the internet should be public, open and accessible."
        )
        assert (
            self.strip_html(
                '<h3><a href="https://www.firefox.com/" class="producttitle"><img src="../images/product-firefox-50.png" width="50" height="50" alt="" class="featured" style="display: block; margin-bottom: 30px;" /><strong>Firefox for Desktop</strong></a></h3>'
            )
            == "Firefox for Desktop"
        )

    def test_extraction_tag_figcaption(self) -> None:
        """Check that we can extract figcaption."""
        h = html.htmlfile()
        # Example form https://www.w3schools.com/tags/tag_figcaption.asp
        store = h.parsestring(
            """
               <figure>
                   <img src="img_pulpit.jpg" alt="The Pulpit Rock" width="304" height="228">
                   <figcaption>Fig1. - A view of the pulpit rock in Norway.</figcaption>
               </figure>"""
        )
        print(store.units[0].source)
        assert len(store.units) == 2
        assert store.units[0].source == "The Pulpit Rock"
        assert store.units[1].source == "Fig1. - A view of the pulpit rock in Norway."

    def test_extraction_tag_caption_td_th(self) -> None:
        """Check that we can extract table related translatable: th, td and caption."""
        h = html.htmlfile()
        # Example form https://www.w3schools.com/tags/tag_caption.asp
        store = h.parsestring(
            """
            <table>
                <caption>Monthly savings</caption>
                <tr>
                    <th>Month</th>
                    <th>Savings</th>
                </tr>
                <tr>
                    <td>January</td>
                    <td>$100</td>
                </tr>
            </table>"""
        )
        print(store.units[0].source)
        assert len(store.units) == 5
        assert store.units[0].source == "Monthly savings"
        assert store.units[1].source == "Month"
        assert store.units[2].source == "Savings"
        assert store.units[3].source == "January"
        assert store.units[4].source == "$100"

    def test_extraction_attr_alt(self) -> None:
        """Check that we can extract title attribute."""
        h = html.htmlfile()
        # Example from https://www.netmechanic.com/news/vol6/html_no1.htm
        store = h.parsestring(
            """
            <img src="cafeteria.jpg" height="200" width="200" alt="UAHC campers enjoy a meal in the camp cafeteria">
        """
        )
        assert len(store.units) == 1
        assert (
            store.units[0].source == "UAHC campers enjoy a meal in the camp cafeteria"
        )

    def test_extraction_attr_title(self) -> None:
        """Check that we can extract title attribute."""
        h = html.htmlfile()

        # Example form https://www.w3schools.com/tags/att_global_title.asp
        store = h.parsestring(
            """
            <p><abbr title="World Health Organization">WHO</abbr> was founded in 1948.</p>
            <p title="Free Web tutorials">W3Schools.com</p>"""
        )
        print(store.units[0].source)
        assert len(store.units) == 3
        assert (
            store.units[0].source
            == '<abbr title="World Health Organization">WHO</abbr> was founded in 1948.'
        )
        assert store.units[1].source == "Free Web tutorials"
        assert store.units[2].source == "W3Schools.com"

        # Example from https://www.netmechanic.com/news/vol6/html_no1.htm
        store = h.parsestring(
            """
            <table width="100" border="2" title="Henry Jacobs Camp summer 2003 schedule">
        """
        )
        assert len(store.units) == 1
        assert store.units[0].source == "Henry Jacobs Camp summer 2003 schedule"

        store = h.parsestring(
            """
           <div><a href="page1.html" title="HS Jacobs - a UAHC camp in Utica, MS">Henry S. Jacobs Camp</a></div>
        """
        )
        assert len(store.units) == 2
        assert store.units[0].source == "HS Jacobs - a UAHC camp in Utica, MS"
        assert store.units[1].source == "Henry S. Jacobs Camp"

        store = h.parsestring(
            """
            <form name="application" title="Henry Jacobs camper application" method="  " action="  ">
        """
        )
        assert len(store.units) == 1
        assert store.units[0].source == "Henry Jacobs camper application"

    def test_extraction_pre(self) -> None:
        """Check that we can preserve lines in the <pre> tag."""
        h = html.htmlfile()
        store = h.parsestring(
            """
<pre>
this is
a multiline
pre tag
</pre>
        """
        )
        assert len(store.units) == 1
        assert store.units[0].source == "this is\na multiline\npre tag"

    def test_extraction_pre_code(self) -> None:
        """Check that we can preserve lines in the <pre> tag."""
        h = html.htmlfile()
        store = h.parsestring(
            """
<pre><code>
this is
a multiline
pre tag
</code></pre>
        """
        )
        assert len(store.units) == 1
        assert store.units[0].source == "this is\na multiline\npre tag"

    def test_extraction_button(self) -> None:
        """Check that we can extract text from button elements."""
        h = html.htmlfile()

        # Simple button text
        store = h.parsestring(
            "<button>Zustimmen und weiter</button>"
        )  # codespell:ignore
        assert len(store.units) == 1
        assert store.units[0].source == "Zustimmen und weiter"  # codespell:ignore

        # Button with nested elements
        store = h.parsestring("<button><span>Click</span> here</button>")
        assert len(store.units) == 1
        assert store.units[0].source == "<span>Click</span> here"

        # Button with attributes
        store = h.parsestring('<button type="submit" class="btn">Submit</button>')
        assert len(store.units) == 1
        assert store.units[0].source == "Submit"

        # Multiple buttons
        store = h.parsestring(
            """
            <button>Accept</button>
            <button>Decline</button>
            """
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Accept"
        assert store.units[1].source == "Decline"

        # Button within other elements
        store = h.parsestring(
            """
            <div>
                <button>Save</button>
            </div>
            """
        )
        assert len(store.units) == 1
        assert store.units[0].source == "Save"

        # Button with title attribute (should extract both)
        store = h.parsestring('<button title="Click to submit">Submit</button>')
        assert len(store.units) == 2
        assert store.units[0].source == "Click to submit"
        assert store.units[1].source == "Submit"

    def test_extraction_lang_attribute(self) -> None:
        """Check that we extract lang attribute only from html tag."""
        h = html.htmlfile()
        store = h.parsestring(
            """<!DOCTYPE html>
<html lang="en">
<head>
    <title>Test</title>
</head>
<body>
    <p lang="en">A paragraph with lang attribute</p>
    <div lang="fr">A div with lang attribute</div>
</body>
</html>"""
        )
        # Should extract "en" from html tag, but not from p or div
        sources = [unit.source for unit in store.units]
        assert "en" in sources  # from html tag
        assert "Test" in sources
        # lang attributes in p and div should not be extracted
        lang_units = [unit for unit in store.units if unit.source == "en"]
        assert len(lang_units) == 1  # Only one "en" unit from html tag
        # Check location to confirm it's from html tag
        assert "html[lang]" in lang_units[0].getlocations()[0]

    def test_dir_attribute_not_extracted(self) -> None:
        """Check that dir attribute is not extracted (it's automatically inferred from lang)."""
        h = html.htmlfile()
        store = h.parsestring(
            """<!DOCTYPE html>
<html lang="en" dir="ltr">
<head>
    <title>Test</title>
</head>
<body>
    <p dir="ltr">A paragraph with dir attribute</p>
    <div dir="rtl">A div with dir attribute</div>
</body>
</html>"""
        )
        # dir attribute should NOT be extracted from any tag
        sources = [unit.source for unit in store.units]
        assert "ltr" not in sources
        assert "rtl" not in sources
        # lang, title, and content should be extracted (but not dir)
        assert "en" in sources  # lang from html tag
        assert "Test" in sources  # title
        assert "A paragraph with dir attribute" in sources  # p content
        assert "A div with dir attribute" in sources  # div content
        assert len(store.units) == 4  # lang, title, p, div - but NOT dir

    def test_data_translate_ignore_attribute(self) -> None:
        """Check that elements with data-translate-ignore are not extracted."""
        h = html.htmlfile()

        # Simple case: single ignored paragraph
        store = h.parsestring(
            "<p>Translate this</p><p data-translate-ignore>Do not translate</p><p>Translate this too</p>"
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Translate this"
        assert store.units[1].source == "Translate this too"

        # Nested elements within ignored section should also be ignored
        store = h.parsestring(
            "<div>Translate this</div><div data-translate-ignore><p>Do not translate</p><span>Also ignore</span></div><div>Translate this too</div>"
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Translate this"
        assert store.units[1].source == "Translate this too"

        # Attributes in ignored elements should not be extracted
        store = h.parsestring(
            '<p title="Extract this">Translate</p><p data-translate-ignore title="Do not extract">Do not translate</p>'
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Extract this"
        assert store.units[1].source == "Translate"

        # Self-closing tags with data-translate-ignore should not have attributes extracted
        store = h.parsestring(
            '<img alt="Extract this" /><img alt="Do not extract" data-translate-ignore /><p>Translate</p>'
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Extract this"
        assert store.units[1].source == "Translate"

        # Ignored content nested in parent translatable element should not be duplicated
        # This is the bug from https://github.com/WeblateOrg/weblate/issues/17867
        store = h.parsestring(
            """<div>
  <p>Welcome</p>
  <ul class="lang-menu" data-translate-ignore>
    <li><a href="/ar" lang="ar">العربية</a></li>
    <li><a href="/ca" lang="ca">Català</a></li>
  </ul>
  <p>Choose your language</p>
</div>"""
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Welcome"
        assert store.units[1].source == "Choose your language"
        # Ensure the ignored content is NOT in any unit
        for unit in store.units:
            assert "العربية" not in unit.source
            assert "Català" not in unit.source
            assert "<li>" not in unit.source

    def test_translate_comment_directives(self) -> None:
        """Check that translate:off and translate:on comments work."""
        h = html.htmlfile()

        # Basic case with comments
        store = h.parsestring(
            "<p>Translate this</p><!-- translate:off --><p>Do not translate</p><!-- translate:on --><p>Translate this too</p>"
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Translate this"
        assert store.units[1].source == "Translate this too"

        # Multiple elements between translate:off and translate:on
        store = h.parsestring(
            "<div>Translate</div><!-- translate:off --><p>Skip 1</p><p>Skip 2</p><div>Skip 3</div><!-- translate:on --><p>Translate again</p>"
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Translate"
        assert store.units[1].source == "Translate again"

        # translate:off without translate:on should ignore rest of document
        store = h.parsestring(
            "<p>Translate this</p><!-- translate:off --><p>Do not translate 1</p><p>Do not translate 2</p>"
        )
        assert len(store.units) == 1
        assert store.units[0].source == "Translate this"

        # Ignored content nested in parent translatable element should not be duplicated
        # Same test as above but with comment directives instead of attribute
        store = h.parsestring(
            """<div>
  <p>Welcome</p>
  <!-- translate:off -->
  <ul class="lang-menu">
    <li><a href="/ar" lang="ar">العربية</a></li>
    <li><a href="/ca" lang="ca">Català</a></li>
  </ul>
  <!-- translate:on -->
  <p>Choose your language</p>
</div>"""
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Welcome"
        assert store.units[1].source == "Choose your language"
        # Ensure the ignored content is NOT in any unit
        for unit in store.units:
            assert "العربية" not in unit.source
            assert "Català" not in unit.source
            assert "<li>" not in unit.source

    def test_extraction_meta_social_media_tags(self) -> None:
        """Check that we can extract common social media meta tags."""
        h = html.htmlfile()

        # Test Open Graph tags (use 'property' attribute)
        store = h.parsestring(
            """<html><head>
            <meta property="og:title" content="My Page Title">
            <meta property="og:description" content="A description of my page">
            <meta property="og:site_name" content="My Website">
            </head><body></body></html>"""
        )
        assert len(store.units) == 3
        assert store.units[0].source == "My Page Title"
        assert store.units[1].source == "A description of my page"
        assert store.units[2].source == "My Website"

        # Test Twitter Card tags (use 'name' attribute)
        store = h.parsestring(
            """<html><head>
            <meta name="twitter:title" content="My Tweet Title">
            <meta name="twitter:description" content="A tweet description">
            </head><body></body></html>"""
        )
        assert len(store.units) == 2
        assert store.units[0].source == "My Tweet Title"
        assert store.units[1].source == "A tweet description"

        # Test standard meta tags still work
        store = h.parsestring(
            """<html><head>
            <meta name="description" content="Standard description">
            <meta name="keywords" content="keyword1, keyword2">
            </head><body></body></html>"""
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Standard description"
        assert store.units[1].source == "keyword1, keyword2"

    def test_extraction_meta_non_translatable_tags(self) -> None:
        """Check that non-translatable meta tags are not extracted."""
        h = html.htmlfile()

        # These should NOT be extracted as they contain URLs, image paths, etc.
        store = h.parsestring(
            """<html><head>
            <meta property="og:image" content="https://example.com/image.jpg">
            <meta property="og:url" content="https://example.com/page">
            <meta property="og:type" content="website">
            <meta name="twitter:card" content="summary_large_image">
            <meta name="twitter:image" content="https://example.com/twitter-image.jpg">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <meta charset="UTF-8">
            <meta http-equiv="X-UA-Compatible" content="IE=edge">
            </head><body></body></html>"""
        )
        # Should have 0 units since none of these should be translatable
        assert len(store.units) == 0

    def test_extraction_meta_mixed_translatable_and_non_translatable(self) -> None:
        """Check that translatable and non-translatable meta tags are handled correctly when mixed."""
        h = html.htmlfile()

        store = h.parsestring(
            """<html><head>
            <meta property="og:title" content="My Page Title">
            <meta property="og:image" content="https://example.com/image.jpg">
            <meta property="og:description" content="Page description">
            <meta property="og:url" content="https://example.com/">
            <meta name="twitter:card" content="summary">
            <meta name="twitter:title" content="Twitter Title">
            </head><body></body></html>"""
        )
        # Should extract only og:title, og:description, and twitter:title
        assert len(store.units) == 3
        assert store.units[0].source == "My Page Title"
        assert store.units[1].source == "Page description"
        assert store.units[2].source == "Twitter Title"

    def test_extraction_meta_additional_og_twitter_tags(self) -> None:
        """Check that additional Open Graph and Twitter meta tags can be extracted."""
        h = html.htmlfile()

        # Test og:image:alt and twitter:image:alt
        store = h.parsestring(
            """<html><head>
            <meta property="og:image:alt" content="Description of the image">
            <meta name="twitter:image:alt" content="Twitter image description">
            </head><body></body></html>"""
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Description of the image"
        assert store.units[1].source == "Twitter image description"

        # Test video tags
        store = h.parsestring(
            """<html><head>
            <meta property="video:actor:role" content="Lead Actor">
            <meta property="video:tag" content="action, thriller">
            </head><body></body></html>"""
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Lead Actor"
        assert store.units[1].source == "action, thriller"

        # Test article tags
        store = h.parsestring(
            """<html><head>
            <meta property="article:section" content="Technology">
            <meta property="article:tag" content="programming, python">
            </head><body></body></html>"""
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Technology"
        assert store.units[1].source == "programming, python"

        # Test payment:description
        store = h.parsestring(
            """<html><head>
            <meta property="payment:description" content="Premium subscription">
            </head><body></body></html>"""
        )
        assert len(store.units) == 1
        assert store.units[0].source == "Premium subscription"

    def test_data_translate_comment_attribute(self) -> None:
        """Check that data-translate-comment attribute is extracted as a note."""
        h = html.htmlfile()

        # Single element with data-translate-comment
        store = h.parsestring(
            '<h1 data-translate-comment="This is the first text">Hello world!</h1>'
        )
        assert len(store.units) == 1
        assert store.units[0].source == "Hello world!"
        notes = store.units[0].getnotes(origin="source code")
        assert notes == "This is the first text"

        # Multiple elements with data-translate-comment
        store = h.parsestring(
            '<h1 data-translate-comment="Header comment">Header</h1><p data-translate-comment="Paragraph comment">Paragraph text</p>'
        )
        assert len(store.units) == 2
        assert store.units[0].source == "Header"
        notes = store.units[0].getnotes(origin="source code")
        assert notes == "Header comment"
        assert store.units[1].source == "Paragraph text"
        notes = store.units[1].getnotes(origin="source code")
        assert notes == "Paragraph comment"

        # Element with both HTML comment and data-translate-comment (comment inside unit)
        store = h.parsestring(
            '<h1 data-translate-comment="Attribute comment"><!-- HTML comment -->Title</h1>'
        )
        assert len(store.units) == 1
        assert store.units[0].source == "Title"
        notes = store.units[0].getnotes(origin="source code")
        # Both comments should be present
        assert " HTML comment " in notes
        assert "Attribute comment" in notes

        # Element with data-translate-comment and inline markup
        store = h.parsestring(
            '<p data-translate-comment="This is important"><strong>Bold</strong> text here</p>'
        )
        assert len(store.units) == 1
        assert store.units[0].source == "<strong>Bold</strong> text here"
        notes = store.units[0].getnotes(origin="source code")
        assert notes == "This is important"

    def test_inherited_translate_comment_is_not_duplicated(self) -> None:
        """A reused resumed unit should retain one copy of an inherited note."""
        store = html.htmlfile().parsestring(
            '<p data-translate-context="shared" data-translate-comment="note">'
            "Same<i data-translate-ignore>skip</i>Same</p>"
        )

        assert len(store.units) == 1
        assert store.units[0].source == "Same"
        assert store.units[0].getcontext() == "shared"
        assert store.units[0].getnotes(origin="source code") == "note"


class TestHTMLDocpath:
    h = html.htmlfile

    def test_basic_structure(self) -> None:
        """Test docpath for basic HTML structure."""
        store = self.h.parsestring(
            "<html><body><h1>Title</h1><p>First</p><p>Second</p></body></html>"
        )
        docpaths = [u.getdocpath() for u in store.units]
        assert docpaths == [
            "html[1]/body[1]/h1[1]",
            "html[1]/body[1]/p[1]",
            "html[1]/body[1]/p[2]",
        ]

    def test_nested_structure(self) -> None:
        """Test docpath with nested sections."""
        store = self.h.parsestring(
            "<html><body>"
            "<h1>Chapter</h1><p>Intro</p>"
            "<div><p>Nested</p></div>"
            "</body></html>"
        )
        docpaths = [u.getdocpath() for u in store.units]
        assert docpaths == [
            "html[1]/body[1]/h1[1]",
            "html[1]/body[1]/p[1]",
            "html[1]/body[1]/div[1]/p[1]",
        ]

    def test_multiple_headings(self) -> None:
        """Test docpath with multiple heading levels."""
        store = self.h.parsestring(
            "<html><body>"
            "<h1>Title</h1>"
            "<h2>Sub1</h2>"
            "<p>Content1</p>"
            "<h2>Sub2</h2>"
            "<p>Content2</p>"
            "</body></html>"
        )
        docpaths = [u.getdocpath() for u in store.units]
        assert docpaths == [
            "html[1]/body[1]/h1[1]",
            "html[1]/body[1]/h2[1]",
            "html[1]/body[1]/p[1]",
            "html[1]/body[1]/h2[2]",
            "html[1]/body[1]/p[2]",
        ]

    def test_list_items(self) -> None:
        """Test docpath for list items."""
        store = self.h.parsestring(
            "<html><body><ul><li>One</li><li>Two</li></ul></body></html>"
        )
        docpaths = [u.getdocpath() for u in store.units]
        assert docpaths == [
            "html[1]/body[1]/ul[1]/li[1]",
            "html[1]/body[1]/ul[1]/li[2]",
        ]

    def test_docpath_stable_across_content_changes(self) -> None:
        """Test that docpath is the same for structurally equivalent documents."""
        store1 = self.h.parsestring("<html><body><h1>Short</h1><p>A</p></body></html>")
        store2 = self.h.parsestring(
            "<html><body><h1>A much longer title here</h1>"
            "<p>A much longer paragraph with more content</p></body></html>"
        )
        assert [u.getdocpath() for u in store1.units] == [
            u.getdocpath() for u in store2.units
        ]
