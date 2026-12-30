#
# Copyright 2014 Zuza Software Foundation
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
import zipfile
from os import PathLike
from typing import IO, TYPE_CHECKING, Literal

from translate.misc.zipfile_helpers import (
    ArchiveReader,
    read_archive_members,
    validate_archive_members,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator

    from lxml import etree

    from translate.storage.extraction_limits import ExtractionBudget

ZipInput = str | PathLike[str] | IO[bytes]

# Tags to be extracted as placeables (tags that are within translatable texts).
INLINE_ELEMENTS = [
    ("", "CharacterStyleRange"),
    ("", "Content"),
    # ('', 'Br'),
]


# Skipping one of these tags doesn't imply nested acceptable tags are not
# extracted.
NO_TRANSLATE_ELEMENTS = [
    ("http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging", "Story"),
    ("", "Story"),  # This is a different Story tag than the one above.
    ("", "StoryPreference"),
    ("", "InCopyExportOption"),
    # ('', 'ParagraphStyleRange'),
    # ('', 'CharacterStyleRange'),
    ("", "MetadataPacketPreference"),
    ("", "Contents"),  # Don't confuse with Content tag. This tag contains a
    # lot of CDATA we don't want to parse.
    ("", "Properties"),
    ("", "Leading"),
    ("", "AppliedFont"),
    ("", "TextFrame"),
    ("", "PathGeometry"),
    ("", "GeometryPathType"),
    ("", "PathPointArray"),
    ("", "PathPointType"),
    ("", "AnchoredObjectSetting"),
    ("", "TextFramePreference"),
    ("", "TextWrapPreference"),
    ("", "TextWrapOffset"),
    ("", "ContourOption"),
    ("", "EPS"),
    ("", "GraphicBounds"),
    ("", "Link"),
    ("", "ClippingPathSettings"),
    ("", "FrameFittingOption"),
    ("", "ObjectExportOption"),
    ("", "AltMetadataProperty"),
    ("", "ActualMetadataProperty"),
    ("", "TabList"),
    ("", "ListItem"),
    ("", "Alignment"),
    ("", "AlignmentCharacter"),
    ("", "Leader"),
    ("", "Position"),
    ("", "Rectangle"),
    # ('', 'Br'),
]


def open_idml(
    filename: ZipInput, *, budget: ExtractionBudget | None = None
) -> dict[str, bytes]:
    with zipfile.ZipFile(filename, "r") as z:
        if budget is not None:
            budget.check_archive(z.infolist())
        selected = [
            info for info in z.infolist() if info.filename.startswith("Stories/")
        ]
        if budget is not None:
            budget.check_xml_bytes(sum(info.file_size for info in selected))
        return read_archive_members(z, selected, budget=budget)


def iter_text_runs(
    filename: str, tree: etree._ElementTree
) -> Iterator[tuple[str, str, etree._Element, Literal["text", "tail"]]]:
    """Yield the PO context, source, node and field for each story text run."""
    visited_contents: set[etree._Element] = set()

    def iter_element_runs(
        element: etree._Element,
    ) -> Iterator[tuple[str, str, etree._Element, Literal["text", "tail"]]]:
        if element.tag == "Content":
            visited_contents.add(element)

        context = f"{filename}:{tree.getelementpath(element)}"
        if element.text and element.text.strip():
            yield f"{context}:0", element.text, element, "text"

        for index, child in enumerate(element, 1):
            # Recurse into actual inline elements in document order, skipping
            # metadata and instruction/comment bodies while keeping child tails.
            if isinstance(child.tag, str) and child.tag != "Properties":
                yield from iter_element_runs(child)
            if child.tail and child.tail.strip():
                yield f"{context}:{index}", child.tail, child, "tail"

    for content in tree.iter("Content"):
        if content in visited_contents:
            continue
        if next(content.iterancestors("ParagraphStyleRange"), None) is None:
            continue
        if next(content.iterancestors("Properties"), None) is not None:
            continue
        yield from iter_element_runs(content)


def copy_idml(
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
    reader = ArchiveReader(input_zip, budget=budget)
    output_zip.comment = input_zip.comment
    for info in selected:
        data = b"" if info.is_dir() else reader.read(info)
        output_zip.writestr(copy.copy(info), data)
    return output_zip
