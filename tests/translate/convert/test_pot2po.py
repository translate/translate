import os
from io import BytesIO

import pytest
from pytest import mark

from translate.convert import pot2po
from translate.storage import po

from . import test_convert


class TestPOT2PO:
    @staticmethod
    def convertpot_raw(potsource, posource=None, **kwargs):
        """Helper that converts pot source to po source without requiring files."""
        potfile = BytesIO(potsource.encode())
        pofile = BytesIO(posource.encode()) if posource else None
        pooutfile = BytesIO()
        pot2po.convertpot(potfile, pooutfile, pofile, **kwargs)
        return pooutfile.getvalue().decode()

    @classmethod
    def convertpot(cls, potsource, posource=None):
        """Helper that converts pot source to po source without requiring files."""
        poout = cls.convertpot_raw(potsource, posource)
        return po.pofile(poout.encode())

    @staticmethod
    def quoted_payloads(block: str) -> list[str]:
        return [
            line[1:-1]
            for line in block.splitlines()
            if line.startswith('"') and line.endswith('"')
        ]

    def test_max_line_length_wraps_quoted_payloads(self) -> None:
        long_text = (
            "This sentence contains enough words to require wrapping in PO output."
        )
        output = self.convertpot_raw(f'msgid "{long_text}"\nmsgstr ""\n', maxlength=24)
        unit_block = output.rsplit("\n\n", 1)[1].split("msgstr", 1)[0]

        assert f'msgid "{long_text}"' not in unit_block
        assert unit_block.startswith('msgid ""\n')
        assert all(len(line) <= 24 for line in self.quoted_payloads(unit_block))

    def test_max_line_length_zero_disables_wrapping(self) -> None:
        long_text = (
            "This sentence contains enough words to require wrapping in PO output."
        )
        output = self.convertpot_raw(f'msgid "{long_text}"\nmsgstr ""\n', maxlength=0)

        assert f'msgid "{long_text}"' in output

    @staticmethod
    def singleunit(pofile):
        """Checks that the pofile contains a single non-header unit, and returns it."""
        assert len(pofile.units) == 2
        assert pofile.units[0].isheader()
        print(pofile.units[1])
        return pofile.units[1]

    def test_convertpot_blank(self) -> None:
        """Checks that the convertpot function is working for a simple file initialisation."""
        potsource = f"""#: simple.label{po.lsep}simple.accesskey\nmsgid "A &hard coded newline.\\n"\nmsgstr ""\n"""
        newpo = self.convertpot(potsource)
        assert str(self.singleunit(newpo)) == potsource

    def test_convertpot_blank_plurals(self) -> None:
        """Checks that the convertpot function is working for initialising plurals correctly."""
        potsource = r"""msgid ""
msgstr""

msgid "%d manual"
msgid_plural "%d manuals"
msgstr[0] ""
msgstr[1] ""
"""
        posource = r"""msgid ""
msgstr""
"Plural-Forms: nplurals=1; plural=0;\n"
"""

        poexpected = r"""msgid "%d manual"
msgid_plural "%d manuals"
msgstr[0] ""
"""
        newpo = self.convertpot(potsource, posource)
        assert str(self.singleunit(newpo)) == poexpected

    def test_merging_simple(self) -> None:
        """Checks that the convertpot function is working for a simple merge."""
        potsource = f"""#: simple.label{po.lsep}simple.accesskey\nmsgid "A &hard coded newline.\\n"\nmsgstr ""\n"""
        posource = f"""#: simple.label{po.lsep}simple.accesskey\nmsgid "A &hard coded newline.\\n"\nmsgstr "&Hart gekoeerde nuwe lyne\\n"\n"""
        newpo = self.convertpot(potsource, posource)
        assert str(self.singleunit(newpo)) == posource

    def test_merging_messages_marked_fuzzy(self) -> None:
        """Test that when we merge PO files with a fuzzy message that it remains fuzzy."""
        potsource = f"""#: simple.label{po.lsep}simple.accesskey\nmsgid "A &hard coded newline.\\n"\nmsgstr ""\n"""
        posource = f"""#: simple.label{po.lsep}simple.accesskey\n#, fuzzy\nmsgid "A &hard coded newline.\\n"\nmsgstr "&Hart gekoeerde nuwe lyne\\n"\n"""
        newpo = self.convertpot(potsource, posource)
        assert str(self.singleunit(newpo)) == posource

    def test_fuzzy_merge_records_previous_msgid(self) -> None:
        """Fuzzy reused translations should retain the old source as previous."""
        potsource = """msgid "too few arguments"\nmsgstr ""\n"""
        posource = """msgid "too many arguments"\nmsgstr "trop d arguments"\n"""
        poexpected = """#, fuzzy
#| msgid "too many arguments"
msgid "too few arguments"
msgstr "trop d arguments"
"""
        newpo = self.convertpot(potsource, posource)
        assert str(self.singleunit(newpo)) == poexpected

    def test_fuzzy_merge_records_previous_context(self) -> None:
        """Fuzzy reused translations should retain the old context as previous."""
        potsource = """msgctxt "new context"\nmsgid "Open"\nmsgstr ""\n"""
        posource = """msgctxt "old context"\nmsgid "Open"\nmsgstr "Ouvrir"\n"""
        poexpected = """#, fuzzy
#| msgctxt "old context"
#| msgid "Open"
msgctxt "new context"
msgid "Open"
msgstr "Ouvrir"
"""
        newpo = self.convertpot(potsource, posource)
        assert str(self.singleunit(newpo)) == poexpected

    def test_merging_plurals_with_fuzzy_matching(self) -> None:
        """Test that when we merge PO files with a fuzzy message that it remains fuzzy."""
        potsource = r"""#: file.cpp:2
msgid "%d manual"
msgid_plural "%d manuals"
msgstr[0] ""
msgstr[1] ""
"""
        posource = r"""#: file.cpp:3
#, fuzzy
msgid "%d manual"
msgid_plural "%d manuals"
msgstr[0] "%d handleiding."
msgstr[1] "%d handleidings."
"""
        # The #: comment and msgid's are different between the pot and the po
        poexpected = r"""#: file.cpp:2
#, fuzzy
msgid "%d manual"
msgid_plural "%d manuals"
msgstr[0] "%d handleiding."
msgstr[1] "%d handleidings."
"""
        newpo = self.convertpot(potsource, posource)
        assert str(self.singleunit(newpo)) == poexpected

    @mark.xfail(reason="Not implemented - review if this is even correct")
    def test_merging_msgid_change(self) -> None:
        """Tests that if the msgid changes but the location stays the same that we merge."""
        potsource = """#: simple.label\n#: simple.accesskey\nmsgid "Its &hard coding a newline.\\n"\nmsgstr ""\n"""
        posource = """#: simple.label\n#: simple.accesskey\nmsgid "A &hard coded newline.\\n"\nmsgstr "&Hart gekoeerde nuwe lyne\\n"\n"""
        poexpected = """#: simple.label\n#: simple.accesskey\n#, fuzzy\nmsgid "Its &hard coding a newline.\\n"\nmsgstr "&Hart gekoeerde nuwe lyne\\n"\n"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        assert str(self.singleunit(newpo)) == poexpected

    def test_merging_location_change(self) -> None:
        """Tests that if the location changes but the msgid stays the same that we merge."""
        potsource = f"""#: new_simple.label{po.lsep}new_simple.accesskey\nmsgid "A &hard coded newline.\\n"\nmsgstr ""\n"""
        posource = f"""#: simple.label{po.lsep}simple.accesskey\nmsgid "A &hard coded newline.\\n"\nmsgstr "&Hart gekoeerde nuwe lyne\\n"\n"""
        poexpected = f"""#: new_simple.label{po.lsep}new_simple.accesskey\nmsgid "A &hard coded newline.\\n"\nmsgstr "&Hart gekoeerde nuwe lyne\\n"\n"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        assert str(self.singleunit(newpo)) == poexpected

    def test_merging_location_and_whitespace_change(self) -> None:
        """
        Test that even if the location changes that if the msgid
        only has whitespace changes we can still merge.
        """
        potsource = f"""#: singlespace.label{po.lsep}singlespace.accesskey\nmsgid "&We have spaces"\nmsgstr ""\n"""
        posource = f"""#: doublespace.label{po.lsep}doublespace.accesskey\nmsgid "&We  have  spaces"\nmsgstr "&One  het  spasies"\n"""
        poexpected = f"""#: singlespace.label{po.lsep}singlespace.accesskey
#, fuzzy
#| msgid "&We  have  spaces"
msgid "&We have spaces"
msgstr "&One  het  spasies"
"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        assert str(self.singleunit(newpo)) == poexpected

    def test_merging_location_ambiguous_with_disambiguous(self) -> None:
        """
        Test that when we have a PO in ambiguous (Gettext form) and merge with
        disamabiguous (KDE comment form) that we don't duplicate the
        location #: comments.
        """
        potsource = (
            """#: location.c:1\nmsgid ""\n"_: location.c:1\\n"\n"Source"\nmsgstr ""\n\n"""
            """#: location.c:10\nmsgid ""\n"_: location.c:10\\n"\n"Source"\nmsgstr ""\n"""
        )
        posource = (
            """#: location.c:1\n#: location.c:10\nmsgid "Source"\nmsgstr "Target"\n\n"""
        )
        poexpected1 = """#: location.c:1
#, fuzzy
#| msgid "Source"
msgid ""
"_: location.c:1\\n"
"Source"
msgstr "Target"
"""
        poexpected2 = """#: location.c:10
#, fuzzy
#| msgid "Source"
msgid ""
"_: location.c:10\\n"
"Source"
msgstr "Target"
"""
        newpo = self.convertpot(potsource, posource)
        print("Expected:\n", poexpected1, "Actual:\n", newpo.units[1])
        assert str(newpo.units[1]) == poexpected1
        assert str(newpo.units[2]) == poexpected2

    @mark.xfail(reason="Not Implemented - needs review")
    def test_merging_accelerator_changes(self) -> None:
        """Test that a change in the accelerator location still allows merging."""
        potsource = """#: someline.c\nmsgid "A&bout"\nmsgstr ""\n"""
        posource = """#: someline.c\nmsgid "&About"\nmsgstr "&Info"\n"""
        poexpected = """#: someline.c\nmsgid "A&bout"\nmsgstr "&Info"\n"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        assert str(self.singleunit(newpo)) == poexpected

    @mark.xfail(reason="Not Implemented - review if this is even correct")
    def test_lines_cut_differently(self) -> None:
        """Checks that the correct formatting is preserved when pot an po lines differ."""
        potsource = (
            """#: simple.label\nmsgid "Line split "\n"differently"\nmsgstr ""\n"""
        )
        posource = """#: simple.label\nmsgid "Line"\n" split differently"\nmsgstr "Lyne verskillend gesny"\n"""
        newpo = self.convertpot(potsource, posource)
        newpounit = self.singleunit(newpo)
        assert str(newpounit) == posource

    def test_merging_automatic_comments_dont_duplicate(self) -> None:
        """Ensure that we can merge #. comments correctly."""
        potsource = """#. Row 35\nmsgid "&About"\nmsgstr ""\n"""
        posource = """#. Row 35\nmsgid "&About"\nmsgstr "&Info"\n"""
        newpo = self.convertpot(potsource, posource)
        newpounit = self.singleunit(newpo)
        assert str(newpounit) == posource

    def test_merging_automatic_comments_new_overrides_old(self) -> None:
        """Ensure that new #. comments override the old comments."""
        potsource = """#. new comment\n#: someline.c\nmsgid "&About"\nmsgstr ""\n"""
        posource = """#. old comment\n#: someline.c\nmsgid "&About"\nmsgstr "&Info"\n"""
        poexpected = (
            """#. new comment\n#: someline.c\nmsgid "&About"\nmsgstr "&Info"\n"""
        )
        newpo = self.convertpot(potsource, posource)
        newpounit = self.singleunit(newpo)
        assert str(newpounit) == poexpected

    def test_merging_comments_with_blank_comment_lines(self) -> None:
        """Test that when we merge a comment that has a blank line we keep the blank line."""
        potsource = """#: someline.c\nmsgid "About"\nmsgstr ""\n"""
        posource = """# comment1\n#\n# comment2\n#: someline.c\nmsgid "About"\nmsgstr "Omtrent"\n"""
        poexpected = posource
        newpo = self.convertpot(potsource, posource)
        newpounit = self.singleunit(newpo)
        assert str(newpounit) == poexpected

    def test_empty_commentlines(self) -> None:
        potsource = """#: paneSecurity.title
msgid "Security"
msgstr ""
"""
        posource = """# - Contributor(s):
# -
# - Alternatively, the
# -
#: paneSecurity.title
msgid "Security"
msgstr "Sekuriteit"
"""
        poexpected = posource
        newpo = self.convertpot(potsource, posource)
        newpounit = self.singleunit(newpo)
        print("expected")
        print(poexpected)
        print("got:")
        print(str(newpounit))
        assert str(newpounit) == poexpected

    def test_merging_msgidcomments(self) -> None:
        """Ensure that we can merge msgidcomments messages."""
        potsource = r"""#: window.width
msgid ""
"_: Do not translate this.\n"
"36em"
msgstr ""
"""
        posource = r"""#: window.width
msgid ""
"_: Do not translate this.\n"
"36em"
msgstr "36em"
"""
        newpo = self.convertpot(potsource, posource)
        newpounit = self.singleunit(newpo)
        assert str(newpounit) == posource

    def test_merging_msgid_with_msgidcomment(self) -> None:
        """Test that we can merge an otherwise identical string that has a different msgid."""
        potsource = r"""#: pref.certs.title
msgid ""
"_: pref.certs.title\n"
"Certificates"
msgstr ""

#: certs.label
msgid ""
"_: certs.label\n"
"Certificates"
msgstr ""
"""
        posource = r"""#: pref.certs.title
msgid ""
"_: pref.certs.title\n"
"Certificates"
msgstr ""

#: certs.label
msgid ""
"_: certs.label\n"
"Certificates"
msgstr "Sertifikate"
"""
        expected = r"""#: pref.certs.title
#, fuzzy
#| msgid "Certificates"
msgid ""
"_: pref.certs.title\n"
"Certificates"
msgstr "Sertifikate"
"""
        newpo = self.convertpot(potsource, posource)
        newpounit = newpo.units[1]
        assert str(newpounit) == expected

    def test_merging_plurals(self) -> None:
        """Ensure that we can merge plural messages."""
        potsource = """msgid "One"\nmsgid_plural "Two"\nmsgstr[0] ""\nmsgstr[1] ""\n"""
        posource = """msgid "One"\nmsgid_plural "Two"\nmsgstr[0] "Een"\nmsgstr[1] "Twee"\nmsgstr[2] "Drie"\n"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        newpounit = self.singleunit(newpo)
        assert str(newpounit) == posource

    def test_merging_obsoleting_messages(self) -> None:
        """Check that we obsolete messages no longer present in the new file."""
        # add empty msgid line to help factory identify format
        potsource = 'msgid ""\nmsgstr ""\n'
        posource = '# Some comment\n#. Extracted comment\n#: obsoleteme:10\nmsgid "One"\nmsgstr "Een"\n'
        expected = '# Some comment\n#~ msgid "One"\n#~ msgstr "Een"\n'
        newpo = self.convertpot(potsource, posource)
        print(bytes(newpo))
        newpounit = self.singleunit(newpo)
        assert str(newpounit) == expected

    def test_not_obsoleting_empty_messages(self) -> None:
        """Check that we don't obsolete (and keep) untranslated messages."""
        # add empty msgid line to help factory identify format
        potsource = 'msgid ""\nmsgstr ""\n'
        posource = '#: obsoleteme:10\nmsgid "One"\nmsgstr ""\n'
        newpo = self.convertpot(potsource, posource)
        print(bytes(newpo))
        # We should only have the header
        assert len(newpo.units) == 1

    def test_merging_new_before_obsolete(self) -> None:
        """Test to check that we place new blank message before obsolete messages."""
        potsource = """#: newline.c\nmsgid "&About"\nmsgstr ""\n"""
        posource = """#~ msgid "Old"\n#~ msgstr "Oud"\n"""
        newpo = self.convertpot(potsource, posource)
        assert len(newpo.units) == 3
        assert newpo.units[0].isheader()
        assert newpo.units[2].isobsolete()
        assert str(newpo.units[1]) == potsource
        assert str(newpo.units[2]) == posource

        # Now test with real units present in posource
        posource2 = """msgid "Old"\nmsgstr "Oud"\n"""
        newpo = self.convertpot(potsource, posource2)
        assert len(newpo.units) == 3
        assert newpo.units[0].isheader()
        assert newpo.units[2].isobsolete()
        assert str(newpo.units[1]) == potsource
        assert str(newpo.units[2]) == posource

    def test_merging_resurrect_obsolete_messages(self) -> None:
        """Check that we can reuse old obsolete messages if the message comes back."""
        potsource = """#: resurrect.c\nmsgid "&About"\nmsgstr ""\n"""
        posource = """#~ msgid "&About"\n#~ msgstr "&Omtrent"\n"""
        expected = """#: resurrect.c\nmsgid "&About"\nmsgstr "&Omtrent"\n"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        assert len(newpo.units) == 2
        assert newpo.units[0].isheader()
        newpounit = self.singleunit(newpo)
        assert str(newpounit) == expected

    def test_merging_resurrect_obsolete_messages_into_msgidcomment(self) -> None:
        """Check that we can reuse old obsolete messages even if the recipient has a msgidcomment."""
        potsource = (
            """#: resurrect1.c\nmsgid "About"\nmsgstr ""\n\n"""
            """#: resurrect2.c\nmsgid ""\n"_: resurrect2.c\\n"\n"About"\nmsgstr ""\n"""
        )
        posource = """#~ msgid "About"\n#~ msgstr "Omtrent"\n"""
        expected1 = """#: resurrect1.c\nmsgid "About"\nmsgstr "Omtrent"\n"""
        expected2 = """#: resurrect2.c
#, fuzzy
#| msgid "About"
msgid ""
"_: resurrect2.c\\n"
"About"
msgstr "Omtrent"
"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        assert len(newpo.units) == 3
        assert newpo.units[0].isheader()
        assert str(newpo.units[1]) == expected1
        assert str(newpo.units[2]) == expected2

    def test_header_initialisation(self) -> None:
        """Test to check that we initialise the header correctly."""
        potsource = r"""#, fuzzy
