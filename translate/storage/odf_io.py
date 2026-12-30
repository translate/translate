#
# Copyright 2008, 2014 Zuza Software Foundation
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

import copy
import posixpath
import zipfile
from os import PathLike
from typing import IO, TYPE_CHECKING, Self
from urllib.parse import unquote, urlsplit

from lxml import etree

from translate.misc.xml_helpers import parse_xml
from translate.misc.zipfile_helpers import (
    ArchiveReader,
    validate_archive_members,
)
from translate.storage.extraction_limits import ExtractionBudget

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping

ZipInput = str | PathLike[str] | IO[bytes]

ODF_MEMBER_NAMES = ("content.xml", "styles.xml", "meta.xml")
ODF_MIMETYPE_PREFIX = "application/vnd.oasis.opendocument."
MANIFEST_NS = "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"
MANIFEST_FULL_PATH = f"{{{MANIFEST_NS}}}full-path"
MANIFEST_MEDIA_TYPE = f"{{{MANIFEST_NS}}}media-type"


def _normalise_member_path(path: str) -> str:
    """Return the ZIP member spelling used for a manifest path or reference."""
    path = unquote(urlsplit(path).path).removeprefix("./").rstrip("/")
    normalised = posixpath.normpath(path)
    return "" if normalised in {"", ".", "/"} else normalised.lstrip("/")


def _clone_info(info: zipfile.ZipInfo, *, stored: bool = False) -> zipfile.ZipInfo:
    cloned = copy.copy(info)
    if stored:
        cloned.compress_type = zipfile.ZIP_STORED
        cloned.extra = b""
    return cloned


