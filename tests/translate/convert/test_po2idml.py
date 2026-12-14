import os
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

import pytest
from lxml import etree

from translate.convert import idml2po, po2idml
from translate.misc.xml_helpers import parse_xml
from translate.storage import po
from translate.storage.idml import INLINE_ELEMENTS, NO_TRANSLATE_ELEMENTS, open_idml
from translate.storage.xml_extract.extract import (
    IdMaker,
    ParseState,
    build_idml_store,
    make_postore_adder,
)
from translate.storage.xml_extract.generate import InvalidPOPlaceablesError

from . import test_convert


class TestPo2IDMLCommand(test_convert.TestConvertCommand):
    """Tests running actual po2idml commands on files."""

    convertmodule = po2idml
    expected_options = [
        "-t TEMPLATE, --template=TEMPLATE",
    ]

    def test_convert(self) -> None:
        posource = """
#: idPkg:Story[0]/%7B%7DStory[0]/%7B%7DXMLElement[0]/%7B%7DParagraphStyleRange[0]
#: Stories/Story_mainmainmainmainmainmainmainmainmainmainmainu188.xml
msgid "<g id=\"0\"><g id=\"1\">THE HEADLINE HERE</g></g>"
msgstr "<g id=\"0\"><g id=\"1\">TADY JE NADPIS</g></g>"
"""
        self.create_testfile("simple.po", posource)
        self.run_command(
            i="simple.po",
            o="simple.idml",
            template=os.path.join(os.path.dirname(__file__), "test.idml"),
        )


def test_plain_text_roundtrip(tmp_path: Path) -> None:
    story = b"""<idPkg:Story xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging">
    <Story>
      <ParagraphStyleRange>
        <CharacterStyleRange FontStyle="Bold">
          <Properties><AppliedFont>Example</AppliedFont></Properties>
          <Content>Text on path</Content><Br/>
        </CharacterStyleRange>
        <CharacterStyleRange FontStyle="Italic">
          <Content>Text on path</Content>
          <Content> A &amp; B <?ACE 18?> after </Content>
          <Content>   </Content><Content>Blank</Content><Content>Fuzzy</Content>
        </CharacterStyleRange>
      </ParagraphStyleRange>
    </Story>
    </idPkg:Story>"""
    template = BytesIO()
    filename = "Stories/Story_u1.xml"
    other = "Stories/Story_u2.xml"
    with ZipFile(template, "w") as archive:
        archive.writestr(filename, story)
        archive.writestr(other, story)

    catalog = tmp_path / "source.po"
    with catalog.open("wb") as output:
        idml2po.convert_idml(template, output, None)
    store = po.pofile.parsefile(str(catalog))
    units = [unit for unit in store.units if unit.source]
    assert [unit.source for unit in units] == [
        "Text on path",
        "Text on path",
        " A & B ",
        " after ",
        "Blank",
        "Fuzzy",
    ] * 2
    assert len({unit.getcontext() for unit in units}) == len(units)
    assert all(unit.getlocations() == [filename] for unit in units[:6])
    assert all(unit.getlocations() == [other] for unit in units[6:])

    units[0].target = "First & <second>"
    units[1].target = "Another path"
    units[2].target = " C & D "
    units[3].target = " <after> "
    units[4].target = "   "
    units[5].target = "Draft"
    units[5].markfuzzy()
    units[6].source = "Old text"
    units[6].target = "Stale"
    units[7].target = "Obsolete"
    units[7].makeobsolete()
    store.save()

    result = tmp_path / "translated.idml"
    with catalog.open("rb") as source, result.open("wb") as output:
        po2idml.convertpo(source, output, template)
    stories = open_idml(result)
    bold, italic = parse_xml(stories[filename]).iter("CharacterStyleRange")
    assert bold.get("FontStyle") == "Bold"
    assert bold.findtext("Properties/AppliedFont") == "Example"
    assert bold.findtext("Content") == "First & <second>"
    assert bold.find("Br") is not None
    assert italic.get("FontStyle") == "Italic"
    assert [node.text for node in italic] == [
        "Another path",
        " C & D ",
        "   ",
        "Blank",
        "Fuzzy",
    ]
    instruction = italic[1][0]
    assert isinstance(instruction, etree._ProcessingInstruction)
    assert instruction.target == "ACE"
    assert instruction.text == "18"
    assert instruction.tail == " <after> "
    assert etree.tostring(parse_xml(stories[other])) == etree.tostring(parse_xml(story))