msgid ""
msgstr ""
"Project-Id-Version: PACKAGE VERSION\n"
"Report-Msgid-Bugs-To: new@example.com\n"
"POT-Creation-Date: 2006-11-11 11:11+0000\n"
"PO-Revision-Date: YEAR-MO-DA HO:MI+ZONE\n"
"Last-Translator: FULL NAME <EMAIL@ADDRESS>\n"
"Language-Team: LANGUAGE <LL@li.org>\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Content-Transfer-Encoding: 8bit\n"
"Plural-Forms: nplurals=INTEGER; plural=EXPRESSION;\n"
"X-Generator: Translate Toolkit 0.10rc2\n"
"""
        posource = r"""msgid ""
msgstr ""
"Project-Id-Version: Pootle 0.10\n"
"Report-Msgid-Bugs-To: old@example.com\n"
"POT-Creation-Date: 2006-01-01 01:01+0100\n"
"PO-Revision-Date: 2006-09-09 09:09+0900\n"
"Last-Translator: Joe Translate <joe@example.com>\n"
"Language-Team: Pig Latin <piglatin@example.com>\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Content-Transfer-Encoding: 8bit\n"
"Plural-Forms: nplurals=2; plural=(n != 1);\n"
"X-Generator: Translate Toolkit 0.9\n"
"""
        expected = r"""msgid ""
