from collections.abc import Callable
from typing import cast

import pytest

from translate.storage import xliff2

from . import test_base

ALTERNATE_NAMESPACE = "urn:example:xliff"


class TestXLIFF2Unit(test_base.TestTranslationUnit):
    UnitClass = xliff2.Xliff2Unit

    def test_notes(self) -> None:
        """Test adding and retrieving notes."""
        unit = self.unit
        unit.source = "Test"

        unit.addnote("Test note 1", origin="translator")
        unit.addnote("Test note 2", origin="developer")

        # Get all notes
        all_notes = unit.getnotes()
        assert "Test note 1" in all_notes
        assert "Test note 2" in all_notes

        # Get notes by origin
        translator_notes = unit.getnotes(origin="translator")
        assert "Test note 1" in translator_notes
        assert "Test note 2" not in translator_notes

        unit.removenotes(origin="translator")
        translator_notes = unit.getnotes(origin="translator")
        assert translator_notes == ""

    @pytest.mark.parametrize(
        "copy_unit",
        [xliff2.Xliff2Unit.copy, xliff2.Xliff2Unit.buildfromunit],
        ids=["copy", "buildfromunit"],
    )
    def test_copy_preserves_notes(
        self, copy_unit: Callable[[xliff2.Xliff2Unit], xliff2.Xliff2Unit]
    ) -> None:
        """Preserve notes added to a fresh unit through both copy entry points."""
        unit = xliff2.Xliff2Unit("Hello")
        unit.addnote("Test note", origin="translator")

        assert copy_unit(unit).getnotes(origin="translator") == "Test note"

    def test_id_management(self) -> None:
        """Test unit id management."""
        unit = self.unit
        unit.source = "Test"

        unit.setid("unit-1")
        assert unit.getid() == "unit-1"

    @pytest.mark.parametrize("invalid", ["", "::segment", "unit::", "unit\x00bad"])
    def test_validate_id_rejects_without_mutation(self, invalid: str) -> None:
        unit = self.unit
        unit.setid("old")
        with pytest.raises(ValueError):
            unit.validate_id(invalid)
        assert unit.getid() == "old"

    def test_exact_segment_id_round_trip(self) -> None:
        unit = cast("xliff2.Xliff2Unit", self.unit)
        unit.setid("old")
        parent = unit.xmlelement.getparent()
        assert parent is not None
        unit.validate_id("new::part")
        assert unit.xmlelement.getparent() is parent
        assert parent.get("id") == "old"
        assert unit.getid() == "old"
        unit.setid("new::part")
        store = xliff2.Xliff2File()
        store.addunit(unit)
        assert (
            xliff2.Xliff2File.parsestring(bytes(store)).units[0].getid() == "new::part"
        )

    def test_marktranslatable(self) -> None:
        """Test marking units as translatable or untranslatable."""
        unit = self.unit
        unit.source = "Test"

        # Test marking as untranslatable
        assert unit.istranslatable()
        unit.marktranslatable(False)
        assert not unit.istranslatable()
        assert unit.getunitelement().get("translate") == "no"  # ty:ignore[missing-attribute]

        # Test marking as translatable
        unit.marktranslatable(True)
        assert unit.istranslatable()
        assert unit.getunitelement().get("translate") == "yes"  # ty:ignore[missing-attribute]

        # Test that marking as translatable again when already translatable sets to "yes"
        unit.marktranslatable(True)
        assert unit.istranslatable()
        assert unit.getunitelement().get("translate") == "yes"  # ty:ignore[missing-attribute]

        # Test that marking as untranslatable when already untranslatable doesn't change it
        unit.marktranslatable(False)
        unit.marktranslatable(False)
        assert not unit.istranslatable()
        assert unit.getunitelement().get("translate") == "no"  # ty:ignore[missing-attribute]


class TestXLIFF2file(test_base.TestTranslationStore):
    StoreClass = xliff2.Xliff2File
    skeleton = """<?xml version="1.0" encoding="utf-8"?>
<xliff version="2.0" xmlns="urn:oasis:names:tc:xliff:document:2.0" srcLang="en">
<file id="f1">
%s
</file>
</xliff>"""

    def test_basic(self) -> None:
        """Test basic XLIFF 2.0 file operations."""
        xliff2file = xliff2.Xliff2File()
        assert xliff2file.units == []
        xliff2file.addsourceunit("Hello")
        assert len(xliff2file.units) == 1
        newfile = xliff2.Xliff2File.parsestring(bytes(xliff2file))
        assert len(newfile.units) == 1
        assert newfile.units[0].source == "Hello"
        assert newfile.findunit("Hello").source == "Hello"
        assert newfile.findunit("missing") is None

    def test_source_target(self) -> None:
        """Test source and target in XLIFF 2.0."""
        xliff2file = xliff2.Xliff2File()
        xliff2file.addsourceunit("Hello")
        xliff2file.units[0].target = "Hola"

        newfile = xliff2.Xliff2File.parsestring(bytes(xliff2file))
        assert newfile.units[0].source == "Hello"
        assert newfile.units[0].target == "Hola"

    def test_inherited_xml_space(self) -> None:
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="fr">
  <file id="f1" xml:space="preserve">
    <unit id="preserved">
      <segment>
        <source> Source  1 </source>
        <target> Target  1 </target>
      </segment>
    </unit>
    <unit id="normalized" xml:space="default">
      <segment>
        <source> Source  2 </source>
        <target> Target  2 </target>
      </segment>
    </unit>
  </file>
