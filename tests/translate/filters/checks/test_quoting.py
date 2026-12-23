"""Tests for the quotation mark checks."""

from tests.translate.filters.checks.helpers import fails, passes
from translate.filters import checks
from translate.filters.checks import standard
from translate.filters.checks.standard import filtercurlyapostrophes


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
    («a» and »b« and “c for »b “c «) read the same way, and so does
    their mirror image: a target that pairs up what the source left
    crossed, in the other order, has the same structure.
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
    assert passes(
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


def test_quoting_sibling_clauses_may_be_reordered() -> None:
    """
    Completed pairs compare as a multiset of depths, not a sequence.

    Reordering sibling clauses in the translation moves the pairs
    without changing the structure: two nested pairs stay two nested
    pairs wherever they stand. A lone unpaired double quote in the
    source (a 5" screen) is likewise no structure to lose.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'A' and 'He said \"hi\"'",
        "«He said “hi”» and «A»",
    )
    assert passes(
        checker.singlequoting,
        "'A \"x\"' and 'B \"y\"'",
        "«B “y”» and «A “x”»",
    )
    assert passes(
        checker.singlequoting,
        "Use 5\" screen and 'File'",
        'Use «File» on 5" screen',
    )


def test_quoting_nested_pairs_are_not_sibling_pairs() -> None:
    """
    Pairs nested in the source may not be rendered as siblings.

    The multiset of depths separates the two structures: «He» «hi»
    has two pairs at depth 1 where the source nests one pair inside
    another, and three sibling pairs are not three levels of nesting.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert fails(checker.singlequoting, "'He said \"hi\" loudly'", "«He» said «hi»")
    assert fails(checker.singlequoting, "«A ‘B 'C' D’ E»", "«A» «B» «C»")


def test_quoting_repairs_in_either_direction_and_family() -> None:
    """
    Mismatched leftovers repair in both directions and both families.

    The source may leave a closing half before its opening half
    (»note“), in the guillemet or the curly family; pairing the two
    halves up repairs them, as pairing up «note” does. A completed
    pair between the halves does not stand in the way.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting, "Save 'File' and »note“", "Save «File» and «note»"
    )
    assert passes(
        checker.singlequoting, "Save 'File' and «note”", "Save «File» and »note«"
    )
    assert passes(
        checker.singlequoting, "Save 'File' and ‘note”", "Save «File» and «note»"
    )
    assert passes(
        checker.singlequoting, "Save 'File' and ”note«", "Save «File» and «note»"
    )
    assert passes(
        checker.singlequoting,
        "Save 'File' and «a “b” c”",
        "Save «File» and «a “b” c»",
    )


def test_quoting_greedy_and_admitted_parses_agree() -> None:
    """
    The source is read with the same space of parses as the target.

    In «A »B« C» the marks »B« quote B, so the text nests where the
    greedy scan reads siblings; a target that nests («A “B” C») has
    the same structure, in either direction.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "Save 'x' and «A »B« C»",
        "Save «x» and «A “B” C»",
    )
    assert passes(
        checker.singlequoting,
        "Save 'x' and «A “B” C»",
        "Save «x» and «A »B« C»",
    )


def test_french_elisions_are_not_quotation_marks() -> None:
    """
    A ’ inside a word (c’est, l’heure) is an elision, not a mark.

    It leaves the mark space before pairing: a quotation full of
    elisions still pairs its own marks, and the elisions are not
    closers a later pair can steal.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(checker.singlequoting, "'c’est fini'", "‘c’est fini’")
    assert passes(checker.singlequoting, "'l’heure et l’ami'", "‘l’heure et l’ami’")
    assert passes(
        checker.singlequoting,
        "'files' and 'it’s ok!'",
        "‘files’ et ‘c’est bon!’",
    )


def test_french_possessive_and_closers_in_later_pairs() -> None:
    """
    The possessive decision is made per pair, not per text.

    A possessive in a later pair (‘users’ «x»’) is read from that
    pair's own match, and a real closer followed by more quoted text
    (‘He said ‘hi’!’) closes its pair even with text and punctuation
    between the two closings. A lone ’ at the end is a leftover in
    both texts, as a lone » is.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        "'files' and 'users’ \"x\"'",
        "‘files’ et ‘users’ «x»’",
    )
    assert passes(checker.singlequoting, "'He said \"hi\"!'", "‘He said ‘hi’!’")
    assert passes(
        checker.singlequoting,
        "'He said \"hi\" loudly.'",
        "‘He said ‘hi’ loudly.’",
    )
    assert passes(checker.singlequoting, "Save 'a' and »", "Save ‘a’ and ’")


def test_quoting_crossed_marks_at_scale() -> None:
    """
    Long mark runs are judged by the bounded exploration.

    The readings of a long run of pairs cannot all be enumerated;
    a comparison with a side too ambiguous to enumerate within the
    budget degrades to the counts the check judged by before the
    pairing comparison existed. Identical structures still pass,
    and a final pair crossed between families (‘b») passes too:
    the base check counts no difference there either. Within the
    budget the same crossed pair still fails — degradation is what
    the budget imposes, not a reading of the marks.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    source = "'a' " * 200 + "'b'"
    assert passes(checker.singlequoting, source, "«a» " * 200 + "«b»")
    assert passes(checker.singlequoting, source, "«a» " * 200 + "‘b»")
    assert fails(checker.singlequoting, "'a' and 'b'", "«a» and ‘b»")


def test_quoting_ten_pairs_with_stray_marks_pass_at_scale() -> None:
    """
    Ten sibling pairs plus a stray or nested tail exceed the
    exploration budget on both sides, so the comparison degrades
    to the counts the base check judges by, and the valid
    renderings pass — the behaviour the base check has for these
    texts. Five pairs stay within the budget and are read exactly
    (see test_quoting_five_pairs_with_stray_marks_are_read_exactly).
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    words = [f"w{i}" for i in range(10)]
    source = " and ".join(f"'{w}'" for w in words) + " and «note”"
    target = " and ".join(f"«{w}»" for w in words) + " and «note»"
    assert passes(checker.singlequoting, source, target)
    source = " and ".join(f"'{w}'" for w in words) + " and «A »B« C»"
    target = " and ".join(f"«{w}»" for w in words) + " and «A “B” C»"
    assert passes(checker.singlequoting, source, target)


def test_quoting_repair_never_dissolves_a_clean_pair() -> None:
    """
    A repair reading may only re-pair marks the plain reading of
    the same side leaves over: a pair the plain reading completes
    stays complete in every reading, so a target that nests two
    clean source pairs, or re-pairs the halves of a clean pair
    across families, has no reading of the source.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert fails(checker.singlequoting, "Save 'A' and ‘B’", "Save «A» and ‘B»")
    assert fails(checker.singlequoting, "Save 'A' and ‘B’", "Save «A» and «B’")
    assert fails(checker.singlequoting, "Save 'A' and 'B'", "Save «A “B”»")
    assert fails(checker.singlequoting, "Save 'A' and 'B'", "Save «A «B»»")


def test_quoting_stray_opener_does_not_launder_a_backwards_pair() -> None:
    """
    A backwards pair the target completes where the source only
    has an unclosed opening is not the source's structure: the
    stray opening stands before the pair, not around it, however
    the marks are re-read.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert fails(
        checker.singlequoting, "Save 'File' and «note", "Save ‘File» and «note"
    )
    assert fails(
        checker.singlequoting,
        "Save 'A' and 'B' and «note",
        "Save «A and «B «note»»",
    )


def test_quoting_glued_backwards_pair_hugs_one_word() -> None:
    """
    A closer that could complete the innermost pair may instead
    open a backwards pair only when the two marks hug exactly one
    word; an empty span, a separator, or two words do not open one.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        "Save 'x' and «A »word« C»",
        "Save «x» and «A “word” C»",
    )
    assert fails(checker.singlequoting, "'He said \"hi\" loudly'", "«He»«hi»")
    assert fails(checker.singlequoting, "'He said \"hi\" loudly'", "«He»/«hi»")
    assert fails(checker.singlequoting, "Save 'A' and 'B'", "Save ‘A»«B’")
    assert fails(
        checker.singlequoting,
        "Save 'x' and «A »two words« C»",
        "Save «x» and «A “two words” C»",
    )


def test_quoting_backwards_pair_inside_a_pair() -> None:
    """
    A multi-word pair written backwards inside a forwards pair is
    a reading of the source whenever the greedy scan admits it: the
    backwards opener matches no open pair, or closes inside the
    innermost pair.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        "'A' and 'He said \"hi there\" loudly'",
        "“He said »hi there« loudly” and «A»",
    )
    assert passes(
        checker.singlequoting,
        "'He said \"hi there\" loudly'",
        "«He said ’hi there‘ loudly»",
    )


def test_quoting_five_pairs_with_stray_marks_are_read_exactly() -> None:
    """
    Five sibling pairs plus a stray or nested tail stay inside the
    exploration budget, so their verdict is the exact one: the
    reordered rendering passes.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        "'a' 'b' 'c' 'd' 'e' and «note”",
        "«a» «b» «c» «d» «e» and «note»",
    )
    assert passes(
        checker.singlequoting,
        "'a' 'b' 'c' 'd' 'e' and «A »B« C»",
        "«a» «b» «c» «d» «e» and «A “B” C»",
    )


def test_singlequoting_comment_quotes_do_not_create_guillemets() -> None:
    """
    Whether the source's single quotes became guillemets is judged
    on the text with markup stripped: a quote inside an XML comment
    does not put the comparison on the guillemet branch. Outside
    the branch the comment's quotes count as they do on the plain
    comparison, so a target that keeps them in ASCII while the
    source's were converted fails there, as it did before the
    branch existed.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(checker.singlequoting, "<!-- 'a' --> Say \"hi\"", "Say hi")
    assert fails(
        checker.singlequoting,
        "<!-- 'a' --> Say \"hi\"",
        "<!-- 'a' --> Say \"hi\"",
    )


def test_doublequoting_comparison_text_is_not_a_tag() -> None:
    """
    A '<' followed by a space does not start a tag, so comparison
    text holding a quoted '>' is not markup: the quote the target
    dropped is still counted, as in the plain text reading.
    """
    checker = checks.StandardChecker()
    assert fails(
        checker.doublequoting,
        'a < b and x="1 > 2" and c > d',
        "a < b and x=1 > 2 and c > d",
    )


def test_french_apostrophes_inside_pairs() -> None:
    """
    A word-final apostrophe inside a pair the target closes later
    is an elision or possessive, not the pair's closer — also in a
    nested pair and in the spaced French rendering.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting, "'users’ \"file\" here'", "‘users’ «file» ici’"
    )
    assert passes(
        checker.singlequoting,
        "'He said \"users’ «x»\"!'",
        "‘He said ‘users’ «x»’!’",
    )
    assert passes(checker.singlequoting, "'users’ \"file\"'", "‘ users’ « file » ’")


def test_french_apostrophe_after_opening_marks() -> None:
    """
    An apostrophe right after an opening bracket or opening quote
    is in opening position: it does not close an earlier pair, so
    the pair's own closer later in the text still closes it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(checker.singlequoting, "Save 'a' and (»)", "Save ‘a’ and (’)")
    assert passes(checker.singlequoting, "Save 'a' and (’n)", "Save ‘a’ and (’n)")
    assert passes(checker.singlequoting, "Save 'a' and (»b«)", "Save ‘a’ and (’b‘)")


def test_singlequoting_guillemets_from_double_quotes_do_not_trigger() -> None:
    """
    Guillemets the conversion created from double quotes belong to
    doublequoting's comparison: they do not put singlequoting on
    the guillemet branch, so a translation that drops the single
    quotes the source never had is judged by the plain counts.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        'Open "Settings" and the users\' panel',
        "Open Settings and the users' panel",
    )
    assert passes(
        checker.singlequoting, "<a href='http'> Say \"hi\"", "<a href='http'> Say hi"
    )
    assert passes(checker.singlequoting, 'Use ` and "hi"', "Use ` and hi")
    # Guillemets created from single quotes — backtick pairs
    # included — do put the comparison on the branch.
    assert passes(checker.singlequoting, 'Use `file\' and "x"', "Use «file» and «x»")
    assert fails(
        checker.singlequoting,
        "Open \"Settings\" and the 'File' panel",
        "Open Settings and the «File» panel",
    )


def test_singlequoting_comment_quotes_count_outside_the_branch() -> None:
    """
    Outside the guillemet branch, quotes inside XML comments count
    exactly as they did before the branch existed: the plain count
    judges the text as it stands, comments included.
    """
    checker = checks.StandardChecker()
    assert fails(checker.singlequoting, "<!-- 'a' --> Hello", "Hello")
    assert passes(checker.singlequoting, "Open 'File'", "<!-- 'a' --> Open File")
    # Inside the branch the comment is markup: a comment before
    # genuine single quotes does not poison the comparison, even
    # when its closing delimiter carries an extra dash.
    fachecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(fachecker.singlequoting, "<!-- 'a' --> Say 'hi'", "Say «hi»")
    assert passes(fachecker.singlequoting, "<!-- x ---> 'File'", "«File»")


def test_doublequoting_comparison_without_space_is_not_a_tag() -> None:
    """
    A comparison whose quoted string is not the tag's last
    attribute is not markup either: with no space after the '<',
    text after the value still ends the span at the first '>',
    and dropping the quotes fails, as on the plain reading.
    """
    checker = checks.StandardChecker()
    assert fails(
        checker.doublequoting,
        'a<b and x="1 > 2" and c>d',
        "a<b and x=1 > 2 and c>d",
    )
    assert passes(
        checker.doublequoting,
        'a<b and x="1 > 2" and c>d',
        'a<b and x="1 > 2" and c>d',
    )
    # The two shapes that are tags: a crossing value that is the
    # last attribute (earlier attributes may be bare), and a tag
    # whose attributes are all assignments.
    assert passes(
        checker.doublequoting,
        'Use <option selected value="a > b">help',
        'Use <option selected value="a > b">help',
    )
    assert passes(
        checker.doublequoting,
        'Use <span title="a > b" class="c">help</span>',
        'Use <span title="a > b" class="c">help</span>',
    )


def test_quoting_stray_inside_a_pair_does_not_nest_siblings() -> None:
    """
    A stray mark inside a completed pair of its own family is the
    mark one of the pair's ends was there to meet: reading the
    pair as complete around it would dissolve two sibling pairs
    into a nested one, so such readings do not count, on either
    side of the comparison.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert fails(
        checker.singlequoting,
        "Save 'A' and 'B' and »C",
        "Save «A “B” C» and »D",
    )
    assert fails(
        checker.singlequoting,
        "Save 'A \"B\"' and »C",
        "Save «A» and «B» and »C",
    )
    assert fails(
        checker.singlequoting,
        "Save «C and 'A \"B\"'",
        "Save «C and «A» and «B»",
    )


def test_quoting_backwards_word_citation_after_unclosed_opening() -> None:
    """
    A backwards pair hugging a single word is a word citation: a
    loose opening earlier in the same gap does not launder it,
    because the source's own pair is what it renders. Over prose
    it is not a citation, and the laundering stays rejected.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        "Save 'File' and «note",
        "Save ‘note and »File«",
    )
    assert passes(
        checker.singlequoting,
        "Save 'A' and «note and 'File'",
        "Save ‘note and »File« and «A»",
    )
    assert fails(
        checker.singlequoting,
        "Save 'File' and «note",
        "Save ‘note and »two words«",
    )


def test_quoting_fully_crossed_target_never_degrades() -> None:
    """
    Degradation is for density, not for brokenness: a target whose
    every pair is crossed completes nothing in the greedy scan, so
    the comparison is judged by the pairing layer and fails — at
    six pairs, and at ten, where the well-formed forms degrade.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    source = " ".join(f"'{c}'" for c in "abcdef")
    target = " ".join(f"‘{c}»" for c in "abcdef")
    assert fails(checker.singlequoting, source, target)
    source = " ".join(f"'w{i}'" for i in range(10))
    target = " ".join(f"‘w{i}»" for i in range(10))
    assert fails(checker.singlequoting, source, target)


def test_quoting_repair_extends_one_reading() -> None:
    """
    A repair reading extends a single plain reading of the same
    text: pooling the leftovers of two different readings into a
    structure neither has is not a repair, while a repair among
    one reading's own leftovers stands.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert fails(
        checker.singlequoting,
        "Save 'A' »B and ‘C ‘D’",
        "Save ‘A «B “C” D» E»",
    )
    assert passes(
        checker.singlequoting,
        "Save 'A' »B and ‘C ‘D’",
        "Save «A» »B and ‘C ‘D’",
    )


def test_french_apostrophes_follow_the_pairing_structure() -> None:
    """
    Whether a word-final ’ is a possessive, an elision or a closer
    is read off the pairing of the whole text: an elision before a
    quotation does not take the pair before it, a possessive
    inside a pair is absorbed by the pairing on both sides, and a
    ’ in opening position — after a bracket or a slash — closes
    nothing.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        "'files' and \"doc\" and the 'assistant'",
        "‘files’ et « doc » et l’« assistant »",
    )
    assert passes(checker.singlequoting, '\'a\' and "b" and »"', "‘a’ et « b » et ’")
    assert passes(checker.singlequoting, "'a' and \"b\" and (»)", "‘a’ and «b» and (’)")
    assert passes(
        checker.singlequoting,
        "'He said \"users’ file!\"'",
        "‘He said ‘users’ file!’’",
    )
    assert passes(
        checker.singlequoting, "'users’ \"file\" here'", "‘users’ »file« ici’"
    )
    assert passes(
        checker.singlequoting, "'users’ \"file\" here'", "‘users’ ‘file’ ici’"
    )
    assert passes(checker.singlequoting, "Save 'a'/’n", "Save ‘a’/’n")
    assert passes(checker.singlequoting, "Save 'a'/»", "Save ‘a’/’")


def test_doublequoting_crossing_value_stops_at_the_first_gt() -> None:
    """
    A quoted value may cross several '>' and still be one tag's
    value: the crossing alternative's first class ends at the
    first '>', so the split inside the value is fixed and a run
    of '>' after an opening quote is read once, not retried at
    every split. Prose that merely looks like a comparison is
    not a tag, however many '>' its quoted string crosses.
    """
    checker = checks.StandardChecker()
    assert passes(
        checker.doublequoting, "<a x='1 > 2'>Say \"hi\"</a>", '<a>Say "hi"</a>'
    )
    assert fails(
        checker.singlequoting,
        "a < b and x='1 > 2' and c > d",
        "a < b and x=1 > 2 and c > d",
    )
    assert fails(checker.doublequoting, '<a x="' + ">" * 20000 + '" bad>', "hello")


def test_quoting_unpaired_double_quotes_are_subtracted_symmetrically() -> None:
    """
    The unpaired " the totals set aside are the greedy scan's
    to judge, and the scan reads a side whole or not at all:
    when one side's marks cross, neither side's loose " is
    subtracted, so a real count never stands against a zero.
    A side the scan can read keeps its subtraction, as before.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(checker.singlequoting, "Use '5\" screen'", 'Use «screen» 5"')
    assert passes(checker.singlequoting, "Use 5\" screen and 'File'", 'Use «5" File»')
    assert passes(
        checker.singlequoting,
        "Use '5\" screen' and 'File'",
        'Use «screen» 5" and «File»',
    )
    assert passes(
        checker.singlequoting,
        "Use 'File' and \\\"a «b \\\"c",
        'Use «File» and \\"a\\" «b',
    )


def test_singlequoting_quotes_inside_markup_do_not_trigger() -> None:
    """
    The guillemet comparison is triggered by the stripped text,
    on filterxml's own terms: a single quote inside a tag
    attribute, a CDATA section or a declaration is markup, not
    quotation, and the plain count judges the string alone.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        "<span xml:lang = 'en'>Say \"hi\"</span>",
        "<span>Say hi</span>",
    )
    assert passes(
        checker.singlequoting,
        '<a title="it is \'fine\'">Say "hi"</a>',
        "<a>Say hi</a>",
    )
    assert passes(checker.singlequoting, "<![CDATA[ 'a' ]]> Say \"hi\"", "Say hi")


def test_french_possessive_between_quotations() -> None:
    """
    A possessive standing between two quotations — a completed
    pair before it, the next mark opening the pair after it —
    is filtered like any other possessive: the pair before it
    is a quotation it follows, not one it could belong to.
    Everyday French puts the elision of l'« assistant » and the
    possessive of «doc» and users' «files» in exactly that
    place.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        "Open 'doc' and the 'assistant'",
        "Ouvrez « doc » et l’« assistant »",
    )
    assert passes(
        checker.singlequoting,
        "Open 'doc' and users’ 'files'",
        "Ouvrez « doc » et les « fichiers » des utilisateurs",
    )


def test_french_elisions_leave_the_pairing_space_first() -> None:
    """
    In-word elisions are removed before any reading is taken,
    so a text full of them does not spend the pairing budget
    on marks that are not quotations: the elision before the
    one real quotation is still judged, and removed.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    target = " ".join(["l’a"] * 12) + " l’« assistant »"
    assert passes(checker.singlequoting, "Open 'assistant'", target)


def test_french_possessive_before_many_pairs() -> None:
    """
    A word-final ’ that is the first mark of a text with no ‘
    anywhere is decided without the readings: no reading could
    complete a pair at it, hold it inside one, or complete a
    pair before it, so the possessive is filtered even when
    the text's many pairs put its readings over budget.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    source = "Open users’ " + " ".join(f"'w{i}'" for i in range(10))
    target = "Ouvrez " + " ".join(f"« w{i} »" for i in range(10))
    assert passes(checker.singlequoting, source, target)


def test_quoting_repair_witness_readings_are_admissible() -> None:
    """
    The witness set a repair extends is filtered by the same
    honesty as the readings themselves: a repair built on a
    reading the comparison would not sign — here the reading
    that leaves a closing mark inside the pair it is the
    counterpart of — launders that reading's dishonesty into
    a pair, and does not stand.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert fails(checker.singlequoting, "Save 'A' and ‘B and »C", "Save «A “B” C»")


def test_quoting_backwards_pairs_are_judged_by_the_same_ruler() -> None:
    """
    A backwards pair is judged with the same honesty as a
    forward one: a leftover that is the counterpart of either
    of its ends dissolves it, and a backwards pair holding a
    pair its own closing mark opens is the quotation's frame,
    not a quotation. A target that only flattens the source's
    nesting into word citations fails, at one word and at two.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert fails(
        checker.singlequoting,
        "Save »C and 'A \"B\"'",
        "Save »C and »A« and »B«",
    )
    assert fails(
        checker.singlequoting,
        "Save »C and 'A \"B\"'",
        "Save »C and »A one« and »B two«",
    )
    assert fails(
        checker.singlequoting,
        "Save 'A \"B\"' and «C",
        "Save »A« and »B« and «C",
    )


def test_quoting_degradation_follows_the_witness_reading() -> None:
    """
    Degradation follows why the budget blew, read off a witness
    reading: a target that crosses half of its twelve pairs
    leaves as many leftover marks ready to re-pair in the same
    gap as its witness paired off, and does not degrade; a
    valid text carrying a dozen loose marks of one role
    degrades, because those marks pair with nothing the
    witness left over; and a valid text whose witness must
    retire a crossed pair to read on — the mirror pair nested
    at depth four — still degrades.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    source = " ".join(f"'w{i}'" for i in range(12))
    target = " ".join([f"«w{i}»" for i in range(6)] + [f"‘w{i}»" for i in range(6, 12)])
    assert fails(checker.singlequoting, source, target)
    assert passes(
        checker.singlequoting,
        "'a' and 'He said \"hi\"' and " + "»" * 12,
        "«He said “hi”» and «a» and " + "»" * 12,
    )
    assert passes(
        checker.singlequoting,
        "'a' and 'He said \"hi\"' and " + "«" * 12,
        "«He said “hi”» and «a» and " + "«" * 12,
    )
    source = " ".join(f"'w{i}'" for i in range(10)) + " and «A ‘B «C ‘D’ E» F’ G»"
    target = " ".join(f"«w{i}»" for i in range(10)) + " and «A ‘B »C ‘D’ E« F’ G»"
    assert passes(checker.singlequoting, source, target)


def test_doublequoting_created_pairs_cannot_create_or_destroy_existing_ones() -> None:
    """
    The doublequoting bypass conserves the source's pairs.

    When the source has no double quotes of its own, the
    guillemets the conversion created from single quotes are
    singlequoting's to judge, and this check abstains over
    them. But the conversion may neither create nor destroy
    pairs of its own: the translation must present the same
    pairs in the same order, each pre-existing guillemet pair
    rendered as the pair it is. A fabricated pair, a dropped
    pre-existing pair, and a pre-existing pair rendered with
    another family's marks all fail; a created pair rendered
    with curly doubles, or kept in single quotes, passes.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert fails(checker.doublequoting, "Save 'File'", 'Save «File» and "extra"')
    assert fails(checker.doublequoting, "Save 'File'", "Save «File» and “extra”")
    assert fails(checker.doublequoting, "Save 'File'", "Save «File» and «extra»")
    assert fails(checker.doublequoting, "Use 'File' and «doc»", "Use «File» and doc")
    assert fails(checker.doublequoting, "Use 'File' and «doc»", "Use «File» and “doc”")
    assert passes(checker.doublequoting, "Use 'File' and «doc»", "Use “File” and «doc»")
    assert passes(checker.doublequoting, "Use 'File' and «doc»", "Use 'File' and «doc»")


def test_quoting_kept_double_quotes_are_scanned_as_converted() -> None:
    """
    Loose double quotes are certified in the conversion's terms.

    The conversion rewires the source's own double quotes into
    guillemet pairs, so a target that keeps those double quotes
    around an inner stray mark is scanned as the conversion
    reads it — its quotes paired — not as it stands, where the
    stray blocks the scan and the pair counts as two loose
    marks the converted source does not have.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "Use 'File' and \"a «box b\"",
        'Use «File» and "a «box b"',
    )
    assert passes(
        checker.singlequoting,
        "Use 'File' and \"a «box b\"",
        "Use «File» and “a «box b”",
    )
    # A target that loses one of the kept double quotes is
    # still caught.
    assert fails(
        checker.singlequoting,
        "Use 'File' and \"a «box b\"",
        'Use «File» and "a «box b',
    )


def test_french_possessive_after_a_pair_with_its_noun_after_it() -> None:
    """
    A possessive after a completed pair is filtered on its own
    structure: it closes nothing in any reading and stands
    outside every pair, so it is removed even though a pair
    precedes it — the pair it follows is not one it could
    belong to, and its noun still stands after it.
    """
    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        frchecker.singlequoting,
        "Open 'doc' and users’ file.",
        "Ouvrez « doc » et le fichier des utilisateurs.",
    )
    assert passes(
        frchecker.singlequoting,
        "Open 'doc' and users’ old 'file'.",
        "Ouvrez « doc » et l’ancien « fichier » des utilisateurs.",
    )


def test_french_closer_is_not_stolen_by_a_stray_inside_its_pair() -> None:
    """
    A word-final ’ that completes a pair in some reading is
    that pair's closer, even when another reading leaves it
    unpaired between two quotations with a stray mark inside
    its pair: the filter does not remove it, and the pairing
    comparison judges the text as it stands.
    """
    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        frchecker.singlequoting,
        "'a (») b' 'c'",
        "‘a (’) b’ «c»",
    )
    assert passes(
        frchecker.singlequoting,
        "'a («) b' 'c'",
        "‘a («) b’ «c»",
    )


def test_french_apostrophes_follow_the_witness_when_readings_blow() -> None:
    """
    When a text's readings cannot be enumerated, the witness
    reading decides its apostrophes: a word-final ’ the
    witness leaves unpaired, outside every pair it completes,
    is a possessive or an elision and is removed — not only
    when it happens to be the text's first mark.
    """
    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    source = " ".join(f"'w{i}'" for i in range(10)) + " and the 'assistant'"
    target = " ".join(f"« w{i} »" for i in range(10)) + " et l’« assistant »"
    assert passes(frchecker.singlequoting, source, target)
    source = "Open users’ and admins’ " + " ".join(f"'w{i}'" for i in range(10))
    target = "Ouvrez " + " ".join(f"« w{i} »" for i in range(10))
    assert passes(frchecker.singlequoting, source, target)


def test_quoting_degradation_counts_leftovers_by_role() -> None:
    """
    Degradation counts a gap's leftovers by role: the pairs
    they could still form are as many as the scarcer role in
    the gap, so a valid text with a dozen loose closers beside
    one loose opener degrades, while a target that crosses
    five of its eleven pairs — leftovers of both roles in the
    same gap, nearly half its structure — does not, at eleven
    pairs or at twenty.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    source = " ".join(f"'w{i}'" for i in range(11))
    target = " ".join([f"«w{i}»" for i in range(6)] + [f"‘w{i}»" for i in range(6, 11)])
    assert fails(checker.singlequoting, source, target)
    source = " ".join(f"'w{i}'" for i in range(20))
    target = " ".join(
        [f"«w{i}»" for i in range(11)] + [f"‘w{i}»" for i in range(11, 20)]
    )
    assert fails(checker.singlequoting, source, target)
    assert passes(
        checker.singlequoting,
        "'a' and 'He said \"hi\"' and ‘x and " + "»" * 12,
        "«He said “hi”» and «a» and ‘x and " + "»" * 12,
    )


def test_quoting_dense_marks_keep_their_verdict() -> None:
    """
    The degradation guard reads a dense text by a sweep.

    It does not test every leftover against every pair: these
    two shapes — thousands of loose marks at the top level,
    and thousands nested inside one another — keep the verdict
    the counts give them. (Their cost is measured in the
    production report; a test suite does not assert a clock.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'a' " * 10000 + "»" * 10000,
        "»" * 10000 + " " + "«a» " * 10000,
    )
    assert passes(
        checker.singlequoting,
        "'a' and " + "«" * 3000 + "»" * 3000 + "“" * 3000,
        "«a» and " + "«" * 3000 + "“" * 3000 + "»" * 3000,
    )


def test_doublequoting_template_conserves_every_preexisting_pair() -> None:
    """
    The bypass conserves pre-existing pairs of every family.

    A pair the source already had — forwards, backwards, or in
    curly singles — is not a slot a created pair may spend: it
    must be rendered as the pair it is. A doubled apostrophe
    is no pair at all, on either side: the conversion leaves
    it unpaired, so it opens no slot for a fabricated pair.
    And loose double marks are conserved as they stand: a
    fabricated loose mark of another family is no rendering
    of a pair, and a dropped loose mark is a lost one.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    # A pre-existing backwards pair, replaced or dropped.
    assert fails(checker.doublequoting, "Use 'File' and »doc«", "Use «File» and “doc”")
    assert fails(checker.doublequoting, "Use 'File' and »doc«", "Use «File» and doc")
    # A pre-existing backwards pair, kept as it is.
    assert passes(checker.doublequoting, "Use 'File' and »doc«", "Use «File» and »doc«")
    # A pre-existing ‘’ pair spent on a fabricated pair.
    assert fails(
        checker.doublequoting, "Use ‘note’ and 'File'", 'Use "extra" and «File»'
    )
    assert fails(
        checker.doublequoting, "Use ‘note’ and 'File'", "Use «extra» and «File»"
    )
    # The doubled apostrophe opens no slot, for any rendering.
    assert fails(checker.doublequoting, "Save 'File' and ''", 'Save «File» and "extra"')
    assert fails(checker.doublequoting, "Save 'File' and ''", "Save «File» and “extra”")
    assert passes(checker.doublequoting, "Save 'File' and ''", "Save «File» and ''")
    # Loose double marks of another family, fabricated.
    assert fails(checker.doublequoting, "Save 'File'", "Save «File» and «x ”y")
    # A loose pre-existing guillemet, kept loose or dropped.
    assert passes(checker.doublequoting, "Save 'File' and «x", "Save «File» and «x")
    assert fails(checker.doublequoting, "Save 'File' and «x", "Save «File» and x")


def test_doublequoting_wholesale_deletion_of_created_pairs() -> None:
    """
    A translation that renders none of several created pairs
    has deleted the text's quoting wholesale.

    A created pair dropped on its own is delegated to
    singlequoting, as is one dropped among renderings; but
    when the source created several pairs and the translation
    renders none of them, there is no rendering left for the
    delegation to cover — the base check fails that shape by
    its counts, and so does this one.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    source = " ".join(f"'w{i}'" for i in range(15))
    assert fails(checker.doublequoting, source, " ".join(f"w{i}" for i in range(15)))
    assert fails(checker.doublequoting, "Save 'a' and 'b'", "Save a and b")
    # One created pair dropped among renderings stays delegated.
    assert passes(
        checker.doublequoting,
        source,
        " ".join([f"«w{i}»" for i in range(14)] + ["w14"]),
    )
    assert passes(checker.doublequoting, source, " ".join(f"'w{i}'" for i in range(15)))


