"""Tests for the quotation mark checks."""

from tests.translate.filters.checks.helpers import fails, passes
from translate.filters import checks


def test_singlequoting() -> None:
    """Tests single quotes."""
    stdchecker = checks.StandardChecker()
    assert passes(stdchecker.singlequoting, "A 'Hot' plate", "Ipuleti 'elishisa' kunye")
    # FIXME this should pass but doesn't probably to do with our logic that got confused at the end of lines
    assert passes(stdchecker.singlequoting, "'Hot' plate", "Ipuleti 'elishisa'")
    # FIXME newlines also confuse our algorithm for single quotes
    assert passes(stdchecker.singlequoting, "File '%s'\n", "'%s' Faele\n")
    assert fails(stdchecker.singlequoting, "'Hot' plate", 'Ipuleti "elishisa"')
    assert passes(stdchecker.singlequoting, "It's here.", "Dit is hier.")
    # Don't get confused by punctuation that touches a single quote
    assert passes(stdchecker.singlequoting, "File '%s'.", "'%s' Faele.")
    assert passes(
        stdchecker.singlequoting, "Blah 'format' blah.", "Blah blah 'sebopego'."
    )
    assert passes(
        stdchecker.singlequoting, "Blah 'format' blah!", "Blah blah 'sebopego'!"
    )
    assert passes(
        stdchecker.singlequoting, "Blah 'format' blah?", "Blah blah 'sebopego'?"
    )
    # Real examples
    assert passes(
        stdchecker.singlequoting,
        "A nickname that identifies this publishing site (e.g.: 'MySite')",
        "Vito ro duvulela leri tirhisiwaka ku kuma sayiti leri ro kandziyisa (xik.: 'Sayiti ra Mina')",
    )
    assert passes(stdchecker.singlequoting, "isn't", "ayikho")
    assert passes(
        stdchecker.singlequoting,
        "Required (can't send message unless all recipients have certificates)",
        "Verlang (kan nie boodskappe versend tensy al die ontvangers sertifikate het nie)",
    )
    # Afrikaans 'n
    assert passes(
        stdchecker.singlequoting,
        "Please enter a different site name.",
        "Tik 'n ander werfnaam in.",
    )
    assert passes(
        stdchecker.singlequoting,
        '"%name%" already exists. Please enter a different site name.',
        '"%name%" bestaan reeds. Tik \'n ander werfnaam in.',
    )
    # Check that accelerators don't mess with removing singlequotes
    mozillachecker = checks.MozillaChecker()
    assert passes(
        mozillachecker.singlequoting,
        "&Don't import anything",
        "&Moenie enigiets invoer nie",
    )
    ooochecker = checks.OpenOfficeChecker()
    assert passes(
        ooochecker.singlequoting,
        "~Don't import anything",
        "~Moenie enigiets invoer nie",
    )
    lochecker = checks.LibreOfficeChecker()
    assert passes(
        lochecker.singlequoting, "~Don't import anything", "~Moenie enigiets invoer nie"
    )


def test_doublequoting() -> None:
    """Tests double quotes."""
    stdchecker = checks.StandardChecker()
    assert fails(stdchecker.doublequoting, "Hot plate", '"Ipuleti" elishisa')
    assert passes(stdchecker.doublequoting, '"Hot" plate', '"Ipuleti" elishisa')
    assert fails(stdchecker.doublequoting, "'Hot' plate", '"Ipuleti" elishisa')
    assert passes(stdchecker.doublequoting, '\\"Hot\\" plate', '\\"Ipuleti\\" elishisa')

    # We don't want the filter to complain about "untranslated" quotes in xml attributes
    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        frchecker.doublequoting,
        'Click <a href="page.html">',
        'Clique <a href="page.html">',
    )
    assert fails(frchecker.doublequoting, 'Do "this"', 'Do "this"')
    assert passes(frchecker.doublequoting, 'Do "this"', "Do « this »")
    assert fails(frchecker.doublequoting, 'Do "this"', "Do « this » « this »")
    # This used to fail because we strip variables, and was left with an empty quotation that was not converted
    assert passes(
        frchecker.doublequoting, "Copying `%s' to `%s'", "Copie de « %s » vers « %s »"
    )

    vichecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="vi"))
    assert passes(vichecker.doublequoting, 'Save "File"', "Lưu « Tập tin »")

    # Had a small exception with such a case:
    eschecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="es"))
    assert passes(
        eschecker.doublequoting,
        "<![CDATA[ Enter the name of the Windows workgroup that this server should appear in. ]]>",
        "<![CDATA[ Ingrese el nombre del grupo de trabajo de Windows en el que debe aparecer este servidor. ]]>",
    )


