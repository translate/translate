import os
import subprocess
import sys
from io import BytesIO

import pytest

from translate.storage import factory, po, poxliff, xliff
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


class TestPoXliffGrep:
    header_fields = (
        "Project-Id-Version: example-app 1.4.2\n"
        "Report-Msgid-Bugs-To: bugs@example.com\n"
        "POT-Creation-Date: 2026-11-20 09:30-0300\n"
        "PO-Revision-Date: 2026-12-01 14:15-0300\n"
        "Last-Translator: Maria Silva &lt;maria@example.com&gt;\n"
        "Language-Team: Portuguese (Brazil) &lt;pt-br@example.com&gt;\n"
        "Language: pt_BR\n"
        "MIME-Version: 1.0\n"
        "Content-Type: text/plain; charset=UTF-8\n"
        "Content-Transfer-Encoding: 8bit\n"
        "Plural-Forms: nplurals=2; plural=(n &gt; 1);\n"
    )

    poxliff_text = (
        """<?xml version="1.0" encoding="utf-8"?>
<xliff version="1.1" xmlns="urn:oasis:names:tc:xliff:document:1.1">
  <file original="headed.po" source-language="en-US" target-language="pt-BR" datatype="po">
    <body>
      <trans-unit id="1" restype="x-gettext-domain-header" approved="no" xml:space="preserve">
        <source>"""
        + header_fields
        + """</source>
        <target>"""
        + header_fields
        + """</target>
        <note from="po-translator">Portuguese (Brazil) translation of the example application.</note>
      </trans-unit>
      <trans-unit id="2" xml:space="preserve">
        <source>Welcome to the example application</source>
        <target>Bem-vindo ao aplicativo de exemplo</target>
      </trans-unit>
      <trans-unit id="3" xml:space="preserve">
        <source>Quarterly report is ready</source>
        <target>O relatório trimestral está pronto</target>
      </trans-unit>
    </body>
  </file>
</xliff>"""
    )

    @staticmethod
    def poxliff_parse(data):
        """Helper that parses XLIFF data through the storage factory."""
        return factory.getobject(BytesIO(data))

    def poxliff_grep(self, xliff_text, searchstring):
        """Helper that parses PoXliff text and passes it through a filter."""
        grepfilter = pogrep.GrepFilter(searchstring, ["source"])
        tofile = grepfilter.filterfile(self.poxliff_parse(xliff_text.encode()))
        return bytes(tofile)

    def test_single_header_preserved(self) -> None:
        """A headed PoXliff file keeps one header, first, with its fields."""
        result = self.poxliff_grep(self.poxliff_text, "Welcome")
        resultfile = self.poxliff_parse(result)
        assert isinstance(resultfile, poxliff.PoXliffFile)
        assert resultfile.units[0].isheader()
        assert sum(1 for unit in resultfile.units if unit.isheader()) == 1
        header = resultfile.parseheader()
        assert header["Project-Id-Version"] == "example-app 1.4.2"
        assert header["Report-Msgid-Bugs-To"] == "bugs@example.com"
        assert header["POT-Creation-Date"] == "2026-11-20 09:30-0300"
        assert header["PO-Revision-Date"] == "2026-12-01 14:15-0300"
        assert header["Last-Translator"] == "Maria Silva <maria@example.com>"
        assert header["Language-Team"] == "Portuguese (Brazil) <pt-br@example.com>"
        assert header["Language"] == "pt_BR"
        assert header["MIME-Version"] == "1.0"
        assert header["Content-Type"] == "text/plain; charset=UTF-8"
        assert header["Content-Transfer-Encoding"] == "8bit"
        assert header["Plural-Forms"] == "nplurals=2; plural=(n > 1);"


HEADED_PO = """# Portuguese (Brazil) translation of the example application.
# Copyright (C) 2026 Example Project contributors. This file is
# distributed under the same license as the example package.
#. Extracted from the application entry point; do not edit by hand.
#: app/main.py:1
#, fuzzy
#| msgctxt "domain-header"
#| msgid "Example application (old name)"
#| msgid_plural "Example applications (old name)"
msgid ""
msgstr ""
"Project-Id-Version: example-app 1.4.2\\n"
"Report-Msgid-Bugs-To: bugs@example.com\\n"
"POT-Creation-Date: 2026-11-20 09:30-0300\\n"
"PO-Revision-Date: 2026-12-01 14:15-0300\\n"
"Last-Translator: Maria Silva <maria@example.com>\\n"
"Language-Team: Portuguese (Brazil) <pt-br@example.com>\\n"
"Language: pt_BR\\n"
"MIME-Version: 1.0\\n"
"Content-Type: text/plain; charset=UTF-8\\n"
"Content-Transfer-Encoding: 8bit\\n"
"Plural-Forms: nplurals=2; plural=(n > 1);\\n"

#: app/main.py:10
msgid "Welcome to the example application"
msgstr "Bem-vindo ao aplicativo de exemplo"

#: app/reports.py:47
msgid "Quarterly report is ready"
msgstr "O relatório trimestral está pronto"
"""


