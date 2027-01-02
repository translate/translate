# pypo2phppo unit tests
# spellchecker:off
# Author: Wil Clouser <wclouser@mozilla.com>
# spellchecker:on
# Date: 2009-12-03

from io import BytesIO

from translate.storage import po
from translate.tools import pypo2phppo

from ..convert import test_convert


class TestPyPo2PhpPo:
    def test_single_po(self) -> None:
        inputfile = b"""
# This user comment refers to: {0}
#. This developer comment does too: {0}
#: some/path.php:111
#, php-format
msgid "I have {1} apples and {0} oranges"
msgstr "I have {1} apples and {0} oranges"
        """
        outputfile = BytesIO()
        pypo2phppo.convertpy2php(inputfile, outputfile)

        output = outputfile.getvalue().decode("utf-8")

        assert "refers to: %1$s" in output
        assert "does too: %1$s" in output
        assert 'msgid "I have %2$s apples and %1$s oranges"' in output
        assert 'msgstr "I have %2$s apples and %1$s oranges"' in output

    def test_plural_po(self) -> None:
        inputfile = b"""
#. This developer comment refers to {0}
#: some/path.php:111
#, php-format
msgid "I have {0} apple"
msgid_plural "I have {0} apples"
msgstr[0] "I have {0} apple"
msgstr[1] "I have {0} apples"
        """
        outputfile = BytesIO()
        pypo2phppo.convertpy2php(inputfile, outputfile)
        output = outputfile.getvalue().decode("utf-8")

        assert 'msgid "I have %1$s apple"' in output
        assert 'msgid_plural "I have %1$s apples"' in output
        assert 'msgstr[0] "I have %1$s apple"' in output
        assert 'msgstr[1] "I have %1$s apples"' in output

    def test_single_header(self) -> None:
        """The header of the input is kept and no second one is added."""
        inputfile = rb"""
msgid ""
msgstr ""
"Project-Id-Version: test 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Plural-Forms: nplurals=2; plural=(n != 1);\n"

msgid "Hello {0}"
msgstr "Hallo {0}"
        """
        outputfile = BytesIO()
        pypo2phppo.convertpy2php(inputfile, outputfile)
        output = outputfile.getvalue().decode("utf-8")

        assert output.count('msgid ""') == 1
        assert "Project-Id-Version: test 1.0" in output
        assert "Plural-Forms: nplurals=2; plural=(n != 1);" in output
        assert 'msgid "Hello %1$s"' in output

    def test_header_charset(self) -> None:
        """The output is written in the charset that the kept header names."""
        inputfile = """
msgid ""
msgstr ""
"Last-Translator: José\\n"
"Content-Type: text/plain; charset=ISO-8859-1\\n"

msgid "Coffee {0}"
msgstr "Café {0}"
        """.encode("iso-8859-1")
        outputfile = BytesIO()
        pypo2phppo.convertpy2php(inputfile, outputfile)
        output = outputfile.getvalue().decode("iso-8859-1")

        assert "charset=ISO-8859-1" in output
        assert 'msgstr "Café %1$s"' in output

    def test_no_header_charset(self) -> None:
        """Without a header in the input, the output is UTF-8 like its header says."""
        inputstore = po.pofile(noheader=True, encoding="iso-8859-1")
        inputstore.addsourceunit("Coffee").target = "Café"
        outputfile = BytesIO()
        pypo2phppo.pypo2phppo().convertstore(inputstore).serialize(outputfile)
        output = outputfile.getvalue().decode("utf-8")

        assert "charset=UTF-8" in output
        assert 'msgstr "Café"' in output


class TestPyPo2PhpPoCommand(test_convert.TestConvertCommand, TestPyPo2PhpPo):
    """Tests running actual pypo2phppo commands on files."""

    convertmodule = pypo2phppo
    defaultoptions = {}
