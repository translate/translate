import sys
from io import BytesIO

import pytest
from pytest import mark

from translate.convert import po2prop
from translate.storage import po

from . import test_convert


class TestPO2Prop:
    @staticmethod
    def po2prop(posource):
        """Helper that converts po source to .properties source without requiring files."""
        inputfile = BytesIO(posource.encode())
        inputpo = po.pofile(inputfile)
        convertor = po2prop.po2prop()  # ty:ignore[missing-attribute]
        return convertor.convertstore(inputpo)

    @staticmethod
    def merge2prop(
        propsource,
        posource,
        personality="java",
        remove_untranslated=False,
        encoding="utf-8",
    ):
        """Helper that merges po translations to .properties source without requiring files."""
        inputfile = BytesIO(posource.encode())
        inputpo = po.pofile(inputfile)
        templatefile = BytesIO(
            propsource.encode() if isinstance(propsource, str) else propsource
        )
        # templateprop = properties.propfile(templatefile)
        convertor = po2prop.reprop(
            templatefile,
            inputpo,
            personality=personality,
            remove_untranslated=remove_untranslated,
        )
        outputprop = convertor.convertstore()
        print(outputprop)
        return outputprop.decode(encoding)

    def test_merging_simple(self) -> None:
        """Check the simplest case of merging a translation."""
        posource = """#: prop\nmsgid "value"\nmsgstr "waarde"\n"""
        proptemplate = """prop=value\n"""
        propexpected = """prop=waarde\n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_merging_untranslated(self) -> None:
        """Check the simplest case of merging an untranslated unit."""
        posource = """#: prop\nmsgid "value"\nmsgstr ""\n"""
        proptemplate = """prop=value\n"""
        propexpected = proptemplate
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_hard_newlines_preserved(self) -> None:
        """Check that we preserver hard coded newlines at the start and end of sentence."""
        posource = """#: prop\nmsgid "\\nvalue\\n\\n"\nmsgstr "\\nwaarde\\n\\n"\n"""
        proptemplate = """prop=\\nvalue\\n\\n\n"""
        propexpected = """prop=\\nwaarde\\n\\n\n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_space_preservation(self) -> None:
        """Check that we preserve any spacing in properties files when merging."""
        posource = """#: prop\nmsgid "value"\nmsgstr "waarde"\n"""
        proptemplate = """prop  =  value\n"""
        propexpected = """prop  =  waarde\n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_escaped_backslash_key_spacing(self) -> None:
        """Check that key-owned whitespace is not duplicated as delimiter padding."""
        posource = """#: path%5C%5C%5C+
msgid "old"
msgstr "new"
"""
        proptemplate = r"""path\\\ =old
"""
        propexpected = r"""path\\\ =new
"""
        propfile = self.merge2prop(proptemplate, posource)
        assert propfile == propexpected

    def test_escaped_backslash_before_delimiter(self) -> None:
        """Check that whitespace after an escaped backslash is a delimiter."""
        posource = """#: path%5C%5C
msgid "old"
msgstr "new"
"""
        proptemplate = r"""path\\ =old
"""
        propexpected = r"""path\\ =new
"""
        propfile = self.merge2prop(proptemplate, posource)
        assert propfile == propexpected

    def test_no_value(self) -> None:
        """Check that we can handle keys without value."""
        posource = """#: KEY\nmsgctxt "KEY"\nmsgid ""\nmsgstr ""\n"""
        proptemplate = """KEY = \n"""
        propexpected = """KEY = \n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_no_separator(self) -> None:
        """Check that we can handle keys without separator."""
        posource = """#: KEY\nmsgctxt "KEY"\nmsgid ""\nmsgstr ""\n"""
        proptemplate = """KEY\n"""
        propexpected = """KEY\n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_value_no_key(self) -> None:
        """Check that we can handle values with no key (e.g., =value)."""
        posource = """#: <empty>\nmsgid "value"\nmsgstr "waarde"\n"""
        proptemplate = """=value\n"""
        propexpected = """=waarde\n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_merging_blank_entries(self) -> None:
        """Check that we can correctly merge entries that are blank in the template."""
        posource = r'''#: accesskey-accept
msgid ""
"_: accesskey-accept\n"
""
msgstr ""'''
        proptemplate = "accesskey-accept=\n"
        propexpected = "accesskey-accept=\n"
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_merging_fuzzy(self) -> None:
        """Check merging a fuzzy translation."""
        posource = """#: prop\n#, fuzzy\nmsgid "value"\nmsgstr "waarde"\n"""
        proptemplate = """prop=value\n"""
        propexpected = """prop=value\n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_mozilla_accesskeys(self) -> None:
        """Check merging Mozilla accesskeys."""
        posource = """#: prop.label prop.accesskey
