#
# Copyright 2007 Zuza Software Foundation
#
# the function "serialize" was derived from Python v2.4
#       (Tools/i18n/msgfmt.py - function "generate"):
#   Written by Martin v. Löwis <loewis@informatik.hu-berlin.de>
#   Copyright (c) 2001, 2002, 2003, 2004, 2005, 2006 Python Software Foundation.
#   All rights reserved.
#   original license: Python Software Foundation (version 2)
#
#
# This file is part of translate.
#
# translate is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# translate is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, see <https://www.gnu.org/licenses/>.
#

"""
Module for parsing Gettext .mo files for translation.

The coding of .mo files was produced from `Gettext documentation
<https://www.gnu.org/software/gettext/manual/gettext.html#MO-Files>`_,
Pythons msgfmt.py and by observing and testing existing .mo files in the wild.

The hash algorithm is implemented for MO files, this should result in
faster access of the MO file.  The hash is optional for Gettext
and is not needed for reading or writing MO files, in this implementation
it is always on and does produce sometimes different results to Gettext
in very small files.
"""

from __future__ import annotations

import array
import codecs
import re
import struct

from translate.misc.multistring import multistring
from translate.storage import base, poheader

MO_MAGIC_NUMBER = 0x950412DE
_MAX_REFERENCED_BYTES_RATIO = 2
POT_HEADER = re.compile(r"^POT-Creation-Date:.*(\n|$)", re.IGNORECASE | re.MULTILINE)


def hashpjw(str_param):
    HASHWORDBITS = 32
    hval = 0
    for s in str_param:
        if not s:
            break
        hval <<= 4
        hval += s
        g = hval & 0xF << (HASHWORDBITS - 4)
        if g != 0:
            hval ^= g >> HASHWORDBITS - 8
            hval ^= g
    return hval


def get_next_prime_number(start):
    # find the smallest prime number that is greater or equal "start"
    # this is based on hash lib implementation in gettext

    def is_prime(num):
        # No even number and none less than 10 will be passed here
        divn = 3
        sq = divn * divn

        while sq < num and num % divn != 0:
            divn += 1
            sq += 4 * divn
            divn += 1

        return num % divn != 0

    # Make it definitely odd
    candidate = start | 1

    while not is_prime(candidate):
        candidate += 2

    return candidate


class mounit(base.TranslationUnit):
    """A class representing a .mo translation message."""

    def __init__(self, source=None, **kwargs) -> None:
        self.msgctxt = []
        self.msgidcomments = []
        super().__init__(source)

    def getcontext(self):
        """Get the message context."""
        # Still need to handle KDE comments
        if self.msgctxt is None:
            return None
        return "".join(self.msgctxt)

    def setcontext(self, context) -> None:
        self._invalidate_store_indexes()
        self.msgctxt = [context]

    def isheader(self) -> bool:
        """Is this a header entry?."""
        return not self.source

    def istranslatable(self):
        """Is this message translatable?."""
        return bool(self.source)