def test_quoting_kept_double_quotes_around_an_inner_single_mark() -> None:
    """
    Kept double quotes around an inner single mark are read
    in the conversion's terms, like the ones around a
    guillemet.

    The converted scan of such a target crosses — the mark
    the conversion pairs stands around an inner ‘ or “ — and
    certifies no loose double quotes at all: neither side's
    are subtracted, rather than the target's own scan standing
    in and counting the kept pair as two loose marks the
    converted source does not have.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "Use 'File' and \"a «box b\"",
        'Use «File» and "a ‘box b"',
    )
    assert passes(
        checker.singlequoting,
        "Use 'File' and \"a «box b\"",
        'Use «File» and "a “box b"',
    )
    # A target that loses one of the kept double quotes is
    # still caught, by the totals.
    assert fails(
        checker.singlequoting,
        "Use 'File' and \"a «box b\"",
        'Use «File» and "a ‘box b',
    )


def test_french_elision_before_a_quotation_at_scale() -> None:
    """
    At a scale where the readings blow, the witness still
    filters the elision before a quotation.

    The witness pairs the l' of l'« assistant » backwards over
    that very quotation, with the opening mark of the next
    one; the mark closes no pair in the witness and stands
    before an opening mark, so it is removed, as the readings
    leave it shadowed and unpaired when they can be read. An
    elision that honestly closes its own pair at the same
    scale — the l' of ‘l'assistant’ — is a pair's closer and
    stays.
    """
    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        frchecker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and the 'assistant' and 'other!'",
        " ".join(f"« w{i} »" for i in range(10)) + " et l’« assistant » et ‘autre!’",
    )
    assert passes(
        frchecker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and 'l'assistant'",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘l’assistant’",
    )


def test_french_sentence_final_possessive() -> None:
    """
    A possessive at the end of a sentence is filtered, on
    whichever side it stands.

    With sentence punctuation after it, the mark stands inside
    its sentence: on the converted source it closes nothing,
    and on a ‘’ side it completes a pair only in a reading
    that leaves the pair's own closer unpaired inside it —
    no honest completion — so both sides are filtered alike.
    A text that ends on the mark itself keeps the protection
    of the twin text: kept on both sides, and judged by the
    comparison. And a trailing mark that honestly completes
    its pair, period or not, is a closer and stays.
    """
    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        frchecker.singlequoting,
        "Open 'doc' for the users’.",
        "Ouvrez « doc » pour les utilisateurs.",
    )
    assert passes(
        frchecker.singlequoting,
        "Open the 'files' and users’.",
        "Ouvrez ‘files’ et users’.",
    )
    assert passes(
        frchecker.singlequoting,
        "Open the 'files' and users’",
        "Ouvrez ‘files’ et users’",
    )
    assert passes(
        frchecker.singlequoting,
        "Save 'files'.",
        "Sauvegardez ‘files’.",
    )


def test_french_nested_marks_at_scale_keep_their_verdict() -> None:
    """
    The witness path's inside computation is a sweep.

    Thousands of nested pairs used to make it walk every
    pair's span; the shape keeps the verdict the counts give
    it. (Its cost is measured in the production report; a test
    suite does not assert a clock.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'a' and " + "«" * 5000 + "»" * 5000 + " users’",
        "«a» and " + "«" * 5000 + "»" * 5000 + " users’",
    )


def test_quoting_degradation_needs_both_sides_unreadable() -> None:
    """
    Degradation is the verdict only when the layer reads
    neither side.

    When one side is readable, its totals judge the other:
    a target that deletes a readable source's pairs wholesale,
    fabricates pairs over a single pair, or re-renders every
    pair in another family fails by them, however dense the
    unreadable side is. And the double-quote bound stands at
    every scale: a target dense with well-formed pairs of
    ASCII double quotes the source never had fails by it
    even when both sides blow the budget, since the bound is
    read off the unconverted source, not off the layer.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    source = " ".join(f"'w{i}'" for i in range(15))
    # The readable target deletes, re-quotes or truncates the
    # unreadable source's pairs.
    assert fails(checker.singlequoting, source, " ".join(f"w{i}" for i in range(15)))
    assert fails(checker.singlequoting, source, "‘w0» «w1’")
    # The readable source has one pair; the target fabricates
    # fifteen, in guillemets or in double quotes.
    assert fails(checker.singlequoting, "Save 'File'", "Save «File»" + " «extra»" * 15)
    assert fails(checker.singlequoting, "Save 'File'", 'Save "File"' + ' "extra"' * 15)
    # Both sides unreadable: the bound still judges the
    # target's double quotes, and clean density still passes.
    assert fails(
        checker.singlequoting,
        source,
        " ".join([f"«w{i}»" for i in range(14)] + ['"w14"']),
    )
    assert passes(checker.singlequoting, source, " ".join(f"«w{i}»" for i in range(15)))
    assert fails(checker.singlequoting, source, " ".join(f'"w{i}"' for i in range(15)))


def test_doublequoting_attribution_follows_the_wrapped_text() -> None:
    """
    A pair is identified by what it wraps, not by its place.

    Clauses reorder in translation, so a pre-existing pair
    keeps its family wherever it now stands, and a created
    pair may be rendered after it. What may not happen is the
    swap the order alone cannot see: the created pair taking
    the pre-existing pair's family over the created pair's own
    text while the pre-existing pair's text is re-wrapped in
    another family — that is the pre-existing pair replaced.
    The mirror image is told apart by the same texts: the
    created pair dropped and the pre-existing pair kept over
    its own text is the inherited delegation.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    # Reordered clauses, both pairs present, families kept.
    assert passes(checker.doublequoting, "Use 'File' and «doc»", "Use «doc» and ‘File’")
    assert passes(checker.doublequoting, "Use 'File' and «doc»", "Use «doc» and “File”")
    assert passes(
        checker.doublequoting,
        "Use «a» and 'File' and »b«",
        "Use »b« and ‘File’ and «a»",
    )
    # Reordered and swapped: the pair over 'doc' changed family.
    assert fails(checker.doublequoting, "Use 'File' and «doc»", "Use “doc” and «File»")
    # The created pair dropped, the pre-existing pair kept.
    assert passes(checker.doublequoting, "Use 'File' and «doc»", "Use File and «doc»")
    # The created pair rendered, the pre-existing pair kept.
    assert passes(
        checker.doublequoting, "Save 'File' and «doc»", "Save «File» and «doc»"
    )


def test_doublequoting_french_elision_does_not_steal_the_created_pair() -> None:
    """
    An elision in the target is no pair of the template's.

    The witness pairs C'est's apostrophe backwards over the
    pre-existing guillemets; that reading does not make the
    elision the created pair's place — the guillemet pair is
    identified by its own text, and the elision's pair is the
    rendering that is left for the created pair.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.doublequoting, "Use «doc» and 'File'", "C’est «doc» et ‘File’"
    )
    assert passes(
        checker.doublequoting, "Use «doc» and 'File'", "C’est «doc» et “File”"
    )


def test_doublequoting_fabricated_empty_double_quotes_fail() -> None:
    """
    An empty "" in the target is a pair, and renders nothing.

    A pair of adjacent double quotes as they stand is not
    the doubled apostrophe: it takes a place in the
    template, and a source with no such pair cannot
    attribute it. The doubled apostrophe '' itself is no
    pair on either side: kept on both sides, it stays out
    of the template alike.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert fails(checker.doublequoting, "Save 'File'", 'Save «File» and ""')
    assert fails(
        checker.doublequoting,
        "Save 'File' and 'Doc'",
        'Save «File» and «Doc» and ""',
    )
    assert passes(checker.doublequoting, "Save 'File' and ''", "Save «File» and ''")


def test_doublequoting_escaped_apostrophes_are_not_pairs() -> None:
    r"""
    An escaped \' is a literal apostrophe, not a quotation.

    Two escapes in a source do not open a pair between
    them: the template reads neither as a mark, so there
    is no ghost pair to absorb a double pair the target
    fabricates, and escapes kept verbatim on both sides
    leave the one real pair to be rendered.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    source = "Use users\\' and admins\\' 'File'"
    assert fails(checker.doublequoting, source, 'Use «File» and "fabricated"')
    assert fails(checker.doublequoting, source, "Use «File» and “fabricated”")
    assert passes(checker.doublequoting, source, "Use users\\' and admins\\' «File»")
    assert passes(checker.doublequoting, source, "Use admins\\' and users\\' «File»")


def test_doublequoting_elision_does_not_destroy_a_preexisting_pair() -> None:
    """
    The elision of C’est is no mark in the template.

    Read as a mark, it pairs backwards over the quotation
    after it and takes that quotation's opening mark as
    its closer, orphaning the pair's own closer. Treated
    as the elision it is, the pre-existing ‘’ pair stands
    to be kept, in whichever family the created pair is
    rendered.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.doublequoting, "Use ‘doc’ and 'File'", "C’est ‘doc’ et « File »"
    )
    assert passes(
        checker.doublequoting, "Use ‘doc’ and 'File'", "C’est ‘doc’ et ‘File’"
    )
    assert passes(
        checker.doublequoting, "C’est 'File' and ‘doc’", "C’est «File» et ‘doc’"
    )


def test_doublequoting_anchor_reads_through_french_spaces() -> None:
    """
    The anchor compares the wrapped texts with the spaces
    a French rendering puts just inside its marks stripped.

    « doc » and «doc» wrap the same text: a pre-existing
    pair found over its own spaced text in another family
    is replaced, not rendered — and a pair found over its
    own text in its own family is kept, spaces or not.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert fails(
        checker.doublequoting,
        "Use «doc» and 'File'",
        "Utilisez “ doc ” et « File »",
    )
    assert fails(
        checker.doublequoting,
        "Use «doc» and 'File'",
        "Utilisez « File » et “ doc ”",
    )
    assert passes(
        checker.doublequoting,
        "Use 'File' and «doc»",
        "Utilisez « File » et « doc »",
    )


def test_doublequoting_unanchored_pairs_settle_preexisting_first() -> None:
    """
    A created pair with no text of its own left takes only
    what the pre-existing pairs leave.

    Dropping a created pair is the delegation; spending
    the one rendering of its family that a pre-existing
    pair needs is not. The pre-existing pairs settle
    first, each in its own family, in whatever order the
    clauses now stand — two pairs wrapping the same word
    included — and the created pair takes what is left,
    or is dropped.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.doublequoting, "Use 'File' and «doc»", "Use File and «document»"
    )
    assert passes(
        frchecker.doublequoting,
        "Use 'File' and «doc»",
        "Utilisez « dossier » et ‘Fichier’",
    )
    assert passes(checker.doublequoting, "Use 'x' and «x»", "Use «x» and ‘x’")
    assert passes(checker.doublequoting, "Use 'a' and «x» and «y»", "Use «y» and «x»")


def test_doublequoting_delegation_covers_a_minority_of_created_pairs() -> None:
    """
    The delegation drops a minority of the created pairs,
    never most of them.

    One created pair dropped is the inherited delegation,
    and seven of fifteen dropped still is; ten of a
    hundred rendered is wholesale deletion wearing the
    delegation's clothes, and the attribution fails it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    source = " ".join(f"'w{i}'" for i in range(100))
    assert fails(
        checker.doublequoting,
        source,
        " ".join(f"«w{i}»" for i in range(10)),
    )
    source = " ".join(f"'w{i}'" for i in range(15))
    assert fails(checker.doublequoting, source, " ".join(f"«w{i}»" for i in range(7)))
    assert passes(checker.doublequoting, source, " ".join(f"«w{i}»" for i in range(8)))


def test_french_witness_shadow_pair_does_not_orphan_a_closer() -> None:
    """
    At the witness scale, a backwards pair opened by a
    word-final ’ is that mark's shadow, not a quotation.

    The witness pairs l’ backwards over « assistant » and
    takes the ‘ of ‘autre’ as the shadow pair's closer;
    left in place, the shadow leaves autre’ standing as
    if it were loose, and the filter deletes a real
    closer. Read with the elision neutralized, the
    witness keeps the quotation whole: its own closer
    stays, on whichever side of the comparison the shape
    stands.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and the 'assistant' and 'other'",
        " ".join(f"« w{i} »" for i in range(10)) + " et l’« assistant » et ‘autre’",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and users’ old ‘file’",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’ancien « fichier » des utilisateurs",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and the users’ 'file'",
        " ".join(f"« w{i} »" for i in range(10)) + " et les users’ ‘file’",
    )


def test_french_pair_containing_a_possessive_keeps_its_closer() -> None:
    """
    A pair that contains a possessive is closed by its
    own closer.

    ‘les fichiers des users’ ici’ completes at its last
    mark only in a reading that leaves users’ unpaired
    inside it — but nothing but the last mark's own word
    stands between that shadow and it: the pair's text
    runs on to the mark, the shadow is a possessive the
    pair contains, and the completion is honest, so the
    closer stays. The twin shape keeps its verdict: in
    ‘files’ et users’ a whole phrase stands between the
    shadow and the last mark, and it is filtered (see
    test_french_sentence_final_possessive).
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        "'les fichiers des users’ ici'.",
        "‘les fichiers des users’ ici’.",
    )
    assert passes(
        checker.singlequoting,
        "'les documents des admins’ demain'.",
        "‘les documents des admins’ demain’.",
    )


def test_doublequoting_attribution_at_scale_keeps_its_verdicts() -> None:
    """
    Ten thousand sibling pairs and five thousand nested pairs keep their verdicts.

    The attribution gives the same verdicts at that scale
    as at any other. (Their cost is measured in the
    production report; a test suite does not assert a
    clock.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(checker.doublequoting, "'a' " * 10000, "«a» " * 10000)
    assert passes(
        checker.doublequoting,
        "'a' and " + "«" * 5000 + "x" + "»" * 5000,
        "«a» and " + "«" * 5000 + "y" + "»" * 5000,
    )


def test_singlequoting_a_dropped_loose_double_quote_is_doublequotings_mark() -> None:
    """
    A loose " the translation drops is not singlequoting's
    mark to count.

    The converted source of 'Use '5" screen'' cannot be read
    by the greedy scan — the " stands inside the pair the
    conversion made — so no scan certifies the source's
    loose ": the witness reading certifies them instead,
    and they stay subtracted from the totals. What judges
    the dropped " is doublequoting, whose own counts reject
    both targets here.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        "Use '5\" screen'",
        "Use «5 inches screen»",
    )
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        "Use '5\" screen' and 'File'",
        "Use «5 inches screen» and «File»",
    )
    assert passes(checker.singlequoting, "Use '5\" screen'", "Use «screen» 5")
    assert fails(checker.doublequoting, "Use '5\" screen'", "Use «screen» 5")


def test_doublequoting_apostrophes_before_a_quotation_are_not_marks() -> None:
    """
    An ASCII apostrophe that ends a word before a quotation
    is an elision or a possessive, not a quotation mark.

    The template reads the text's apostrophes as the rest
    of the module classifies them: l' and d' before « are
    elisions, and a word-final ' standing before a pair is
    a possessive. Neither opens, closes, nor stands loose
    in the template: the French sentence l'« assistant »
    keeps its pair, and two elisions do not pair with each
    other across the quotation between them.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.doublequoting,
        "Open the 'assistant'",
        "Ouvrez l'« assistant »",
    )
    assert passes(
        checker.doublequoting,
        "Open the 'assistant' and the 'help'",
        "Ouvrez l'« assistant » et d'« aide »",
    )
    assert passes(
        checker.doublequoting,
        "Open the 'assistant'",
        "Ouvrez l'‘assistant’",
    )
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(checker.doublequoting, "Save 'File'", "Save users' «File»")
    assert passes(
        checker.doublequoting,
        "Save 'File' and 'Doc'",
        "Save users' «File» and «Doc»",
    )


def test_doublequoting_word_final_curly_apostrophe_opens_no_pair() -> None:
    """
    A word-final ’ before a quotation opens no backwards
    pair in the template.

    The witness pairs l’ backwards over « assistant » with
    the ‘ of ‘doc’, and users’ backwards with the same ‘,
    destroying the pre-existing ‘’ pair on the side that
    carries the apostrophe. Read as the module classifies
    it — an elision or possessive is no quotation mark —
    the ‘’ pair stands whole on both sides.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.doublequoting,
        "Use 'assistant' and ‘doc’",
        "Utilisez l’« assistant » et ‘doc’",
    )
    assert passes(
        checker.doublequoting,
        "Open users’ 'assistant' and ‘doc’",
        "Ouvrez « assistant » et ‘doc’",
    )
    assert passes(
        checker.doublequoting,
        "Use ‘doc’ and 'File'",
        "Utilisez users’ ‘doc’ et «File»",
    )


def test_doublequoting_preexisting_pair_anchors_before_a_created_one() -> None:
    """
    When a created pair and a pre-existing pair wrap the
    same text, the pre-existing pair anchors first.

    The created pair may not spend the one rendering the
    pre-existing pair is identified by: 'File' rendered as
    ‘Fichier’ leaves «File» standing for the pair that was
    already there, and a pre-existing «File» found over its
    own text in “” is replaced, not rendered — on whichever
    side of the source the created pair stands.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.doublequoting,
        "Use 'File' and «File»",
        "Use ‘Fichier’ and «File»",
    )
    assert passes(
        checker.doublequoting,
        "Use 'File' and «File»",
        "Use File and «File»",
    )
    assert passes(
        checker.doublequoting,
        "Use «File» and 'File'",
        "Use «File» and ‘Fichier’",
    )
    assert passes(
        checker.doublequoting,
        "Use 'File' and «Doc»",
        "Use «other» and “File”",
    )
    assert fails(
        checker.doublequoting,
        "Use 'File' and «File»",
        "Use «other» and “File”",
    )
    assert fails(
        checker.doublequoting,
        "Use 'File' and «File»",
        "Use “File” and «other»",
    )


def test_french_pair_closer_after_a_plural_word_stays() -> None:
    """
    A pair whose last word ends in s is still closed by
    its own closer when a possessive stands inside it.

    What makes the completion honest is not the shape of
    the candidate's word but what stands between the
    shadow and the candidate: nothing but the candidate's
    own word — the pair's text runs on to the candidate,
    and the shadow is a possessive the pair contains. In
    ‘files’ et users’ a whole phrase stands between them,
    and the candidate is the possessive after the pair
    (see test_french_sentence_final_possessive).
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        "'les fichiers des users’ disponibles'.",
        "‘les fichiers des users’ disponibles’.",
    )
    assert passes(
        checker.singlequoting,
        "'les listes des users’ complètes'.",
        "‘les listes des users’ complètes’.",
    )


def test_french_witness_reads_what_stands_inside_a_pair() -> None:
    """
    At the witness scale, what stands inside a pair is
    read as the readings read it at scale one.

    A possessive inside a ‘’ pair whose closer the witness
    takes early is no closer: the pair's own closer,
    standing after it with nothing but its own word
    between them, stays — both marks stay, as both stay
    when the readings can be enumerated. And an elision
    before a nested quotation is removed even though it
    stands inside the outer pair: it closes nothing, and
    the mark after it opens.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " et 'les fichiers des users’ ici'.",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘les fichiers des users’ ici’.",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and 'He said \"hi\" loudly'",
        " ".join(f"« w{i} »" for i in range(10)) + " et « l’« hi » ici »",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " et 'les fichiers des users’ ici'",
        " ".join(f"« w{i} »" for i in range(10))
        + " et « les fichiers des users’ ici »",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and 'files' and users’.",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘files’ et users’.",
    )


def test_doublequoting_delegation_stops_where_singlequoting_degrades() -> None:
    """
    Where the companion comparison degrades, the delegation
    covers only a created pair whose text still stands as
    a segment.

    Where both sides of the companion comparison blow the
    signature budget and degrade to the counts, the counts
    are blind to a deleted pair, and no check is left that
    sees it — the base's doublequoting counts saw such
    deletions, and rejected them. So where the companion
    degrades, a created pair that was not rendered is
    delegated only when the text it wraps still stands in
    the target as a bare segment of its own — the whole of
    a span outside every pair: the pair's quoting is the
    companion's to judge, and its text is present to be
    judged, standing where a rendering of the pair would
    have stood. A pair whose text is gone is a deletion no
    check judges, at any fraction — ten of twenty, one of
    fifteen and one of eleven alike. (An earlier form of
    this test passed the two minority deletions on the
    strength of their fraction; that adjudication is
    withdrawn — the shapes are the same, and the fraction
    was the only thing that ever distinguished them. A
    later form covered any pair whose text still stood
    anywhere bare; that reading is withdrawn too — ten
    dropped words standing together in one tail span are
    one span, not ten segments, and the drop of each is a
    deletion no check judges. See
    test_doublequoting_delegation_covers_a_whole_bare_segment.)
    Where the companion does not
    degrade it judges the drop itself, and the delegation
    stands there at any fraction (see
    test_doublequoting_delegation_covers_a_minority_of_created_pairs).
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    source = " ".join(f"'w{i}'" for i in range(20))
    assert fails(
        checker.doublequoting,
        source,
        " ".join(f"«w{i}»" for i in range(10)),
    )
    source = " ".join(f"'w{i}'" for i in range(11))
    assert fails(
        checker.doublequoting,
        source,
        " ".join(f"«w{i}»" for i in range(10)),
    )
    source = " ".join(f"'w{i}'" for i in range(15))
    assert fails(
        checker.doublequoting,
        source,
        " ".join(f"«w{i}»" for i in range(14)),
    )
    # The same fifteen pairs, the dropped pair's word left
    # standing bare: the text stands, and the delegation
    # covers it.
    assert passes(
        checker.doublequoting,
        source,
        " ".join([f"«w{i}»" for i in range(14)] + ["w14"]),
    )
    # Twenty pairs, ten rendered and ten standing bare in
    # one tail span: no dropped word is a segment of its
    # own, and the attribution fails.
    source = " ".join(f"'w{i}'" for i in range(20))
    assert fails(
        checker.doublequoting,
        source,
        " ".join([f"«w{i}»" for i in range(10)] + [f"w{i}" for i in range(10, 20)]),
    )
    # Nine standing bare in one span and one gone: the
    # attribution fails the same way.
    assert fails(
        checker.doublequoting,
        source,
        " ".join([f"«w{i}»" for i in range(10)] + [f"w{i}" for i in range(10, 19)]),
    )


def test_french_witness_stolen_closer_is_no_shadow() -> None:
    """
    A pair's own closer is no member of the next shadow's run.

    At the witness scale each block's elision takes the next
    pair's opening mark as its backwards pair, and the pair's
    own closer stands below the next block's elision on the
    stack. Deriving the suspects from the one reading must
    stop the later elision's run at that closer: read with
    the earlier elision neutralized, the closer closes its
    own pair — neutralizing it with the run would orphan the
    pair, and the translation that keeps every pair would
    fail.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    source = (
        " ".join(f"'w{i}'" for i in range(10)) + " and the 'assistant' and 'other'" * 2
    )
    target = (
        " ".join(f"« w{i} »" for i in range(10)) + " et l’« assistant » et ‘autre’" * 2
    )
    assert passes(checker.singlequoting, source, target)


def test_french_witness_shadow_run_keeps_its_verdict() -> None:
    """
    Five thousand elisions shadowing one opening mark
    keep their verdict.

    Each x’ opens a backwards pair the witness completes
    at the trailing ‘, one shadow behind the next; the
    filter reads the whole run off the one reading and
    removes every shadow. (Their cost is measured in the
    production report; a test suite does not assert a
    clock.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'a' and " + "x’ " * 5000 + "‘",
        "«a» and " + "x’ " * 5000 + "‘",
    )


def test_doublequoting_leaves_single_quote_pairs_to_singlequoting() -> None:
    """
    A ‘’ pair is singlequoting's pair, not this check's.

    The bypass conserves the pairs of the double families
    («», “” and ""); a pre-existing ‘’ pair is not one of
    them. Deleting it, or rendering it in ASCII single
    quotes, is not this check's to flag — singlequoting
    flags the deletion itself — and a ‘’ pair fabricated in
    the target takes no part here either.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(checker.doublequoting, "Use ‘note’ and 'File'", "Use note and «File»")
    assert passes(
        checker.doublequoting, "Use ‘note’ and 'File'", "Use 'note' and «File»"
    )
    assert fails(checker.singlequoting, "Use ‘note’ and 'File'", "Use note and «File»")
    checker_fa = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(checker_fa.doublequoting, "Use 'File'", "Use ‘note’ and «File»")


def test_doublequoting_loose_marks_are_read_off_the_text() -> None:
    """
    A loose apostrophe or backtick is no loose double mark.

    The pair template reads a text with ' and ` relabeled
    as double quotes, so the pairs can be read; the loose
    marks are read off the text as it stands. A trailing
    users', a lone backtick and an unclosed ' are not
    double quotation marks, on either side.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(checker.doublequoting, "Save 'File'", "Save «File» for users'")
    assert passes(checker.doublequoting, "Save 'File'", "Save «File» and `")
    assert passes(checker.doublequoting, "Save 'File'", "Save «File» and 'unclosed")


def test_french_witness_stolen_closer_at_the_top_of_the_stack() -> None:
    """
    A real closer whose opening an elision stole is no shadow.

    At the witness scale l’ takes the ‘ of ‘autre’ as its
    shadow pair's closer; autre’ then stands on the stack
    as if it were an elision itself, and the next pair's
    opening completes a shadow pair at it. Read in cascade
    order it is no suspect: with l’ neutralized, autre’
    closes its own pair — the run derivation must rescue
    it by the opening that was stolen from it, not
    neutralize it with the run it seemed to open.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'assistant' and 'other' and 'end'",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« assistant » et ‘autre’ et ‘fin’",
    )


def test_french_witness_stolen_closer_below_an_inner_pair() -> None:
    """
    The rescue reads the stolen opening, not the nearest one.

    The pair autre’ belongs to stands around an inner « x »
    pair: the opening mark nearest autre’ is that pair's,
    which closed on its own closer, and tells nothing. The
    opening that was stolen from autre’ is the ‘ an earlier
    elision took, two marks earlier; deriving the later
    elision's run must stop at autre’ by that opening, in
    cascade order, and leave it standing.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'assistant' and 'other \"x\" end' and the 'help'",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« assistant » et ‘autre « x » fin’ et l’« aide » et ‘fin’",
    )


def test_doublequoting_two_word_final_apostrophes_before_a_pair() -> None:
    """
    Two word-final ’ before a pre-existing ‘’ pair leave it whole.

    users’ and l’ both stand before ‘doc’; neither pairs
    with the other across the quotation between them, and
    the phantom dissolution does not leave the second to
    be read against the real pair's opening — the pair
    stands, and the created pair takes its «» rendering.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.doublequoting,
        "Open 'assistant' and ‘doc’",
        "Ouvrez users’ et l’« assistant » et ‘doc’",
    )


def test_singlequoting_loose_double_quote_certified_on_both_sides() -> None:
    """
    A side the greedy scan cannot read keeps its loose ".

    The scan reads neither side here — a kept pair stands
    around a mark of another family on both — so the totals
    are certified by the witness reading on both sides, as
    the source's were when the scan could not read it
    alone: the dropped loose " is not charged to
    singlequoting on either side, and doublequoting judges
    it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "Use '5\" screen' and «a ‘b »",
        "Use «5 inches screen» and «a ‘b »",
    )
    assert passes(
        checker.singlequoting,
        "Use 5\" screen and \\'File\\' and «a ‘b »",
        "Use 5 inches screen and «File» and «a ‘b »",
    )


def test_french_witness_elision_rule_respects_the_text_between() -> None:
    """
    An elision belongs to the quotation that follows it directly.

    At the witness scale a possessive inside a pair, with a
    phrase of text between it and the nested pair after it,
    is no elision before that pair: the exact reading at
    one pair keeps it, and the witness path reads it the
    same way. Only a mark standing directly before the
    opening mark — nothing but whitespace between — is the
    elision that belongs to that quotation.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and 'users’ old \"file\"'",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘users’ old « file »’",
    )


def test_witness_and_template_cost_shapes_keep_their_verdicts() -> None:
    """
    The shapes the cost probes measure keep their verdicts.

    (Their costs are measured in the production report; a
    test suite does not assert a clock.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'a' " * 100 + "x’ " * 100,
        "«a» " * 100 + "x’ " * 100,
    )
    assert passes(
        checker.singlequoting,
        "'a' and " + "«" * 50 + "x’ ‘" * 50,
        "«a» and " + "«" * 50 + "x’ ‘" * 50,
    )
    assert passes(
        checker.doublequoting,
        "'a' and " + "x’ " * 50 + "«" * 50,
        "«a» and " + "x’ " * 50 + "«" * 50,
    )


def test_doublequoting_created_pair_rendered_with_single_quotes_counts() -> None:
    """
    A created pair rendered ‘’ is rendered.

    The ‘’ family is singlequoting's to conserve: a
    pre-existing ‘’ pair takes no part in this check (see
    test_doublequoting_leaves_single_quote_pairs_to_singlequoting).
    But a pair this check's own source created, which the
    translation renders in that family, has been rendered:
    the rendering stands in the target for the created pair
    to take, and a fabricated ‘’ pair beside it is left for
    singlequoting to judge, as a kept one is.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(checker.doublequoting, "Save 'a' and 'b'", "Save ‘a’ and ‘b’")
    assert passes(checker.doublequoting, "'a' and 'b' and 'c'", "« a » et ‘b’ et ‘c’")
    assert passes(
        checker.doublequoting,
        "Use 'a' and 'b' and «doc»",
        "Use «doc» and ‘a’ and ‘b’",
    )
    # The created pair rendered ‘’ while the pre-existing
    # ‘’ pair is deleted outright: the rendering counts, and
    # the deletion is singlequoting's.
    assert passes(checker.doublequoting, "Use ‘note’ and 'File'", "Use ‘File’ and note")
    checker_fa = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(checker_fa.doublequoting, "Save 'File'", "Save ‘File’ and ‘extra’")


def test_doublequoting_single_quote_rendering_takes_no_preexisting_place() -> None:
    """
    A ‘’ pair renders no pre-existing pair of another family.

    A pre-existing «» pair whose text the target wraps in ‘’
    has been replaced, not rendered: the single-quote pair
    may not take its place in the attribution, and the
    attribution fails.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert fails(checker.doublequoting, "Use «doc» and 'File'", "Use ‘doc’ and «File»")


def test_doublequoting_delegation_covers_a_whole_bare_segment() -> None:
    """
    In the degraded zone, a dropped pair's text must stand as a segment.

    Where the companion comparison degrades, the delegation
    covers a dropped created pair only when the text it
    wraps survives in the target as a bare segment of its
    own — the whole of a span outside every pair, the way
    the pair's rendering would have stood as a segment. A
    word that survives only inside a larger bare span — ten
    dropped words in one tail, two sharing one gap — has
    lost its segment, as a word standing inside a rendered
    pair has: the drop is a deletion no check judges. A
    created pair that wraps nothing but whitespace has no
    text to stand as a segment, and is judged like any
    other dropped pair.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    # Two dropped pairs, each word alone in its own gap.
    source = " ".join(f"'w{i}'" for i in range(15))
    assert passes(
        checker.doublequoting,
        source,
        " ".join([f"«w{i}»" for i in range(12)] + ["w12", "«w13»", "w14"]),
    )
    # Two dropped pairs whose words share one gap.
    assert fails(
        checker.doublequoting,
        source,
        " ".join([f"«w{i}»" for i in range(13)] + ["w13 and w14"]),
    )
    # The dropped pair's text standing inside a rendered pair.
    assert fails(
        checker.doublequoting,
        source,
        " ".join([f"«w{i}»" for i in range(13)] + ["«w13 w14»"]),
    )
    # Ten dropped pairs standing bare in one tail span.
    source = " ".join(f"'w{i}'" for i in range(20))
    assert fails(
        checker.doublequoting,
        source,
        " ".join([f"«w{i}»" for i in range(10)] + [f"w{i}" for i in range(10, 20)]),
    )
    # Created pairs that wrap only a space, dropped.
    source = " ".join(f"'w{i}'" for i in range(10)) + " ' ' ' ' ' ' ' '"
    assert fails(
        checker.doublequoting,
        source,
        " ".join(f"«w{i}»" for i in range(10)),
    )


def test_french_word_walk_reads_the_candidates_own_alphabet() -> None:
    """
    A word may hold digits and underscores, for every reader of it.

    The marks this filter collects as candidates are the
    ones that end a word of letters, digits or underscores;
    a reader that walks the word a mark ends walks the same
    alphabet. A closer after v2, file_1 or 2026 is the
    pair's own closer, with the possessive the pair contains
    standing before it — the word runs on to the mark.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        "'les fichiers des users’ v2'.",
        "‘les fichiers des users’ v2’.",
    )
    assert passes(
        checker.singlequoting,
        "'les fichiers des users’ file_1'.",
        "‘les fichiers des users’ file_1’.",
    )
    assert passes(
        checker.singlequoting,
        "'les fichiers des users’ 2026'.",
        "‘les fichiers des users’ 2026’.",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " et 'les fichiers des users’ v2'.",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘les fichiers des users’ v2’.",
    )


def test_french_witness_possessive_outside_a_pair_is_no_elision() -> None:
    """
    The text-between rule binds a possessive inside a pair, not outside one.

    A word-final ’ inside a completed pair, with a phrase
    between it and the nested pair after it, belongs to no
    quotation after it and stays (see
    test_french_witness_elision_rule_respects_the_text_between).
    A word-final ’ that stands outside every pair the
    witness completes — the users’ between two quotations,
    with a phrase of text before the next opening mark — is
    read as the readings at one pair read it: it closes
    nothing, and the filter removes it, so the comparison
    sees the possessive on both sides alike.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other' and users’ and the 'help' and 'end!'",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘autre’ et users’ et l’« aide » et ‘fin!’",
    )


