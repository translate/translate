import os
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import pytest
from lxml import etree

from translate.convert import idml2po, po2idml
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
def test_idml_translation_roundtrip(tmp_path, text, expected) -> None:
    template = Path(__file__).with_name("test.idml")
    po_path = str(tmp_path / "source.po")
    idml2po.main([str(template), po_path, "--progress=none"])
    store = po.pofile.parsefile(po_path)
    unit = next(unit for unit in store.units if "THE HEADLINE HERE" in unit.source)
    filename = next(
        location for location in unit.getlocations() if location.startswith("Stories/")
    )
    story_files = list(open_idml(template))

    unit.target = '<g id="0"><g id="1">Draft</g>'
    with pytest.raises(InvalidPOPlaceablesError, match=filename):
        po2idml.translate_idml(template, store, story_files)

    original_source = unit.source
    unit.target = original_source.replace("THE HEADLINE HERE", text)
    if not text.strip():
        unit.source = original_source.replace("THE HEADLINE HERE", "An older headline")
    translated = po2idml.translate_idml(template, store, story_files)[filename]
    assert any(node.text == expected for node in translated.iter("Content"))

    extracted = po.pofile()
    build_idml_store(
        BytesIO(etree.tostring(translated)),
        extracted,
        ParseState(NO_TRANSLATE_ELEMENTS, INLINE_ELEMENTS),
        store_adder=make_postore_adder(extracted, IdMaker(), filename),
    )
    expected_source = original_source.replace("THE HEADLINE HERE", escape(expected))
    assert any(result.source == expected_source for result in extracted.units)