def test_vietnamese_singlequoting() -> None:
    vichecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="vi"))
    assert passes(vichecker.singlequoting, "Save 'File'", "Lưu « Tập tin »")
    assert passes(vichecker.singlequoting, "Save `File'", "Lưu « Tập tin »")


def test_persian_single_and_double_quote_fail_at_the_same_time() -> None:
    """Test Persian single and double quote failures in string with single quotes."""
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    # With single quote check.
    assert fails(checker.singlequoting, "Path: '%S'", "مسیر: '%S'‎")
    assert fails(checker.singlequoting, "Path: '%S'", 'مسیر: "%S"‎')
    assert passes(checker.singlequoting, "Path: '%S'", "مسیر: «%S»")

    # With double quote check.
    assert passes(checker.doublequoting, "Path: '%S'", "مسیر: '%S'‎")
    assert passes(checker.doublequoting, "Path: '%S'", 'مسیر: "%S"‎')
    assert passes(checker.doublequoting, "Path: '%S'", "مسیر: «%S»")


def test_persian_quoting() -> None:
    """Test single and double quoting for Persian."""
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    # Just double quoting.
    assert fails(checker.doublequoting, 'Path: "%S"', "مسیر: '%S'‎")
    assert fails(checker.doublequoting, 'Path: "%S"', 'مسیر: "%S"‎')
    assert passes(checker.doublequoting, 'Path: "%S"', "مسیر: «%S»")

    # Just XML quoting.
    assert passes(
        checker.singlequoting, '<area shape="circle">', '<area shape="circle">'
    )
    assert passes(
        checker.doublequoting, '<area shape="circle">', '<area shape="circle">'
    )

    # XML quoting and double quoting.
    assert passes(
        checker.singlequoting,
        'The "coords" attribute of the <area shape="circle"> tag has a negative radius.',
        'مشخصهٔ «coords» برچسب ‪<area shape="circle">‬ دارای «radius» منفی است.',
    )
    assert passes(
        checker.doublequoting,
        'The "coords" attribute of the <area shape="circle"> tag has a negative "radius".',
        'مشخصهٔ «coords» برچسب ‪<area shape="circle">‬ دارای «radius» منفی است.',
    )

    # Single quotes with variables in source fail the single quote check
    # when the translation reuses single or double quotes instead of
    # guillemets. They do not trigger the double quote check, since the
    # source has no double quotes.
    assert fails(
        checker.singlequoting, "'%1$S' is not a directory", "'%1$S' یک شاخه نیست"
    )
    assert fails(
        checker.singlequoting, "'%1$S' is not a directory", '"%1$S" یک شاخه نیست'
    )
    assert passes(
        checker.doublequoting, "'%1$S' is not a directory", "'%1$S' یک شاخه نیست"
    )
    assert passes(
        checker.doublequoting, "'%1$S' is not a directory", '"%1$S" یک شاخه نیست'
    )
    # But works when using the right quoting in translation.
    assert passes(
        checker.singlequoting, "'%1$S' is not a directory", "«%1$S» یک شاخه نیست"
    )
    assert passes(
        checker.doublequoting, "'%1$S' is not a directory", "«%1$S» یک شاخه نیست"
    )

    # Mixing single quotes and and single quotes that shouldn't be translated.
    assert fails(
        checker.singlequoting, "Can't find property '%S'", "خاصیت '%S' یافت نشد"
    )
    assert passes(
        checker.singlequoting, "Can't find property '%S'", "خاصیت «%S» یافت نشد"
    )

    # Mixed single quotes do not trigger double quote check.
    assert passes(
        checker.doublequoting, "Can't find property '%S'", "خاصیت '%S' یافت نشد"
    )
    # The contraction apostrophe in "Can't" used to confuse the
    # guillemet pairing, so the guard never fired and this failed.
    # Judging the guard on the apostrophe-filtered text fixes it.
    assert passes(
        checker.doublequoting, "Can't find property '%S'", "خاصیت «%S» یافت نشد"
    )

    # Single quotes that are not errors pass.
    assert passes(
        checker.singlequoting,
        "Request the version of a user's client.",
        "درخواست نسخه کلاینت کاربر.",
    )
    assert passes(
        checker.doublequoting,
        "Request the version of a user's client.",
        "درخواست نسخه کلاینت کاربر.",
    )