def test_rescued_scan_shape_keeps_its_verdict() -> None:
    """
    The rescued-closer scan shape at small scale keeps its verdict.

    (Its cost is measured in the production report; a test
    suite does not assert a clock.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'a' and " + "x’ ‘a’ " * 100,
        "«a» and " + "x’ ‘a’ " * 100,
    )


def test_french_claimed_trailing_reads_the_candidates_own_alphabet() -> None:
    """
    The text trailing a nested pair is read in the candidates' own alphabet.

    A pair closes around a word-final ’ with exactly one
    pair between it and the closer when the text that trails
    the nested pair is the closer's own word — and a word of
    the text is a run of the characters the filter collects
    candidates by: letters, digits and underscores alike. A
    trailing v2 or file_1 claims the mark in front of the
    nested pair exactly as a trailing word of letters does;
    a reader that stops at a digit reads a phrase into a
    word and leaves the possessive standing where the pair
    it stands in is judged without it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        "'users’ \"file\" v2'",
        "« « fichier » v2 des utilisateurs »",
    )
    assert passes(
        checker.singlequoting,
        "'users’ \"file\" file_1'",
        "« « fichier » file_1 des utilisateurs »",
    )


def test_doublequoting_spare_phase_leaves_single_quote_renderings() -> None:
    """
    A spare is taken from the double families while one stands.

    What no wrapped text identifies, the families settle: a
    created pair that finds no anchor takes a rendering that
    is left — of a double family first, the families this
    check conserves. A ‘’ rendering standing in the target
    belongs to a pre-existing pair of that family, or to no
    pair this check judges: a created pair that spends it as
    its spare while a double rendering stands next to it
    leaves that rendering untaken, and a translation that
    kept both pairs fails. A ‘’ pair is a created pair's
    spare only when no double-family rendering stands (see
    test_doublequoting_spare_takes_a_single_rendering_when_no_double_stands).
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.doublequoting,
        "Use ‘note’ and 'File'",
        "Utilisez ‘note’ et « Fichier »",
    )
    assert passes(
        checker.doublequoting,
        "Use ‘File’ and 'File'",
        "Use ‘File’ and «File»",
    )
    assert passes(
        checker.doublequoting,
        "Save 'File'",
        "Enregistrez ‘extra’ et « Fichier »",
    )


def test_french_witness_trailing_apostrophe_is_left_to_the_comparison() -> None:
    """
    A trailing ’ is the comparison's to judge, on the witness path too.

    A word-final ’ that is the text's last mark, the text
    ending on it, with a pair completed before it, is
    indistinguishable from a pair's own closer: the exact
    readings leave it standing, and the witness path reads
    it the same way — the mark the witness happens to leave
    unpaired after another mark took its opening is not the
    filter's to remove. Whether the sentence carries its
    terminator inside the pair or not at all, the mark is
    read one way.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other' and users’ and the 'help' and 'end'",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘autre’ et users’ et l’« aide » et ‘fin’",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other' and users’ and admins’ and 'end'",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘autre’ et users’ et admins’ et ‘fin’",
    )


def test_french_witness_pair_closed_early_reads_the_claimed_shape() -> None:
    """
    A pair the witness closes early is read as the exact path reads it.

    When the witness completes a ‘’ pair at a word-final ’
    and the pair's own closer stands loose after it, with
    exactly one completed pair between the mark and that
    closer, the nested pair following the mark directly and
    nothing but a word trailing it, the mark stood before
    the nested quotation — the place a possessive stands —
    and the filter removes it, as the claimed rule of the
    exact readings removes it at one pair. The closer the
    witness orphaned stays, and the pair is judged whole.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and 'users’ \"file\"'",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘users’ «file»’",
    )


def test_doublequoting_degraded_segment_fingerprint_is_always_read() -> None:
    """
    A bare segment is identified by its fingerprint whenever segments judge.

    The segment a dropped pair is covered by is the pair's
    text standing as a whole bare span, identified as the
    pairs themselves are identified — by length, edges and
    fingerprint. The fingerprint is part of that identity
    whenever the segment rule runs: a segment whose middle
    changed under the same length and the same edges is not
    the pair's text, whether or not any wrapped text of the
    source's survived to make the attribution build its
    fingerprints for its own purposes.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert fails(
        checker.doublequoting,
        " ".join(f"'word{i}'" for i in range(14))
        + " '"
        + "a" * 32
        + "XXXX"
        + "b" * 32
        + "'",
        " ".join(f"«mot{i}»" for i in range(14)) + " " + "a" * 32 + "YYYY" + "b" * 32,
    )
    assert passes(
        checker.doublequoting,
        " ".join(f"'word{i}'" for i in range(14))
        + " '"
        + "a" * 32
        + "XXXX"
        + "b" * 32
        + "'",
        " ".join(f"«mot{i}»" for i in range(14)) + " " + "a" * 32 + "XXXX" + "b" * 32,
    )


def test_doublequoting_degraded_drops_have_a_ceiling() -> None:
    """
    In the degraded zone, drops at or past the rendered count are deletions.

    Where the companion comparison degrades, the segment
    rule covers a dropped pair whose text stands as a whole
    bare segment — one word alone in a gap, however the
    drops are interleaved. But a text that drops as many
    pairs as it renders has lost half its quoting to a zone
    no other check reads: the segments it stands in are the
    gaps the drops themselves made, and standing in them is
    no evidence the pairs were delegated. Below that line
    the segment rule judges drop by drop, as it judges one
    of fifteen.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert fails(
        checker.doublequoting,
        " ".join(f"'w{i}'" for i in range(100)),
        " ".join(f"«w{i}»" if i % 2 == 0 else f"w{i}" for i in range(100)),
    )
    assert fails(
        checker.doublequoting,
        " ".join(f"'w{i}'" for i in range(19)),
        " ".join(f"«w{i}»" if i % 2 else f"w{i}" for i in range(19)),
    )
    assert passes(
        checker.doublequoting,
        " ".join(f"'w{i}'" for i in range(30)),
        " ".join(f"«w{i}»" if i % 3 else f"w{i}" for i in range(30)),
    )


def test_witness_speculative_walk_shape_keeps_its_verdict() -> None:
    """
    The speculative-walk shape keeps its verdict at small scale.

    (Its cost is measured in the production report; a test
    suite does not assert a clock. The shape is the one
    whose heads are each the closer of a stolen pair: five
    thousand frames stand below each head, and no walk over
    them can change a verdict the head's own rescue already
    settled.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'z' and " + "x’ " * 200 + "« l’ ‘ » " + "a’ ‘ " * 200,
        "«z» and " + "x’ " * 200 + "« l’ ‘ » " + "a’ ‘ " * 200,
    )


def test_doublequoting_spare_takes_a_single_rendering_when_no_double_stands() -> None:
    """
    A created pair rendered ‘’ has been rendered, spare included.

    What no wrapped text identifies, the families settle: a
    created pair that finds no anchor takes a rendering that
    is left. It takes a double-family rendering first — a ‘’
    pair spent while a double rendering stands untaken
    beside it leaves that rendering to fail the attribution,
    though the translation rendered both. But a ‘’ pair is
    not invisible to this check: when no double-family
    rendering stands, the ‘’ pair a created pair takes as
    its spare is its rendering, exactly as the anchor holds
    when the pair's own text identifies it — a translation
    that renders its created pairs in the single family has
    rendered them, in whatever order the renderings stand.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.doublequoting,
        "Save 'File' and 'Doc'",
        "Enregistrez ‘Fichier’ et ‘Document’",
    )
    assert passes(
        checker.doublequoting,
        "Save 'File' and 'File'",
        "Save ‘File’ and ‘File’",
    )
    assert passes(
        checker.doublequoting,
        " ".join(f"'word{i}'" for i in range(11)),
        " ".join(f"« mot{i} »" for i in range(10)) + " ‘mot10’",
    )
    assert passes(
        checker.doublequoting,
        "Use 'a' and 'b'",
        "Utilisez « x » et ‘y’",
    )
    assert passes(
        checker.doublequoting,
        "Use 'a' and 'b'",
        "Utilisez ‘y’ et « x »",
    )
    assert passes(
        checker.doublequoting,
        " ".join(f"'word{i}'" for i in range(11)),
        "‘mot0’ " + " ".join(f"« mot{i} »" for i in range(1, 11)),
    )


def test_french_witness_rescue_is_the_earlier_candidates() -> None:
    """
    A stolen opening's rescue belongs to the earlier candidate.

    The suspects of a dense text are read in cascade order:
    each run is neutralized and the text read again, and the
    mark the cascade reaches first for a stolen opening is
    that opening's own closer. The derivation from the one
    reading decides the claims the same way — in the order
    of the text, not of the stack. Here l’ takes the ‘ of
    ‘autre’, and two word-final ’ stand below the next
    shadow's head: autre’, which closes ‘autre’ once l’ is
    neutralized, and users’, which stands later in the text
    though higher on the stack. The rescue is autre’'s;
    users’ is the head's shadow and is neutralized with it,
    and the ‘fin’ after them keeps its own closer — with
    sentence punctuation after it, with another quotation
    after it, alike: a mark that follows the pair is no part
    of who closes the stolen opening.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other' and users’ and the 'help' and 'end'.",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘autre’ et users’ et l’« aide » et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other' and users’ and the 'help' and 'end' and 'ok'",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘autre’ et users’ et l’« aide » et ‘fin’ et « ok »",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other' and users’ and admins’ and 'end'.",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘autre’ et users’ et admins’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other' and users’ and the 'help' and 'end',",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘autre’ et users’ et l’« aide » et ‘fin’,",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other' and users’ and the 'help' and 'end'?",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘autre’ et users’ et l’« aide » et ‘fin’?",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other' and users’ and the 'help' and 'end' and 'ok'",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘autre’ et users’ et l’« aide » et ‘fin’ et ‘ok’",
    )


def test_french_witness_orphaned_closer_answers_for_the_pairs_inside() -> None:
    """
    An orphaned closer answers for the pairs its pair contains.

    The witness closes the pair ‘users’ …’ early at the
    possessive, and its own closer stands loose after it.
    What stands between them here is the nested pair the
    outer pair contains and the closer's own word: the
    pair's text runs on over its own content to its closer,
    as the exact readings hold — a pair that holds a
    completed pair of its own is a quotation containing a
    quotation, and its closer answers for the whole of it.
    The closer stays, with sentence punctuation after it,
    without it, and with a longer word of its own.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and 'users’ \"file\" here'.",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘users’ «file» ici’.",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and 'users’ \"file\" here'",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘users’ «file» ici’",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and 'users’ \"file\" available'.",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘users’ «file» disponibles’.",
    )


def test_french_witness_claimed_closer_may_open_a_backwards_pair() -> None:
    """
    A claimed pair's closer may open a backwards pair in the witness.

    The witness completes the pair at the possessive
    ‘users’ …, and the pair's own closer stands right after
    the nested pair — where the witness, pairing it
    backwards with the ‘ of the ‘ok’ after it, reads it as
    an opener instead. The readings read it as the outer
    pair's closer and pair the ‘ok’ with its own mark: the
    claim the exact path makes is the same one, and the
    possessive in front of the nested pair is removed, at
    scale as at one pair.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and 'users’ \"file\"' and 'ok'",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘users’ «file»’ et ‘ok’",
    )
    assert passes(
        checker.singlequoting,
        "'users’ \"file\" here'.",
        "‘users’ «file» ici’.",
    )


def test_loose_mark_scan_shape_keeps_its_verdict() -> None:
    """
    The loose-mark scan shape keeps its verdict at small scale.

    (Its cost is measured in the production report; a test
    suite does not assert a clock. The shape is the one
    whose claimed questions each faced a tail of loose
    opening marks of another family standing between the
    nested pair and any closer.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'a' and " + "‘x’ «y» " * 200 + "«" * 200,
        "«a» and " + "‘x’ «y» " * 200 + "«" * 200,
    )


def test_stolen_opening_before_the_block_keeps_its_verdict() -> None:
    """
    The stolen-opening-before-the-block shape keeps its verdict.

    (Its cost is measured in the production report; a test
    suite does not assert a clock. The shape is the round-13
    speculative walk with the theft standing before the
    block of frames instead of after it: one stolen ‘
    stands in front of five thousand frames, and no walk
    over them can change a verdict the heads' own rescues
    already settled.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'z' and l0’ ‘ «» " + "x’ " * 200 + "« l1’ ‘ » " + "a’ ‘ " * 200,
        "«z» and l0’ ‘ «» " + "x’ " * 200 + "« l1’ ‘ » " + "a’ ‘ " * 200,
    )


def test_doublequoting_spare_takes_no_preexisting_pairs_own_rendering() -> None:
    """
    A created pair's spare is never a pre-existing ‘’ pair's own rendering.

    A ‘’ pair standing in the target as a pre-existing pair's
    own rendering — the same pair, with the same text,
    standing in the source — is that pair standing rendered,
    and no created pair may take it as its spare: spent on
    the rendering, a deleted created pair would pass while a
    pre-existing pair was deleted outright beside it, at any
    scale. A created pair rendered ‘’ beside a kept
    pre-existing pair still counts: the pre-existing pair
    keeps its own rendering, and the created pair takes the
    other; and a created pair deleted outright beside a kept
    pre-existing pair is no failure of this check — the
    deletion is singlequoting's to judge.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    # Two pre-existing ‘’ pairs kept, two created pairs
    # deleted outright: the check fails.
    assert fails(
        checker.doublequoting,
        "Use ‘note1’ and ‘note2’ and 'a' and 'b'",
        "Use ‘note1’ and ‘note2’ and a and b",
    )
    # One pre-existing ‘’ pair kept while the last of eleven
    # created pairs is deleted.
    assert fails(
        checker.doublequoting,
        "‘p0’ " + " ".join(f"'w{i}'" for i in range(11)),
        "‘p0’ " + " ".join(f"«w{i}»" for i in range(10)),
    )
    # Ten pre-existing ‘’ pairs kept, ten created pairs
    # deleted outright.
    assert fails(
        checker.doublequoting,
        " ".join(f"‘p{i}’" for i in range(10))
        + " "
        + " ".join(f"'w{i}'" for i in range(10)),
        " ".join(f"‘p{i}’" for i in range(10)),
    )
    # The created pair rendered ‘’ beside the kept
    # pre-existing pair: each pair keeps its own rendering.
    assert passes(checker.doublequoting, "‘note’ and 'a'", "‘note’ and ‘a’")
    # The created pair deleted beside the kept pre-existing
    # pair: no failure of this check.
    assert passes(checker.doublequoting, "‘note’ and 'a'", "‘note’ and a")
    # The degraded zone: the dropped created pair's text
    # stands bare, and the pre-existing pair is kept.
    assert passes(
        checker.doublequoting,
        "‘p0’ " + " ".join(f"'w{i}'" for i in range(11)),
        "‘p0’ " + " ".join(f"«w{i}»" for i in range(10)) + " w10",
    )


def test_french_witness_trailing_word_is_one_word_for_the_witness_too() -> None:
    """
    The witness's trailing word is one word, as the exact path's is.

    A claimed closer's trailing word — the word the elision
    before it ends — is one word on the exact path, whose span
    may hold no space. The witness path reads the same word:
    a span of several words after the elision is a phrase, not
    the pair's trailing word, and no quotation is claimed for
    it. With the phrase read as a word, the pair after the
    elision was claimed whole and the quotation after it was
    left an orphan.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10)) + " and 'users’ \"file\" is here'.",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘users’ «file» est ici’.",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and 'files' \"doc\" and users’ file.",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘files’ «doc» et users’ file.",
    )


def test_french_witness_pair_after_a_nested_pair_is_no_bare_text() -> None:
    """
    A quotation after a nested pair is not bare text inside that pair.

    The closer an orphaned pair leaves behind is answered for
    by the quotation that follows it when the text between
    them is bare. The interior of a pair standing between
    them is not bare text: a multi-word quotation after
    ‘users’ «file»’ is the pair's own quotation, read as the
    exact path reads it, not the inside of the «file» pair
    measured as a bare span.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and 'users’ \"file\"' and 'very good'.",
        " ".join(f"« w{i} »" for i in range(10)) + " et ‘users’ «file»’ et ‘très bon’.",
    )


def test_french_witness_uncandidate_closer_retires_its_stolen_opening() -> None:
    """
    A closer that is no candidate still closes the pair it belongs to.

    A ’ that ends no word a backwards pair could open with —
    the ’ of ‘autre!’, or the ’ standing alone in ‘ autre ’ —
    is no candidate, and no derivation of its own will ever
    judge it. It is still the real closer of the pair whose
    opening an earlier pair took: read with that pair
    neutralized it closes its own, ahead of every frame above
    it, and its taking retires the opening for the derivations
    that follow, as the cascade retires it. Left standing, the
    opening stayed viable for the elision above it to be
    rescued by, and the real quotation after it was read as
    a shadow and removed.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other!' and the 'b' and 'ok'.",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘autre!’ et l’« b » et ‘ok’.",
    )
    assert passes(
        checker.singlequoting,
        " ".join(f"'w{i}'" for i in range(10))
        + " and the 'a' and 'other' and the 'b' and 'ok'.",
        " ".join(f"« w{i} »" for i in range(10))
        + " et l’« a » et ‘ autre ’ et l’« b » et ‘ok’.",
    )


def test_dense_stolen_opening_shapes_keep_their_verdicts() -> None:
    """
    The dense stolen-opening shapes keep their verdicts.

    (Their cost is measured in the production report; a test
    suite does not assert a clock. The shapes are the two
    dense arrangements of the witness derivation: the
    stolen-opening block walked by every head above it, and
    the shielded blocks whose frames each point at the next
    opening standing — the arrangements in which re-deriving
    the block for every head is quadratic.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'z' and l0’ ‘ " + "x’ " * 200 + "« l1’ ‘ » " + "a’ ‘ " * 200,
        "«z» and l0’ ‘ " + "x’ " * 200 + "« l1’ ‘ » " + "a’ ‘ " * 200,
    )
    assert passes(
        checker.singlequoting,
        "'z' and "
        + "‘ « l’ ‘ » ’ " * 100
        + "«» "
        + "x’ " * 100
        + "« l1’ ‘ » "
        + "a’ ‘ " * 100,
        "«z» and "
        + "‘ « l’ ‘ » ’ " * 100
        + "«» "
        + "x’ " * 100
        + "« l1’ ‘ » "
        + "a’ ‘ " * 100,
    )


def test_doublequoting_spare_takes_no_translated_pairs_rendering() -> None:
    """
    A created pair's spare is never a translated ‘’ pair's rendering either.

    The reservation of a pre-existing ‘’ pair's rendering is
    by the family's conservation, not by the wrapped text
    alone: a ‘’ pair whose text was translated past
    recognition is still rendered by one of the standing ‘’
    pairs, as a pair of the double family is rendered in the
    multiset, and a created pair the translation deleted may
    not take it. A pair whose shape — the length and edges
    of its text — survives in the target is identified with
    the pair carrying it and reserved no further, where the
    shape is the text: at 64 characters or fewer the edges
    cover the whole span. Above that the shape is shared
    by every text with those edges and that length and
    identifies nothing (see the fingerprints errata in
    test_doublequoting_fingerprints_serve_the_single_pairs_too);
    a created pair rendered ‘’ beside a translated pair
    still counts, in either order.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    # Two pre-existing ‘’ pairs translated, two created pairs
    # deleted outright: the check fails.
    assert fails(
        checker.doublequoting,
        "Use ‘note1’ and ‘note2’ and 'a' and 'b'",
        "Utilisez ‘remarque1’ et ‘remarque2’ et a et b",
    )
    # Ten pre-existing ‘’ pairs translated, ten created pairs
    # deleted outright.
    assert fails(
        checker.doublequoting,
        " ".join(f"‘note{i}’" for i in range(10))
        + " "
        + " ".join(f"'w{i}'" for i in range(10)),
        " ".join(f"‘remarque{i}’" for i in range(10)),
    )
    # One pre-existing ‘’ pair translated while the last of
    # eleven created pairs is deleted.
    assert fails(
        checker.doublequoting,
        "‘note0’ " + " ".join(f"'w{i}'" for i in range(11)),
        "‘remarque0’ " + " ".join(f"«m{i}»" for i in range(10)),
    )
    # The created pair rendered ‘’ beside the translated
    # pre-existing pair, in either order.
    assert passes(checker.doublequoting, "‘note’ and 'a'", "‘remarque’ and ‘un’")
    assert passes(checker.doublequoting, "‘note’ and 'a'", "‘un’ and ‘remarque’")
    # Translated pairs and rendered created pairs together.
    assert passes(
        checker.doublequoting,
        "‘n1’ ‘n2’ ‘n3’ and 'a' and 'b' and 'c'",
        "‘r1’ ‘r2’ ‘r3’ and ‘un’ and ‘deux’ and ‘trois’",
    )


def test_doublequoting_fingerprints_serve_the_single_pairs_too() -> None:
    """
    The fingerprints are built for the ‘’ pairs' keys as well.

    The reservation reads a ‘’ pair's key with its
    fingerprint in it. The gate that decides whether the
    fingerprints are built reads every pair of the source,
    the ‘’ pairs included: where the only pairs whose shape
    stands in the target are ‘’ pairs — every kept pair's
    text translated away — the fingerprints are built all
    the same, and two ‘’ pairs wrapping different texts of
    one shape keep different keys. Without them the two
    shared one key, the verbatim reservation spent it on
    the pair that was rendered, and a created pair deleted
    outright took the rendering of the pair that was
    translated away.

    Errata (correction 26): the first, second and fourth
    assertions below originally asserted the opposite
    verdicts, on the shape's identification — a pair whose
    shape survives is the pair carrying it. That is sound
    only where the shape is the text: above 64 characters
    the length and the two 32-char edges are shared by
    every text with those edges and that length, so the
    carrying pair is identified with nothing, and a pair
    whose middle was translated reserves a standing pair
    like any pair no target pair renders verbatim. The
    assertions fell with the round-16 adjudication that
    rested on the same premise; the third assertion —
    a pair deleted outright — stood, and stands.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    a32 = "a" * 32
    b32 = "b" * 32

    # Two ‘’ pairs of one shape, both rendered with changed
    # middles, two created pairs deleted: the shape is no
    # identity above 64 chars, each ‘’ pair reserves a
    # standing pair, and the deleted created pairs take
    # none of them — the check fails.
    assert fails(
        checker.doublequoting,
        f"‘{a32}XXXX{b32}’ ‘{a32}XXXX{b32}’ 'c' 'd'",
        f"‘{a32}YYYY{b32}’ ‘{a32}ZZZZ{b32}’",
    )
    # The dropped created pairs' texts stand bare beside
    # the two rendered ‘’ pairs: the check fails the same
    # way (measured, correction 26 — standing bare does
    # not rescue the drop here, whether the two texts
    # stand together or each as a bare span of its own).
    assert fails(
        checker.doublequoting,
        f"‘{a32}XXXX{b32}’ ‘{a32}XXXX{b32}’ 'c' 'd'",
        f"‘{a32}YYYY{b32}’ ‘{a32}ZZZZ{b32}’ c d",
    )
    # One ‘’ pair rendered, the other deleted outright with
    # both created pairs: the check fails.
    assert fails(
        checker.doublequoting,
        f"‘{a32}XXXX{b32}’ ‘{a32}XXXX{b32}’ 'c' 'd'",
        f"‘{a32}YYYY{b32}’",
    )
    # A ‘’ pair and eleven created pairs, the last created
    # pair dropped: the ‘’ pair's rendering is reserved for
    # it, the dropped pair takes nothing, and the check
    # fails.
    assert fails(
        checker.doublequoting,
        f"‘{a32}XXXX{b32}’ " + " ".join(f"'w{i}'" for i in range(11)),
        f"‘{a32}YYYY{b32}’ " + " ".join(f"«m{i}»" for i in range(10)),
    )


def test_french_witness_barrier_claim_stays_in_its_family() -> None:
    """
    A barrier's claim takes an opening of its own family only.

    A frame the barrier stops at claims the opening just
    before it when a taken pair took that opening for a
    closer — an opening of the frame's own family: a frame
    awaiting ’ cannot close a ‘ pair. The stray » after
    ‘autre was handed the ‘ the l’ above it took, ahead of
    autre’ itself, and both closers were read as one run and
    removed; with the claim read in its family, autre’ takes
    its own ‘ and the » frame claims nothing.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10 = " ".join(f"'w{i}'" for i in range(10))
    q10 = " ".join(f"« w{i} »" for i in range(10))

    assert passes(
        checker.singlequoting,
        w10 + " and the 'a' and 'other' and » and the 'b' and 'ok'.",
        q10 + " et l’« a » et ‘» autre’ et l’« b » et ‘ok’.",
    )
    assert passes(
        checker.singlequoting,
        w10 + " and the 'a' and 'other' and ” and the 'b' and 'ok'.",
        q10 + " et l’« a » et ‘” autre’ et l’« b » et ‘ok’.",
    )


def test_french_witness_uncandidate_backwards_pair_registers_its_take() -> None:
    """
    A backwards pair no run judges still registers the opening it took.

    A pair completed backwards whose opener is no candidate
    — the stray ’ after «file», which ends no word — is
    derived by no run, so its take of the opening before it
    was registered nowhere, and that opening's own closer
    stood after it read as a shadow and removed: ok’, whose
    pair was closed early at the possessive inside the pair
    before it. The take is registered where it happens, as a
    claimed run's take is, and ok’ is read as the closer it
    is.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10 = " ".join(f"'w{i}'" for i in range(10))
    q10 = " ".join(f"« w{i} »" for i in range(10))

    assert passes(
        checker.singlequoting,
        w10 + " and 'users’ \"file\"' and 'ok' and 'end'.",
        q10 + " et ‘users’ «file»’ et ‘ok’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10 + " and 'users’ \"file\"' and 'ok'.",
        q10 + " et ‘users’ «file»’ et ‘ok’.",
    )


def test_french_witness_orphaned_closer_answers_over_nested_pairs() -> None:
    """
    The orphaned closer's chain steps over the following pair whole.

    The pair the witness completes backwards from a spent
    closer may itself hold pairs: the «» after the spent
    mark in ‘les users’ «file» ici’ is that pair, and its
    content — nested pairs included — is the pair's own
    text, not bare text between the early-closed pair and
    its closer. The chain reads the spent closers down and
    steps over every completed pair between one and the
    loose closer whole; a possessive standing after the
    following quotation, past free text, is still no closer
    of the early-closed pair.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10 = " ".join(f"'w{i}'" for i in range(10))
    q10 = " ".join(f"« w{i} »" for i in range(10))

    assert passes(
        checker.singlequoting,
        w10 + " and 'users’ \"file\"' and 'very \"good\" here'.",
        q10 + " et ‘users’ «file»’ et ‘très «bon» ici’.",
    )
    assert passes(
        checker.singlequoting,
        w10 + " and 'users’ \"file\"' and 'very \"good\" here'.",
        q10 + " et ‘users’ «file»’ et ‘très «bon» et «mauvais» ici’.",
    )
    assert passes(
        checker.singlequoting,
        w10 + " and 'users’ \"file\"' and 'very \"good\" here'.",
        q10 + " et ‘users’ «file»’ et ‘très «bon» ici’ et les users’.",
    )


def test_dense_interleaved_shapes_keep_their_verdicts() -> None:
    """
    The dense interleaved shape keeps its verdict.

    (Its cost is measured in the production report; a test
    suite does not assert a clock. The shape is a run of
    frames each standing after its own balanced pair, all
    sharing one rescue question: keyed by the opening just
    before each frame they shattered into singletons, and
    every head above them re-walked them all.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'z' and "
        + "‘ « l’ ‘ » ’ " * 200
        + "«» x’ " * 200
        + "« l1’ ‘ » "
        + "a’ ‘ " * 200,
        "«z» and "
        + "‘ « l’ ‘ » ’ " * 200
        + "«» x’ " * 200
        + "« l1’ ‘ » "
        + "a’ ‘ " * 200,
    )


def test_french_witness_spent_closer_may_carry_one_word() -> None:
    """
    The orphaned closer's chain admits the spent mark's one trailing word.

    The witness spends the early-closed pair's real closer
    as the opener of a backwards pair against the following
    quotation, and that spent mark may trail a word of the
    text — the ’ after «file» in ‘users’ «file» ici ’ trails
    ici, as the claimed rule admits one word trailing the
    pair a closer belongs to. That word is the spent mark's
    own, part of what the pair's text runs over, not free
    text between the pair and its closer: the following
    quotation's closer is the pair's own, and it stays —
    over a nested pair inside that quotation as well.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10 = " ".join(f"'w{i}'" for i in range(10))
    q10 = " ".join(f"« w{i} »" for i in range(10))

    assert passes(
        checker.singlequoting,
        w10 + " and 'users’ \"file\" here' and 'very good'.",
        q10 + " et ‘users’ «file» ici ’ et ‘très bon’.",
    )
    assert passes(
        checker.singlequoting,
        w10 + " and 'users’ \"file\" here' and 'very \"good\" here'.",
        q10 + " et ‘users’ «file» ici ’ et ‘très «bon» ici’.",
    )


def test_doublequoting_taken_single_pair_cancels_no_shape() -> None:
    """
    A ‘’ pair the anchor took cancels no source ‘’ pair's shape.

    The conservation reservation counts the target's ‘’
    shapes against the source's: a ‘’ pair a created pair
    already took in the anchor is that created pair's
    rendering, spent — it is no standing ‘’ pair, and its
    shape must not cancel a pre-existing ‘’ pair's shape
    in the count, or the translated rendering of that pair
    stands unreserved and a deleted created pair takes it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))

    # The created 'x' anchors onto ‘x’; the deleted 'y' and
    # 'z' may not take the translated pair's rendering.
    assert fails(
        checker.doublequoting,
        "‘x’ 'x' 'y' 'z'",
        "‘x’ ‘remarque’",
    )
    # The same at degraded scale: one created pair deleted
    # beside ten rendered ones.
    assert fails(
        checker.doublequoting,
        "‘x’ " + " ".join(f"'w{i}'" for i in range(10)) + " 'x' 'y'",
        "‘x’ ‘remarque’ " + " ".join(f"«m{i}»" for i in range(10)),
    )
    # Ten pre-existing pairs translated, ten created pairs
    # anchored onto their own texts, ten more deleted.
    assert fails(
        checker.doublequoting,
        " ".join(f"‘x{i}’" for i in range(10))
        + " "
        + " ".join(f"'x{i}'" for i in range(10))
        + " "
        + " ".join(f"'d{i}'" for i in range(10)),
        " ".join(f"‘x{i}’" for i in range(10))
        + " "
        + " ".join(f"‘t{i}’" for i in range(10)),
    )
    # A pre-existing pair kept verbatim and a created pair
    # rendered ‘’ beside it, each anchored by its text.
    assert passes(checker.doublequoting, "‘x’ 'y'", "‘x’ ‘y’")


def test_dense_closed_pairs_inside_pairs_keep_their_verdicts() -> None:
    """
    The dense closed-inside shape keeps its verdict.

    (Its cost is measured in the production report; a test
    suite does not assert a clock. The shape is a run of
    frames each standing after a balanced pair whose inner
    pair closed genuinely before the frame was pushed: the
    raw openings before the frames differ one by one, but
    the answer each frame's rescue question returns is one
    and the same standing opening.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'z' and "
        + "‘ « l’ ‘ » ’ " * 200
        + "« ‘ ’ » x’ " * 200
        + "« l1’ ‘ » "
        + "a’ ‘ " * 200,
        "«z» and "
        + "‘ « l’ ‘ » ’ " * 200
        + "« ‘ ’ » x’ " * 200
        + "« l1’ ‘ » "
        + "a’ ‘ " * 200,
    )


def test_dense_backwards_pairs_on_a_plateau_keep_their_verdicts() -> None:
    """
    The dense plateau shape keeps its verdict.

    (Its cost is measured in the production report; a test
    suite does not assert a clock. The shape is a run of
    backwards pairs standing on a run of text with no bare
    word in it, before a bare word and a run of loose
    candidates: every candidate's chain question reads the
    same spent closers, and answering it by scanning them
    for each candidate is quadratic in the run.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))

    assert passes(
        checker.singlequoting,
        "'a' and ‘x’ " + "’ ‘ " * 200 + "foo " + "y’ " * 200,
        "«a» and ‘x’ " + "’ ‘ " * 200 + "foo " + "y’ " * 200,
    )


def test_doublequoting_possessive_opens_no_shadow_pair() -> None:
    """
    A word-final ’ in the target opens no pair in the
    template: it is an elision or a possessive until the
    pairs acquit it as a closer.

    Left to open a pair, the possessive users' before
    'file' takes that quotation's opening as its shadow
    pair's closer, the genuine closer of 'file' is read
    as the shadow's own mark, and the template dissolves
    the pair — so a target that fabricates a pair the
    source does not have is attributed the source's pairs
    and passes. Read with the candidates barred from
    opening, the genuine pairs stand and the fabricated
    pair is left unattributed, in either language's
    rendering.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert fails(
        checker.doublequoting,
        "Open 'file' and 'doc'",
        "Open users' 'file' and 'doc' and \"extra\"",
    )
    # The possessive alone fabricates nothing: the pairs
    # are the source's own and the check passes.
    assert passes(
        checker.doublequoting,
        "Open 'file' and 'doc'",
        "Open users' 'file' and 'doc'",
    )
    checker_fr = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert fails(
        checker_fr.doublequoting,
        "Use 'a' and 'b' and 'c'",
        "Ouvrez l'« a » et 'b' et 'c' et «extra»",
    )