class mofile(poheader.poheader, base.TranslationStore):
    """A class representing a .mo file."""

    UnitClass = mounit
    Name = "Gettext MO file"
    Mimetypes = ["application/x-gettext-catalog", "application/x-mo"]
    Extensions = ["mo", "gmo"]
    _binary = True

    def __init__(self, inputfile=None, **kwargs) -> None:
        super().__init__(**kwargs)
        self._explicit_encoding = self._encoding
        self.filename = ""
        if inputfile is not None:
            self.parse(inputfile)

    @property
    def encoding(self):
        return super().encoding

    @encoding.setter
    def encoding(self, value) -> None:
        if value == "CHARSET" or value is None:
            return
        self._set_encoding_value(value)
        self._explicit_encoding = self._encoding

    def _set_encoding_value(self, value) -> None:
        # Update store encoding directly so header-detected charsets do not overwrite caller settings.
        setter = base.TranslationStore.encoding.fset
        assert setter is not None
        setter(self, value)

    def serialize(self, out) -> None:
        """Output a string representation of the MO data file."""
        # check the header of this file for the copyright note of this function

        def add_to_hash_table(string, i) -> None:
            hash_value = hashpjw(string)
            hash_cursor = hash_value % hash_size
            if hash_table[hash_cursor] != 0:
                increment = 1 + (hash_value % (hash_size - 2))
                while hash_table[hash_cursor] != 0:
                    hash_cursor += increment
                    if hash_cursor >= hash_size:
                        hash_cursor -= hash_size
            hash_table[hash_cursor] = i + 1

        def lst_encode(lst, join_char=b""):
            return join_char.join([i.encode("utf-8") for i in lst])

        # hash_size should be the smallest prime number that is greater
        # or equal (4 / 3 * N) - where N is the number of keys/units.
        # see gettext-0.17:gettext-tools/src/write-mo.c:406
        hash_size = get_next_prime_number((len(self.units) * 4) // 3)
        if hash_size <= 2:
            hash_size = 3
        MESSAGES = {}
        for unit in self.units:
            # If the unit is not translated, we should rather omit it entirely
            if not unit.istranslated():
                continue
            if isinstance(unit.source, multistring):
                source = lst_encode(unit.msgidcomments) + lst_encode(
                    unit.source.strings, b"\0"
                )
            else:
                source = lst_encode(unit.msgidcomments) + unit.source.encode("utf-8")
            if unit.msgctxt:
                source = lst_encode(unit.msgctxt) + b"\x04" + source
            if isinstance(unit.target, multistring):
                target = lst_encode(unit.target.strings, b"\0")
            elif unit.isheader():
                # Support for "reproducible builds": Delete information that
                # may vary between builds in the same conditions.
                target = POT_HEADER.sub("", unit.target).encode("utf-8")
            else:
                target = unit.target.encode("utf-8")
            if unit.target:
                MESSAGES[source] = target
        # using "I" works for 32- and 64-bit systems, but not for 16-bit!
        hash_table = array.array("I", [0] * hash_size)
        # the keys are sorted in the .mo file
        keys = sorted(MESSAGES.keys())
        # The header is 7 32-bit unsigned integers.
        keystart = 7 * 4 + 16 * len(keys) + hash_size * 4
        ids = b"\0".join([*keys, b""])
        valuestart = keystart + len(ids)
        koffsets = []
        voffsets = []
        str_parts = []
        id_size = str_size = 0
        for i, id in enumerate(keys):
            # For each string, we need size and file offset.  Each string is
            # NUL terminated; the NUL does not count into the size.
            # TODO: We don't do any encoding detection from the PO Header
            add_to_hash_table(id, i)
            string = MESSAGES[id]  # id already encoded for use as dictionary key
            id_length = len(id)
            str_length = len(string)
            koffsets.extend((id_length, id_size + keystart))
            voffsets.extend((str_length, str_size + valuestart))
            str_parts.append(string)
            id_size += id_length + 1
            str_size += str_length + 1
        str_parts.append(b"")
        strs = b"\0".join(str_parts)
        koffsets.extend(voffsets)
        offsets = koffsets
        out.write(
            struct.pack(
                "Iiiiiii",
                MO_MAGIC_NUMBER,  # Magic
                0,  # Version
                len(keys),  # # of entries
                7 * 4,  # start of key index
                7 * 4 + len(keys) * 8,  # start of value index
                hash_size,  # size of hash table
                7 * 4 + 2 * (len(keys) * 8),  # offset of hash table
            )
        )
        # additional data is not necessary for empty mo files
        if len(keys) > 0:
            out.write(array.array("i", offsets).tobytes())
            out.write(hash_table.tobytes())
            out.write(ids)
            out.write(strs)

    @staticmethod
    def parse_header(content: bytes) -> tuple[str, int, int, int, int, int, int, int]:
        (little,) = struct.unpack("<L", content[:4])
        (big,) = struct.unpack(">L", content[:4])
        if little == MO_MAGIC_NUMBER:
            endian = "<"
        elif big == MO_MAGIC_NUMBER:
            endian = ">"
        else:
            raise ValueError("This is not an MO file")
        (
            version,
            lenkeys,
            startkey,
            startvalue,
            sizehash,
            offsethash,
        ) = struct.unpack(f"{endian}iiiiii", content[4 : (7 * 4)])
        return (
            endian,
            version >> 16,
            version & 0xFF,
            lenkeys,
            startkey,
            startvalue,
            sizehash,
            offsethash,
        )

    @staticmethod
    def _check_descriptors(
        content: bytes,
        descriptor: struct.Struct,
        count: int,
        source_table: int,
        target_table: int,
    ) -> None:
        size = len(content)
        table_size = count * descriptor.size
        if count < 0 or any(
            offset < 0 or offset + table_size > size
            for offset in (source_table, target_table)
        ):
            raise base.ParseError("MO string descriptor table is out of bounds")

        remaining_units = base.get_parsed_unit_limit()
        if remaining_units is not None and count > remaining_units:
            raise base.ParseError("translation file exceeds the unit extraction limit")

        # A descriptor may legitimately share bytes with another string.
        # Bound the total decoding work without requiring disjoint strings.
        remaining_bytes = _MAX_REFERENCED_BYTES_RATIO * size
        for table in (source_table, target_table):
            for position in range(table, table + table_size, descriptor.size):
                length, offset = descriptor.unpack_from(content, position)
                if length < 0 or offset < 0 or offset + length > size:
                    raise base.ParseError("MO string is out of bounds")
                remaining_bytes -= length
                if remaining_bytes < 0:
                    raise base.ParseError("MO strings exceed the decoded byte limit")

    def parse(self, input) -> None:  # ty:ignore[lost-keyword-for-regular-parameter]
        """Parses the given file or file source string."""
        if hasattr(input, "name"):
            self.filename = input.name
        elif not getattr(self, "filename", ""):
            self.filename = ""
        content: bytes
        if hasattr(input, "read"):
            mosrc = input.read()
            input.close()
            content = mosrc
        else:
            content = input
        try:
            header = self.parse_header(content)
        except struct.error as error:
            raise base.ParseError("MO header is truncated") from error
        (
            endian,
            version_maj,
            version_min,
            lenkeys,
            startkey,
            startvalue,
            _sizehash,
            _offsethash,
        ) = header
        if version_maj >= 1:
            raise base.ParseError(
                f"Unable to process version {version_maj}.{version_min} MO files"
            )
        # Reset encoding to the caller-configured value so reusing a store does not keep a previous file's charset.
        self._encoding = self._explicit_encoding
        descriptor = struct.Struct(f"{endian}ii")
        self._check_descriptors(content, descriptor, lenkeys, startkey, startvalue)
        for i in range(lenkeys):
            klength, koffset = descriptor.unpack_from(
                content, startkey + i * descriptor.size
            )
            vlength, voffset = descriptor.unpack_from(
                content, startvalue + i * descriptor.size
            )
            source = content[koffset : koffset + klength]
            context = None
            if b"\x04" in source:
                context, source = source.split(b"\x04", 1)
            # Still need to handle KDE comments
            if context is None and not source:
                charset = re.search(
                    rb"charset=([^\s]+)", content[voffset : voffset + vlength]
                )
                if charset:
                    try:
                        encoding = charset.group(1).decode("ascii")
                    except UnicodeDecodeError as error:
                        raise base.ParseError(
                            f"Unsupported charset in MO header: {charset.group(1)!r}"
                        ) from error
                    if encoding != "CHARSET":
                        try:
                            codecs.lookup(encoding)
                        except LookupError as error:
                            raise base.ParseError(
                                f"Unsupported charset in MO header: {charset.group(1)!r}"
                            ) from error
                        self._set_encoding_value(encoding)
            source = multistring([s.decode(self.encoding) for s in source.split(b"\0")])
            target = multistring(
                [
                    s.decode(self.encoding)
                    for s in content[voffset : voffset + vlength].split(b"\0")
                ]
            )
            newunit = mounit(source)
            newunit.target = target
            if context is not None:
                newunit.msgctxt.append(context.decode(self.encoding))
            self.addunit(newunit)
