from io import BytesIO

import pytest

from translate.storage import subtitles

from . import test_monolingual


@pytest.mark.parametrize(
    ("store_class", "start", "end"),
    [
        (subtitles.SubRipFile, "00:00:01.000", "00:00:02.000"),
        (subtitles.MicroDVDFile, 25, 50),
        (subtitles.AdvSubStationAlphaFile, "00:00:01.000", "00:00:02.000"),
        (subtitles.SubStationAlphaFile, "00:00:01.000", "00:00:02.000"),
    ],
)
def test_cue_line_endings(store_class, start, end) -> None:
    store = store_class()
    translated = store.addsourceunit("Original text")
    translated.settime(start, end, 1)
    translated.target = "First\rSecond\r\nThird\nFourth"
    fallback = store.addsourceunit("Source\rFallback")
    fallback.settime(start, end, 1)
    fallback.target = ""
    if store_class in {subtitles.AdvSubStationAlphaFile, subtitles.SubStationAlphaFile}:
        translated.set_ssa_metadata(style="CustomStyle", name="Speaker", margin_l=12)

    content = bytes(store)
    assert b"\r" not in content
    if store_class is subtitles.SubRipFile:
        assert b"First\nSecond\nThird\nFourth" in content
    reloaded = subtitles.SubtitleFile(BytesIO(content))

    assert [unit.getid() for unit in reloaded.units] == [
        translated.getid(),
        fallback.getid(),
    ]
    assert [unit.source for unit in reloaded.units] == [
        "First\nSecond\nThird\nFourth",
        "Source\nFallback",
    ]
    assert translated.target == "First\rSecond\r\nThird\nFourth"
    assert fallback.source == "Source\rFallback"
    if store_class in {subtitles.AdvSubStationAlphaFile, subtitles.SubStationAlphaFile}:
        assert reloaded.units[0]._ssa_style == "CustomStyle"
        assert reloaded.units[0]._ssa_name == "Speaker"
        assert reloaded.units[0]._ssa_margin_l == 12


def test_subrip_removes_blank_lines() -> None:
    store = subtitles.SubRipFile()
    first = store.addsourceunit("First\r\n \t\r\n12:30:45 -> Later\n\nThird")
    first.settime("00:00:01.000", "00:00:02.000", 1)
    second = store.addsourceunit("Next cue")
    second.settime("00:00:03.000", "00:00:04.000", 1)

    reloaded = subtitles.SubRipFile(BytesIO(bytes(store)))

    assert [unit.getid() for unit in reloaded.units] == [first.getid(), second.getid()]
    assert [unit.source for unit in reloaded.units] == [
        "First\n12:30:45 -> Later\nThird",
        "Next cue",
    ]


@pytest.mark.parametrize(
    ("separator", "timing"),
    [
        ("\n", "00:00:03,000 --> 00:00:04,000"),
        ("\r\n \r\n", "  0:0:3.0-->0:0:4.0"),
    ],
)
def test_subrip_rejects_timing_lines(separator, timing) -> None:
    store = subtitles.SubRipFile()
    unit = store.addsourceunit(f"Cue text{separator}{timing}")
    unit.settime("00:00:01.000", "00:00:02.000", 1)
    unit.target = ""
    output = BytesIO()

    with pytest.raises(ValueError, match=r"SubRip cue .* contains a timing line"):
        store.serialize(output)

    assert output.getvalue() == b""


def test_subrip_rejected_save_preserves_destination(tmp_path) -> None:
    path = tmp_path / "sample.srt"
    original = b"1\n00:00:01,000 --> 00:00:02,000\nOriginal\n\n"
    path.write_bytes(original)
    store = subtitles.SubtitleFile(path)
    store.units[0].target = "00:00:03,000 --> 00:00:04,000"

    with pytest.raises(ValueError, match="contains a timing line"):
        store.save()
    assert path.read_bytes() == original

    with pytest.raises(ValueError, match="contains a timing line"):
        store.savefile(path)
    assert path.read_bytes() == original

    store.units[0].target = "Corrected"
    store.save()
    assert b"Corrected" in path.read_bytes()