def test_french_witness_run_head_may_close_a_pair_early() -> None:
    """
    At the witness scale, a run's head is judged once more
    before the run is neutralized: a head that is the real
    closer of a pair the witness closed early is no shadow.

    The witness closes ‘les fichiers des users’ at the
    possessive users’ and pairs ici’ backwards over the
    next quotation's opening, so the derivation takes ici’
    for a shadow and would neutralize it before the
    decisions can read it — but the pair's text runs on to
    ici’ over its own word, as the orphaned-closer test
    reads the same shape on the active reading, and read
    off the first reading the test acquits the head and
    drops its run whole. The spaced form the older test
    wrote is the same acquittal.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    source = (
        " ".join(f"'w{i}'" for i in range(10))
        + " and 'les fichiers des users’ ici' and 'very good'."
    )
    target = (
        " ".join(f"« w{i} »" for i in range(10))
        + " et ‘les fichiers des users’ ici’ et ‘très bon’."
    )
    assert passes(checker.singlequoting, source, target)
    assert passes(checker.singlequoting, source, target.replace("ici’ et", "ici ’ et"))


def test_french_witness_claimant_above_the_taker_is_rescued() -> None:
    """
    A frame that is the earliest claimant of an opening
    takes it, even standing above the walk's taker.

    In the target, ici’ takes the opening of ‘a’ as its
    shadow pair's closer and h1’ — judged in a walk where
    users’ takes an earlier opening — would take that
    same opening for its own rescue, ahead of a’, which
    claimed it earlier in the text. Left unregistered,
    a’ reads spent in the next walk and is swept into
    h2’’s run as a shadow, and a real closer is deleted.
    With every opening's earliest claimant registered
    before the head is judged, a’ takes the opening, h1’
    reads it taken, and a’ stands as a barrier the last
    walk stops at: the pairs survive whole.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    stolen = "‘ « l’ ‘ » ’"
    source = (
        w10s + " " + " ".join([stolen] * 3) + " «» x1’ ‘users’ ‘a’ h1’ ‘ « ‘ » h2’ ‘"
    )
    target = (
        w10t
        + " "
        + " ".join([stolen] * 3)
        + " «» x1’ ‘users’ ici’ ‘a’ v2’ h1’ ‘ « ‘ » h2’ ‘"
    )
    assert passes(checker.singlequoting, source, target)


def test_french_witness_shadow_pair_is_no_shelter() -> None:
    """
    A pair a closing mark opened is a backwards pair, and
    standing inside it is no shelter for the elision rule.

    At two stolen blocks the cascade stops one step short
    of a’ in the first reading: ici’ takes the opening of
    ‘a’ there, and only in the active reading does a’
    pair backwards, over the words of the heads the
    derivation already swept, with the ‘ that follows it —
    inside the pair users’ opened backwards over the
    text's last ‘. That pair is a shadow, not a
    quotation, so the phrase between a’ and the opening
    after it shelters it no more than the same phrase
    shelters a mark outside every pair: a’ is removed,
    and the tail reads as the three-block cascade reads
    it, where a’ was a suspect of the first reading
    already. At three blocks and at five the verdict was
    never in doubt; at two it turned on this reading.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    stolen = "‘ « l’ ‘ » ’"
    source = (
        w10s + " " + " ".join([stolen] * 2) + " «» x1’ ‘users’ ‘a’ h1’ ‘ « ‘ » h2’ ‘"
    )
    target = (
        w10t
        + " "
        + " ".join([stolen] * 2)
        + " «» x1’ ‘users’ ici’ ‘a’ v2’ h1’ ‘ « ‘ » h2’ ‘"
    )
    assert passes(checker.singlequoting, source, target)
    # The inserted closer alone, with no v2’ after it:
    # the same backwards pairing of a’, the same verdict.
    target = (
        w10t
        + " "
        + " ".join([stolen] * 2)
        + " «» x1’ ‘users’ ici’ ‘a’ h1’ ‘ « ‘ » h2’ ‘"
    )
    assert passes(checker.singlequoting, source, target)


def test_doublequoting_shape_is_no_identity_above_64_chars() -> None:
    """
    A ‘’ pair's shape identifies it only where the shape
    is the text: at 64 characters or fewer the two edges
    the key keeps cover the whole span. Above that, a pair
    whose middle was translated reserves a standing pair
    like any pair rendered by none verbatim, and a
    created pair the translation deleted may not take a
    pre-existing pair's rendering — the wholesale deletion
    of every created pair fails, at ten pairs as at two.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    a32 = "a" * 32
    b32 = "b" * 32
    assert fails(
        checker.doublequoting,
        " ".join(f"‘{a32}X{i:03d}{b32}’" for i in range(10))
        + " "
        + " ".join(f"'w{i}'" for i in range(10)),
        " ".join(f"‘{a32}Y{i:03d}{b32}’" for i in range(10)),
    )
    # At exactly 64 the edges are the text: a pair changed
    # inside them carries another shape and is reserved
    # for, and two deleted created pairs cannot take its
    # rendering either.
    assert fails(
        checker.doublequoting,
        f"‘{a32}{b32}’ 'c' 'd'",
        f"‘{a32[:31]}X{b32}’",
    )


def test_witness_singleton_claim_shape_keeps_its_verdict() -> None:
    """
    The singleton-claim shape at scale: each x’ below the
    stolen blocks is answered by the opening its own
    predecessor took, so no two frames share an answer and
    every claim group is a singleton. The verdict is the
    plain one — the shape is a well-formed translation —
    and the cost of reaching it is the blocks' to keep
    linear (see the correction-26 cost probes): a walk
    records the range it descended as a block named by
    its deepest claimant, and later walks jump it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    n = 250
    assert passes(
        checker.singlequoting,
        "'z' and " + "‘«l’‘»’" * (2 * n + 1) + "«» " + "x’ a’ ‘ " * n,
        "«z» and " + "‘«l’‘»’" * (2 * n + 1) + "«» " + "x’ a’ ‘ " * n,
    )


def test_french_witness_elision_before_an_opening_is_no_orphaned_closer() -> None:
    """
    An elision standing directly before an opening mark
    is no pair's orphaned closer, on either witness
    reading.

    The witness closes ‘files’ early and l’ follows it
    with nothing but its own word between — the shape
    the orphaned-closer test acquits — but l’ stands
    before the « it belongs to: it is the elision of
    l’« assistant », not the closer of ‘files’, as the
    claimed rules of both paths decline an elision
    closer on the same terms. Read as a closer, the
    first reading drops its run whole and the active
    reading leaves it standing, and the pair is lost.
    Without the pair after it, the orphaned-closer test
    alone makes the same mistake on the witness path.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'files' the 'assistant' and 'other'.",
        w10t + " et ‘files’ l’« assistant » et ‘autre’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'files' the 'assistant'.",
        w10t + " et ‘files’ l’« assistant ».",
    )


def test_french_witness_barrier_walk_registers_claims_above_the_barrier() -> None:
    """
    A walk that stops at a barrier registers the claims
    it collected above the barrier, each opening to its
    earliest claimant, as a walk with no barrier does.

    The barrier is the cascade's first closer, not the
    only one the walk may settle: fin’ stands above
    autre!’ claiming ‘fin, and the head l’ comes after
    both in the text. When the walk registered only the
    barrier's taking, ‘fin stood viable for the head to
    take for its own rescue, and l’ — the elision of
    l’« c » — was rescued instead of neutralized, paired
    backwards with ‘ok, and ok’ was deleted.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        "the 'a' and 'other!' and 'users’ \"file\"' and 'end' and the 'c' and 'ok'.",
        "l’« a » et ‘autre!’ et ‘users’ «file»’ et ‘fin’ et l’« c » et ‘ok’.",
    )


def test_singlequoting_markup_quotes_do_not_trigger_with_attribute_kept() -> None:
    """
    The guillemet-branch gate reads the source with its
    markup neutralized on filterxml's own terms, so a
    quote inside a CDATA section or inside a
    double-quoted attribute value cannot trigger the
    comparison when the target keeps a single-quoted
    attribute — the case the older markup test missed,
    whose targets carried no attribute at all. The
    plain count judges the string alone, as the base
    reads it: the quotes inside the markup are markup
    on both sides, and the dropped double quotes are
    doublequoting's to judge.
    """
    for lang in ("fa", "fr", "vi"):
        checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage=lang))
        assert passes(
            checker.singlequoting,
            "<![CDATA[ 'a' ]]> <a href='http'>Say \"hi\"</a>",
            "<a href='http'>Say hi</a>",
        )
        assert passes(
            checker.singlequoting,
            "<a title=\"it is 'fine'\" href='http'>Say \"hi\"</a>",
            "<a href='http'>Say hi</a>",
        )


def test_french_witness_reverse_pair_before_the_opening_does_not_block() -> None:
    """
    The unjudged-takes stop in stolen_opening_for reads
    the takes that can close the stolen opening in the
    re-reading: the ones standing after it. A valid
    reverse pair standing between the thief and the
    opening — ’b‘ nested inside « a ’b‘ », before the
    ‘autre’ the thief took — precedes the opening, so
    it closes nothing of it, and autre’ is rescued as
    ‘autre’’s real closer. Bisecting the takes from the
    thief instead of from the opening refused the
    rescue and autre’ was deleted as a shadow.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and the 'a \"b\"' and 'other' and 'end'.",
        w10t + " et l’« a ’b‘ » et ‘autre’ et ‘fin’.",
    )


def test_french_witness_unjudged_thief_leaves_no_opening_awaiting() -> None:
    """
    The opening the stray ’ took as its backwards
    pair's closer is not awaiting a real closer: the
    stray pair is one no derivation judges, it stands
    in every reading, and the rescue question serves
    openings a neutralization can free — ones a
    claimed run or a rescued closer took. Reading the
    stray's take as a theft handed the opening to the
    l’ of l’« c », which stood unneutralized, paired
    backwards with ‘ok in the active reading, and ok’
    was deleted. The unjudged takes are also kept in
    opening order as they are registered — nested
    pairs complete inside-out, and the stop in
    stolen_opening_for bisects the list by opening.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and ’ « 'a' ‘other!’ ‘ » ‘ and the 'c' and 'ok'.",
        w10t + " et ’ « l’« a » ‘autre!’ ‘ » ‘ et l’« c » et ‘ok’.",
    )


def test_french_block_recorded_after_the_claims_never_spans_a_rescue() -> None:
    """
    A block recorded over frames a walk examined must
    never span a frame the same walk's claimants loop
    then rescues: the rescued frame is a real closer
    standing as a barrier, and a later walk jumping
    the block whole sweeps it — and every frame below
    it — into a run. The recording therefore runs
    after the claims are registered, with rescued
    frames as boundaries. Here s1’ is rescued in the
    first walk over the singletons s0’ s1’ s2’; the
    second walk must stop at it, and s1’ and s0’
    survive inside “ ... ”.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    steal = "« ‘ « l’ ‘ » ’ »"
    assert passes(
        checker.singlequoting,
        w10s + " « « «",
        w10t
        + " “ "
        + steal
        + " "
        + steal
        + " !’ s0’ foo "
        + steal
        + " s1’ foo "
        + steal
        + " s2’ foo « r’ ‘ » h1’ ‘ s3’ foo h2’ ‘ ”",
    )


def test_singlequoting_markup_quotes_escaped_quote_in_attribute_value() -> None:
    """
    An escaped quote inside a double-quoted attribute
    value is part of the value, not its end: the gate's
    neutralization reads the value whole, so the
    single quotes it holds cannot trigger the
    comparison when the target keeps a single-quoted
    attribute — as with the plain double-quoted value
    in the older markup test.
    """
    for lang in ("fa", "fr", "vi"):
        checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage=lang))
        assert passes(
            checker.singlequoting,
            '<a title="a \\" \'fine\' \\" b" href=\'http\'>Say "hi"</a>',
            "<a href='http'>Say hi</a>",
        )


def test_doublequoting_reservation_counts_an_unaccounted_preexisting_pair() -> None:
    """
    A standing ‘’ pair is presumed to render a
    pre-existing ‘’ pair no verbatim rendering accounts
    for, ahead of a created pair that would take it as
    a spare: the two presumptions cannot both be
    served, and serving the created pair first lets a
    wholesale deletion of created pairs pass behind a
    translated pre-existing rendering, which no other
    check catches. So the translated twin fails here —
    its created pairs are not identified, only presumed
    — while the verbatim twin passes, its created pairs
    anchored by their own text before any presumption
    runs. The dropped pre-existing pairs themselves are
    singlequoting's to judge, and it fails both twins:
    the reservation over-fails only where the companion
    already fails, and under-fails nowhere.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    source = "Use ‘note1’ and ‘note2’ and 'File' and 'Doc'"
    verbatim = "Use note1 and note2 and ‘File’ and ‘Doc’"
    translated = "Use note1 and note2 and ‘Fichier’ and ‘Document’"
    assert passes(checker.doublequoting, source, verbatim)
    assert fails(checker.doublequoting, source, translated)
    assert fails(checker.singlequoting, source, verbatim)
    assert fails(checker.singlequoting, source, translated)


def test_witness_block_registry_shapes_keep_their_verdicts() -> None:
    """
    The block-registry stress shapes: alternating
    size-2 claim groups and claim blocks above a
    barrier, and the long block whose deepest frame a
    walk rescues. Both are well-formed at every scale
    and pass, on the base as on the candidate — the
    registry's cost on them is the probes' to measure
    (see the correction-28 cost probes), and its
    verdict is this test's.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    steal = "«!’‘»"
    k = 100
    unit = steal + " g’ g’ " + steal + " b’ " + steal + " b’ "
    source = (
        "'z' and "
        + steal * (k + 2)
        + " !’ "
        + unit * k
        + "«» "
        + (steal + " a’ ‘ ") * k
    )
    target = (
        "«z» and "
        + steal * (k + 2)
        + " !’ "
        + unit * k
        + "«» "
        + (steal + " a’ ‘ ") * k
    )
    assert passes(checker.singlequoting, source, target)
    n = 200
    source = (
        "'z' and "
        + steal
        + " !’ "
        + steal * (n + 2)
        + " "
        + (steal + " x’ ") * n
        + "«» "
        + (steal + " a’ ‘ ") * n
    )
    target = (
        "«z» and "
        + steal
        + " !’ "
        + steal * (n + 2)
        + " "
        + (steal + " x’ ") * n
        + "«» "
        + (steal + " a’ ‘ ") * n
    )
    assert passes(checker.singlequoting, source, target)


def test_french_witness_crossed_candidate_still_opens_backwards() -> None:
    """
    The derivation witness crosses at the first l’ of
    the nested shape: an open ‘ waits for it while a «
    stands innermost, and the innermost pair's closer
    precedes the backwards pair's opener, so the greedy
    scan returns None and the lenient fallback retires
    the « and pairs the elision genuinely with the ‘.
    No backwards pair then completes at a candidate,
    no run is derived, and both elisions stand as
    quotation marks. In the derivation a candidate the
    scan crosses at opens backwards instead — the
    hypothesis the derivation exists to test — and the
    scan completes, so the runs are derived at any
    depth of nesting.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and ’ « ‘ « 'a' ‘other!’ ‘ » ‘ » ‘ and the 'c' and 'ok'.",
        w10t + " et ’ « ‘ « l’« a » ‘autre!’ ‘ » ‘ » ‘ et l’« c » et ‘ok’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and ’ « ‘ « ‘ « 'a' ‘other!’ ‘ » ‘ » ‘ » ‘ and the 'c' and 'ok'.",
        w10t + " et ’ « ‘ « ‘ « l’« a » ‘autre!’ ‘ » ‘ » ‘ » ‘ et l’« c » et ‘ok’.",
    )


def test_french_claimless_frame_below_a_taker_is_swept() -> None:
    """
    With one steal fewer, the answer cascade shifts
    one opening deeper: the opening s2’ could still
    claim in the full shape is taken a walk earlier,
    and at the last head's walk s2’ is claimless —
    served as a dead group's plain segment — while
    s3’ above it takes the opening h1’ stole. The
    trimming dropped the plain segment below the
    taker, so s2’ stood as a possessive inside “ ... ”
    and the counts failed. A claimless segment takes
    nothing and closes nothing: no pair of its own
    stands between the head and it, and the run takes
    it below the taker as it takes it above. The
    frames below it are judged the same way: the
    h1’ walk is discarded — h1’ is itself a stolen
    pair's real closer — and its rescue of s1’ leaks
    into the later walks, which stop at s1’ as at a
    barrier; but s1’'s claim is dead by then, taken
    by the !’ before it, so the walk descends past
    it and judges what stands below: s0’, whose own
    claim died with the same taking, is plain in
    substance and is swept. The !’ itself is no
    candidate, for it ends no word, and the descent
    collects nothing of it: a mark no derivation
    judges is the comparison's to judge by the
    counts, not the walk's to delete on its say-so
    — so with one steal fewer again, where the
    descent reaches the !’ with the candidates
    below it, the !’ stands and the shape fails,
    as a stray the source does not answer must.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    steal = "« ‘ « l’ ‘ » ’ »"
    assert passes(
        checker.singlequoting,
        w10s + " « « «",
        w10t
        + " “ "
        + steal
        + " !’ s0’ foo "
        + steal
        + " s1’ foo "
        + steal
        + " s2’ foo « r’ ‘ » h1’ ‘ s3’ foo h2’ ‘ ”",
    )
    assert fails(
        checker.singlequoting,
        w10s + " « « «",
        w10t
        + " “ "
        + " !’ s0’ foo "
        + steal
        + " s1’ foo "
        + steal
        + " s2’ foo « r’ ‘ » h1’ ‘ s3’ foo h2’ ‘ ”",
    )


def test_french_group_claimant_stands_when_it_loses_to_the_barrier() -> None:
    """
    When the steal before s1’ is the one dropped,
    s0’ and s1’ stand adjacent and share one rescue
    answer: they are a claim group, and at the last
    head's walk the group is jumped with s0’ as its
    claimant. The !’ the walk stops at — a real
    closer an earlier walk rescued, which no
    derivation of its own will ever judge — claims
    the same opening first in the text and takes it,
    as the barrier's taking is registered against
    the head. The group segment was swept whole on
    the claimant's defeat, one mark too many: the
    segment is collected on the claimant's credit,
    and a claimant defeated by the walk's boundary
    is the segment's floor, as the taker is a part's
    — the frames above it are the head's shadows,
    and the claimant itself stands. A third frame
    sharing the answer changes nothing: the floor
    is the claimant, however many stand above it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    steal = "« ‘ « l’ ‘ » ’ »"
    tail = " s1’ foo " + steal + " s2’ foo « r’ ‘ » h1’ ‘ s3’ foo h2’ ‘ ”"
    assert passes(
        checker.singlequoting,
        w10s + " « « «",
        w10t + " “ " + steal + " " + steal + " !’ s0’ foo " + tail,
    )
    assert passes(
        checker.singlequoting,
        w10s + " « « «",
        w10t + " “ " + steal + " " + steal + " !’ s0’ foo s0b’ foo " + tail,
    )


def test_french_elision_before_ascii_double_quote_is_no_closer() -> None:
    """
    An elision standing directly before an ASCII
    double quote belongs to the quotation that quote
    opens, not to the pair closed just before it:
    the l’ of l’"doc" is no closer of ‘files’. The
    elision question — does an opening follow this
    mark — reads the double quote as an opening
    mark, as the witness decision's own elision
    branch already did; the sites that asked it of
    the opening marks alone read the elision as the
    previous pair's closer, on the readings path as
    on the witness path.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(checker.singlequoting, "'files' and \"doc\"", '‘files’ l’"doc"')
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'files' and \"doc\"",
        w10t + ' et ‘files’ l’"doc"',
    )


def test_french_witness_closer_of_an_unjudged_thief_stands() -> None:
    """
    The ’ after «file» is no candidate — it ends no
    word — so no derivation judges its backwards
    pair with the opening after it, and the take
    stands registered in every reading. The closer
    after it is that opening's own closer all the
    same: a head the viable-openings question
    declines is asked the claim question, whose
    first question reads the nearest opening of
    the frame's own family before it — an inner
    pair of another family closing in between, the
    «x» nested in ‘ok «x» ok’, stands in neither's
    way — and that answer acquits the head when
    the thief is one no derivation judges and the
    opening stands free, not inside a pair the
    reading reads forwards. A head so acquitted is
    barred in the re-reading the decisions are
    taken from, for the thief's pair stands in
    every reading and the head, left to pair
    backwards over ‘fin’ there, leaves fin’ loose,
    to be judged a shadow in its turn. Both shapes
    are that one configuration, the second with
    the nested pair.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\"' and 'very good' and 'end'.",
        w10t + " et ‘users’ «file»’ et ‘très bon’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\"' and 'ok \"x\" ok' and 'end'.",
        w10t + " et ‘users’ «file»’ et ‘ok «x» ok’ et ‘fin’.",
    )


def test_french_witness_acquitted_head_survives_the_decision() -> None:
    """
    The acquittal of a head against an unjudged
    thief is one judgment, kept in one place: the
    derivation records the head it acquits, the
    re-reading bars it, and the decision keeps it.
    Here the thief is the !’ — no candidate, its
    backwards pair with ‘très judged by no
    derivation — and bon’ is ‘très's own closer.
    Barred in the re-reading, bon’ stands loose
    there by construction, and a decision that
    re-judged its retention by the loose branch
    deleted the very closer the derivation had
    kept: the acquittal acquitted in pass one and
    the mark was swept in the decision anyway.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and !» and 'very good' and 'end'.",
        w10t + " et !’ et ‘très bon’ et ‘fin’.",
    )


def test_french_witness_acquittal_inside_a_still_open_container() -> None:
    """
    A stolen opening inside a pair the reading
    reads forwards is that pair's content when the
    container has closed around the take — the ‘
    of «!’‘», whose » the cascade reads before any
    head outside the pair is judged. But a take
    inside a container still open around the head
    that asks is read by that container's own
    cascade: here the « that holds the thief !’
    and its take of ‘très is still open, and still
    the innermost forwards pair standing, when
    bon’ is judged — and bon’, ‘très's own closer
    inside the same container, is acquitted as in
    the uncontained shape. A depth count asked at
    the take could not tell the two apart; the
    container is asked by name, at the judgment.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and « !’ and 'very good' and 'end' ».",
        w10t + " et « !’ et ‘très bon’ et ‘fin’ ».",
    )


def test_french_descent_leaves_noncandidate_marks_to_the_counts() -> None:
    """
    Below a dead uncommitted rescue, the walk
    descends to judge the candidate frames no other
    walk reaches. A frame that is no candidate — a
    ’ after punctuation — is no part of that
    judgment: the filter deletes the marks a
    derivation judges shadows, and a mark no
    derivation judges is the comparison's to judge
    by the counts. The faithful !’ below, which the
    source answers with unpaired closers of its
    own, stand in the filtered text; collecting
    them as plain parts deleted them on the walk's
    say-so alone, and the counts failed on marks
    both sides stand.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    steal = "« ‘ « l’ ‘ » ’ »"
    assert passes(
        checker.singlequoting,
        w10s + " « « « " + "» " * 5,
        w10t
        + " “ "
        + " !’ " * 5
        + "s0’ foo "
        + steal
        + " s1’ foo "
        + steal
        + " s2’ foo « r’ ‘ » h1’ ‘ s3’ foo h2’ ‘ ”",
    )


def test_french_group_claimant_stands_jumped_or_examined() -> None:
    """
    A barrier-defeated group's claimant stands by
    the group's answer, not by the manner of the
    committing walk's visit. Jumped, the group is
    trimmed at its claimant, as the barrier test
    above reads it; examined frame by frame — the
    committing walk the first to visit it — the
    claimant's own part leaves the run the same
    way, and the frames above it are swept by
    theirs. The size that decides is the group's
    standing size at the walk: a count built once
    at the first question read every group founded
    afterwards as a singleton, and a trimming keyed
    to the jump alone let one and the same group
    stand or fall by the history of visits. The
    two shapes are that one group, visited the two
    ways — in the first an early derivation founds
    groups of its own before this one is pushed,
    in the second no walk has visited it before.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    steal = "« ‘ « l’ ‘ » ’ »"
    tail = " s1’ foo " + steal + " s2’ foo « r’ ‘ » h1’ ‘ s3’ foo h2’ ‘ ”"
    assert passes(
        checker.singlequoting,
        w10s + " « « «",
        w10t + " " + steal + " « p’ q’ ‘ » “ " + steal + " !’ s0’ foo " + tail,
    )
    assert passes(
        checker.singlequoting,
        w10s,
        w10t + " “ " + steal + " !’ s0’ foo s1’ foo h2’ ‘ ”",
    )


def test_singlequoting_markup_gate_escaped_style_value() -> None:
    """
    A value delimited in the escaped style some
    producers write outside real XML — a backslash
    before each quote of the title value — is an
    attribute value to the guillemet gate as any
    other: its contents are neutralized with its
    delimiters kept, and the single quotes it
    holds announce no conversion. The gate's old
    pattern required the closing quote unescaped,
    so such a value never matched and its contents
    stood in the gate text.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        "<a title=\\\"it is 'fine'\\\" href='http'>Say \"hi\"</a>",
        "<a href='http'>Say hi</a>",
    )


def test_singlequoting_markup_gate_literal_backslash_value() -> None:
    """
    XML has no backslash escaping: a value ending
    in a literal backslash — a drive path in the
    title, closing quote right after the backslash
    — closes at the quote after it, and the
    assignment after it is an assignment of its
    own, neutralized on its own terms. The gate's
    old pattern read the backslash as an escape,
    ate the closing quote, and let the value
    swallow the next attribute — whose single
    quotes then stood in the gate text, or
    vanished with a value that was never theirs.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        '<a title="C:\\" data-x="\'fine\'" href=\'http\'>Say "hi"</a>',
        "<a href='http'>Say hi</a>",
    )


def test_singlequoting_markup_gate_remainder_attribute_grammar() -> None:
    """
    The question that spares a value ending in a
    literal backslash — does the rest of the tag
    parse? — is asked of the tag's real grammar,
    not only of quoted assignments. A boolean
    attribute, an unquoted value, and a later
    value holding escaped quotes are all ordinary
    continuations of a tag: a remainder reader
    that knew only quoted assignments answered
    no to each, the rescue fired on the
    backslash value after all, and its closing
    quote was eaten — the next attribute's single
    quotes leaked into the gate text exactly as
    in the plain literal-backslash shape above.
    The three shapes are that one remainder, in
    its three ordinary forms.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    target = "<a href='http'>Say hi</a>"
    assert passes(
        checker.singlequoting,
        '<a title="C:\\" disabled data-x="\'fine\'" href=\'http\'>Say "hi"</a>',
        target,
    )
    assert passes(
        checker.singlequoting,
        '<a title="C:\\" tabindex=0 data-x="\'fine\'" href=\'http\'>Say "hi"</a>',
        target,
    )
    assert passes(
        checker.singlequoting,
        '<a title="C:\\" data-y="a \\" \'fine\' \\" b" href=\'http\'>Say "hi"</a>',
        target,
    )


def test_french_witness_nonhead_rescue_against_unjudged_thief_is_kept() -> None:
    """
    The record of the heads a derivation acquits
    against a thief no derivation judges is not
    the heads' alone: a frame below the head that
    a walk rescues as such an opening's real
    closer — here a’, rescued in l’'s walk as the
    taker of ‘a, which the unjudged !’ took — is
    the same judgment in a lower place, and left
    out of the record it is barred nowhere: in
    the re-reading it pairs backwards over ‘ok,
    orphans ok’, and the decision sweeps both.
    The acquittal is one wherever the walk
    registers it — head, claimant or taker — under
    the same container question as the head's.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and !» and 'a' and the 'b' and 'ok'.",
        w10t + " et !’ et ‘a’ et l’« b » et ‘ok’.",
    )


def test_french_witness_unjudged_thief_closer_left_standing_stands() -> None:
    """
    A closer whose opening an unjudged thief took
    may never complete a pair in the scan at all:
    no ‘ follows ‘très bon’., so bon’ opens its
    backwards pair and stands on the stack at the
    text's end, and no walk ever runs below a head
    to acquit it. It is that opening's real closer
    all the same — the claim question, asked of
    the frames still standing when the scan ends,
    answers for it as it answers inside a walk —
    and the record takes it on that answer, under
    the same container question, so the decision
    keeps it instead of sweeping it as a loose
    mark the derivation never judged.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and !» and 'very good'.",
        w10t + " et !’ et ‘très bon’.",
    )


def test_french_witness_same_family_backwards_pair_is_no_nested_pair() -> None:
    """
    The claimed question reads the pair between a
    mark and its pair's closer as a quotation the
    text opens — a pair standing forwards, whose
    opening the mark stood before as a possessive
    stands. A pair a closing mark opened is no
    such quotation: the stray ’ after ‘fin’, which
    the witness pairs backwards with ‘a, is a
    shadow's pair, not a nesting inside ‘fin’ ...
    ’, and reading it as one deletes fin’, the
    outer pair's own closer, on the strength of a
    pair that is no quotation at all.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and the 'c' 'end' » 'a' the 'a'.",
        w10t + " et l’«c» ‘fin’ ’ ‘a’ l’«a».",
    )


def test_french_witness_acquitted_closer_is_kept_across_a_space() -> None:
    """
    The one reading the acquittal record does not
    keep is the elision's, and an elision is a
    mark glued to the quotation it belongs to:
    the character right after it is that
    quotation's opening. A space of the text
    between the closer and the next opening is
    not glue — ‘très bon’ ‘fin’ is one quotation
    ended and another begun, as ‘très bon’ «c» is
    — and a retention question that reads
    adjacency off the counts of non-whitespace,
    blind to the space, refuses the acquittal the
    derivation gave and deletes a real closer.
    Every other question here reads the character
    itself; this one reads it the same way.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and !» and 'very good' 'end'.",
        w10t + " et !’ et ‘très bon’ ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and !» and 'very good' 'c' and 'end'.",
        w10t + " et !’ et ‘très bon’ «c» et ‘fin’.",
    )


def test_french_witness_container_membership_is_the_whole_stack() -> None:
    """
    The container question at an acquittal asks
    whether the thief's container still stands
    open around the head — a question of
    membership, not of the stack's top. A forwards
    pair opened inside the container, still open
    itself when the head is judged (the “ of
    ‘très “ bon’), stands on top of the container
    without closing it: the « that holds the
    thief holds the head too, and its cascade
    reads them both. Asking only the innermost
    opener refuses the acquittal on a container
    that never closed; asking the whole stack
    keeps «!’‘» isolated all the same, for its »
    takes the « off the stack entirely.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and « !» and 'very “ good' and 'end' ».",
        w10t + " et « !’ et ‘très “ bon’ et ‘fin’ ».",
    )


def test_singlequoting_markup_gate_unquoted_value_may_open_with_backslash() -> None:
    r"""
    A backslash opens the escaped style of value
    only when a quote follows it: dir=\tmp is an
    unquoted value that happens to begin with a
    backslash, read as the bare run it is. Routing
    every backslash to the quoted-value reader —
    which finds no quote after it and answers that
    no value stands there — breaks the remainder
    question on an ordinary attribute, fires the
    rescue on the title before it, and leaks the
    next attribute's single quotes into the gate
    text, as the plain literal-backslash shape
    above leaked them.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        '<a title="C:\\" dir=\\tmp data-x="\'fine\'" href=\'http\'>Say "hi"</a>',
        "<a href='http'>Say hi</a>",
    )


def test_singlequoting_markup_gate_unquoted_value_stops_at_a_quote() -> None:
    """
    An unquoted value is a bare run of the tag's
    characters, and a quote is not one of them:
    the run ends where a quote stands, as it ends
    at whitespace and at the tag's end. A reader
    that lets the run swallow a quote reads the
    y=1" after an escaped-quote value as one
    unquoted assignment, closing quote and all,
    answers that the remainder parses, and
    suppresses the rescue the title's own closing
    quote was waiting for — its contents, single
    quotes among them, stand in the gate text.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting,
        '<a title="a \\" x = \'fine\' y=1" href=\'http\'>Say "hi"</a>',
        "<a href='http'>Say hi</a>",
    )


def test_french_witness_alternating_dead_and_plain_stack_keeps_its_verdict() -> None:
    """
    A stack alternating dead and plain frames keeps its verdict.

    The stack alternates dead uncommitted rescues
    and static-plain candidates, under a row of
    heads each rescued in its turn. Neither jump crosses the alternation
    alone — the descent link stops at a plain
    frame, which the walk must collect, and the
    plain jump stops at a dead rescue, which no
    walk may collect — so a walk that hops the
    two tables pair by pair pays the whole stack
    at every head, and emits a part per plain
    frame only to discard it when the head is
    rescued. The descent folds the plain jump
    into itself and crosses the stack as one
    descent: the dead frames link to the one
    landing, and the plain frames ride as one
    composite part, dropped whole with the
    discarded walk and read by substance at a
    commit. (The shape's cost is measured in the
    production report; a test suite does not
    assert a clock.)
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    steal = "« ‘ « l’ ‘ » ’ »"
    body = (f"{steal} d’ {steal} r’ ‘ «!’ ‘ ‘’» p’ ") * 60 + (f"{steal} h’ ‘ ") * 60
    assert passes(
        checker.singlequoting,
        "'z' and " + body,
        "«z» and " + body,
    )


