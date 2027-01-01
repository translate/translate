from io import BytesIO

from translate.convert import csv2po, po2csv
from translate.storage import csvl10n, po

from ..storage.test_base import first_translatable, headerless_len
from . import test_convert


class TestPO2CSV:
    @staticmethod
    def po2csv(posource):
        """Helper that converts po source to csv source without requiring files."""
        inputfile = BytesIO(posource.encode())
        inputpo = po.pofile(inputfile)
        convertor = po2csv.po2csv()
        return convertor.convertstore(inputpo)

    @staticmethod
    def csv2po(csvsource, template=None):
        """Helper that converts csv source to po source without requiring files."""
        inputfile = BytesIO(csvsource)
        inputcsv = csvl10n.csvfile(inputfile)
        if template:
            templatefile = BytesIO(template.encode())
            inputpot = po.pofile(templatefile)
        else:
            inputpot = None
        convertor = csv2po.csv2po(templatepo=inputpot)
        return convertor.convertstore(inputcsv)

    @staticmethod
    def singleelement(storage):
        """Checks that the pofile contains a single non-header element, and returns it."""
        assert headerless_len(storage.units) == 1
        return first_translatable(storage)

    def test_simpleentity(self) -> None:
        """Checks that a simple csv entry definition converts properly to a po entry."""
        minipo = r'''#: term.cpp
msgid "Term"
msgstr "asdf"'''
        csvfile = self.po2csv(minipo)
        unit = self.singleelement(csvfile)
        assert unit.location == "term.cpp"
        assert unit.source == "Term"
        assert unit.target == "asdf"

    def test_multiline(self) -> None:
        """Tests multiline po entries."""
        minipo = r'''msgid "First part "
"and extra"
msgstr "Eerste deel "
"en ekstra"'''
        csvfile = self.po2csv(minipo)
        unit = self.singleelement(csvfile)
        assert unit.source == "First part and extra"
        assert unit.target == "Eerste deel en ekstra"

    def test_escapednewlines(self) -> None:
        """Test the escaping of newlines."""
        minipo = r"""msgid "First line\nSecond line"
msgstr "Eerste lyn\nTweede lyn"
"""
        csvfile = self.po2csv(minipo)
        unit = self.singleelement(csvfile)
        assert unit.source == "First line\nSecond line"
        assert unit.target == "Eerste lyn\nTweede lyn"
        pofile = self.csv2po(bytes(csvfile))
        unit = self.singleelement(pofile)
        assert unit.source == "First line\nSecond line"
        assert unit.target == "Eerste lyn\nTweede lyn"

    def test_escapedtabs(self) -> None:
        """Test the escaping of tabs."""
        minipo = r"""msgid "First column\tSecond column"
msgstr "Eerste kolom\tTweede kolom"
"""
        csvfile = self.po2csv(minipo)
        unit = self.singleelement(csvfile)
        assert unit.source == "First column\tSecond column"
        assert unit.target == "Eerste kolom\tTweede kolom"
        assert (
            csvfile.findunit("First column\tSecond column").target
            == "Eerste kolom\tTweede kolom"
        )

    def test_escapedquotes(self) -> None:
        """Test the escaping of quotes (and slash)."""
        minipo = r"""msgid "Hello \"Everyone\""
msgstr "Good day \"All\""

msgid "Use \\\"."
msgstr "Gebruik \\\"."
"""
        csvfile = self.po2csv(minipo)
        assert csvfile.findunit('Hello "Everyone"').target == 'Good day "All"'
        assert csvfile.findunit('Use \\".').target == 'Gebruik \\".'

    def test_escapedescape(self) -> None:
        """Test the escaping of pure escapes is unaffected."""
        minipo = r"""msgid "Find\\Options"
msgstr "Vind\\Opsies"
"""
        csvfile = self.po2csv(minipo)
        print(minipo)
        print(csvfile)
        assert csvfile.findunit(r"Find\Options").target == r"Vind\Opsies"

    def test_singlequotes(self) -> None:
        """Tests that single quotes are preserved correctly."""
        minipo = """msgid "source 'source'"\nmsgstr "target 'target'"\n"""
        csvfile = self.po2csv(minipo)
        print(bytes(csvfile))
        assert csvfile.findunit("source 'source'").target == "target 'target'"
        # Make sure we don't mess with start quotes until writing
        minipo = """msgid "'source'"\nmsgstr "'target'"\n"""
        csvfile = self.po2csv(minipo)
        print(bytes(csvfile))
        assert csvfile.findunit(r"'source'").target == r"'target'"
        # TODO check that we escape on writing not in the internal representation

    def test_empties(self) -> None:
        """Tests that things keep working with empty entries."""
        minipo = 'msgid "Source"\nmsgstr ""\n\nmsgid ""\nmsgstr ""'
        csvfile = self.po2csv(minipo)
        assert csvfile.findunit("Source") is not None
        assert csvfile.findunit("Source").target == ""
        assert headerless_len(csvfile.units) == 1

    def test_kdecomments(self) -> None:
        """Test that we don't carry KDE comments to CSV."""
        minipo = '#: simple.c\nmsgid "_: KDE comment\\n"\n"Same"\nmsgstr "Same"\n'
        csvfile = self.po2csv(minipo)
        unit = self.singleelement(csvfile)
        assert unit.source == "Same"
        assert unit.target == "Same"

    def test_spreadsheet_formulas_are_escaped_in_csv_output(self) -> None:
        """Test that po2csv escapes formula-like values when writing CSV."""
        minipo = 'msgid "=SUM(1,1)"\nmsgstr "=2+2"\n'
        csvfile = self.po2csv(minipo)

        unit = self.singleelement(csvfile)
        assert unit.source == "=SUM(1,1)"
        assert unit.target == "=2+2"

        csvsource = bytes(csvfile).decode()
        assert '"\'=SUM(1,1)"' in csvsource
        assert '"\'=2+2"' in csvsource

    def test_spreadsheet_escaped_sources_match_template_before_simplify(self) -> None:
        """Test that escaped sources still merge exactly back into templates."""
        template = 'msgid "=A1"\nmsgstr ""\n\nmsgid "@A1"\nmsgstr ""\n'
        translated = 'msgid "=A1"\nmsgstr "Left"\n\nmsgid "@A1"\nmsgstr "Right"\n'

        csvfile = self.po2csv(translated)
        pofile = self.csv2po(bytes(csvfile), template)

        assert pofile.findunit("=A1").target == "Left"
        assert pofile.findunit("@A1").target == "Right"


