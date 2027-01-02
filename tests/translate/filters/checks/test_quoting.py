"""Tests for the quotation mark checks."""

from pytest import mark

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

    # Only the single quote check should report these substitutions.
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


@mark.parametrize(
    ("target", "single_ok", "double_ok"),
    [
        ("«one» and «two»", True, True),
        ("'one' and «two»", False, True),
        ('«one» and "two"', True, False),
        ("'one' and \"two\"", False, False),
        ("one and «two»", False, True),
        ("«one» and «two» «extra»", False, True),
        ('one and "two"', False, False),
    ],
)
def test_mixed_quoting(target: str, single_ok: bool, double_ok: bool) -> None:
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    source = "'one' and \"two\""
    for check, ok in (
        (checker.singlequoting, single_ok),
        (checker.doublequoting, double_ok),
    ):
        if ok:
            assert passes(check, source, target)
        else:
            assert fails(check, source, target, "Expected guillemets (« »)")


@mark.parametrize("language", ["fa", "fr", "vi"])
@mark.parametrize(
    ("source", "target"),
    [
        # A guillemet pair already present in the source is closed by a
        # curly quote there; the translation closes it with a guillemet.
        ("Save 'File' and «note”", "Save «File» and «note»"),
        # The translation renders that pair with a curly opening quote.
        ("Save 'File' and «note”", "Save «File» and “note»"),
        # A nested pair inside a pre-existing guillemet pair is rendered
        # with curly quotes.
        ("Save 'File' and «A »B« C»", "Save «File» and «A “B” C»"),
    ],
)
def test_preexisting_guillemet_pair(language: str, source: str, target: str) -> None:
    """Test curly renderings of a guillemet pair present in the source."""
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage=language))
    assert passes(checker.singlequoting, source, target)
    assert passes(checker.doublequoting, source, target)


def test_preexisting_guillemet_pair_single_curly() -> None:
    """Test a pre-existing pair rendered with a single curly quote."""
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fa"))
    assert passes(
        checker.singlequoting, "Save 'File' and «note", "Save «File» and ‘note"
    )
    assert passes(
        checker.doublequoting, "Save 'File' and «note", "Save «File» and ‘note"
    )
    # Pairs created by the conversion are not credited: rendering one
    # with curly quotes still fails.
    assert fails(checker.singlequoting, "Save 'File'", "Save ‘File’")
    # Dropping the pre-existing pair still fails.
    assert fails(checker.singlequoting, "Save 'File' and «note", "Save «File» and note")
    # A curly opening quote closed by a guillemet does not render the
    # pre-existing pair.
    assert fails(
        checker.singlequoting, "Save 'File' and «note", "Save ‘File» and «note"
    )


@mark.parametrize("language", ["fa", "fr", "vi"])
def test_preexisting_guillemet_pair_credit_scope(language: str) -> None:
    """Test that the curly credit does not extend to converted pairs."""
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage=language))
    # The pre-existing pair is rendered with guillemets and the curly
    # pair renders the pair created by the conversion: not credited.
    assert fails(
        checker.singlequoting,
        "Use «existing» and 'one'",
        "Use «existing» and “one”",
        "Expected guillemets (« »)",
    )
    # The “ rendering of the pre-existing pair spends the shared
    # budget, so the ‘ rendering of the converted pair is not credited.
    assert fails(
        checker.singlequoting,
        "'one' and «note",
        "“note» and ‘one",
        "Expected guillemets (« »)",
    )
    assert passes(checker.doublequoting, "'one' and «note", "“note» and ‘one")
    # Lone single quotes inside a pre-existing pair are no evidence:
    # they do not fund curly renderings of converted pairs either.
    assert fails(
        checker.singlequoting,
        "'w0' and 'w1' and «a ‘x ‘y ‘z» end",
        "“w0” and “w1” and «a ‘x ‘y ‘z» end",
        "Expected guillemets (« »)",
    )


@mark.parametrize("language", ["fa", "fr", "vi"])
def test_preexisting_guillemet_pair_credit_per_pair(language: str) -> None:
    """Test that the inside evidence is counted per guillemet pair."""
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage=language))
    # A lone ‘ in one pre-existing pair and a lone ’ in another do not
    # form an inner pair: they fund no curly rendering of the pairs
    # created by the conversion.
    assert fails(
        checker.singlequoting,
        "'w0' and «a ‘w1 b» and «a w2’ b» end",
        "«w0» and “w1” and “w2” end",
        "Expected guillemets (« »)",
    )
    assert passes(
        checker.doublequoting,
        "'w0' and «a ‘w1 b» and «a w2’ b» end",
        "«w0» and “w1” and “w2” end",
    )
    # Several lone quotes split across pairs are no evidence either.
    assert fails(
        checker.singlequoting,
        "'w0' and «a ‘x ‘y b» and «c x’ y’ d» end",
        "«w0» and “x” and “y” end",
        "Expected guillemets (« »)",
    )
    # A complete inner pair inside a single guillemet pair is
    # evidence: it funds the curly rendering of the converted pair.
    assert passes(
        checker.singlequoting,
        "'w0' and «a ‘w1’ b» end",
        "“w0” and «a ‘w1’ b» end",
    )


@mark.parametrize("language", ["fa", "fr", "vi"])
@mark.parametrize(
    ("source", "target", "valid"),
    [
        ("the '_files' directory", "پوشهٔ 'ـپرونده‌ها'", False),
        ("Save 'File'", "Save File", False),
        ("Save 'File'", "Save «File«", False),
        ("Save `File'", "Save «File»", True),
        ("Save `File'", 'Save "File"', False),
        ("Use «existing» and 'one'", "Use «existing» and «one»", True),
        ("Use «existing» and 'one'", 'Use «existing» and "one"', False),
        (
            """Use 'one' <span xml:lang="en">here</span>""",
            "Use «one» <span>here</span>",
            True,
        ),
    ],
)
def test_single_quote_conversion(
    language: str, source: str, target: str, valid: bool
) -> None:
    checker = checks.StandardChecker(checks.CheckerConfig(targetlanguage=language))
    assert passes(checker.doublequoting, source, target)
    if valid:
        assert passes(checker.singlequoting, source, target)
    else:
        assert fails(checker.singlequoting, source, target, "Expected guillemets (« »)")
