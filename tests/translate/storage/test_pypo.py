from copy import copy
from io import BytesIO
from typing import SupportsIndex

from pytest import mark, raises

from translate.__version__ import sver
from translate.misc.multistring import multistring
from translate.storage import poparser, pypo

from . import test_po


class TestHelpers:
    def test_unescape(self) -> None:
        assert pypo.unescape(r"koei") == "koei"
        assert pypo.unescape(r"koei\n") == "koei\n"
        assert pypo.unescape(r"koei\\") == "koei\\"
        assert pypo.unescape(r"koei\"") == 'koei"'
        assert pypo.unescape(r"koei\r") == "koei\r"

        assert pypo.unescape(r"\nkoei\n") == "\nkoei\n"
        assert pypo.unescape(r"\\koei\\") == "\\koei\\"
        assert pypo.unescape(r"\"koei\"") == '"koei"'
        assert pypo.unescape(r"\rkoei\r") == "\rkoei\r"

        assert pypo.unescape(r"\n\nkoei\n") == "\n\nkoei\n"
        assert pypo.unescape(r"\\\nkoei\\\n") == "\\\nkoei\\\n"
        assert pypo.unescape(r"\"\\koei\"\\") == '"\\koei"\\'
        assert pypo.unescape(r"\\\rkoei\r\\") == "\\\rkoei\r\\"

    def test_unescape_control_characters(self) -> None:
        r"""GNU gettext reads \a, \b, \f and \v as control characters."""
        assert pypo.unescape(r"a\ab\bc\fd\ve") == "a\ab\bc\fd\ve"
        assert pypo.unescape(r"\\a\\b\\f\\v") == r"\a\b\f\v"

    def test_unescape_octal_and_hex(self) -> None:
        r"""GNU gettext reads \ooo (up to 3 digits) and \xhh escapes."""
        assert pypo.unescape(r"\033[1mBold\033[0m") == "\x1b[1mBold\x1b[0m"
        assert pypo.unescape(r"\x1b[1m\x41\x4a") == "\x1b[1mAJ"
        assert pypo.unescape(r"\101\60x\1x\1234") == "A0x\x01xS4"
        assert pypo.unescape(r"\x0041\x7F\x141") == "A\x7fA"
        assert pypo.unescape(r"\\033\\x41") == r"\033\x41"

    def test_quoteforpo_control_characters(self) -> None:
        """Control characters are written as escapes, like msgcat does."""
        assert pypo.quoteforpo("a\ab\bc\fd\ve") == [r'"a\ab\bc\fd\ve"']

    def test_quoteforpo(self) -> None:
        """Special escaping routine to manage newlines and linewrap in PO."""
        # Simple case
        assert pypo.quoteforpo("Some test") == ['"Some test"']
        # Newline handling
        assert pypo.quoteforpo("One\nTwo\n") == ['""', '"One\\n"', '"Two\\n"']
        # First line wrapping
        assert pypo.quoteforpo(
            "A very long sentence. A very long sentence. A very long sentence. A ver"
        ) == [
            '"A very long sentence. A very long sentence. A very long sentence. A ver"'
        ]
        assert pypo.quoteforpo(
            "A very long sentence. A very long sentence. A very long sentence. A very"
        ) == [
            '""',
            '"A very long sentence. A very long sentence. A very long sentence. A very"',
        ]
        # Long line with a newline
        assert pypo.quoteforpo(
            "A very long sentence. A very long sentence. A very long sentence. A very lon\n"
        ) == [
            '""',
            '"A very long sentence. A very long sentence. A very long sentence. A very "',
            '"lon\\n"',
        ]
        assert pypo.quoteforpo(
            "A very long sentence. A very long sentence. A very long sentence. A very 123\n"
        ) == [
            '""',
            '"A very long sentence. A very long sentence. A very long sentence. A very "',
            '"123\\n"',
        ]
        # Special 77 char failure.
        assert pypo.quoteforpo(
            "Ukuba uyayiqonda into eyenzekayo, \nungaxelela i-&brandShortName; ukuba iqalise ukuthemba ufaniso lwale sayithi. \n<b>Nokuba uyayithemba isayithi, le mposiso isenokuthetha ukuba   kukho umntu \nobhucabhuca ukudibanisa kwakho.</b>"
        ) == [
            '""',
            '"Ukuba uyayiqonda into eyenzekayo, \\n"',
            '"ungaxelela i-&brandShortName; ukuba iqalise ukuthemba ufaniso lwale sayithi. "',
            '"\\n"',
            '"<b>Nokuba uyayithemba isayithi, le mposiso isenokuthetha ukuba   kukho umntu "',
            '"\\n"',
            '"obhucabhuca ukudibanisa kwakho.</b>"',
        ]

    def test_quoteforpo_escaped_quotes(self) -> None:
        r"""
        Ensure that we don't break \" in two when wrapping.

        See :issue:`3140`
        """
        assert pypo.quoteforpo(
            """You can get a copy of an recovery key by going to "My Recovery Key" under "Manage Account"."""
        ) == [
            '""',
            '"You can get a copy of an recovery key by going to \\"My Recovery Key\\" under "',
            '"\\"Manage Account\\"."',
        ]