def test_french_witness_judged_pair_elsewhere_does_not_poison_the_acquittal() -> None:
    """
    The question whether an unjudged thief's take
    stands in every reading is the thief's own: a
    judged pair cleared the thief's way only when
    the opening the thief would have closed in the
    re-reading — the nearest opening of its family
    standing before it — is one a judged pair took
    and no rescue has claimed since. Here the
    judged elision pair (l’, ‘autre) stands in the
    text before the !’ all the same, but the autre’
    after ‘autre takes that opening for its own
    closer in the cascade before the !’ is ever
    asked about, so the theft of ‘très no longer
    runs through the judged pair, and bon’ is
    ‘très's own closer in every reading the cascade
    signs. Reading the question globally — any
    judged pair completed anywhere before the
    stolen opening — let the one elision poison
    every acquittal after it in the text, and the
    decision swept bon’ in both shapes below: the
    first with bon’ standing at the text's end, the
    second with x’ rescued in a walk below a head.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and the 'a' and 'other' and !» and 'very good'.",
        w10t + " et l’« a » et ‘autre’ et !’ et ‘très bon’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and the 'a' and 'other' and !» and 'x' and the 'b' and 'ok'.",
        w10t + " et l’« a » et ‘autre’ et !’ et ‘x’ et l’« b » et ‘ok’.",
    )


def test_french_witness_standalone_stray_thief_acquits_its_closer() -> None:
    """
    A stray ’ standing after a space, rendering a
    closing mark of the source's own text, is no
    pair's closer: no pair this reading completed
    forwards in its family stands before it with
    the stray as the closer that pair spent. Its
    backwards pair over the quotation after it is
    an unjudged thief's like any other, and the
    closer of that quotation is acquitted against
    it as against the !’ glued to its punctuation.
    A position test that refused every thief after
    a space handed such a stray's marks to the
    decision unacquitted, and the decision swept
    the quotation's own closer in both shapes
    below — bon’ standing at the text's end, and
    a’ rescued in a walk, taking ok’ with it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and » and 'very good'.",
        w10t + " et ’ et ‘très bon’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and » and 'a' and the 'b' and 'ok'.",
        w10t + " et ’ et ‘a’ et l’« b » et ‘ok’.",
    )


def test_french_witness_head_acquittal_asks_the_derived_conditions() -> None:
    """
    The head's acquittal on the claim question is
    the same judgment as a rescued slot's and a
    standing frame's, under the same derived
    conditions: a head the viable-openings question
    declines is acquitted only when the thief's
    take stands in every reading. Here the thief
    is the !’, whose take of ‘users ran through
    the judged elision pair before it — ‘autre,
    the opening the !’ would have closed in the
    re-reading, was taken by that pair and no
    rescue has claimed it — so the claim answer is
    void and the possessive head is a shadow like
    any other, its pair's real closer the ici’
    after it. Asking the conditions at the walk's
    slots and the standing frames but not at the
    head kept the possessive by the acquittal the
    derivation itself had already refused twice
    over, and the counts failed on the mark that
    survived.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and the 'a' and 'other!' and 'users’ \"file\" here'.",
        w10t + " et l’« a » et ‘autre!’ et ‘users’ ‘file’ ici’.",
    )


def test_french_witness_second_stray_is_no_spent_closer() -> None:
    """
    Two strays stand after an early-closed pair:
    the first is that pair's spent closer, the
    closer the decision reads ‘users closing at,
    and the second renders a closing mark of the
    source's own, an unjudged thief of ‘très like
    the standalone stray. The spent-closer question
    reads the mark of the thief's own kind just
    before it: before the second stray stands the
    first, which is no pair's closer in this
    reading, so the second stray spent nothing and
    bon’ is acquitted against it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\" here' and » and 'very good'.",
        w10t + " et ‘users’ «file» ici ’ et ’ et ‘très bon’.",
    )


def test_french_witness_spent_closer_head_stands_or_falls_by_the_claimed_shape() -> (
    None
):
    """
    A head acquitted against a spent closer stands
    by its acquittal when the claimed shape holds
    for the pair the thief spent — one word
    trailing the nested pair before the thief, the
    shape the decision reads by removing the spent
    closer itself — and falls when the shape fails:
    with two words trailing, the decision keeps the
    spent closer, and a head kept beside it is one
    mark too many. The first shape below is the
    early-closed pair with its head after it; the
    second is the same text with a second word
    trailing the nested pair.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\" here' and 'very good' and 'end'.",
        w10t + " et ‘users’ «file» ici ’ et ‘très bon’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\" here' and 'very good' and 'end'.",
        w10t + " et ‘users’ «file» ici la ’ et ‘très bon’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'a' and » and 'very good' and 'end'.",
        w10t + " et ‘a’ et ’ et ‘très bon’ et ‘fin’.",
    )


def test_french_witness_compressed_descent_link_keeps_the_plain_crossing() -> None:
    """
    A descent link a discarded walk compresses over
    a plain block keeps the crossing it stands for:
    the first discarded walk links the dead rescue
    to the plain frame below it, the second follows
    that link, folds the plain frame into its own
    descent and compresses the link past it — and
    the committing walk that follows the compressed
    link never visits the plain frame at all. A
    link that recorded only its landing let the
    compression forget the crossing, and the plain
    frame below leaked into the filtered text for
    every committing walk after the second discard:
    with no discarded walk, or with one, the frame
    is swept; with two, it stood. The link now
    records whether its edge crossed plain frames,
    and following a link with the flag lends the
    descent the crossing, so the committing walk
    emits the composite part the frame is swept by.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    steal = "« ‘ « l’ ‘ » ’ »"
    assert passes(
        checker.singlequoting,
        w10s + " " + "« " * 7,
        w10t
        + " “ p1’ foo "
        + f"{steal} d1’ foo {steal} r1’ ‘ "
        + f"{steal} h’ ‘ " * 2
        + "« !’ ‘ » c’ ‘ ”",
    )


def test_french_witness_composite_part_survives_trimming_below_a_taker() -> None:
    """
    A composite part is a plain part for the
    trimming's question as it is for the commit's:
    its substance is claimless candidates, which
    take nothing and close nothing, so no pair of
    their own stands between the head and them, and
    a taker above the part is no reason to drop it.
    A committing walk that crossed a dead rescue
    and folded the plain frame below it into its
    descent collected that frame as a composite
    part only, and the trimming — which keeps a
    claimless part below a taker only when it
    stands among the plain parts — dropped the
    part whole, and the frame leaked. The flush
    that appends a composite part now records it
    among the plain parts too, and the trimming
    keeps it on the same terms as any plain
    segment.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    steal = "« ‘ « l’ ‘ » ’ »"
    assert passes(
        checker.singlequoting,
        w10s + " " + "« " * 5,
        w10t
        + " “ p1’ foo "
        + f"{steal} d1’ foo {steal} r1’ ‘ "
        + f"{steal} h’ ‘ "
        + f"{steal} t1’ foo « !’ ‘ » c’ ‘ ”",
    )


def test_french_witness_genuine_pair_does_not_mask_the_judged_stolen_opening() -> None:
    """
    The opening an unjudged thief would have closed
    in the re-reading is the nearest opening of its
    family STANDING before it — an opening a
    genuine pair consumed, or a rescued closer has
    taken, does not stand, and the question passes
    over it to the opening truly unclosed inside.
    Here a genuine pair (‘x’) stands between the
    judged-stolen ‘autre and the thief !’: reading
    only the nearest opening before the thief found
    ‘x, which no judged pair took, and acquitted
    users’ on a take that ran through the judged
    elision pair all the same — in the re-reading
    ‘autre stands again and !’ closes it, so the
    pair !’ opened dissolves and users’ is a shadow.
    The question now asks the viability search, the
    same one the claim question reads, which skips
    the openings no longer standing and lands on
    ‘autre. Both shapes below failed on the mask:
    the acquittal asked at the head, and at a
    standing frame at the scan's end.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and the 'a' and 'other “x”!' and 'users’ “file” here'.",
        w10t + " et l’« a » et ‘autre ‘x’!’ et ‘users’ ‘file’ ici’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and the 'a' and 'other “x”!' and 'users’ “file” here'.",
        w10t + " et l’« a » et ‘autre ‘x’!’ et ‘users’ «file» ici’.",
    )


def test_french_witness_stray_after_an_unrelated_earlier_pair_is_no_spent_closer() -> (
    None
):
    """
    A thief is a spent closer only of a pair it
    stands in early-closing reach of: the closer
    before it must be a candidate that closed a
    pair of its family early, with the thief
    standing where that pair's own closer is read.
    A stray ’ standing alone after a space, with
    an unrelated pair ‘a’ and another pair anywhere
    before it in the text, spent nothing — yet
    reading any earlier pair-closer plus any pair
    between as enough classified the stray as the
    spent closer of ‘a’, refused its acquittal at
    every site, and the decision swept the closer
    of the quotation after it. The shapes below
    cover the refusal at a standing frame with the
    earlier pair a candidate and with it no
    candidate at all, at a head, in a walk's slot,
    and with the earlier pair at the text's start.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'a' and \"file\" and » and 'very good'.",
        w10t + " et ‘a’ et «file» et ’ et ‘très bon’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'a!' and \"file\" and » and 'very good'.",
        w10t + " et ‘a!’ et «file» et ’ et ‘très bon’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'a' and \"file\" and » and 'very good' and 'end'.",
        w10t + " et ‘a’ et «file» et ’ et ‘très bon’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'a' and \"file\" and » and 'x' and the 'b' and 'ok'.",
        w10t + " et ‘a’ et «file» et ’ et ‘x’ et l’« b » et ‘ok’.",
    )
    assert passes(
        checker.singlequoting,
        "'a' " + w10s + " and » and 'very good' and 'end'.",
        "‘a’ " + w10t + " et ’ et ‘très bon’ et ‘fin’.",
    )


def test_french_witness_spent_closer_count_agrees_with_the_claimed_count() -> None:
    """
    The spent-closer question and the decision's
    claimed question count the pairs between the
    spent closer and the thief in one vocabulary:
    at the top level, a pair nested inside the
    pair between being that pair's content, not
    another pair standing between. The two once
    counted a nested quotation («file “x”») in
    two vocabularies — the derivation reading the
    one pair that stands between, the decision
    counting both openings inside it — so the
    claimed shape held on one side and failed on
    the other, the derivation acquitted bon’ and
    the decision kept users’, and both survived.
    The decision now counts the pairs between at
    the top level too, and the two questions
    agree on the shape whichever site asks it: a
    standing frame at the scan's end, and a head.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ «file “x”»' and 'very good'.",
        w10t + " et ‘users’ «file “x”»’ et ‘très bon’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ «file “x”»' and 'very good' and 'end'.",
        w10t + " et ‘users’ «file “x”»’ et ‘très bon’ et ‘fin’.",
    )


def test_french_exact_claimed_counts_pairs_between_at_the_top_level() -> None:
    """
    The decision's own claimed question counts the
    pairs between a closer and the mark after them
    at the top level, as the witness's question
    does: a pair nested inside the pair between is
    that pair's content. The exact reading once
    counted every opening inside the span, so on a
    short text — where the exact reading answers —
    it read two pairs between where the witness
    read one, declined the claim the witness
    granted, and kept a possessive the witness
    removed. The two readings now count in one
    vocabulary, and the small nested form below is
    judged the same on either side of the scale.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        "'users’ «file “x”»'.",
        "‘users’ «file “x”»’.",
    )
    assert passes(
        checker.singlequoting,
        "'users’ «file “x”»' and 'very good'.",
        "‘users’ «file “x”»’ et ‘très bon’.",
    )


def test_french_witness_take_stands_through_an_unjudged_thief() -> None:
    """
    A thief's take stands in every reading through
    a chain of unjudged thieves: when the opening
    the take lands on was itself taken by a thief
    no derivation judges, the question is asked of
    that thief in its turn, and the answer is the
    chain's. The question once stopped at the
    landing — a judged pair between the thief and
    the opening below acquitted the frame the take
    orphans, though the pair the thief's own thief
    completes is judged nowhere, and the re-reading
    replays that take and sweeps the frame anyway.
    Below, a head is acquitted at its judgment in
    the first shape and at the scan's end in the
    second; in both, the chain runs through an
    unjudged thief to the opening that grounds it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'keep' and 'users’ \"z\" more' and 'very good' and 'end'.",
        w10t + " et ‘garde’ et ‘users’ «z» plus’ ‘très’ et ‘très bon’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'keep' and 'users’ \"z\" more' and 'very good'.",
        w10t + " et ‘garde’ et ‘users’ «z» plus’ ‘très’ et ‘très bon’.",
    )


def test_french_witness_acquitted_head_no_longer_judges_its_pair() -> None:
    """
    A head the caller acquits — its run dropped
    whole as the first of its span — no longer
    judges its pair for the questions asked after
    it: the derivation that dropped it reads the
    text again with the head standing, so the
    pair's closer is no judged closer there, and a
    frame the head's thief took is acquitted on the
    re-reading's terms, not refused on the dropped
    reading's. The derivation once kept the dropped
    head's closer among the judged closers, and a
    head acquitted in the derivation was refused
    its own acquittal in the re-reading on the
    strength of a pair that stands nowhere. Below,
    the acquitted head is judged at the scan's end
    in the first shape and heads its own run in
    the second.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"z\" more' and 'very good' and 'end'.",
        w10t + " et ‘users’ «z» plus’ ‘très’ et ‘très bon’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"z\" more' and 'very good'.",
        w10t + " et ‘users’ «z» plus’ ‘très’ et ‘très bon’.",
    )


def test_french_witness_claimed_shape_judges_a_nested_opener_by_the_spent_mark() -> (
    None
):
    """
    The claimed shape's nested-opener question
    reads the opener against the spent mark, as
    the decision's question does: a nested opener
    is the spent closer's own mark come again, or
    the closing mark of the thief's family. The
    derivation once refused every nested opener
    that was no quotation opening at all, so a
    pair nested inside the pair between in the
    double-quote family — or in the thief's own,
    closed by its opening mark — failed the shape
    on the derivation's side while the decision
    granted it, and the head the shape acquits was
    swept. The two questions now judge the nested
    opener by the one rule, in the three families
    below.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ «file \"x\"» here' and 'very good' and 'end'.",
        w10t + " et ‘users’ «file “x”» ici’ et ‘très bon’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ «file» here' and 'very good' and 'end'.",
        w10t + " et ‘users’ »file« ici’ et ‘très bon’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ «file» here' and 'very good' and 'end'.",
        w10t + " et ‘users’ »file« ici ’ et ‘très bon’ et ‘fin’.",
    )


def test_french_witness_stray_after_sentence_punctuation_is_no_spent_closer() -> None:
    """
    A stray that stands after sentence punctuation
    is no pair's spent closer: the trailing between
    the pair between and the thief carries no word
    of the text, so no pair's running text reaches
    toward the thief across it — the punctuation
    ends the pair's sentence, and the thief is a
    stray of the text's own geometry, like the
    standalone strays. The classification once read
    only that the claimed shape failed, and a stray
    after ‘a’ «file»! — the pair before it complete
    at its own closer, the pair between the next
    quotation over — spent the ‘a’ pair and refused
    bon’ its acquittal. With words in the trailing,
    the pair's text does run on toward the thief,
    and the pinned dual below keeps its judgment:
    the shape holds on one word and bon’ stands;
    on two, the count cancels and bon’ falls.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'a' \"file\"! » and 'very good'.",
        w10t + " et ‘a’ «file»! ’ et ‘très bon’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\" here' and 'very good' and 'end'.",
        w10t + " et ‘users’ «file» ici ’ et ‘très bon’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\" here' and 'very good' and 'end'.",
        w10t + " et ‘users’ «file» ici la ’ et ‘très bon’ et ‘fin’.",
    )


def test_french_witness_claimed_pair_inside_a_double_quote_pair() -> None:
    """
    The claimed question on the witness path
    reads a possessive standing inside a pair of
    another family as it reads one inside a ‘
    pair: the pair between it and the pair's own
    closer may be a quotation written backwards,
    and the outer pair's family is no part of the
    shape. The question once answered only for
    pairs the witness closed at the mark itself —
    a ‘ pair's own early close — so a possessive
    inside a “ pair, which no ’ can close, was
    left standing while the exact readings and
    the converted source removed it. Below, the
    pair between is written backwards in the two
    families that write a pair backwards.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\"'",
        w10t + " et “users’ »file«”",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\"'",
        w10t + " et “users’ ”file“”",
    )


def test_french_witness_walk_rescue_against_a_standing_thief_is_recorded() -> None:
    """
    A frame a walk rescues against a thief that
    stands — a head the caller acquitted, whose
    pair no re-reading neutralizes — is recorded
    like a frame rescued against a thief no
    derivation judges: its pair stands in every
    reading too, and left out of the record the
    frame pairs backwards in the re-reading over
    the next quotation's opening and orphans its
    closer. The record once reached standing
    thieves only at a head's own judgment, so a
    walk's rescue below a later head went
    unrecorded and the frame it rescued was swept
    with the closer beyond it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s
        + " and 'les fichiers des users’ ici' and 'very good' and the 'b' and 'ok'.",
        w10t + " et ‘les fichiers des users’ ici’ et ‘très bon’ et l’« b » et ‘ok’.",
    )


def test_french_witness_standing_frame_against_a_standing_thief_is_recorded() -> None:
    """
    A candidate frame still standing when the
    scan ends, whose opening a standing thief
    took, is recorded on the same terms as a
    head's acquittal: the thief's pair stands in
    the re-reading, and the frame is that pair's
    real closer there. The scan's-end cascade
    once asked the claim question only against
    thieves no derivation judges, so the frame
    went unrecorded, and where the orphaned-
    closer test's reach was cut by an unpaired
    mark the decision swept the frame as a
    shadow. Below, the reach is cut by each of
    the two marks that cut it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'les fichiers des users’ ici' and 'very “ good'.",
        w10t + " et ‘les fichiers des users’ ici’ et ‘très “ bon’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'les fichiers des users’ ici' and 'very » good'.",
        w10t + " et ‘les fichiers des users’ ici’ et ‘très » bon’.",
    )


def test_french_witness_acquittal_against_a_standing_thief_stops_at_a_closed_container() -> (
    None
):
    """
    An acquittal against a standing thief is
    read inside the container the thief's take
    stands in, as every acquittal here is: when
    that container has closed, its own cascade
    has spoken for the marks inside it, and no
    mark outside it is acquitted by a take inside
    it. The head's record against a standing
    thief once skipped the container question
    the other acquittals ask, so a possessive
    outside a closed « pair was kept on the
    strength of a take the pair around it had
    already answered for.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and « 'les fichiers des users’ here' ‘very » and users’ and 'ok'.",
        w10t + " et « ‘les fichiers des users’ ici’ ‘très » et users’ et ‘ok’.",
    )


def test_french_witness_unwalked_frame_beyond_a_container_does_not_poison_the_standing_question() -> (
    None
):
    """
    The standing question is not poisoned by a
    frame no walk has reached: an opening a
    judged pair took is no standing opening for
    the thief after it when a frame standing
    beyond a container barrier already claims
    that opening as its own pair's closer — the
    cascade reads that frame as the opening's
    closer before it reads the thief, in the
    re-reading as in the derivation. The
    question once read the judged take alone,
    and answered for the thief off a state the
    unwalked frame's claim already answered:
    the frame the container sheltered was the
    opening's closer all along, and the thief's
    take stood.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and the 'a' and 'other' and « !” and 'mid' and 'z' ».",
        w10t + " et l’« a » et ‘autre’ et « !’ et ‘mid’ et ‘z’ ».",
    )


def test_french_witness_stray_after_word_and_punctuation_is_no_spent_closer() -> None:
    """
    The spent-closer classification's trailing
    leg reads the trailing between the pair
    between and the thief as the pair's own
    running text only while the pair's sentence
    runs on through it: a word followed by
    sentence punctuation, with the thief standing
    after the mark as its own token, ends the
    pair's sentence there as surely as the
    punctuation alone does, and the stray after
    it is a stray of the text's own geometry.
    The leg once asked only that a word stand in
    the trailing, so ‘a’ «file» ici! ’ spent the
    ‘a’ pair on the strength of ici and refused
    the stray's closer its acquittal, at the
    scan's end and at a head alike.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'a' \"file\" here! » and 'very good'.",
        w10t + " et ‘a’ «file» ici! ’ et ‘très bon’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'a' \"file\" here! » and 'very good' and 'end'.",
        w10t + " et ‘a’ «file» ici! ’ et ‘très bon’ et ‘fin’.",
    )


def test_french_witness_stray_after_word_and_comma_stays_a_spent_closer() -> None:
    """
    A comma ends no sentence: the trailing after
    the pair between carries the pair's running
    text on through it, and the stray after
    ‘users’ «file» ici, is that pair's closer in
    the count's terms, as the stray after ici la
    is — the classification the trailing leg's
    sentence-punctuation condition leaves
    standing, where a sentence mark in the
    trailing would have ended the pair's
    sentence and left the stray to its own
    geometry.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\" here' and 'very good'.",
        w10t + " et ‘users’ «file» ici, ’ et ‘très bon’.",
    )


def test_french_witness_stray_hugging_a_sentence_mark_stays_a_spent_closer() -> None:
    """
    A sentence mark the stray hugs is the closing
    cluster of the pair's own sentence: where no
    whitespace stands between the mark and the
    stray, as after ‘users’ «file» ici!’, the
    stray closes the pair hugging its sentence
    mark, and no sentence end stands between the
    pair's running text and its closer — the
    classification the trailing leg's
    sentence-punctuation condition leaves
    standing, where a stray standing after the
    mark as its own token is read on its own
    geometry instead.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\" here!' and 'very good'.",
        w10t + " et ‘users’ «file» ici!’ et ‘très bon’.",
    )


def test_claimed_pair_nested_backwards_agrees_between_readings() -> None:
    """
    A pair between a possessive and its pair's
    closer that a closing mark opened is a
    backwards pair — a shadow, not a quotation the
    text opens — in the exact claimed rule as in
    both witness branches: ‘users’ ’file‘’ inside
    “…” or «…» is no claimed shape, and the mark
    stays. The two readings of the conversion are
    compared on the conversion itself: the
    checker's comparison admits a one-mark reading
    difference, so the agreement of the readings
    is pinned where the readings are made.
    """
    prefix = "«a» " * 101
    for text in ("“users’ ’file‘”", "«users’ ’file‘»"):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text


def test_claimed_inside_a_backwards_pair_agrees_between_readings() -> None:
    """
    A possessive standing before a nested pair
    inside a pair another family wrote backwards
    (”…“, "…", »…«) is claimed by the exact
    readings: the readings complete the backwards
    pair around it, leaving it unpaired inside,
    and the pair's own closer stands after the
    nested pair. The witness scan completes no
    such pair — the pair's closer is an opening
    mark, which never resolves the crossing the
    possessive's own backwards frame raises — so
    its one reading held the possessive outside
    every pair and kept it. The witness's reading
    is completed where the scan left the pair's
    two halves unpaired in one gap, and the two
    readings of the conversion agree. The
    conversion itself is compared, as in the
    nested-backwards test above.
    """
    prefix = "«a» " * 101
    shapes = (
        ("« ”users’ »file«“ »", "« ”users »file«“ »"),
        ("« ”users’ ”file““ »", "« ”users ”file““ »"),
        ('« "users’ »file«" »', '« "users »file«" »'),
        ('« "users’ ”file“" »', '« "users ”file“" »'),
    )
    for text, filtered in shapes:
        assert filtercurlyapostrophes(text) == filtered
        assert filtercurlyapostrophes(prefix + text) == prefix + filtered


def test_possessive_inside_a_backwards_pair_agrees_between_readings() -> None:
    """
    A possessive inside a pair another family
    wrote backwards, with a phrase of the text
    between it and the nested pair after it,
    belongs to no quotation after it: the exact
    readings complete the backwards pair around
    it and the claimed rule declines the phrase,
    so the mark stays. The witness scan completes
    no such pair, so its one reading left the
    possessive loose outside every pair, and the
    flat rule for a loose mark removed it before
    any claimed question was asked. With the
    reading completed, the mark stands inside the
    pair, the phrase declines the claim on this
    path as on the other, and the two readings of
    the conversion agree.
    """
    prefix = "«a» " * 101
    for text in (
        "”users’ old «file»“",
        "»users’ old «file»«",
        '"users’ old «file"',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text


def test_french_witness_stray_hugging_a_sentence_cluster_stays_a_spent_closer() -> None:
    """
    The closing cluster of the pair's own sentence
    is the run of sentence marks the stray hugs,
    however many marks the run carries: ‘users’
    «file» ici!?’ hugs a cluster of two, and the
    stray after it is the pair's spent closer
    exactly as after the single mark of ici!’ —
    the cap of one was borrowed from the shapes
    seen, not from the semantics, and a cluster
    left standing read the stray as a stray and
    swept the pair after it instead.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    for cluster in ("!?", "!!", ".."):
        assert passes(
            checker.singlequoting,
            w10s + f" and 'users’ \"file\" here{cluster}' and 'very good'.",
            w10t + f" et ‘users’ «file» ici{cluster}’ et ‘très bon’.",
        )


def test_french_witness_sentence_marks_of_the_arabic_script() -> None:
    """
    The sentence marks are the marks of the
    languages the filter serves: a stray standing
    after ؟ (U+061F) as its own token is no spent
    closer, exactly as after its ASCII twin in
    ‘a’ «file» ici? ’ — the Arabic question mark
    ends the sentence standing between the pair
    and the stray — while a stray hugging ؟ or
    ۔ (U+06D4) is the pair's spent closer, the
    closing cluster of its own sentence, as after
    any hugged mark.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'a' \"file\" here? » and 'very good'.",
        w10t + " et ‘a’ «file» ici؟ ’ et ‘très bon’.",
    )
    for mark in ("؟", "۔"):
        assert passes(
            checker.singlequoting,
            w10s + " and 'users’ \"file\" here?' and 'very good'.",
            w10t + f" et ‘users’ «file» ici{mark}’ et ‘très bon’.",
        )


def test_possessive_glued_to_an_enclosing_closer_is_no_elision() -> None:
    """
    A possessive standing at the end of a pair,
    glued to that pair's own closing mark, is no
    elision of a quotation after it: the mark after
    it closes the pair that holds it, it does not
    open anything. The exact readings keep the
    mark; the witness deleted it, reading the
    closing ", “, or « after it as an opening
    mark because the raw character stands in the
    opening marks. The question every elision site
    asks is whether the next mark opens a following
    quotation or closes the pair enclosing the
    mark, and a closer of the enclosing pair is
    the second of those, on either path.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    prefix = "«a» " * 101
    for text in ('"the users’"', "”users’“", "»users’«"):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + ' and "the users’"',
        w10t + ' et "the users’"',
    )


def test_inner_closer_glued_to_an_outer_closer_is_no_elision() -> None:
    """
    A pair's own closer glued to the closing mark
    of the pair enclosing it is no elision either,
    on the exact path as on the witness path: the
    mark after it closes the enclosing pair, so
    the completing pair was not closed early at
    the possessive inside it, and the claimed rule
    does not decline its claim over the same
    misreading — the possessive inside is the
    mark the claim removes, not the pair's closer.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        "\"'les fichiers des users’ ici'\"",
        '"‘les fichiers des users’ ici’"',
    )
    assert passes(
        checker.singlequoting,
        "”'les fichiers des users’ ici'“",
        "”‘les fichiers des users’ ici’“",
    )
    assert passes(
        checker.singlequoting,
        "\"'users’ «file» here'\"",
        '"‘users’ «file» ici’"',
    )


def test_french_witness_rescued_head_glued_to_an_enclosing_closer_stands() -> None:
    """
    A head the derivation acquitted, glued to the
    closing mark of the pair enclosing it, stands
    by its acquittal: the mark after it closes
    that pair, it does not open the quotation the
    elision reading would belong it to, so the
    kept record is not refused over the raw
    character after it, and the elision branch
    does not delete what the record kept.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and \"!» and 'very good'\"",
        w10t + ' et "!’ et ‘très bon’"',
    )
    assert passes(
        checker.singlequoting,
        w10s + " and ”!» and 'very good'“",
        w10t + " et ”!’ et ‘très bon’“",
    )


def test_french_witness_elision_inside_a_pair_defers_to_the_claimed_question() -> None:
    """
    Inside a pair of another family, a mark
    standing directly before a nested pair is the
    claimed question's to judge: where that
    question declines — the nested pair trailed
    by the pair's own punctuation, not by a word —
    the mark is the pair's content standing
    before the nested quotation, as the exact
    readings keep it, and the elision branch does
    not delete it over the claimed question's
    answer.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\"!' and 'very good'.",
        w10t + " et ‘users’ «file»!’ et ‘très bon’.",
    )


def test_completed_gap_pairs_never_cross() -> None:
    """
    The pairs the witness completes inside a gap
    never cross.

    The completion pairs the leftovers of one gap
    with a single stack, as the scan's own stack
    discipline pairs them: a leftover closing mark
    of another family opens the pending pair, and a
    leftover opening mark of that family closes the
    innermost pending one — never a deeper one past
    a pending pair of another family, which paired
    the two halves across each other and corrupted
    every enclosing-pair lookup read off the
    completion. On ” a » users’ “ c « the crossed
    completion held users’ inside a pair that
    crossed its neighbour, and the witness deleted
    it; the exact readings keep it, and the witness
    at scale reads it the same way.
    """
    prefix = "«a» " * 101
    for text in ("” a » users’ “ c «", '" a ” b " users’ c “'):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text


def test_french_derivation_reads_the_completed_backwards_pair() -> None:
    """
    The derivation reads the backwards pair of
    another family the decision reading completes.

    On ”users’ old“ the candidate standing over the
    backwards pair's opening mark kept its closer
    from completing the pair in the derivation's
    greedy scan, and the closer was read instead as
    the opener of a pair written forwards — a
    container no text opened — which the stray ”
    inside ‘très ” bon’ then closed, so the
    container around the head !’ read as closed and
    bon’ was refused its acquittal, and the pair the
    fake container completed at consumed the “ the
    decision reading completes ”users’ old“ with,
    so users’ was deleted beside it. The derivation
    completes the pair as the readings do — the
    candidate's frame retired, the pair standing in
    its reading — and neither mark is lost. The
    re-reading the decision is taken from completes
    the pair on the same terms, and the target is
    asserted through the filter directly, so no
    deletion on the source's side can stand in for
    the target's keeping its marks: the source
    renders its own pair in ASCII quotes, whose
    conversion does not pair the “ of the pair with
    the ” of 'very ” good' across the sentence and
    delete the source's possessive beside the
    target's.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ old' and !» and 'very ” good'.",
        w10t + " et ”users’ old“ et !’ et ‘très ” bon’.",
    )
    target = "”users’ old“ et !’ et ‘très ” bon’."
    assert filtercurlyapostrophes(target) == target
    assert filtercurlyapostrophes(w10t + " et " + target) == w10t + " et " + target


