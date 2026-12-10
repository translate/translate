from io import BytesIO

from translate.storage import po, xliff
from translate.tools import pogrep

from ..storage.test_base import first_translatable, headerless_len


def test_real_index_normalization_expansion() -> None:
    """Map indexes when one source character expands under NFC."""
    expanding_character = "\u0344"

    assert pogrep.real_index(expanding_character, 0) == 0
    assert pogrep.real_index(expanding_character, 1) == 0
    assert pogrep.real_index(expanding_character, 2) == 1


def test_real_index_uses_binary_search(monkeypatch) -> None:
    """Mapping a normalized index should take logarithmically many scans."""
    text = "a\u0301" * 4096
    normalize = pogrep.data.normalize
    normalize_calls = 0

    def counting_normalize(value):
        nonlocal normalize_calls
        normalize_calls += 1
        return normalize(value)

    monkeypatch.setattr(pogrep.data, "normalize", counting_normalize)

    assert pogrep.real_index(text, 4096) == len(text)
    assert normalize_calls < 20


class TestPOGrep:
    @staticmethod
    def poparse(posource):
        """Helper that parses po source without requiring files."""
        dummyfile = BytesIO(posource.encode())
        return po.pofile(dummyfile)

    def pogrep(self, posource, searchstring, cmdlineoptions=None):
        """Helper that parses po source and passes it through a filter."""
        if cmdlineoptions is None:
            cmdlineoptions = []
        options, _args = pogrep.cmdlineparser().parse_args(["xxx.po", *cmdlineoptions])
        grepfilter = pogrep.GrepFilter(
            searchstring,
            options.searchparts,
            options.ignorecase,
            options.useregexp,
            options.invertmatch,
            options.keeptranslations,
            options.accelchar,
        )
        tofile = grepfilter.filterfile(self.poparse(posource))
        print(bytes(tofile))
        return bytes(tofile)

    def test_simplegrep_msgid(self) -> None:
        """Grep for a string in the source."""
        posource = '#: test.c\nmsgid "test"\nmsgstr "rest"\n'
        poresult = self.pogrep(posource, "test", ["--search=msgid"])
        assert poresult.decode("utf-8").index(posource) >= 0
        poresult = self.pogrep(posource, "rest", ["--search=msgid"])
        assert headerless_len(po.pofile(poresult).units) == 0

    def test_simplegrep_msgstr(self) -> None:
        """Grep for a string in the target."""
        posource = '#: test.c\nmsgid "test"\nmsgstr "rest"\n'
        poresult = self.pogrep(posource, "rest", ["--search=msgstr"])
        assert poresult.decode("utf-8").index(posource) >= 0
        poresult = self.pogrep(posource, "test", ["--search=msgstr"])
        assert headerless_len(po.pofile(poresult).units) == 0

    def test_simplegrep_locations(self) -> None:
        """Grep for a string in the location comments."""
        posource = '#: test.c\nmsgid "test"\nmsgstr "rest"\n'
        poresult = self.pogrep(posource, "test.c", ["--search=locations"])
        assert poresult.decode("utf-8").index(posource) >= 0
        poresult = self.pogrep(posource, "rest.c", ["--search=locations"])
        assert headerless_len(po.pofile(poresult).units) == 0

    def test_simplegrep_comments(self) -> None:
        """Grep for a string in the comments."""
        posource = '# (review) comment\n#: test.c\nmsgid "test"\nmsgstr "rest"\n'
        poresult = self.pogrep(posource, "review", ["--search=comment"])
        assert poresult.decode("utf-8").index(posource) >= 0
        poresult = self.pogrep(posource, "test", ["--search=comment"])
        assert headerless_len(po.pofile(poresult).units) == 0

    def test_simplegrep_locations_with_comment_enabled(self) -> None:
        """
        Grep for a string in "locations", while also "comment" is checked
        see https://github.com/translate/translate/issues/1036.
        """
        posource = '# (review) comment\n#: test.c\nmsgid "test"\nmsgstr "rest"\n'
        poresult = self.pogrep(
            posource, "test", ["--search=comment", "--search=locations"]
        )
        assert poresult.decode("utf-8").index(posource) >= 0
        poresult = self.pogrep(
            posource, "rest", ["--search=comment", "--search=locations"]
        )
        assert headerless_len(po.pofile(poresult).units) == 0

    def test_unicode_message_searchstring(self) -> None:
        """Check that we can grep unicode messages and use unicode search strings."""
        poascii = '# comment\n#: test.c\nmsgid "test"\nmsgstr "rest"\n'
        pounicode = '# comment\n#: test.c\nmsgid "test"\nmsgstr "rešṱ"\n'
        queryascii = "rest"
        queryunicode = "rešṱ"
        for source, search, expected in [
            (poascii, queryascii, poascii),
            (poascii, queryunicode, ""),
            (pounicode, queryascii, ""),
            (pounicode, queryunicode, pounicode),
        ]:
            print(f"Source:\n{source}\nSearch: {search}\n")
            poresult = self.pogrep(source, search).decode("utf-8")
            assert poresult.index(expected) >= 0

    def test_unicode_message_regex_searchstring(self) -> None:
        """Check that we can grep unicode messages and use unicode regex search strings."""
        poascii = '# comment\n#: test.c\nmsgid "test"\nmsgstr "rest"\n'
        pounicode = '# comment\n#: test.c\nmsgid "test"\nmsgstr "rešṱ"\n'
        queryascii = "rest"
        queryunicode = "rešṱ"
        for source, search, expected in [
            (poascii, queryascii, poascii),
            (poascii, queryunicode, ""),
            (pounicode, queryascii, ""),
            (pounicode, queryunicode, pounicode),
        ]:
            print(f"Source:\n{source}\nSearch: {search}\n")
            poresult = self.pogrep(source, search, ["--regexp"]).decode("utf-8")
            assert poresult.index(expected) >= 0

    def test_keep_translations(self) -> None:
        """Check that we can grep unicode messages and use unicode regex search strings."""
        posource = '#: schemas.in\nmsgid "test"\nmsgstr "rest"\n'
        poresult = self.pogrep(
            posource,
            "schemas.in",
            ["--invert-match", "--keep-translations", "--search=locations"],
        )
        assert poresult.decode("utf-8").index(posource) >= 0
        poresult = self.pogrep(
            posource, "schemas.in", ["--invert-match", "--search=locations"]
        )
        assert headerless_len(po.pofile(poresult).units) == 0

    @staticmethod
    def header_count(poresult):
        """Count the header units in a serialized PO file."""
        return sum(1 for unit in po.pofile(poresult).units if unit.isheader())

    def test_single_header(self) -> None:
        """A file with one header gives output with exactly one header."""
        posource = (
            'msgid ""\n'
            'msgstr ""\n'
            '"Project-Id-Version: repro2129\\n"\n'
            '"Content-Type: text/plain; charset=UTF-8\\n"\n'
            '"Content-Transfer-Encoding: 8bit\\n"\n'
            "\n"
            'msgid "apple"\n'
            'msgstr "maca"\n'
            "\n"
            'msgid "banana"\n'
            'msgstr "banana"\n'
        )
        poresult = self.pogrep(posource, "apple", ["--search=msgid"])
        assert poresult.count(b'msgid ""') == 1
        assert self.header_count(poresult) == 1
        header = po.pofile(poresult).parseheader()
        assert header["Project-Id-Version"] == "repro2129"
        assert b'msgid "apple"' in poresult
        assert b'msgid "banana"' not in poresult

    def test_single_header_invert_match(self) -> None:
        """The inverted match also outputs exactly one header."""
        posource = (
            'msgid ""\n'
            'msgstr ""\n'
            '"Project-Id-Version: repro2129\\n"\n'
            '"Content-Type: text/plain; charset=UTF-8\\n"\n'
            '"Content-Transfer-Encoding: 8bit\\n"\n'
            "\n"
            'msgid "apple"\n'
            'msgstr "maca"\n'
            "\n"
            'msgid "banana"\n'
            'msgstr "banana"\n'
        )
        poresult = self.pogrep(posource, "apple", ["--search=msgid", "--invert-match"])
        assert poresult.count(b'msgid ""') == 1
        assert self.header_count(poresult) == 1
        header = po.pofile(poresult).parseheader()
        assert header["Project-Id-Version"] == "repro2129"
        assert b'msgid "apple"' not in poresult
        assert b'msgid "banana"' in poresult

    def test_single_header_preserves_comments_and_flags(self) -> None:
        """The single output header keeps the original comments and flags."""
        posource = (
            "# Translator note about this file\n"
            "#. Extracted comment on the header\n"
            "#, fuzzy\n"
            'msgid ""\n'
            'msgstr ""\n'
            '"Project-Id-Version: repro2129\\n"\n'
            '"Content-Type: text/plain; charset=UTF-8\\n"\n'
            '"Content-Transfer-Encoding: 8bit\\n"\n'
            "\n"
            'msgid "apple"\n'
            'msgstr "maca"\n'
            "\n"
            'msgid "banana"\n'
            'msgstr "banana"\n'
        )
        poresult = self.pogrep(posource, "apple", ["--search=msgid"])
        assert poresult.count(b'msgid ""') == 1
        assert self.header_count(poresult) == 1
        assert b"# Translator note about this file" in poresult
        assert b"#. Extracted comment on the header" in poresult
        resultfile = po.pofile(poresult)
        assert resultfile.parseheader()["Project-Id-Version"] == "repro2129"
        assert resultfile.header().isfuzzy()

    def test_unicode_normalise(self) -> None:
        """Check that we normalise unicode strings before comparing."""
        source_template = '# comment\n#: test.c\nmsgid "test"\nmsgstr "t%sst"\n'
        # é, e + '
        # Ḽ, L + ^
        # Ṏ
        groups = [
            ("\u00e9", "\u0065\u0301"),
            ("\u1e3c", "\u004c\u032d"),
            ("\u1e4e", "\u004f\u0303\u0308", "\u00d5\u0308"),
        ]
        for letters in groups:
            for source_letter in letters:
                source = source_template % source_letter
                for search_letter in letters:
                    print(search_letter.encode("utf-8"))
                    poresult = self.pogrep(source, search_letter)
                    assert poresult.index(source.encode("utf-8")) >= 0