msgstr ""
"Project-Id-Version: Pootle 0.10\n"
"Report-Msgid-Bugs-To: new@example.com\n"
"POT-Creation-Date: 2006-11-11 11:11+0000\n"
"PO-Revision-Date: 2006-09-09 09:09+0900\n"
"Last-Translator: Joe Translate <joe@example.com>\n"
"Language-Team: Pig Latin <piglatin@example.com>\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Content-Transfer-Encoding: 8bit\n"
"Plural-Forms: nplurals=2; plural=(n != 1);\n"
"X-Generator: Translate Toolkit 0.10rc2\n"
"""
        newpo = self.convertpot(potsource, posource)
        print(f"Output Header:\n{newpo}")
        print(f"Expected Header:\n{expected}")
        assert bytes(newpo).decode("utf-8") == expected

    def test_header_initialisation_preserves_template_order(self) -> None:
        """Existing PO headers keep their order when merged with a POT header."""
        potsource = r"""msgid ""
msgstr ""
"Project-Id-Version: PACKAGE VERSION\n"
"Report-Msgid-Bugs-To: new@example.com\n"
"POT-Creation-Date: 2006-11-11 11:11+0000\n"
"PO-Revision-Date: YEAR-MO-DA HO:MI+ZONE\n"
"Last-Translator: FULL NAME <EMAIL@ADDRESS>\n"
"Language-Team: LANGUAGE <LL@li.org>\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Content-Transfer-Encoding: 8bit\n"
"Plural-Forms: nplurals=INTEGER; plural=EXPRESSION;\n"
"X-Generator: Translate Toolkit 0.10rc2\n"
"""
        posource = r"""msgid ""
