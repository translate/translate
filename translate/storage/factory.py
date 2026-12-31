#
# Copyright 2006-2010 Zuza Software Foundation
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

"""factory methods to build real storage objects that conform to base.py."""

from __future__ import annotations

import os
from functools import lru_cache
from importlib import import_module
from typing import BinaryIO

from translate.storage.base import ParseError, TranslationStore, limit_parsed_units

# TODO: Monolingual formats (with template?)

decompressclass = {
    "gz": ("gzip", "GzipFile"),
    "bz2": ("bz2", "BZ2File"),
}


class _LimitedReader:
    """Bound bytes returned by a compressed stream's read method."""

    def __init__(self, stream: BinaryIO, limit: int) -> None:
        if limit < 0:
            raise ValueError("decompressed byte limit must be nonnegative")
        self.stream = stream
        self.limit = limit
        self.total = 0

    def read(self, size: int = -1) -> bytes:
        available = self.limit - self.total + 1
        data = self.stream.read(min(size, available) if size >= 0 else available)
        self.total += len(data)
        if self.total > self.limit:
            raise ParseError(
                f"decompressed file exceeds the {self.limit} byte extraction limit"
            )
        return data

    def __getattr__(self, name: str):
        return getattr(self.stream, name)


_classes_str = {
    "csv": ("csvl10n", "csvfile"),
    "tab": ("omegat", "OmegaTFileTab"),
    "utf8": ("omegat", "OmegaTFile"),
    "po": ("po", "pofile"),
    "pot": ("po", "pofile"),
    "mo": ("mo", "mofile"),
    "gmo": ("mo", "mofile"),
    "qm": ("qm", "qmfile"),
    "lang": ("mozilla_lang", "LangStore"),
    "utx": ("utx", "UtxFile"),
    "_wftm": ("wordfast", "WordfastTMFile"),
    "_trados_txt_tm": ("trados", "TradosTxtTmFile"),
    "catkeys": ("catkeys", "CatkeysFile"),
    "qph": ("qph", "QphFile"),
    "tbx": ("tbx", "tbxfile"),
    "tmx": ("tmx", "tmxfile"),
    "ts": ("ts2", "tsfile"),
    "xliff": ("xliff", "Xliff1File"),
    "xlf": ("xliff", "Xliff1File"),
    "sdlxliff": ("xliff", "Xliff1File"),
    "ftl": ("fluent", "FluentFile"),
    "toml": ("toml", "TOMLFile"),
    "wxl": ("wxl", "WxlFile"),
}
###  XXX:  if you add anything here, you must also add it to translate.storage.

"""Dictionary of file extensions and the names of their associated class.

Used for dynamic lazy loading of modules.
_ext is a pseudo extension, that is their is no real extension by that name.
"""


def _examine_txt(storefile):
    """Determine the true filetype for a .txt file."""
    if isinstance(storefile, str) and os.path.exists(storefile):
        storefile = open(storefile, "rb")
    try:
        start = storefile.read(600)
    except AttributeError:
        raise ValueError("Need to read object to determine type") from None
    # Some encoding magic for Wordfast
    # pylint: disable-next=import-outside-toplevel
    from translate.storage import wordfast  # ruff:ignore[import-outside-top-level]

    encoding = wordfast.detect_encoding(start)
    start = start.decode(encoding)
    if "%Wordfast TM" in start:
        pseudo_extension = "_wftm"
    elif "<RTF Preamble>" in start:
        pseudo_extension = "_trados_txt_tm"
    else:
        raise ValueError("Failed to guess file type.")
    storefile.seek(0)
    return pseudo_extension


_hiddenclasses = {"txt": _examine_txt}


def _is_wordfast(content: bytes) -> bool:
    """Detect Wordfast content using its supported encodings."""
    # pylint: disable-next=import-outside-toplevel
    from translate.storage import wordfast  # ruff:ignore[import-outside-top-level]

    try:
        return "%Wordfast TM" in content.decode(wordfast.detect_encoding(content))
    except UnicodeDecodeError:
        return False