class TestPO2CSVCommand(test_convert.TestConvertCommand, TestPO2CSV):
    """Tests running actual po2csv commands on files."""

    convertmodule = po2csv

    expected_options = [
        "--columnorder=COLUMNORDER",
        "--escape-formulas",
        "--no-escape-formulas",
        "--utf8-bom",
    ]

    def test_backslash_round_trip(self) -> None:
        posource = '#: a\nmsgid "a \\\\ b"\nmsgstr "c \\\\ d"\n'
        csvfile = BytesIO(bytes(self.po2csv(posource)))
        unit = first_translatable(
            csv2po.csv2po().convertstore(csvl10n.csvfile(csvfile))
        )

        assert unit.source == "a \\ b"
        assert unit.target == "c \\ d"

    def test_columnorder(self) -> None:
        pocontent = '#: simple.c\nmsgid "Same"\nmsgstr "Target"\n'
        self.create_testfile("test.po", pocontent)

        self.run_command("test.po", "test.csv")
        content = self.open_testfile("test.csv", "r").read()
        assert (
            content
            == """"location","source","target"
"simple.c","Same","Target"
"""
        )

        self.run_command("test.po", "test.csv", columnorder="target,source")
        content = self.open_testfile("test.csv", "r").read()
        assert (
            content
            == """"target","source"
"Target","Same"
"""
        )

    def test_context(self) -> None:
        pocontent = '#: simple.c\nmsgctxt "Context"\nmsgid "Same"\nmsgstr "Target"\n'
        self.create_testfile("test.po", pocontent)

        self.run_command("test.po", "test.csv", columnorder="context,source,target")
        content = self.open_testfile("test.csv", "r").read()
        assert (
            content
            == """"context","source","target"
"Context","Same","Target"
"""
        )

    def test_optional_utf8_bom(self) -> None:
        pocontent = (
            'msgid "Fee"\nmsgstr "هزینه ۱۷۵٫۵۰"\n\n'
            'msgid "=A1"\nmsgstr "@target"\n'
        )
        self.create_testfile("test.po", pocontent)
        self.run_command("test.po", "default.csv")
        self.run_command("test.po", "bom.csv", utf8_bom=True)
        default = self.read_testfile("default.csv")
        marked = self.read_testfile("bom.csv")
        assert not default.startswith(b"\xef\xbb\xbf")
        assert marked == b"\xef\xbb\xbf" + default
        assert "هزینه ۱۷۵٫۵۰" in marked.decode("utf-8-sig")
        assert b"'=A1" in marked
        assert b"'@target" in marked

        self.run_command("test.po", "raw.csv", utf8_bom=True, no_escape_formulas=True)
        raw = self.read_testfile("raw.csv")
        assert raw.startswith(b"\xef\xbb\xbf")
        assert b"'=A1" not in raw
        assert b"'@target" not in raw
        assert b'"=A1"' in raw
        assert b'"@target"' in raw

    def test_no_escape_formulas(self) -> None:
        pocontent = 'msgid "=SUM(1,1)"\nmsgstr "@target"\n'
        self.create_testfile("test.po", pocontent)

        self.run_command("test.po", "test.csv", no_escape_formulas=True)
        content = self.open_testfile("test.csv", "r").read()

        assert (
            content
            == """"location","source","target"
"","=SUM(1,1)","@target"
"""
        )
