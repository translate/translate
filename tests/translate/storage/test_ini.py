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