msgid "&Value"
msgstr "&Waarde"

#: key.label key.accesskey
msgid "&Key"
msgstr "&Sleutel"
"""
        proptemplate = """prop.label=Value
prop.accesskey=V
key.label=Key
key.accesskey=K
"""
        propexpected = """prop.label=Waarde
prop.accesskey=W
key.label=Sleutel
key.accesskey=S
"""
        propfile = self.merge2prop(proptemplate, posource, personality="mozilla")
        print(propfile)
        assert propfile == propexpected

    def test_mozilla_accesskeys_missing_accesskey(self) -> None:
        """Check merging Mozilla accesskeys."""
        posource = """#: prop.label prop.accesskey
# No accesskey because we forgot or language doesn't do accesskeys
msgid "&Value"
msgstr "Waarde"
"""
        proptemplate = """prop.label=Value
prop.accesskey=V
"""
        propexpected = """prop.label=Waarde
prop.accesskey=V
"""
        propfile = self.merge2prop(proptemplate, posource, personality="mozilla")
        print(propfile)
        assert propfile == propexpected

    @mark.parametrize(
        ("personality", "encoding"),
        [("java", "iso-8859-1"), ("java-utf8", "utf-8"), ("java-utf16", "utf-16")],
    )
    def test_java_leading_space(self, personality: str, encoding: str) -> None:
        """Check that a leading space in a translation is escaped."""
        posource = """#: prop
msgctxt ""
msgid " value"
msgstr " translation"
"""
        proptemplate = "prop=\\ value\n".encode(encoding)
        propexpected = "prop=\\ translation\n"
        propfile = self.merge2prop(
            proptemplate, posource, personality, encoding=encoding
        )
        assert propfile == propexpected

    def test_mozilla_margin_whitespace(self) -> None:
        """Check handling of Mozilla leading and trailing spaces."""
        posource = """#: sepAnd
msgid " and "
msgstr " و "

#: sepComma
msgid ", "
msgstr "، "
"""
        proptemplate = r"""sepAnd = \u0020and\u0020
sepComma = ,\u20
"""
        propexpected = """sepAnd = \\u0020و\\u0020
sepComma = ،\\u0020
"""
        propfile = self.merge2prop(proptemplate, posource, personality="mozilla")
        print(propfile)
        assert propfile == propexpected

    def test_mozilla_single_space(self) -> None:
        """Check that a single-space translation does not fall back to the source."""
        posource = """#: separator
msgid "source separator"
msgstr " "

#: accesskey-help
msgid "H"
msgstr "م"
"""
        proptemplate = """separator=source separator
accesskey-help=H
"""
        propexpected = r"""separator=\u0020