def test_persian_mixed_guillemet_and_single_quotes() -> None:
    """Test Persian quoting when the source already contains guillemets."""
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    # The source mixes existing guillemets with single quotes. The single
    # quotes still have to become guillemets in the translation: using
    # double quotes instead fails the single quote check.
    assert fails(
        checker.singlequoting,
        "Use «existing» and 'single'",
        'Use «existing» and "single"',
    )
    assert passes(
        checker.singlequoting,
        "Use «existing» and 'single'",
        "Use «existing» and «single»",
    )

    # The source has no double quotes, so neither target triggers the
    # double quote check.
    assert passes(
        checker.doublequoting,
        "Use «existing» and 'single'",
        "Use «existing» and «single»",
    )
    assert passes(
        checker.doublequoting,
        "Use «existing» and 'single'",
        "Use «existing» and 'single'",
    )


def test_persian_singlequoting_ignores_xml_attribute_quotes() -> None:
    """XML attribute quotes must not trip the guillemet comparison."""
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    # xml:lang="en" may legitimately be dropped (see common_ignoretags):
    # its double quotes are markup, not quotation marks.
    assert passes(
        checker.singlequoting,
        "Use 'file' <span xml:lang=\"en\">help</span>",
        "Use «file» <span>help</span>",
    )
    assert passes(
        checker.singlequoting,
        "Use 'file' <span xml:lang=\"en\">help</span>",
        'Use «file» <span xml:lang="en">help</span>',
    )


def test_persian_doublequoting_contraction_apostrophes() -> None:
    """Contraction apostrophes must not mask omitted guillemets."""
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    # The source's real guillemets are gone from the target: this must
    # fail, even though punctranslate() turns the contraction
    # apostrophes into extra guillemets.
    assert fails(
        checker.doublequoting,
        "It's the user's «file».",
        "این پرونده است.",
    )
    # And the guillemet guard must still fire for genuine single quotes.
    assert passes(
        checker.doublequoting,
        "Use 'file'",
        "Use «file»",
    )


