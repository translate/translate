from __future__ import annotations

import struct
import zipfile
import zlib
from io import BytesIO

import pytest

from translate.misc import zipfile_helpers as helpers


def _archive(method: int, *members: bytes) -> BytesIO:
    result = BytesIO()
    with zipfile.ZipFile(result, "w", method) as archive:
        for index, data in enumerate(members):
            archive.writestr(str(index), data)
    return result


def _understate_last_member(source: BytesIO, prefix: bytes) -> None:
    # Make both headers agree, including the CRC of the visible prefix.
    data = source.getbuffer()
    for signature, offset in ((b"PK\x03\x04", 14), (b"PK\x01\x02", 16)):
        position = source.getvalue().rindex(signature) + offset
        struct.pack_into("<I", data, position, zlib.crc32(prefix))
        struct.pack_into("<I", data, position + 8, len(prefix))


@pytest.mark.parametrize("method", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
@pytest.mark.parametrize("prefix", [b"", b"abc"])
def test_understated_size(method, prefix, monkeypatch) -> None:
    source = _archive(method, prefix + b"x" * 10000)
    _understate_last_member(source, prefix)
    monkeypatch.setattr(helpers, "MAX_ARCHIVE_MEMBER_SIZE", len(prefix))
    with (
        zipfile.ZipFile(source) as archive,
        pytest.raises(ValueError, match="member '0' is too large"),
    ):
        helpers.read_archive_members(archive, archive.infolist())


def test_cumulative_expansion(monkeypatch) -> None:
    source = _archive(zipfile.ZIP_DEFLATED, b"abc", b"defgh")
    _understate_last_member(source, b"de")
    monkeypatch.setattr(helpers, "MAX_ARCHIVE_TOTAL_SIZE", 5)
    with (
        zipfile.ZipFile(source) as archive,
        pytest.raises(ValueError, match="members are too large"),
    ):
        helpers.read_archive_members(archive, archive.infolist())


@pytest.mark.parametrize("method", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
def test_exact_limits(method, monkeypatch) -> None:
    monkeypatch.setattr(helpers, "_CHUNK_SIZE", 7)
    monkeypatch.setattr(helpers, "MAX_ARCHIVE_MEMBER_SIZE", 140)
    monkeypatch.setattr(helpers, "MAX_ARCHIVE_TOTAL_SIZE", 142)
    source = _archive(method, b"a" * 140, b"bc", b"")
    with zipfile.ZipFile(source) as archive:
        assert helpers.read_archive_members(archive, archive.infolist()) == {
            "0": b"a" * 140,
            "1": b"bc",
            "2": b"",
        }


@pytest.mark.parametrize("method", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA, 93, 20, 99])
def test_unsupported_method(method) -> None:
    with zipfile.ZipFile(_archive(zipfile.ZIP_STORED, b"abc")) as archive:
        info = archive.getinfo("0")
        info.compress_type = method
        with pytest.raises(ValueError, match="unsupported compression"):
            helpers.read_archive_members(archive, [info])


def test_deflate_output_bound(monkeypatch) -> None:
    source = _archive(zipfile.ZIP_DEFLATED, b"a" * 100000)
    _understate_last_member(source, b"aaa")
    with zipfile.ZipFile(source) as archive:
        original_open = archive.open

        def checked_open(info):
            # Recent Python patch releases compare this with the local header.
            assert info.compress_type == zipfile.ZIP_DEFLATED
            return original_open(info)

        monkeypatch.setattr(archive, "open", checked_open)
        chunks = helpers._member_chunks(archive, archive.getinfo("0"))
        assert list(chunks) == [b"aaaa"]


@pytest.mark.parametrize("fault", ["crc", "truncated", "size", "encrypted"])
def test_invalid_member(fault) -> None:
    with zipfile.ZipFile(_archive(zipfile.ZIP_DEFLATED, b"abc")) as archive:
        info = archive.getinfo("0")
        if fault == "crc":
            info.CRC ^= 1
        elif fault == "truncated":
            info.compress_size -= 1
        elif fault == "size":
            info.file_size += 1
        else:
            info.flag_bits |= 1
        with pytest.raises(ValueError):
            helpers.read_archive_members(archive, [info])