</xliff>"""
        xliff2file = xliff2.Xliff2File.parsestring(xliff2_content)

        assert xliff2file.units[0].source == " Source  1 "
        assert xliff2file.units[0].target == " Target  1 "
        assert str(xliff2file.units[0].rich_target[0]) == " Target  1 "
        assert xliff2file.units[1].source == "Source 2"
        assert xliff2file.units[1].target == "Target 2"
        assert str(xliff2file.units[1].rich_target[0]) == "Target 2"

    def test_language_attributes(self) -> None:
        """Test language attributes in XLIFF 2.0."""
        xliff2file = xliff2.Xliff2File()
        xliff2file.setsourcelanguage("en")
        xliff2file.settargetlanguage("es")

        assert xliff2file.getsourcelanguage() == "en"
        assert xliff2file.gettargetlanguage() == "es"

        # Verify it persists after serialization
        newfile = xliff2.Xliff2File.parsestring(bytes(xliff2file))
        assert newfile.getsourcelanguage() == "en"
        assert newfile.gettargetlanguage() == "es"

    def test_namespace(self) -> None:
        """Test that XLIFF 2.0 namespace is correct."""
        xliff2file = xliff2.Xliff2File()
        assert xliff2file.namespace == "urn:oasis:names:tc:xliff:document:2.0"

        # Check the namespace in the serialized output
        output = bytes(xliff2file).decode("utf-8")
        assert 'xmlns="urn:oasis:names:tc:xliff:document:2.0"' in output
        assert 'version="2.0"' in output or "version='2.0'" in output

    def test_unit_structure(self) -> None:
        """Test the structure of units in XLIFF 2.0."""
        xliff2file = xliff2.Xliff2File()
        xliff2file.addsourceunit("Test string")
        xliff2file.units[0].target = "Cadena de prueba"

        output = bytes(xliff2file).decode("utf-8")
        # Should have unit element, not trans-unit
        assert "<unit" in output
        # Should have segment element
        assert "<segment" in output
        # Should not have trans-unit (that's XLIFF 1.x)
        assert "<trans-unit" not in output

    def test_multiple_units(self) -> None:
        """Test handling multiple units."""
        xliff2file = xliff2.Xliff2File()
        xliff2file.addsourceunit("Hello")
        xliff2file.addsourceunit("World")
        xliff2file.addsourceunit("Test")

        assert len(xliff2file.units) == 3
        assert xliff2file.units[0].source == "Hello"
        assert xliff2file.units[1].source == "World"
        assert xliff2file.units[2].source == "Test"

        # Verify after parsing
        newfile = xliff2.Xliff2File.parsestring(bytes(xliff2file))
        assert len(newfile.units) == 3
        assert newfile.units[0].source == "Hello"
        assert newfile.units[1].source == "World"
        assert newfile.units[2].source == "Test"

    def test_parse_xliff2(self) -> None:
        """Test parsing a minimal XLIFF 2.0 document."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="fr">
  <file id="f1">
    <unit id="1">
      <segment>
        <source>Hello</source>
        <target>Bonjour</target>
      </segment>
    </unit>
  </file>
</xliff>"""
        xliff2file = xliff2.Xliff2File.parsestring(xliff2_content)
        assert len(xliff2file.units) == 1
        assert xliff2file.units[0].getid() == "1"
        assert xliff2file.units[0].source == "Hello"
        assert xliff2file.units[0].target == "Bonjour"
        assert xliff2file.getsourcelanguage() == "en"
        assert xliff2file.gettargetlanguage() == "fr"

    def test_parse_translate_attribute(self) -> None:
        """Test parsing with translate attribute on units."""
        # Test with translate="yes"
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en">
  <file id="f1">
    <unit id="1" translate="yes">
      <segment>
        <source>Translatable</source>
      </segment>
    </unit>
  </file>
</xliff>"""
        xliff2file = xliff2.Xliff2File.parsestring(xliff2_content)
        assert xliff2file.units[0].istranslatable()

        # Test with translate="no"
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en">
  <file id="f1">
    <unit id="2" translate="no">
      <segment>
        <source>Not translatable</source>
      </segment>
    </unit>
  </file>