class TestPYPOUnit(test_po.TestPOUnit):
    UnitClass = pypo.pounit

    def test_merge_comments_does_not_scan_existing_comments(self) -> None:
        """Comment merging should index existing comments once."""

        class CountingList(list):
            contains_calls = 0

            def __contains__(self, item: object) -> bool:
                type(self).contains_calls += 1
                return super().__contains__(item)

        unit = self.UnitClass("message")
        unit.othercomments = CountingList(["#\n", "# existing\n"])
        other = self.UnitClass("message")
        other.othercomments = ["#\n", "# existing\n", "# new\n", "# new\n"]

        unit.merge(other)

        assert CountingList.contains_calls == 0
        assert unit.othercomments == ["#\n", "# existing\n", "#\n", "# new\n"]

    def test_merge_source_references_does_not_scan_existing_references(self) -> None:
        """Source reference merging should use indexed membership."""

        class CountingReference(str):
            comparisons = 0

            def __eq__(self, other: object) -> bool:
                type(self).comparisons += 1
                return super().__eq__(other)

            __hash__ = str.__hash__

        class ReferenceComment(str):
            def split(
                self, sep: str | None = None, maxsplit: SupportsIndex = -1
            ) -> list[str]:
                parts = super().split(sep, maxsplit)
                return [parts[0], *(CountingReference(part) for part in parts[1:])]

        unit = self.UnitClass("message")
        unit.sourcecomments = [ReferenceComment("#: old1 old2\n")]
        other = self.UnitClass("message")
        other.sourcecomments = [ReferenceComment("#: new1 new2\n")]

        unit.merge(other)

        assert CountingReference.comparisons == 0
        assert unit.getlocations() == ["old1", "old2", "new1", "new2"]

    def test_merge_source_references_preserves_order_and_duplicates(self) -> None:
        """Reference indexing should retain the existing merge semantics."""
        unit = self.UnitClass("message")
        unit.sourcecomments = ["#: existing first\n"]
        other = self.UnitClass("message")
        other.sourcecomments = ["#: existing new new\n"]

        unit.merge(other)

        assert unit.getlocations() == ["existing", "first", "new", "new"]

    def test_plural_empty_target_list(self) -> None:
        """Tests that a plural unit without any target form has a msgstr."""
        unit = self.UnitClass()
        unit.source = ["Cow", "Cows"]
        unit.target = []
        assert str(unit).splitlines() == [
            'msgid "Cow"',
            'msgid_plural "Cows"',
            'msgstr[0] ""',
        ]

    def test_makeobsolete_untranslated_plural(self) -> None:
        """Tests that a plural unit without a target can be made obsolete."""
        unit = self.UnitClass()
        unit.source = ["Cow", "Cows"]
        unit.makeobsolete()
        assert str(unit).splitlines() == [
            '#~ msgid "Cow"',
            '#~ msgid_plural "Cows"',
            '#~ msgstr[0] ""',
        ]

    def test_plurals(self) -> None:
        """Tests that plurals are handled correctly."""
        unit = self.UnitClass("Cow")
        unit.msgid_plural = ['"Cows"']
        assert isinstance(unit.source, multistring)
        assert unit.source.strings == ["Cow", "Cows"]
        assert unit.source == "Cow"

        unit.target = ["Koei", "Koeie"]
        assert isinstance(unit.target, multistring)
        assert unit.target.strings == ["Koei", "Koeie"]
        assert unit.target == "Koei"

        unit.target = {0: "Koei", 3: "Koeie"}
        assert isinstance(unit.target, multistring)
        assert unit.target.strings == ["Koei", "Koeie"]
        assert unit.target == "Koei"

        unit.target = ["Sk\u00ear", "Sk\u00eare"]
        assert isinstance(unit.target, multistring)
        assert unit.target.strings == ["Sk\u00ear", "Sk\u00eare"]
        assert unit.target.strings == ["Sk\u00ear", "Sk\u00eare"]
        assert unit.target == "Sk\u00ear"

    def test_plural_reduction(self) -> None:
        """Checks that reducing the number of plurals supplied works."""
        unit = self.UnitClass("Tree")
        unit.msgid_plural = ['"Trees"']
        assert isinstance(unit.source, multistring)
        assert unit.source.strings == ["Tree", "Trees"]
        unit.target = multistring(["Boom", "Bome", "Baie Bome"])
        assert isinstance(unit.source, multistring)
        assert unit.target.strings == ["Boom", "Bome", "Baie Bome"]
        unit.target = multistring(["Boom", "Bome"])
        assert unit.target.strings == ["Boom", "Bome"]
        unit.target = "Boom"
        # FIXME: currently assigning the target to the same as the first string won't change anything
        # we need to verify that this is the desired behaviour...
        assert unit.target.strings == ["Boom"]
        unit.target = "Een Boom"
        assert unit.target.strings == ["Een Boom"]

    def test_notes(self) -> None:
        """Tests that the generic notes API works."""
        unit = self.UnitClass("File")
        unit.addnote("Which meaning of file?")
        assert str(unit) == '# Which meaning of file?\nmsgid "File"\nmsgstr ""\n'
        unit.addnote("Verb", origin="programmer")
        assert (
            str(unit) == '# Which meaning of file?\n#. Verb\nmsgid "File"\nmsgstr ""\n'
        )
        unit.addnote("Thank you", origin="translator")
        assert (
            str(unit)
            == '# Which meaning of file?\n# Thank you\n#. Verb\nmsgid "File"\nmsgstr ""\n'
        )

        assert unit.getnotes("developer") == "Verb"
        assert unit.getnotes("translator") == "Which meaning of file?\nThank you"
        assert unit.getnotes() == "Which meaning of file?\nThank you\nVerb"
        with raises(ValueError):
            unit.getnotes("devteam")

    def test_notes_withcomments(self) -> None:
        """Tests that when we add notes that look like comments that we treat them properly."""
        unit = self.UnitClass("File")
        unit.addnote("# Double commented comment")
        assert str(unit) == '# # Double commented comment\nmsgid "File"\nmsgstr ""\n'
        assert unit.getnotes() == "# Double commented comment"

    def test_notes_with_blank_lines(self) -> None:
        """Tests that blank comment lines (just #) are preserved."""
        unit = self.UnitClass("File")
        # Add a note with blank lines in it
        unit.addnote("Line 1\n\nLine 3", origin="translator")
        # The serialized output should have # on blank lines
        expected = '# Line 1\n#\n# Line 3\nmsgid "File"\nmsgstr ""\n'
        assert str(unit) == expected
        # Getting notes back should preserve the blank lines
        assert unit.getnotes("translator") == "Line 1\n\nLine 3"

        # Test parsing a file with blank comment lines
        po_content = (
            b"# Translation file\n"
            b"#\n"
            b"# This is a comment\n"
            b"#\n"
            b"# Another comment\n"
            b'msgid ""\n'
            b'msgstr ""\n'
        )
        store = pypo.pofile()
        store.parse(BytesIO(po_content))
        header = store.units[0]

        # Verify blank lines are parsed correctly into header.othercomments
        # Expected: ['# Translation file\n', '#\n', '# This is a comment\n', '#\n', '# Another comment\n']
        assert len(header.othercomments) == 5
        assert header.othercomments[1] == "#\n", "Second line should be a blank comment"
        assert header.othercomments[3] == "#\n", "Fourth line should be a blank comment"

        # Verify notes preserve blank lines
        notes = header.getnotes("translator")
        assert notes == "Translation file\n\nThis is a comment\n\nAnother comment"

        # Verify re-serialization preserves blank comment lines
        output = BytesIO()
        store.serialize(output)
        result = output.getvalue()
        assert b"#\n" in result
        assert result.count(b"#\n") == 2

    def test_wrap_firstlines(self) -> None:
        """
        Tests that we wrap the first line correctly a first line if longer then 71 chars
        as at 71 chars we should align the text on the left and preceded with with a msgid "".
        """
        # longest before we wrap text
        str_max = (
            "123456789 123456789 123456789 123456789 123456789 123456789 123456789 1"
        )
        unit = self.UnitClass(str_max)
        expected = f'msgid "{str_max}"\nmsgstr ""\n'
        assert str(unit) == expected
        # at this length we wrap
        str_wrap = f"{str_max}2"
        unit = self.UnitClass(str_wrap)
        expected = f'msgid ""\n"{str_wrap}"\nmsgstr ""\n'
        assert str(unit) == expected

    def test_wrap_on_newlines(self) -> None:
        r"""Test that we wrap newlines on a real \n."""
        string = "123456789\n" * 3
        postring = ('"123456789\\n"\n' * 3)[:-1]
        unit = self.UnitClass(string)
        expected = f'msgid ""\n{postring}\nmsgstr ""\n'
        assert str(unit) == expected

        # Now check for long newlines segments
        longstring = f"{'123456789 ' * 10}\n" * 3
        expected = r"""msgid ""
"123456789 123456789 123456789 123456789 123456789 123456789 123456789 "
"123456789 123456789 123456789 \n"
"123456789 123456789 123456789 123456789 123456789 123456789 123456789 "
"123456789 123456789 123456789 \n"
"123456789 123456789 123456789 123456789 123456789 123456789 123456789 "
"123456789 123456789 123456789 \n"
msgstr ""
"""
        unit = self.UnitClass(longstring)
        assert str(unit) == expected

    def test_wrap_on_max_line_length(self) -> None:
        """Test that we wrap all lines on the maximum line length."""
        string = "1 3 5 7 N " * 11
        expected = 'msgid ""\n{}\nmsgstr ""\n'.format(
            '"1 3 5 7 N 1 3 5 7 N 1 3 5 7 N 1 3 5 7 N 1 3 5 7 N 1 3 5 7 N 1 3 5 7 N 1 3 5 "\n"7 N 1 3 5 7 N 1 3 5 7 N 1 3 5 7 N "'
        )
        unit = self.UnitClass(string)
        assert str(unit) == expected

    def test_wrap_on_slash(self) -> None:
        """Test that we wrap on /."""
        string = "1/3/5/7/N/" * 11
        expected = """msgid ""
"1/3/5/7/N/1/3/5/7/N/1/3/5/7/N/1/3/5/7/N/1/3/5/7/N/1/3/5/7/N/1/3/5/7/N/1/3/5/"
"7/N/1/3/5/7/N/1/3/5/7/N/1/3/5/7/N/"
msgstr ""
"""
        unit = self.UnitClass(string)
        assert str(unit) == expected

    def test_spacing_max_line(self) -> None:
        """Test that the spacing of text is done the same as msgcat."""
        idstring = "Creates a new document using an existing template iiiiiiiiiiiiiiiiiiiiiii or "
        idstring += "opens a sample document."
        expected = """msgid ""
"Creates a new document using an existing template iiiiiiiiiiiiiiiiiiiiiii or "
"opens a sample document."
msgstr ""
"""
        unit = self.UnitClass(idstring)
        assert str(unit) == expected