def test_french_head_acquittal_reads_a_closed_container_for_any_thief() -> None:
    """
    A head is acquitted over no take that stands
    inside a container that has closed, whatever
    thief took its opening.

    The thief l’ inside « l’ ‘ » is a judged thief,
    no standing head, and the head outside the pair
    whose opening it took was acquitted on the
    viable-openings answer alone, because the
    closed-container check was asked only against a
    standing thief: in the re-reading the head then
    paired backwards over ‘fin’ and fin’ was
    deleted. The container leg of the one acquittal
    is a property of the opening's container, not
    of the thief's standing, and it is asked at the
    head's judgment for any thief, as it is asked
    at the acquittal's other two places.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and « ‘ » and users’ and 'end'.",
        w10t + " et « l’ ‘ » et users’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and « ‘ » and 'a' and 'end'.",
        w10t + " et « l’ ‘ » et l’« a » et ‘fin’.",
    )


def test_french_witness_elision_defers_inside_every_container_family() -> None:
    """
    The deferral inside a pair reads the holding
    pair's own closer in every family, and defers
    on the claimed question's own terms.

    The deferral resolved the holding pair's closer
    off the paired-closers map alone, which names
    only the forwards families: inside "..." and
    inside a backwards pair (”...“ or »...«) the
    lookup found no closer and the deferral fired
    on every nested shape, keeping a possessive the
    «...» reading deletes on a word's trail — while
    the source's "..." converts to «...» in the
    languages this check serves, so the asymmetry
    stood between the two sides of one comparison.
    And where the nested opening never closes in
    the reading (« users’ “ hi »), the deferral
    stood down and the witness deleted a mark the
    exact readings keep; and on a trail carrying a
    word and the pair's own punctuation together
    (ici!), the claimed question declines on its
    own test — a character that is no word
    character — where the deferral asked only for
    no word at all, and deleted in «...» what it
    kept in "...". The deferral now resolves the
    true closer of every container family, defers
    where the nested pair never closed, and defers
    where the trail holds a character that is no
    word character, as the claimed question reads
    it — the word-and-punctuation half of that
    deferral read where the trail runs to the
    holding pair's own closer in the reading,
    the shapes the stray tests settle governing
    the readings where the mark after the nested
    pair is spent as a backwards opener instead —
    and the deletion on a trail of words alone
    stands in every family alike, as it stood in
    «...».
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    # A word and the pair's own punctuation on the
    # trail (ici!): kept in "..." and in «...» alike.
    assert passes(
        checker.singlequoting,
        w10s + " and \"users’ 'file' here!\"",
        w10t + ' et "users’ «file» ici!"',
    )
    # A trail of words alone (is here): deleted in
    # "..." as in «...», the two sides together.
    assert passes(
        checker.singlequoting,
        w10s + " and \"users’ 'file' is here\"",
        w10t + ' et "users’ «file» est ici"',
    )
    # The backwards containers read by their own
    # closers: ”...“ and »...« delete on a word's
    # trail as «...» does.
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\" is here'",
        w10t + " et ”users’ «file» est ici“",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\" is here'",
        w10t + " et »users’ «file» est ici«",
    )
    # A nested opening that never closes in the
    # reading: the exact readings keep the mark.
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ “ hi'",
        w10t + " et ‘users’ “ hi’",
    )


def test_completed_gap_pairs_close_an_ascii_pair_over_a_backwards_leftover() -> None:
    """
    The completion closes an ASCII pair over a
    pending backwards leftover of another family.

    The directionless " closed only against a
    pending " standing innermost: with a ” left
    over above the pair's opening " — "users’ ”
    old" — the closing " stacked a second pending
    one instead, the pair never completed, and the
    possessive between the pair's two marks stood
    outside every pair in the witness, which
    deleted it; the exact readings complete the
    pair there and keep it, and the witness at
    scale reads it the same way. The " now closes
    the innermost pending " under the one stack's
    discipline, the leftovers above it retiring
    unpaired, as a family opener closes its own
    innermost pending pair.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + ' and "users’ ” old"',
        w10t + ' et "users’ ” old"',
    )
    prefix = "«a» " * 101
    text = '"users’ ” old"'
    assert filtercurlyapostrophes(text) == text
    assert filtercurlyapostrophes(prefix + text) == prefix + text


def test_french_derivation_retires_any_run_over_a_backwards_pair() -> None:
    """
    The derivation retires any run of ’ frames
    standing over a backwards pair's frame, as the
    decision reading completes the pair beneath
    them.

    The retirement reached only a candidate frame
    standing directly over the backwards frame:
    two candidates over ”...“ (users’ admins’), or
    a ’ no derivation suspects (!’), left the
    closer to open a forwards pair no text opened
    in the derivation as in the shape the
    retirement first closed, and the fake container
    took the same heads with it. The retirement
    now reads the run of ’ frames standing over
    the backwards frame, candidate or not, at any
    depth, and retires them together, so the
    derivation reads the pair the readings
    complete. The re-reading the decision is taken
    from retires the run on the same terms, and
    each target is asserted through the filter
    directly: the sources render their pairs in
    ASCII quotes, whose conversion does not pair
    the “ of the pair with the ” of 'very ” good'
    across the sentence, so no deletion on a
    source's side can stand in for a target's
    keeping its marks.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ admins’ old' and !» and 'very ” good'.",
        w10t + " et ”users’ admins’ old“ et !’ et ‘très ” bon’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and '!» old' and !» and 'very ” good'.",
        w10t + " et ”!’ old“ et !’ et ‘très ” bon’.",
    )
    for target in (
        "”users’ admins’ old“ et !’ et ‘très ” bon’.",
        "”!’ old“ et !’ et ‘très ” bon’.",
    ):
        assert filtercurlyapostrophes(target) == target
        assert filtercurlyapostrophes(w10t + " et " + target) == w10t + " et " + target


def test_french_head_acquittal_gate_holds_under_an_unrelated_forwards_opener() -> None:
    """
    The closed-container leg of the head's judgment
    is not disarmed by a forwards opener that is
    no part of the shape.

    The leg stood down wherever any forwards frame
    that opened before the container still stood
    open — meant for the pair whose own cascade is
    still reading the head as its content, the
    steal-block's outer pair — and an unrelated
    opener disarmed it the same way: a “ standing
    loose before « l’ ‘ », or the pair wrapped
    around a repeated shape, left the head outside
    the closed container acquitted over the judged
    thief inside it, and the head paired backwards
    over ‘fin’ in the re-reading and fin’ was
    deleted, as in the shape the leg first closed.
    The leg now stands down only for the forwards
    pair the head itself stands in, the pair whose
    cascade reads it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and “ and « ‘ » and users’ and 'end'.",
        w10t + " et “ et « l’ ‘ » et users’ et ‘fin’.",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and “ and « ‘ » and the 'a' and 'end'.",
        w10t + " et “ et « l’ ‘ » et l’« a » et ‘fin’.",
    )


def test_french_witness_elision_defers_past_a_later_closed_pair_of_the_family() -> None:
    """
    A later, closed, unrelated pair of the family does
    not kill an elision's deferral.

    The deferral of users’ inside « users’ “ hi » asks
    whether the “ family ever closes inside the holding
    pair; the ” of the later “autre” closes its own pair,
    outside the container, and reading the family's
    arrival off the whole text let that later pair answer
    for the container's span and refused the deferral the
    exact reading signs.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ “ hi' and 'other'",
        w10t + " et « users’ “ hi » et “autre”",
    )


def test_french_witness_ascii_backwards_pair_retires_in_the_rereading() -> None:
    """
    The re-reading of the neutralized text retires the
    run over an ASCII backwards pair as the derivation
    does.

    On "users’ old" the derivation completes the pair
    over users’ and acquits bon’; the re-reading the
    decision is taken from stacked a second " over the
    run instead, the fake forwards pair paired with the
    stray " inside ‘très " bon’, and the possessive the
    completed pair holds as its content was deleted on
    the re-reading's word.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + ' and "users’ old" and !» and \'very " good\'.',
        w10t + ' et "users’ old" et !’ et ‘très " bon’.',
    )


def test_french_head_acquittal_gate_holds_under_a_closed_forwards_pair() -> None:
    """
    A closed unrelated forwards pair does not stand the
    acquittal gate down.

    The gate over l’« a » reads whether an outer pair
    still open around the closed container is the head's
    own reading pair; a pair that has already closed
    (“ ... ” standing whole around the sentence) is no
    reading pair of the head inside « l’ ‘ », and the
    gate holds for it as it holds for the unclosed
    opener of the settled shape.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and “ and « ‘ » and 'a' and 'end' ”.",
        w10t + " et “ et « l’ ‘ » et l’« a » et ‘fin’ ”.",
    )


def test_completed_gap_pairs_reads_the_last_mark_off_the_sorted_gap() -> None:
    """
    The completion reads each character's last mark in
    the gap off the gap in mark order.

    The gap below turns on last_of_char['«'] being the
    mark at index 6: read off the gap set's own iteration
    order — the process's hash order — the answer stood
    wherever the hash left it, and the " at index 3
    closed over the » at index 2 in one process and not
    in another. In mark order the pair is (2, 6) in
    every process.
    """
    chars = ["«", '"', "»", '"', "’", "’", "«"]
    marks = list(enumerate(chars))
    roles = {
        char: (
            "opening" if char in standard.pairedclosers or char == '"' else "closing"
        )
        for char in set(chars)
    }
    unpaired = frozenset((index, roles[char]) for index, char in enumerate(chars))
    completed, _unpaired = standard._complete_gap_pairs(
        frozenset(), unpaired, marks, set()
    )
    assert completed == frozenset({(2, 6)})


def test_french_witness_elision_defers_when_the_nested_closer_is_spent_inside() -> None:
    """
    A nested closer already spent by an inner pair
    inside the container is no arrival for the
    nested pair.

    Inside « users’ “ hi “x” a! » the nested “ never
    closes in the witness's reading, and the only ”
    before the holding pair's own closer is the
    closer of the inner pair “x”, an opener standing
    inside the container after the nested one: that
    closer is spoken for by the pair it closes, and
    its presence inside the container no more closes
    the nested pair than the ” of “autre” after the
    container does. The deferral the exact readings
    sign stands, and users’ is kept.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ “ hi “x” a!'",
        w10t + " et « users’ “ hi “x” a! »",
    )


def test_french_witness_elision_defers_under_a_following_same_family_quote() -> None:
    """
    The word-and-punctuation deferral reads the
    holding pair's closer where a following quote
    of the same family spends it as a backwards
    opener.

    On « users’ «file» ici! » et « très bon » the
    holding pair's own closer is spent as the
    opener of a backwards pair against the « of
    the quotation after it, and the holding pair
    closes at that quotation's closer instead: the
    trail after the nested pair (ici!) still runs
    to the holding pair's own closer in the
    position's readings, and the claimed question
    declines the shape on its own test, as it
    declines it where the pair closes at the mark
    itself. The source renders its trailing
    quotation in another family (‘very good’),
    which the conversion leaves standing, and
    keeps users’; the witness reads the target on
    the same terms.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ \"file\" here!' and ‘very good’",
        w10t + " et « users’ «file» ici! » et « très bon »",
    )


def test_french_witness_forwards_pair_orphaned_by_a_backwards_pairing() -> None:
    """
    A forwards pair the witness leaves unpaired
    because a later closer pairs backwards over an
    interposed mark is completed as the readings
    complete it.

    On « users’ old » !’ repeated, the first pair's
    own » does not close its « in the witness's one
    pass — the possessive's frame stands between —
    and a later » pairs backwards over the !’
    standing after the pair, so the pair stands
    unpaired in the reading and its possessive
    outside every pair, where the ASCII rendering
    of the same text keeps all three of its
    possessives over the same shape. The completed
    reading holds the pair, and the possessive
    inside it stands.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        '\'a\' "users’ old" !’ "users’ old" !’ "users’ old" !’',
        '« a » "users’ old" !’ "users’ old" !’ "users’ old" !’',
    )
    text = "« a » « users’ old » !’ « users’ old » !’ « users’ old » !’"
    assert filtercurlyapostrophes(text) == text


def test_french_derivation_backwards_pair_stands_in_the_rereading() -> None:
    """
    The backwards pair the derivation completes
    stands in the re-reading the decision is taken
    from, asserted on the target itself.

    The derivation completes ”users’ old“ under the
    candidate standing over it; the re-reading of
    the neutralized text is the reading the
    decision signs, and a pair it left uncompleted
    there deletes the possessive the completed pair
    holds as its content, on that reading's word
    alone. The target is asserted directly: a
    deletion on both sides of a comparison is no
    pass, however the two sides came by it.
    """
    w10t = " ".join(f"« w{i} »" for i in range(10))
    for text in (
        w10t + " et ”users’ old“ et !’ et ‘très ” bon’.",
        w10t + " et ”users’ admins’ old“ et !’ et ‘très ” bon’.",
        w10t + " et ”!’ old“ et !’ et ‘très ” bon’.",
    ):
        assert filtercurlyapostrophes(text) == text


def test_loose_dq_witness_reads_the_ascii_pair_the_rereading_completes() -> None:
    """
    The loose-" witness reads a text on the
    re-reading's terms, as the filter's own
    decision does.

    On "users’ old" the witness's flat pass stacks
    a second " over the possessive and leaves both
    marks unpaired, counting two loose " where the
    re-reading — the reading the filter decides
    from — retires the run over the pair's opening
    and completes the pair, leaving none.
    """
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert standard._loose_dq_witness(w10t + ' et "users’ old" et ‘très bon’') == 0


def test_french_outermost_backwards_pair_of_a_family_stands_completed() -> None:
    """
    Two closers of one family before its opener:
    the completion pairs the outer one, as the
    readings do.

    On ” users’ ” admins’ “ the completion paired
    the inner ” with the “, holding admins’ alone,
    and the outer ” stood outside the pair with
    users’ beside it, outside every pair the
    witness completes — where the readings pair
    the outer ” with the “, the one pair that
    holds both possessives as its content, and keep
    both marks.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ ” admins’'",
        w10t + " et ” users’ ” admins’ “",
    )
    prefix = "«a» " * 101
    text = "” users’ ” admins’ “"
    assert filtercurlyapostrophes(text) == text
    assert filtercurlyapostrophes(prefix + text) == prefix + text


def test_french_head_acquittal_gate_holds_despite_a_stray_inside_the_outer_pair() -> (
    None
):
    """
    A stray ’ inside a closed outer pair is no
    cascade head, and does not stand the acquittal
    gate down.

    The gate over l’« a » stood down wherever any
    ’ frame stood between the outer pair's frame
    and the head: the admins’ standing inside the
    closed “ ... ” around the sentence is such a
    frame by position alone, a possessive of the
    outer pair's own text that no cascade reads as
    a head, and standing the gate down for it
    acquitted l’ over the closed « l’ ‘ » as the
    shapes the gate first closed acquitted theirs.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and “ and admins’ and « ‘ » and 'a' and 'end' ”.",
        w10t + " et “ et admins’ et « l’ ‘ » et l’« a » et ‘fin’ ”.",
    )


def test_french_backwards_pair_inside_single_quotes_survives_repetition() -> None:
    """
    A backwards pair nested inside ‘...’ keeps its
    marks when the shape repeats to witness scale.

    On one copy of ‘»users’ old« et bon’ the filter
    keeps both marks; repeated, the filter deleted
    users’ and bon’ on the earlier copies — the
    derivation's reading of one copy read the next
    copy's marks into its own pairs, and the marks
    the first copies' pairs hold were judged on a
    reading that crossed the copies.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        "'a' " + " ".join(["‘«users’ old» and good’"] * 8),
        "« a » " + " ".join(["‘»users’ old« et bon’"] * 8),
    )


def test_french_witness_crossing_retires_an_unclosed_foreign_opener() -> None:
    """
    A candidate closing ‘ over an unclosed foreign
    opener retires the opener and closes the pair,
    as the plain scan reads the same crossing.

    At witness scale the derivation's scan met
    bon’ with ‘ open and a foreign opener standing
    unclosed on top of it — a ", a «, a “ that no
    closer ever answers — and pushed a backwards
    frame for the candidate instead of retiring
    the opener and completing the pair below it.
    No run was derived from that reading, so the
    filter decided from the pass itself, where
    bon’ stood loose outside every pair, and
    deleted a mark the exact readings keep as
    the pair's own closer.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    for foreign in ('"', "«", "“"):
        source = w10s + f" and 'very {foreign} good'."
        target = w10t + f" et ‘très {foreign} bon’."
        assert passes(checker.singlequoting, source, target)
        assert filtercurlyapostrophes(target) == target


def test_french_witness_elision_defers_with_a_foreign_opener_in_the_nested_pair() -> (
    None
):
    """
    The deferral holds where the nested pair
    carries an unclosed foreign opener and a
    following quote spends the container's closer.

    Inside « users’ « hi “x » a! » the inner pair
    of the container's own family holds a “ no
    closer answers, and the « autre » after the
    container spends the container's » as a
    backwards opener. The exact readings keep
    users’ on both sides; the witness deleted it
    on the target, reading the spent closer as
    no closer of the pair in position, where the
    deferral's own terms — the closer standing
    in the trail's position, spent or not — hold
    it as the container's.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ « hi “x » a!' and ‘other’",
        w10t + " et « users’ « hi “x » a! » et « autre »",
    )


def test_french_backwards_pair_inside_single_quotes_twice_with_an_ascii_source() -> (
    None
):
    """
    Two copies of ‘»users’ old« et bon’ keep both
    marks when the source has no mark to lose.

    The shape stood green while both sides
    rendered it inside ‘...’: each side deleted
    its own first bon’ and the deletions
    cancelled. With the source's copies in
    '...' — which the conversion renders «...»,
    holding no bon’ at all — the target's exact
    reading still deleted bon’ of the first
    copy: the retirement the witness scale reads
    off the standing opener between the arriving
    mark and the nested closer was never read on
    the exact path, and the first copy's bon’
    stood as a shadow head over a container the
    nested reading had already formed.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        "'a' '«users’ old» and good' '«users’ old» and good'",
        "« a » ‘»users’ old« et bon’ ‘»users’ old« et bon’",
    )
    target = "‘»users’ old« et bon’ ‘»users’ old« et bon’"
    assert filtercurlyapostrophes(target) == target


def test_loose_dq_witness_reads_a_nested_ascii_pair_inside_single_quotes() -> None:
    """
    The loose-" witness completes an ASCII pair
    nested inside ‘...’ over its possessive, as
    it completes the flat pair.

    On ‘"users’ old" et bon’ the re-reading's
    crossing is the flat shape's one level down:
    users’ arrives with ‘ open and " standing on
    top of it, and the re-reading — which derives
    no runs — could not push the backwards frame
    the derivation pushes at that crossing, so
    the strict reading aborted and the lenient
    one retired the " and paired (‘, users’)
    instead, leaving both " and bon’ loose and
    the count at two where the readings complete
    both pairs and leave none.
    """
    text = '‘"users’ old" et bon’'
    reading = standard._witness_reading(text, lenient=False, rereading=True)
    assert reading is not None
    assert (0, 4) in reading[0]
    assert (1, 3) in reading[0]
    assert standard._loose_dq_witness(text) == 0
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert standard._loose_dq_witness(w10t + ' et ‘"users’ old" et bon’') == 0


def test_french_witness_top_level_plain_segments_stay_in_a_run() -> None:
    """
    Plain segments at the top level are a head's
    shadows as segments inside a pair are not.

    The run below a head dropped every plain part
    whose walk found no taker, on the derivation
    that a claimless segment below a head with no
    taker is protected content inside an enclosing
    pair — the admins’ inside “...” the gate's
    shape holds. At the top level there is no
    enclosing pair: of x’ x’ before ‘a’ et ‘b’,
    the first x’ is a plain part below the second
    with no taker, and dropping it left it alive
    in the re-reading to steal ‘a, orphaning a’
    into stealing ‘b, where the readings
    neutralize both x’ as the one head's run.
    The exclusion now reads the separation the
    derivation meant: a plain part divided from
    its head by an enclosing pair stays out, and
    plain siblings on the head's own level stay
    in.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'a' and 'b'",
        w10t + " et x’ x’ ‘a’ et ‘b’",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'a' and 'b'",
        w10t + " et x’ x’ x’ ‘a’ et ‘b’",
    )
    # The shape the exclusion was derived for
    # stands: a plain segment inside an enclosing
    # pair is no shadow of a head outside it.
    assert passes(
        checker.singlequoting,
        w10s + " and “ and admins’ and « ‘ » and 'a' and 'end' ”.",
        w10t + " et “ et admins’ et « l’ ‘ » et l’« a » et ‘fin’ ”.",
    )


def test_french_witness_crossing_retires_a_stack_of_unclosed_foreign_openers() -> None:
    """
    The crossing retirement is not one frame deep.

    A candidate closing ‘ over unclosed foreign
    openers retires the whole stack of them, at any
    depth and of any family — forwards openers and
    backwards frames awaiting «/“ alike — and
    closes the pair below, as the plain scan reads
    the same crossing. Unclosed is read off the
    structure of the family's own marks: a later
    balanced pair of the same family («autre»,
    “autre”) supplies a closer for its own pair,
    not for the frame standing open, so the frame
    is unclosed however many of its closer stand
    later in the text. A frame whose closer does
    arrive on its own terms is no leftover, and
    nothing is retired over it (see the « of
    ‘«users’ old», answered by its »).
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    # Two unclosed foreign openers over ‘, and three.
    for foreign in ('" «', '" “', "« “", "“ «", '" « “'):
        source = w10s + f" and 'very {foreign} good'."
        target = w10t + f" et ‘très {foreign} bon’."
        assert passes(checker.singlequoting, source, target)
        assert filtercurlyapostrophes(target) == target
    # Unclosed backwards openers over ‘.
    for foreign in ("»", "”"):
        source = w10s + f" and 'very {foreign} good'."
        target = w10t + f" et ‘très {foreign} bon’."
        assert passes(checker.singlequoting, source, target)
        assert filtercurlyapostrophes(target) == target
    # A later balanced pair of the frame's own
    # family does not close the frame.
    for opener, closer in (("«", "»"), ("“", "”")):
        source = w10s + f" and 'very {opener} good' and 'other'."
        target = w10t + f" et ‘très {opener} bon’ et {opener}autre{closer}."
        assert passes(checker.singlequoting, source, target)
        assert filtercurlyapostrophes(target) == target
    # Two dead openers, and a balanced pair besides.
    source = w10s + " and 'very \" « good' and 'other'."
    target = w10t + ' et ‘très " « bon’ et «autre».'
    assert passes(checker.singlequoting, source, target)
    assert filtercurlyapostrophes(target) == target


def test_french_witness_elision_defers_when_a_later_balanced_pair_supplies_the_closer() -> (
    None
):
    """
    A buried mark opens no backwards pair over a
    frame whose own closer a later pair took.

    Inside « users’ « hi “x » the “ was never
    answered on its own terms: the only ” after it
    belongs to the balanced pair “y” that follows
    « autre ». Reading the next ” in the text as
    the frame's closer — as the answer did when
    the closer never arrived at all — lets the »
    open a backwards pair over a quotation the
    text wrote and never closed, and the witness
    deletes users’ the exact readings keep. The
    closer that counts is the one that reaches the
    frame: a ” an intervening “ of the same family
    opens a pair over is that pair's, not the
    frame's.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ « hi “x » a!' and ‘other’ and 'y'",
        w10t + " et « users’ « hi “x » a! » et « autre » et “y”",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'users’ « hi “x » a!' and ‘other’ and 'y' and 'z'",
        w10t + " et « users’ « hi “x » a! » et « autre » et “y” et “z”",
    )
    target = w10t + " et « users’ « hi “x » a! » et « autre » et “y”"
    assert filtercurlyapostrophes(target) == target


def test_claimed_pair_dissolved_by_a_loose_counterpart_after_the_mark() -> None:
    """
    A claim rests on no pair a leftover dissolves
    from either side of the mark it claims.

    The pair a claimed verdict rests on must be a
    container the reading itself signs: a mark one
    of the pair's ends was there to meet, left
    unpaired inside the pair, dissolves it — after
    the claimed mark as before it, the judgment
    the pairing's honesty asks of the whole span.
    On « users’ «file» « » the loose « standing
    after users’, before the pair's own », is the
    closing end's counterpart, and the pair read
    around it is the «'s own pair read backwards,
    not a quotation holding users’: the exact path
    kept the possessive the witness path deletes,
    on a container the text does not form.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        "'a' and « 'file' « »",
        "« a » et « users’ «file» « »",
    )
    assert passes(
        checker.singlequoting,
        "'a' and « 'file' « » and « 'file' « »",
        "« a » et « users’ «file» « » et « users’ «file» « »",
    )


def test_loose_dq_witness_reads_an_ascii_pair_under_nesting_inside_single_quotes() -> (
    None
):
    """
    The loose-" witness completes an ASCII pair
    nested at any depth inside ‘...’.

    On ‘«"users’ old"» et bon’ the re-reading's
    crossing is the flat shape's, one container
    further out: users’ arrives with ‘ open and a
    " standing over it, under a « the bon’ does
    not close. The re-reading derives no runs, and
    its crossing branch asked for the " directly
    over the ‘ — a fixed depth the first nested
    container defeats — so the strict reading
    aborted and the lenient one mis-paired, at
    any depth of forwards nesting between the ‘
    and the ".
    """
    for text, pairs in (
        ('‘«"users’ old"» et bon’', ((0, 6), (1, 5), (2, 4))),
        ('‘“"users’ old"” et bon’', ((0, 6), (1, 5), (2, 4))),
        ('‘«“"users’ old"”» et bon’', ((0, 8), (1, 7), (2, 6), (3, 5))),
    ):
        reading = standard._witness_reading(text, lenient=False, rereading=True)
        assert reading is not None
        for pair in pairs:
            assert pair in reading[0]
        assert standard._loose_dq_witness(text) == 0
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert standard._loose_dq_witness(w10t + ' et ‘«"users’ old"» et bon’') == 0


def test_french_witness_plain_siblings_separated_by_completed_pairs_stay_in_a_run() -> (
    None
):
    """
    A completed pair between top-level siblings is
    a sibling, not a scope.

    The run below a head read a plain segment's
    separation off the last pair the scan completed
    before the head's own: any completed pair
    standing between the segment and the head
    divided them. But a pair completed between two
    siblings on one level — «foo» between two x’ at
    the top level — is content of their own level,
    not a container around the first of them: read
    with the head neutralized, the first x’ opens
    the same shadow against ‘a as it does with no
    pair between. A segment is divided from its
    head only by a pair standing inside a scope
    that holds the segment — a container's own
    content pair, as « l’ ‘ » stands inside the
    “...” that holds the admins’ of the gate's
    shape.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and 'foo' and 'a' and 'b'",
        w10t + " et x’ «foo» x’ ‘a’ et ‘b’",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'foo' and 'bar' and 'a' and 'b'",
        w10t + " et x’ «foo» «bar» x’ ‘a’ et ‘b’",
    )
    assert passes(
        checker.singlequoting,
        w10s + " and 'foo' and 'a' and 'b'",
        w10t + " et x’ “foo” x’ ‘a’ et ‘b’",
    )


def test_dead_block_reads_deadness_after_the_candidate_not_from_the_push() -> None:
    """
    A buried frame is dead on the text after the
    candidate, in its own direction.

    The derivation retires the block of frames over
    the pair a candidate closes when none of them
    can still be met. Deadness was read off the one
    signed balance of the frame's family, from the
    frame's own push: a completed pair of the
    opposite direction standing between the push
    and the candidate returned the balance to the
    level before the frame's mark, and the frame
    read alive with no closer of its own anywhere
    after the candidate; a balanced pair of the
    opposite direction later in the text returned
    it too. The two directions keep separate
    ledgers — a pair written backwards spends
    nothing of the forwards ledger, a pair written
    forwards nothing of the backwards one — and
    each is read strictly after the candidate.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # (a) an opposite-direction pair completed
    # between the push and the candidate.
    assert passes(
        checker.singlequoting,
        pad_s + "and 'very « “ »foo« ” good'.",
        pad_t + "et ‘très « “ »foo« ” bon’.",
    )
    # (a) mirrored: the buried frame is backwards,
    # the pair completed before the candidate is
    # written forwards.
    assert passes(
        checker.singlequoting,
        pad_s + "and 'very » ” «foo» “ good'.",
        pad_t + "et ‘très » ” «foo» “ bon’.",
    )
    # (b) a later balanced pair of the opposite
    # direction, either way round.
    assert passes(
        checker.singlequoting,
        pad_s + "and 'very » good' and 'other'.",
        pad_t + "et ‘très » bon’ et «autre».",
    )
    assert passes(
        checker.singlequoting,
        pad_s + "and 'very « good' and 'other'.",
        pad_t + "et ‘très « bon’ et »autre«.",
    )
    # (b) one step further: two balanced pairs of
    # the opposite direction after the candidate.
    assert passes(
        checker.singlequoting,
        pad_s + "and 'very » good' and 'other'.",
        pad_t + "et ‘très » bon’ et «autre» et »autre«.",
    )


def test_dead_block_judges_a_standing_ascii_frame_by_rank_and_parity() -> None:
    """
    A standing " frame is met by the parity of the
    " marks after the candidate, not their count.

    The " marks after the candidate pair among
    themselves; only an odd remainder reaches the
    standing frames, and it closes the innermost
    one. Judged by the raw count, a frame with two
    marks after it — the two of "autre", a pair of
    the text's own — read alive, the candidate
    below it was pushed backwards over it, and the
    next pair completed it as a shadow head.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert passes(
        checker.singlequoting,
        pad_s + "and 'very \" good' and 'end' and \"other\".",
        pad_t + 'et ‘très " bon’ et ‘fin’ et "autre".',
    )
    # One step further: four marks after the
    # candidate — two pairs of the text's own —
    # leave the standing frame just as unmet.
    assert passes(
        checker.singlequoting,
        pad_s + 'and \'very " good\' and \'end\' and "other" and "more".',
        pad_t + 'et ‘très " bon’ et ‘fin’ et "autre" et "plus".',
    )


def test_inside_pair_dissolves_backwards_containers_on_all_four_conditions() -> None:
    """
    A dissolved backwards container shelters no
    possessive either.

    The shelter veto inside a completed pair read
    only the two dissolution conditions that face
    the pair's own ends; the claim's honesty reads
    all four. For a container written backwards
    (»...«, ”...“) the veto never fired, so a
    possessive the witness path deletes at scale
    was sheltered at the exact scale by a pair the
    text does not form. The veto now reads the
    pair's dissolution whole — with the settled
    shelter of ” users’ ” admins’ “ standing,
    whose loose mark is followed inside the pair
    by content of its own.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        "'a' and » 'file' » «",
        "« a » et » users’ «file» » «",
    )
    assert passes(
        checker.singlequoting,
        "'a' and ” 'file' ” “",
        "« a » et ” users’ «file» ” “",
    )
    # One step further, at the filter's own level:
    # the two dissolved containers in one text, and
    # the ”...“ container twice over — the filter
    # removes each possessive the dissolved pair
    # was sheltering.
    mixed = "« a » et » users’ «file» » « et ” users’ «file» ” “"
    assert standard.filtercurlyapostrophes(mixed) == mixed.replace("users’", "users")
    doubled = "« a » et ” users’ «file» ” “ et ” users’ «file» ” “"
    assert standard.filtercurlyapostrophes(doubled) == doubled.replace(
        "users’", "users"
    )


def test_loose_dq_witness_crossing_admits_backwards_frames() -> None:
    """
    The re-reading's crossing admits a backwards
    frame between the ‘ and the ".

    The crossing branch asked for opening frames
    only between the ‘ a candidate hangs on and
    the " over it. A frame written backwards
    (», ”) standing there instead left the strict
    re-reading with no reading at all, and the
    loose-" witness counted the pair's two marks
    loose on a text whose own reading completes
    them.
    """
    assert standard._loose_dq_witness('‘»"users’ old"« et bon’') == 0
    assert standard._loose_dq_witness('‘”"users’ old"“ et bon’') == 0
    # One step further: two backwards frames
    # between the ‘ and the ".
    assert standard._loose_dq_witness('‘»»"users’ old"«« et bon’') == 0


def test_scope_guard_counts_only_a_live_opener_as_scope() -> None:
    """
    A stray opener with no closer in the text is
    no scope.

    The run's separation read a completed pair
    between a plain segment and its head as
    dividing them whenever any forwards opener
    still stood below the segment. A “ the text
    never closes stands there as dead weight: the
    x’ above it is the head's sibling on the top
    level, not content of a container, and read
    with the head neutralized it opens the same
    shadow against ‘a — it belongs in the run.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    w10s = " ".join(f"'w{i}'" for i in range(10))
    w10t = " ".join(f"« w{i} »" for i in range(10))
    assert passes(
        checker.singlequoting,
        w10s + " and “ and 'foo' and 'a' and 'b'",
        w10t + " et “ et x’ «foo» x’ ‘a’ et ‘b’",
    )
    # One step further: the stray opener is a «,
    # whose family does complete pairs elsewhere
    # in the text — this mark still has no closer
    # of its own after it.
    assert passes(
        checker.singlequoting,
        w10s + " and « and 'foo' and 'a' and 'b'",
        w10t + " et « et x’ «foo» x’ ‘a’ et ‘b’",
    )


def test_backwardsopens_answers_the_fa_crossing_shape() -> None:
    """
    The buried-closer question keeps its answers
    on the shape that asks it at scale.

    On the fa shape — a “ buried under k backwards
    closers, then k forwards pairs — quotepairing
    asks, for each buried closer, whether a closer
    of its own stands unspoken-for after it. The
    answer is read off the family's precomputed
    balance now, not walked mark by mark; the
    reading of the text is the same reading.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    body = "« “ " + "» « " * 20 + "“y” " * 20 + "” »"
    assert passes(checker.singlequoting, "'a' " + body, "«a» " + body)


def test_dead_block_trigger_shape_keeps_its_reading() -> None:
    """
    The dead-block cost shape keeps its reading.

    On ‘ “ followed by k dead « frames and the ”
    that meets the “, every buried candidate asks
    after the ‘ below the “: the frames over it are
    dead, the “ is not, and nothing is retired —
    the reading the shape has always had, now
    reached without re-walking the stack for each
    candidate.
    """
    text = "«a» ‘ “ " + "« y’ " * 20 + "”"
    assert standard.filtercurlyapostrophes(text) == text


def test_backwards_ledger_discounts_only_pairs_the_backwards_pairing_leaves() -> None:
    """
    A forwards pair is discounted in the backwards
    ledger only when its closing mark is not itself
    paired backwards.

    The backwards ledger zeroed every mark the
    forwards pairing had taken, so a standing »
    whose own backwards pair the exact reading
    completes at a later « — the «file» and the
    final « » both standing forwards-paired around
    it — read dead, the derivation retired it, and
    the witness paired ‘ with the bon’ the exact
    path deletes. The discount is the mirror of the
    forwards ledger's own: a pair counts nothing in
    the other direction's ledger only when the end
    of it that stands later in the text is not
    itself paired in that direction — the pair the
    backwards reading completes is read off the
    marks the discount keeps.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert passes(
        checker.singlequoting,
        pad_s + "'q' ‘ » bon «file» « »",
        pad_t + "«q» ‘ » bon’ «file» « »",
    )
    # One step further: a second forwards pair
    # standing between the » and the « it answers.
    assert passes(
        checker.singlequoting,
        pad_s + "'q' ‘ » bon «file» «x» « »",
        pad_t + "«q» ‘ » bon’ «file» «x» « »",
    )