msgstr ""
"Language-Team: Pig Latin <piglatin@example.com>\n"
"Project-Id-Version: Pootle 0.10\n"
"POT-Creation-Date: 2006-01-01 01:01+0100\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Report-Msgid-Bugs-To: old@example.com\n"
"PO-Revision-Date: 2006-09-09 09:09+0900\n"
"Content-Transfer-Encoding: 8bit\n"
"Last-Translator: Joe Translate <joe@example.com>\n"
"Plural-Forms: nplurals=2; plural=(n != 1);\n"
"X-Generator: Translate Toolkit 0.9\n"
"""
        expected = r"""msgid ""
msgstr ""
"Language-Team: Pig Latin <piglatin@example.com>\n"
"Project-Id-Version: Pootle 0.10\n"
"POT-Creation-Date: 2006-11-11 11:11+0000\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Report-Msgid-Bugs-To: new@example.com\n"
"PO-Revision-Date: 2006-09-09 09:09+0900\n"
"Content-Transfer-Encoding: 8bit\n"
"Last-Translator: Joe Translate <joe@example.com>\n"
"Plural-Forms: nplurals=2; plural=(n != 1);\n"
"X-Generator: Translate Toolkit 0.10rc2\n"
"""
        newpo = self.convertpot(potsource, posource)

        assert bytes(newpo).decode("utf-8") == expected

    def test_merging_comments(self) -> None:
        """Test that we can merge comments correctly."""
        potsource = """#. Don't do it!\n#: file.py:1\nmsgid "One"\nmsgstr ""\n"""
        posource = """#. Don't do it!\n#: file.py:2\nmsgid "One"\nmsgstr "Een"\n"""
        poexpected = """#. Don't do it!\n#: file.py:1\nmsgid "One"\nmsgstr "Een"\n"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        newpounit = self.singleunit(newpo)
        assert str(newpounit) == poexpected

    def test_merging_typecomments(self) -> None:
        """Test that we can merge with typecomments."""
        potsource = """#: file.c:1\n#, c-format\nmsgid "%d pipes"\nmsgstr ""\n"""
        posource = """#: file.c:2\nmsgid "%d pipes"\nmsgstr "%d pype"\n"""
        poexpected = (
            """#: file.c:1\n#, c-format\nmsgid "%d pipes"\nmsgstr "%d pype"\n"""
        )
        newpo = self.convertpot(potsource, posource)
        newpounit = self.singleunit(newpo)
        print(newpounit)
        assert str(newpounit) == poexpected

        potsource = """#: file.c:1\n#, c-format\nmsgid "%d computers"\nmsgstr ""\n"""
        posource = """#: file.c:2\n#, c-format\nmsgid "%s computers "\nmsgstr "%s-rekenaars"\n"""
        poexpected = """#: file.c:1
#, c-format, fuzzy
#| msgid "%s computers "
msgid "%d computers"
msgstr "%s-rekenaars"
"""
        newpo = self.convertpot(potsource, posource)
        newpounit = self.singleunit(newpo)
        assert newpounit.isfuzzy()
        assert newpounit.hastypecomment("c-format")
        assert bytes(newpo).decode().split("\n\n", 1)[1] == poexpected

    def test_msgctxt(self) -> None:
        """Test that msgctxt is migrated correctly."""
        potsource = """
#: something.h:5
msgctxt "context1"
msgid "text"
msgstr ""

#: something.h:6
msgctxt "context2"
msgid "text"
msgstr ""
"""
        posource = """
#: something.h:3
msgctxt "context0"
msgid "text"
msgstr "teks"

#: something.h:4
msgctxt "context1"
msgid "text"
msgstr "sms"
"""
        poexpected = """
#: something.h:5
msgctxt "context1"
msgid "text"
msgstr "sms"

#: something.h:6
#, fuzzy
#| msgctxt "context0"
#| msgid "text"
msgctxt "context2"
msgid "text"
msgstr "teks"
"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        assert poexpected in bytes(newpo).decode("utf-8")

    def test_msgctxt_multiline(self) -> None:
        """Test multiline msgctxt fields."""
        pot_source = r"""#. |1MV
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_21\n"
"LngText.text"
msgid "Computing space requirements"
msgstr ""
"""

        po_source = r"""#. |1MV
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_21\n"
"LngText.text"
msgid "Computing space requirements"
msgstr "A szükséges lemezterület kiszámítása"
"""

        new_po = self.convertpot(pot_source, po_source)
        assert new_po.units[0].isheader()
        unit = new_po.units[1]
        assert not unit.isfuzzy()
        assert po_source == str(unit)

    def test_msgid_merge_on_location(self) -> None:
        """Tests that unit merges rely on location-based matching."""
        pot_source = r"""