class TestPYPOFile(test_po.TestPOFile):
    StoreClass = pypo.pofile
    LARGE_PO_ENTRY_COUNT = 10_000
    LARGE_PO_HEADER = (
        b'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
    )

    def _parse_large_po(self, entries) -> pypo.pofile:
        pofile = self.poparse(self.LARGE_PO_HEADER + b"".join(entries))
        assert len(pofile.units) == self.LARGE_PO_ENTRY_COUNT + 1
        assert pofile.units[0].isheader()
        return pofile

    def test_control_character_escapes(self) -> None:
        r"""\a, \b, \f and \v are parsed and written back like GNU gettext."""
        posource = 'msgid "a\\ab\\bc\\fd\\ve"\nmsgstr ""\n'
        pofile = self.poparse(posource)
        unit = pofile.units[0]
        assert unit.source == "a\ab\bc\fd\ve"
        unit.target = "x\ay\bz\fw\vv"
        assert bytes(pofile).decode("utf-8") == (
            'msgid "a\\ab\\bc\\fd\\ve"\nmsgstr "x\\ay\\bz\\fw\\vv"\n'
        )
        assert self.poparse(bytes(pofile)).units[0].target == "x\ay\bz\fw\vv"

    def test_octal_and_hex_escapes(self) -> None:
        r"""Octal and hex escapes are read like GNU gettext reads them."""
        posource = b'msgid "\\033[1mBold\\033[0m"\nmsgstr "\\x1b[1mFett\\x1b[0m"\n'
        pofile = self.poparse(posource)
        unit = pofile.units[0]
        assert unit.source == "\x1b[1mBold\x1b[0m"
        assert unit.target == "\x1b[1mFett\x1b[0m"
        assert bytes(pofile) == posource

    def test_combine_msgidcomments(self) -> None:
        """Checks that we don't get duplicate msgid comments."""
        posource = 'msgid "test me"\nmsgstr ""'
        pofile = self.poparse(posource)
        thepo = pofile.units[0]
        thepo.msgidcomments.append('"_: first comment\\n"')
        thepo.msgidcomments.append('"_: second comment\\n"')
        regenposource = bytes(pofile).decode("utf-8")
        assert regenposource.count("_:") == 1

    def test_merge_duplicates_msgctxt(self) -> None:
        """Checks that merging duplicates works for msgctxt."""
        posource = '#: source1\nmsgid "test me"\nmsgstr ""\n\n#: source2\nmsgid "test me"\nmsgstr ""\n'
        pofile = self.poparse(posource)
        assert len(pofile.units) == 2
        pofile.removeduplicates("msgctxt")
        print(pofile)
        assert len(pofile.units) == 2
        assert str(pofile.units[0]).count("source1") == 2
        assert str(pofile.units[1]).count("source2") == 2

    def test_merge_duplicates_msgctxt_does_not_compare_units(self) -> None:
        """Context assignment should not scan previously handled units."""

        class CountingPoUnit(pypo.pounit):
            comparisons = 0

            def __eq__(self, other: object) -> bool:
                type(self).comparisons += 1
                return super().__eq__(other)

        store = self.StoreClass(noheader=True)
        for source in ("first", "second"):
            for location in ("source1", "source2", "source3"):
                unit = CountingPoUnit(source)
                unit.addlocation(location)
                store.addunit(unit)

        store.removeduplicates("msgctxt")

        assert CountingPoUnit.comparisons == 0
        contexts = [unit.getpreviouscontext() for unit in store.units]
        assert contexts == [
            "source1",
            "source2",
            "source3",
            "source1",
            "source2",
            "source3",
        ]

        store.removeduplicates("msgctxt")

        assert CountingPoUnit.comparisons == 0
        assert [unit.getpreviouscontext() for unit in store.units] == contexts

    @mark.parametrize("location", ["same", ""])
    def test_merge_duplicates_msgctxt_drops_identical_contexts(
        self, location: str
    ) -> None:
        """Duplicates remain duplicates when their derived contexts match."""
        store = self.StoreClass(noheader=True)
        for _ in range(3):
            unit = pypo.pounit("message")
            if location:
                unit.addlocation(location)
            store.addunit(unit)

        store.removeduplicates("msgctxt")

        assert len(store.units) == 1
        assert store.units[0].getpreviouscontext() == location

    def test_merge_duplicates_msgctxt_extends_existing_context(self) -> None:
        """Location context should extend rather than replace existing context."""
        store = self.StoreClass(noheader=True)
        for location in ("source1", "source2"):
            unit = pypo.pounit("message")
            unit.setcontext("existing")
            unit.addlocation(location)
            store.addunit(unit)

        store.removeduplicates("msgctxt")

        assert [unit.getpreviouscontext() for unit in store.units] == [
            "existing",
            "existingsource2",
        ]

    def test_merge_blanks(self) -> None:
        """Checks that merging adds msgid_comments to blanks."""
        posource = (
            '#: source1\nmsgid ""\nmsgstr ""\n\n#: source2\nmsgid ""\nmsgstr ""\n'
        )
        pofile = self.poparse(posource)
        assert len(pofile.units) == 2
        pofile.removeduplicates("merge")
        assert len(pofile.units) == 2
        assert pypo.unquotefrompo(pofile.units[0].msgidcomments) == "_: source1\n"
        assert pypo.unquotefrompo(pofile.units[1].msgidcomments) == "_: source2\n"

    def test_parse_huge_plain_file(self) -> None:
        entries = (
            (
                f"#: src/plain_{index}.py:{index}\n"
                "#, fuzzy\n"
                f'msgid "Plain source {index}"\n'
                f'msgstr "Plain target {index}"\n\n'
            ).encode()
            for index in range(self.LARGE_PO_ENTRY_COUNT)
        )

        pofile = self._parse_large_po(entries)
        first = pofile.units[1]
        last = pofile.units[-1]

        assert first.getlocations() == ["src/plain_0.py:0"]
        assert first.isfuzzy()
        assert first.source == "Plain source 0"
        assert first.target == "Plain target 0"
        assert last.getlocations() == ["src/plain_9999.py:9999"]
        assert last.isfuzzy()
        assert last.source == "Plain source 9999"
        assert last.target == "Plain target 9999"

    def test_parse_huge_plural_file(self) -> None:
        entries = (
            (
                f"#: src/plural_{index}.py:{index}\n"
                f'msgid "Plural source {index}"\n'
                f'msgid_plural "Plural sources {index}"\n'
                f'msgstr[0] "Plural target {index}"\n'
                f'msgstr[1] "Plural targets {index}"\n\n'
            ).encode()
            for index in range(self.LARGE_PO_ENTRY_COUNT)
        )

        pofile = self._parse_large_po(entries)
        first = pofile.units[1]
        last = pofile.units[-1]
        first_source = first.source
        first_target = first.target
        last_source = last.source
        last_target = last.target

        assert first.getlocations() == ["src/plural_0.py:0"]
        assert isinstance(first_source, multistring)
        assert first_source.strings == ["Plural source 0", "Plural sources 0"]
        assert isinstance(first_target, multistring)
        assert first_target.strings == ["Plural target 0", "Plural targets 0"]
        assert last.getlocations() == ["src/plural_9999.py:9999"]
        assert isinstance(last_source, multistring)
        assert last_source.strings == [
            "Plural source 9999",
            "Plural sources 9999",
        ]
        assert isinstance(last_target, multistring)
        assert last_target.strings == [
            "Plural target 9999",
            "Plural targets 9999",
        ]

    def test_parse_huge_obsolete_file(self) -> None:
        entries = (
            (
                f'#~ msgid "Obsolete source {index}"\n'
                f'#~ msgstr "Obsolete target {index}"\n\n'
            ).encode()
            for index in range(self.LARGE_PO_ENTRY_COUNT)
        )

        pofile = self._parse_large_po(entries)
        first = pofile.units[1]
        last = pofile.units[-1]

        assert first.isobsolete()
        assert first.source == "Obsolete source 0"
        assert first.target == "Obsolete target 0"
        assert last.isobsolete()
        assert last.source == "Obsolete source 9999"
        assert last.target == "Obsolete target 9999"

    def test_output_str_unicode(self) -> None:
        """Checks that we can str(element) which is in unicode."""
        posource = """#: nb\nmsgid "Norwegian Bokmål"\nmsgstr ""\n"""
        pofile = self.StoreClass(BytesIO(posource.encode("UTF-8")), encoding="UTF-8")
        assert len(pofile.units) == 1
        print(bytes(pofile))
        thepo = pofile.units[0]
        assert str(thepo) == posource
        # Now if we set the msgstr to Unicode
        # this is an escaped half character (1/2)
        halfstr = b"\xbd ...".decode("latin-1")
        thepo.target = halfstr
        assert halfstr in str(thepo)

    def test_posections(self) -> None:
        """Checks the content of all the expected sections of a PO message."""
        posource = '# other comment\n#. automatic comment\n#: source comment\n#, fuzzy\nmsgid "One"\nmsgstr "Een"\n'
        pofile = self.poparse(posource)
        print(pofile)
        assert len(pofile.units) == 1
        assert bytes(pofile).decode("utf-8") == posource
        assert pofile.units[0].othercomments == ["# other comment\n"]
        assert pofile.units[0].automaticcomments == ["#. automatic comment\n"]
        assert pofile.units[0].sourcecomments == ["#: source comment\n"]
        assert pofile.units[0].typecomments == ["#, fuzzy\n"]

    def test_typecomments(self) -> None:
        """Test typecomments handling."""
        posource = """#: 00-8C-41-10-00-00-31-10-12-05-42-44-00-2E
#, max-length:10
msgctxt "0"
msgid "Aurora"
msgstr ""
"""
        pofile = self.poparse(posource)
        print(pofile)
        assert len(pofile.units) == 1
        assert bytes(pofile).decode("utf-8") == posource
        unit = pofile.units[0]
        assert unit.typecomments == ["#, max-length:10\n"]
        assert unit.hastypecomment("max-length:10") is True
        unit.target = "Aurora"
        unit.markfuzzy()
        assert unit.typecomments == ["#, fuzzy, max-length:10\n"]
        assert unit.hastypecomment("fuzzy") is True
        assert unit.hastypecomment("max-length:10") is True
        unit.markfuzzy(False)
        assert unit.typecomments == ["#, max-length:10\n"]
        assert unit.hastypecomment("max-length:10") is True
        assert unit.hastypecomment("fuzzy") is False

    def test_future_flags(self) -> None:
        """
        Test future sticky/workflow flags handling.

        See https://lists.gnu.org/archive/html/bug-gettext/2025-06/msg00018.html
        """
        posource = """#, max-length:10
#= fuzzy
msgid "Aurora"
msgstr ""
"""
        expected = """#, fuzzy, max-length:10
msgid "Aurora"
msgstr ""
"""
        pofile = self.poparse(posource)
        print(pofile)
        assert len(pofile.units) == 1
        assert bytes(pofile).decode("utf-8") == expected
        unit = pofile.units[0]
        assert unit.typecomments == ["#, fuzzy, max-length:10\n"]
        assert unit.hastypecomment("fuzzy") is True
        assert unit.hastypecomment("max-length:10") is True
        unit.target = "Aurora"
        unit.markfuzzy(False)
        assert unit.typecomments == ["#, max-length:10\n"]
        assert unit.hastypecomment("max-length:10") is True
        assert unit.hastypecomment("fuzzy") is False

    def test_fuzzy_untranslated_state(self) -> None:
        posource = '#, fuzzy\nmsgid "x"\nmsgstr ""\n'
        pofile = self.poparse(posource)
        unit = pofile.units[0]
        assert not unit.isobsolete()
        assert unit.isfuzzy()
        assert unit.typecomments == ["#, fuzzy\n"]
        assert unit.get_state_n() == unit.S_UNTRANSLATED

    def test_fuzzy_multiline_empty_untranslated_state(self) -> None:
        posource = '#, fuzzy\nmsgid "x"\nmsgstr ""\n""\n'
        pofile = self.poparse(posource)
        unit = pofile.units[0]
        assert not unit.isobsolete()
        assert unit.isfuzzy()
        assert unit.typecomments == ["#, fuzzy\n"]
        assert unit.get_state_n() == unit.S_UNTRANSLATED

    def test_fuzzy_multiline_empty_plural_untranslated_state(self) -> None:
        posource = (
            "#, fuzzy\n"
            'msgid "x"\n'
            'msgid_plural "xs"\n'
            'msgstr[0] ""\n'
            '""\n'
            'msgstr[1] ""\n'
            '""\n'
        )
        pofile = self.poparse(posource)
        unit = pofile.units[0]
        assert not unit.isobsolete()
        assert unit.isfuzzy()
        assert unit.typecomments == ["#, fuzzy\n"]
        assert unit.get_state_n() == unit.S_UNTRANSLATED

    def test_obsolete_untranslated_state(self) -> None:
        posource = '#~ msgid "x"\n#~ msgstr ""\n'
        pofile = self.poparse(posource)
        unit = pofile.units[0]
        assert unit.isobsolete()
        assert not unit.isfuzzy()
        assert unit.get_state_n() == unit.S_UNTRANSLATED

    def test_obsolete_fuzzy_untranslated_state(self) -> None:
        posource = '#, fuzzy\n#~ msgid "x"\n#~ msgstr ""\n'
        pofile = self.poparse(posource)
        unit = pofile.units[0]
        assert unit.isobsolete()
        assert not unit.isfuzzy()
        assert unit.typecomments == []
        assert unit.get_state_n() == unit.S_UNTRANSLATED

    def test_obsolete_fuzzy_translated_state(self) -> None:
        posource = '#, fuzzy\n#~ msgid "x"\n#~ msgstr "y"\n'
        pofile = self.poparse(posource)
        unit = pofile.units[0]
        assert unit.isobsolete()
        assert unit.isfuzzy()
        assert unit.typecomments == ["#, fuzzy\n"]
        assert unit.get_state_n() == unit.S_FUZZY_OBSOLETE

    def test_markfuzzy_untranslated_state(self) -> None:
        unit = pypo.pounit("Aurora")
        unit.markfuzzy()
        assert not unit.isobsolete()
        assert unit.isfuzzy()
        assert unit.typecomments == ["#, fuzzy\n"]
        assert unit.get_state_n() == unit.S_UNTRANSLATED

    def test_makeobsolete_fuzzy_untranslated_state(self) -> None:
        unit = pypo.pounit("Aurora")
        unit.markfuzzy()
        unit.makeobsolete()
        assert unit.isobsolete()
        assert not unit.isfuzzy()
        assert unit.typecomments == []
        assert unit.get_state_n() == unit.S_UNTRANSLATED

    def test_target_cache_invalidation(self) -> None:
        unit = pypo.pounit("Aurora")
        unit.target = "Dawn"
        assert unit.target == "Dawn"
        unit.target = "Glow"
        assert unit.target == "Glow"

    def test_source_cache_invalidation(self) -> None:
        unit = pypo.pounit("Aurora")
        assert unit._source_cache is None
        assert unit.source == "Aurora"
        assert unit._source_cache == "Aurora"
        unit.source = "Dawn"
        assert unit._source_cache is None
        assert unit.source == "Dawn"
        assert unit._source_cache == "Dawn"

    def test_source_cache_tracks_raw_message_mutations(self) -> None:
        unit = pypo.pounit("Aurora")
        assert unit.source == "Aurora"

        unit.msgid = ['"Dawn"']
        assert unit.source == "Dawn"
        assert unit.getid() == "Dawn"

        unit.msgid[0] = '"Glow"'
        assert unit.source == "Glow"
        assert 'msgid "Glow"' in str(unit)

        unit.msgid_plural = ['"Glows"']
        assert unit.source.strings == ["Glow", "Glows"]

        unit.msgid_plural.append('" again"')
        assert unit.source.strings == ["Glow", "Glows again"]

    def test_plural_source_returns_fresh_multistring(self) -> None:
        unit = pypo.pounit(multistring(["Aurora", "Auroras"]))

        first = unit.source
        second = unit.source

        assert first.strings == ["Aurora", "Auroras"]
        assert second.strings == ["Aurora", "Auroras"]
        assert first is not second

    def test_plural_target_returns_fresh_multistring(self) -> None:
        unit = pypo.pounit("Aurora")
        unit.msgid_plural = ['"Auroras"']
        unit.target = ["Dawn", "Glows"]

        first = unit.target
        second = unit.target

        assert first.strings == ["Dawn", "Glows"]
        assert second.strings == ["Dawn", "Glows"]
        assert first is not second

    def test_unassociated_comments(self) -> None:
        """Tests behaviour of unassociated comments."""
        oldsource = '# old lonesome comment\n\nmsgid "one"\nmsgstr "een"\n'
        oldfile = self.poparse(oldsource)
        print(bytes(oldfile))
        assert len(oldfile.units) == 1

    def test_unicode_header(self) -> None:
        """Checks that unicode header is parsed and saved correctly."""
        posource = r"""msgid ""
msgstr ""
"PO-Revision-Date: 2006-02-09 23:33+0200\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Content-Transfer-Encoding: 8-bit\n"
"Zkouška: něco\n"
""".encode()
        pofile = self.poparse(posource)
        assert pofile.parseheader() == {
            "Content-Transfer-Encoding": "8-bit",
            "Content-Type": "text/plain; charset=UTF-8",
            "MIME-Version": "1.0",
            "PO-Revision-Date": "2006-02-09 23:33+0200",
            "Zkouška": "něco",
        }
        update = {"zkouška": "else"}
        pofile.updateheader(add=True, **update)
        assert (
            pofile.units[0].target
            == """PO-Revision-Date: 2006-02-09 23:33+0200
MIME-Version: 1.0
Content-Type: text/plain; charset=UTF-8
Content-Transfer-Encoding: 8-bit
Zkouška: else
"""
        )

    def test_prevmsgid_parse(self) -> None:
        """Checks that prevmsgid (i.e. #|) is parsed and saved correctly."""
        # spellchecker:off
        posource = r"""msgid ""
msgstr ""
"PO-Revision-Date: 2006-02-09 23:33+0200\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Content-Transfer-Encoding: 8-bit\n"

#, fuzzy
#| msgid "trea"
msgid "tree"
msgstr "boom"

#| msgid "trea"
#| msgid_plural "treas"
msgid "tree"
msgid_plural "trees"
msgstr[0] "boom"
msgstr[1] "bome"

#| msgctxt "context 1"
#| msgid "tast"
msgctxt "context 1a"
msgid "test"
msgstr "toets"

#| msgctxt "context 2"
#| msgid "tast"
#| msgid_plural "tasts"
msgctxt "context 2a"
msgid "test"
msgid_plural "tests"
msgstr[0] "toet"
msgstr[1] "toetse"
"""

        pofile = self.poparse(posource)

        assert pofile.units[1].prev_msgctxt == []
        assert pofile.units[1].prev_source == multistring(["trea"])

        assert pofile.units[2].prev_msgctxt == []
        assert pofile.units[2].prev_source == multistring(["trea", "treas"])

        assert pofile.units[3].prev_msgctxt == ['"context 1"']
        assert pofile.units[3].prev_source == multistring(["tast"])

        assert pofile.units[4].prev_msgctxt == ['"context 2"']
        assert pofile.units[4].prev_source == multistring(["tast", "tasts"])

        assert bytes(pofile).decode("utf-8") == posource
        # spellchecker:on

    def test_prevmsgid_plural_with_current_singular(self) -> None:
        """Previous plural metadata should not depend on current plural state."""
        posource = r"""#, fuzzy
#| msgid "file"
#| msgid_plural "files"
msgid "one file"
msgstr "fichier"
"""
        pofile = self.poparse(posource)
        unit = pofile.units[0]
        assert unit.prev_source == multistring(["file", "files"])
        alternatives = unit.getalttrans()
        assert len(alternatives) == 1
        assert alternatives[0].source.strings == ["file", "files"]
        assert alternatives[0].target.strings == ["fichier", "fichier"]
        assert unit.getalttrans(origin="tm") == []
        assert bytes(pofile).decode("utf-8") == posource

    def test_msgidcomment_not_used_as_previous_context(self) -> None:
        """KDE-style msgid comments should not become previous msgctxt."""
        current = pypo.pounit("new file")
        previous = pypo.pounit("old file")
        previous.target = "fichier"
        previous.setmsgidcomment("certs.label")

        current.merge(previous, authoritative=True)

        assert current.prev_source == "old file"
        assert current.prev_context == ""
        assert "#| msgctxt" not in str(current)

    def test_wrap(self) -> None:
        hello = " ".join(["Hello"] * 100)
        posource = f'msgid "{hello}"\nmsgstr "{hello}"\n'.encode()

        # Instance with no line wraps
        store = self.StoreClass(width=-1)
        store.parse(posource)
        assert bytes(store) == posource
        store.units[0].target = hello
        assert bytes(store) == posource

        # Instance with long line wraps
        store = self.StoreClass(width=1000)
        store.parse(posource)
        assert bytes(store) == posource
        store.units[0].target = hello
        assert bytes(store) == posource

        # Instance with default wraps (77)
        store = self.StoreClass()
        store.parse(posource)
        assert bytes(store) == posource
        store.units[0].target = "Hello " * 100
        # Should contain additional newlines now
        assert bytes(store) != posource

    def test_wrap_newlines(self) -> None:
        hello = "\n ".join(["Hello"] * 100)
        posource = 'msgid "{0}"\nmsgstr "{0}"\n'.format(
            hello.replace("\n", "\\n")
        ).encode("utf-8")

        # Instance with no line wraps
        store = self.StoreClass(width=-1)
        store.parse(posource)
        assert bytes(store) == posource
        store.units[0].target = hello
        assert bytes(store) == posource

        # Instance with default wraps (77)
        store = self.StoreClass()
        store.parse(posource)
        assert bytes(store) == posource
        store.units[0].target = "Hello " * 100
        # Should contain additional newlines now
        assert bytes(store) != posource

    def test_unix_newlines(self) -> None:
        """Checks that unix newlines are properly parsed."""
        posource = b'msgid "test me"\nmsgstr ""\n'
        pofile = self.poparse(posource)
        assert len(pofile.units) == 1
        assert pofile.units[0].source == "test me"
        assert bytes(pofile) == posource

    def test_dos_newlines(self) -> None:
        """Checks that dos newlines are properly parsed."""
        posource = (
            b'# Note!\r\n#: File1\r\n#: File2\r\nmsgid "test me"\r\nmsgstr ""\r\n'
        )
        pofile = self.poparse(posource)
        assert len(pofile.units) == 1
        assert pofile.units[0].source == "test me"
        assert pofile.units[0].getlocations() == ["File1", "File2"]
        assert pofile.units[0].getnotes() == "Note!"
        assert bytes(pofile) == posource

    def test_dos_newlines_prev_msgid(self) -> None:
        """Checks that previous msgid comments honor dos newlines."""
        posource = (
            b"#, fuzzy\r\n"
            b'#| msgid "Encryption"\r\n'
            b'msgid "256-bit encryption"\r\n'
            b'msgstr "test"\r\n'
        )
        pofile = self.poparse(posource)
        assert len(pofile.units) == 1
        assert pofile.units[0].prev_source == "Encryption"
        assert bytes(pofile) == posource

    def test_mac_newlines(self) -> None:
        """Checks that mac newlines are properly parsed."""
        posource = b'msgid "test me"\rmsgstr ""\r'
        pofile = self.poparse(posource)
        assert len(pofile.units) == 1
        assert pofile.units[0].source == "test me"
        assert bytes(pofile) == posource

    def test_mixed_newlines(self) -> None:
        """Checks that mixed newlines are properly parsed."""
        posource = b"""#Comment
#: foo.c:124\r bar.c:124\r
msgid "test me"
msgstr ""
"""
        pofile = self.poparse(posource)
        assert len(pofile.units) == 1
        assert pofile.units[0].source == "test me"
        assert bytes(pofile) == posource

    def test_mixed_newlines_header(self) -> None:
        """Checks that mixed newlines are properly parsed."""
        posource = b"""# Polish message file for YaST2 (@memory@).\r
# Copyright (C) 2005 SUSE Linux Products GmbH.\r
msgid ""
msgstr ""
"Project-Id-Version: YaST (@memory@)\\n"

#. Rich text title for FcoeClient in proposals
#: src/clients/fcoe-client_proposal.rb:82
msgid "FcoeClient"
msgstr "FcoeClient"
"""
        pofile = self.poparse(posource)
        assert len(pofile.units) == 2
        assert pofile.units[0].source == ""
        assert pofile.units[1].source == "FcoeClient"
        print(repr(bytes(pofile)))
        assert bytes(pofile) == posource

    def test_mixed_newlines_comment(self) -> None:
        posource = b"""# scootergrisen: msgid "View your battery status and change power saving settings"\r
msgid "test me"
msgstr ""
"""
        pofile = self.poparse(posource)
        assert len(pofile.units) == 1
        assert pofile.units[0].source == "test me"
        assert bytes(pofile) == posource

    def test_bom(self) -> None:
        """Checks that BOM is parsed."""
        posource = """msgid ""
msgstr ""
"Project-Id-Version: YaST (@memory@)\\n"

msgid "FcoeClient"
msgstr "FcoeClient"
""".encode("utf-8-sig")
        pofile = self.poparse(posource)
        assert len(pofile.units) == 2
        assert pofile.units[0].source == ""
        assert pofile.units[1].source == "FcoeClient"
        assert bytes(pofile) == posource[3:]

    def test_long_msgidcomments(self) -> None:
        posource = """#: networkstatus/connectionmanager.cpp:148
msgid ""
"_: Message shown when a network connection failed.  The placeholder contains "
"the concrete description of the operation eg 'while performing this "
"operation\\n"
""
"A network connection failed %1.  Do you want to place the application in "
"offline mode?"
msgstr ""
"Připojení k síti se nezdařilo: %1. Chcete aplikaci přepnout do režimu "
"offline?"
"""
        pofile = self.poparse(posource.encode("utf-8"))
        assert len(pofile.units) == 1
        assert bytes(pofile).decode("utf-8") == posource
        posource_extra = """#: networkstatus/connectionmanager.cpp:148
msgid ""
""
"_: Message shown when a network connection failed.  The placeholder contains "
"the concrete description of the operation eg 'while performing this "
"operation\\n"
""
"A network connection failed %1.  Do you want to place the application in "
"offline mode?"
msgstr ""
"Připojení k síti se nezdařilo: %1. Chcete aplikaci přepnout do režimu "
"offline?"
"""
        pofile = self.poparse(posource_extra.encode("utf-8"))
        assert len(pofile.units) == 1
        assert bytes(pofile).decode("utf-8") == posource

    def test_incomplete(self) -> None:
        """Checks that empty file raises error."""
        posource = b"""msgid ""
msgstr ""
"Project-Id-Version: YaST (@memory@)\\n"

EXTRA
"""
        with raises(ValueError):
            self.poparse(posource)

    def test_invalid(self) -> None:
        """Checks that empty file raises error."""
        posource = b"""README

This is just a random text file.
"""
        with raises(ValueError):
            self.poparse(posource)

    def test_dos_newlines_write(self) -> None:
        """Checks that mixed newlines are properly parsed."""
        posource = b"""msgid "test me"\r
msgstr ""\r
"""
        poexpected = b"""#, fuzzy\r
msgid "test me"\r
msgstr ""\r
"""
        pofile = self.poparse(posource)
        assert len(pofile.units) == 1
        unit = pofile.units[0]
        assert unit.source == "test me"
        assert bytes(pofile) == posource
        unit.markfuzzy(True)
        assert bytes(pofile) == poexpected

    @mark.xfail(reason="Not sure if this can not be parsed gracefully")
    def test_mixed_newlines_typecomment(self) -> None:
        """Checks that mixed newlines in typecomments are properly parsed."""
        # This was generated by translate-toolkit prior to
        # issue that test_dos_newlines_write is covering was fixed.
        posource = b"""#, fuzzy
msgid "test me"\r
msgstr ""\r
"""
        pofile = self.poparse(posource)
        assert len(pofile.units) == 1
        assert pofile.units[0].source == "test me"
        assert bytes(pofile) == posource

    def test_dos_newlines_typecomment(self) -> None:
        """Checks that mixed newlines are properly parsed."""
        posource = b"""msgid "test me"\r
msgstr ""\r
"""
        poexpected = b"""#, fuzzy\r
msgid ""\r
msgstr ""\r
"Project-Id-Version: PACKAGE VERSION\\n"\r
"Report-Msgid-Bugs-To: \\n"\r
"POT-Creation-Date: 2023-10-24 10:19+0200\\n"\r
"PO-Revision-Date: YEAR-MO-DA HO:MI+ZONE\\n"\r
"Last-Translator: nobody <nobody@example.com>\\n"\r
"Language-Team: LANGUAGE <LL@li.org>\\n"\r
"MIME-Version: 1.0\\n"\r
"Content-Type: text/plain; charset=CHARSET\\n"\r
"Content-Transfer-Encoding: ENCODING\\n"\r
"X-Generator: Translate Toolkit @VERSION@\\n"\r
\r
msgid "test me"\r
msgstr ""\r
""".replace(b"@VERSION@", sver.encode())
        pofile = self.poparse(posource)
        assert len(pofile.units) == 1
        unit = pofile.units[0]
        assert unit.source == "test me"
        assert bytes(pofile) == posource
        pofile.updateheader(
            add=True,
            last_translator="nobody <nobody@example.com>",
            POT_Creation_Date="2023-10-24 10:19+0200",
        )
        assert bytes(pofile).decode() == poexpected.decode()

    def test_wrap_custom(self) -> None:
        posource = 'msgid "HELLO"\nmsgstr ""\n'

        # Instance with default wraps
        store = self.StoreClass()
        store.parse(posource.encode())
        assert len(store.units) == 1

        store.units[0].target = " ".join(["Hello world"] * 20)

        assert max(len(line) for line in bytes(store).decode().splitlines()) <= 77

        outstore = self.StoreClass()
        assert outstore.wrapper is not None
        outstore.wrapper.width = -1
        unit = copy(store.units[0])
        outstore.addunit(unit)

        assert max(len(line) for line in bytes(outstore).decode().splitlines()) > 77

        outstore = self.StoreClass()
        assert outstore.wrapper is not None
        outstore.wrapper.width = -1
        unit = copy(store.units[0])
        unit.wrapper = None
        outstore.addunit(unit)

        assert max(len(line) for line in bytes(outstore).decode().splitlines()) > 77

        outstore = self.StoreClass()
        outstore.wrapper = None
        unit = copy(store.units[0])
        unit.wrapper = None
        outstore.addunit(unit)

        assert max(len(line) for line in bytes(outstore).decode().splitlines()) <= 77

        outstore = self.StoreClass()
        outstore.wrapper = None
        unit = copy(store.units[0])
        assert unit.wrapper is not None
        unit.wrapper.width = -1
        outstore.addunit(unit)

        assert max(len(line) for line in bytes(outstore).decode().splitlines()) <= 77

    def test_line_number(self) -> None:
        """Test that line numbers are correctly tracked for PO units."""
        posource = b"""# Translator comment
#. Automatic comment
#: location.c:123
msgid "Hello"
msgstr "Bonjour"

# Another comment
msgid "World"
msgstr "Monde"

#~ msgid "Obsolete"
#~ msgstr "Obsolete Translation"
"""
        pofile = self.poparse(posource)

        # First unit should start at line 1 (with comments)
        assert pofile.units[0].line_number == 1

        # Second unit should start at line 7 (after blank line)
        assert pofile.units[1].line_number == 7

        # Obsolete unit should start at line 11
        assert pofile.units[2].line_number == 11

    def test_non_utf8_charset_restart(self) -> None:
        """Test restarting parsing when header declares a non-UTF-8 charset."""
        latin1 = (
            b'msgid ""\nmsgstr ""\n'
            b'"Content-Type: text/plain; charset=ISO-8859-1\\n"\n\n'
            b'msgid "summer"\nmsgstr "\xe9t\xe9"\n'
        )
        store = self.poparse(latin1)
        assert store.encoding == "ISO-8859-1"
        assert store.units[1].target == "été"

        latin2 = (
            b'msgid ""\nmsgstr ""\n'
            b'"Content-Type: text/plain; charset=ISO-8859-2\\n"\n\n'
            b'msgid "hello"\nmsgstr "cz\xea\xb6\xe6"\n'
        )
        store = self.poparse(latin2)
        assert store.encoding == "ISO-8859-2"
        assert store.units[1].target == "część"

    def test_non_utf8_comment_before_koi8_header(self) -> None:
        """Test non-UTF-8 comments before header do not lock KOI8-R decoding to Latin-1."""
        raw = (
            "# \xd0\xd2\xc9\xd7\xc5\xd4\n"
            'msgid ""\nmsgstr ""\n'
            '"Content-Type: text/plain; charset=KOI8-R\\n"\n\n'
            'msgid "hello"\nmsgstr "\xd0\xd2\xc9\xd7\xc5\xd4"\n'
        ).encode("latin-1")
        store = self.poparse(raw)
        assert store.encoding == "KOI8-R"
        assert store.units[1].target == "привет"

    def test_utf8_uppercase_charset_avoids_restart(self, monkeypatch) -> None:
        """Test charset=UTF-8 matches initial utf-8 codec without restarting."""
        calls = 0
        original = poparser.PoParseState.set_encoding

        def counted_set_encoding(state, encoding: str) -> None:
            nonlocal calls
            calls += 1
            original(state, encoding)

        monkeypatch.setattr(poparser.PoParseState, "set_encoding", counted_set_encoding)
        posource = (
            b'msgid ""\nmsgstr ""\n'
            b'"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
            b'msgid "hello"\nmsgstr "bonjour"\n'
        )
        store = self.poparse(posource)
        assert store.encoding == "UTF-8"
        assert store.units[1].target == "bonjour"
        assert calls == 0

    def test_invalid_charset_raises_parse_error(self) -> None:
        """Test an unsupported charset still raises PoParseError."""
        posource = (
            b'msgid ""\nmsgstr ""\n'
            b'"Content-Type: text/plain; charset=INVALID-CHARSET\\n"\n\n'
            b'msgid "hello"\nmsgstr "bonjour"\n'
        )
        with raises(poparser.PoParseError, match="Unsupported charset"):
            self.poparse(posource)

    def test_mid_header_fallback_forces_restart(self) -> None:
        """Test mixed UTF-8/Latin-1 header decoding restarts under ISO-8859-1."""
        posource = (
            b'msgid ""\nmsgstr ""\n'
            b'"Project-Id-Version: \xd7\xbd\\n"\n'
            b'"Last-Translator: Jos\xe9\\n"\n'
            b'"Content-Type: text/plain; charset=ISO-8859-1\\n"\n\n'
            b'msgid "hello"\nmsgstr "Jos\xe9"\n'
        )
        store = self.poparse(posource)
        assert store.encoding == "ISO-8859-1"
        assert "Project-Id-Version: \u00d7\u00bd\n" in store.units[0].target
        assert "Last-Translator: Jos\u00e9\n" in store.units[0].target
        assert store.units[1].target == "Jos\u00e9"

    def test_headerless_latin1_preserves_fallback(self) -> None:
        """Test headerless Latin-1 input keeps compatibility fallback active."""
        store = self.poparse(b'msgid "a"\nmsgstr "\xe9"\n')
        assert store.encoding == "utf-8"
        assert store.units[0].target == "é"

        header_no_charset = (
            b'msgid ""\nmsgstr ""\n'
            b'"Last-Translator: Jos\xe9\\n"\n\n'
            b'msgid "a"\nmsgstr "\xe9"\n'
        )
        store = self.poparse(header_no_charset)
        assert store.encoding == "utf-8"
        assert "Last-Translator: José\n" in store.units[0].target
        assert store.units[1].target == "é"

        ascii_then_latin1 = (
            b'msgid "first"\nmsgstr "ok"\n\nmsgid "second"\nmsgstr "\xe9"\n'
        )
        store = self.poparse(ascii_then_latin1)
        assert store.encoding == "utf-8"
        assert store.units[1].target == "é"

        mixed_no_charset = b'msgid "\xd7\xbd"\nmsgstr "Jos\xe9"\n'
        store = self.poparse(mixed_no_charset)
        assert store.encoding == "utf-8"
        assert store.units[0].source == "\u00d7\u00bd"
        assert store.units[0].target == "Jos\u00e9"

    def test_non_header_first_unit_ignores_charset(self) -> None:
        """Test charset= text outside a PO header does not switch decoder."""
        coffee_utf8 = "café".encode()
        headerless = (
            b'msgid "setting"\n'
            b'msgstr "Use charset=ISO-8859-1 for this setting"\n\n'
            b'msgid "coffee"\nmsgstr "' + coffee_utf8 + b'"\n'
        )
        store = self.poparse(headerless)
        assert store.encoding == "utf-8"
        assert poparser.get_header_charset(store.units[0]) == "utf-8"
        assert store.units[1].target == "café"

        with_context = (
            b'msgctxt "meta"\n'
            b'msgid ""\n'
            b'msgstr "Content-Type: text/plain; charset=ISO-8859-1\\n"\n\n'
            b'msgid "coffee"\nmsgstr "' + coffee_utf8 + b'"\n'
        )
        store = self.poparse(with_context)
        assert store.encoding == "utf-8"
        assert store.units[1].target == "café"

        obsolete_header = (
            b'#~ msgid ""\n'
            b'#~ msgstr ""\n'
            b'#~ "Content-Type: text/plain; charset=ISO-8859-1\\n"\n\n'
            b'msgid "coffee"\nmsgstr "' + coffee_utf8 + b'"\n'
        )
        store = self.poparse(obsolete_header)
        assert store.encoding == "utf-8"
        assert store.units[1].target == "café"