</xliff>"""
        xliff2file = xliff2.Xliff2File.parsestring(xliff2_content)
        assert not xliff2file.units[0].istranslatable()

        # Test without translate attribute (should default to translatable)
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en">
  <file id="f1">
    <unit id="3">
      <segment>
        <source>Default</source>
      </segment>
    </unit>
  </file>
</xliff>"""
        xliff2file = xliff2.Xliff2File.parsestring(xliff2_content)
        assert xliff2file.units[0].istranslatable()

    def test_multiple_segments_per_unit(self) -> None:
        """Test that multiple segments in a unit are exposed as separate units."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="fr">
  <file id="f1">
    <unit id="unit1">
      <notes>
        <note origin="translator">Test note</note>
      </notes>
      <segment id="seg1">
        <source>First segment</source>
        <target>Premier segment</target>
      </segment>
      <segment id="seg2">
        <source>Second segment</source>
        <target>Deuxieme segment</target>
      </segment>
      <segment id="seg3">
        <source>Third segment</source>
        <target>Troisieme segment</target>
      </segment>
    </unit>
  </file>
</xliff>
"""
        xliff2file = xliff2.Xliff2File.parsestring(xliff2_content)

        # Should expose 3 separate units (one per segment)
        assert len(xliff2file.units) == 3

        # Check first segment
        assert xliff2file.units[0].getid() == "unit1::seg1"
        assert xliff2file.units[0].source == "First segment"
        assert xliff2file.units[0].target == "Premier segment"

        # Check second segment
        assert xliff2file.units[1].getid() == "unit1::seg2"
        assert xliff2file.units[1].source == "Second segment"
        assert xliff2file.units[1].target == "Deuxieme segment"

        # Check third segment
        assert xliff2file.units[2].getid() == "unit1::seg3"
        assert xliff2file.units[2].source == "Third segment"
        assert xliff2file.units[2].target == "Troisieme segment"

        assert bytes(xliff2file).decode() == xliff2_content.decode()

    def test_mixed_single_and_multiple_segments(self) -> None:
        """Test files with both single-segment and multi-segment units."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="es">
  <file id="f1">
    <unit id="unit1">
      <segment>
        <source>Single segment unit</source>
        <target>Unidad de segmento unico</target>
      </segment>
    </unit>
    <unit id="unit2">
      <segment id="a">
        <source>Multi A</source>
        <target>Multi A es</target>
      </segment>
      <segment id="b">
        <source>Multi B</source>
        <target>Multi B es</target>
      </segment>
    </unit>
    <unit id="unit3">
      <segment>
        <source>Another single</source>
        <target>Otro unico</target>
      </segment>
    </unit>
  </file>
</xliff>
"""
        xliff2file = xliff2.Xliff2File.parsestring(xliff2_content)

        # Should have 4 units total (unit1=1, unit2=2, unit3=1)
        assert len(xliff2file.units) == 4

        # Check IDs are correct
        assert xliff2file.units[0].getid() == "unit1"
        assert xliff2file.units[1].getid() == "unit2::a"
        assert xliff2file.units[2].getid() == "unit2::b"
        assert xliff2file.units[3].getid() == "unit3"

        assert bytes(xliff2file).decode() == xliff2_content.decode()

        xliff2file.units[2].target = "TEST"
        assert bytes(xliff2file).decode() == xliff2_content.decode().replace(
            "Multi B es", "TEST"
        )

    def test_segments_without_ids(self) -> None:
        """Test that segments without IDs get auto-generated IDs."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="fr">
  <file id="f1">
    <unit id="unit1">
      <segment>
        <source>First segment without ID</source>
        <target>Premier segment sans ID</target>
      </segment>
      <segment state="translated">
        <source>Second segment without ID</source>
        <target>Deuxieme segment sans ID</target>
      </segment>
      <segment state="final">
        <source>Third segment without ID</source>
        <target>Troisieme segment sans ID</target>
      </segment>
    </unit>
  </file>
</xliff>
"""
        xliff2file = xliff2.Xliff2File.parsestring(xliff2_content)

        # Should expose 3 separate units with auto-generated segment IDs
        assert len(xliff2file.units) == 3

        # Check auto-generated IDs (seg1, seg2, seg3)
        assert xliff2file.units[0].getid() == "unit1::segment-1"
        assert xliff2file.units[0].source == "First segment without ID"
        assert xliff2file.units[0].istranslated()

        assert xliff2file.units[1].getid() == "unit1::segment-2"
        assert xliff2file.units[1].source == "Second segment without ID"
        assert xliff2file.units[1].istranslated()

        assert xliff2file.units[2].getid() == "unit1::segment-3"
        assert xliff2file.units[2].source == "Third segment without ID"
        assert xliff2file.units[2].istranslated()

        assert bytes(xliff2file).decode() == xliff2_content.decode()

        for unit in xliff2file.units:
            key = unit.getid()
            assert key is not None
            before = bytes(xliff2file)
            unit.validate_id(key)
            assert bytes(xliff2file) == before
            unit.setid(key)
            assert "id" not in unit.xmlelement.attrib
            assert bytes(xliff2file) == before
        assert [
            unit.getid()
            for unit in xliff2.Xliff2File.parsestring(bytes(xliff2file)).units
        ] == ["unit1::segment-1", "unit1::segment-2", "unit1::segment-3"]

    @pytest.mark.parametrize("segment_id", ["segment-1", "segment-custom"])
    def test_explicit_segment_id_with_generated_neighbor(self, segment_id: str) -> None:
        content = f'''<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en"><file id="f1"><unit id="unit1"><segment id="{segment_id}"><source>First</source></segment><segment><source>Second</source></segment></unit></file></xliff>'''
        store = xliff2.Xliff2File.parsestring(content.encode())
        assert len(store.units) == 2
        explicit = store.units[0]
        generated = store.units[1]
        assert explicit.getid() == f"unit1::{segment_id}"
        assert generated.getid() == "unit1::segment-2"

        before = bytes(store)
        explicit.validate_id(f"unit1::{segment_id}")
        generated.validate_id("unit1::segment-2")
        assert bytes(store) == before
        explicit.setid(f"unit1::{segment_id}")
        generated.setid("unit1::segment-2")
        assert explicit.xmlelement.get("id") == segment_id
        assert "id" not in generated.xmlelement.attrib
        assert bytes(store) == before

        generated.validate_id("unit1::segment-new")
        generated.setid("unit1::segment-new")
        assert generated.xmlelement.get("id") == "segment-new"
        reparsed = xliff2.Xliff2File.parsestring(bytes(store))
        assert [unit.getid() for unit in reparsed.units] == [
            f"unit1::{segment_id}",
            "unit1::segment-new",
        ]

    def test_escaped_inline_tags(self) -> None:
        """
        Test escaped inline tags in content.

        This tests escaped inline tags like &lt;1&gt;text&lt;/1&gt; in content.
        """
        xliff_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="en">
  <file id="translation">
    <unit id="unit1">
      <segment>
        <source>Click &lt;1&gt;here&lt;/1&gt; to continue.</source>
        <target>Click &lt;1&gt;here&lt;/1&gt; to continue.</target>
      </segment>
    </unit>
  </file>
