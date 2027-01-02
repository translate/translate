"""Tests for the XML/HTML tag checks."""

from pytest import mark

from tests.translate.filters.checks.helpers import fails, passes
from translate.filters import checks


def test_xmltags() -> None:
    """Tests xml tags."""
    stdchecker = checks.StandardChecker()
    assert fails(stdchecker.xmltags, "Do it <b>now</b>", "Doen dit <v>nou</v>")
    assert passes(stdchecker.xmltags, "Do it <b>now</b>", "Doen dit <b>nou</b>")
    assert passes(
        stdchecker.xmltags,
        'Click <img src="img.jpg">here</img>',
        'Klik <img src="img.jpg">hier</img>',
    )
    assert fails(
        stdchecker.xmltags,
        'Click <img src="image.jpg">here</img>',
        'Klik <img src="prent.jpg">hier</img>',
    )
    assert passes(
        stdchecker.xmltags,
        'Click <img src="img.jpg" alt="picture">here</img>',
        'Klik <img src="img.jpg" alt="prentjie">hier</img>',
    )
    assert passes(
        stdchecker.xmltags,
        'Click <a title="tip">here</a>',
        'Klik <a title="wenk">hier</a>',
    )
    assert passes(
        stdchecker.xmltags,
        'Click <div title="tip">here</div>',
        'Klik <div title="wenk">hier</div>',
    )
    assert passes(
        stdchecker.xmltags,
        "Start with the &lt;start&gt; tag",
        "Begin met die &lt;begin&gt;",
    )

    assert fails(
        stdchecker.xmltags,
        'Click <a href="page.html">',
        'Klik <a hverw="page.html">',
    )
    assert passes(
        stdchecker.xmltags,
        'Click <a xml-lang="en" href="page.html">',
        'Klik <a xml-lang="af" href="page.html">',
    )
    assert passes(
        stdchecker.xmltags,
        'Click <div lang="en" dir="ltr">',
        'Klik <div lang="ar" dir="rtl">',
    )
    assert fails(
        stdchecker.xmltags,
        'Click <a href="page.html" target="koei">',
        'Klik <a href="page.html">',
    )
    assert fails(
        stdchecker.xmltags, "<b>Current Translation</b>", "<b>Traducción Actual:<b>"
    )
    assert passes(stdchecker.xmltags, "<Error>", "<Fout>")
    assert fails(
        stdchecker.xmltags,
        "%d/%d translated\n(%d blank, %d fuzzy)",
        "<br>%d/%d μεταφρασμένα\n<br>(%d κενά, %d ασαφή)",
    )
    assert fails(
        stdchecker.xmltags,
        '(and <a href="https://www.schoolforge.net/education-software" class="external">other open source software</a>)',
        '(en <a href="https://www.schoolforge.net/education-software" class="external">ander Vry Sagteware</a)',
    )
    assert fails(
        stdchecker.xmltags,
        'Because Tux Paint (and <a href="https://www.schoolforge.net/education-software" class="external">other open source software</a>) is free of cost and not limited in any way, a school can use it <i>today</i>, without waiting for procurement or a budget!',
        'Omdat Tux Paint (en <a href="https://www.schoolforge.net/education-software" class="external">ander Vry Sagteware</a)gratis is en nie beperk is op enige manier nie, kan \'n skool dit vandag</i> gebruik sonder om te wag vir goedkeuring of \'n begroting!',
    )
    assert fails(stdchecker.xmltags, "test <br />", "test <br>")
    assert fails(
        stdchecker.xmltags, "test <img src='foo.jpg'/ >", "test <img src='foo.jpg'  >"
    )

    # This used to cause an error (traceback), because of mismatch between
    # different regular expressions (because of the newlines)
    assert passes(
        stdchecker.xmltags,
        """<markup>
<span weight="bold" size="large"
style="oblique">
Can't create server !
</span>
</markup>""",
        """<markup>
<span weight="bold" size="large"
style="oblique">
No s'ha pogut crear el servidor
</span>
</markup>""",
    )
    frchecker = checks.StandardChecker(checks.CheckerConfig(targetlanguage="fr"))
    assert fails(
        frchecker.xmltags, 'Click <a href="page.html">', "Klik <a href=« page.html »>"
    )


