from datetime import UTC, date, datetime, time
from io import BytesIO

import pytest

from translate.convert import po2toml
from translate.storage import toml


class TestPO2TOML:
    TargetStoreClass = toml.TOMLFile

    def po2toml(self, po_source, template_toml_source):
        """Helper to convert PO source to TOML."""
        po_file = BytesIO(po_source.encode())
        toml_file = BytesIO()
        template_file = BytesIO(template_toml_source.encode())
        result = po2toml.run_converter(
            po_file, toml_file, template_file, includefuzzy=False, outputthreshold=None
        )
        assert result == 1
        toml_file.seek(0)
        return self.TargetStoreClass(toml_file)

    def test_simple_convert(self) -> None:
        """Test converting a simple PO file to TOML."""
        template_source = """key1 = "Hello, world!"
key2 = "Goodbye, world!"
"""
        po_source = """
#: key1
msgid "Hello, world!"
msgstr "Hola, mundo!"

#: key2
msgid "Goodbye, world!"
msgstr "Adiós, mundo!"
"""
        toml_store = self.po2toml(po_source, template_source)
        assert len(toml_store.units) == 2
        assert toml_store.units[0].source == "Hola, mundo!"
        assert toml_store.units[1].source == "Adiós, mundo!"

    def test_nested_convert(self) -> None:
        """Test converting nested structures."""
        template_source = """[section]
key1 = "Nested value"

[section.subsection]
key2 = "Deeply nested"
"""
        po_source = """
#: section.key1
msgid "Nested value"
msgstr "Valor anidado"

#: section.subsection.key2
msgid "Deeply nested"
msgstr "Profundamente anidado"
"""
        toml_store = self.po2toml(po_source, template_source)
        assert len(toml_store.units) == 2
        assert toml_store.units[0].getid() == "section.key1"
        assert toml_store.units[0].source == "Valor anidado"
        assert toml_store.units[1].getid() == "section.subsection.key2"
        assert toml_store.units[1].source == "Profundamente anidado"

    def test_dates(self) -> None:
        """Test that dates and times of the template are kept."""
        template_source = """title = "Hello"
date = 2026-01-02

[event]
name = "Party"
start = 2026-01-02T10:00:00Z
opens = 08:30:00

[[posts]]
date = 2026-01-03
"""
        po_source = """
#: title
msgid "Hello"
msgstr "Ahoj"

#: event.name
msgid "Party"
msgstr "Oslava"
"""
        toml_store = self.po2toml(po_source, template_source)
        assert toml_store._original.unwrap() == {
            "title": "Ahoj",
            "date": date(2026, 1, 2),
            "event": {
                "name": "Oslava",
                "start": datetime(2026, 1, 2, 10, tzinfo=UTC),
                "opens": time(8, 30),
            },
            "posts": [{"date": date(2026, 1, 3)}],
        }

    def test_template_required(self) -> None:
        """Test that template is required."""
        po_source = """
#: key1
msgid "Hello"
msgstr "Hola"
"""
        with pytest.raises(ValueError):
            po2toml.run_converter(
                BytesIO(po_source.encode()), BytesIO(), None, False, None
            )

    def test_untranslated_uses_source(self) -> None:
        """Test that untranslated strings use source."""
        template_source = """key1 = "Hello"
key2 = "World"
"""
        po_source = """
#: key1
msgid "Hello"
msgstr "Hola"

#: key2
msgid "World"
msgstr ""
"""
        toml_store = self.po2toml(po_source, template_source)
        assert len(toml_store.units) == 2
        assert toml_store.units[0].source == "Hola"
        assert toml_store.units[1].source == "World"  # Uses source when not translated