</xliff>"""

        store = xliff2.Xliff2File.parsestring(xliff_content)
        assert len(store.units) == 1
        assert store.units[0].getid() == "unit1"
        assert "here" in store.units[0].source
        assert "<1>" in store.units[0].source  # Escaped tags become part of text

        # Test modification and serialization
        store.units[0].target = "Modified text"
        serialized = bytes(store)

        # Verify modification preserved
        store2 = xliff2.Xliff2File.parsestring(serialized)
        assert store2.units[0].target == "Modified text"

    def test_simple_source_target_pairs(self) -> None:
        """
        Test simple source/target pairs.

        This tests basic source and target text with language codes.
        """
        xliff_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en-US" trgLang="fr">
  <file id="f1">
    <unit id="1">
      <segment>
        <source>Welcome</source>
        <target>Bienvenue</target>
      </segment>
    </unit>
  </file>
</xliff>"""

        store = xliff2.Xliff2File.parsestring(xliff_content)
        assert len(store.units) == 1
        assert store.units[0].getid() == "1"
        assert store.units[0].source == "Welcome"
        assert store.units[0].target == "Bienvenue"

        # Test round-trip
        serialized = bytes(store)
        store2 = xliff2.Xliff2File.parsestring(serialized)
        assert store2.units[0].getid() == "1"
        assert store2.units[0].source == "Welcome"
        assert store2.units[0].target == "Bienvenue"

    def test_malformed_xml_declaration(self) -> None:
        """
        Test that malformed XML declarations are handled correctly.

        Tests that files with malformed XML declarations (missing quotes or
        spaces) fail gracefully with a clear error.
        """
        # Missing closing quote on version attribute
        malformed_content = b"""<?xml version="1.0 encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en">
  <file>
    <unit id="test">
      <segment>
        <source>Test</source>
      </segment>
    </unit>
  </file>
</xliff>"""

        # This should raise an XML parsing error
        with pytest.raises(Exception) as exc_info:
            xliff2.Xliff2File.parsestring(malformed_content)

        # The error should be about XML syntax
        assert "XML" in str(exc_info.value) or "String" in str(exc_info.value)

    def test_variable_placeholders(self) -> None:
        """
        Test variable placeholders in content.

        Tests that variable placeholders like {variable} are preserved.
        """
        xliff_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en">
  <file>
    <unit id="greeting" name="greeting">
      <segment>
        <source>Hello {name}</source>
      </segment>
    </unit>
  </file>