@mark.parametrize(
    "checker",
    [checks.StandardChecker, checks.OpenOfficeChecker, checks.LibreOfficeChecker],
)
def test_xmltags_ignores_xml_lang(checker: type[checks.StandardChecker]) -> None:
    check = checker().xmltags
    source = '<span xml:lang="en" id="greeting">Hello</span>'
    assert passes(check, source, '<span xml:lang="fr" id="greeting">Bonjour</span>')
    assert passes(check, source, '<span id="greeting">Bonjour</span>')
    assert passes(check, '<span id="greeting">Hello</span>', source)
    assert fails(check, source, '<span xml:lang="fr" id="farewell">Bonjour</span>')


def test_ooxmltags() -> None:
    """Tests the xml tags in OpenOffice.org translations for quality as done in gsicheck."""
    for ooochecker in (checks.OpenOfficeChecker(), checks.LibreOfficeChecker()):
        # some attributes can be changed or removed
        assert fails(
            ooochecker.xmltags,
            '<img src="a.jpg" width="400">',
            '<img src="b.jpg" width="500">',
        )
        assert passes(
            ooochecker.xmltags,
            '<img src="a.jpg" width="400">',
            '<img src="a.jpg" width="500">',
        )
        assert passes(
            ooochecker.xmltags,
            '<img src="a.jpg" width="400">',
            '<img src="a.jpg">',
        )
        assert passes(
            ooochecker.xmltags,
            '<img src="a.jpg">',
            '<img src="a.jpg" width="400">',
        )
        assert passes(
            ooochecker.xmltags, '<alt xml-lang="ab">text</alt>', "<alt>teks</alt>"
        )
        assert passes(
            ooochecker.xmltags,
            '<ahelp visibility="visible">bla</ahelp>',
            "<ahelp>blu</ahelp>",
        )
        assert fails(
            ooochecker.xmltags,
            '<ahelp visibility="visible">bla</ahelp>',
            '<ahelp visibility="invisible">blu</ahelp>',
        )
        assert fails(
            ooochecker.xmltags,
            '<ahelp visibility="invisible">bla</ahelp>',
            "<ahelp>blu</ahelp>",
        )
        # some attributes can be changed, but not removed
        assert passes(ooochecker.xmltags, '<link name="John">', '<link name="Jan">')
        assert fails(ooochecker.xmltags, '<link name="John">', '<link naam="Jan">')

        # Reported OOo error
        ## Bug 1910
        assert fails(
            ooochecker.xmltags,
            """<variable id="FehlendesElement">In a database file window, click the <emph>Queries</emph> icon, then choose <emph>Edit - Edit</emph>. When referenced fields no longer exist, you see this dialog</variable>""",
            """<variable id="FehlendesElement">Dans  une fenêtre de fichier de base de données, cliquez sur l'icône <emph>Requêtes</emph>, puis choisissez <emph>Éditer - Éditer</emp>. Lorsque les champs de référence n'existent plus, vous voyez cette boîte de dialogue</variable>""",
        )
        assert fails(
            ooochecker.xmltags,
            "<variable> <emph></emph> <emph></emph> </variable>",
            "<variable> <emph></emph> <emph></emp> </variable>",
        )


def test_bengali_mozilla_inverted_xmltags() -> None:
    """Test Bengali Mozilla XML tags."""
    bn_mozilla_checker = checks.MozillaChecker(
        checkerconfig=checks.CheckerConfig(targetlanguage="bn")
    )
    str_en = """We <a href="%(cofound_url)s" rel="external">co-founded</a> the <a href="%(whatwg_url)s" rel="external">WHAT-WG</a> to."""
    str_bn = """এর প্রচলন ঘটাতে আমরা <a href="%(whatwg_url)s" rel="external">WHAT-WG</a> প্রতিষ্ঠায় <a href="%(cofound_url)s" rel="external">সহযোগী</a> ছিলাম।ন।"""
    assert passes(bn_mozilla_checker.xmltags, str_en, str_bn)


@mark.parametrize(
    "translated",
    [
        '<a href="one" id="second"></a><a href="two" id="first"></a>',
        '<a href="one" id="first"></a><a href="one" id="first"></a>',
        '<a href="one" id="first"></a>',
    ],
)
def test_xmltags_reordering_preserves_attributes_and_counts(translated: str) -> None:
    """Reordered tags must retain each attribute combination and occurrence."""
    source = '<a href="one" id="first"></a><a href="two" id="second"></a>'
    assert fails(checks.StandardChecker().xmltags, source, translated)