msgid ""
msgstr ""
"X-Merge-On: location\n"

#. $:am
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_11\n"
"LngText.text"
msgid "Computing space requirements"
msgstr ""

#. NjJ3
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_12\n"
"LngText.text"
msgid "Computing space requirements"
msgstr ""
"""

        po_source = r"""
#. $:am
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_11\n"
"LngText.text"
msgid "Computing space requirements"
msgstr "A szükséges lemezterület kiszámítása"

#. NjJ3
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_12\n"
"LngText.text"
msgid "Computing space requirements"
msgstr "A szükséges lemezterület kiszámítása"
"""

        new_po = self.convertpot(pot_source, po_source)

        assert len(new_po.units) == 3
        assert new_po.units[0].isheader()

        assert not new_po.units[1].isfuzzy()
        assert new_po.units[2].isfuzzy()

    def test_msgid_merge_on_id(self) -> None:
        """Tests that unit merges rely on location-based matching."""
        pot_source = r"""
msgid ""
msgstr ""
"X-Merge-On: id\n"

#. $:am
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_11\n"
"LngText.text"
msgid "Computing space requirements"
msgstr ""

#. NjJ3
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_12\n"
"LngText.text"
msgid "Computing space requirements"
msgstr ""
"""
        pot_source_noheader = r"""