def _guess_extension(storefile):
    """
    Guesses the type of a file object by looking at the first few
    characters.  The return value is a file extension.
    """
    start = storefile.read(600)
    if b"<xliff " in start:
        extension = "xlf"
    elif b'msgid "' in start:
        extension = "po"
    elif _is_wordfast(start):
        extension = "txt"
    elif b"<!DOCTYPE TS>" in start:
        extension = "ts"
    elif b"<tmx " in start:
        extension = "tmx"
    elif b"#UTX" in start:
        extension = "utx"
    else:
        raise ValueError("Failed to guess file type.")
    storefile.seek(0)
    return extension


def _get_root(handle):
    """Read a file up to its root element, None if there is no well-formed one."""
    # pylint: disable-next=import-outside-toplevel
    from lxml import etree  # ruff:ignore[import-outside-top-level]

    # pylint: disable-next=import-outside-toplevel
    from translate.misc.xml_helpers import (  # ruff:ignore[import-outside-top-level]
        get_safe_xml_pull_parser,
    )

    parser = get_safe_xml_pull_parser(("start",))
    try:
        while chunk := handle.read(1000):
            parser.feed(chunk)
            for _event, element in parser.read_events():
                return element
    except etree.XMLSyntaxError:
        pass
    return None


def _peek_root(storefile, decomp=None, max_decompressed_bytes=None):
    """Get the root element of a file without consuming a file object."""
    if isinstance(storefile, str):
        if not os.path.isfile(storefile):
            return None
        opener = import_class(*decompressclass[decomp]) if decomp else open
        with opener(storefile, "rb") as handle:
            if decomp and max_decompressed_bytes is not None:
                return _get_root(_LimitedReader(handle, max_decompressed_bytes))
            return _get_root(handle)
    if decomp:
        return None
    position = storefile.tell()
    try:
        return _get_root(storefile)
    finally:
        storefile.seek(position)


def _is_xliff2(storefile, decomp=None, max_decompressed_bytes=None) -> bool:
    """Check whether an XLIFF file declares version 2.x on its root element."""
    try:
        root = _peek_root(storefile, decomp, max_decompressed_bytes)
    except (AttributeError, OSError, ValueError):
        return False
    if root is None:
        return False
    # The same rule as Xliff1File uses to refuse a file
    version = root.get("version", "")
    return version.startswith("2.") or (
        not version and ":2." in root.nsmap.get(None, "")
    )


def _get_dummy_name(storefile) -> str:
    """
    Provides a dummy name for a file object without a name attribute, by
    guessing the file type.
    """
    return f"dummy.{_guess_extension(storefile)}"


def _get_name(storefile):
    """Returns the filename."""
    if storefile is None:
        raise ValueError(
            "This method cannot magically produce a filename when given None as input."
        )
    if not isinstance(storefile, str):
        if not hasattr(storefile, "name"):
            storefilename = _get_dummy_name(storefile)
        else:
            storefilename = storefile.name
    else:
        storefilename = storefile
    return storefilename


@lru_cache(maxsize=128)
def import_class(module_name, class_name, prefix=None):
    if prefix:
        module_name = f"{prefix}.{module_name}"
    module = import_module(module_name)
    return getattr(module, class_name)


def getclass(
    storefile,
    localfiletype=None,
    ignore=None,
    classes=None,
    classes_str=None,
    hiddenclasses=None,
    *,
    max_decompressed_bytes: int | None = None,
):
    """
    Factory that returns the applicable class for the type of file
    presented.  Specify ignore to ignore some part at the back of the name
    (like .gz).
    """
    storefilename = _get_name(storefile)
    if classes_str is None:
        classes_str = _classes_str
    if hiddenclasses is None:
        hiddenclasses = _hiddenclasses
    if ignore and storefilename.endswith(ignore):
        storefilename = storefilename[: -len(ignore)]
    ext = localfiletype
    decomp = None
    if ext is None:
        root, ext = os.path.splitext(storefilename)
        ext = ext[len(os.path.extsep) :].lower()
        if ext in decompressclass:
            decomp = ext
            root, ext = os.path.splitext(root)
            ext = ext[len(os.path.extsep) :].lower()
        if ext in hiddenclasses:
            guesserfn = hiddenclasses[ext]
            if decomp:
                file = import_class(*decompressclass[decomp])
                ext = guesserfn(file(storefile))
            else:
                ext = guesserfn(storefile)
    try:
        # we prefer classes (if given) since that is the older API that Pootle uses
        if classes:
            storeclass = classes[ext]
        else:
            storeclass = import_class(*classes_str[ext], "translate.storage")
    except KeyError:
        raise ValueError(f"Unknown filetype ({storefilename})") from None
    # XLIFF 1.x and 2.x share the file extensions, pick the parser by content
    if (
        not classes
        and classes_str.get(ext) == ("xliff", "Xliff1File")
        and _is_xliff2(storefile, decomp, max_decompressed_bytes)
    ):
        storeclass = import_class("xliff2", "Xliff2File", "translate.storage")
    return storeclass