def test_quoting_ignores_gt_inside_xml_attribute_values() -> None:
    """
    A '>' inside a quoted XML attribute value is not a tag end.

    filterxml() used to stop at the first '>', so a tag like
    <span title="a > b"> left a stray double quote behind and a correct
    translation failed the quoting checks when the tag was dropped.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "Use 'file' <span title=\"a > b\">help</span>",
        "Use «file» <span>help</span>",
    )
    assert passes(
        checker.singlequoting,
        "Use 'file' <span title='a > b'>help</span>",
        "Use «file» <span>help</span>",
    )
    assert passes(
        checker.doublequoting,
        'Say "hi" <span title="a > b">x</span>',
        "Say «hi» <span>x</span>",
    )
    # A translation that really drops the quotes must still fail.
    assert fails(
        checker.singlequoting,
        "Use 'file' <span title=\"a > b\">help</span>",
        "Use file <span>help</span>",
    )


def test_quoting_with_curly_and_nested_quotes() -> None:
    """
    Translations may render converted quotes with typographic marks.

    punctranslate() turns paired ', " and “” into «», so the single
    quote check must accept a converted pair rendered with curly
    quotes, including the nested quoting customary in French (outer
    «», inner “” or ‘’).
    """
    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(frchecker.singlequoting, "Save 'File'", "Enregistrez ‘File’")
    assert passes(frchecker.singlequoting, "Save 'File'", "Enregistrez “File”")
    assert passes(
        frchecker.singlequoting,
        "'He said \"hi\" loudly'",
        "« He said “hi” loudly »",
    )
    assert passes(
        frchecker.singlequoting,
        "'He said \"hi\" loudly'",
        "« He said ‘hi’ loudly »",
    )
    assert passes(
        frchecker.singlequoting,
        "'He said \"hi\" loudly'",
        '« He said "hi" loudly »',
    )
    assert passes(frchecker.singlequoting, "'a' and 'b'", "« a » et ‘b’")

    facchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(facchecker.singlequoting, "'file' “smart”", "«file» “smart”")
    assert passes(facchecker.singlequoting, "Save 'File'", "ذخیره ‘File’")

    vichecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="vi"))
    assert passes(vichecker.singlequoting, "Save 'File'", "Lưu ‘File’")


def test_singlequoting_ignores_attribute_apostrophes() -> None:
    """
    An apostrophe delimiting an attribute value is not a quotation mark.

    In these units (from the DTD tests) the double quotes are text
    and the single quotes only delimit an attribute; a faithful
    translation keeps both and must not fail the single quote check.
    """
    for lang in ("fr", "vi", "fa"):
        checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage=lang))
        assert passes(
            checker.singlequoting,
            "\"<a href='http'>link</a>\"",
            "\"<a href='http'>link</a>\"",
        )

    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        frchecker.singlequoting,
        "\"Click\" <a href='http'>link</a>",
        "\"Click\" <a href='http'>link</a>",
    )
    # With spaces around '=', the punctuation conversion is not kept
    # away from the attribute quotes and turns them into guillemets;
    # a faithful translation must still pass.
    assert passes(
        frchecker.singlequoting,
        "<a href = 'http'>link</a>",
        "<a href = 'http'>link</a>",
    )


def test_quoting_with_unclosed_attribute_quote() -> None:
    """
    A tag whose attribute quote is never closed stays markup.

    Such a tag is matched up to the first '>' (see tags.py), so its
    stray quote is not counted as a quotation mark.
    """
    stdchecker = checks.StandardChecker()
    assert passes(
        stdchecker.doublequoting,
        'Say "hi" <span title="abc> tail',
        'Say "hi"',
    )

    facchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        facchecker.doublequoting,
        'Say "hi" <span title="unterminated>help</span>',
        'Say «hi» <span title="unterminated>help</span>',
    )
    # Dropping the malformed tag is reported by xmltags, not by the
    # quoting checks: its quote is markup, not a quotation mark.
    assert passes(
        facchecker.doublequoting,
        '<span title="a> some text',
        "some text",
    )
    assert passes(
        facchecker.doublequoting,
        '<span title="a> some text',
        '<span title="a"> some text',
    )


def test_doublequoting_comment_and_plain_text() -> None:
    """Comment content is not text; angle brackets in text are not tags."""
    facchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    # The apostrophe in the comment must not make the whole comment
    # leak into the text seen by the check.
    assert passes(
        facchecker.doublequoting,
        '<!-- "now" don\'t > x --> Say hi',
        '<!-- "now" don\'t > x --> Say hi',
    )

    stdchecker = checks.StandardChecker()
    # A '<' that does not start a tag name does not open markup, so
    # the quotes in the text stay visible to the check.
    assert fails(
        stdchecker.doublequoting,
        'a < b and "x > y" and c > d',
        "a < b and x > y and c > d",
    )
    assert passes(
        stdchecker.doublequoting,
        'a < b and "x > y" and c > d',
        'a < b and "x > y" and c > d',
    )


def test_singlequoting_escaped_apostrophes_in_guillemet_branch() -> None:
    r"""
    Escaped apostrophes keep their accounting when quotes convert.

    Punctuation translation leaves \\' untouched, so a translation
    that swaps an escaped apostrophe for a plain one (or the other
    way round) changes the quoting even though the plain apostrophe
    count and the typographic marks still add up.
    """
    facchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        facchecker.singlequoting,
        "Open \"Settings\" and the users\\' 'File' panel",
        "Open «Settings» and the users\\' 'File' panel",
    )
    assert fails(
        facchecker.singlequoting,
        "Open \"Settings\" and the users\\' 'File' panel",
        "Open «Settings» and the users' 'File' panel",
    )
    assert fails(
        facchecker.singlequoting,
        "Open \"Settings\" and the users' 'File' panel",
        "Open «Settings» and the users\\' 'File' panel",
    )
    assert fails(
        facchecker.singlequoting,
        "Open \"Settings\" and the users\\' 'File' panel",
        "Open «Settings» and the users 'File' panel",
    )


def test_quoting_comment_with_quoted_gt() -> None:
    """
    A comment ends at its own delimiter, not at a quoted '>'.

    The whole comment is markup: dropping it in the translation is
    fine, and nothing inside it may stand in for quotes dropped
    elsewhere.
    """
    facchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        facchecker.singlequoting,
        "<!-- \"a > b\" --> Open 'File'",
        "Open «File»",
    )
    assert passes(
        facchecker.doublequoting,
        '<!-- "a > b" --> Open "File"',
        "Open «File»",
    )
    # A comment whose quote is never closed is still a comment.
    assert passes(
        facchecker.doublequoting,
        '<!-- "now" don\'t > x --> Say hi',
        "Say hi",
    )

    stdchecker = checks.StandardChecker()
    assert passes(
        stdchecker.doublequoting,
        '<!-- "a > b" --> Open "File"',
        'Open "File"',
    )
    assert fails(
        stdchecker.doublequoting,
        'Open "File" now',
        '<!-- "x > y" --> <!-- "p > q" --> Open File now',
    )


def test_persian_quoting_with_gt_in_spaced_attribute() -> None:
    """
    A '>' inside a spaced attribute value is not a quotation mark.

    punctranslate() does not protect attribute values when the '='
    is surrounded by spaces, so it turns the attribute quotes into
    guillemets as well. The converted value must not leak into the
    text the quoting checks judge.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "Use 'file' <span title = \"a > b\">help</span>",
        'Use «file» <span title = "a > b">help</span>',
    )
    assert passes(
        checker.doublequoting,
        "Use 'file' <span title = \"a > b\">help</span>",
        'Use «file» <span title = "a > b">help</span>',
    )
    # A translation that really drops the quotes must still fail.
    assert fails(
        checker.singlequoting,
        "Use 'file' <span title = \"a > b\">help</span>",
        'Use file <span title = "a > b">help</span>',
    )