#. $:am
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_11\n"
"LngText.text"
msgid "Computing space requirements"
msgstr ""

#. NjJ3
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_12\n"
"LngText.text"
msgid "Computing space requirements"
msgstr ""
"""

        po_source = r"""
#. $:am
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_11\n"
"LngText.text"
msgid "Computing space requirements"
msgstr "A szükséges lemezterület kiszámítása"

#. NjJ3
#: ActionTe.ulf
msgctxt ""
"ActionTe.ulf\n"
"OOO_ACTIONTEXT_12\n"
"LngText.text"
msgid "Computing space requirements"
msgstr "A szükséges lemezterület kiszámítása"
"""

        for pot in (pot_source, pot_source_noheader):
            new_po = self.convertpot(pot, po_source)

            assert len(new_po.units) == 3
            assert new_po.units[0].isheader()

            assert not new_po.units[1].isfuzzy()
            assert not new_po.units[2].isfuzzy()

    def test_empty_msgid(self) -> None:
        """Test that we handle empty msgids correctly."""
        # TODO: this test will fail if we don't have the gettext location
        # comment in the pot file
        potsource = '#: file:1\nmsgctxt "bla"\nmsgid ""\nmsgstr ""\n'
        posource = r"""
msgid ""
"Project-Id-Version: Pootle 0.10\n"
msgstr ""