accesskey-help=م
"""
        propfile = self.merge2prop(proptemplate, posource, personality="mozilla")
        print(propfile)
        assert propfile == propexpected

    def test_merging_propertyless_template(self) -> None:
        """Check that when merging with a template with no property values that we copy the template."""
        posource = ""
        proptemplate = "# A comment\n"
        propexpected = proptemplate
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_delimiters(self) -> None:
        """Test that we handle different delimiters."""
        posource = """#: prop\nmsgid "value"\nmsgstr "translated"\n"""
        proptemplate = """prop %s value\n"""
        propexpected = """prop %s translated\n"""
        for delim in ["=", ":", ""]:
            print(f"testing '{delim}' as delimiter")
            propfile = self.merge2prop(proptemplate % delim, posource)
            print(propfile)
            assert propfile == propexpected % delim

    def test_empty_value(self) -> None:
        """Test that we handle an value in the template."""
        posource = """#: key
msgctxt "key"
msgid ""
msgstr "translated"
"""
        proptemplate = """key\n"""
        propexpected = """key = translated\n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected

    def test_personalities(self) -> None:
        """Test that we output correctly for Java and Mozilla style property files.  Mozilla uses Unicode, while Java uses escaped Unicode."""
        posource = """#: prop\nmsgid "value"\nmsgstr "ṽḁḽṻḝ"\n"""
        proptemplate = """prop  =  value\n"""
        propexpectedjava = """prop  =  \\u1E7D\\u1E01\\u1E3D\\u1E7B\\u1E1D\n"""
        propfile = self.merge2prop(proptemplate, posource)
        assert propfile == propexpectedjava

        propexpectedmozilla = """prop  =  ṽḁḽṻḝ\n"""
        propfile = self.merge2prop(proptemplate, posource, personality="mozilla")
        assert propfile == propexpectedmozilla

        proptemplate = """prop  =  value\n""".encode("utf-16")
        propexpectedskype = """prop  =  ṽḁḽṻḝ\n"""
        propfile = self.merge2prop(
            proptemplate, posource, personality="skype", encoding="utf-16"
        )
        assert propfile == propexpectedskype

        proptemplate = """"prop" = "value";\n""".encode("utf-16")
        propexpectedstrings = """"prop" = "ṽḁḽṻḝ";\n"""
        propfile = self.merge2prop(
            proptemplate, posource, personality="strings", encoding="utf-16"
        )
        assert propfile == propexpectedstrings

    def test_strings_preserves_quoted_key_spacing(self) -> None:
        """Check merging .strings entries whose quoted key starts or ends with spaces."""
        posource = """#: +todo+
msgid " todo "
msgstr " translated "

#: +for+
msgid " for "
msgstr " translated "
"""
        proptemplate = """/*  todo  */
" todo " = " todo ";
" for "=" for ";
""".encode("utf-16")
        propexpected = """/*  todo  */
" todo " = " translated ";
" for "=" translated ";
"""
        propfile = self.merge2prop(
            proptemplate, posource, personality="strings", encoding="utf-16"
        )
        assert propfile == propexpected

    def test_merging_untranslated_simple(self) -> None:
        """Check merging untranslated entries in two 1) use English 2) drop key, value pair."""
        posource = """#: prop\nmsgid "value"\nmsgstr ""\n"""
        proptemplate = """prop = value\n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == proptemplate  # We use the existing values
        propfile = self.merge2prop(proptemplate, posource, remove_untranslated=True)
        print(propfile)
        assert propfile == ""  # We drop the key

    def test_merging_untranslated_multiline(self) -> None:
        """Check merging untranslated entries with multiline values."""
        posource = """#: prop\nmsgid "value1 value2"\nmsgstr ""\n"""
        proptemplate = """prop = value1 \\
    value2
"""
        propexpected = """prop = value1 value2\n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected  # We use the existing values
        propfile = self.merge2prop(proptemplate, posource, remove_untranslated=True)
        print(propfile)
        assert propfile == ""  # We drop the key

    def test_merging_untranslated_multiline2(self) -> None:
        """Check merging untranslated entries with multiline values."""
        posource = """
#: legal_text_and_links3
msgid "By using {{clientShortname}} you agree to the {{terms_of_use}} and {{privacy_notice}}."
msgstr ""
"""
        proptemplate = r"""legal_text_and_links3=By using {{clientShortname}} you agree to the {{terms_of_use}} \
  and {{privacy_notice}}.
