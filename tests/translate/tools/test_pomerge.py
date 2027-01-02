from io import BytesIO

import pytest
from pytest import mark

from translate.storage import po, pypo, xliff
from translate.tools import pomerge


def test_str2bool() -> None:
    """Test the str2bool function."""
    assert pomerge.str2bool("yes")
    assert pomerge.str2bool("true")
    assert pomerge.str2bool("1")
    assert not pomerge.str2bool("no")
    assert not pomerge.str2bool("false")
    assert not pomerge.str2bool("0")
    with pytest.raises(ValueError):
        pomerge.str2bool("2")


class TestPOMerge:
    xliffskeleton = """<?xml version="1.0" ?>
<xliff version="1.1" xmlns="urn:oasis:names:tc:xliff:document:1.1">
  <file original="filename.po" source-language="en-US" datatype="po">
    <body>
        %s
    </body>
  </file>
</xliff>"""

    @staticmethod
    def mergestore(
        templatesource,
        inputsource,
        mergeblanks="yes",
        mergefuzzy="yes",
        mergecomments="yes",
        keep_missing=False,
    ):
        """Merges the sources of the given files and returns a new pofile object."""
        templatefile = BytesIO(templatesource.encode())
        inputfile = BytesIO(inputsource.encode())
        outputfile = BytesIO()
        assert pomerge.mergestore(
            inputfile,
            outputfile,
            templatefile,
            mergeblanks=mergeblanks,
            mergefuzzy=mergefuzzy,
            mergecomments=mergecomments,
            keep_missing=keep_missing,
        )
        outputpostring = outputfile.getvalue()
        return po.pofile(outputpostring)

    @staticmethod
    def mergexliff(
        templatesource,
        inputsource,
        mergeblanks="yes",
        mergefuzzy="yes",
        mergecomments="yes",
    ):
        """Merges the sources of the given files and returns a new xlifffile object."""
        templatefile = BytesIO(templatesource.encode())
        inputfile = BytesIO(inputsource.encode())
        outputfile = BytesIO()
        assert pomerge.mergestore(
            inputfile,
            outputfile,
            templatefile,
            mergeblanks=mergeblanks,
            mergefuzzy=mergefuzzy,
            mergecomments=mergecomments,
        )
        outputxliffstring = outputfile.getvalue()
        print("Generated XML:")
        print(outputxliffstring)
        return xliff.xlifffile(outputxliffstring)

    @staticmethod
    def countunits(pofile):
        """Returns the number of non-header items."""
        if pofile.units[0].isheader():
            return len(pofile.units) - 1
        return len(pofile.units)

    def singleunit(self, pofile):
        """Checks that the pofile contains a single non-header unit, and returns it."""
        assert self.countunits(pofile) == 1
        return pofile.units[-1]

    def test_mergesore_bad_data(self) -> None:
        """Test that we catch bad options sent to mergestore."""
        templatefile = BytesIO(b"")
        inputfile = BytesIO(b"")
        outputfile = BytesIO()
        with pytest.raises(ValueError):
            pomerge.mergestore(inputfile, outputfile, templatefile, mergeblanks="yay")
        with pytest.raises(ValueError):
            pomerge.mergestore(inputfile, outputfile, templatefile, mergecomments="yay")

    def test_simplemerge(self) -> None:
        """Checks that a simple po entry merges OK."""
        templatepo = """#: simple.test\nmsgid "Simple String"\nmsgstr ""\n"""
        inputpo = """#: simple.test\nmsgid "Simple String"\nmsgstr "Dimpled Ring"\n"""
        pofile = self.mergestore(templatepo, inputpo)
        pounit = self.singleunit(pofile)
        assert pounit.source == "Simple String"
        assert pounit.target == "Dimpled Ring"

    def test_simplemerge_no_locations(self) -> None:
        """Checks that a simple po entry merges OK."""
        templatepo = '''msgid "Simple String"
msgstr ""'''
        inputpo = '''msgid "Simple String"
msgstr "Dimpled Ring"'''
        pofile = self.mergestore(templatepo, inputpo)
        pounit = self.singleunit(pofile)
        assert pounit.source == "Simple String"
        assert pounit.target == "Dimpled Ring"

    def test_replacemerge(self) -> None:
        """Checks that a simple po entry merges OK."""
        templatepo = (
            """#: simple.test\nmsgid "Simple String"\nmsgstr "Dimpled Ring"\n"""
        )
        inputpo = """#: simple.test\nmsgid "Simple String"\nmsgstr "Dimpled King"\n"""
        pofile = self.mergestore(templatepo, inputpo)
        pounit = self.singleunit(pofile)
        assert pounit.source == "Simple String"
        assert pounit.target == "Dimpled King"

    def test_merging_blanks(self) -> None:
        """By default we will merge blanks, but we can also override that."""
        templatepo = (
            """#: simple.test\nmsgid "Simple String"\nmsgstr "Dimpled Ring"\n"""
        )
        inputpo = """#: simple.test\nmsgid "Simple String"\nmsgstr ""\n"""
        pofile = self.mergestore(templatepo, inputpo)
        pounit = self.singleunit(pofile)
        assert pounit.source == "Simple String"
        assert pounit.target == ""
        pofile = self.mergestore(templatepo, inputpo, mergeblanks="no")
        pounit = self.singleunit(pofile)
        assert pounit.source == "Simple String"
        assert pounit.target == "Dimpled Ring"

    def test_merging_fuzzies(self) -> None:
        """By default we will merge fuzzies, but can can also override that."""
        templatepo = (
            """#: simple.test\nmsgid "Simple String"\nmsgstr "Dimpled Ring"\n"""
        )
        inputpo = """#: simple.test\n#, fuzzy\nmsgid "Simple String"\nmsgstr "changed fish"\n"""
        pofile = self.mergestore(templatepo, inputpo)
        pounit = self.singleunit(pofile)
        assert pounit.source == "Simple String"
        assert pounit.target == "changed fish"
        assert pounit.isfuzzy()
        pofile = self.mergestore(templatepo, inputpo, mergefuzzy="no")
        pounit = self.singleunit(pofile)
        assert pounit.source == "Simple String"
        assert pounit.target == "Dimpled Ring"
        assert not pounit.isfuzzy()

    def test_merging_fuzzy_preserves_previous_msgid(self) -> None:
        """Merging a fuzzy snippet should preserve its previous source metadata."""
        templatepo = """msgid "too few arguments"\nmsgstr ""\n"""
        inputpo = """#, fuzzy
#| msgid "too many arguments"
msgid "too few arguments"
msgstr "trop d arguments"
"""
        pofile = self.mergestore(templatepo, inputpo)
        assert bytes(pofile).decode("utf-8") == inputpo

    def test_merging_locations(self) -> None:
        """
        Check that locations on separate lines are output in Gettext form
        of all on one line.
        """
        templatepo = (
            """#: location.c:1\n#: location.c:2\nmsgid "Simple String"\nmsgstr ""\n"""
        )
        inputpo = """#: location.c:1\n#: location.c:2\nmsgid "Simple String"\nmsgstr "Dimpled Ring"\n"""
        expectedpo = f"""#: location.c:1{po.lsep}location.c:2\nmsgid "Simple String"\nmsgstr "Dimpled Ring"\n"""
        pofile = self.mergestore(templatepo, inputpo)
        print(pofile)
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_unit_missing_in_template_with_locations(self) -> None:
        """If the unit is missing in the template we should raise an error."""
        templatepo = '''#: location.c:1
msgid "Simple String"
msgstr ""'''
        inputpo = '''#: location.c:1
msgid "Simple String"
msgstr "Dimpled Ring"

#: location.c:1
msgid "Extra string"
msgstr "Perplexa ring"'''
        expectedpo = """#: location.c:1
msgid "Simple String"
msgstr "Dimpled Ring"
"""
        pofile = self.mergestore(templatepo, inputpo)
        print(pofile)
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_unit_missing_in_template_no_locations(self) -> None:
        """If the unit is missing in the template we should raise an error."""
        templatepo = '''msgid "Simple String"
msgstr ""'''
        inputpo = '''msgid "Simple String"
msgstr "Dimpled Ring"

msgid "Extra string"
msgstr "Perplexa ring"'''
        expectedpo = """msgid "Simple String"
msgstr "Dimpled Ring"
"""
        pofile = self.mergestore(templatepo, inputpo)
        print(pofile)
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_keep_missing_translations_as_obsolete(self) -> None:
        template = 'msgctxt "verb"\nmsgid "Open"\nmsgstr ""\n'
        snippet = """msgctxt "status"
msgid "Open"
msgstr "Ouvert"

msgctxt "verb"
msgid "Open"
msgstr "Ouvrir"
"""
        output = self.mergestore(template, snippet, keep_missing=True)
        active, obsolete = output.units
        assert active.target == "Ouvrir"
        assert not active.isobsolete()
        assert obsolete.isobsolete()
        assert obsolete.getcontext() == "status"
        assert obsolete.target == "Ouvert"

        repeated = self.mergestore(bytes(output).decode(), snippet, keep_missing=True)
        assert bytes(repeated) == bytes(output)

    @pytest.mark.parametrize("comments", ["yes", "no"])
    @pytest.mark.parametrize("context", ["", 'msgctxt "Menu: "\n'])
    def test_keep_missing_kde_context_once(self, comments: str, context: str) -> None:
        template = 'msgid "Other"\nmsgstr "Autre"\n'
        snippet = (
            f'# Translator note\n{context}msgid ""\n'
            '"_: action\\n"\n"Open"\nmsgstr "Ouvrir"\n'
        )
        original = pypo.pofile(snippet.encode()).units[0]
        for _ in range(2):
            output = BytesIO()
            assert pomerge.mergestore(
                BytesIO(snippet.encode()),
                output,
                BytesIO(template.encode()),
                mergecomments=comments,
                keep_missing=True,
            )
            template = output.getvalue().decode()
            _, archived = pypo.pofile(output.getvalue()).units
            assert archived.isobsolete()
            assert not archived.isfuzzy()
            assert archived.getid() == original.getid()
            assert archived.target == "Ouvrir"
            assert ("# Translator note" in template) == (comments == "yes")

    def test_keep_missing_wrapped_kde_context(self) -> None:
        snippet = b'msgid ""\n"_: long "\n"context\\n"\n"Open"\nmsgstr "Ouvrir"\n'
        template = b'msgid "Other"\nmsgstr "Autre"\n'
        for _ in range(2):
            output = BytesIO()
            assert pomerge.mergestore(
                BytesIO(snippet), output, BytesIO(template), keep_missing=True
            )
            template = output.getvalue()
            _, archived = pypo.pofile(template).units
            assert archived.isobsolete()
            assert not archived.isfuzzy()
            assert archived.getid() == pypo.pofile(snippet).units[0].getid()
            assert archived.target == "Ouvrir"

    def test_keep_missing_preserves_template_wrapping_without_comments(self) -> None:
        template = pypo.pofile(b'msgid ""\n"_: long context\\n"\n"Open"\nmsgstr ""\n')
        snippet = pypo.pofile(
            b'msgid ""\n"_: long "\n"context\\n"\n"Open"\nmsgstr "Ouvrir"\n'
        )
        original = template.units[0].msgidcomments.copy()
        pomerge.mergestores(
            template, snippet, False, False, mergecomments=False, keep_missing=True
        )
        assert template.units[0].target == "Ouvrir"
        assert template.units[0].msgidcomments == original
        output = BytesIO()
        template.serialize(output)
        assert (
            output.getvalue()
            == b'msgid ""\n"_: long context\\n"\n"Open"\nmsgstr "Ouvrir"\n'
        )

    @pytest.mark.parametrize("active_first", [True, False])
    def test_keep_missing_archives_active_input(self, active_first: bool) -> None:
        active = 'msgid "Open"\nmsgstr "Ouvrir"\n'
        old = '#~ msgid "Open"\n#~ msgstr "Ouvert"\n'
        entries = (active, old) if active_first else (old, active)
        output = self.mergestore(
            'msgid "Other"\nmsgstr "Autre"\n', "\n".join(entries), keep_missing=True
        )
        _, archived = output.units
        assert archived.isobsolete()
        assert archived.target == "Ouvrir"

    def test_keep_missing_matches_changed_plural(self) -> None:
        template = (
            'msgctxt "count"\nmsgid "file"\nmsgid_plural "all files"\n'
            'msgstr[0] ""\nmsgstr[1] ""\n'
        )
        snippet = (
            'msgctxt "count"\nmsgid "file"\nmsgid_plural "files"\n'
            'msgstr[0] "fichier"\nmsgstr[1] "fichiers"\n'
        )
        (merged,) = self.mergestore(template, snippet, keep_missing=True).units
        assert not merged.isobsolete()
        assert merged.isfuzzy()
        assert merged.source.strings == ["file", "all files"]
        assert merged.target.strings == ["fichier", "fichiers"]

    def test_keep_missing_prefers_active_entry(self) -> None:
        snippet = b'msgid "Open"\nmsgstr "Ouvrir"\n'
        template = b'msgid "Open"\nmsgstr ""\n\n#~ msgid "Open"\n#~ msgstr "Ouvert"\n'
        output = BytesIO()
        assert pomerge.mergestore(
            BytesIO(snippet), output, BytesIO(template), keep_missing=True
        )
        active, archived = pypo.pofile(output.getvalue()).units
        assert not active.isobsolete()
        assert active.target == "Ouvrir"
        assert archived.isobsolete()
        assert archived.target == "Ouvert"

    def test_keep_missing_distinguishes_kde_contexts(self) -> None:
        template = b'msgid ""\n"_: verb\\n"\n"Open"\nmsgstr ""\n'
        snippet = (
            b'msgid ""\n"_: verb\\n"\n"Open"\nmsgstr "Ouvrir"\n\n'
            b'msgid ""\n"_: adjective\\n"\n"Open"\nmsgstr "Ouvert"\n'
        )
        output = BytesIO()
        assert pomerge.mergestore(
            BytesIO(snippet), output, BytesIO(template), keep_missing=True
        )
        active, archived = pypo.pofile(output.getvalue()).units
        assert not active.isobsolete()
        assert active.target == "Ouvrir"
        assert archived.isobsolete()
        assert archived.target == "Ouvert"

    def test_keep_missing_matches_kde_context_across_line_endings(self) -> None:
        snippet = b'msgid ""\n"_: action\\n"\n"Open"\nmsgstr "Ouvrir"\n'
        template = snippet.replace(b"Ouvrir", b"").replace(b"\n", b"\r\n")
        for _ in range(2):
            output = BytesIO()
            assert pomerge.mergestore(
                BytesIO(snippet), output, BytesIO(template), keep_missing=True
            )
            template = output.getvalue()
            (active,) = pypo.pofile(template).units
            assert not active.isobsolete()
            assert active.target == "Ouvrir"

    def test_keep_missing_preserves_explicit_empty_context(self) -> None:
        snippet = b'msgctxt ""\nmsgid "Open"\nmsgstr "Ouvrir"\n'
        template = b'msgid "Open"\nmsgstr "Ouvert"\n'
        for _ in range(2):
            output = BytesIO()
            assert pomerge.mergestore(
                BytesIO(snippet), output, BytesIO(template), keep_missing=True
            )
            template = output.getvalue()
            active, archived = pypo.pofile(template).units
            assert active.target == "Ouvert"
            assert not active.isobsolete()
            assert archived.isobsolete()
            assert archived.target == "Ouvrir"
            assert b'#~ msgctxt ""\n' in template

    @pytest.mark.parametrize("comments", ["yes", "no"])
    def test_keep_missing_fuzzy_in_crlf_template(self, comments: str) -> None:
        template = BytesIO(b'msgid "Open"\r\nmsgstr "Ouvrir"\r\n')
        snippet = BytesIO(
            b'# Translator note\n#, fuzzy, c-format\nmsgid "Old %s"\nmsgstr "Ancien %s"\n'
        )
        output = BytesIO()
        assert pomerge.mergestore(
            snippet,
            output,
            template,
            mergefuzzy="yes",
            mergecomments=comments,
            keep_missing=True,
        )
        data = output.getvalue()
        _, archived = pypo.pofile(data).units
        assert archived.isobsolete()
        assert archived.isfuzzy()
        assert archived.source == "Old %s"
        assert archived.target == "Ancien %s"
        assert archived.hastypecomment("c-format") == (comments == "yes")
        assert (b"# Translator note\r\n" in data) == (comments == "yes")
        assert b"\n" not in data.replace(b"\r\n", b"")

    @pytest.mark.parametrize("comments", ["yes", "no"])
    @pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
    def test_keep_missing_preserves_kde_plural_source(
        self, comments: str, newline: bytes
    ) -> None:
        template = BytesIO(b'msgid "Open"\nmsgstr "Ouvrir"\n'.replace(b"\n", newline))
        snippet = (
            b'msgid "file"\nmsgid_plural ""\n"_: context\\n"\n"files"\n'
            b'msgstr[0] "fichier"\nmsgstr[1] "fichiers"\n'
        )
        output = BytesIO()
        assert pomerge.mergestore(
            BytesIO(snippet),
            output,
            template,
            mergecomments=comments,
            keep_missing=True,
        )
        data = output.getvalue()
        expected = b'#~ msgid_plural ""\n#~ "_: context\\n"\n#~ "files"\n'
        assert expected.replace(b"\n", newline) in data
        original = pypo.pofile(snippet).units[0]
        _, archived = pypo.pofile(data).units
        assert archived.isobsolete()
        assert archived.source == original.source
        assert archived.msgid_pluralcomments == original.msgid_pluralcomments
        assert archived.target.strings == ["fichier", "fichiers"]

    def test_keep_missing_when_only_obsolete_messages_remain(self) -> None:
        snippet = """msgid "Old"
msgstr "Ancien"

msgid "Untranslated"
msgstr ""

#, fuzzy
msgid "Fuzzy"
msgstr "Flou"
"""
        template = 'msgid ""\nmsgstr "Language: fr\\n"\n'
        output = self.mergestore(template, snippet, mergefuzzy="no", keep_missing=True)
        assert b'#~ msgid "Old"' in bytes(output)
        assert b'#~ msgstr "Ancien"' in bytes(output)
        assert b"Untranslated" not in bytes(output)
        assert b"Fuzzy" not in bytes(output)

    @pytest.mark.parametrize("first", ["fichier", ""])
    def test_keep_missing_preserves_plural_forms(self, first: str) -> None:
        snippet = BytesIO(
            'msgid "file"\nmsgid_plural "files"\n'
            f'msgstr[0] "{first}"\nmsgstr[1] "fichiers"\n'.encode()
        )
        template = BytesIO(b'msgid "Open"\nmsgstr "Ouvrir"\n')
        output = BytesIO()
        assert pomerge.mergestore(snippet, output, template, keep_missing=True)
        archived = pypo.pofile(output.getvalue()).units[-1]
        assert archived.isobsolete()
        assert archived.target.strings == [first, "fichiers"]

    def test_reflowed_source_comments(self) -> None:
        """
        Ensure that we don't duplicate source comments (locations) if they
        have been reflowed.
        """
        templatepo = (
            """#: newMenu.label\n#: newMenu.accesskey\nmsgid "&New"\nmsgstr ""\n"""
        )
        newpo = """#: newMenu.label newMenu.accesskey\nmsgid "&New"\nmsgstr "&Nuwe"\n"""
        expectedpo = f"""#: newMenu.label{po.lsep}newMenu.accesskey\nmsgid "&New"\nmsgstr "&Nuwe"\n"""
        pofile = self.mergestore(templatepo, newpo)
        self.singleunit(pofile)
        print(pofile)
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_comments_with_blank_lines(self) -> None:
        """Ensure that we don't loose empty newlines in comments."""
        templatepo = """# # ***** BEGIN LICENSE BLOCK *****
# Version: MPL 1.1/GPL 2.0/LGPL 2.1
#
# bla bla
msgid "bla"
msgstr "blabla"
"""
        newpo = templatepo
        expectedpo = templatepo
        pofile = self.mergestore(templatepo, newpo)
        self.singleunit(pofile)
        print(pofile)
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_merge_dont_delete_unassociated_comments(self) -> None:
        """
        Ensure that we do not delete comments in the PO file that are not
        associated with a message block.
        """
        templatepo = """# Lonely comment\n\n# Translation comment\nmsgid "Bob"\nmsgstr "Toolmaker"\n"""
        mergepo = """# Translation comment\nmsgid "Bob"\nmsgstr "Builder"\n"""
        expectedpo = """# Lonely comment\n# Translation comment\nmsgid "Bob"\nmsgstr "Builder"\n"""
        pofile = self.mergestore(templatepo, mergepo)
        #        pounit = self.singleunit(pofile)
        print(pofile)
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_preserve_format_trailing_newlines(self) -> None:
        """Test that we can merge messages correctly that end with a newline."""
        templatepo = """msgid "Simple string\\n"\nmsgstr ""\n"""
        mergepo = """msgid "Simple string\\n"\nmsgstr "Dimpled ring\\n"\n"""
        expectedpo = """msgid "Simple string\\n"\nmsgstr "Dimpled ring\\n"\n"""
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

        templatepo = """msgid ""\n"Simple string\\n"\nmsgstr ""\n"""
        mergepo = """msgid ""\n"Simple string\\n"\nmsgstr ""\n"Dimpled ring\\n"\n"""
        expectedpo = """msgid ""\n"Simple string\\n"\nmsgstr "Dimpled ring\\n"\n"""
        expectedpo2 = """msgid "Simple string\\n"\nmsgstr "Dimpled ring\\n"\n"""
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert (
            bytes(pofile).decode("utf-8") == expectedpo or bytes(pofile) == expectedpo2
        )

    def test_preserve_format_minor_start_and_end_of_sentence_changes(self) -> None:
        """
        Test that we are not too fussy about large diffs for simple
        changes at the start or end of a sentence.
        """
        templatepo = """msgid "Target type:"\nmsgstr "Doelsoort"\n\n"""
        mergepo = """msgid "Target type:"\nmsgstr "Doelsoort:"\n"""
        expectedpo = mergepo
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

        templatepo = """msgid "&Select"\nmsgstr "Kies"\n\n"""
        mergepo = """msgid "&Select"\nmsgstr "&Kies"\n"""
        expectedpo = mergepo
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

        templatepo = """msgid "en-us, en"\nmsgstr "en-us, en"\n"""
        mergepo = """msgid "en-us, en"\nmsgstr "af-za, af, en-za, en-gb, en-us, en"\n"""
        expectedpo = mergepo
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_preserve_format_last_entry_in_a_file(self) -> None:
        """
        The last entry in a PO file is usually not followed by an empty
        line.  Test that we preserve this.
        """
        templatepo = """msgid "First"\nmsgstr ""\n\nmsgid "Second"\nmsgstr ""\n"""
        mergepo = (
            """msgid "First"\nmsgstr "Eerste"\n\nmsgid "Second"\nmsgstr "Tweede"\n"""
        )
        expectedpo = (
            """msgid "First"\nmsgstr "Eerste"\n\nmsgid "Second"\nmsgstr "Tweede"\n"""
        )
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

        templatepo = """msgid "First"\nmsgstr ""\n\nmsgid "Second"\nmsgstr ""\n\n"""
        mergepo = (
            """msgid "First"\nmsgstr "Eerste"\n\nmsgid "Second"\nmsgstr "Tweede"\n"""
        )
        expectedpo = (
            """msgid "First"\nmsgstr "Eerste"\n\nmsgid "Second"\nmsgstr "Tweede"\n"""
        )
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

    @mark.xfail(reason="Not Implemented")
    def test_escape_tabs(self) -> None:
        """Ensure that input tabs are escaped in the output, like gettext does."""
        # The strings below contains the tab character, not spaces.
        templatepo = """msgid "First	Second"\nmsgstr ""\n\n"""
        mergepo = """msgid "First	Second"\nmsgstr "Eerste	Tweede"\n"""
        expectedpo = r"""msgid "First\tSecond"
msgstr "Eerste\tTweede"
"""
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_preserve_comments_layout(self) -> None:
        """
        Ensure that when we merge with new '# (poconflict)' or other
        comments that we don't mess formatting.
        """
        templatepo = """#: filename\nmsgid "Desktop Background.bmp"\nmsgstr "Desktop Background.bmp"\n\n"""
        mergepo = """# (pofilter) unchanged: please translate\n#: filename\nmsgid "Desktop Background.bmp"\nmsgstr "Desktop Background.bmp"\n"""
        expectedpo = mergepo
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_merge_dos2unix(self) -> None:
        """Test that merging a comment line with dos newlines doesn't add a new line."""
        templatepo = """# User comment\n# (pofilter) Translate Toolkit comment\n#. Automatic comment\n#: location_comment.c:110\nmsgid "File"\nmsgstr "File"\n\n"""
        mergepo = """# User comment\r\n# (pofilter) Translate Toolkit comment\r\n#. Automatic comment\r\n#: location_comment.c:110\r\nmsgid "File"\r\nmsgstr "Ifayile"\r\n\r\n"""
        expectedpo = """# User comment\n# (pofilter) Translate Toolkit comment\n#. Automatic comment\n#: location_comment.c:110\nmsgid "File"\nmsgstr "Ifayile"\n"""
        pofile = self.mergestore(templatepo, mergepo)
        assert bytes(pofile).decode("utf-8") == expectedpo

        # Unassociated comment
        templatepo = """# Lonely comment\n\n#: location_comment.c:110\nmsgid "Bob"\nmsgstr "Toolmaker"\n"""
        mergepo = """# Lonely comment\r\n\r\n#: location_comment.c:110\r\nmsgid "Bob"\r\nmsgstr "Builder"\r\n\r\n"""
        expectedpo = """# Lonely comment\n#: location_comment.c:110\nmsgid "Bob"\nmsgstr "Builder"\n"""
        pofile = self.mergestore(templatepo, mergepo)
        assert bytes(pofile).decode("utf-8") == expectedpo

        # New comment
        templatepo = """#: location_comment.c:110\nmsgid "File"\nmsgstr "File"\n\n"""
        mergepo = """# User comment\r\n# (pofilter) Translate Toolkit comment\r\n#: location_comment.c:110\r\nmsgid "File"\r\nmsgstr "Ifayile"\r\n\r\n"""
        expectedpo = """# User comment\n# (pofilter) Translate Toolkit comment\n#: location_comment.c:110\nmsgid "File"\nmsgstr "Ifayile"\n"""
        pofile = self.mergestore(templatepo, mergepo)
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_xliff_into_xliff(self) -> None:
        templatexliff = (
            self.xliffskeleton
            % """<trans-unit>
        <source>red</source>
        <target></target>
</trans-unit>"""
        )
        mergexliff = (
            self.xliffskeleton
            % """<trans-unit>
        <source>red</source>
        <target>rooi</target>
</trans-unit>"""
        )
        xlifffile = self.mergexliff(templatexliff, mergexliff)
        assert len(xlifffile.units) == 1
        unit = xlifffile.units[0]
        assert unit.source == "red"
        assert unit.target == "rooi"

    def test_xliff_preserves_inherited_xml_space(self) -> None:
        skeleton = self.xliffskeleton.replace(
            '<file original="filename.po"',
            '<file xml:space="preserve" original="filename.po"',
        )
        templatexliff = (
            skeleton
            % """<trans-unit id="Queued">
        <source>Queued</source>
        <target>old target text</target>
</trans-unit>"""
        )
        mergexliff = (
            skeleton
            % """<trans-unit id="Queued">
        <source>Queued</source>
        <target> leading and trailing spaces </target>
</trans-unit>"""
        )

        xlifffile = self.mergexliff(templatexliff, mergexliff)
        unit = self.singleunit(xlifffile)

        assert unit.target == " leading and trailing spaces "
        assert unit.get_target_dom().text == " leading and trailing spaces "

    def test_po_into_xliff(self) -> None:
        templatexliff = (
            self.xliffskeleton
            % """<trans-unit>
        <source>red</source>
        <target></target>
</trans-unit>"""
        )
        mergepo = 'msgid "red"\nmsgstr "rooi"'
        xlifffile = self.mergexliff(templatexliff, mergepo)
        assert len(xlifffile.units) == 1
        unit = xlifffile.units[0]
        assert unit.source == "red"
        assert unit.target == "rooi"

    def test_xliff_into_po(self) -> None:
        templatepo = '# my comment\nmsgid "red"\nmsgstr ""'
        mergexliff = (
            self.xliffskeleton
            % """<trans-unit>
        <source>red</source>
        <target>rooi</target>
</trans-unit>"""
        )
        expectedpo = '# my comment\nmsgid "red"\nmsgstr "rooi"\n'
        pofile = self.mergestore(templatepo, mergexliff)
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_merging_dont_merge_kde_comments_found_in_translation(self) -> None:
        """If we find a KDE comment in the translation (target) then do not merge it."""
        templatepo = """msgid "_: KDE comment\\n"\n"File"\nmsgstr "File"\n\n"""
        mergepo = """msgid "_: KDE comment\\n"\n"File"\nmsgstr "_: KDE comment\\n"\n"Ifayile"\n\n"""
        expectedpo = """msgid ""\n"_: KDE comment\\n"\n"File"\nmsgstr "Ifayile"\n"""
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

        # Translated kde comment.
        mergepo = """msgid "_: KDE comment\\n"\n"File"\nmsgstr "_: KDE kommentaar\\n"\n"Ifayile"\n\n"""
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

        # multiline KDE comment
        templatepo = """msgid "_: KDE "\n"comment\\n"\n"File"\nmsgstr "File"\n\n"""
        mergepo = """msgid "_: KDE "\n"comment\\n"\n"File"\nmsgstr "_: KDE "\n"comment\\n"\n"Ifayile"\n\n"""
        expectedpo = """msgid ""\n"_: KDE comment\\n"\n"File"\nmsgstr "Ifayile"\n"""
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n\nMerged:\n{bytes(pofile)}")
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_merging_untranslated_with_kde_disambiguation(self) -> None:
        """Test merging untranslated messages that are the same except for KDE disambiguation."""
        templatepo = r"""#: sendMsgTitle
#: sendMsgTitle.accesskey
msgid "_: sendMsgTitle sendMsgTitle.accesskey\n"
"Send Message"
msgstr ""

#: sendMessageCheckWindowTitle
#: sendMessageCheckWindowTitle.accesskey
msgid "_: sendMessageCheckWindowTitle sendMessageCheckWindowTitle.accesskey\n"
"Send Message"
msgstr ""
"""
        mergepo = rf"""#: sendMsgTitle{po.lsep}sendMsgTitle.accesskey
msgid ""
"_: sendMsgTitle sendMsgTitle.accesskey\n"
"Send Message"
msgstr "Stuur"

#: sendMessageCheckWindowTitle{po.lsep}sendMessageCheckWindowTitle.accesskey
msgid ""
"_: sendMessageCheckWindowTitle sendMessageCheckWindowTitle.accesskey\n"
"Send Message"
msgstr "Stuur"
"""
        expectedpo = mergepo
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n---\nMerged:\n{bytes(pofile)}\n---")
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_merging_header_entries(self) -> None:
        """Check that we do the right thing if we have header entries in the input PO."""
        templatepo = r"""#, fuzzy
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

#: simple.test
msgid "Simple String"
msgstr ""
"""
        mergepo = r"""msgid ""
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

#: simple.test
msgid "Simple String"
msgstr "Dimpled Ring"
"""
        expectedpo = r"""msgid ""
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

#: simple.test
msgid "Simple String"
msgstr "Dimpled Ring"
"""
        pofile = self.mergestore(templatepo, mergepo)
        print(f"Expected:\n{expectedpo}\n---\nMerged:\n{bytes(pofile)}\n---")
        assert bytes(pofile).decode("utf-8") == expectedpo

    def test_merging_different_locations(self) -> None:
        """
        Test when merging units that are unchanged except for changed
        locations that we don't go fuzzy (bug 1583).
        """
        templatepo = r"""#, fuzzy
msgid ""
msgstr ""
"Content-Type: text/plain; charset=utf-8\n"
"Content-Transfer-Encoding: 8bit\n"

#: sentinelheadline
msgctxt "sentinelheadline"
msgid "DESTROY SENTINELS"
msgstr "ZERSTÖRE WACHPOSTEN"

#: sentinelheadline1
msgctxt "sentinelheadline1"
msgid "DESTROY SENTINELS"
msgstr "ZERSTÖRE WACHPOSTEN"
"""
        mergepo = r"""msgid ""
msgstr ""
"Content-Type: text/plain; charset=utf-8\n"
"Content-Transfer-Encoding: 8bit\n"

#: sentinelheadline
#: sentinelheadline1
msgctxt "sentinelheadline"
msgid "DESTROY SENTINELS"
msgstr "ZERSTÖRE WACHPOSTEN"

#: sentinelheadline1
msgctxt "sentinelheadline1"
msgid "DESTROY SENTINELS"
msgstr "ZERSTÖRE WACHPOSTEN"
"""
        expectedpo2 = r"""msgid ""
msgstr ""
"Content-Type: text/plain; charset=utf-8\n"
"Content-Transfer-Encoding: 8bit\n"

#: sentinelheadline sentinelheadline1
msgctxt "sentinelheadline"
msgid "DESTROY SENTINELS"
msgstr "ZERSTÖRE WACHPOSTEN"

#: sentinelheadline1
msgctxt "sentinelheadline1"
msgid "DESTROY SENTINELS"
msgstr "ZERSTÖRE WACHPOSTEN"
"""

        expectedpo = mergepo
        pofile = self.mergestore(templatepo, mergepo)
        output = bytes(pofile).decode("utf-8")
        print(f"Expected:\n{expectedpo}\n---\nMerged:\n{output}\n---")
        assert output in {expectedpo, expectedpo2}
