import os
from zipfile import ZipFile

import pytest

from translate.convert import odf2po, po2odf
from translate.misc.xml_helpers import parse_xml
from translate.storage import po

from . import test_convert


class TestPO2ODFCommand(test_convert.TestConvertCommand):
    """Tests running actual po2odf commands on files."""

    convertmodule = po2odf
    expected_options = [
        "-t TEMPLATE, --template=TEMPLATE",
    ]

    def test_convert(self) -> None:
        """Test basic PO to ODF conversion."""
        posource = """# Translation file
msgid ""
msgstr ""
"Content-Type: text/plain; charset=UTF-8\\n"

msgid "Hello, world!"
msgstr "Ahoj světe!"
"""
        self.create_testfile("simple.po", posource)
        self.run_command(
            i="simple.po",
            o="simple.odt",
            template=os.path.join(os.path.dirname(__file__), "test.odt"),
        )
        # Check that the output file was created
        assert os.path.exists(self.get_testfilename("simple.odt"))

    def test_convert_with_multiple_units(self) -> None:
        """Test PO to ODF conversion with multiple translation units."""
        posource = """# Translation file
msgid ""
msgstr ""
"Content-Type: text/plain; charset=UTF-8\\n"

msgid "First"
msgstr "První"

msgid "Second"
msgstr "Druhý"

msgid "Third"
msgstr "Třetí"
"""
        self.create_testfile("multi.po", posource)
        self.run_command(
            i="multi.po",
            o="multi.odt",
            template=os.path.join(os.path.dirname(__file__), "test.odt"),
        )
        # Check that the output file was created
        assert os.path.exists(self.get_testfilename("multi.odt"))

    @pytest.mark.parametrize(
        ("target", "expected"),
        [
            (
                'Vyzkoušejte <g id="0">weblate.org & partneři</g>!',
                ("Vyzkoušejte ", "weblate.org & partneři", "!"),
            ),
            ('<g id="0"> </g>', ("Try Weblate at ", "weblate.org", "!")),
            ('<g id="0"/>', (None, None, None)),
        ],
    )
    def test_odf2po_roundtrip_with_inline_placeable(self, target, expected) -> None:
        template = os.path.join(os.path.dirname(__file__), "test.odt")
        po_path = self.get_testfilename("roundtrip.po")
        odf2po.main([template, po_path, "--progress=none"])
        with open(po_path, "rb") as po_file:
            store = po.pofile(po_file)
        unit = next(
            unit for unit in store.units if unit.source.startswith("Try Weblate")
        )
        unit.sourcecomments.reverse()
        assert unit.getlocations()[0] == "content.xml"
        unit.source = unit.source.replace("Try Weblate", "Old headline")
        unit.target = target
        store.save()

        self.run_command(
            i="roundtrip.po",
            o="roundtrip.odt",
            template=template,
        )

        with ZipFile(self.get_testfilename("roundtrip.odt")) as archive:
            content = parse_xml(archive.read("content.xml"))
            (link,) = content.findall(
                ".//text:p/text:a[@xlink:href='https://demo.weblate.org/']",
                namespaces={
                    prefix: content.nsmap[prefix] for prefix in ("text", "xlink")
                },
            )
            paragraph = link.getparent()
            assert paragraph is not None
            assert (paragraph.text, link.text, link.tail) == expected
