from io import BytesIO

from lxml import etree
from pytest import mark, raises

from translate.storage import base, flatxml

from . import test_monolingual


@mark.parametrize(
    ("source", "settings"),
    [
        (
            (
                b'<root><str key="one"><![CDATA[Value]]></str><!--keep-->'
                b'<other><str key="nested">Ignored</str></other></root>'
            ),
            {},
        ),
        (
            (
                b'<dictionary xmlns="urn:example"><entry name="one"><![CDATA[Value]]>'
                b'</entry><entry xmlns="urn:other" name="ignored">Ignored</entry></dictionary>'
            ),
            {
                "root_name": "dictionary",
                "value_name": "entry",
                "key_name": "name",
                "namespace": "urn:example",
            },
        ),
    ],
)
def test_flatxml_unit_limit(source, settings) -> None:
    unbudgeted = flatxml.FlatXMLFile(source, **settings)
    with base.limit_parsed_units(1):
        limited = flatxml.FlatXMLFile(source, **settings)
    assert [unit.source for unit in limited.units] == ["one"]
    assert bytes(limited) == bytes(unbudgeted)
    assert b"<![CDATA[Value]]>" in bytes(limited)

    with (
        base.limit_parsed_units(0),
        raises(base.ParseError, match="unit extraction limit"),
    ):
        flatxml.FlatXMLFile(source, **settings)


def test_flatxml_zero_unit_limit() -> None:
    with base.limit_parsed_units(0):
        assert not flatxml.FlatXMLFile("<root/>").units


def test_flatxml_limit_across_parser_chunks() -> None:
    entries = "".join(
        f'<str key="message_{index}">Example translation {index}</str>'
        for index in range(250)
    )
    source = f"<root>{entries}</root>".encode()
    with base.limit_parsed_units(250):
        limited = flatxml.FlatXMLFile(source)
    assert len(limited.units) == 250
    assert bytes(limited) == bytes(flatxml.FlatXMLFile(source))

    with (
        base.limit_parsed_units(249),
        raises(base.ParseError, match="unit extraction limit"),
    ):
        flatxml.FlatXMLFile(source)


@mark.parametrize(
    ("entries", "error"),
    [
        (b'<str key="two">Two</str>', "unit extraction limit"),
        (b"<!--metadata--><ignored />" * 1024, "structure parse limit"),
    ],
)
def test_xml_preflight_rejects_before_tree(monkeypatch, entries, error) -> None:
    def unexpected_parse(*args, **kwargs):
        raise AssertionError("Full XML tree parser ran")

    monkeypatch.setattr(flatxml, "parse_xml", unexpected_parse)
    source = b'<root><str key="one">One</str>' + entries + b"</root>"
    with base.limit_parsed_units(1), raises(base.ParseError, match=error):
        flatxml.FlatXMLFile(source)


def test_xml_limit_preserves_declared_encoding_and_entities() -> None:
    source = (
        b'<?xml version="1.0" encoding="ISO-8859-1"?>'
        b'<!DOCTYPE root [<!ENTITY note "example">]>'
        b'<root><str key="one">Translation \xe9 &note;</str></root>'
    )
    with base.limit_parsed_units(1):
        limited = flatxml.FlatXMLFile(source)
    assert bytes(limited) == bytes(flatxml.FlatXMLFile(source))
    assert b"Translation \xe9 &note;" in bytes(limited)


@mark.parametrize("max_units", [None, 1])
def test_xml_limit_preserves_malformed_input_error(max_units) -> None:
    with base.limit_parsed_units(max_units), raises(etree.XMLSyntaxError):
        flatxml.FlatXMLFile(b'<root><str key="one"></root>')


class TestFlatXMLUnit(test_monolingual.TestMonolingualUnit):
    UnitClass = flatxml.FlatXMLUnit


class TestFlatXMLFile(test_monolingual.TestMonolingualStore):
    StoreClass = flatxml.FlatXMLFile

    @staticmethod
    def _store_to_string(store):
        outputfile = BytesIO()
        store.serialize(outputfile)
        return outputfile.getvalue().decode("utf-8")

    @staticmethod
    def _encoded_file(string, encoding="utf-8"):
        xmldecl = f'<?xml version="1.0" encoding="{encoding}"?>'
        return BytesIO((xmldecl + string).encode())

    def test_root_config_detect(self) -> None:
        """Test that parser fails on inconsistent root name configuration."""
        xmlsource = '<root><str key="test">Test</str></root>'

        with raises(AssertionError):
            self.StoreClass(xmlsource, root_name="different")

    def test_value_config_detect(self) -> None:
        """Test that parser fails on inconsistent value name configuration."""
        xmlsource = '<root><str key="test">Test</str></root>'

        with raises(AssertionError):
            self.StoreClass(xmlsource, value_name="different")

    def test_key_config_detect(self) -> None:
        """Test that parser fails on inconsistent key name configuration."""
        xmlsource = '<root><str key="test">Test</str></root>'

        with raises(AssertionError):
            self.StoreClass(xmlsource, key_name="different")

    def test_value_config_mixed_ok(self) -> None:
        """Test that parser leaves non-value entries alone."""
        xmlsource = """<root>
            <str key="test">Test</str>
            <not-a-value key="ignored">this entry does not matter</not-a-value>
        </root>"""

        store = self.StoreClass(xmlsource)
        assert store.findid("ignored") is None
        assert store.findid("test")
        assert len(list(store.root.iterchildren("not-a-value"))) == 1

    def test_namespace_config_detect(self) -> None:
        """
        Test that parser fails on inconsistent root namespace configuration.

        This test triggers at root level, and yields a similar message as
        the test against the root element name.
        """
        xmlsource = '<root><str key="test">Test</str></root>'

        with raises(AssertionError):
            self.StoreClass(xmlsource, namespace="different")

    def test_indent_four_spaces(self) -> None:
        """Test that using 4 spaces for indent yields a consistent result."""
        xmlsource = self._encoded_file('<root><str key="test">Test</str></root>')
        store = self.StoreClass(xmlsource, indent_chars="    ")
        actual = self._store_to_string(store)
        expected = """<?xml version='1.0' encoding='UTF-8'?>
<root>
    <str key="test">Test</str>
</root>
"""
        assert actual == expected

    def test_indent_tab(self) -> None:
        """Test that using a tab for indent yields a consistent result."""
        xmlsource = self._encoded_file('<root><str key="test">Test</str></root>')
        store = self.StoreClass(xmlsource, indent_chars="\t")
        actual = self._store_to_string(store)
        expected = """<?xml version='1.0' encoding='UTF-8'?>
<root>
\t<str key="test">Test</str>
</root>
"""
        assert actual == expected

    def test_indent_none_linearizes(self) -> None:
        """Test that using None as indent yields a linearized result."""
        xmlsource = self._encoded_file('<root>\n<str key="test">Test</str>\n</root>')
        store = self.StoreClass(xmlsource, indent_chars=None)
        actual = self._store_to_string(store)
        # no newlines or indent for the elements...
        # ...but trailing EOL to satisfy VCS
        expected = """<?xml version='1.0' encoding='UTF-8'?>
<root><str key="test">Test</str></root>
"""
        assert actual == expected