def test_persian_guillemet_direction() -> None:
    """
    A closing guillemet may not be replaced by an opening one.

    A converted pair may be rendered with any of the typographic
    marks, but the balance of opening and closing marks is judged:
    «File« has two opening marks and no closing one.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert fails(checker.singlequoting, "Save 'File'", "Save «File«")
    assert fails(checker.singlequoting, "Save 'File'", "Save »File»")
    assert passes(checker.singlequoting, "Save 'File'", "Save «File»")
    assert passes(checker.singlequoting, "Save 'File'", "Save ‘File’")


def test_persian_mismatched_typographic_pairs() -> None:
    """
    An opening mark may only be closed by the mark of its own family.

    The family comparison counts quotation marks and balances opening
    against closing marks, but ‘File» has one opening and one closing
    mark, so the counts alone let marks of different families cancel
    each other out. The marks must also pair up: ‘ is closed by ’,
    “ by ”, and « by ».
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert fails(checker.singlequoting, "Save 'File'", "Save ‘File»")
    assert fails(checker.singlequoting, "Save 'File'", "Save “File»")
    assert fails(checker.singlequoting, "Save 'File'", "Save ‘File”")
    assert fails(checker.singlequoting, "Save 'File'", "Save «File”")
    # Two pairs may not be cross-closed either.
    assert fails(checker.singlequoting, "Save 'A' and 'B'", "Save ‘A» and «B’")
    assert fails(checker.singlequoting, "Save 'A' and 'B'", "Save ‘A» and ‘B»")
    # Matched renderings of the converted pair still pass.
    assert passes(checker.singlequoting, "Save 'File'", "Save ‘File’")
    assert passes(checker.singlequoting, "Save 'File'", "Save “File”")
    assert passes(checker.singlequoting, "Save 'File'", "Save «File»")
    # A pair written backwards is still a pair, as before.
    assert passes(checker.singlequoting, "Save 'File'", "Save »File«")

    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert fails(frchecker.singlequoting, "Save 'File'", "Save ‘File»")
    assert passes(frchecker.singlequoting, "Save 'File'", "Save ‘File’")


