from io import BytesIO

from pytest import importorskip

from translate.convert import po2sub
from translate.storage import po, subtitles

from . import test_convert

importorskip("aeidon", exc_type=ImportError)


class TestPO2Sub:
    @staticmethod
    def merge2sub(subsource, posource):
        """Helper that merges po translations to subtitle source without requiring files."""
        inputfile = BytesIO(posource.encode())
        inputpo = po.pofile(inputfile)
        templatefile = BytesIO(subsource.encode())
        convertor = po2sub.po2sub(templatefile, inputpo)
        outputsub = convertor.convert_store()
        print(outputsub)
        return outputsub.decode("utf-8")

    def test_subrip(self) -> None:
        """Test SubRip or .srt files."""
        posource = """#: 00:00:20.000-->00:00:24.400
msgid "Altocumulus clouds occur between six thousand"
msgstr "Blah blah blah blah"

#: 00:00:24.600-->00:00:27.800
msgid "and twenty thousand feet above ground level."
msgstr "Koei koei koei koei"
"""
        subtemplate = """1
00:00:20,000 --> 00:00:24,400
Altocumulus clouds occur between six thousand

2
00:00:24,600 --> 00:00:27,800
and twenty thousand feet above ground level.
"""
        subexpected = """1
00:00:20,000 --> 00:00:24,400
Blah blah blah blah

2
00:00:24,600 --> 00:00:27,800
Koei koei koei koei

"""
        subfile = self.merge2sub(subtemplate, posource)
        print(subexpected)
        assert subfile == subexpected

    def test_encoding_override(self, monkeypatch) -> None:
        """Override incorrect subtitle encoding detection for input and output."""
        posource = """#: 00:00:20.000-->00:00:24.400
msgid "Source"
msgstr "L’été"
"""
        subtemplate = """1
00:00:20,000 --> 00:00:24,400
Source
"""
        input_file = BytesIO(posource.encode())
        template_file = BytesIO(subtemplate.encode())
        output_file = BytesIO()
        monkeypatch.setattr(subtitles, "detect", lambda _filename: "iso-8859-1")

        assert (
            po2sub.convertsub(
                input_file,
                output_file,
                template_file,
                encoding="utf-8",
            )
            == 1
        )
        assert "L’été" in output_file.getvalue().decode()


class TestPO2SubCommand(test_convert.TestConvertCommand, TestPO2Sub):
    """Tests running actual po2sub commands on files."""

    convertmodule = po2sub
    defaultoptions = {"progress": "none"}

    expected_options = [
        "-t TEMPLATE, --template=TEMPLATE",
        "--encoding=ENCODING",
        "--threshold=PERCENT",
        "--fuzzy",
        "--nofuzzy",
    ]

    def test_subrip_rejected_conversion_preserves_output(self, caplog) -> None:
        self.create_testfile(
            "input.po",
            "#: 00:00:01.000-->00:00:02.000\n"
            'msgid "Source"\n'
            'msgstr "00:00:03,000 --> 00:00:04,000"\n',
        )
        self.create_testfile(
            "template.srt", "1\n00:00:01,000 --> 00:00:02,000\nSource\n\n"
        )
        self.create_testfile("output.srt", "Existing output")

        self.run_command(input="input.po", template="template.srt", output="output.srt")

        assert self.read_testfile("output.srt") == b"Existing output"
        assert "contains a timing line" in caplog.text