msgctxt "bla"
msgid ""
msgstr "trans"
"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        assert len(newpo.units) == 2
        assert newpo.units[0].isheader()
        unit = newpo.units[1]
        assert unit.source == ""
        assert unit.getid() == "bla\04"
        assert unit.target == "trans"
        assert not unit.isfuzzy()

    def test_migrate_msgidcomment_to_msgctxt(self) -> None:
        """
        Test that we migrate correctly from msgidcomments to msgctxt.

        This is needed for our move away from using msgidcomments for mozilla.
        """
        potsource = r"""
msgid ""
msgstr ""
"X-Accelerator-Marker: &\n"
"X-Merge-On: location\n"


#: bla
msgctxt "bla"
msgid ""
msgstr ""
"""
        posource = r"""
msgid ""
msgstr ""
"Project-Id-Version: Pootle 0.10\n"
"X-Accelerator-Marker: &\n"


#: bla
msgid ""
"_: bla\n"
msgstr "trans"
"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        assert len(newpo.units) == 2
        assert newpo.units[0].isheader()
        unit = newpo.units[1]
        assert unit.source == ""
        assert unit.getid() == "bla\04"
        assert unit.target == "trans"
        assert not unit.isfuzzy()

    def test_obsolete_msgctxt(self) -> None:
        """Test that obsolete units' msgctxt is preserved."""
        potsource = 'msgctxt "newContext"\nmsgid "First unit"\nmsgstr ""'
        posource = """
msgctxt "newContext"
msgid "First unit"
msgstr "Eerste eenheid"

#~ msgctxt "context"
#~ msgid "Old unit"
#~ msgstr "Ou eenheid1"

#~ msgctxt "context2"
#~ msgid "Old unit"
#~ msgstr "Ou eenheid2"

#~ msgid "Old unit"
#~ msgstr "Ou eenheid3"
"""
        newpo = self.convertpot(potsource, posource)
        print(newpo)
        assert len(newpo.units) == 5
        assert newpo.units[1].getcontext() == "newContext"
        # Search in unit string, because obsolete units can't return a context
        assert 'msgctxt "context"' in str(newpo.units[2])
        assert 'msgctxt "context2"' in str(newpo.units[3])

    def test_small_strings(self) -> None:
        """
        Test that units with small source strings are not incorrectly
        populated by means of fuzzy matching.
        """
        potsource = r"""#, fuzzy
msgid ""
msgstr ""
"Project-Id-Version: PACKAGE VERSION\n"
"Report-Msgid-Bugs-To: new@example.com\n"
"POT-Creation-Date: 2006-11-11 11:11+0000\n"
"PO-Revision-Date: YEAR-MO-DA HO:MI+ZONE\n"
"Last-Translator: FULL NAME <EMAIL@ADDRESS>\n"
"Language-Team: LANGUAGE <LL@li.org>\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Content-Transfer-Encoding: 8bit\n"
"Plural-Forms: nplurals=INTEGER; plural=EXPRESSION;\n"
"X-Accelerator-Marker: &\n"
"X-Generator: Translate Toolkit 0.10rc2\n"
"X-Merge-On: location\n"

#: new_disassociated_mozilla_accesskey
msgid "R"
msgstr ""
"""
        posource = r"""msgid ""
msgstr ""
"Project-Id-Version: Pootle 0.10\n"
"Report-Msgid-Bugs-To: old@example.com\n"
"POT-Creation-Date: 2006-01-01 01:01+0100\n"
"PO-Revision-Date: 2006-09-09 09:09+0900\n"
"Last-Translator: Joe Translate <joe@example.com>\n"
"Language-Team: Pig Latin <piglatin@example.com>\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Content-Transfer-Encoding: 8bit\n"
"Plural-Forms: nplurals=2; plural=(n != 1);\n"
"X-Generator: Translate Toolkit 0.9\n"
"X-Accelerator-Marker: &\n"

#: old_disassociated_mozilla_accesskey
msgid "R"
msgstr "S"
"""
        expected = r"""msgid ""
msgstr ""
"Project-Id-Version: Pootle 0.10\n"
"Report-Msgid-Bugs-To: new@example.com\n"
"POT-Creation-Date: 2006-11-11 11:11+0000\n"
"PO-Revision-Date: 2006-09-09 09:09+0900\n"
"Last-Translator: Joe Translate <joe@example.com>\n"
"Language-Team: Pig Latin <piglatin@example.com>\n"
"MIME-Version: 1.0\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Content-Transfer-Encoding: 8bit\n"
"Plural-Forms: nplurals=2; plural=(n != 1);\n"
"X-Generator: Translate Toolkit 0.10rc2\n"
"X-Accelerator-Marker: &\n"
"X-Merge-On: location\n"

#: new_disassociated_mozilla_accesskey
msgid "R"
msgstr ""
"""
        newpo = self.convertpot(potsource, posource)
        print(f"Output:\n{newpo}")
        print(f"Expected:\n{expected}")
        assert bytes(newpo).decode("utf-8") == expected


