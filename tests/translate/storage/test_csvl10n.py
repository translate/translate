import csv
from io import BytesIO

import pytest

from translate.misc.multistring import multistring
from translate.storage import csvl10n

from . import test_base


class TestCSVUnit(test_base.TestTranslationUnit):
    UnitClass = csvl10n.csvunit


class TestCSV(test_base.TestTranslationStore):
    StoreClass = csvl10n.csvfile

    def parse_store(self, source, **kwargs):
        """Helper that parses source without requiring files."""
        return self.StoreClass(BytesIO(source), **kwargs)

    def test_singlequoting(self) -> None:
        """Tests round trip on single quoting at start of string."""
        store = self.StoreClass()
        unit1 = store.addsourceunit("Test 'String'")
        assert unit1.source == "Test 'String'"
        unit2 = store.addsourceunit("'Blessed' String")
        assert unit2.source == "'Blessed' String"
        unit3 = store.addsourceunit("'Quoted String'")
        assert unit3.source == "'Quoted String'"
        newstore = self.reparse(store)
        self.check_equality(store, newstore)
        assert store.units[2] == newstore.units[2]
        assert bytes(store) == bytes(newstore)

    def test_utf_8(self) -> None:
        store = self.parse_store("foo.c:1;test;zkouška sirén".encode())
        assert len(store.units) == 1
        assert store.units[0].source == "test"
        assert store.units[0].target == "zkouška sirén"

    def test_dialect(self) -> None:
        payload = '"location","source","target"\r\n"foo.c:1","test","zkouška sirén"\r\n'.encode()
        store = self.StoreClass()
        store.parse(payload)
        assert len(store.units) == 1
        assert store.units[0].source == "test"
        assert store.units[0].target == "zkouška sirén"

        store = self.StoreClass()
        store.parse(payload, dialect="excel")
        assert len(store.units) == 1
        assert store.units[0].source == "test"
        assert store.units[0].target == "zkouška sirén"

        store = self.StoreClass()
        store.parse(payload, dialect="unix")
        assert len(store.units) == 1
        assert store.units[0].source == "test"
        assert store.units[0].target == "zkouška sirén"

        store = self.StoreClass()
        store.parse(payload, dialect="default")
        assert len(store.units) == 1
        assert store.units[0].source == "test"
        assert store.units[0].target == "zkouška sirén"

    @pytest.mark.parametrize("form", ["name", "class", "instance", "registered"])
    @pytest.mark.parametrize("with_header", [True, False])
    def test_explicit_dialect_roundtrip(self, form, with_header) -> None:
        class Semicolon(csv.excel):
            delimiter = ";"
            quotechar = "'"
            quoting = csv.QUOTE_ALL

        name = "test-semicolon"
        csv.register_dialect(name, Semicolon)
        try:
            dialect = {
                "name": name,
                "class": Semicolon,
                "instance": Semicolon(),
                "registered": csv.get_dialect(name),
            }[form]
            head = b"source;target\r\n" if with_header else b""
            data = head + b"colour;barva\r\nsize;velikost\r\n"
            store = self.parse_store(
                data,
                dialect=dialect,
                fieldnames=["source", "target"],
                has_header=with_header,
            )
            target = "Café; menu\nChef's choice"
            store.units[0].target = target
            rendered = bytes(store)
            expected_header = b"'source';'target'\r\n" if with_header else b""
            assert rendered.startswith(expected_header + b"'colour';")
            reread = self.StoreClass(
                dialect=dialect,
                fieldnames=["source", "target"],
                has_header=with_header,
            )
            reread.parse(rendered)
            assert [(unit.source, unit.target) for unit in reread.units] == [
                ("colour", target),
                ("size", "velikost"),
            ]
        finally:
            csv.unregister_dialect(name)

    def test_explicit_unknown_dialect_raises(self) -> None:
        data = b"source,target\ncolour,barva\n"
        store = self.parse_store(data, dialect="excel")
        original = bytes(store)
        with pytest.raises(csv.Error, match="unknown dialect"):
            store.parse(data, dialect="missing-dialect")
        assert bytes(store) == original

    def test_explicit_dialect_roundtrips_cr_records(self) -> None:
        class CarriageReturn(csv.excel):
            lineterminator = "\r"
            quoting = csv.QUOTE_ALL

        data = b'"source","target"\r"Label","First\rSecond"\r'
        store = self.parse_store(data, dialect=CarriageReturn, has_header=True)
        assert store.units[0].target == "First\rSecond"
        assert bytes(store) == data

    def test_explicit_headerless_layout_keeps_first_record(self) -> None:
        data = b"source,target\r\nsize,velikost\r\n"
        store = self.parse_store(
            data, fieldnames=["source", "target"], dialect="excel", has_header=False
        )
        assert [(unit.source, unit.target) for unit in store.units] == [
            ("source", "target"),
            ("size", "velikost"),
        ]
        assert bytes(store) == data

    def test_explicit_header_keeps_data_that_matches_its_labels(self) -> None:
        data = b"source,target\r\nsource,target\r\nsize,velikost\r\n"
        store = self.StoreClass(dialect="excel")
        store.parse(data, has_header=True)
        assert [(unit.source, unit.target) for unit in store.units] == [
            ("source", "target"),
            ("size", "velikost"),
        ]
        assert bytes(store) == data

    def test_utf_8_sig(self) -> None:
        content = '"location";"source";"target"\r\n"foo.c:1";"test";"zkouška sirén"\r\n'.encode(
            "utf-8-sig"
        )
        store = self.parse_store(content)
        assert len(store.units) == 1
        assert store.units[0].source == "test"
        assert store.units[0].target == "zkouška sirén"
        assert bytes(store) == content

    def test_default(self) -> None:
        content = b"""ID,English
GENERAL@2|Notes,"cable, motor, switch"
*****END CALL*****|Ask,-"""
        store = self.parse_store(content)
        assert len(store.units) == 3
        assert store.units[0].location == "ID"
        assert store.units[0].source == "English"
        assert store.units[1].location == "GENERAL@2|Notes"
        assert store.units[1].source == "cable, motor, switch"
        assert store.units[2].location == "*****END CALL*****|Ask"
        assert store.units[2].source == "-"

    def test_location_is_parsed(self) -> None:
        """Tests that units with location are correctly parsed."""
        source = b'"65066","Ogre","Ogro"\n"65067","Ogra","Ogros"'
        store = self.parse_store(source)
        assert len(store.units) == 2
        unit1 = store.units[0]
        assert unit1.location == "65066"
        assert unit1.source == "Ogre"
        assert unit1.target == "Ogro"
        unit2 = store.units[1]
        assert unit2.location == "65067"
        assert unit2.source == "Ogra"
        assert unit2.target == "Ogros"
        assert unit1.getid() != unit2.getid()

    def test_context_is_parsed(self) -> None:
        """Tests that units with the same source are different based on context."""
        source = b'"context","source","target"\n"65066","Ogre","Ogro"\n"65067","Ogre","Ogros"'
        store = self.parse_store(source)
        assert len(store.units) == 2
        unit1 = store.units[0]
        assert unit1.context == "65066"
        assert unit1.source == "Ogre"
        assert unit1.target == "Ogro"
        unit2 = store.units[1]
        assert unit2.context == "65067"
        assert unit2.source == "Ogre"
        assert unit2.target == "Ogros"
        assert unit1.getid() != unit2.getid()

    def test_newline(self) -> None:
        content = b'"location";"source";"target"\r\n"foo.c:1";"test\\none";"other\\nanother"\r\n'
        store = self.parse_store(content)
        assert len(store.units) == 1
        assert store.units[0].source == "test\\none"
        assert store.units[0].target == "other\\nanother"
        assert bytes(store) == content

    def test_parse_sample(self) -> None:
        content = b'"location";"source";"target"\r\n"foo.c:1";"test\\none";"other\\nanother"\r\n'
        store = self.StoreClass()
        store.parse(content, sample_length=None)
        assert len(store.units) == 1
        assert store.units[0].source == "test\\none"
        assert store.units[0].target == "other\\nanother"
        assert bytes(store) == content

    def test_utf_8_detection(self) -> None:
        content = (
            """"location","source","target","id","fuzzy","context","translator_comments","developer_comments"\r\n"""
            """"","Second","秒","","False","00029.00002","","# Filter Order|IDE_ORDER_FILTER"\r\n"""
        )
        store = self.StoreClass()
        store.parse(content.encode())
        assert len(store.units) == 1
        assert store.units[0].source == "Second"
        assert store.units[0].target == "秒"
        assert bytes(store).decode() == content

    def test_encoding(self) -> None:
        content = "foo.c:1;test;zkouška sirén"
        store = self.parse_store(content.encode("utf-8"))
        assert len(store.units) == 1
        assert store.units[0].source == "test"
        assert store.units[0].target == "zkouška sirén"
        store = self.parse_store(content.encode("utf-8"), encoding="utf-8")
        assert len(store.units) == 1
        assert store.units[0].source == "test"
        assert store.units[0].target == "zkouška sirén"
        store = self.parse_store(content.encode("iso-8859-2"), encoding="iso-8859-2")
        assert len(store.units) == 1
        assert store.units[0].source == "test"
        assert store.units[0].target == "zkouška sirén"
        with pytest.raises(UnicodeDecodeError):
            self.parse_store(content.encode("iso-8859-2"), encoding="utf-8")

    @pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
    def test_encoding_detect_utf8(self, encoding) -> None:
        """Test that a short UTF-8 file is not read in another encoding."""
        content = (
            "source,target\n"
            "Yesterday,Eilen\n"
            "Select date,Valitse päivämäärä\n"
            "Delete all,Poista kaikki\n"
        )
        store = self.parse_store(content.encode(encoding))
        assert store.encoding == encoding
        assert [unit.target for unit in store.units] == [
            "Eilen",
            "Valitse päivämäärä",
            "Poista kaikki",
        ]
        # The values are written with quotes
        output = bytes(store).replace(b'"', b"")
        assert output == content.replace("\n", "\r\n").encode(encoding)

    def test_corrupt(self) -> None:
        store = self.StoreClass()
        with pytest.raises(ValueError):
            store.parse(b"PK\x03\x04\x14\x00\x06\x00\x08\x00\x00\x00!\x00b\xee\x9d")

    def test_encoding_save(self) -> None:
        content = '"foo.c:1";"test";"zkouška sirén"'
        # Use lines to avoid issues with newlines
        expected = [
            '"location";"source";"target"',
            '"foo.c:1";"test";"伐木"',
        ]
        store = self.parse_store(content.encode("utf-8"))
        assert len(store.units) == 1
        store.units[0].target = "伐木"
        assert bytes(store).decode().splitlines() == expected

        store = self.parse_store(content.encode("iso-8859-2"), encoding="iso-8859-2")
        assert len(store.units) == 1
        store.units[0].target = "伐木"
        with pytest.raises(UnicodeEncodeError):
            bytes(store)

        store = self.parse_store(content.encode("iso-8859-2"))
        assert len(store.units) == 1
        store.units[0].target = "伐木"
        assert bytes(store).decode().splitlines() == expected

    def test_monolingual_id_target(self) -> None:
        """Test monolingual CSV with id and target columns."""
        content = b'"id","target"\n"hello","Hola"\n"goodbye","Adios"'
        store = self.parse_store(content)
        assert len(store.units) == 2
        assert store.units[0].id == "hello"
        assert store.units[0].source == ""
        assert store.units[0].target == "Hola"
        assert store.units[1].id == "goodbye"
        assert store.units[1].source == ""
        assert store.units[1].target == "Adios"

    def test_monolingual_context_target(self) -> None:
        """Test monolingual CSV with context and target columns."""
        content = b'"context","target"\n"app.hello","Hola"\n"app.goodbye","Adios"'
        store = self.parse_store(content)
        assert len(store.units) == 2
        assert store.units[0].context == "app.hello"
        assert store.units[0].source == ""
        assert store.units[0].target == "Hola"
        assert store.units[1].context == "app.goodbye"
        assert store.units[1].source == ""
        assert store.units[1].target == "Adios"

    def test_monolingual_key_translation(self) -> None:
        """Test monolingual CSV with key (mapped to id) and translation (mapped to target)."""
        content = b'"key","translation"\n"hello_message","Hola"\n"bye_message","Adios"'
        store = self.parse_store(content)
        assert len(store.units) == 2
        assert store.units[0].id == "hello_message"
        assert store.units[0].source == ""
        assert store.units[0].target == "Hola"
        assert store.units[1].id == "bye_message"
        assert store.units[1].source == ""
        assert store.units[1].target == "Adios"

    def test_monolingual_roundtrip(self) -> None:
        """Test that monolingual CSV can be saved and loaded correctly."""
        content = b'"id","target"\n"hello","Hola"\n"goodbye","Adios"'
        store = self.parse_store(content)
        assert len(store.units) == 2

        # Modify a unit
        store.units[0].target = "Hello Spanish"

        # Roundtrip
        newstore = self.reparse(store)
        assert len(newstore.units) == 2
        assert newstore.units[0].id == "hello"
        assert newstore.units[0].target == "Hello Spanish"
        assert newstore.units[1].id == "goodbye"
        assert newstore.units[1].target == "Adios"

    def test_monolingual_context_roundtrip(self) -> None:
        """Test that monolingual CSV with context can be saved and loaded correctly."""
        content = b'"context","target"\n"app.hello","Hola"\n"app.goodbye","Adios"'
        store = self.parse_store(content)
        assert len(store.units) == 2

        # Modify a unit
        store.units[0].target = "Hello Application"

        # Roundtrip
        newstore = self.reparse(store)
        assert len(newstore.units) == 2
        assert newstore.units[0].context == "app.hello"
        assert newstore.units[0].target == "Hello Application"
        assert newstore.units[1].context == "app.goodbye"
        assert newstore.units[1].target == "Adios"

    def test_monolingual_id_context_roundtrip(self) -> None:
        """Test that monolingual CSV with both id and context can be saved and loaded correctly."""
        content = (
            b'"id","context","target"\n"msg1","app","Hello"\n"msg2","app","Goodbye"'
        )
        store = self.parse_store(content)
        assert len(store.units) == 2

        # Modify a unit
        store.units[0].target = "Hello World"

        # Roundtrip
        newstore = self.reparse(store)
        assert len(newstore.units) == 2
        assert newstore.units[0].id == "msg1"
        assert newstore.units[0].context == "app"
        assert newstore.units[0].target == "Hello World"
        assert newstore.units[1].id == "msg2"
        assert newstore.units[1].context == "app"
        assert newstore.units[1].target == "Goodbye"

    def test_monolingual_target_only_roundtrip(self) -> None:
        """Test that monolingual CSV with only target column can be saved and loaded correctly."""
        content = b'"target"\n"Translation 1"\n"Translation 2"'
        store = self.parse_store(content)
        assert len(store.units) == 2

        # Modify a unit
        store.units[0].target = "Updated Translation 1"

        # Roundtrip
        newstore = self.reparse(store)
        assert len(newstore.units) == 2
        assert newstore.units[0].target == "Updated Translation 1"
        assert newstore.units[1].target == "Translation 2"

    def test_spreadsheet_formula_prefixes_are_escaped_on_write(self) -> None:
        """Test that CSV output escapes formula-like values without mutating imports."""
        store = self.StoreClass(
            fieldnames=["context", "id", "source", "target"], escape_formulas=True
        )
        unit = store.addsourceunit("=SUM(1,1)")
        unit.target = "+cmd"
        unit.setcontext("@context")
        unit.id = "-id"

        csvsource = bytes(store).decode()

        assert '"\'@context"' in csvsource
        assert '"\'-id"' in csvsource
        assert '"\'=SUM(1,1)"' in csvsource
        assert '"\'+cmd"' in csvsource

        newstore = self.parse_store(csvsource.encode())
        assert len(newstore.units) == 1
        assert newstore.units[0].context == "'@context"
        assert newstore.units[0].id == "'-id"
        assert newstore.units[0].source == "'=SUM(1,1)"
        assert newstore.units[0].target == "'+cmd"

    def test_spreadsheet_formula_prefixes_are_preserved_by_default(self) -> None:
        """Test that default CSV serialization preserves formula-like values."""
        content = b'"source","target","id"\n"sometest1","@bump1","sometest1"\n'
        store = self.parse_store(content)

        assert bytes(store).decode() == (
            '"source","target","id"\r\n"sometest1","@bump1","sometest1"\r\n'
        )

    def test_multistring_with_empty_first_string_serializes(self) -> None:
        """Test that plural values with an empty first string can be written."""
        store = self.StoreClass(fieldnames=["source", "target"])
        unit = store.UnitClass()
        unit.source = multistring(
            ["", "Download apps using IPFS web endpoints: %1$d enabled"]
        )
        unit.target = multistring(["", "Downloaded %1$d apps"])
        store.addunit(unit)

        csvsource = bytes(store).decode()

        assert csvsource == '"source","target"\r\n"",""\r\n'

    def test_formula_like_prefixes_are_preserved_on_import(self) -> None:
        """Test that import keeps literal leading quote and backslash characters."""
        content = (
            b'"context","id","source","target"\n'
            b'"\'@context","\\-id","\'=SUM(1,1)","\\+cmd"'
        )
        store = self.parse_store(content)

        assert len(store.units) == 1
        assert store.units[0].context == "'@context"
        assert store.units[0].id == "\\-id"
        assert store.units[0].source == "'=SUM(1,1)"
        assert store.units[0].target == "\\+cmd"

    def test_non_string_values_serialize_without_crashing(self) -> None:
        """Test that non-string values are left to csv.DictWriter for serialization."""
        store = self.StoreClass(fieldnames=["id"])
        unit = self.StoreClass.UnitClass()
        unit.id = 123
        store.addunit(unit)

        assert bytes(store).decode() == '"id"\r\n"123"\r\n'

    def test_quote_nonnumeric_handling(self, monkeypatch) -> None:
        """Test that CSV files with QUOTE_NONNUMERIC dialect are handled correctly."""
        # Simulate a CSV that the sniffer might detect as QUOTE_NONNUMERIC
        # This happens when CSV files have unquoted numeric values
        # The test creates a dialect with QUOTE_NONNUMERIC to verify the fix
        content = b"location,source,target\ntest1,hello,hola\ntest2,world,mundo\n"

        # Monkey-patch csv.Sniffer to return a dialect with QUOTE_NONNUMERIC
        original_sniff = csv.Sniffer.sniff

        def patched_sniff(self, sample, delimiters=None):
            result = original_sniff(self, sample, delimiters)
            # Force QUOTE_NONNUMERIC to test the fix
            result.quoting = csv.QUOTE_NONNUMERIC
            return result

        monkeypatch.setattr(csv.Sniffer, "sniff", patched_sniff)

        # This should not raise ValueError about converting string to float
        store = self.parse_store(content)
        assert len(store.units) == 2
        assert store.units[0].location == "test1"
        assert store.units[0].source == "hello"
        assert store.units[0].target == "hola"
        assert store.units[1].location == "test2"
        assert store.units[1].source == "world"
        assert store.units[1].target == "mundo"

    def test_quote_nonnumeric_with_single_quotes(self, monkeypatch) -> None:
        """Test that CSV files with single quotes and QUOTE_NONNUMERIC are handled correctly."""
        # Test CSV with single quotes - ensure the fix doesn't break single-quoted CSVs
        content = b"'location','source','target'\n'test1','hello','hola'\n'test2','world','mundo'\n"

        # Monkey-patch csv.Sniffer to return a dialect with QUOTE_NONNUMERIC and single quotes
        original_sniff = csv.Sniffer.sniff

        def patched_sniff(self, sample, delimiters=None):
            result = original_sniff(self, sample, delimiters)
            # Force QUOTE_NONNUMERIC to test the fix with single quotes
            result.quoting = csv.QUOTE_NONNUMERIC
            # The sniffer should have detected single quotes as quotechar
            return result

        monkeypatch.setattr(csv.Sniffer, "sniff", patched_sniff)

        # This should not raise ValueError and should correctly parse single-quoted CSV
        store = self.parse_store(content)
        assert len(store.units) == 2
        assert store.units[0].location == "test1"
        assert store.units[0].source == "hello"
        assert store.units[0].target == "hola"
        assert store.units[1].location == "test2"
        assert store.units[1].source == "world"
        assert store.units[1].target == "mundo"

    def test_sniffer_error_uses_default_dialect(self, monkeypatch) -> None:
        """Sniffer failures should fall back to the default dialect and still parse."""

        def patched_sniff(self, sample, delimiters=None):
            raise csv.Error("could not determine delimiter")

        monkeypatch.setattr(csv.Sniffer, "sniff", patched_sniff)

        store = self.parse_store(
            b"location,source,target\ntest1,hello,hola\ntest2,world,mundo\n"
        )

        assert store.dialect == "default"
        assert len(store.units) == 2
        assert store.units[0].source == "hello"
        assert store.units[0].target == "hola"

    def test_line_number(self) -> None:
        """Test that line numbers are correctly tracked for CSV units."""
        source = b'"location","source","target"\n"foo.c:1","Hello","Bonjour"\n"bar.c:2","World","Monde"'
        store = self.parse_store(source)

        # First unit should be at line 2 (after header)
        assert store.units[0].line_number == 2

        # Second unit should be at line 3
        assert store.units[1].line_number == 3