</xliff>"""

        store = xliff2.Xliff2File.parsestring(xliff_content)
        assert len(store.units) == 1
        assert store.units[0].getid() == "greeting"
        assert "{name}" in store.units[0].source

        # Test serialization
        serialized = bytes(store)
        store2 = xliff2.Xliff2File.parsestring(serialized)
        assert "{name}" in store2.units[0].source

    def test_add_unit(self) -> None:
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="fr">
  <file id="f1">
  </file>
</xliff>
"""
        store = xliff2.Xliff2File.parsestring(xliff2_content)
        assert len(store.units) == 0
        unit = self.StoreClass.UnitClass("source")
        store.addunit(unit)
        assert (
            bytes(store).decode()
            == """<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="fr">
  <file id="f1">
    <unit>
      <segment xml:space="preserve"><source>source</source>
      </segment>
    </unit>
  </file>
</xliff>
"""
        )

    def test_unit_notes(self) -> None:
        """Test that notes are read from and written to the unit."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="de">
  <file id="f1">
    <unit id="greeting">
      <notes>
        <note category="description">Shown on the start page.</note>
      </notes>
      <segment>
        <source>Hello</source>
      </segment>
    </unit>
  </file>
</xliff>
"""
        store = xliff2.Xliff2File.parsestring(xliff2_content)
        unit = store.units[0]
        assert unit.getnotes() == "Shown on the start page."
        assert unit.getnotes(origin="description") == "Shown on the start page."

        unit.addnote("Added note", origin="translator")
        assert unit.getnotes() == "Shown on the start page.\nAdded note"
        assert bytes(store).decode() == xliff2_content.decode().replace(
            "</note>\n",
            '</note>\n        <note category="translator">Added note</note>\n',
        )

        unit.removenotes(origin="translator")
        assert bytes(store) == xliff2_content

        unit.removenotes()
        assert not unit.getnotes()
        assert (
            bytes(store).decode()
            == """<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="de">
  <file id="f1">
    <unit id="greeting">
      <segment>
        <source>Hello</source>
      </segment>
    </unit>
  </file>
</xliff>
"""
        )

    def test_add_note_after_extensions(self) -> None:
        """Test that new notes follow extensions and precede original data."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" xmlns:mda="urn:oasis:names:tc:xliff:metadata:2.0" version="2.0" srcLang="en" trgLang="de">
  <file id="f1">
    <unit id="greeting">
      <mda:metadata>
        <mda:metaGroup>
          <mda:meta type="screen">start</mda:meta>
        </mda:metaGroup>
      </mda:metadata>
      <originalData>
        <data id="d1">&lt;br/&gt;</data>
      </originalData>
      <segment>
        <source>Hello</source>
      </segment>
    </unit>
  </file>
</xliff>
"""
        store = xliff2.Xliff2File.parsestring(xliff2_content)
        store.units[0].addnote("Added note")
        assert bytes(store).decode() == xliff2_content.decode().replace(
            "      <originalData>\n",
            "      <notes>\n"
            "        <note>Added note</note>\n"
            "      </notes>\n"
            "      <originalData>\n",
        )

        store.units[0].removenotes()
        assert bytes(store) == xliff2_content

    def test_notes_shared_by_segments(self) -> None:
        """Test that all segments of a unit share its notes."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="de">
  <file id="f1">
    <unit id="greeting">
      <segment id="s1">
        <source>Hello.</source>
      </segment>
      <segment id="s2">
        <source>Welcome.</source>
      </segment>
    </unit>
  </file>
</xliff>
"""
        store = xliff2.Xliff2File.parsestring(xliff2_content)
        store.units[1].addnote("Applies to the whole unit")
        assert store.units[0].getnotes() == "Applies to the whole unit"
        assert store.units[1].getnotes() == "Applies to the whole unit"
        assert bytes(store).decode() == xliff2_content.decode().replace(
            '      <segment id="s1">\n',
            "      <notes>\n"
            "        <note>Applies to the whole unit</note>\n"
            "      </notes>\n"
            '      <segment id="s1">\n',
        )

    @pytest.mark.parametrize(
        "copy_unit",
        [xliff2.Xliff2Unit.copy, xliff2.Xliff2Unit.buildfromunit],
        ids=["copy", "buildfromunit"],
    )
    @pytest.mark.parametrize(
        ("source_namespace", "destination_namespace"),
        [
            (xliff2.Xliff2File.namespace, xliff2.Xliff2File.namespace),
            (ALTERNATE_NAMESPACE, ALTERNATE_NAMESPACE),
            (ALTERNATE_NAMESPACE, xliff2.Xliff2File.namespace),
            (xliff2.Xliff2File.namespace, ALTERNATE_NAMESPACE),
        ],
        ids=["default", "alternate", "to-default", "to-alternate"],
    )
    def test_copy_preserves_parsed_unit_notes(
        self,
        copy_unit: Callable[[xliff2.Xliff2Unit], xliff2.Xliff2Unit],
        source_namespace: str,
        destination_namespace: str,
    ) -> None:
        """Keep shared notes and their attributes when exporting a copied segment."""
        xliff2_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="{source_namespace}" version="2.0" srcLang="en" trgLang="de">
  <file id="f1">
    <unit id="greeting">
      <notes>
        <note id="n1" category="description" appliesTo="source" priority="2">Shared note</note>
      </notes>
      <segment id="s1">
        <source>Hello.</source>
      </segment>
      <segment id="s2">
        <source>Welcome.</source>
        <target>Willkommen.</target>
      </segment>
    </unit>
  </file>
