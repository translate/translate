#
# Copyright 2026 Zuza Software Foundation
#
# This file is part of translate.
#
# translate is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# translate is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, see <https://www.gnu.org/licenses/>.

from __future__ import annotations

import zipfile
import zlib
from io import BytesIO
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from translate.storage.extraction_limits import ExtractionBudget

MAX_ARCHIVE_MEMBER_SIZE = 64 * 1024 * 1024
MAX_ARCHIVE_TOTAL_SIZE = 128 * 1024 * 1024


def validate_archive_members(
    members: Iterable[zipfile.ZipInfo],
    *,
    validate_total_size: bool = True,
    budget: ExtractionBudget | None = None,
) -> list[zipfile.ZipInfo]:
    """Validate archive members before reading them into memory."""
    selected = [info for info in members if not info.is_dir()]
    if validate_total_size:
        total_size = sum(info.file_size for info in selected)
        if budget is not None and budget.max_archive_bytes is not None:
            budget.check_archive_bytes(total_size)
        elif total_size > MAX_ARCHIVE_TOTAL_SIZE:
            raise ValueError(
                f"archive members are too large after decompression: {total_size} bytes"
            )
    for info in selected:
        if info.file_size > MAX_ARCHIVE_MEMBER_SIZE:
            raise ValueError(
                f"archive member {info.filename!r} is too large after decompression: "
                f"{info.file_size} bytes"
            )
    return selected


_CHUNK_SIZE = 64 * 1024


def _member_chunks(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> Iterator[bytes]:
    """Yield at most one byte beyond the remaining allowance."""
    if info.flag_bits & 1:
        raise ValueError(f"encrypted archive member {info.filename!r}")
    if info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
        raise ValueError(
            f"unsupported compression for archive member {info.filename!r}"
        )

    limit = info.file_size
    with archive.open(info) as stream:
        if info.compress_type == zipfile.ZIP_STORED:
            while chunk := stream.read(_CHUNK_SIZE):
                yield chunk
            return

        # ZipFile.open checks the original method against the local header.
        # ZipExtFile.read truncates output to file_size, so use its bounded
        # compressed input reader and handle DEFLATE and the CRC ourselves.
        read_compressed = getattr(stream, "_read2", None)
        if read_compressed is None:
            raise ValueError("raw ZIP member input is unavailable")
        decoder = zlib.decompressobj(-zlib.MAX_WBITS)
        while not decoder.eof:
            data = decoder.unconsumed_tail or read_compressed(_CHUNK_SIZE)
            # Even with no input left, drain pending output with a bound.
            # flush() has no hard output limit.
            chunk = decoder.decompress(data, min(_CHUNK_SIZE, limit + 1))
            if not data and not chunk and not decoder.eof:
                raise ValueError(f"truncated archive member {info.filename!r}")
            yield chunk
            limit -= len(chunk)
            if limit < 0:
                return
        if decoder.unused_data or read_compressed(1):
            raise ValueError(f"trailing data in archive member {info.filename!r}")


class ArchiveReader:
    """Share a decompression budget across the members of one operation."""

    def __init__(
        self, archive: zipfile.ZipFile, *, budget: ExtractionBudget | None = None
    ) -> None:
        self.archive = archive
        self.budget = budget
        self.remaining = MAX_ARCHIVE_TOTAL_SIZE
        if budget is not None and budget.max_archive_bytes is not None:
            self.remaining = budget.max_archive_bytes

    def _check_size(self, info: zipfile.ZipInfo, size: int) -> None:
        if size > MAX_ARCHIVE_MEMBER_SIZE:
            raise ValueError(
                f"archive member {info.filename!r} is too large after decompression"
            )
        if size > self.remaining:
            if self.budget is not None and self.budget.max_archive_bytes is not None:
                consumed = self.budget.max_archive_bytes - self.remaining
                self.budget.check_archive_bytes(consumed + size)
            raise ValueError("archive members are too large after decompression")
        if size > info.file_size:
            raise ValueError(f"incorrect size for archive member {info.filename!r}")

    def read(self, info: zipfile.ZipInfo) -> bytes:
        self._check_size(info, info.file_size)
        if info.compress_type == zipfile.ZIP_STORED:
            # Stored data has no decoder. Its full extent is known before
            # ZipExtFile can truncate it to an understated file_size.
            self._check_size(info, info.compress_size)
        output = BytesIO()
        crc = 0
        try:
            # The declared size has passed both limits. Probe one byte
            # beyond it to detect a forged size even with a matching CRC.
            for chunk in _member_chunks(self.archive, info):
                self._check_size(info, output.tell() + len(chunk))
                output.write(chunk)
                crc = zlib.crc32(chunk, crc)
        except (EOFError, zlib.error, zipfile.BadZipFile, NotImplementedError) as error:
            raise ValueError(f"invalid archive member {info.filename!r}") from error
        if output.tell() != info.file_size or crc != info.CRC:
            raise ValueError(
                f"incorrect size or CRC for archive member {info.filename!r}"
            )
        self.remaining -= output.tell()
        return output.getvalue()


def read_archive_members(
    archive: zipfile.ZipFile,
    members: Iterable[zipfile.ZipInfo],
    *,
    validate_total_size: bool = True,
    budget: ExtractionBudget | None = None,
) -> dict[str, bytes]:
    """
    Read archive members after validating their uncompressed sizes.

    Only stored and DEFLATE members are supported. Disabling validate_total_size
    skips the metadata precheck only. Both limits always apply during decoding.
    """
    selected = validate_archive_members(
        members,
        validate_total_size=validate_total_size,
        budget=budget,
    )
    reader = ArchiveReader(archive, budget=budget)
    return {info.filename: reader.read(info) for info in selected}
