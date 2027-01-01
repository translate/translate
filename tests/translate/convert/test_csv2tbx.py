from io import BytesIO

import pytest

from translate.convert import csv2tbx
from translate.misc.xml_helpers import getXMLlang
from translate.storage import tbx

from . import test_convert


def test_convertcsv_encoding() -> None:
    """Decode CSV input using the requested encoding."""
    content = "source,target\ntest,zkouška sirén\n".encode("iso-8859-2")
    output = BytesIO()

    assert csv2tbx.convertcsv(BytesIO(content), output, None, charset="iso-8859-2") == 1

    result = tbx.tbxfile(BytesIO(output.getvalue()))
    assert len(result.units) == 1
    assert result.units[0].source == "test"
    assert result.units[0].target == "zkouška sirén"


def test_convertcsv_invalid_encoding() -> None:
    """Do not silently ignore an invalid CSV encoding."""
    with pytest.raises(LookupError):
        csv2tbx.convertcsv(
            BytesIO(b"source,target\ntest,translation\n"),
            BytesIO(),
            None,
            charset="not-a-codec",
        )


class TestCSV2TBXCommand(test_convert.TestConvertCommand):
    """Tests running actual csv2tbx commands on files."""

    convertmodule = csv2tbx
    defaultoptions = {"progress": "none"}

    expected_options = [
        "--encoding=ENCODING, --charset=ENCODING",
        "--columnorder=COLUMNORDER",
        "--delimiter=DELIMITER",
        "--source-language=LANG",
        "-l LANG, --language=LANG",
    ]

    def test_explicit_delimiter(self) -> None:
        self.create_testfile("terms.csv", 'source؛target\n"Room؛1"؛اتاق\nDoor؛در\n')
        self.run_command("terms.csv", "terms.tbx", delimiter="؛", charset="utf-8")
        result = tbx.tbxfile(BytesIO(self.read_testfile("terms.tbx")))
        assert [(unit.source, unit.target) for unit in result.units] == [
            ("Room؛1", "اتاق"),
            ("Door", "در"),
        ]

    @pytest.mark.parametrize("delimiter", ["", "||", "\n", "\r", "\0", '"'])
    def test_invalid_delimiter(self, delimiter, capsys) -> None:
        with pytest.raises(SystemExit) as exc:
            self.run_command(delimiter=delimiter)
        assert exc.value.code == 2
        assert "--delimiter requires one character" in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("options", "source", "target"),
        [
            ({}, "en", "xx"),
            ({"source_language": "fa"}, "fa", "xx"),
            ({"language": "fa-IR"}, "en", "fa-IR"),
            ({"source_language": "fa", "language": "en"}, "fa", "en"),
            ({"source_language": "x-test", "language": "fa-IR"}, "x-test", "fa-IR"),
            ({"language": "i-klingon"}, "en", "i-klingon"),
        ],
    )
    def test_languages(self, options, source, target) -> None:
        self.create_testfile(
            "terms.csv", 'source؛target؛notes\n"کتاب؛۱"؛Book؛Info\nدر؛؛Blank\n'
        )
        self.run_command(
            "terms.csv", "terms.tbx", delimiter="؛", charset="utf-8", **options
        )
        result = tbx.tbxfile(
            BytesIO(self.read_testfile("terms.tbx")),
            sourcelanguage=source,
            targetlanguage=target,
        )
        assert getXMLlang(result.document.getroot()) == source
        assert [(unit.source, unit.target) for unit in result.units] == [
            ("کتاب؛۱", "Book"),
            ("در", ""),
        ]
        for unit in result.units:
            assert [getXMLlang(node) for node in unit.getlanguageNodes()] == [
                source,
                target,
            ]
        assert result.units[0].getid() == "کتاب؛۱"
        assert result.units[0].getnotes() == "Info"

    @pytest.mark.parametrize(
        "language", ["", "fa IR", "fa--IR", "EN", "123", "a", "a-foo", "x", "i-madeup"]
    )
    def test_invalid_language(self, language, capsys) -> None:
        self.create_testfile("terms.csv", "source,target\nBook,کتاب\n")
        with pytest.raises(SystemExit) as exc:
            self.run_command("terms.csv", "terms.tbx", language=language)
        assert exc.value.code == 2
        assert "language" in capsys.readouterr().err

    @pytest.mark.parametrize("source_language", ["a", "a-foo", "x"])
    def test_invalid_source_language(self, source_language, capsys) -> None:
        self.create_testfile("terms.csv", "source,target\nBook,کتاب\n")
        with pytest.raises(SystemExit) as exc:
            self.run_command("terms.csv", "terms.tbx", source_language=source_language)
        assert exc.value.code == 2
        assert "language" in capsys.readouterr().err