</xliff>
""".encode()
        store = xliff2.Xliff2File.parsestring(xliff2_content)
        copied = copy_unit(store.units[1])
        assert copied.source == "Welcome."
        assert copied.target == "Willkommen."
        assert copied.getnotes(origin="description") == "Shared note"
        copied.setid("copy::s2")
        destination = xliff2.Xliff2File.parsestring(
            f'<xliff xmlns="{destination_namespace}" version="2.0" srcLang="en" trgLang="de">'
            '<file id="f1"/></xliff>'
        )
        destination.addunit(copied)

        reparsed_store = xliff2.Xliff2File.parsestring(bytes(destination))
        assert len(reparsed_store.units) == 1
        reparsed = reparsed_store.units[0]
        assert reparsed.getunitelement().tag == reparsed.namespaced("unit")
        assert reparsed.getid() == "copy::s2"
        assert reparsed.source == "Welcome."
        assert reparsed.target == "Willkommen."
        assert reparsed.getnotes(origin="description") == "Shared note"
        note = reparsed.getunitelement().find(
            f"{reparsed.namespaced('notes')}/{reparsed.namespaced('note')}"
        )
        assert note is not None
        assert dict(note.attrib) == {
            "id": "n1",
            "category": "description",
            "appliesTo": "source",
            "priority": "2",
        }

        copied.removenotes()
        assert not copied.getnotes()
        assert bytes(store) == xliff2_content

    def test_add_unit_with_note(self) -> None:
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="fr">
  <file id="f1">
  </file>
</xliff>
"""
        store = xliff2.Xliff2File.parsestring(xliff2_content)
        unit = self.StoreClass.UnitClass("source")
        unit.addnote("Note")
        store.addunit(unit)
        assert (
            bytes(store).decode()
            == """<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="fr">
  <file id="f1">
    <unit>
      <notes>
        <note>Note</note>
      </notes>
      <segment xml:space="preserve"><source>source</source>
      </segment>
    </unit>
  </file>
</xliff>
"""
        )

    def test_add_unit_with_note_in_alternate_namespace(self) -> None:
        store = xliff2.Xliff2File.parsestring(
            f'<xliff xmlns="{ALTERNATE_NAMESPACE}" version="2.0" srcLang="en">'
            '<file id="f1"/></xliff>'
        )
        unit = self.StoreClass.UnitClass("source")
        unit.addnote("Note")
        store.addunit(unit)
        unit.setid("new")

        reparsed = xliff2.Xliff2File.parsestring(bytes(store))
        assert len(reparsed.units) == 1
        unit = reparsed.units[0]
        assert unit.getid() == "new"
        assert unit.source == "source"
        assert unit.getnotes() == "Note"
        unit_element = unit.getunitelement()
        assert unit_element.tag == unit.namespaced("unit")
        assert [child.tag for child in unit_element] == [
            unit.namespaced("notes"),
            unit.namespaced("segment"),
        ]

    def test_notes_inside_segment(self) -> None:
        """Test notes that earlier versions wrote inside the segment."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="de">
  <file id="f1">
    <unit id="greeting">
      <notes>
        <note>Unit note</note>
      </notes>
      <segment>
        <source>Hello</source>
        <notes>
          <note>Segment note</note>
        </notes>
      </segment>
    </unit>
  </file>
</xliff>
"""
        store = xliff2.Xliff2File.parsestring(xliff2_content)
        unit = store.units[0]
        assert unit.getnotes() == "Unit note\nSegment note"

        copied = unit.copy()
        unit.removenotes()
        assert not unit.getnotes()
        assert copied.getnotes() == "Unit note\nSegment note"
        assert (
            bytes(store).decode()
            == """<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="de">
  <file id="f1">
    <unit id="greeting">
      <segment>
        <source>Hello</source>
      </segment>
    </unit>
  </file>
</xliff>
"""
        )

    def test_states(self) -> None:
        """Test that segments without IDs get auto-generated IDs."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="fr">
  <file id="f1">
    <unit id="unit1">
      <segment>
        <source>First segment without ID</source>
        <target>Premier segment sans ID</target>
      </segment>
      <segment state="translated">
        <source>Second segment without ID</source>
        <target>Deuxieme segment sans ID</target>
      </segment>
      <segment state="final">
        <source>Third segment without ID</source>
        <target>Troisieme segment sans ID</target>
      </segment>
      <segment state="initial">
        <source>Fourth segment without ID</source>
        <target>Vierieme segment sans ID</target>
      </segment>
      <segment state="reviewed">
        <source>Sixth segment without ID</source>
        <target>Seirieme segment sans ID</target>
      </segment>
    </unit>
  </file>
</xliff>
"""
        xliff2file = xliff2.Xliff2File.parsestring(xliff2_content)

        # Should expose 3 separate units with auto-generated segment IDs
        assert len(xliff2file.units) == 5

        # Check auto-generated IDs (seg1, seg2, seg3)
        assert not xliff2file.units[0].isapproved()
        assert xliff2file.units[0].istranslated()
        assert not xliff2file.units[0].isfuzzy()
        assert not xliff2file.units[1].isapproved()
        assert xliff2file.units[1].istranslated()
        assert not xliff2file.units[1].isfuzzy()
        assert xliff2file.units[2].isapproved()
        assert xliff2file.units[2].istranslated()
        assert not xliff2file.units[2].isfuzzy()
        assert not xliff2file.units[3].isapproved()
        assert not xliff2file.units[3].istranslated()
        assert xliff2file.units[3].isfuzzy()
        assert xliff2file.units[4].isapproved()
        assert xliff2file.units[4].istranslated()
        assert not xliff2file.units[4].isfuzzy()

        for unit in xliff2file.units[1:]:
            unit.markfuzzy(False)
            assert not unit.isfuzzy()
            assert unit.istranslated()
            assert not unit.isapproved()
        assert bytes(xliff2file).decode() != xliff2_content.decode()
        for unit in xliff2file.units[1:]:
            unit.markfuzzy(True)
            assert unit.isfuzzy()
            assert not unit.istranslated()
            assert not unit.isapproved()
        assert bytes(xliff2file).decode() != xliff2_content.decode()
        for unit in xliff2file.units[1:]:
            unit.marktranslated()
            assert not unit.isfuzzy()
            assert unit.istranslated()
            assert not unit.isapproved()
        assert bytes(xliff2file).decode() != xliff2_content.decode()
        for unit in xliff2file.units[1:]:
            unit.markapproved(False)
            assert not unit.isfuzzy()
            assert unit.istranslated()
            assert not unit.isapproved()
        assert bytes(xliff2file).decode() != xliff2_content.decode()
        for unit in xliff2file.units[1:]:
            unit.markapproved(True)
            assert not unit.isfuzzy()
            assert unit.istranslated()
            assert unit.isapproved()
        assert bytes(xliff2file).decode() != xliff2_content.decode()

        xliff2file.units[1].marktranslated()
        xliff2file.units[2].markapproved()
        xliff2file.units[3].markfuzzy()
        xliff2file.units[4].markapproved()

        assert bytes(xliff2file).decode() == xliff2_content.decode().replace(
            "final", "reviewed"
        )

    def test_xliff2_rejects_xliff1_files(self) -> None:
        """Test that XLIFF 2.0 parser rejects XLIFF 1.x files with a clear error."""
        # Test XLIFF 1.1
        xliff11_content = b"""<?xml version="1.0" encoding="utf-8"?>
<xliff version="1.1" xmlns="urn:oasis:names:tc:xliff:document:1.1">
    <file original="test.txt" source-language="en" datatype="plaintext">
        <body>
            <trans-unit id="1">
                <source>Hello</source>
                <target>Hola</target>
            </trans-unit>
        </body>
    </file>
</xliff>"""
        with pytest.raises(ValueError) as exc_info:
            xliff2.Xliff2File.parsestring(xliff11_content)
        assert "XLIFF 1" in str(exc_info.value)
        assert "version='1.1'" in str(exc_info.value)
        assert "xliff.xlifffile" in str(exc_info.value)

        # Test XLIFF 1.2
        xliff12_content = b"""<?xml version="1.0" encoding="utf-8"?>
<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2">
    <file original="test.txt" source-language="en" datatype="plaintext">
        <body>
            <trans-unit id="1">
                <source>Hello</source>
                <target>Hola</target>
            </trans-unit>
        </body>
    </file>
</xliff>"""
        with pytest.raises(ValueError) as exc_info:
            xliff2.Xliff2File.parsestring(xliff12_content)
        assert "XLIFF 1" in str(exc_info.value)
        assert "version='1.2'" in str(exc_info.value)
        assert "xliff.xlifffile" in str(exc_info.value)

    def test_xliff2_rejects_xliff1_files_without_version(self) -> None:
        """Test that XLIFF 2.0 parser rejects XLIFF 1.x files without version attribute."""
        # Test XLIFF 1.1 without version
        xliff11_no_version = b"""<?xml version="1.0" encoding="utf-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:1.1">
    <file original="test.txt" source-language="en" datatype="plaintext">
        <body>
            <trans-unit id="1">
                <source>Hello</source>
                <target>Hola</target>
            </trans-unit>
        </body>
    </file>
</xliff>"""
        with pytest.raises(ValueError) as exc_info:
            xliff2.Xliff2File.parsestring(xliff11_no_version)
        assert "XLIFF 1" in str(exc_info.value)
        assert "namespace" in str(exc_info.value)
        assert "xliff.xlifffile" in str(exc_info.value)

        # Test XLIFF 1.2 without version
        xliff12_no_version = b"""<?xml version="1.0" encoding="utf-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:1.2">
    <file original="test.txt" source-language="en" datatype="plaintext">
        <body>
            <trans-unit id="1">
                <source>Hello</source>
                <target>Hola</target>
            </trans-unit>
        </body>
    </file>
</xliff>"""
        with pytest.raises(ValueError) as exc_info:
            xliff2.Xliff2File.parsestring(xliff12_no_version)
        assert "XLIFF 1" in str(exc_info.value)
        assert "namespace" in str(exc_info.value)
        assert "xliff.xlifffile" in str(exc_info.value)

    def test_removeunit_removes_empty_unit_element(self) -> None:
        """Removing the sole segment removes the enclosing <unit> and its notes."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="de">
  <file id="f1">
    <unit id="greeting">
      <notes>
        <note category="description">Shown on the start page.</note>
      </notes>
      <segment>
        <source>Hello</source>
        <target>Hallo</target>
      </segment>
    </unit>
    <unit id="farewell">
      <segment>
        <source>Bye</source>
        <target>Tschuess</target>
      </segment>
    </unit>
  </file>
</xliff>
"""
        store = xliff2.Xliff2File.parsestring(xliff2_content)
        removed = store.units[0]
        store.removeunit(removed)

        assert len(store.units) == 1
        assert (
            bytes(store).decode()
            == """<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="de">
  <file id="f1">
    <unit id="farewell">
      <segment>
        <source>Bye</source>
        <target>Tschuess</target>
      </segment>
    </unit>
  </file>
</xliff>
"""
        )
        # Re-adding the detached unit preserves its id and notes without duplicate <unit>.
        assert removed.getid() == "greeting"
        assert removed.getnotes(origin="description") == "Shown on the start page."
        other = xliff2.Xliff2File()
        other.addunit(removed)
        reloaded = xliff2.Xliff2File.parsestring(bytes(other))
        assert reloaded.units[0].getid() == "greeting"
        assert reloaded.units[0].getnotes(origin="description") == (
            "Shown on the start page."
        )

    def test_removeunit_multi_segment_and_ignorable(self) -> None:
        """Keep <unit> while another segment remains; remove it after the last segment."""
        xliff2_content = b"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" srcLang="en" trgLang="fr">
  <file id="f1">
    <group id="g1">
      <unit id="u1">
        <notes>
          <note>Shared note</note>
        </notes>
        <segment id="s1">
          <source>First.</source>
        </segment>
        <ignorable>
          <source> </source>
        </ignorable>
        <segment id="s2">
          <source>Second.</source>
        </segment>
      </unit>
    </group>
  </file>
