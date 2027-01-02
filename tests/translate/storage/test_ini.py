import subprocess
import sys
from io import BytesIO, StringIO
from pathlib import Path

import pytest

from translate.storage import ini

from . import test_monolingual


def test_ini_import_preserves_iniparse_comment_rules() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            r"""
import importlib
from io import StringIO
from iniparse import INIConfig

def entries():
    config = INIConfig(StringIO("[section]\nremaining=value\n"))
    return list(config["section"])

before = entries()
importlib.import_module("translate.storage.ini")
assert entries() == before
""",
        ],
        check=True,
        timeout=10,
    )


class TestINIUnit(test_monolingual.TestMonolingualUnit):
    UnitClass = ini.iniunit


class TestINIStore(test_monolingual.TestMonolingualStore):
    StoreClass = ini.inifile

    @pytest.mark.parametrize("dialect", ["default", "inno"])
    @pytest.mark.parametrize(
        "key",
        [
            "[section]new\rkey",
            "[section]new\nkey",
            "[section]new\r\nkey",
            "[sec\rtion]new",
            "[sec\ntion]new",
            "[section]",
            "[section]%comment",
            "[section]#comment",
            "[section];comment",
            "[section]new=key",
            "[section]new:key",
            "[section] new",
            "[section]new ",
            "[section]__name__",
            "[DEFAULT]new",
            "",
        ],
    )
    def test_rejects_unrepresentable_keys(self, dialect: str, key: str) -> None:
        content = b"[section]\nexisting=keep\n"
        store = self.StoreClass(content, dialect=dialect)
        unit = store.units[0]

        with pytest.raises(ValueError, match="INI key"):
            unit.validate_id(key)
        with pytest.raises(ValueError, match="INI key"):
            unit.addlocation(key)
        with pytest.raises(ValueError, match="INI key"):
            unit.location = key

        assert unit.location == "[section]existing"
        assert bytes(store) == content

    @pytest.mark.parametrize("dialect", ["default", "inno"])
    def test_new_keys_round_trip(self, dialect: str) -> None:
        content = b"[section]\nexisting]key=keep\n"
        store = self.StoreClass(content, dialect=dialect)
        unit = store.addsourceunit("new")
        original_location = unit.location
        unit.validate_id("[Sekce]Příliš]Key")
        assert unit.location == original_location
        unit.location = "[Sekce]Příliš]Key"
        bare_unit = store.addsourceunit("bare")
        bare_unit.addlocation("Bare Key")

        output = bytes(store)
        assert output.startswith(content)
        reloaded = self.StoreClass(output, dialect=dialect)
        assert [(unit.location, unit.target) for unit in reloaded.units] == [
            ("[section]existing]key", "keep"),
            ("[Sekce]Příliš]Key", "new"),
            ("[default]Bare Key", "bare"),
        ]

    def test_preserves_parsed_key_that_fails_new_key_validation(self) -> None:
        content = b"[section]\nexisting\x01key=keep\n"
        store = self.StoreClass(content)
        unit = store.units[0]

        assert unit.location == "[section]existing\x01key"
        with pytest.raises(ValueError, match="invalid control character"):
            unit.validate_id(unit.location)
        assert bytes(store) == content

    @pytest.mark.parametrize("newline", [b"\n", b"\r\n"], ids=["lf", "crlf"])
    @pytest.mark.parametrize(
        ("dialect", "serialized_value"),
        [
            ("default", b"First line\n        Second line\n        Third line"),
            ("inno", b"First line%nSecond line%nThird line"),
        ],
        ids=["default", "inno"],
    )
    def test_normalizes_value_newlines(
        self, newline: bytes, dialect: str, serialized_value: bytes
    ) -> None:
        content = newline.join([b"[section]", b"edited=old", b"unrelated=keep", b""])
        store = self.StoreClass(content, dialect=dialect)
        target = "First line\rSecond line\r\nThird line"
        edited = store.units[0]
        edited.target = target
        added = store.addsourceunit(target)
        added.addlocation("[section]added")

        output = bytes(store)
        value = serialized_value.replace(b"\n", newline)
        assert output == newline.join(
            [
                b"[section]",
                b"edited=" + value,
                b"unrelated=keep",
                b"added = " + value,
                b"",
            ]
        )
        assert edited.target == added.target == target

        reloaded = self.StoreClass(output, dialect=dialect)
        normalized = "First line\nSecond line\nThird line"
        assert [(unit.location, unit.target) for unit in reloaded.units] == [
            ("[section]edited", normalized),
            ("[section]unrelated", "keep"),
            ("[section]added", normalized),
        ]

    def test_serialize(self) -> None:
        content = b"[default]\nkey=None"
        store = self.StoreClass()
        store.parse(content)
        out = BytesIO()
        store.serialize(out)

        assert out.getvalue() == content

    def test_rem(self) -> None:
        content = b"% first\n; second\n# third\n[default]\nremaining=None"
        store = self.StoreClass()
        store.parse(content)
        assert len(store.units) == 1
        out = BytesIO()
        store.serialize(out)

        assert out.getvalue() == content

    def test_modified_entry_preserves_crlf_from_bytes(self) -> None:
        content = b"[default]\r\n; comment\r\nkey=value\r\nother=keep\r\n"
        store = self.StoreClass()
        store.parse(content)
        store.units[0].target = "changed"

        out = BytesIO()
        store.serialize(out)

        assert out.getvalue() == (
            b"[default]\r\n; comment\r\nkey=changed\r\nother=keep\r\n"
        )

    def test_modified_entry_preserves_crlf_from_file(self, tmp_path: Path) -> None:
        content = b"[default]\r\n; comment\r\nkey=value\r\nother=keep\r\n"
        input_file = tmp_path / "crlf.ini"
        input_file.write_bytes(content)

        store = self.StoreClass(str(input_file))
        store.units[0].target = "changed"

        out = BytesIO()
        store.serialize(out)

        assert out.getvalue() == (
            b"[default]\r\n; comment\r\nkey=changed\r\nother=keep\r\n"
        )

    def test_text_stream_input_is_parsed_as_content(self) -> None:
        store = self.StoreClass()
        store.parse(StringIO("[default]\nkey=value\n"))

        assert len(store.units) == 1
        assert store.units[0].source == "value"

    def test_encoding(self) -> None:
        content = "[default]\nkey=zkouška sirén\n".encode("iso-8859-2")
        store = self.StoreClass(encoding="iso-8859-2")

        store.parse(content)

        assert store.units[0].source == "zkouška sirén"
        assert bytes(store) == content

    def test_new_entry_preserves_crlf(self) -> None:
        content = b"[default]\r\n; comment\r\nkey=value\r\n"
        store = self.StoreClass()
        store.parse(content)
        unit = ini.iniunit("new")
        unit.addlocation("[default]newkey")
        store.addunit(unit)

        out = BytesIO()
        store.serialize(out)

        assert out.getvalue() == (
            b"[default]\r\n; comment\r\nkey=value\r\nnewkey = new\r\n"
        )

    def test_modified_entry_preserves_lf(self) -> None:
        content = b"[default]\n; comment\nkey=value\nother=keep\n"
        store = self.StoreClass()
        store.parse(content)
        store.units[0].target = "changed"

        out = BytesIO()
        store.serialize(out)

        assert out.getvalue() == b"[default]\n; comment\nkey=changed\nother=keep\n"


def test_parse_cr_line_endings() -> None:
    store = ini.inifile(BytesIO(b"[Section]\rkey = value\r"))
    assert store.newline == "\r"
    assert [(unit.getlocations(), unit.source) for unit in store.units] == [
        (["[Section]key"], "value"),
    ]

    commented = ini.inifile(BytesIO(b"# comment\r[Section]\rkey = value\r"))
    assert commented.newline == "\r"
    assert [(unit.getlocations(), unit.source) for unit in commented.units] == [
        (["[Section]key"], "value"),
    ]

    commented.units[0].target = "updated"
    serialized = bytes(commented)
    assert b"\n" not in serialized
    assert b"\r" in serialized
    reloaded = ini.inifile(BytesIO(serialized))
    assert [(unit.getlocations(), unit.source) for unit in reloaded.units] == [
        (["[Section]key"], "updated"),
    ]