def getobject(
    storefile: str | TranslationStore | BinaryIO,
    localfiletype: str | None = None,
    ignore: str | None = None,
    classes: dict | None = None,
    classes_str: dict | None = None,
    hiddenclasses: dict | None = None,
    *,
    max_decompressed_bytes: int | None = None,
    max_units: int | None = None,
) -> TranslationStore:
    """
    Factory that returns a usable object for the type of file presented.
    :param storefile: File object or file name.

    Specify ignore to ignore some part at the back of the name (like .gz).
    """
    if isinstance(storefile, TranslationStore):
        return storefile
    if classes_str is None:
        classes_str = _classes_str
    if hiddenclasses is None:
        hiddenclasses = _hiddenclasses
    if isinstance(storefile, str) and (
        os.path.isdir(storefile) or storefile.endswith(os.path.sep)
    ):
        raise ValueError(
            f'Cannot process directory "{storefile}" as a translation storage object. '
            "Please specify a path to a supported file instead."
        )
    storefilename = _get_name(storefile)
    storeclass = getclass(
        storefile,
        localfiletype,
        ignore,
        classes=classes,
        classes_str=classes_str,
        hiddenclasses=hiddenclasses,
        max_decompressed_bytes=max_decompressed_bytes,
    )
    if os.path.exists(storefilename) or not getattr(storefile, "closed", True):
        _name, ext = os.path.splitext(storefilename)
        ext = ext[len(os.path.extsep) :].lower()
        parse_source = storefile
        compressed_source = None
        if ext in decompressclass:
            file = import_class(*decompressclass[ext])
            compressed_source = file(storefilename)
            parse_source = compressed_source
            if max_decompressed_bytes is not None:
                parse_source = _LimitedReader(parse_source, max_decompressed_bytes)
        try:
            with limit_parsed_units(max_units):
                store = storeclass.parsefile(parse_source)
        finally:
            if compressed_source is not None:
                compressed_source.close()
    else:
        store = storeclass()
        store.filename = storefilename
    return store


supported = [
    (
        "Gettext PO file",
        ["po", "pot"],
        [
            "text/x-gettext-catalog",
            "text/x-gettext-translation",
            "text/x-po",
            "text/x-pot",
        ],
    ),
    (
        "XLIFF Translation File",
        ["xlf", "xliff", "sdlxliff"],
        ["application/x-xliff", "application/x-xliff+xml"],
    ),
    (
        "Gettext MO file",
        ["mo", "gmo"],
        ["application/x-gettext-catalog", "application/x-mo"],
    ),
    ("Qt .qm file", ["qm"], ["application/x-qm"]),
    ("TBX Glossary", ["tbx"], ["application/x-tbx"]),
    ("TMX Translation Memory", ["tmx"], ["application/x-tmx"]),
    ("Qt Linguist Translation File", ["ts"], ["application/x-linguist"]),
    ("Qt Phrase Book", ["qph"], ["application/x-qph"]),
    ("OmegaT Glossary", ["utf8", "tab"], ["application/x-omegat-glossary"]),
    ("UTX Dictionary", ["utx"], ["text/x-utx"]),
    ("Haiku catkeys file", ["catkeys"], ["application/x-catkeys"]),
    ("Fluent file", ["ftl"], []),
    ("WiX Localization File", ["wxl"], ["text/xml"]),
]


def supported_files() -> list[tuple[str, list[str], list[str]]]:
    """
    Returns data about all supported files.

    :return: list of type that include (name, extensions, mimetypes)
    """
    return supported[:]