@mark.parametrize("wrapper", ["{}", "<p>{}</p>"])
def test_xmltags_allows_reordered_siblings_with_different_names(wrapper: str) -> None:
    check = checks.StandardChecker().xmltags
    source = wrapper.format(
        'Press <item type="keycode">F6</item> for <emph>Tools</emph>.'
    )
    target = wrapper.format(
        'Pour <emph>Outils</emph>, tapez <item type="keycode">F6</item>.'
    )
    assert passes(check, source, target)
    assert fails(check, source, target.replace("keycode", "command"))


@mark.parametrize("quote", ['"', "'"])
def test_xmltags_reordering_checks_attributes_after_quoted_greater_than(
    quote: str,
) -> None:
    check = checks.StandardChecker().xmltags
    link = f'<a title={quote}A > B{quote} href="one">Help</a>'
    source = f"<p>{link}<em>Menu</em></p>"
    reordered = f"<p><em>Menu</em>{link}</p>"
    assert passes(check, source, reordered)
    assert fails(check, source, reordered.replace("one", "two"))
    assert fails(check, source, reordered.replace(' href="one"', ""))


def test_xmltags_reordering_preserves_self_closing_tag_with_quoted_gt() -> None:
    check = checks.StandardChecker().xmltags
    source = '<p><item title="A > B"/><em>Menu</em></p>'
    reordered = '<p><em>Menu</em><item title="A > B"/></p>'
    assert passes(check, source, reordered)
    assert fails(check, source, reordered.replace("/>", ">"))


@mark.parametrize("markup", ["<!-- {} -->", "<![CDATA[{}]]>"])
def test_xmltags_treats_comment_and_cdata_contents_as_text(markup: str) -> None:
    check = checks.StandardChecker().xmltags
    source = "<p>" + markup.format('Don\'t >\n<a href="one">') + "<b>Next</b></p>"
    target = "<p>" + markup.format('Ne pas >\n<a href="two">') + "<b>Suite</b></p>"
    assert passes(check, source, target)
    assert fails(check, source, "<p><b>Suite</b></p>")


def test_xmltags_preserves_processing_instructions() -> None:
    check = checks.StandardChecker().xmltags
    instruction = "<?hint Don't treat > as the terminator?>"
    source = f"<p>{instruction}Hello</p>"
    assert passes(check, source, f"<p>{instruction}Bonjour</p>")
    assert fails(check, source, "<p>Bonjour</p>", "Different XML tags")
    assert fails(check, source, source.replace("hint", "other"))


def test_xmltags_moves_processing_instructions_with_their_parent() -> None:
    check = checks.StandardChecker().xmltags
    first = '<a href="one"><?first?><b>One</b></a>'
    second = '<a href="two"><?second?>Two</a>'
    assert passes(check, first + second, second + first)
    misplaced = '<a href="one"><b>One</b><?first?></a>'
    assert fails(check, first + second, second + misplaced, "Different XML tags")
    swapped = second.replace("second", "first") + first.replace("first", "second")
    assert fails(check, first + second, swapped, "Different XML tags")


def test_xmltags_counts_siblings_around_processing_instructions() -> None:
    check = checks.StandardChecker().xmltags
    source = "<p><a><b>One</b></a><?hint?><i>Two</i></p>"
    reordered = "<p><i>Deux</i><?hint?><a><b>Un</b></a></p>"
    assert passes(check, source, reordered)
    moved = "<p><?hint?><i>Deux</i><a><b>Un</b></a></p>"
    assert fails(check, source, moved, "Different XML tags")


@mark.parametrize(
    ("original", "equivalent", "changed"),
    [
        ('<?xml version="1.0"?>', "<?xml  version = '1.0' ?>", '<?xml version="1.1"?>'),
        ("<!DOCTYPE p>", "<!DOCTYPE   p  >", "<!DOCTYPE q>"),
        (
            '<!DOCTYPE p SYSTEM "a  b">',
            "<!DOCTYPE p SYSTEM 'a  b'>",
            '<!DOCTYPE p SYSTEM "a b">',
        ),
    ],
)
def test_xmltags_compares_declaration_fields(
    original: str, equivalent: str, changed: str
) -> None:
    check = checks.StandardChecker().xmltags
    source = f"{original}<p>Hello</p>"
    assert passes(check, source, f"{equivalent}<p>Bonjour</p>")
    assert fails(check, source, f"{changed}<p>Bonjour</p>")
    assert fails(check, source, f"<p>Bonjour</p>{equivalent}")


