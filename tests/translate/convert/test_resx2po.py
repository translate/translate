#
# Copyright 2015 Zuza Software Foundation
# Copyright 2015 Sarah Hale
#
# This file is part of translate.
#
# translate is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# translate is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, see <https://www.gnu.org/licenses/>.

"""Tests converting .Net Resource (.resx) to Gettext PO localisation files."""

from io import BytesIO

import pytest

from translate.convert import resx2po
from translate.storage import po, resx
from translate.storage.poheader import poheader

from ..storage.test_base import headerless_len
from . import test_convert


@pytest.mark.parametrize(
    ("monolingual", "expected_ids"),
    [(False, ("Insert card", "Remove card")), (True, ("InsertCard", "RemoveCard"))],
)
def test_with_template(monolingual: bool, expected_ids: tuple[str, str]) -> None:
    """Use template keys or values and leave missing translations empty."""
    template = BytesIO(
        b"""<root>
        <data name="InsertCard"><value>Insert card</value></data>
        <data name="RemoveCard"><value>Remove card</value></data>
        </root>"""
    )
    translation = BytesIO(
        b'<root><data name="InsertCard"><value>Inserire tessera</value></data></root>'
    )
    output = BytesIO()
    resx2po.convert_resx(translation, output, template, monolingual=monolingual)
    result = po.pofile.parsestring(output.getvalue())

    assert [(unit.source, unit.target) for unit in result.units[1:]] == [
        (expected_ids[0], "Inserire tessera"),
        (expected_ids[1], ""),
    ]


@pytest.mark.parametrize("pot", [False, True])
def test_monolingual_empty_name(pot: bool, caplog: pytest.LogCaptureFixture) -> None:
    """Skip empty template keys before looking up translations."""
    data = b"""<root>
    <data name=""><value>Unnamed</value></data>
    <data name="Save"><value>Save changes</value></data>
    </root>"""
    output = BytesIO()
    resx2po.convert_resx(
        BytesIO(data), output, BytesIO(data), pot=pot, monolingual=True
    )
    result = po.pofile.parsestring(output.getvalue())

    assert [(unit.source, unit.target) for unit in result.units[1:]] == [
        ("Save", "" if pot else "Save changes"),
    ]
    assert "Error converting" not in caplog.text