class TestXLiffGrep:
    xliff_skeleton = """<?xml version="1.0" ?>
<xliff version="1.1" xmlns="urn:oasis:names:tc:xliff:document:1.1">
  <file original="filename.po" source-language="en-US" datatype="po">
    <body>
        %s
    </body>
  </file>
</xliff>"""

    xliff_text = (
        xliff_skeleton
        % """<trans-unit>
  <source>rêd</source>
  <target>rooi</target>
</trans-unit>"""
    )

    @staticmethod
    def xliff_parse(xliff_text):
        """Helper that parses po source without requiring files."""
        dummyfile = BytesIO(xliff_text)
        return xliff.xlifffile(dummyfile)

    def xliff_grep(self, xliff_text, searchstring, cmdlineoptions=None):
        """Helper that parses xliff text and passes it through a filter."""
        if cmdlineoptions is None:
            cmdlineoptions = []
        options, _args = pogrep.cmdlineparser().parse_args(
            ["xxx.xliff", *cmdlineoptions]
        )
        grepfilter = pogrep.GrepFilter(
            searchstring,
            options.searchparts,
            options.ignorecase,
            options.useregexp,
            options.invertmatch,
            options.accelchar,
        )
        tofile = grepfilter.filterfile(self.xliff_parse(xliff_text.encode()))
        return bytes(tofile)

    def test_simplegrep(self) -> None:
        """Grep for a simple string."""
        xliff_text = self.xliff_text
        self.xliff_parse(xliff_text.encode())
        xliff_result = self.xliff_parse(self.xliff_grep(xliff_text, "rêd"))
        assert first_translatable(xliff_result).source == "rêd"
        assert first_translatable(xliff_result).target == "rooi"

        xliff_result = self.xliff_parse(
            self.xliff_grep(xliff_text, "unavailable string")
        )
        assert xliff_result.isempty()
