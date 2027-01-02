# phppo2pypo unit tests
# spellchecker:off
# Author: Wil Clouser <wclouser@mozilla.com>
# spellchecker:on
# Date: 2009-12-03

from io import BytesIO

from translate.storage import po
from translate.tools import phppo2pypo

from ..convert import test_convert


class TestPhpPo2PyPo:
    def test_single_po(self) -> None:
        inputfile = b"""
# This user comment refers to: %1$s
#. This developer comment does too: %1$s
#: some/path.php:111
#, php-format
msgid "I have %2$s apples and %1$s oranges"
msgstr "I have %2$s apples and %1$s oranges"
        """
        outputfile = BytesIO()
        phppo2pypo.convertphp2py(inputfile, outputfile)

        output = outputfile.getvalue().decode("utf-8")

        assert "refers to: {0}" in output
        assert "does too: {0}" in output
        assert 'msgid "I have {1} apples and {0} oranges"' in output
        assert 'msgstr "I have {1} apples and {0} oranges"' in output

    def test_plural_po(self) -> None:
        inputfile = b"""
#. This developer comment refers to %1$s
#: some/path.php:111
#, php-format
msgid "I have %1$s apple"
msgid_plural "I have %1$s apples"
msgstr[0] "I have %1$s apple"
msgstr[1] "I have %1$s apples"
        """
        outputfile = BytesIO()
        phppo2pypo.convertphp2py(inputfile, outputfile)
        output = outputfile.getvalue().decode("utf-8")

        assert 'msgid "I have {0} apple"' in output
        assert 'msgid_plural "I have {0} apples"' in output
        assert 'msgstr[0] "I have {0} apple"' in output
        assert 'msgstr[1] "I have {0} apples"' in output

    def test_single_header(self) -> None:
        """The header of the input is kept and no second one is added."""
        inputfile = rb"""
msgid ""
msgstr ""
"Project-Id-Version: test 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Plural-Forms: nplurals=2; plural=(n != 1);\n"

msgid "Hello %1$s"
msgstr "Hallo %1$s"
        """
        outputfile = BytesIO()
        phppo2pypo.convertphp2py(inputfile, outputfile)
        output = outputfile.getvalue().decode("utf-8")

        assert output.count('msgid ""') == 1
        assert "Project-Id-Version: test 1.0" in output
        assert "Plural-Forms: nplurals=2; plural=(n != 1);" in output
        assert 'msgid "Hello {0}"' in output

    def test_header_charset(self) -> None:
        """The output is written in the charset that the kept header names."""
        inputfile = """
msgid ""
msgstr ""
"Last-Translator: José\\n"
"Content-Type: text/plain; charset=ISO-8859-1\\n"

msgid "Coffee %1$s"
msgstr "Café %1$s"
        """.encode("iso-8859-1")
        outputfile = BytesIO()
        phppo2pypo.convertphp2py(inputfile, outputfile)
        output = outputfile.getvalue().decode("iso-8859-1")

        assert "charset=ISO-8859-1" in output
        assert 'msgstr "Café {0}"' in output

    def test_no_header_charset(self) -> None:
        """Without a header in the input, the output is UTF-8 like its header says."""
        inputstore = po.pofile(noheader=True, encoding="iso-8859-1")
        inputstore.addsourceunit("Coffee").target = "Café"
        outputfile = BytesIO()
        phppo2pypo.phppo2pypo().convertstore(inputstore).serialize(outputfile)
        output = outputfile.getvalue().decode("utf-8")

        assert "charset=UTF-8" in output
        assert 'msgstr "Café"' in output


class TestPhpPo2PyPoCommand(test_convert.TestConvertCommand, TestPhpPo2PyPo):
    """Tests running actual phppo2pypo commands on files."""

    convertmodule = phppo2pypo
    defaultoptions = {}
