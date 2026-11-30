#
# Copyright 2007,2009 Zuza Software Foundation
#
# This file is part of the Translate Toolkit.
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, see <https://www.gnu.org/licenses/>.

"""
Class that manages .ini files for translation.

.. note::: A simple summary of what is permissible follows.

# a comment
; a comment

[Section]
a = a string
b : a string
"""

import re
import uuid
from io import StringIO
from typing import TYPE_CHECKING, cast

from translate.storage import base

if TYPE_CHECKING:
    from iniparse.config import Undefined
    from iniparse.ini import INISection

try:
    from iniparse import INIConfig
    from iniparse.ini import (
        CommentLine,
        ContinuationLine,
        EmptyLine,
        OptionLine,
        SectionLine,
    )
except ImportError as error:
    raise ImportError("Missing iniparse library.") from error


location_re = re.compile(r"\[(?P<section>.+)\](?P<entry>.+)")


class _ToolkitCommentLine(CommentLine):
    regex = re.compile(r"^(?P<csep>[%;#])(?P<comment>.*)$")


class _ToolkitINIConfig(INIConfig):
    _line_types = [
        EmptyLine,
        _ToolkitCommentLine,
        SectionLine,
        OptionLine,
        ContinuationLine,
    ]


dialects = {}


def register_dialect(dialect):
    """Decorator that registers the dialect."""
    dialects[dialect.name] = dialect
    return dialect


class Dialect:
    """Base class for differentiating dialect options and functions."""

    name = None


@register_dialect
class DialectDefault(Dialect):
    name = "default"

    @staticmethod
    def unescape(text):
        return text

    @staticmethod
    def escape(text):
        return text


@register_dialect
class DialectInno(DialectDefault):
    name = "inno"

    def unescape(self, text):
        return text.replace("%n", "\n").replace("%t", "\t")

    def escape(self, text):
        return text.replace("\t", "%t").replace("\n", "%n")


class iniunit(base.TranslationUnit):
    """A INI file entry."""

    def __init__(self, source=None, **kwargs) -> None:
        if source:
            self.source = source
            self.location = f"[default]{hex(hash(source))}"
        else:
            self.location = f"[default]{uuid.uuid4()!s}"
        super().__init__(source)

    def addlocation(self, location) -> None:
        self.location = location

    def getlocations(self):
        return [self.location]

    @property
    def target(self):
        return self.source

    @target.setter
    def target(self, target) -> None:
        self.source = target


class inifile(base.TranslationStore):
    """An INI file."""

    UnitClass = iniunit

    def __init__(self, inputfile=None, dialect="default", **kwargs) -> None:
        """Construct an INI file, optionally reading in from inputfile."""
        self._dialect = dialects.get(
            dialect, DialectDefault
        )()  # fail correctly/use getattr/
        super().__init__(**kwargs)
        self.filename = ""
        self._inifile = None
        self.newline = "\n"
        if inputfile is not None:
            self.parse(inputfile)

    @staticmethod
    def _detect_newline(text: str) -> str:
        """Return the first newline sequence used in the source text."""
        match = re.search(r"\r\n|\r|\n", text)
        return match.group(0) if match else "\n"

    def _normalize_newlines(self, text: str) -> str:
        """Rewrite serialized output to use the stored newline style."""
        if self.newline == "\n":
            return text
        return (
            text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", self.newline)
        )

    def serialize(self, out) -> None:
        outinifile = self._inifile or _ToolkitINIConfig(optionxformvalue=str)
        for unit in self.units:
            # iniparse and the Inno dialect only handle LF as a value newline.
            target = str(unit.target).replace("\r\n", "\n").replace("\r", "\n")
            value = self._dialect.escape(target)
            for location in unit.getlocations():
                match = location_re.match(location)
                if match is None:
                    section = "default"
                    entry = location
                else:
                    section = match.groupdict()["section"]
                    entry = match.groupdict()["entry"]
                cast("INISection | Undefined", outinifile[section])[entry] = value
        if outinifile:
            output = self._normalize_newlines(str(outinifile))
            out.write(output.encode(self.encoding))

    def parse(self, input) -> None:  # ty:ignore[lost-keyword-for-regular-parameter]
        """
        Parse INI data from a path or in-memory content.

        Direct ``str`` and ``os.PathLike`` inputs are treated as filesystem
        paths and opened. In-memory content should be passed as ``bytes`` or as
        a readable stream. Text streams are parsed as their stream content, not
        reopened as paths, so raw INI text should be wrapped in ``StringIO``
        instead of passed as a plain ``str``.
        """
        input_name = base.get_input_name(input)
        if input_name:
            self.filename = input_name
        elif not getattr(self, "filename", ""):
            self.filename = ""

        prepared = base.prepare_input(input, close_handle=True)
        input = prepared.data

        if not prepared.from_handle and base.is_path_input(input):
            with open(base.path_input_str(input), "rb") as source:
                decoded = source.read().decode(self.encoding)
        elif isinstance(input, bytes):
            decoded = input.decode(self.encoding)
        else:
            decoded = input

        self.newline = self._detect_newline(decoded)
        self._inifile = _ToolkitINIConfig(StringIO(decoded), optionxformvalue=str)

        for section in self._inifile:
            section_data = cast("INISection", self._inifile[section])
            for entry in section_data:
                source = self._dialect.unescape(section_data[entry])
                newunit = self.addsourceunit(source)
                newunit.addlocation(f"[{section}]{entry}")