def run_pogrep_cli(tmp_path, usecpo):
    """
    Run the pogrep CLI in a subprocess selecting a C-based PO backend.

    The backend is chosen through the USECPO environment variable at
    import time, so the check has to run in a fresh interpreter. Skips
    when libgettextpo is not available in the environment.
    """
    env = {**os.environ, "USECPO": str(usecpo)}
    probe = subprocess.run(
        [sys.executable, "-c", "from translate.storage import cpo"],
        env=env,
        capture_output=True,
        check=False,
    )
    if probe.returncode != 0:
        pytest.skip("libgettextpo is not available in this environment")
    inputfile = tmp_path / "headed.po"
    inputfile.write_text(HEADED_PO, encoding="utf-8")
    outputfile = tmp_path / "filtered.po"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "translate.tools.pogrep",
            "Welcome",
            "-i",
            str(inputfile),
            "-o",
            str(outputfile),
        ],
        env=env,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    return outputfile.read_text(encoding="utf-8")


FILTERFILE_IMMUTABILITY_SCRIPT = """
import sys

from translate.storage import factory
from translate.tools import pogrep

thefile = factory.getobject(sys.argv[1])
header = thefile.header()
assert header is not None
thefile.findid(header.getid())
assert thefile._indexes_ready
grepfilter = pogrep.GrepFilter("Welcome", ["source"])
result = grepfilter.filterfile(thefile)
assert len(result.units) >= 1
assert header._store is thefile, "filterfile detached the source header"
header.source = header.source
assert not thefile._indexes_ready, (
    "editing the source header did not invalidate the source indexes"
)
print("source header still attached; indexes invalidated")
"""


def run_filterfile_immutability_check(tmp_path):
    """
    Run filterfile in a subprocess under USECPO=1 and check the input.

    The C-based backend is selected through the USECPO environment
    variable at import time, so the check has to run in a fresh
    interpreter. Skips when libgettextpo is not available.
    """
    env = {**os.environ, "USECPO": "1"}
    probe = subprocess.run(
        [sys.executable, "-c", "from translate.storage import cpo"],
        env=env,
        capture_output=True,
        check=False,
    )
    if probe.returncode != 0:
        pytest.skip("libgettextpo is not available in this environment")
    inputfile = tmp_path / "headed.po"
    inputfile.write_text(HEADED_PO, encoding="utf-8")
    scriptfile = tmp_path / "check_immutability.py"
    scriptfile.write_text(FILTERFILE_IMMUTABILITY_SCRIPT, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(scriptfile), str(inputfile)],
        env=env,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert b"still attached" in result.stdout


class TestPOGrepCBackends:
    def test_cpo_filterfile_keeps_source_header_attached(self, tmp_path) -> None:
        """Under USECPO=1 filterfile must not detach the source header."""
        run_filterfile_immutability_check(tmp_path)

    def test_cpo_header_metadata_preserved(self, tmp_path) -> None:
        """Under USECPO=1 the single header keeps its flags and comments."""
        output = run_pogrep_cli(tmp_path, 1)
        assert output.count('msgid ""') == 1
        assert "# Portuguese (Brazil) translation of the example" in output
        assert "#. Extracted from the application entry point" in output
        assert "#: app/main.py:1" in output
        assert "#, fuzzy" in output
        assert '#| msgctxt "domain-header"' in output
        assert '#| msgid "Example application (old name)"' in output
        assert '#| msgid_plural "Example applications (old name)"' in output
        assert '"Project-Id-Version: example-app 1.4.2\\n"' in output

    def test_fpo_header_previous_msgid_preserved(self, tmp_path) -> None:
        """Under USECPO=2 the single header keeps the previous-msgid trio."""
        output = run_pogrep_cli(tmp_path, 2)
        assert output.count('msgid ""') == 1
        assert "#, fuzzy" in output
        assert '#| msgctxt "domain-header"' in output
        assert '#| msgid "Example application (old name)"' in output
        assert '#| msgid_plural "Example applications (old name)"' in output
        assert '"Project-Id-Version: example-app 1.4.2\\n"' in output