def test_inside_pair_shelter_is_judged_on_the_mark_and_its_container() -> None:
    """
    The shelter inside a pair is revoked by the
    dissolution of the pair, read on the mark and
    the container — not by a later possessive, and
    not by a later balanced pair.

    A loose mark followed anywhere inside the pair
    by another word-final ’ kept the shelter, so a
    genuinely dissolved container read as holding
    its mark whenever a second possessive or
    elision followed it (admins’, l’autre). The
    exemption stands only on the tail of the one
    quotation the pair also reads: the loose mark
    is the mark immediately after the judged one
    and a closing mark, the word-final ’ after it
    is the pair's own last mark, and the pair's
    closing end is that loose mark's own backwards
    pair — the ” users’ ” admins’ “ the settled
    guard stands on. And a mark glued to a closing
    end loses the shelter only when that end is
    completed by the closer the text's own forwards
    pairing gives that very end: a later closer the
    pairing gives to another opening (the » of
    «autre») is that pair's own and completes
    nothing here.
    """
    # (A) forwards: the second possessive does not
    # save the shelter of a dissolved container.
    assert filtercurlyapostrophes("« users’ «file» « admins’ »") == (
        "« users «file» « admins’ »"
    )
    # (A) backwards: the same, on a backwards
    # container — the first mark dissolves, the
    # second stands on its own reading.
    assert filtercurlyapostrophes("» users’ » «admins’» «") == ("» users » «admins’» «")
    # (A) one step further: a whole pair standing
    # after the dissolved container changes nothing.
    assert filtercurlyapostrophes("« users’ «file» « admins’ » « autre’ »") == (
        "« users «file» « admins’ » « autre’ »"
    )
    # The settled guard the exemption was derived
    # from: the tail of the one quotation, kept.
    assert filtercurlyapostrophes("” users’ ” admins’ “") == "” users’ ” admins’ “"
    # (B') a later balanced pair does not revoke
    # the shelter, in either family.
    assert filtercurlyapostrophes("» users’ « et «autre»") == "» users’ « et «autre»"
    assert filtercurlyapostrophes("” users’ “ et “autre”") == "” users’ “ et “autre”"
    # (B') one step further: two balanced pairs
    # standing later revoke nothing either.
    assert filtercurlyapostrophes("» users’ « et «a» «autre»") == (
        "» users’ « et «a» «autre»"
    )
    # The origin shape: the closing end's own mate
    # stands later, and the shelter is revoked.
    assert filtercurlyapostrophes("» users’ «file» » «") == "» users «file» » «"


def test_scope_guard_reads_a_stray_opener_on_the_scope_ledger() -> None:
    """
    The scope guard's verdict on the fa shapes of
    the backwards-pair crossings.

    A stray forwards opener followed by backwards
    pairs is no container: the pairs written
    backwards spend nothing of the forwards
    direction, and the opener's liveness is read
    off the marks no backwards pair speaks for.
    The shapes are pinned at the checker, on the
    text whose density puts the decision on the
    witness path. The density is a neutral
    symmetric prefix — balanced pairs of one
    family, crossing nothing: the crossed prefix
    this test once used (‘ « ’ » repeated) wrote
    crossed pairs into the very ledgers the shapes
    are read off, and the two shapes below passed
    or failed on that contamination, not on their
    own pairings — the first masked the chained
    backwards theft outright, and the second
    passed on a cancellation between the two
    sides' identical contamination.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert passes(
        checker.singlequoting,
        pad_s + "'q' « et x »a« »b« x ‘c’",
        pad_t + "«q» « et x’ »a« »b« x’ ‘c’",
    )
    assert passes(
        checker.singlequoting,
        pad_s + "'q' « et x’ »foo« ‘a’ et y ‘b’",
        pad_t + "«q» « et x’ »foo« ‘a’ et y’ ‘b’",
    )


def test_tight_tail_exemption_asks_the_closings_own_mate() -> None:
    """
    The tight-tail shelter stands only when the
    closing end is not itself paired forwards.

    The exemption that shelters the second
    possessive of ” users’ ” admins’ “ read the
    tail's shape alone, so a closing end the
    forwards pairing itself completes — the ”
    whose own forwards mate stands later in the
    same text — still sheltered the mark before
    it, on the exact reading as much as on the
    witness's. Judged with the closing end's own
    forwards mate asked, both possessives fall,
    in the curly family and in the guillemet one,
    and the witness's padded text decides as the
    naked text does.
    """
    pad_t = "«a» " * 101
    assert filtercurlyapostrophes("«q» ” users’ ” admins’ “ ”") == (
        "«q» ” users ” admins “ ”"
    )
    assert filtercurlyapostrophes(pad_t + "«q» ” users’ ” admins’ “ ”") == (
        pad_t + "«q» ” users ” admins “ ”"
    )
    assert filtercurlyapostrophes("«q» » users’ » admins’ « »") == (
        "«q» » users » admins « »"
    )
    assert filtercurlyapostrophes(pad_t + "«q» » users’ » admins’ « »") == (
        pad_t + "«q» » users » admins « »"
    )


def test_witness_claim_declines_a_dissolved_pair() -> None:
    """
    A witness claim over a pair declines when the
    pair is dissolved, as the exact claim does.

    In ‘ » a’ « b’ » ’ the pair over a’ is
    dissolved by the unpaired b’: the exact claim
    reads the dissolution off its own marks and
    declines, and a’ stands. The witness's claim
    carried no dissolution reading of its own, so
    on the dense text it claimed a’ through the
    very pair the exact path declines, and a’
    fell only there. With the decline read off
    the decision reading's own marks, the padded
    text decides as the naked text does.
    """
    pad_t = "«a» " * 101
    assert filtercurlyapostrophes("‘ » a’ « b’ » ’") == "‘ » a’ « b’ » ’"
    assert filtercurlyapostrophes(pad_t + "‘ » a’ « b’ » ’") == (
        pad_t + "‘ » a’ « b’ » ’"
    )


def test_witness_shelters_the_backwards_admins_like_the_readings() -> None:
    """
    The witness completes the backwards pair the
    readings complete, and shelters its mark.

    In » users’ » «admins’» « the readings pair
    the second » forwards with the final « and
    shelter admins’ inside the forwards pair the
    two complete between them. The witness's
    greedy scan answered the arriving « with the
    standing » at once, pairing the two backwards
    and leaving admins’ loose, and on the dense
    text admins’ fell. With the arriving mark
    completing a backwards frame of another
    family only when the backwards evidence
    closes it there, the padded text decides as
    the naked text does.
    """
    pad_t = "«a» " * 101
    assert filtercurlyapostrophes("» users’ » «admins’» «") == ("» users » «admins’» «")
    assert filtercurlyapostrophes(pad_t + "» users’ » «admins’» «") == (
        pad_t + "» users » «admins’» «"
    )


def test_backwards_leg_of_the_witness_reads_the_buried_marks_later_mark() -> None:
    """
    A backwards answer stands only when the
    buried family's own mark stands later.

    In « users’ » « the first « is buried under
    users’: read as answering backwards at the »,
    the pair it would close has no closing mark
    of its own later — the last « opens forwards
    and is spent by nothing — and the witness
    spent users’ on that answer. The readings
    pair the first « forwards with the », and
    users’ stands. The same answer, chained, is
    what took the x’ of « et x’ »a« »b« x’ ‘c’
    and of « et x’ »foo« ‘a’ et y’ ‘b’: with the
    later mark asked of the buried family, the
    padded texts decide as the naked texts do.
    """
    pad_t = "«a» " * 101
    assert filtercurlyapostrophes("« users’ » «") == "« users’ » «"
    assert filtercurlyapostrophes(pad_t + "« users’ » «") == (pad_t + "« users’ » «")
    assert filtercurlyapostrophes("« et x’ »a« »b« x’ ‘c’") == ("« et x »a« »b« x ‘c’")
    assert filtercurlyapostrophes(pad_t + "« et x’ »a« »b« x’ ‘c’") == (
        pad_t + "« et x »a« »b« x ‘c’"
    )
    assert filtercurlyapostrophes("« et x’ »foo« ‘a’ et y’ ‘b’") == (
        "« et x’ »foo« ‘a’ et y ‘b’"
    )
    assert filtercurlyapostrophes(pad_t + "« et x’ »foo« ‘a’ et y’ ‘b’") == (
        pad_t + "« et x’ »foo« ‘a’ et y ‘b’"
    )


def test_frame_answers_are_read_after_the_dirty_claims_are_flushed() -> None:
    """
    A frame's recorded answer is read only once
    the claims written since it was taken have
    been flushed into it.

    The padded shape below carries a head whose
    frame answer was taken while a later claim
    against the frame stood unflushed: read
    stale, the answer acquitted the head's own
    mark, and the padded text kept a mark the
    naked text deletes. The readers of a frame
    answer — the head's own acquittal, the
    rescued answer of a popped frame, and the
    derivation's commit — flush first, and the
    padded text decides as the naked text does.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert passes(
        checker.singlequoting,
        pad_s + "“ !’ ‘a x’ h1 ‘b « t ‘c » h2 ‘d ”",
        pad_t + "“ !’ ‘a x’ h1’ ‘b « t’ ‘c » h2’ ‘d ”",
    )


def test_lenient_reading_answers_on_crossed_ascii_frames() -> None:
    """
    The lenient reading answers on a text whose
    live " frames cross, as every caller of it
    requires.

    The lenient witness is the fallback every
    caller reads when the strict one aborts —
    the pair template behind doublequoting, the
    rereading that decides the curly marks, the
    density question, the loose double-quote
    count — and each of them reads its answer on
    the terms that the reading exists: a reading
    of the text, never nothing. A retirement
    that refused a standing " frame the rank
    rule reads as alive made the lenient scan
    return nothing on such texts, and every
    caller downstream read the refusal as its
    own answer: the template came back empty,
    the rereading dropped the text's marks
    undecided, the density question answered no
    and the loose count zero. With the
    retirement unconditional again, the lenient
    reading of ‘ " “ " bon’ " ” " ’ exists, the
    callers read their own answers off it, and
    the padded pair whose rereading the refusal
    killed decides as its naked pair does.
    """
    assert (
        standard._witness_reading('‘ " “ " bon’ " ” " ’', lenient=True, rereading=True)
        is not None
    )
    assert standard._pair_template('« " a» "') is not None
    assert standard._degradable(" ".join(f"«w{i}»" for i in range(15)) + ' « " a» "')
    assert standard._loose_dq_witness('« " a» " " "') == 2
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert passes(
        checker.singlequoting,
        pad_s + "\"p\" 'x' « ‘ b» ’ users 'file'",
        pad_t + '«p» «x» « " a» " users’ ‘file’',
    )


def test_tight_tail_mate_question_asks_only_an_opening_end() -> None:
    """
    The tight tail's mate question is asked only
    of an end that can open a pair.

    The exemption asks the closing end's own
    forwards mate — a question only an opening
    mark can answer, as the guard on the
    exemption's other clause reads it. Asked of
    a closing mark itself — the » that ends a
    plain forwards pair, the ” that ends another
    — the question raised instead of answering,
    and the check crashed on texts of a dozen
    characters. With the question guarded as its
    sibling clause guards it, the pairs decide
    as the readings decide them.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="en"))
    assert passes(checker.singlequoting, "« x » a’ » b’ »", "« x » a » b »")
    assert passes(checker.singlequoting, "“ ” a’ ” b’ ”", "“ ” a ” b ”")
    assert passes(checker.singlequoting, "« a’ » b’ »", "« a » b »")


def test_ascii_pair_answers_across_a_foreign_opener() -> None:
    """
    An ASCII pair answers across a foreign opener
    standing inside it, in the order its marks
    stand.

    In ‘ " “ " bon’ " ” " ’ the " marks pair off
    in text order around the “ the reading leaves
    standing, and bon’ is claimed over the pair
    that completes after it; in
    «q» " ‘ " bon’ "autre" ’ the second " answers
    the first across the ‘, that pair and the
    "autre" pair complete, and bon’ stands
    outside every pair the claim could read. The
    witness's stack stacked a second " frame over
    the foreign opener instead, and the pair that
    frame closed at the next " sheltered bon’ in
    both shapes. With the buried frame answered
    across the openers between, the padded texts
    decide as the naked texts do.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert passes(
        checker.singlequoting,
        '‘ " “ " bon " ” " ’',
        '‘ " “ " bon’ " ” " ’',
    )
    assert passes(
        checker.singlequoting,
        pad_s + '‘ " “ " bon " ” " ’',
        pad_t + '‘ " “ " bon’ " ” " ’',
    )
    assert passes(
        checker.singlequoting,
        '\'q\' " ‘ " bon "autre" ’',
        '«q» " ‘ " bon’ "autre" ’',
    )
    assert passes(
        checker.singlequoting,
        pad_s + '\'q\' " ‘ " bon "autre" ’',
        pad_t + '«q» " ‘ " bon’ "autre" ’',
    )


def test_witness_claim_sees_the_closer_of_the_enclosing_pair() -> None:
    """
    A claim reads the closer of the pair that
    encloses the mark, not only the pair the
    mark itself closes.

    In ‘ ‘ ‘ a’ ” a’ » « ’ the witness pairs the
    stacked ‘ frames greedily and the second a’
    closes the middle one, so the ’ that closes
    the outer pair stands spent as that pair's
    own closer, outside the candidates the claim
    walks — and the claim never saw it. The
    readings hold a pairing of the same frames
    in which the second a’ stands loose inside
    the outer pair, before the one pair nested
    in it, and the claim the outer pair makes on
    it removes it. With the claim reading the
    enclosing pair's closer on the same terms,
    the padded text decides as the naked text
    does.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert passes(
        checker.singlequoting,
        pad_s + "'x' ‘ ‘ ‘ a’ ” a » « ’",
        pad_t + "«x» ‘ ‘ ‘ a’ ” a’ » « ’",
    )


def test_enclosing_claim_requires_a_curly_container() -> None:
    """
    A claim read off the pair that encloses a
    mark is made only over a container of the
    mark's own family.

    The enclosing claim exists for the stacked
    ‘ frames a reading can pair two ways: the
    mark the witness spends on the inner pair
    may be the enclosing pair's closer instead,
    because both ends are ‘ and either pairing
    is a reading of the same marks. No reading
    swaps a ‘ with a foreign opener — a «, a “,
    a " cannot take the ‘ pair's place — so over
    a foreign container the nested ‘word’ stands
    as the witness paired it, and its closer is
    no claim's to take. In « ‘a’ «file» » and
    “ ‘a’ “file” ” the witness deleted that
    closer on the enclosing claim's word, and
    the padded texts failed against their naked
    pairs. With the container required to be a
    ‘ pair, the nested quotation decides in
    every container as the readings decide it.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert passes(
        checker.singlequoting,
        pad_s + "« 'a' «file» »",
        pad_t + "« ‘a’ «file» »",
    )
    assert passes(
        checker.singlequoting,
        pad_s + "“ 'a' “file” ”",
        pad_t + "“ ‘a’ “file” ”",
    )
    assert passes(
        checker.singlequoting,
        pad_s + "« 'a' “file” »",
        pad_t + "« ‘a’ “file” »",
    )
    assert passes(
        checker.singlequoting,
        pad_s + "“ 'a' «file» ”",
        pad_t + "“ ‘a’ «file» ”",
    )
    assert passes(
        checker.singlequoting,
        pad_s + "\" 'a' «file» \"",
        pad_t + '" ‘a’ «file» "',
    )


def test_loose_double_quote_witness_reads_a_nested_ascii_pair() -> None:
    """
    The loose double-quote count reads a valid
    nested ASCII pair as no loose mark at all.

    In " « "a" » " the second " opens a pair
    inside the « pair and the third closes it,
    the » closes the «, and the last " closes
    the first: no " stands loose. A retirement
    that answered the second " with the first
    across the « — retiring the « frame as if
    the " stood buried — left the last two "
    standing, the count read two loose marks on
    a text that has none, and short unpadded
    pairs decided by that count failed and
    passed against their own marks. With the
    retirement gated on the arriving mark
    having no pair of its own inside the frame
    over the buried one, the count reads the
    nested pair as the readings read it.
    """
    assert standard._loose_dq_witness('" « "a" » "') == 0
    assert standard._loose_dq_witness('" “ "a" ” "') == 0