@mark.parametrize("declaration", ['<?xml version="1.0"?>', "<!DOCTYPE p>"])
def test_xmltags_preserves_document_prolog_position(declaration: str) -> None:
    check = checks.StandardChecker().xmltags
    source = f"{declaration}<p>Hello</p>"
    assert passes(check, source, f"{declaration}<p>Bonjour</p>")
    assert fails(check, source, f"<p>Bonjour</p>{declaration}", "Different XML tags")
    assert passes(
        check,
        f"{declaration}<p><a/><b/></p>",
        f"{declaration}<p><b/><a/></p>",
    )


def test_xmltags_reordering_preserves_implicit_html_parents() -> None:
    check = checks.StandardChecker().xmltags
    source = '<ul><li id="a"><b>x</b><li id="b">y</ul>'
    assert passes(check, source, '<ul><li id="a"><b>z</b><li id="b">w</ul>')
    assert fails(check, source, '<ul><li id="a">x<li id="b"><b>y</b></ul>')


def test_xmltags_reordering_preserves_nesting() -> None:
    """Keep rejecting changed tag structure."""
    assert fails(
        checks.StandardChecker().xmltags,
        "<b><i>Nested</i></b>",
        "<b><i>Nested</b></i>",
    )


def test_xmltags_reordering_preserves_namespace_scope() -> None:
    check = checks.StandardChecker().xmltags
    assert fails(
        check,
        '<g xmlns:p="urn:x"><p:x/></g><g></g>',
        '<g><p:x/></g><g xmlns:p="urn:x"></g>',
    )
    assert fails(
        check,
        '<g xmlns:p="urn:x"><p:x id="1"/></g><g xmlns:p="urn:y"><p:x id="2"/></g>',
        '<g xmlns:p="urn:y"><p:x id="1"/></g><g xmlns:p="urn:x"><p:x id="2"/></g>',
    )
    assert passes(
        check,
        '<g xmlns:p="urn:x"><p:x id="1"/></g><g xmlns:p="urn:y"><p:x id="2"/></g>',
        '<g xmlns:p="urn:y"><p:x id="2"/></g><g xmlns:p="urn:x"><p:x id="1"/></g>',
    )


def test_xmltags_reordering_stays_within_the_same_parent() -> None:
    check = checks.StandardChecker().xmltags
    assert fails(
        check,
        '<b><a href="one">one</a></b><i><a href="two">two</a></i>',
        '<b><a href="two">two</a></b><i><a href="one">one</a></i>',
    )
    assert passes(
        check,
        '<p><a href="one">one</a><br><a href="two">two</a></p>',
        '<p><a href="two">two</a><br><a href="one">one</a></p>',
    )


@mark.parametrize(
    ("first", "second"),
    [
        ("x-one", "x-two"),
        ("ns:first", "ns:second"),
        ("a:item", "b:item"),
        ("x.one", "x.two"),
    ],
)
def test_xmltags_reordering_preserves_full_element_names(
    first: str, second: str
) -> None:
    check = checks.StandardChecker().xmltags
    source = f'<{first} id="1"/><{second} id="2" />'
    assert fails(check, source, f'<{first} id="2"/><{second} id="1" />')
    assert fails(check, source, f'<{second} id="1"/><{first} id="2" />')
    assert passes(
        check,
        f'<{first} id="1"/><{first} id="2" />',
        f'<{first} id="2" /><{first} id="1"/>',
    )


@mark.parametrize("attribute", ["data-id", "ns:id", "data.id", "id"])
def test_xmltags_reordering_preserves_attributes_after_ignored_attribute(
    attribute: str,
) -> None:
    check = checks.StandardChecker().xmltags
    source = (
        f'<a xml-lang="en" href="one"\n{attribute} = "first"></a>'
        f'<a xml-lang="en" href="two" {attribute}="second"></a>'
    )
    assert fails(
        check,
        source,
        f'<a href="two" {attribute}="first"></a>'
        f'<a href="one" {attribute}="second"></a>',
    )
    assert passes(
        check,
        source,
        f'<a xml-lang="af" href="two" {attribute}="second"></a>'
        f'<a href="one" {attribute}="first"></a>',
    )


def test_xmltags_checks_attributes_after_ignored_attribute() -> None:
    assert fails(
        checks.OpenOfficeChecker().xmltags,
        '<img width="400" src="a.jpg">',
        '<img width="500" src="b.jpg">',
    )