"""
        propexpected = """legal_text_and_links3=By using {{clientShortname}} you agree to the {{terms_of_use}} and {{privacy_notice}}.\n"""
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected  # We use the existing values
        propfile = self.merge2prop(proptemplate, posource, remove_untranslated=True)
        print(propfile)
        assert propfile == ""  # We drop the key

    def test_merging_value_ending_in_escaped_backslash(self) -> None:
        """Check that an even run of backslashes at the end does not continue the line."""
        posource = r"""#: dir
msgid "C:\\temp\\"
msgstr "D:\\tmp\\"

#: next
msgid "Next"
msgstr "Weiter"
"""
        proptemplate = r"""dir=C:\\temp\\
next=Next
"""
        propexpected = r"""dir=D:\\tmp\\
next=Weiter
"""
        propfile = self.merge2prop(proptemplate, posource)
        assert propfile == propexpected

    def test_merging_multiline_ending_in_escaped_backslash(self) -> None:
        """Check that a continuation line ending in an escaped backslash ends the value."""
        posource = r"""#: dir
msgid "C:\\temp\\"
msgstr "D:\\tmp\\"

#: next
msgid "Next"
msgstr "Weiter"
"""
        proptemplate = r"""dir=C:\\\
    temp\\
next=Next
"""
        propexpected = r"""dir=D:\\tmp\\
next=Weiter
"""
        propfile = self.merge2prop(proptemplate, posource)
        assert propfile == propexpected

    def test_merging_multiline_ending_in_escaped_space(self) -> None:
        """Check that a continuation line ending in an escaped space ends the value."""
        posource = """#: greeting
msgid "Hello world "
msgstr "Hallo Welt"

#: next
msgid "Next"
msgstr "Weiter"
"""
        proptemplate = "greeting=Hello \\\n    world\\ \nnext=Next\n"
        propexpected = "greeting=Hallo Welt\nnext=Weiter\n"
        propfile = self.merge2prop(proptemplate, posource)
        assert propfile == propexpected

    def test_merging_strings_multiline_after_escaped_backslash(self) -> None:
        """Check that a .strings value still continues after an escaped backslash."""
        posource = r"""#: dir
msgid "C:\\\ntmp"
msgstr "D:\\tmp"

#: next
msgid "Next"
msgstr "Weiter"
"""
        proptemplate = r""""dir" = "C:\\
tmp";

/* Next button */
"next" = "Next";
"""
        propexpected = r""""dir" = "D:\\tmp";