def test_persian_preexisting_guillemets_are_judged_by_doublequoting() -> None:
    """
    Guillemets the source already had are not delegated away.

    The doublequoting bypass only covers guillemets that punctuation
    translation created from single quotes. When the source has
    guillemets of its own, a translation that drops them fails
    doublequoting, even when the apostrophe of a word inside markup
    keeps singlequoting from entering its family comparison.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert fails(
        checker.doublequoting,
        "<b>John</b>'s 'file' is in «folder».",
        "<b>John</b>'s 'file' is in folder.",
    )
    assert passes(
        checker.doublequoting,
        "<b>John</b>'s 'file' is in «folder».",
        "<b>John</b>'s 'file' is in «folder».",
    )
    # Created guillemets are still delegated to singlequoting.
    assert passes(checker.doublequoting, "Save 'File'", "Save File")


def test_french_grammatical_curly_apostrophes_are_not_quotations() -> None:
    """
    A possessive or elided ’ is not a closing quotation mark.

    users’ ends a word without closing any quotation, and the elision
    in l’« assistant » opens none either: neither may enter the
    quote-family counts as a closing mark.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        "Open users’ 'files'.",
        "Ouvrez les « fichiers » des utilisateurs.",
    )
    assert passes(
        checker.singlequoting,
        "Open the 'assistant'.",
        "Ouvrez l’« assistant ».",
    )
    # A ’ that really closes a ‘ quotation still counts.
    assert passes(checker.singlequoting, "Open the 'files'.", "Ouvrez ‘files’.")
    assert fails(checker.singlequoting, "Open the 'files'.", "Ouvrez ‘files.")
    # A possessive inside a “ ” rendering is grammatical too: it does
    # not close the double quotes, on either side of the comparison.
    assert passes(
        checker.singlequoting,
        "'les fichiers des users’ ici'",
        "“les fichiers des users’ ici”",
    )


def test_plain_text_quotes_are_not_attribute_values() -> None:
    """
    Quotes in plain text are not attribute values without '='.

    In a<b and "x > y" the quote-aware tag match must not treat the
    quotation as an attribute value: the span ends at the first '>',
    the quotes stay visible, and dropping them fails doublequoting.
    """
    stdchecker = checks.StandardChecker()

    assert fails(
        stdchecker.doublequoting,
        'Compare a<b and "x > y" and c>d.',
        "Compare a<b and x > y and c>d.",
    )
    assert passes(
        stdchecker.doublequoting,
        'Compare a<b and "x > y" and c>d.',
        'Compare a<b and "x > y" and c>d.',
    )
    # A real attribute value holding '>' is still one tag.
    assert passes(
        stdchecker.doublequoting,
        'Use <span title="a > b">help</span> and "quote".',
        'Use <span title="a > b">help</span> and "quote".',
    )


def test_quoting_unclosed_marks_compare_by_role() -> None:
    """
    An unclosed mark is compared by role, not by family.

    The converted source can leave a quotation unclosed; a translation
    that leaves the same quotation unclosed in another family has the
    same unpaired role, as the base check judged by counts. Closing
    the quotation, or leaving a closing mark over, still fails.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting, "Save 'File' and «note", "Save «File» and ‘note"
    )
    assert passes(
        checker.singlequoting, "Save 'File' and «note", "Save «File» and “note"
    )
    assert fails(
        checker.singlequoting, "Save 'File' and «note", "Save «File» and «note»"
    )
    assert fails(
        checker.singlequoting, "Save 'File' and «note", "Save «File» and note»"
    )
    assert fails(checker.singlequoting, "Save 'File'", "Save «File» and ‘note")


def test_quoting_nested_backwards_pair() -> None:
    """
    A backwards pair nested in another pair is a pair.

    »…« inside “…” quotes the inner words, as a nested «…» does; the
    pairing structure is the same. Two sibling pairs re-read as one
    pair around a nested pair change that structure and still fail.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'He said \"hi\" loudly'",
        "“He said »hi« loudly”",
    )
    assert passes(
        checker.singlequoting,
        "'He said \"hi\" loudly'",
        "»He said “hi” loudly«",
    )
    assert fails(checker.singlequoting, "Save 'A' and 'B'", "Save ‘A» and «B’")
    assert fails(
        checker.singlequoting,
        "'He said \"hi\" loudly'",
        "“He said hi loudly”",
    )

    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        frchecker.singlequoting,
        "'He said \"hi\" loudly'",
        "“He said »hi« loudly”",
    )