class TestRESX2PO:
    target_filetype = po.pofile
    XMLskeleton = """<?xml version="1.0" encoding="utf-8"?>
    <root>
      <xsd:schema id="root" xmlns="" xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:msdata="urn:schemas-microsoft-com:xml-msdata">
        <xsd:import namespace="http://www.w3.org/XML/1998/namespace" />
        <xsd:element name="root" msdata:IsDataSet="true">
          <xsd:complexType>
            <xsd:choice maxOccurs="unbounded">
              <xsd:element name="metadata">
                <xsd:complexType>
                  <xsd:sequence>
                    <xsd:element name="value" type="xsd:string" minOccurs="0" />
                  </xsd:sequence>
                  <xsd:attribute name="name" use="required" type="xsd:string" />
                  <xsd:attribute name="type" type="xsd:string" />
                  <xsd:attribute name="mimetype" type="xsd:string" />
                  <xsd:attribute ref="xml:space" />
                </xsd:complexType>
              </xsd:element>
              <xsd:element name="assembly">
                <xsd:complexType>
                  <xsd:attribute name="alias" type="xsd:string" />
                  <xsd:attribute name="name" type="xsd:string" />
                </xsd:complexType>
              </xsd:element>
              <xsd:element name="data">
                <xsd:complexType>
                  <xsd:sequence>
                    <xsd:element name="value" type="xsd:string" minOccurs="0" msdata:Ordinal="1" />
                    <xsd:element name="comment" type="xsd:string" minOccurs="0" msdata:Ordinal="2" />
                  </xsd:sequence>
                  <xsd:attribute name="name" type="xsd:string" use="required" msdata:Ordinal="1" />
                  <xsd:attribute name="type" type="xsd:string" msdata:Ordinal="3" />
                  <xsd:attribute name="mimetype" type="xsd:string" msdata:Ordinal="4" />
                  <xsd:attribute ref="xml:space" />
                </xsd:complexType>
              </xsd:element>
              <xsd:element name="resheader">
                <xsd:complexType>
                  <xsd:sequence>
                    <xsd:element name="value" type="xsd:string" minOccurs="0" msdata:Ordinal="1" />
                  </xsd:sequence>
                  <xsd:attribute name="name" type="xsd:string" use="required" />
                </xsd:complexType>
              </xsd:element>
            </xsd:choice>
          </xsd:complexType>
        </xsd:element>
      </xsd:schema>
      <resheader name="resmimetype">
        <value>text/microsoft-resx</value>
      </resheader>
      <resheader name="version">
        <value>2.0</value>
      </resheader>
      %s
    </root>
    """

    @staticmethod
    def resx2po(resxsource, template=None, filter=None):
        """Helper that converts resx source to po source without requiring files."""
        inputfile = BytesIO(resxsource.encode())
        inputresx = resx.RESXFile(inputfile)
        convertor = resx2po.resx2po()
        return convertor.convert_store(inputresx)

    def test_simple(self) -> None:
        """Test the most basic resx conversion."""
        resx_source = (
            self.XMLskeleton
            % """<data name="key" xml:space="preserve">
        <value>A simple string</value>
        </data>"""
        )
        poexpected = """#: key
msgid "A simple string"
msgstr ""
"""
        po_result = self.resx2po(resx_source)

        assert str(po_result.units[1]) == poexpected
        assert headerless_len(po_result.units) == 1

    def test_multiple_units(self) -> None:
        """Test that we can handle resx with multiple units."""
        resx_source = (
            self.XMLskeleton
            % """<data name="key" xml:space="preserve">
        <value>A simple string</value>
        </data>
        <data name="key_two" xml:space="preserve">
        <value>A second simple string with a @@placeholder@@</value>
        </data>"""
        )

        po_result = self.resx2po(resx_source)
        assert po_result.units[0].isheader()
        assert len(po_result.units) == 3

    def test_automaticcomments(self) -> None:
        """Tests developer comments."""
        resx_source = (
            self.XMLskeleton
            % """<data name="key" xml:space="preserve">
        <value>A simple string</value>
        <comment>This is a comment</comment>
        </data>
        <data name="key_two" xml:space="preserve">
        <value>A second simple string with a @@placeholder@@</value>
        </data>"""
        )
        po_result = self.resx2po(resx_source)

        assert len(po_result.units) == 3
        assert po_result.units[1].getnotes("developer") == "This is a comment"
        assert po_result.units[2].getnotes("developer") == ""

    def test_translatorcomments(self) -> None:
        """Tests translator comments."""
        resx_source = (
            self.XMLskeleton
            % """<data name="key" xml:space="preserve">
        <value>A simple string</value>
        <comment>This is a developer comment
[Translator Comment: This is a translator comment]</comment>
        </data>
        <data name="key_two" xml:space="preserve">
        <value>A second simple string with a @@placeholder@@</value>
        </data>"""
        )
        po_result = self.resx2po(resx_source)

        assert len(po_result.units) == 3
        assert po_result.units[1].getnotes("developer") == "This is a developer comment"
        assert (
            po_result.units[1].getnotes("translator") == "This is a translator comment"
        )
        assert po_result.units[2].getnotes("developer") == ""
        assert po_result.units[2].getnotes("translator") == ""

    def test_locations(self) -> None:
        """Tests location comments (#:)."""
        resx_source = (
            self.XMLskeleton
            % """<data name="key" xml:space="preserve">
        <value>A simple string</value>
        <comment>This is a developer comment</comment>
        </data>
        <data name="key_two" xml:space="preserve">
        <value>A second simple string with a @@placeholder@@</value>
        </data>"""
        )

        po_result = self.resx2po(resx_source)

        assert len(po_result.units) == 3
        assert po_result.units[1].getlocations()[0].startswith("key")
        assert po_result.units[2].getlocations()[0].startswith("key_two")