class ODFPackage:
    """Reader and writer for the XML members of an ODF package."""

    def __init__(
        self, source: ZipInput, *, budget: ExtractionBudget | None = None
    ) -> None:
        self.archive = zipfile.ZipFile(source, "r")
        if budget is not None:
            try:
                budget.check_archive(self.archive.infolist())
            except Exception:
                self.archive.close()
                raise
        self._infos = {info.filename: info for info in self.archive.infolist()}
        self.budget = budget

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        self.archive.close()

    def _manifest_subdocuments(self, reader: ArchiveReader) -> list[str]:
        """Return embedded ODF directory names in manifest order."""
        info = self._infos.get("META-INF/manifest.xml")
        if info is None:
            return []

        if self.budget is not None:
            self.budget.check_xml_bytes(info.file_size)
        data = reader.read(info)
        if self.budget is not None:
            ExtractionBudget(max_elements=self.budget.max_elements).count_elements(data)
        manifest = parse_xml(data, collect_ids=False)
        result: list[str] = []
        for entry in manifest.iter(f"{{{MANIFEST_NS}}}file-entry"):
            media_type = entry.get(MANIFEST_MEDIA_TYPE, "")
            full_path = entry.get(MANIFEST_FULL_PATH, "")
            directory = _normalise_member_path(full_path)
            if (
                directory
                and full_path.endswith("/")
                and media_type.startswith(ODF_MIMETYPE_PREFIX)
                and any(
                    f"{directory}/{member}" in self._infos
                    for member in ("content.xml", "styles.xml")
                )
                and directory not in result
            ):
                result.append(directory)
        return result

    def _referenced_subdocuments(
        self, candidates: list[str], reader: ArchiveReader, scanned: dict[str, bytes]
    ) -> list[str]:
        """Order embedded documents by first reference in the main XML."""
        remaining = set(candidates)
        result: list[str] = []
        if not remaining:
            return result
        for member in ("content.xml", "styles.xml"):
            info = self._infos.get(member)
            if info is None:
                continue
            if self.budget is not None:
                self.budget.check_xml_bytes(info.file_size)
            data = scanned[member] = reader.read(info)
            if self.budget is not None:
                ExtractionBudget(max_elements=self.budget.max_elements).count_elements(
                    data
                )
            root = parse_xml(data, collect_ids=False)
            for element in root.iter():
                for attribute, value in element.attrib.items():
                    if etree.QName(attribute).localname != "href":
                        continue
                    referenced = _normalise_member_path(value)
                    if referenced in remaining:
                        remaining.remove(referenced)
                        result.append(referenced)
            if not remaining:
                break
        result.extend(candidate for candidate in candidates if candidate in remaining)
        return result

    def translatable_members(self) -> list[zipfile.ZipInfo]:
        """Return translatable XML members in stable document-reading order."""
        return self._translatable_members(
            ArchiveReader(self.archive, budget=self.budget), {}
        )

    def _translatable_members(
        self, reader: ArchiveReader, scanned: dict[str, bytes]
    ) -> list[zipfile.ZipInfo]:
        if not any(member in self._infos for member in ("content.xml", "styles.xml")):
            raise KeyError("ODF package has neither content.xml nor styles.xml")

        if self.budget is not None:
            for name in ("content.xml", "styles.xml"):
                if info := self._infos.get(name):
                    self.budget.check_xml_bytes(info.file_size)

        names: list[str] = []
        if "content.xml" in self._infos:
            names.append("content.xml")

        for directory in self._referenced_subdocuments(
            self._manifest_subdocuments(reader), reader, scanned
        ):
            names.extend(
                path
                for member in ODF_MEMBER_NAMES
                if (path := f"{directory}/{member}") in self._infos
            )

        names.extend(
            member for member in ("styles.xml", "meta.xml") if member in self._infos
        )
        return [self._infos[name] for name in names]

    def read_translatable_members(self) -> dict[str, bytes]:
        """Read and validate all translatable XML members."""
        reader = ArchiveReader(self.archive, budget=self.budget)
        scanned: dict[str, bytes] = {}
        members = self._translatable_members(reader, scanned)
        if self.budget is not None:
            self.budget.check_xml_bytes(sum(info.file_size for info in members))
        validate_archive_members(members, budget=self.budget)
        return {
            info.filename: scanned[info.filename]
            if info.filename in scanned
            else reader.read(info)
            for info in members
        }

    def write(self, target: ZipInput, replacements: Mapping[str, bytes]) -> None:
        """Copy the package to target, replacing selected members safely."""
        infos = self.archive.infolist()
        validate_archive_members(
            (info for info in infos if info.filename not in replacements),
            budget=self.budget,
        )
        with zipfile.ZipFile(target, "w") as output:
            _write_members(
                ArchiveReader(self.archive, budget=self.budget),
                output,
                infos,
                replacements,
                self._infos.get("mimetype"),
            )


def _write_members(
    reader: ArchiveReader,
    output: zipfile.ZipFile,
    infos: list[zipfile.ZipInfo],
    replacements: Mapping[str, bytes],
    mimetype: zipfile.ZipInfo | None,
) -> None:
    ordered = [info for info in infos if info.filename != "mimetype"]
    if mimetype is not None:
        ordered.insert(0, mimetype)
    output.comment = reader.archive.comment
    for info in ordered:
        if info.is_dir():
            data = b""
        elif info.filename in replacements:
            data = replacements[info.filename]
        else:
            data = reader.read(info)
        output.writestr(_clone_info(info, stored=info is mimetype), data)


def open_odf(
    filename: ZipInput, *, budget: ExtractionBudget | None = None
) -> dict[str, bytes]:
    with ODFPackage(filename, budget=budget) as package:
        return package.read_translatable_members()


def copy_odf(
    input_zip: zipfile.ZipFile,
    output_zip: zipfile.ZipFile,
    exclusion_list: Collection[str],
    *,
    budget: ExtractionBudget | None = None,
) -> zipfile.ZipFile:
    if budget is not None:
        budget.check_archive(input_zip.infolist())
    selected = [
        info for info in input_zip.infolist() if info.filename not in exclusion_list
    ]
    validate_archive_members(selected, budget=budget)
    mimetype = next(
        (info for info in selected if info.filename == "mimetype"),
        None,
    )
    _write_members(
        ArchiveReader(input_zip, budget=budget), output_zip, selected, {}, mimetype
    )
    return output_zip