class TestSubRipFile(test_monolingual.TestMonolingualStore):
    StoreClass = subtitles.SubRipFile

    def test_ordering(self) -> None:
        store = self.StoreClass()
        unit = store.UnitClass("Second")
        unit.settime("00:01:00.000", "00:01:01.000", 1)
        store.addunit(unit)
        unit = store.UnitClass("First")
        unit.settime("00:00:00.000", "00:00:01.000", 1)
        store.addunit(unit)
        content = bytes(store)

        newstore = self.StoreClass()
        newstore.parse(content)
        assert len(newstore.units) == 2
        assert newstore.units[0].source == "First"
        assert newstore.units[1].source == "Second"

    def test_file_like_input_uses_stream_content(self, tmp_path) -> None:
        subtitle_path = tmp_path / "sample.srt"
        subtitle_path.write_bytes(
            b"1\n00:00:00,000 --> 00:00:01,000\nFile\n\n",
        )

        input_stream = BytesIO(b"1\n00:00:00,000 --> 00:00:01,000\nStream\n\n")
        input_stream.name = str(subtitle_path)

        store = self.StoreClass(input_stream)

        assert len(store.units) == 1
        assert store.units[0].source == "Stream"
        assert store.filename == str(subtitle_path)

        store.save()

        assert b"Stream" in subtitle_path.read_bytes()


class TestSubtitleUnit(TestSubRipFile):
    UnitClass = subtitles.SubtitleUnit

    def test_note_sanity(self) -> None:
        unit = self.UnitClass("Test String")
        unit.settime("00:00:00.000", "00:00:01.500", 1.5)

        assert unit.getnotes() == "visible for 1.5 seconds"
        assert unit.getnotes(origin="developer") == "visible for 1.5 seconds"
        assert unit.getnotes(origin="translator") == ""


class TestMicroDVDFile(TestSubRipFile):
    StoreClass = subtitles.MicroDVDFile


class TestAdvSubStationAlphaFile(TestSubRipFile):
    StoreClass = subtitles.AdvSubStationAlphaFile

    def test_style_preservation(self) -> None:
        """Test that SSA/ASS style field is preserved during serialization."""
        # Create a test ASS file content with custom styles
        ass_content = b"""[Script Info]
Title: Test Subtitle
ScriptType: v4.00+

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CustomStyle,Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1
Style: Default,Arial,16,&H00FFFFFF,&H000088EE,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:09.25,0:00:12.64,CustomStyle,,0,0,0,,First line with custom style.
Dialogue: 0,0:00:15.00,0:00:18.00,Default,,0,0,0,,Second line with default style.
"""

        # Parse the content
        store = self.StoreClass()
        store.parse(ass_content)

        # Check that units have the correct style metadata
        assert len(store.units) == 2
        assert store.units[0]._ssa_style == "CustomStyle"
        assert store.units[1]._ssa_style == "Default"

        # Serialize and check that style is preserved
        serialized = bytes(store)
        serialized_str = serialized.decode("utf-8")

        # Verify CustomStyle is preserved in the dialogue lines
        assert "CustomStyle" in serialized_str
        # Check the dialogue line specifically has CustomStyle, not Default
        lines = serialized_str.split("\n")
        dialogue_lines = [line for line in lines if line.startswith("Dialogue:")]
        assert len(dialogue_lines) == 2
        assert "CustomStyle" in dialogue_lines[0]
        assert "First line with custom style." in dialogue_lines[0]


class TestSubStationAlphaFile(TestSubRipFile):
    StoreClass = subtitles.SubStationAlphaFile

    def test_style_preservation(self) -> None:
        """Test that SSA style field is preserved during serialization."""
        # Create a test SSA file content with custom styles
        ssa_content = b"""[Script Info]
Title: Test Subtitle
ScriptType: v4.00

[V4 Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, TertiaryColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, AlphaLevel, Encoding
Style: CustomStyle,Arial,20,16777215,65535,65535,0,-1,0,1,2,0,2,30,30,30,0,0
Style: Default,Arial,16,16777215,58862,16777215,0,-1,0,1,2,0,2,30,30,30,0,0

[Events]
Format: Marked, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: Marked=0,0:00:09.25,0:00:12.64,CustomStyle,,0,0,0,,First line with custom style.
Dialogue: Marked=0,0:00:15.00,0:00:18.00,Default,,0,0,0,,Second line with default style.
"""

        # Parse the content
        store = self.StoreClass()
        store.parse(ssa_content)

        # Check that units have the correct style metadata
        assert len(store.units) == 2
        assert store.units[0]._ssa_style == "CustomStyle"
        assert store.units[1]._ssa_style == "Default"

        # Serialize and check that style is preserved
        serialized = bytes(store)
        serialized_str = serialized.decode("utf-8")

        # Verify CustomStyle is preserved in the dialogue lines
        assert "CustomStyle" in serialized_str
        # Check the dialogue line specifically has CustomStyle, not Default
        lines = serialized_str.split("\n")
        dialogue_lines = [line for line in lines if line.startswith("Dialogue:")]
        assert len(dialogue_lines) == 2
        assert "CustomStyle" in dialogue_lines[0]
        assert "First line with custom style." in dialogue_lines[0]