/* Next button */
"next" = "Weiter";
"""
        propfile = self.merge2prop(proptemplate, posource, personality="strings-utf8")
        assert propfile == propexpected

    def test_merging_untranslated_comments(self) -> None:
        """Check merging untranslated entries with comments."""
        posource = """#: prop\nmsgid "value"\nmsgstr ""\n"""
        proptemplate = """# A comment\nprop = value\n"""
        propexpected = "# A comment\nprop = value\n"
        propfile = self.merge2prop(proptemplate, posource)
        print(propfile)
        assert propfile == propexpected  # We use the existing values
        propfile = self.merge2prop(proptemplate, posource, remove_untranslated=True)
        print(propfile)
        # FIXME ideally we should drop the comment as well as the unit
        assert propfile == "# A comment\n"  # We drop the key

    def test_merging_untranslated_unchanged(self) -> None:
        """Check removing untranslated entries but keeping unchanged ones."""
        posource = """#: prop
msgid "value"
msgstr ""

#: prop2
msgid "value2"
msgstr "value2"
"""
        proptemplate = """prop=value
prop2=value2
"""

        propexpected = """prop2=value2\n"""
        propfile = self.merge2prop(proptemplate, posource, remove_untranslated=True)
        print(propfile)
        assert propfile == propexpected

    def test_merging_blank(self) -> None:
        """We always merge in a blank translation for a blank source."""
        posource = """#: prop
msgctxt "prop"
msgid ""
msgstr "value"

#: prop2
msgctxt "prop2"
msgid ""
msgstr ""
"""
        proptemplate = """prop=
prop2=
"""

        propexpected = """prop=value
prop2=
"""

        propfile = self.merge2prop(proptemplate, posource, remove_untranslated=False)
        print(propfile)
        assert propfile == propexpected
        propfile = self.merge2prop(proptemplate, posource, remove_untranslated=True)
        print(propfile)
        assert propfile == propexpected

    def test_gaia_plurals(self) -> None:
        """Test back conversion of gaia plural units."""
        proptemplate = """
message-multiedit-header={[ plural(n) ]}
message-multiedit-header[zero]=Edit
message-multiedit-header[one]={{ n }} selected
message-multiedit-header[two]={{ n }} selected
message-multiedit-header[few]={{ n }} selected
message-multiedit-header[many]={{ n }} selected
message-multiedit-header[other]={{ n }} selected
"""
        posource = r"""#: message-multiedit-header[zero]
msgctxt "message-multiedit-header[zero]"
msgid "Edit"
msgstr "Redigeer"

#: message-multiedit-header
msgctxt "message-multiedit-header"
msgid "Edit"
msgid_plural "{{ n }} selected"
msgstr[0] "xxxRedigeerxxx"
msgstr[1] "{{ n }} gekies"
msgstr[2] "{{ n }} gekies"
msgstr[3] "{{ n }} gekies"
msgstr[4] "{{ n }} gekies"
msgstr[5] "{{ n }} gekies"
"""
        propexpected = """
message-multiedit-header={[ plural(n) ]}
message-multiedit-header[zero]=Redigeer
message-multiedit-header[one]={{ n }} gekies
message-multiedit-header[two]={{ n }} gekies
message-multiedit-header[few]={{ n }} gekies
message-multiedit-header[many]={{ n }} gekies
message-multiedit-header[other]={{ n }} gekies
"""
        propfile = self.merge2prop(proptemplate, posource, personality="gaia")
        assert propfile == propexpected

    def test_duplicates(self) -> None:
        """Test back conversion of properties with duplicate units."""
        # Test entries with same key and value.
        proptemplate = """
key=value
key=value
"""
        posource = r"""#: key
msgid "value"
msgstr "Waarde"
"""
        propexpected = """
key=Waarde
key=Waarde
"""
        propfile = self.merge2prop(proptemplate, posource, personality="mozilla")
        assert propfile == propexpected

        # Test entries with same key and different value, and single
        # corresponding entry in PO.
        proptemplate = """
key=value
key=another value
"""
        posource = r"""#: key
msgid "value"
msgstr "Waarde"
"""
        propexpected = """
key=Waarde
key=Waarde
"""
        propfile = self.merge2prop(proptemplate, posource, personality="mozilla")
        assert propfile == propexpected

        # Test entries with same key and different value, and two different
        # corresponding entries in PO.
        proptemplate = """
key=value
key=another value
"""
        posource = r"""#: key
msgid "value"
msgstr "Valor"

#: key
msgid "another value"
msgstr "Outro valor"
"""
        propexpected = """
key=Valor
key=Valor
"""
        propfile = self.merge2prop(proptemplate, posource, personality="mozilla")
        assert propfile == propexpected

        # Test entries with same key and different value.
        proptemplate = """
key1=value
key2=value
"""
        posource = r"""#: key1
msgctxt "key1"
msgid "value"
msgstr "Waarde"

#: key2
msgctxt "key2"
msgid "value"
msgstr "Waarde"
"""
        propexpected = """
key1=Waarde
key2=Waarde
"""
        propfile = self.merge2prop(proptemplate, posource, personality="mozilla")
        assert propfile == propexpected

    def test_gwt_plurals(self) -> None:
        """Test back conversion of gwt plural units."""
        proptemplate = """
message-multiedit-header={0,number} selected
message-multiedit-header[none]=Edit
message-multiedit-header[one]={0,number} selected
message-multiedit-header[two]={0,number} selected
message-multiedit-header[few]={0,number} selected
message-multiedit-header[many]={0,number} selected
"""
        posource = r"""#: message-multiedit-header
msgctxt "message-multiedit-header"
msgid "Edit"
msgid_plural "{0,number} selected"
msgstr[0] "Redigeer"
msgstr[1] "{0,number} gekies"
msgstr[2] "{0,number} gekies"
msgstr[3] "{0,number} gekies"
msgstr[4] "{0,number} gekies"
msgstr[5] "{0,number} gekies"
"""
        propexpected = """
message-multiedit-header={0,number} gekies
message-multiedit-header[none]=Redigeer
message-multiedit-header[one]={0,number} gekies
message-multiedit-header[two]={0,number} gekies
message-multiedit-header[few]={0,number} gekies
message-multiedit-header[many]={0,number} gekies
"""
        propfile = self.merge2prop(proptemplate, posource, personality="gwt")
        assert propfile == propexpected

    def test_utf16_with_empty_lines(self) -> None:
        """
        Test that UTF-16 files with empty/whitespace lines don't cause IndexError.

        This is a regression test for GitHub issue where UTF-16 .strings files
        with empty lines or lines containing only whitespace caused an
        IndexError in find_delimiter when processing with DialectStrings.
        """
        # Create a template with UTF-16 BOM and empty lines (common in XCode .strings files)
        proptemplate = b'\xff\xfe\n\x00/\x00*\x00 \x00T\x00e\x00s\x00t\x00 \x00*\x00/\x00\n\x00"\x00t\x00e\x00s\x00t\x00"\x00 \x00=\x00 \x00"\x00"\x00;\x00\n\x00'
        posource = """#: test
msgid "test"
msgstr "Hello"
"""
        # This should not raise an IndexError
        propfile = self.merge2prop(
            proptemplate, posource, personality="strings", encoding="utf-16"
        )
        # Just verify it doesn't crash - the exact output depends on conversion logic
        assert propfile is not None
        assert "test" in propfile