def test_obsolete_contextual_po_units_excluded(tmp_path: Path) -> None:
    story = b"""<idPkg:Story xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging">
    <Story>
      <ParagraphStyleRange>
        <CharacterStyleRange FontStyle="Bold">
          <Content>Active text</Content>
        </CharacterStyleRange>
        <CharacterStyleRange FontStyle="Italic">
          <Content>Keep template</Content>
        </CharacterStyleRange>
      </ParagraphStyleRange>
    </Story>
    </idPkg:Story>"""
    filename = "Stories/Story_u1.xml"
    template = BytesIO()
    with ZipFile(template, "w") as archive:
        archive.writestr(filename, story)

    active_ctx = (
        f"{filename}:Story/ParagraphStyleRange/CharacterStyleRange[1]/Content:0"
    )
    obsolete_ctx = (
        f"{filename}:Story/ParagraphStyleRange/CharacterStyleRange[2]/Content:0"
    )
    catalog = tmp_path / "obsolete.po"
    catalog.write_text(
        f"#: {filename}\n"
        f'msgctxt "{active_ctx}"\n'
        'msgid "Active text"\n'
        'msgstr "Translated active"\n\n'
        f'#~ msgctxt "{active_ctx}"\n'
        '#~ msgid "Active text"\n'
        '#~ msgstr "Obsolete override"\n\n'
        f'#~ msgctxt "{obsolete_ctx}"\n'
        '#~ msgid "Keep template"\n'
        '#~ msgstr "Obsolete translation"\n',
        encoding="utf-8",
    )

    result = tmp_path / "translated.idml"
    with catalog.open("rb") as source, result.open("wb") as output:
        po2idml.convertpo(source, output, template)

    stories = open_idml(result)
    contents = [node.text for node in parse_xml(stories[filename]).iter("Content")]
    assert contents == ["Translated active", "Keep template"]


def legacy_catalog(filename: str, story: bytes) -> po.pofile:
    store = po.pofile()
    build_idml_store(
        BytesIO(story),
        store,
        ParseState(NO_TRANSLATE_ELEMENTS, INLINE_ELEMENTS),
        store_adder=make_postore_adder(store, IdMaker(), filename),
    )
    return store


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Fish & chips < special &amp; soup", "Fish & chips < special & soup"),
        (
            "<![CDATA[Fish & chips]]> and salt & pepper",
            "Fish & chips and salt & pepper",
        ),
        ("&#x010C;eský text", "Český text"),
        (" ", "THE HEADLINE HERE"),
    ],
)
def test_legacy_idml_translation_roundtrip(text: str, expected: str) -> None:
    template = Path(__file__).with_name("test.idml")
    stories = open_idml(template)
    filename = next(
        name for name, data in stories.items() if b"THE HEADLINE HERE" in data
    )
    store = legacy_catalog(filename, stories[filename])
    unit = next(unit for unit in store.units if "THE HEADLINE HERE" in unit.source)
    story_files = list(stories)

    unit.target = '<g id="0"><g id="1">Draft</g>'
    with pytest.raises(InvalidPOPlaceablesError, match=filename):
        po2idml.translate_idml(template, store, story_files)

    original_source = unit.source
    unit.target = original_source.replace("THE HEADLINE HERE", text)
    if not text.strip():
        unit.source = original_source.replace("THE HEADLINE HERE", "An older headline")
    translated = po2idml.translate_idml(template, store, story_files)[filename]
    assert any(node.text == expected for node in translated.iter("Content"))

    extracted = legacy_catalog(filename, etree.tostring(translated))
    expected_source = original_source.replace("THE HEADLINE HERE", escape(expected))
    assert any(result.source == expected_source for result in extracted.units)