class TestRESX2POCommand(test_convert.TestConvertCommand, TestRESX2PO):
    """Tests running actual resx2po commands on files."""

    convertmodule = resx2po
    defaultoptions = {"progress": "none"}
    expected_options = [
        "-P, --pot",
        "--duplicates",
        "-t TEMPLATE, --template=TEMPLATE",
        "--filter",
        "--monolingual",
    ]

    @staticmethod
    def single_element(pofile):
        """Checks that the pofile contains a single non-header element, and returns it."""
        if isinstance(pofile, poheader):
            assert len(pofile.units) == 2
            assert pofile.units[0].isheader()
            return pofile.units[1]
        assert len(pofile.units) == 1
        return pofile.units[0]

    def test_simple_pot(self) -> None:
        """Tests the simplest possible conversion to a pot file."""
        resx_source = (
            self.XMLskeleton
            % """<data name="key" xml:space="preserve">
        <value>A simple string</value>
        </data>"""
        )

        self.create_testfile("simple.resx", resx_source)
        self.run_command("simple.resx", "simple.pot", pot=True)
        po_result = po.pofile(self.open_testfile("simple.pot"))
        po_element = self.single_element(po_result)

        assert po_element.source == "A simple string"
        assert po_element.target == ""

    @pytest.mark.parametrize("duplicates", ["merge", "msgctxt"])
    def test_monolingual(self, duplicates: str) -> None:
        """Keep distinct resource names even when the values are identical."""
        self.create_testfile(
            "strings.resx",
            self.XMLskeleton
            % """<data name="Menu+Open"><value>Open</value>
            <comment>File menu [Translator Comment: Verb]</comment></data>
            <data name="ButtonOpen"><value>Open</value></data>
            <data name="Close"><value /></data>""",
        )
        self.run_command(
            "strings.resx", "strings.po", monolingual=True, duplicates=duplicates
        )
        result = po.pofile.parsestring(self.read_testfile("strings.po"))

        assert [(unit.source, unit.target) for unit in result.units[1:]] == [
            ("Menu+Open", "Open"),
            ("ButtonOpen", "Open"),
            ("Close", ""),
        ]
        assert result.units[1].getlocations() == ["Menu+Open"]
        assert result.units[1].getnotes("developer") == "File menu"
        assert result.units[1].getnotes("translator") == "Verb"

    def test_monolingual_pot(self) -> None:
        """Use resource names as msgids and leave template translations empty."""
        self.create_testfile(
            "strings.resx",
            self.XMLskeleton
            % '<data name="InsertCard"><value>Insert card</value></data>',
        )
        self.run_command("strings.resx", "strings.pot", monolingual=True, pot=True)
        result = po.pofile.parsestring(self.read_testfile("strings.pot"))
        unit = self.single_element(result)

        assert unit.source == "InsertCard"
        assert unit.target == ""

    def test_simple_po(self) -> None:
        """Tests the simplest possible conversion to a po file."""
        resx_source = (
            self.XMLskeleton
            % """<data name="key" xml:space="preserve">
        <value>A simple string</value>
        </data>"""
        )
        self.create_testfile("simple.resx", resx_source)
        self.run_command("simple.resx", "simple.po")
        po_result = po.pofile(self.open_testfile("simple.po"))
        po_element = self.single_element(po_result)
        assert po_element.source == "A simple string"
        assert po_element.target == ""

    def test_remove_duplicates(self) -> None:
        """Test that removing of duplicates works correctly."""
        resx_source = (
            self.XMLskeleton
            % """<data name="key" xml:space="preserve">
        <value>A simple string</value>
        </data>
        <data name="key" xml:space="preserve">
        <value>A simple string</value>
        </data>"""
        )
        self.create_testfile("simple.resx", resx_source)
        self.run_command(
            "simple.resx", "simple.po", error="traceback", duplicates="merge"
        )
        po_result = self.target_filetype(self.open_testfile("simple.po"))

        assert len(po_result.units) == 2
        assert po_result.units[1].source == "A simple string"