</xliff>
"""
        store = xliff2.Xliff2File.parsestring(xliff2_content)
        assert len(store.units) == 2

        store.removeunit(store.units[0])
        after_first = bytes(store).decode()
        assert '<unit id="u1">' in after_first
        assert "<note>Shared note</note>" in after_first
        assert '<segment id="s1">' not in after_first
        assert '<segment id="s2">' in after_first

        store.removeunit(store.units[0])
        after_second = bytes(store).decode()
        assert '<unit id="u1">' not in after_second
        assert "<note>Shared note</note>" not in after_second
        assert "<ignorable>" not in after_second
        assert '<group id="g1"' in after_second

    def test_removeunit_allows_reusing_unit_id(self) -> None:
        """Removing a unit and adding one with the same ID produces a single <unit>."""
        store = xliff2.Xliff2File()
        first = store.addsourceunit("Old text")
        first.setid("u1")
        store.removeunit(first)

        replacement = store.addsourceunit("New text")
        replacement.setid("u1")

        output = bytes(store).decode()
        assert output.count('id="u1"') == 1
        reloaded = xliff2.Xliff2File.parsestring(bytes(store))
        assert len(reloaded.units) == 1
        assert reloaded.units[0].getid() == "u1"
        assert reloaded.units[0].source == "New text"

    def test_removeunit_keeps_equal_unit(self) -> None:
        """Removing one of two units with the same text keeps the other one."""
        store = xliff2.Xliff2File()
        first = store.addsourceunit("Same")
        first.setid("u1")
        second = store.addsourceunit("Same")
        second.setid("u2")

        store.removeunit(second)

        assert store.units == [first]
        assert store.units[0] is first
        output = bytes(store).decode()
        assert '<unit id="u1">' in output
        assert '<unit id="u2">' not in output

    def test_removeunit_updates_auto_segment_id_and_rejects_foreign_unit(self) -> None:
        """Removing an unnamed segment updates remaining IDs; foreign units raise ValueError."""
        xliff2_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<xliff xmlns="{ALTERNATE_NAMESPACE}" version="2.0" srcLang="en">
  <file id="f1">
    <unit id="u1">
      <segment>
        <source>First.</source>
      </segment>
      <segment>
        <source>Second.</source>
      </segment>
    </unit>
  </file>
</xliff>
""".encode()
        store = xliff2.Xliff2File.parsestring(xliff2_content)
        assert store.findid("u1::segment-1") is store.units[0]
        assert store.findid("u1::segment-2") is store.units[1]

        before = bytes(store)
        other = xliff2.Xliff2File()
        # The second unit is equal to one in the store, but is not the same object.
        for source in ("Foreign", "First."):
            foreign = other.addsourceunit(source)
            foreign.setid("u1")
            with pytest.raises(ValueError, match="not in list"):
                store.removeunit(foreign)
            assert foreign in other.units
        assert len(store.units) == 2
        assert bytes(store) == before

        store.removeunit(store.units[0])
        assert store.findid("u1::segment-1") is None
        assert store.findid("u1") is store.units[0]

        store.removeunit(store.units[0])
        assert b"<unit" not in bytes(store)