class TestPO2PropCommand(test_convert.TestConvertCommand, TestPO2Prop):
    """Tests running actual po2prop commands on files."""

    convertmodule = po2prop
    defaultoptions = {"progress": "none"}
    expected_options = [
        "-t TEMPLATE, --template=TEMPLATE",
        "--fuzzy",
        "--threshold=PERCENT",
        "--personality=TYPE",
        "--encoding=ENCODING",
        "--removeuntranslated",
        "--nofuzzy",
    ]

    def test_strings_output_uses_strings_personality_by_default(self) -> None:
        """Check .strings output still uses the strings personality by default."""
        self.create_testfile(
            "translations.po",
            """#: greeting
msgid "Hello"
msgstr "Ahoj"
""",
        )
        self.create_testfile(
            "template.strings", '"greeting" = "Hello";\n'.encode("utf-16")
        )

        self.run_command(
            "translations.po", "output.strings", template="template.strings"
        )

        assert self.read_testfile("output.strings").decode("utf-16") == (
            '"greeting" = "Ahoj";\n'
        )

    def test_strings_output_honors_personality_option(self) -> None:
        """Check .strings output passes the personality option through."""
        self.create_testfile(
            "translations.po",
            """#: greeting
msgid "Hello"
msgstr "Ahoj"
""",
        )
        self.create_testfile("template.strings", '"greeting" = "Hello";')

        self.run_command(
            "translations.po",
            "output.strings",
            template="template.strings",
            personality="strings-utf8",
        )

        assert self.read_testfile("output.strings").decode() == (
            '"greeting" = "Ahoj";\n'
        )

    def test_missing_template_exit_status(self, tmp_path, monkeypatch) -> None:
        """Without a template nothing can be converted, so exit with status 1."""
        source = tmp_path / "test.po"
        source.write_text('#: key\nmsgid "a"\nmsgstr "b"\n')
        argv = ["po2prop", "-i", str(source), "-o", str(tmp_path / "test.properties")]
        monkeypatch.setattr(sys, "argv", argv)

        with pytest.raises(SystemExit) as excinfo:
            po2prop.main()

        assert excinfo.value.code == 1