class TestPOT2POCommand(test_convert.TestConvertCommand, TestPOT2PO):
    """Tests running actual pot2po commands on files."""

    convertmodule = pot2po

    expected_options = [
        "-t TEMPLATE, --template=TEMPLATE",
        "-P, --pot",
        "-m MAXLENGTH, --maxlinelength=MAXLENGTH",
        "--tm",
        "-s MIN_SIMILARITY, --similarity=MIN_SIMILARITY",
        "--nofuzzymatching",
        "--multilang",
    ]

    def test_multilang_directory_and_lc_messages(self) -> None:
        """Update multiple POT files across multiple language subdirectories."""
        self.create_testfile(
            "pot/messages.pot",
            'msgid "Hello"\nmsgstr ""\n\nmsgid "New message"\nmsgstr ""\n',
        )
        self.create_testfile(
            "pot/nested/extra.pot",
            'msgid "Extra"\nmsgstr ""\n',
        )
        # Direct language layout: locales/de/
        self.create_testfile(
            "locales/de/messages.po",
            'msgid "Hello"\nmsgstr "Hallo"\n\nmsgid "Old"\nmsgstr "Alt"\n',
        )
        self.create_testfile(
            "locales/de/nested/extra.po",
            'msgid "Extra"\nmsgstr "Zusatz"\n',
        )
        # Standard gettext/pybabel layout: locales/fr/LC_MESSAGES/
        self.create_testfile(
            "locales/fr/LC_MESSAGES/messages.po",
            'msgid "Hello"\nmsgstr "Bonjour"\n',
        )
        # Unrelated directory without PO files should be ignored
        self.create_testfile("locales/notes/readme.txt", "ignore me")

        self.run_command(
            "--multilang",
            "-i",
            "pot",
            "-t",
            "locales",
            "-o",
            "locales",
        )

        de_messages = po.pofile(self.read_testfile("locales/de/messages.po"))
        assert de_messages.findunit("Hello").target == "Hallo"
        assert de_messages.findunit("New message").target == ""
        assert any(u.isobsolete() and u.source == "Old" for u in de_messages.units)

        de_extra = po.pofile(self.read_testfile("locales/de/nested/extra.po"))
        assert de_extra.findunit("Extra").target == "Zusatz"

        fr_messages = po.pofile(
            self.read_testfile("locales/fr/LC_MESSAGES/messages.po")
        )
        assert fr_messages.findunit("Hello").target == "Bonjour"
        assert fr_messages.findunit("New message").target == ""

        # Missing PO file for an existing language should be initialized
        fr_extra = po.pofile(
            self.read_testfile("locales/fr/LC_MESSAGES/nested/extra.po")
        )
        assert fr_extra.findunit("Extra").target == ""

        # Unrelated directory should not receive generated PO files
        assert not os.path.exists(self.get_testfilename("locales/notes/messages.po"))

    def test_multilang_single_pot_separate_output(self) -> None:
        """Update a single POT file across languages into a new output directory."""
        self.create_testfile(
            "messages.pot",
            'msgid "Save"\nmsgstr ""\n\nmsgid "Cancel"\nmsgstr ""\n',
        )
        self.create_testfile(
            "old_locales/de/LC_MESSAGES/messages.po",
            'msgid "Save"\nmsgstr "Speichern"\n',
        )
        self.create_testfile(
            "old_locales/es/LC_MESSAGES/messages.po",
            'msgid "Save"\nmsgstr "Guardar"\n',
        )

        self.run_command(
            "--multilang",
            "-i",
            "messages.pot",
            "-t",
            "old_locales",
            "-o",
            "new_locales",
        )

        de_po = po.pofile(self.read_testfile("new_locales/de/LC_MESSAGES/messages.po"))
        assert de_po.findunit("Save").target == "Speichern"
        assert de_po.findunit("Cancel").target == ""

        es_po = po.pofile(self.read_testfile("new_locales/es/LC_MESSAGES/messages.po"))
        assert es_po.findunit("Save").target == "Guardar"
        assert es_po.findunit("Cancel").target == ""

    def test_multilang_exclude_and_without_template(self) -> None:
        """Initialize languages in an existing output directory while honoring -x."""
        self.create_testfile("pot/app.pot", 'msgid "Open"\nmsgstr ""\n')
        self.create_testfile("locales/de/app.po", 'msgid "Open"\nmsgstr "Old"\n')
        self.create_testfile("locales/skip/app.po", 'msgid "Open"\nmsgstr "Skip"\n')

        self.run_command(
            "--multilang",
            "-x",
            "skip",
            "-i",
            "pot",
            "-o",
            "locales",
        )

        de_po = po.pofile(self.read_testfile("locales/de/app.po"))
        assert de_po.findunit("Open").target == ""

        # Excluded directory must remain untouched
        skip_po = po.pofile(self.read_testfile("locales/skip/app.po"))
        assert skip_po.findunit("Open").target == "Skip"

    def test_multilang_errors_on_missing_languages(self) -> None:
        """Error cleanly when no language subdirectories are found."""
        self.create_testfile("pot/app.pot", 'msgid "Open"\nmsgstr ""\n')
        os.makedirs(self.get_testfilename("empty_locales"))

        with pytest.raises(SystemExit):
            self.run_command(
                "--multilang",
                "-i",
                "pot",
                "-t",
                "empty_locales",
                "-o",
                "empty_locales",
            )

    def test_multilang_errors_on_file_template(self) -> None:
        """Error cleanly when template is a file instead of a directory."""
        self.create_testfile("pot/app.pot", 'msgid "Open"\nmsgstr ""\n')
        self.create_testfile("single.po", 'msgid "Open"\nmsgstr "Offen"\n')

        with pytest.raises(SystemExit):
            self.run_command(
                "--multilang",
                "-i",
                "pot",
                "-t",
                "single.po",
                "-o",
                "out_locales",
            )