def test_french_possessive_inside_curly_quotes() -> None:
    """
    A possessive ’ inside ‘…’ does not close the quotation.

    In ‘users’ «file»’ the first ’ is the possessive of users; the
    quotation is closed by the ’ after ». The family comparison sees
    one ‘…’ pair and one «…» pair, as in the source.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(checker.singlequoting, "'users’ \"file\"'", "‘users’ «file»’")
    # The ’ that really closes a ‘ quotation still counts.
    assert passes(checker.singlequoting, "Open the 'files'.", "Ouvrez ‘files’.")
    assert fails(checker.singlequoting, "Open the 'files'.", "Ouvrez ‘files.")


def test_quoting_mismatched_leftover_rendered_paired() -> None:
    """
    A target that pairs up the source's mismatched leftovers passes.

    The converted source can leave an opening mark of one family
    unclosed and a closing mark of another («note”): two half pairs.
    Rendering them as the pair they belong to («note») repairs the
    marks instead of changing the structure, as the base check
    judged by counts. Leaving the same mismatch in the target is
    the same structure too; crossing a pair the source completed
    (‘File») still fails.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting, "Save 'File' and «note”", "Save «File» and «note»"
    )
    assert passes(
        checker.singlequoting, "Save 'File' and «note”", "Save «File» and ‘note’"
    )
    assert passes(
        checker.singlequoting, "Save 'File' and «note”", "Save «File» and “note»"
    )
    assert fails(checker.singlequoting, "Save 'File'", "Save ‘File»")


def test_quoting_backwards_pair_nested_three_levels() -> None:
    """
    The forwards/backwards symmetry holds at three levels of nesting.

    A backwards pair nested inside two forwards pairs («A “B »C« D” E»)
    has the same structure as its mirror image, as a backwards pair
    nested in one pair does. Unpaired marks crossed between families
    («a» and »b« and “c for »b “c «) read the same way; a target that
    pairs up what the source left crossed in a different order still
    fails.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(checker.singlequoting, "«A ‘B 'C' D’ E»", "«A “B »C« D” E»")
    assert passes(checker.singlequoting, "«A ‘B 'C' D’ E»", "»A “B «C» D” E«")
    assert passes(checker.singlequoting, "«A ‘B 'C' D’ E»", "«A «B »C« D» E»")
    assert passes(
        checker.singlequoting,
        "Save 'a' and »b “c «",
        "Save «a» and »b« and “c",
    )
    assert fails(
        checker.singlequoting,
        "Save 'a' and »b “c «",
        "Save «a» and “b «c »",
    )


def test_quoting_many_unpaired_closing_marks() -> None:
    """A long run of unpaired closing marks is judged, not timed out."""
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    source = "Save 'a' and " + "»" * 10000
    target = "Save «a» and " + "»" * 10000
    assert passes(checker.singlequoting, source, target)


def test_french_closers_are_not_stolen_by_later_pairs() -> None:
    """
    A ’ that closes a ‘…’ pair is not a possessive for a later pair.

    In ‘files’ and ‘ok!’ each ’ closes its own pair; the second
    pair's closer does not make the first pair's closer a
    possessive. The same holds when the pairs nest (‘He said ‘hi’’)
    and when a word-initial ’ follows (’n closes nothing).
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(checker.singlequoting, "'files' and 'ok!'", "‘files’ and ‘ok!’")
    assert passes(checker.singlequoting, "'He said \"hi\"'", "‘He said ‘hi’’")
    assert passes(checker.singlequoting, "'files' and '\"x\"'", "‘files’ and ‘«x»’")
    assert passes(checker.singlequoting, "'files' et ’n", "‘files’ et ’n")


def test_doublequoting_span_with_quoted_text() -> None:
    """
    A span like <"hi"> is markup, as the original expression read it.

    filterxml strips the whole span, so its quotes are not quotation
    marks: dropping the span from the translation is not a quoting
    change.
    """
    stdchecker = checks.StandardChecker()
    assert passes(stdchecker.doublequoting, 'Say <"hi"> now', "Say now")
    assert passes(stdchecker.doublequoting, 'Say <="b"> now', "Say now")
