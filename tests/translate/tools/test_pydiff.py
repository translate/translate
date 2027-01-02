import sys
import time
from pathlib import Path

import pytest

from translate.tools import pydiff


def test_diff_reports_both_missing_files(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source"
    target = tmp_path / "target"
    monkeypatch.setattr(sys, "argv", ["pydiff", str(source), str(target)])

    pydiff.main()

    assert capsys.readouterr().out.splitlines() == [
        f"{source}: No such file or directory",
        f"{target}: No such file or directory",
    ]


@pytest.mark.parametrize(
    ("option", "missing_header", "change"),
    [("--unidirectional-new-file", "---", "+line"), ("-N", "+++", "-line")],
)
def test_diff_treats_missing_file_as_empty(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    option: str,
    missing_header: str,
    change: str,
) -> None:
    missing = tmp_path / "missing"
    existing = tmp_path / "existing"
    existing.write_text("line\n", encoding="utf-8")
    files = (missing, existing) if missing_header == "---" else (existing, missing)
    monkeypatch.setattr(sys, "argv", ["pydiff", option, *map(str, files)])

    pydiff.main()

    lines = capsys.readouterr().out.splitlines()
    assert f"{missing_header} {missing}\t{time.ctime(0)}" in lines
    assert lines[-1] == change


def test_directory_diff_sorts_and_deduplicates_filenames(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fromdir = tmp_path / "from"
    todir = tmp_path / "to"
    fromdir.mkdir()
    todir.mkdir()
    (fromdir / "zeta.txt").write_text("shared\n", encoding="utf-8")
    (fromdir / "alpha.txt").write_text("source only\n", encoding="utf-8")
    (todir / "zeta.txt").write_text("shared\n", encoding="utf-8")
    (todir / "middle.txt").write_text("target only\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["pydiff", "-s", str(fromdir), str(todir)])

    pydiff.main()

    assert capsys.readouterr().out.splitlines() == [
        f"Only in {fromdir}: alpha.txt",
        f"Only in {todir}: middle.txt",
        f"Files {fromdir / 'zeta.txt'} and {todir / 'zeta.txt'} are identical",
    ]
