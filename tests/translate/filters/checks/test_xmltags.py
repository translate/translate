"""Tests for the XML/HTML tag checks."""

from pytest import mark

from tests.translate.filters.checks.helpers import fails, passes
from translate.filters import checks


def test_xmltags_spaced_and_printf_tags() -> None:
    """
    Tags with whitespace after '<' or a printf name are still tags.

    tagname_re accepts < b> and <%s>, and the original tag expression
    matched them: dropping such a tag is reported, not invisible.
    """
    stdchecker = checks.StandardChecker()
    assert fails(stdchecker.xmltags, "Click < b>here< /b>", "Click here")
    assert fails(stdchecker.xmltags, "Use <%s> here", "Use here")
    assert passes(stdchecker.xmltags, "Click < b>here< /b>", "Click < b>here< /b>")
    assert passes(stdchecker.xmltags, "Use <%s> here", "Use <%s> here")


def test_xmltags_empty_span_is_not_a_tag() -> None:
    """
    An empty <> is plain text, not a tag.

    The original tag expression required at least one character
    between '<' and '>', so an empty span is text: dropping it is
    not reported, and the text around it is still checked.
    """
    stdchecker = checks.StandardChecker()
    assert passes(stdchecker.xmltags, "a <> b", "a b")
    assert passes(stdchecker.xmltags, "a b", "a <> b")
    assert passes(stdchecker.xmltags, "a <> b", "a <> b")


def test_xmltags_unclosed_attribute_quote() -> None:
    """
    A tag whose attribute quote is never closed is still a tag.

    It is matched up to the first '>' (see tags.py), so dropping it
    or adding it is reported instead of the tag becoming invisible.
    """
    stdchecker = checks.StandardChecker()
    assert fails(stdchecker.xmltags, '<span title="a> some text', "some text")
    assert fails(stdchecker.xmltags, "some text", '<span title="a> some text')
    assert fails(stdchecker.xmltags, "<span title='a> some text", "some text")
    assert passes(
        stdchecker.xmltags,
        '<span title="a> some text',
        '<span title="a> some text',
    )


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


def test_xmltags_numeric_placeholder_tags() -> None:
    """
    Placeholder tags can start with a digit (<1>, </1>).

    Dropping the opening tag or changing its number is reported,
    just like for named tags.
    """
    stdchecker = checks.StandardChecker()
    assert passes(stdchecker.xmltags, "Click <1>here</1>", "Click <1>here</1>")
    assert fails(stdchecker.xmltags, "Click <1>here</1>", "Click <2>here</1>")
    assert fails(stdchecker.xmltags, "Click <1>here</1>", "Click here</1>")


def test_filterxml_many_values_then_unclosed_quote() -> None:
    """
    A span with many attribute values followed by an unclosed quote
    is stripped in a single pass.

    The tag match fails at the unclosed quote and falls back to the
    first '>'; the earlier values must not be retried in combination
    (that took unbounded time on the overlapping expression).
    """
    stdchecker = checks.StandardChecker()
    source = "<a" + ' = "v"' * 50 + ' = "unclosed>Click here'
    assert stdchecker.filterxml(source) == "Click here"


def test_xmltags_non_name_spans() -> None:
    """
    Spans that do not start with a name character are still tags.

    The original tag expression matched every span from '<' to the
    next '>': <"hi">, <="b">, <=> and < > are markup to it, so
    dropping one is reported, not invisible.
    """
    stdchecker = checks.StandardChecker()
    assert fails(stdchecker.xmltags, 'a <"hi"> b', "a b")
    assert fails(stdchecker.xmltags, 'a <="b"> c', "a c")
    assert fails(stdchecker.xmltags, "a <=> b", "a b")
    assert fails(stdchecker.xmltags, "a < > b", "a b")
    assert fails(stdchecker.xmltags, "a <'hi'> b", "a b")
    assert passes(stdchecker.xmltags, 'a <"hi"> b', 'a <"hi"> b')
