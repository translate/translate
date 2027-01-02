from io import BytesIO

import pytest

from translate.convert import android2po
from translate.storage import po

from . import test_convert


class TestAndroid2PO:
    @staticmethod
    def android2po(source, template=None):
        """Helper that converts android source to po source without requiring files."""
        inputfile = BytesIO(source.encode())
        templatefile = BytesIO(template.encode()) if template else None
        return android2po._convertandroid(inputfile, templatefile)

    def test_no_template_units(self) -> None:
        """Test that we can handle android with no template."""
        input_ = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="id">Multimedia tab</string>
</resources>"""

        poresult = self.android2po(input_)
        assert len(poresult.units) == 2
        assert poresult.units[1].source == "Multimedia tab"

    def test_template_units(self) -> None:
        """Test that we can handle android with template."""
        template = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="id">Multimedia tab</string>
</resources>"""
        input_ = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="id">Pestanya multimèdia</string>
</resources>"""

        poresult = self.android2po(input_, template)
        assert len(poresult.units) == 2
        assert poresult.units[1].source == "Multimedia tab"
        assert poresult.units[1].target == "Pestanya multimèdia"


class TestAndroid2POCommand(test_convert.TestConvertCommand, TestAndroid2PO):
    """Tests running actual android2po commands on files."""

    convertmodule = android2po

    expected_options = [
        "--duplicates",
        "-t TEMPLATE, --template=TEMPLATE",
    ]

    def test_convertandroid(self) -> None:
        content = """<?xml version="1.0" encoding="utf-8"?>
<resources>
<string name="id">Multimedia tab</string>
</resources>"""

        strings_file = "strings.xml"
        po_file = "en.po"
        self.create_testfile(strings_file, content)

        self.run_command(strings_file, po_file)
        content = self.open_testfile(po_file, "r").read().split("\n\n")[1]
        assert """msgid "Multimedia tab""" in content

    @pytest.mark.parametrize(
        ("language", "translations", "expected"),
        [
            pytest.param("de", {"one": "1", "other": "2"}, ["1", "2"], id="two"),
            pytest.param("ja", {"other": "1"}, ["1"], id="one"),
            pytest.param(
                "ru",
                {"one": "1", "few": "2", "many": "3", "other": "fraction"},
                ["1", "2", "3"],
                id="three",
            ),
            pytest.param(
                "ar",
                {
                    "zero": "1",
                    "one": "2",
                    "two": "3",
                    "few": "4",
                    "many": "5",
                    "other": "6",
                },
                ["1", "2", "3", "4", "5", "6"],
                id="six",
            ),
            pytest.param(
                "fr", {"one": "1", "other": "3"}, ["1", "", "3"], id="missing-many"
            ),
        ],
    )
    def test_plurals(self, language, translations, expected) -> None:
        """Test that all plural forms of the translation are kept."""

        def resources(forms) -> str:
            items = "".join(
                f'<item quantity="{quantity}">{text}</item>'
                for quantity, text in forms.items()
            )
            return f'<resources><plurals name="days">{items}</plurals></resources>'

        self.create_testfile(
            "values/strings.xml", resources({"one": "%d day", "other": "%d days"})
        )
        self.create_testfile(f"values-{language}/strings.xml", resources(translations))

        self.run_command(
            f"values-{language}/strings.xml", "out.po", template="values/strings.xml"
        )

        unit = po.pofile.parsestring(self.read_testfile("out.po")).units[1]
        assert unit.source.strings == ["%d day", "%d days"]
        assert unit.target.strings == expected