def test_ascii_pair_nested_in_a_foreign_pair_keeps_its_content() -> None:
    """
    An ASCII pair nested inside a foreign pair
    shelters the possessive standing inside it.

    In " « "users’ old" » " the inner " pair
    completes inside the « pair, and users’
    stands inside that pair, sheltered as the
    exact readings shelter it. Retiring the «
    frame when the second " arrived — answering
    the buried first " across it — ejected the
    possessive outside every " pair, and the
    witness deleted a mark the readings keep.
    With the retirement gated as the loose count
    reads it, the padded texts decide as their
    naked texts do, in a « container and a “
    container alike.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert passes(
        checker.singlequoting,
        pad_s + '\'x\' " « "users’ old" » "',
        pad_t + '«x» " « "users’ old" » "',
    )
    assert passes(
        checker.singlequoting,
        pad_s + '\'x\' " “ "users’ old" ” "',
        pad_t + '«x» " “ "users’ old" ” "',
    )


def test_ascii_pair_answers_across_a_backwards_frame() -> None:
    """
    An ASCII pair answers across a backwards
    frame standing over a foreign opener inside
    it, the two retirements composing.

    In " « ’ " users’ "autre" » a ’ stands
    backwards over the « — the stack the two
    retirement blocks each read half of: the
    run block looks below the ’ for a " frame
    and finds the «'s awaited mark instead, and
    the foreign-opener block looks at the top
    frame and finds a ’, no opening mark. Left
    uncomposed, the arriving " stacked a second
    " frame over both, and the possessive the
    completed pair leaves loose was sheltered
    by the pair that frame closed later. With
    the blocks composing — the run over the
    backwards frames read as the run the first
    block already retires, and the opener below
    it retired as the second block retires it —
    the buried " answers, the "autre" pair
    completes after it, and the padded text
    decides as the naked text does.
    """
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert passes(
        checker.singlequoting,
        pad_s + '\'x\' " « ’ " users "autre" »',
        pad_t + '«x» " « ’ " users’ "autre" »',
    )


def test_buried_retirement_spares_a_possessive_inside_a_nested_ascii_pair() -> None:
    """
    A possessive sheltered inside a nested ASCII
    pair is no unclosed ‘ pair's closer, however
    the frames stand around it.

    In " ‘ « " users’ old " » ’ " a ‘ pair stands
    open over a « pair, and inside the « pair an
    ASCII pair holds users’ as its content: the
    ‘ pair's own closer is the ’ that follows the
    ASCII pair, and the " marks between the
    arriving one and that closer pair among
    themselves. A retirement that read the first
    ’ after the arriving " as the ‘ pair's closer
    — because a ‘ frame stood on the stack and
    that ’ precedes the next " — retired the «
    and the ‘ across it, paired the outer " with
    the inner pair's opener, and ejected the
    possessive outside every pair: the loose
    count read two loose marks on a text whose
    pairs all complete, and the conversion
    deleted the possessive at the witness's
    scale. The same reading decides " ‘ " users’
    old " ’ ", where the ‘ stands directly over
    the buried ". With the retirement asked
    whether the ’ it would spend is sheltered in
    the pair the arriving " opens — a matching "
    and a ’ following it, the " count of the span
    even — both texts decide as the readings
    decide them, in a « container and a “
    container alike.
    """
    assert standard._loose_dq_witness('" ‘ « " users’ old " » ’ "') == 0
    assert standard._loose_dq_witness('" ‘ “ " users’ old " ” ’ "') == 0
    prefix = "«a» " * 101
    for text in (
        '" ‘ « " users’ old " » ’ "',
        '" ‘ “ " users’ old " ” ’ "',
        '" ‘ " users’ old " ’ "',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert fails(
        checker.singlequoting,
        pad_s + '\'x\' " ‘ "users old" ’ "',
        pad_t + '«x» " ‘ "users’ old" ’ "',
    )


def test_buried_retirement_spares_a_loose_quote_inside_a_closed_pair() -> None:
    """
    A lone loose " inside a pair that closes is
    no buried frame's answer, when a later "
    answers the buried frame in its turn.

    In " « 5" users’ old » " the exact readings
    pair the outer " with the " that follows the
    », complete the « pair around the loose 5",
    and shelter users’ inside both. A retirement
    that counted the " marks standing to the » —
    one, an odd count — and spent the arriving
    mark on the buried frame retired the «,
    paired the buried " with the loose one, and
    left the possessive outside every pair for
    the witness to delete. The buried frame is
    stranded only when the " marks after the
    innermost frame's closer are even in number
    — none, or a balanced run that pairs among
    itself: the mixed stack of
    " « ’ " users’ "autre" », whose span holds
    an odd count and no later ", still answers
    across the « as it did. With the later
    marks' parity read before the retirement is
    allowed, the loose mark stands loose, the
    pairs complete, and the padded text decides
    as its naked text does.
    """
    prefix = "«a» " * 101
    text = '" « 5" users’ old » "'
    assert filtercurlyapostrophes(text) == text
    assert filtercurlyapostrophes(prefix + text) == prefix + text
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert fails(
        checker.singlequoting,
        pad_s + '\'x\' " « 5" users old » "',
        pad_t + '«x» " « 5" users’ old » "',
    )


def test_buried_retirement_spares_possessives_in_two_nested_ascii_pairs() -> None:
    """
    A ‘ pair's closer is the first ’ at an even
    " offset, not the first ’ after the first
    nested pair.

    In " ‘ « " users’ old " and " admins’ old " » ’ "
    two ASCII pairs stand nested inside a ‘ pair
    inside a « pair, each holding a possessive.
    The first ’ after the first pair's closer is
    admins’, sheltered inside the second pair at
    an odd offset; the ‘ pair's own closer is
    the ’ after both pairs, at an even offset. A
    retirement that read only the first ’ after
    the closer spent it as the ‘ pair's closer,
    retired the « and the ‘, paired the outer "
    with the first inner pair's opener, and
    ejected both possessives: the loose count
    read two, and the padded and naked texts
    alike passed a target whose two possessives
    the readings preserve. With the shelter read
    off the parity of every ’ after the closer —
    any ’ at an even offset is one the ‘ pair
    can close at, so the ’ between stands as the
    nested pair's content — both possessives
    stand, in a « container and a “ container
    alike, and the texts fail as their marks
    differ.
    """
    assert (
        standard._loose_dq_witness('" ‘ « " users’ old " and " admins’ old " » ’ "')
        == 0
    )
    assert (
        standard._loose_dq_witness('" ‘ “ " users’ old " and " admins’ old " ” ’ "')
        == 0
    )
    text = '" ‘ " users’ old " and " admins’ old " ’ "'
    assert filtercurlyapostrophes(text) == text
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert fails(
        checker.singlequoting,
        '\'x\' " ‘ « " users old " and " admins old " » ’ "',
        '«x» " ‘ « " users’ old " and " admins’ old " » ’ "',
    )
    assert fails(
        checker.singlequoting,
        '\'x\' " ‘ " users old " and " admins old " ’ "',
        '«x» " ‘ " users’ old " and " admins’ old " ’ "',
    )


def test_buried_retirement_answers_before_a_balanced_trailing_pair() -> None:
    """
    A balanced pair after the closer is no
    answer for the buried frame.

    In " « ’ " users’ "autre" » "extra" the
    buried " answers across the « as it does in
    the mixed stack without the trailing pair:
    the two " of "extra" pair with each other
    and hold no mark to spare for the buried
    frame. A retirement vetoed by the mere
    standing of any " after the closer read the
    trailing pair as that answer, left the
    buried frame to stack a second " frame over
    the «, and sheltered users’ in the pair that
    frame closed — the loose count read two and
    the text failed against its own marks. With
    the veto read off the parity of the marks
    after the closer — an even count pairs among
    itself, an odd count holds the answer — the
    buried frame answers, users’ is spent as the
    readings spend it, and the texts pass, with
    one trailing pair and with two.
    """
    assert standard._loose_dq_witness('" « ’ " users’ "autre" » "extra"') == 0
    assert standard._loose_dq_witness('" « ’ " users’ "autre" » "x" "y"') == 0
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert passes(
        checker.singlequoting,
        '\'x\' " « ’ " users "autre" » "extra"',
        '«x» " « ’ " users’ "autre" » "extra"',
    )
    assert passes(
        checker.singlequoting,
        '\'x\' " « ’ " users "autre" » "x" "y"',
        '«x» " « ’ " users’ "autre" » "x" "y"',
    )


def test_buried_retirement_is_not_read_off_a_tie() -> None:
    """
    A span holding the arriving mark alone ties,
    and a tie shelters.

    In " « 5" users’ old »" — the loose-quote
    shape with no " after the » — the span from
    the arriving " to the « pair's closer holds
    that mark alone, and no ’ frame stands over
    the «. Pairing the « pair completes one
    pair; pairing the two " completes one pair;
    the readings tie, and the reading that pairs
    the « holds users’ inside it, so the exact
    filter keeps it: a ’ is removed only when
    no maximal reading holds it inside a pair.
    A retirement read off the odd span alone
    spent the arriving mark on the buried frame,
    left users’ outside every pair, and the
    witness deleted it — the padded text passed
    a pair its naked text fails. With the tie
    read before the retirement is allowed, the
    loose mark stands loose inside the pair that
    completes around it, and the padded text
    decides as its naked text does.
    """
    prefix = "«a» " * 101
    text = '" « 5" users’ old »'
    assert filtercurlyapostrophes(text) == text
    assert filtercurlyapostrophes(prefix + text) == prefix + text
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert fails(
        checker.singlequoting,
        pad_s + "'x' \" « 5\" users old »",
        pad_t + '«x» " « 5" users’ old »',
    )


def test_buried_retirement_ignores_negative_span_closer() -> None:
    prefix = "«a» " * 101
    text = '" ‘ " users’ old " and " admins’ old " ’ "'
    assert filtercurlyapostrophes(text) == text
    assert filtercurlyapostrophes(prefix + text) == prefix + text

    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    assert fails(
        checker.singlequoting,
        '\'x\' " ‘ " users’ old " and " admins old " ’ "',
        '«x» " ‘ " users’ old " and " admins’ old " ’ "',
    )
    assert fails(
        checker.singlequoting,
        pad_s + '\'x\' " ‘ " users’ old " and " admins old " ’ "',
        pad_t + '«x» " ‘ " users’ old " and " admins’ old " ’ "',
    )


def test_buried_retirement_tie_guard_holds_over_stray_apostrophes() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '" « ’ " users’ »',
        '" “ ’ " users’ ”',
        '" « ’ " users’ » "extra"',
        '" « ’ ’ " users’ »',
        '" « “ ’ " users’ ” »',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text

        source_body = text.replace("users’", "users")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_separates_unclaimed_tail_from_claimed_pair() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '" « "a" " users’ »',
        '" « "a" " users’ » "extra"',
        '" « "a" " users’ old »',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text

        source_body = text.replace("users’", "users")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )
    for text in (
        '" « ’ " users’ "autre" »',
        '" « ’ " users’ "autre" » "extra"',
        '" « ’ " users’ "autre" » "x" "y"',
    ):
        stripped = text.replace("users’", "users")
        assert filtercurlyapostrophes(prefix + text) == prefix + stripped
        assert standard._loose_dq_witness(text) == 0
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_spares_unclosed_single_quote_multi_possessive() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '" ‘ " users’ old " and " admins’ old "',
        '" ‘ « " users’ old " and " admins’ old " »',
        '" ‘ " users’ old " and " admins’ old " "',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text

        source_body = text.replace("users’", "users").replace("admins’", "admins")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )

    tight = '" ‘ " users’ " " admins’ "'
    tight_src = tight.replace("users’", "users").replace("admins’", "admins")
    assert fails(checker.singlequoting, f"'x' {tight_src} ", f"«x» {tight} ")
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {tight_src} ",
        f" {pad_t} «x» {tight} ",
    )


def test_buried_retirement_spares_unclosed_single_quote_over_closed_foreign_opener() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '" ‘ « " users’ old " »',
        '" ‘ “ " users’ old " ”',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text

        source_body = text.replace("users’", "users")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_pb1_separates_claimed_pair_from_free_text() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101

    # PB1 over-retirement: free text separates possessive from the completed pair.
    for text in (
        '" « " users’ old "a" »',
        '" « ’ " users’ old "autre" »',
        '" “ " users’ old "autre" ”',
        '" « "a" " users’ old "b" »',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text

        source_body = text.replace("users’", "users")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )

    # PB1 under-retirement: direct possessive before completed pair in an even span >= 4.
    for text in (
        '" « " users’ " "a" »',
        '" « ’ " users’ " "a" »',
    ):
        stripped = text.replace("users’", "users")
        assert filtercurlyapostrophes(text) == stripped
        assert filtercurlyapostrophes(prefix + text) == prefix + stripped

        assert passes(checker.singlequoting, f"'x' {stripped} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_pb2_leg_a_parity_spares_multi_possessive_and_retires_even() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101

    # PB2 over-retirement: tight multi-possessive shape must not over-retire admins’.
    tight_closed = '" ‘ " users’ " " admins’ " " ’'
    assert "admins’" in filtercurlyapostrophes(tight_closed)
    assert "admins’" in filtercurlyapostrophes(prefix + tight_closed)
    tight_closed_src = tight_closed.replace("users’", "users").replace(
        "admins’", "admins"
    )
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {tight_closed_src} ",
        f" {pad_t} «x» {tight_closed} ",
    )

    # PB2 over-retirement: non-edge word-final ’ after the nested pair must not be stripped.
    trailing_wf = '" ‘ " bon’ "a" users’ old'
    assert "users’" in filtercurlyapostrophes(trailing_wf)
    assert "users’" in filtercurlyapostrophes(prefix + trailing_wf)
    trailing_wf_src = trailing_wf.replace("bon’", "bon").replace("users’", "users")
    assert fails(
        checker.singlequoting, f"'x' {trailing_wf_src} ", f"«x» {trailing_wf} "
    )
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {trailing_wf_src} ",
        f" {pad_t} «x» {trailing_wf} ",
    )

    # PB2 under-retirement: even-remaining Leg A shapes with a direct possessive.
    for text in (
        '" ‘ " bon’ " "a" ’',
        '«q» " ‘ " bon’ " "autre" ’',
    ):
        stripped = text.replace("bon’", "bon")
        assert filtercurlyapostrophes(text) == stripped
        assert filtercurlyapostrophes(prefix + text) == prefix + stripped

        assert passes(checker.singlequoting, f"'x' {stripped} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_f6_trailing_double_quote_in_both_legs() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101

    # Leg B trailing ": claimed possessive still retires; free-text sibling still spares.
    claimed_b = '" « ’ " users’ "autre" » "'
    stripped_b = claimed_b.replace("users’", "users")
    assert filtercurlyapostrophes(claimed_b) == stripped_b
    assert filtercurlyapostrophes(prefix + claimed_b) == prefix + stripped_b
    assert passes(checker.singlequoting, f"'x' {stripped_b} ", f"«x» {claimed_b} ")
    assert passes(
        checker.singlequoting,
        f" {pad_s} 'x' {stripped_b} ",
        f" {pad_t} «x» {claimed_b} ",
    )

    free_b = '" « ’ " users’ old "autre" » "'
    free_b_src = free_b.replace("users’", "users")
    assert filtercurlyapostrophes(free_b) == free_b
    assert filtercurlyapostrophes(prefix + free_b) == prefix + free_b
    assert fails(checker.singlequoting, f"'x' {free_b_src} ", f"«x» {free_b} ")
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {free_b_src} ",
        f" {pad_t} «x» {free_b} ",
    )

    # Leg A trailing ": claimed possessive before completed pair retires;
    # no completed pair before closer still spares.
    for text in (
        '«q» " ‘ " bon’ "autre" ’ "',
        '" ‘ " bon’ "a" ’ "',
    ):
        stripped = text.replace("bon’", "bon")
        assert filtercurlyapostrophes(text) == stripped
        assert filtercurlyapostrophes(prefix + text) == prefix + stripped
        assert passes(checker.singlequoting, f"'x' {stripped} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped} ",
            f" {pad_t} «x» {text} ",
        )

    no_pair_a = '" ‘ " users’ " ’ "'
    no_pair_a_src = no_pair_a.replace("users’", "users")
    assert filtercurlyapostrophes(no_pair_a) == no_pair_a
    assert filtercurlyapostrophes(prefix + no_pair_a) == prefix + no_pair_a
    assert fails(checker.singlequoting, f"'x' {no_pair_a_src} ", f"«x» {no_pair_a} ")
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {no_pair_a_src} ",
        f" {pad_t} «x» {no_pair_a} ",
    )


def test_buried_retirement_r1_gap_one_retires_when_span_is_possessive_free() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101

    for text in (
        '" « ’ " a » " users’ "',
        '" « ’ " a » " users’ " "',
        '" « " a » " users’ "',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text

        source_body = text.replace("users’", "users")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_r2_leg_a_ignores_total_remaining_parity_on_trailing_quote() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101

    for text in (
        '" ‘ " bon’ "a" "b" ’ "',
        '«q» " ‘ " bon’ "autre" ’ "',
    ):
        stripped = text.replace("bon’", "bon")
        assert filtercurlyapostrophes(text) == stripped
        assert filtercurlyapostrophes(prefix + text) == prefix + stripped

        assert passes(checker.singlequoting, f"'x' {stripped} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_r3_leg_a_allows_non_direct_first_under_outer_single_quote() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101

    text = '‘ " ‘ " bon’ old "a" admins’ "b" ’'
    expected = '‘ " ‘ " bon’ old "a" admins "b" ’'
    assert filtercurlyapostrophes(text) == expected
    assert filtercurlyapostrophes(prefix + text) == prefix + expected
    assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
    assert passes(
        checker.singlequoting,
        f" {pad_s} 'x' {expected} ",
        f" {pad_t} «x» {text} ",
    )

    sheltered = '‘ " ‘ " bon’ old " " admins’ old " ’'
    sheltered_src = sheltered.replace("bon’", "bon").replace("admins’", "admins")
    assert filtercurlyapostrophes(sheltered) == sheltered
    assert filtercurlyapostrophes(prefix + sheltered) == prefix + sheltered
    assert fails(checker.singlequoting, f"'x' {sheltered_src} ", f"«x» {sheltered} ")
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {sheltered_src} ",
        f" {pad_t} «x» {sheltered} ",
    )


def test_buried_retirement_n2_leg_b_single_quote_opener_excludes_own_closer() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '" ‘ " a ’ " users’ "',
        '" ‘ " a ’ " users’ " "',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text

        source_body = text.replace("users’", "users")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )
    # Tailless stray-’ sibling stays FAIL/FAIL (stray-’ shelter untouched).
    tailless = '" « " users’ "a" ’ »'
    tailless_src = tailless.replace("users’", "users")
    assert filtercurlyapostrophes(tailless) == tailless
    assert filtercurlyapostrophes(prefix + tailless) == prefix + tailless
    assert fails(checker.singlequoting, f"'x' {tailless_src} ", f"«x» {tailless} ")
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {tailless_src} ",
        f" {pad_t} «x» {tailless} ",
    )


def test_buried_retirement_n1_span_four_retires_when_trailing_is_zero() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    text = '" « " users’ " "a" » admins’ old'
    expected = '" « " users " "a" » admins old'
    assert filtercurlyapostrophes(text) == expected
    assert filtercurlyapostrophes(prefix + text) == prefix + expected
    assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
    assert passes(
        checker.singlequoting,
        f" {pad_s} 'x' {expected} ",
        f" {pad_t} «x» {text} ",
    )


def test_buried_retirement_n5_span_two_with_direct_possessive_and_trailing_quotes() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    text = '" « " users’ " » " "'
    expected = text.replace("users’", "users")
    assert filtercurlyapostrophes(text) == expected
    assert filtercurlyapostrophes(prefix + text) == prefix + expected
    assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
    assert passes(
        checker.singlequoting,
        f" {pad_s} 'x' {expected} ",
        f" {pad_t} «x» {text} ",
    )
    # Trailing == 3 also matches at filter level (6 ASCII " hits the G4
    # degraded-vs-exact boundary in singlequoting, so assert filter only).
    odd_trail = '" « " users’ " » " " "'
    odd_expected = odd_trail.replace("users’", "users")
    assert filtercurlyapostrophes(odd_trail) == odd_expected
    assert filtercurlyapostrophes(prefix + odd_trail) == prefix + odd_expected


def test_buried_retirement_g1_span_one_trailing_zero_reverse_pairs_with_opener() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '" « ’ " » users’ old «',
        '" “ ’ " ” users’ old “',
        '" « " » users’ old «',
        '" « ’ " a » users’ old «',
        '" “ " a ” users’ old “',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text

        source_body = text.replace("users’", "users")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_g2_leg_a_outer_single_quote_over_non_single_opener() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '‘ " “ " users’ old ‘ "a" ’ ‘',
        '‘ " « " users’ old ‘ "a" ’',
        '‘ " “ " users’ old ‘ "a" ’',
        '‘ " « “ " users’ old ‘ "a" ’',
        '‘ " ‘ " users’ old ‘ "a" ’',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text

        source_body = text.replace("users’", "users")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_g3_orphaned_closer_over_buried_preserves_claim() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '‘ " “ " bon’ " ” " ’ "',
        '‘ " « " bon’ " » " ’ "',
        '‘ " « “ " bon’ " ” » " ’ "',
    ):
        expected = text.replace("bon’", "bon")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_n3_trailing_punctuation_keeps_bon_stripped() -> None:
    prefix = "«a» " * 101
    text = '" ‘ " bon’ "a" ’ users’.'
    # Naked strips bon’; padded must also strip bon’ rather than swapping
    # which possessive is stripped. (Trailing users’. after closer ’ is
    # outside every greedy pair; only the bon’ retirement is in scope here.)
    naked = filtercurlyapostrophes(text)
    padded = filtercurlyapostrophes(prefix + text)[len(prefix) :]
    assert "bon’" not in naked
    assert "bon’" not in padded


def test_buried_retirement_f1_span_two_trailing_pair_with_inner_mark() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Clean N5 shape (including ‘...’ standalone closer re-seating) stays
    # stripped and PASS/PASS.
    for clean in (
        '" « " users’ " » " "',
        '" ‘ " users’ " ’ " "',
        '" ‘ " users’ " ’ " " ‘admins’ old’',
    ):
        clean_stripped = clean.replace("users’", "users")
        assert filtercurlyapostrophes(clean) == clean_stripped
        assert filtercurlyapostrophes(prefix + clean) == prefix + clean_stripped
        assert passes(checker.singlequoting, f"'x' {clean_stripped} ", f"«x» {clean} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {clean_stripped} ",
            f" {pad_t} «x» {clean} ",
        )
    # Any quotation mark (or punctuation / pair) inside the trailing " ... "
    # pair prevents claimed retirement; filter and decision stay FAIL/FAIL.
    for text in (
        '" « " users’ " » " « "',
        '" « " users’ " » " » "',
        '" « " users’ " » " “ "',
        '" « " users’ " » " ” "',
        '" « " users’ " » " ‘ "',
        '" « " users’ " » " ’ "',
        '" « " users’ " » " «a» "',
        '" « " users’ " » " . "',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        source_body = text.replace("users’", "users")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_f2_orphan_closer_local_opener_and_sheltered_poss() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Later balanced pair or bare opener after the outer ‘'s closer, and a
    # possessive sheltered inside the outer ‘ ... ’, must not veto orphan
    # retirement.
    for text in (
        '‘ " « " bon’ " » " ’ " «a»',
        '‘ " “ " bon’ " ” " ’ " “a”',
        '‘ " « " bon’ " » " ’ " «',
        '‘ " « " bon’ " » " admins’ old ’ "',
    ):
        expected = text.replace("bon’", "bon")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # An opener of the same family before the outer ‘'s closer — or a bare
    # later opener when no standalone ’ follows pos — still vetoes retirement.
    for blocked in (
        '‘ " « " bon’ " » " «a» ’ "',
        '‘ " « " bon’ " » " « ’ "',
        '‘ " « " bon’ " » " . users’ «',
    ):
        assert filtercurlyapostrophes(blocked) == blocked
        assert filtercurlyapostrophes(prefix + blocked) == prefix + blocked
        source_body = blocked.replace("bon’", "bon")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {blocked} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {blocked} ",
        )


def test_buried_retirement_f3_even_span_distinguishes_sheltered_following_poss() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Following possessive outside every " pair either way, or sheltered in a
    # different-family pair or under odd-trailing dead-closer closure, must not
    # veto even-span retirement.
    for text, expected in (
        (
            '" « " users’ " » " " admins’ old',
            '" « " users " » " " admins old',
        ),
        (
            '" « " users’ " » " " “admins’ old”',
            '" « " users " » " " “admins’ old”',
        ),
        (
            '" « " users’ " » " " admins’ old "',
            '" « " users " » " " admins’ old "',
        ),
    ):
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # 6 ASCII " causes fr punctranslate to convert "a" into guillemets, hitting
    # the G4 pairing-layer exact-vs-degraded boundary naked; assert the filter
    # parity the judge controls and the degraded padded decision.
    g4_text = '" « " users’ " "a" » " admins’ old'
    g4_expected = '" « " users " "a" » " admins old'
    assert filtercurlyapostrophes(g4_text) == g4_expected
    assert filtercurlyapostrophes(prefix + g4_text) == prefix + g4_expected
    assert passes(
        checker.singlequoting,
        f" {pad_s} 'x' {g4_expected} ",
        f" {pad_t} «x» {g4_text} ",
    )


def test_buried_retirement_f8_even_span_after_parity_and_squote_shelter() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Following word-final ’ sheltered at parity first % 2 before the last ",
    # or closing a later ‘, must not veto even-span retirement (O1 +
    # generalizations + O4).
    for text, expected in (
        (
            '" « " users’ " » admins’ " "',
            '" « " users " » admins’ " "',
        ),
        (
            '" “ " users’ " ” admins’ " "',
            '" “ " users " ” admins’ " "',
        ),
        (
            '" ‘ " users’ " ’ admins’ " "',
            '" ‘ " users " ’ admins’ " "',
        ),
        (
            '" « " users’ " » admins’ old " "',
            '" « " users " » admins’ old " "',
        ),
        (
            '" « " users’ " » admins’ bob’ " "',
            '" « " users " » admins’ bob’ " "',
        ),
        (
            '" « " users’ " » admins’ " " " "',
            '" « " users " » admins " " " "',
        ),
        (
            '" ‘ " users’ " ’ " " ‘ admins’ " "',
            '" ‘ " users " ’ " " ‘ admins’ " "',
        ),
    ):
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # Inverse shape: admins’ stands at exposed parity; singlequoting stays
    # FAIL/FAIL against the stripped source.
    inv = '" « " users’ " » " admins’ "'
    inv_src = '" « " users " » " admins "'
    assert filtercurlyapostrophes(inv) == inv
    assert fails(checker.singlequoting, f"'x' {inv_src} ", f"«x» {inv} ")
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {inv_src} ",
        f" {pad_t} «x» {inv} ",
    )


def test_buried_retirement_f9_span_one_shelters_possessive_before_next_opener() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Span == 1 with trailing >= 1 must shelter a possessive standing before
    # the next closed pair across trailing counts 1, 2, 3, curly double quotes,
    # and empty next pair (O2 family).
    for text in (
        '" « " » users’ old « a » "',
        '" « " » users’ old « a » " "',
        '" « " » users’ old « a » " " "',
        '" “ " ” users’ old “ a ” "',
        '" « " » users’ old « » "',
        '" « " » users’ old “ a ” " "',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        source_body = text.replace("users’", "users")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_f10_f2_poss_aft_vetoes_false_pass() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # F2_poss_aft: outer ‘ with a non-trailing possessive after its standalone
    # closer must not false-pass against the source that strips admins’.
    for text in (
        '‘ " « " bon’ " » " ’ admins’ old',
        '‘ " “ " bon’ " ” " ’ admins’ old',
    ):
        expected_naked = text.replace("bon’", "bon")
        assert filtercurlyapostrophes(text) == expected_naked
        source_strip_admins = expected_naked.replace("admins’", "admins")
        assert fails(
            checker.singlequoting, f"'x' {source_strip_admins} ", f"«x» {text} "
        )
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_strip_admins} ",
            f" {pad_t} «x» {text} ",
        )
    # When a later ‘ shelters that trailing possessive, Leg A still retires
    # cleanly with filter parity and PASS/PASS.
    sheltered = '‘ " « " bon’ " » " ’ " ‘ admins’ old'
    sheltered_exp = sheltered.replace("bon’", "bon")
    assert filtercurlyapostrophes(sheltered) == sheltered_exp
    assert filtercurlyapostrophes(prefix + sheltered) == prefix + sheltered_exp
    assert passes(checker.singlequoting, f"'x' {sheltered_exp} ", f"«x» {sheltered} ")
    assert passes(
        checker.singlequoting,
        f" {pad_s} 'x' {sheltered_exp} ",
        f" {pad_t} «x» {sheltered} ",
    )


def test_buried_retirement_f4_span_one_odd_trailing_closed_and_bare_next_opener() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Closed next pair enclosing a possessive (trailing == 1 and trailing == 3),
    # trailing possessive past the last ", and bare next opener sheltering an
    # intervening possessive in reverse.
    for text, expected, strip_word in (
        (
            '" « " » « " users’ old »',
            '" « " » « " users’ old »',
            "users’",
        ),
        (
            '" “ " ” “ " users’ old ”',
            '" “ " ” “ " users’ old ”',
            "users’",
        ),
        (
            '" « " » « " users’ »',
            '" « " » « " users’ »',
            "users’",
        ),
        (
            '" « " » « " users’ old » " "',
            '" « " » « " users’ old » " "',
            "users’",
        ),
        (
            '" « " » « users’ old " admins’ old',
            '" « " » « users’ old " admins old',
            "users’",
        ),
        (
            '" « " » " bon’ « “a”',
            '" « " » " bon’ « “a”',
            "bon’",
        ),
    ):
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        source_body = expected.replace(strip_word, strip_word[:-1])
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_f5_leg_a_outer_squote_runs_prior_direct_discipline() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '‘ " « users’ " bon’ "a" ’',
        '‘ " “ users’ " bon’ "a" ’',
    ):
        expected = text.replace("users’", "users")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert fails(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_f6_orphan_closer_requires_outer_squote_context() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '" « " bon’ " » " ’ "',
        '" » " bon’ " ’ "',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        source_body = text.replace("bon’", "bon")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_f7_leg_a_vetoes_unmatched_closer_in_nested_pair() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    for text in (
        '" ‘ " bon’ " ’ " ’',
        '" ‘ " bon’ " a ’ " ’',
        '" ‘ " bon’ " users’ " ’',
    ):
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        source_body = text.replace("bon’", "bon")
        assert fails(checker.singlequoting, f"'x' {source_body} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {source_body} ",
            f" {pad_t} «x» {text} ",
        )
    # Balanced nested ‘a’ inside the pair still allows retirement.
    balanced = '" ‘ " bon’ " ‘a’ " ’'
    expected = balanced.replace("bon’", "bon")
    assert filtercurlyapostrophes(balanced) == expected
    assert filtercurlyapostrophes(prefix + balanced) == prefix + expected
    assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {balanced} ")
    assert passes(
        checker.singlequoting,
        f" {pad_s} 'x' {expected} ",
        f" {pad_t} «x» {balanced} ",
    )


def test_buried_retirement_r1_bucket_40_excludes_eof_trailing_possessive() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Bucket 40 + p inherits bucket 10 + p's non-trailing-at-EOF guard so an
    # EOF-trailing possessive after the outer ‘'s standalone closer does not
    # veto Leg A retirement over bon’ (R1 + A2 shapes).
    for text in (
        '‘ " « " bon’ " » " ’ " admins’',
        '‘ " « " bon’ " » " ’ ‘ x ’ admins’',
    ):
        expected = text.replace("bon’", "bon")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # The two EOF-trailing shapes: R1 was the padded veto (PASS on 58, FAIL on
    # 59); the naked decision FAILs on 58, 59 and 60 alike (the F2 family's
    # standing naked behaviour), so assert filter parity and the padded PASS
    # the fix restores.
    for text in (
        '‘ " « " bon’ " » " ’ admins’',
        '‘ " “ " bon’ " ” " ’ admins’',
    ):
        expected = text.replace("bon’", "bon")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_b1_orphan_closer_retires_before_direct_poss_with_three_quotes() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # B1: a single orphaned backwards closer over buried " retires when a
    # direct possessive follows before the next " and at least three quotes
    # remain after pos.
    for text in (
        '" « " users’ " » " admins’ " " "',
        '" “ " users’ " ” " admins’ " " "',
    ):
        expected = text.replace("users’", "users").replace("admins’", "admins")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # Guard: non-direct possessive or fewer than three trailing quotes keeps admins’.
    for text in (
        '" « " users’ " » " admins’ old " " "',
        '" « " users’ " » " admins’ " "',
    ):
        expected = text.replace("users’", "users")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected


def test_buried_retirement_b2_shifted_even_span_shelters_tail_possessive() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # B2: in the after_exp_p shift zone with even trailing count, a shifted
    # possessive before the final two quotes is sheltered by the buried " via
    # orphaned-closer retirement, so it must not veto even-span retirement.
    for text in (
        '" « " users’ " » " a " admins’ " "',
        '" « " users’ " » " a " admins’ old " "',
        '" “ " users’ " ” " a " admins’ " "',
    ):
        expected = text.replace("users’", "users")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_b3_unclosed_opener_shelters_top_possessive() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # B3: an unclosed «/“ over buried " topped by a word-final ’ frame
    # retires to shelter that possessive unless direct with >= 2 quotes left.
    for text in (
        '" « " users’ " » " « admins’ " "',
        '" “ " users’ " ” " “ admins’ " "',
    ):
        expected = text.replace("users’", "users")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert fails(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # Intervening ’ frame below unclosed «/“ (self-attack B3-u-before).
    u_before = '" users’ « admins’ " "'
    assert filtercurlyapostrophes(u_before) == u_before
    assert filtercurlyapostrophes(prefix + u_before) == prefix + u_before
    assert passes(checker.singlequoting, f"'x' {u_before} ", f"«x» {u_before} ")
    assert passes(
        checker.singlequoting,
        f" {pad_s} 'x' {u_before} ",
        f" {pad_t} «x» {u_before} ",
    )


def test_buried_retirement_rb1_orphan_closer_spares_later_exposed_possessive() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    text = '" » " admins’ " " b’ "'
    stripped = '" » " admins " " b "'
    assert filtercurlyapostrophes(text) == text
    assert filtercurlyapostrophes(prefix + text) == prefix + text
    assert fails(checker.singlequoting, f"'x' {stripped} ", f"«x» {text} ")
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {stripped} ",
        f" {pad_t} «x» {text} ",
    )


def test_buried_retirement_rb3a_unclosed_opener_after_nested_pair_spares_later_possessive() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    text = '" « admins’ " " " b’ "'
    expected = '" « admins " " " b’ "'
    assert filtercurlyapostrophes(text) == expected
    assert filtercurlyapostrophes(prefix + text) == prefix + expected
    assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
    assert passes(
        checker.singlequoting,
        f" {pad_s} 'x' {expected} ",
        f" {pad_t} «x» {text} ",
    )


def test_buried_retirement_rb3b_unclosed_opener_nondirect_spares_later_possessive() -> (
    None
):
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    text = '" « admins’ old " b’ " "'
    stripped_b = '" « admins’ old " b " "'
    assert filtercurlyapostrophes(text) == text
    assert filtercurlyapostrophes(prefix + text) == prefix + text
    assert fails(checker.singlequoting, f"'x' {stripped_b} ", f"«x» {text} ")
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {stripped_b} ",
        f" {pad_t} «x» {text} ",
    )


def test_buried_retirement_c63_a_two_orphan_closers_and_dirty_final_gap_gate() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Adjudication (A): widen B1 to 1 <= above <= 2 (all intervening frames in
    # {"”", "»"}), gated on at least one clean gap from first + 2 onward (or a
    # closer's matching opener in (quote_places[first + 2], quote_places[-1])).
    for text in (
        '" » » " admins’ " " "',
        '" ” ” " admins’ " " "',
        '" » ” " admins’ " " "',
        '" » » " admins’ " " " x y "',
        '" ” " admins’ " " “ "',
        '" » " admins’ " " « "',
    ):
        expected = text.replace("admins’", "admins")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # Same clean-gap gate closes above == 1 final-gap over-retirement (and
    # preserves above == 2 dirty-final-gap parity).
    for text in (
        '" » " admins’ " " x y "',
        '" ” " admins’ " " x y "',
        '" » " admins’ " " ’ "',
        '" » " admins’ " " ‘ "',
        '" » " admins’ " " » "',
        '" » " admins’ " " “ "',
        '" » " admins’ " " ” "',
        '" » » " admins’ " " x y "',
    ):
        stripped = text.replace("admins’", "admins")
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(checker.singlequoting, f"'x' {stripped} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_c63_b_atop_exposed_possessive_guard() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Adjudication (B): A-top applies the 40 + exposed_p guard (with the
    # unclosed-‘ early-pass and rem_q >= 3 lone-direct exemption), sparing
    # later exposed possessives across »/” and above >= 2 shapes.
    for text in (
        '" » admins’ old " b’ " "',
        '" ” admins’ old " b’ " "',
        '" » admins’ old " b’ old " "',
        '" ” admins’ old " b’ old " "',
        '" » » admins’ old " b’ " "',
        '" » admins’ old " ‘ x ’ b’ " "',
        '" » admins’ old " b’ old " " ‘ "',
    ):
        stripped_b = text.replace("b’", "b")
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(checker.singlequoting, f"'x' {stripped_b} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped_b} ",
            f" {pad_t} «x» {text} ",
        )
    # Unclosed ‘ in (pos, first_exp_pos) still retires on A-top.
    for text in (
        '" » admins’ old " " ‘ b’ " b’ "',
        '" ” admins’ old " " ‘ b’ " b’ "',
    ):
        stripped_a = text.replace("admins’", "admins")
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(checker.singlequoting, f"'x' {stripped_a} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped_a} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_c63_b3_squote_early_pass_and_boundaries() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Adjudication (B) in B3: an unclosed ‘ in (pos, first_exp_pos) passes
    # early so B3 retires to shelter admins’ on the ‘-veto family.
    for text in (
        '" « admins’ old " " ‘ b’ " b’ "',
        '" “ admins’ old " " ‘ b’ " b’ "',
    ):
        stripped_a = text.replace("admins’", "admins")
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(checker.singlequoting, f"'x' {stripped_a} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped_a} ",
            f" {pad_t} «x» {text} ",
        )
    # Boundary guards: ‘ closed before pos, ‘ closed by standalone ’ before
    # first_exp_pos, or ‘ appearing only after first_exp_pos must not trigger
    # the early-pass.
    for text in (
        '" « ‘ x ’ admins’ old " b’ " "',
        '" “ ‘ x ’ admins’ old " b’ " "',
        '" « admins’ old " ‘ x ’ b’ " "',
        '" « admins’ old " b’ old " " ‘ "',
    ):
        stripped_b = text.replace("b’", "b")
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(checker.singlequoting, f"'x' {stripped_b} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped_b} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_c64_2a_closed_then_unclosed_squote_in_window() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Defect 2A: a closed ‘ x ’ before a later unclosed ‘ b’ in (pos,
    # first_exp_pos) must still pass the unclosed-‘ early-pass in both A-top
    # (»/”) and B3 («/“), sheltering admins’ rather than stripping it.
    for text in (
        '" » admins’ old " ‘ x ’ " ‘ b’ " b’ "',
        '" ” admins’ old " ‘ x ’ " ‘ b’ " b’ "',
        '" « admins’ old " ‘ x ’ " ‘ b’ " b’ "',
        '" “ admins’ old " ‘ x ’ " ‘ b’ " b’ "',
    ):
        stripped_a = text.replace("admins’", "admins")
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(checker.singlequoting, f"'x' {stripped_a} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped_a} ",
            f" {pad_t} «x» {text} ",
        )
    # Self-attack: unclosed ‘ b’ followed by closed ‘ x ’ before exposed b’
    # also retires (net unclosed ‘ after first ‘), stripping the inner b’ and
    # sheltering admins’.
    for text in (
        '" » admins’ old " ‘ b’ " ‘ x ’ " b’ "',
        '" « admins’ old " ‘ b’ " ‘ x ’ " b’ "',
    ):
        expected = text.replace("‘ b’", "‘ b")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # Self-attack: three ‘ in (pos, first_exp_pos) — closed, closed, unclosed
    # and unclosed, closed, unclosed — shelter admins’ under padding.
    for text in (
        '" » admins’ old " ‘ x ’ ‘ y ’ " ‘ b’ " b’ "',
        '" « admins’ old " ‘ x ’ ‘ y ’ " ‘ b’ " b’ "',
        '" » admins’ old " ‘ a’ ‘ x ’ " ‘ b’ " b’ "',
        '" « admins’ old " ‘ a’ ‘ x ’ " ‘ b’ " b’ "',
    ):
        stripped_a = text.replace("admins’", "admins")
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped_a} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_c64_1a_atop_and_b3_clean_tail_gate() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Defect 1A: the rem_q >= 3 lone-direct exemption in A-top and B3 requires
    # has_clean_tail (a clean gap from first + 2 onward or a matching opener of
    # a frame above buried in (quote_places[first + 2], quote_places[-1])).
    # Dirty tail gaps with no matching opener must spare b’.
    for text in (
        '" » admins’ old " b’ " " x y "',
        '" ” admins’ old " b’ " " x y "',
        '" « admins’ old " b’ " " x y "',
        '" “ admins’ old " b’ " " x y "',
        '" » admins’ old " b’ " " ’ "',
        '" » admins’ old " b’ " " » "',
        '" » admins’ old " b’ " " “ "',
        '" » admins’ old " b’ " " ” "',
        '" « admins’ old " b’ " " ’ "',
        '" « admins’ old " b’ " " « "',
        '" « admins’ old " b’ " " “ "',
        '" « admins’ old " b’ " " ” "',
    ):
        stripped_b = text.replace("b’", "b")
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(checker.singlequoting, f"'x' {stripped_b} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped_b} ",
            f" {pad_t} «x» {text} ",
        )
    # Matching-opener tail gaps («/“ for A-top »/”, and ‘ for the top ’ frame
    # in both A-top and B3) and multi-gap tails where the clean gap is the LAST
    # gap still retire and strip b’.
    for text in (
        '" » admins’ old " b’ " " « "',
        '" ” admins’ old " b’ " " “ "',
        '" » admins’ old " b’ " " ‘ "',
        '" « admins’ old " b’ " " ‘ "',
        '" « admins’ old " b’ " " x y " "',
        '" « admins’ old " b’ " " x y " z "',
    ):
        expected = text.replace("b’", "b")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # The A-top x-y tail twins keep filter parity but their naked decision
    # is FAIL on the real tree (identically on corrections 63 and 64 — a
    # standing pairing-layer outcome, not a 1A regression): assert parity
    # and the standing decision instead of a naked PASS.
    for text in (
        '" » admins’ old " b’ " " x y " "',
        '" » admins’ old " b’ " " x y " z "',
    ):
        expected = text.replace("b’", "b")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert fails(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_c64_1b_three_or_more_orphan_closers_o1() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Defect 1B: B1 closes above >= 3 orphan ”/» closers in O(1) via the
    # frames_by_awaited["‘"] top check (no intervening ’ frame above buried),
    # including mixed »/” stacks, 4+ closers, matching-opener tails, and a ’
    # frame standing strictly below buried.
    for text in (
        '" » » » " admins’ " " "',
        '" » ” » " admins’ " " "',
        '" ” ” ” " admins’ " " "',
        '" » » » » " admins’ " " "',
        '" » » » " admins’ " " « "',
        '" » ” » " admins’ " " “ "',
        'x’ " » » » " admins’ " " "',
    ):
        expected = text.replace("admins’", "admins").replace("x’", "x")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # Boundary: dirty tail with no matching opener still spares admins’ at
    # above >= 3.
    for text in (
        '" » » » " admins’ " " x y "',
        '" » ” » " admins’ " " x y "',
        '" » » » " admins’ " " “ "',
    ):
        stripped = text.replace("admins’", "admins")
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(checker.singlequoting, f"'x' {stripped} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_c65_d1_outer_squote_unbounded_orphan_closers() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Defect 1: has_outer_squote lifts the 1 <= above <= 2 cap to above >= 1
    # with no intervening ’ frame (O(1) via hoisted apos_frames) and replaces
    # the per-frame inner loop with the O(log n) two-family check over
    # frames_by_awaited (("«", "»"), ("“", "”")).
    for text in (
        '‘ " » » » " a’ " x " ’',
        '‘ " » » » » " a’ " x " ’',
        '‘ " » ” » " a’ " x " ’',
        '‘ " ” ” ” " a’ " x " ’',
    ):
        expected = text.replace("a’", "a")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # Early-closed variant (word-final a’ closed outer ‘ before buried ") at
    # above >= 3 keeps retiring and stripping the first a’ while sheltering
    # the second a’.
    early = '‘ a’ " » » » " a’ " x " ’'
    expected_early = early.replace("‘ a’", "‘ a")
    assert filtercurlyapostrophes(early) == expected_early
    assert filtercurlyapostrophes(prefix + early) == prefix + expected_early
    assert fails(checker.singlequoting, f"'x' {expected_early} ", f"«x» {early} ")
    assert fails(
        checker.singlequoting,
        f" {pad_s} 'x' {expected_early} ",
        f" {pad_t} «x» {early} ",
    )


def test_buried_retirement_c65_d2_outer_squote_word_final_gate() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Defect 2: the second disjunct of has_outer_squote requires the mark
    # immediately preceding buried_mark that closed ‘ to be word-final. A
    # standalone ’ (‘ a ’) already closed the outer ‘ legitimately and must
    # not retire the buried " over orphan »/” closers.
    for text in (
        '‘ a ’ " » " a’ " x " ’',
        '‘ a ’ " » » " a’ " x " ’',
        '‘ a ’ " ” " a’ " x " ’',
    ):
        stripped = text.replace("a’", "a")
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(checker.singlequoting, f"'x' {stripped} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped} ",
            f" {pad_t} «x» {text} ",
        )
    # Word-final controls (letter, digit, underscore) must keep retiring.
    for text, target_tok in (
        ('‘ a’ " » " a’ " x " ’', "a’"),
        ('‘ 2’ " » " a’ " x " ’', "2’"),
        ('‘ _’ " » " a’ " x " ’', "_’"),
    ):
        expected = text.replace(f"‘ {target_tok}", f"‘ {target_tok[:-1]}")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert fails(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )


def test_buried_retirement_c65_d3_stack_order_atop_b1_b3() -> None:
    prefix = "«a» " * 101
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    pad_s = "'a' " * 101
    pad_t = "«a» " * 101
    # Defect 3a & 3b (A-top): stack-order-independent check via
    # nonsingle_stack[-1] > buried and apos_frames[-1] > buried, including
    # complete inversions, ” twins, standalone-’ below/above word-final ’,
    # and the minimal 3b shape '" users’ » " a "'.
    for text in (
        '" users’ » admins’ old " a "',
        '" users’ admins’ » " a "',
        '" » users’ » " a "',
        '" users’ ” admins’ old " a "',
        '" users’ admins’ ” " a "',
        '" ’ » admins’ old " a "',
        '" ’ ” admins’ old " a "',
        '" users’ » " a "',
        '" users’ » ’ " a "',
        '" users’ ” ’ " a "',
    ):
        stripped = text.replace("users’", "users").replace("admins’", "admins")
        assert filtercurlyapostrophes(text) == text
        assert filtercurlyapostrophes(prefix + text) == prefix + text
        assert fails(checker.singlequoting, f"'x' {stripped} ", f"«x» {text} ")
        assert fails(
            checker.singlequoting,
            f" {pad_s} 'x' {stripped} ",
            f" {pad_t} «x» {text} ",
        )
    # Defect 3b (B3): unclosed «/“ with a word-final ’ frame below it (and
    # optionally a standalone ’ above it) shelters users’ and strips b’.
    for text in (
        '" users’ « " b’ " " "',
        '" users’ « ’ " b’ " " "',
        '" users’ “ ’ " b’ " " "',
    ):
        expected = text.replace("b’", "b")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
    # Defect 3b (B1): standalone ’ frame above buried alongside orphan »/”
    # closers (including depth >= 3 and matching-‘ tail) retires and strips
    # admins’.
    for text in (
        '" ’ » " admins’ " " "',
        '" ’ » » » " admins’ " " "',
        '" ’ » " admins’ " " ‘ "',
    ):
        expected = text.replace("admins’", "admins")
        assert filtercurlyapostrophes(text) == expected
        assert filtercurlyapostrophes(prefix + text) == prefix + expected
        assert passes(checker.singlequoting, f"'x' {expected} ", f"«x» {text} ")
        assert passes(
            checker.singlequoting,
            f" {pad_s} 'x' {expected} ",
            f" {pad_t} «x» {text} ",
        )
