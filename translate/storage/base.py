#
# Copyright 2006-2009 Zuza Software Foundation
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

"""Base classes for storage interfaces."""

from __future__ import annotations

import codecs
import logging
import os
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from io import BytesIO
from itertools import starmap
from types import EllipsisType, MappingProxyType
from typing import (
    IO,
    TYPE_CHECKING,
    Any,
    ClassVar,
    Generic,
    Literal,
    NamedTuple,
    Self,
    TypedDict,
    TypeGuard,
    TypeVar,
)

from translate.lang.data import cldr_plural_categories, get_cldr_plural_tags
from translate.misc.multistring import multistring
from translate.storage.placeables import StringElem
from translate.storage.placeables import parse as rich_parse
from translate.storage.workflow import StateEnum as states

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Mapping

logger = logging.getLogger(__name__)

_parsed_unit_limit: ContextVar[int | None] = ContextVar(
    "parsed_unit_limit", default=None
)
_PARSE_INPUT_CHUNK_SIZE = 64 * 1024

# Simple BOM based encoding detection
ENCODING_BOMS = (
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF32, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32-be"),
    (codecs.BOM_UTF32_LE, "utf-32-le"),
)

MISSING = object()


class EncodingDict(TypedDict):
    encoding: str | None
    confidence: float | None


class TranslateToolkitError(Exception):
    """Base class for toolkit-defined storage exceptions."""


class ParseError(TranslateToolkitError):
    def __init__(self, inner_exc) -> None:
        self.inner_exc = inner_exc

    def __str__(self) -> str:
        return repr(self.inner_exc)


@contextmanager
def limit_parsed_units(max_units: int | None):
    """
    Apply an optional unit limit to stores parsed in this context.

    A copied context inherits the remaining allowance and consumes it independently.
    """
    if max_units is None:
        yield
        return
    if max_units < 0:
        raise ValueError("unit extraction limit must be nonnegative")
    token = _parsed_unit_limit.set(max_units)
    try:
        yield
    finally:
        _parsed_unit_limit.reset(token)


def get_parsed_unit_limit() -> int | None:
    """Return the remaining unit allowance for the current parse context."""
    return _parsed_unit_limit.get()


def get_parse_structure_limit(max_units: int) -> int:
    """Allow room for metadata and containers alongside each translation unit."""
    return max(1024, 32 * max_units + 1)


class SerializationError(TranslateToolkitError):
    """Raised when in-memory content cannot be serialized."""


class PreparedInput(NamedTuple):
    data: Any
    from_handle: bool


def is_path_input(value: object) -> TypeGuard[str | os.PathLike[str]]:
    """Return whether the value should be treated as a filesystem path."""
    return isinstance(value, (str, os.PathLike))


def path_input_str(value: str | os.PathLike[str]) -> str:
    """Convert a path-like value to a normalized string path."""
    return os.fspath(value)


def get_input_name(
    value: object,
    *,
    include_filename_attr: bool = False,
) -> str:
    """
    Extract a filename-like identifier from an input object.

    This is used to preserve ``.filename`` metadata without reinterpreting
    already-read content as a path.
    """
    if is_path_input(value):
        return path_input_str(value)

    attrs = ("name", "filename") if include_filename_attr else ("name",)
    for attr in attrs:
        attr_value = getattr(value, attr, None)
        if is_path_input(attr_value):
            return path_input_str(attr_value)
    return ""


def prepare_input(value: Any, *, close_handle: bool = False) -> PreparedInput:
    """
    Materialize file-like input while preserving whether it came from a handle.

    Callers can use ``from_handle`` to decide whether a string result should be
    treated as text content or as a direct filesystem path argument.

    By default this helper leaves passed-in file objects open. Callers that need
    compatibility with older ownership semantics can request closing after read.
    """
    if hasattr(value, "read"):
        handle = value
        read_error = None
        try:
            value = handle.read()
        except BaseException as error:
            read_error = error
            raise
        finally:
            if close_handle:
                close = getattr(handle, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:
                        if read_error is None:
                            raise
        from_handle = True
    else:
        from_handle = False

    if isinstance(value, (bytearray, memoryview)):
        value = bytes(value)
    elif isinstance(value, os.PathLike):
        value = os.fspath(value)

    return PreparedInput(value, from_handle)


def validate_xml_id(value: str) -> None:
    """Reject code points forbidden in XML 1.0 attributes."""
    if any(
        codepoint not in {9, 10, 13}
        and not (
            32 <= codepoint <= 0xD7FF
            or 0xE000 <= codepoint <= 0xFFFD
            or 0x10000 <= codepoint <= 0x10FFFF
        )
        for codepoint in map(ord, value)
    ):
        raise ValueError("XML identifier contains an invalid character")


class TranslationUnit:
    """
    Base class for translation units.

    Our concept of a *translation unit* is influenced heavily by `XLIFF
    <https://docs.oasis-open.org/xliff/xliff-core/xliff-core.html>`_.

    As such most of the method- and variable names borrows from XLIFF
    terminology.

    A translation unit consists of the following:

    - A *source* string. This is the original translatable text.
    - A *target* string. This is the translation of the *source*.
    - Zero or more *notes* on the unit. Notes would typically be some comments
      from a translator on the unit, or some comments originating from the
      source code.
    - Zero or more *locations*. Locations indicate where in the original source
      code this unit came from.
    - Zero or more *errors*. Some tools (eg.
      :mod:`~translate.filters.pofilter`) can run checks on translations and
      produce error messages.

    """

    rich_parsers: list[Callable[[str], StringElem | list[StringElem] | None]] = []
    """A list of functions to use for parsing a string into a rich string
    tree."""

    # State constants
    S_OBSOLETE = states.OBSOLETE
    S_EMPTY = states.EMPTY
    S_NEEDS_WORK = states.NEEDS_WORK
    S_REJECTED = states.REJECTED
    S_NEEDS_REVIEW = states.NEEDS_REVIEW
    S_UNREVIEWED = states.UNREVIEWED
    S_FINAL = states.FINAL

    # Elaborate state support could look something like this:
    # STATE = {
    #     S_OBSOLETE: (states.OBSOLETE, states.EMPTY),
    #     S_EMPTY: (states.EMPTY, states.NEEDS_WORK),
    #     S_NEEDS_WORK: (states.NEEDS_WORK, states.REJECTED),
    #     S_REJECTED: (states.REJECTED, states.NEEDS_REVIEW),
    #     S_NEEDS_REVIEW: (states.NEEDS_REVIEW, states.UNREVIEWED),
    #     S_UNREVIEWED: (states.UNREVIEWED, states.FINAL),
    #     S_FINAL: (states.FINAL, states.MAX),
    # }
    # """
    # Default supported states:
    #     * obsolete: The unit is not to be used.
    #     * empty: The unit has not been translated before.
    #     * needs work: Some translation has been done, but is not complete.
    #     * rejected: The unit has been reviewed, but was rejected.
    #     * needs review: The unit has been translated, but review was requested.
    #     * unreviewed: The unit has been translated, but not reviewed.
    #     * final: The unit is translated, reviewed and accepted.
    # """
    #
    # ... but by default a format will not support state:
    STATE: dict[int, tuple[int, int]] = {}

    _store = None
    _source = None
    _target = None
    _rich_source = None
    _rich_source_count = 0
    _rich_target = None
    _rich_target_count = 0
    _state_n = 0
    _line_number: int | None = None
    notes = ""

    def __init__(self, source=None) -> None:
        """Constructs a TranslationUnit containing the given source string."""
        self._context = ""
        self._prev_source = None
        self._prev_context = ""
        self._prev_target = None
        if source is not None:
            self.source = source
        self._docpath = ""

    @property
    def line_number(self) -> int | None:
        """
        Line number in the source file where this unit was found.

        The line number is 1-based (first line is line 1). Returns None if the
        format doesn't support line numbering or if the information is not available.
        """
        return self._line_number

    def __eq__(self, other: object) -> bool:
        """
        Compares two TranslationUnits.

        :param other: Another :class:`TranslationUnit`
        :return: Returns *True* if the supplied :class:`TranslationUnit`
                 equals this unit.
        """
        if not isinstance(other, TranslationUnit):
            return False
        return (
            self.source == other.source
            and self.target == other.target
            and self.getid() == other.getid()
        )

    def __ne__(self, other):
        return not self.__eq__(other)

    def __hash__(self):
        return hash((self.source, self.target, self.getid()))

    def __str__(self) -> str:
        """Converts to a string representation. Most often overridden by subclasses."""
        # no point in showing store object.
        return ", ".join(
            f"{k}: {self.__dict__[k]}"
            for k in sorted(self.__dict__.keys())
            if k != "_store"
        )

    @classmethod
    def rich_to_multistring(cls, elem_list):
        """
        Convert a "rich" string tree to a ``multistring``.

        .. code-block:: pycon

            >>> from translate.storage.placeables.interfaces import X
            >>> rich = [StringElem(['foo', X(id='xxx', sub=[' ']), 'bar'])]
            >>> TranslationUnit.rich_to_multistring(rich)
            multistring('foo bar')
        """
        return multistring([str(elem) for elem in elem_list])

    def multistring_to_rich(self, mulstring):
        """
        Convert a multistring to a list of "rich" string trees.

        .. code-block:: pycon

            >>> target = multistring(['foo', 'bar', 'baz'])
            >>> TranslationUnit.multistring_to_rich(target)
            [<StringElem([<StringElem(['foo'])>])>,
             <StringElem([<StringElem(['bar'])>])>,
             <StringElem([<StringElem(['baz'])>])>]
        """
        if isinstance(mulstring, multistring):
            return [rich_parse(s, self.rich_parsers) for s in mulstring.strings]
        return [rich_parse(mulstring, self.rich_parsers)]

    def _invalidate_store_indexes(self) -> None:
        """Discard lookups affected by changes to this unit's identity."""
        if self._store is not None:
            self._store._invalidate_indexes()

    @property
    def source(self):
        return self._source

    @source.setter
    def source(self, source) -> None:
        """Set the source string to the given value."""
        self._invalidate_store_indexes()
        self._rich_source = None
        self._source = source

    @property
    def target(self):
        return self._target

    @target.setter
    def target(self, target) -> None:
        """Set the target string to the given value."""
        self._rich_target = None
        self._target = target

    @property
    def rich_source(self):
        """.. seealso:: :meth:`.rich_to_multistring`, :meth:`multistring_to_rich`."""
        if self._rich_source is None or (
            isinstance(self.source, multistring)
            and self._rich_source_count != len(self.source.strings)
        ):
            self._rich_source = self.multistring_to_rich(self.source)
            self._rich_source_count = len(self._rich_source)
        return self._rich_source

    @rich_source.setter
    def rich_source(self, value) -> None:
        if not hasattr(value, "__iter__"):
            raise ValueError("value must be iterable")
        if len(value) < 1:
            raise ValueError("value must have at least one element.")
        if not isinstance(value[0], StringElem):
            raise TypeError("value[0] must be of type StringElem.")
        self._rich_source = list(value)
        self._rich_source_count = len(value)
        multi = self.rich_to_multistring(value)
        if self.source != multi:
            self.source = multi

    @property
    def rich_target(self):
        """.. seealso:: :meth:`.rich_to_multistring`, :meth:`.multistring_to_rich`."""
        if self._rich_target is None or (
            isinstance(self.target, multistring)
            and self._rich_target_count != len(self.target.strings)
        ):
            self._rich_target = self.multistring_to_rich(self.target)
            self._rich_target_count = len(self._rich_target)
        return self._rich_target

    @rich_target.setter
    def rich_target(self, value) -> None:
        if not hasattr(value, "__iter__"):
            raise ValueError("value must be iterable")
        if len(value) < 1:
            raise ValueError("value must have at least one element.")
        if not isinstance(value[0], StringElem):
            raise TypeError("value[0] must be of type StringElem.")
        self._rich_target = list(value)
        self._rich_target_count = len(value)
        self._set_target_from_rich(self.rich_to_multistring(value))

    def _set_target_from_rich(self, target: multistring) -> None:
        self.target = target

    def gettargetlen(self) -> int:
        """
        Returns the length of the target string.

        .. note::

           Plural forms might be combined.
        """
        length = len(self.target or "")
        strings = getattr(self.target, "strings", [])
        if strings:
            length += sum(len(pluralform) for pluralform in strings[1:])
        return length

    def getid(self) -> str:
        """
        A unique identifier for this unit.

        :return: an identifier for this unit that is unique in the store

        Derived classes should override this in a way that guarantees a unique
        identifier for each unit in the store.
        """
        return self.source

    def validate_id(self, value: str) -> None:
        """
        Check common constraints on *value* without changing the unit.

        Format-specific units can additionally check exact representation and
        should raise :class:`ValueError` for invalid identifiers. A successful
        check guarantees a round trip only for units whose identifier is an
        editable, independent field. Composite identifiers and formats that
        normalize identifiers in ``setid`` have format-specific semantics.
        """
        if not isinstance(value, str):
            raise TypeError("unit identifier must be a string")
        if any(
            (ord(char) < 32 and char not in "\t\n\r") or char in "\ufffe\uffff"
            for char in value
        ):
            raise ValueError("unit identifier contains an invalid control character")

    def setid(self, value) -> None:
        """
        Sets the unique identified for this unit.

        only implemented if format allows ids independent from other unit
        properties like source or context
        """

    @staticmethod
    def getlocations() -> list[str]:
        """
        A list of source code locations.

        .. note::

           Shouldn't be implemented if the format doesn't support it.
        """
        return []

    def addlocation(self, location) -> None:
        """
        Add one location to the list of locations.

        .. note::

           Shouldn't be implemented if the format doesn't support it.
        """

    def addlocations(self, location) -> None:
        """
        Add a location or a list of locations.

        .. note::

           Most classes shouldn't need to implement this, but should rather
           implement :meth:`TranslationUnit.addlocation`.

        .. warning::

           This method might be removed in future.
        """
        if isinstance(location, list):
            for item in location:
                self.addlocation(item)
        else:
            self.addlocation(location)

    def getdocpath(self) -> str:
        """
        A logical location path within the document structure.

        Unlike :meth:`~.TranslationUnit.getlocations`, which may include
        line numbers that differ between translations, the document path
        provides a stable structural identifier based on the logical
        position within the document (e.g. ``body/h1[1]/p[2]``).
        """
        return self._docpath

    def setdocpath(self, docpath: str) -> None:
        """Set the logical location path within the document structure."""
        self._docpath = docpath

    def getcontext(self) -> str:
        """Get the message context."""
        return getattr(self, "_context", "")

    def setcontext(self, context) -> None:
        """Set the message context."""
        self._invalidate_store_indexes()
        self._context = context or ""

    def getpreviouscontext(self):
        """Get the context value suitable for previous-message metadata."""
        return self.getcontext()

    @property
    def prev_source(self):
        """Previous source text for fuzzy/reused units, if available."""
        return getattr(self, "_prev_source", None)

    @prev_source.setter
    def prev_source(self, source) -> None:
        self._prev_source = source

    @property
    def prev_context(self):
        """Previous source context for fuzzy/reused units, if available."""
        return getattr(self, "_prev_context", "")

    @prev_context.setter
    def prev_context(self, context) -> None:
        self._prev_context = context or ""

    @property
    def prev_target(self):
        """Previous target text for formats that expose it."""
        return getattr(self, "_prev_target", None)

    @prev_target.setter
    def prev_target(self, target) -> None:
        self._prev_target = target

    def has_previous(self) -> bool:
        """Whether this unit has previous source/context metadata."""
        return bool(self.prev_source or self.prev_context)

    def clear_previous(self) -> None:
        """Clear previous source/context metadata."""
        self.prev_source = None
        self.prev_context = ""
        self.prev_target = None

    def copy_previous(self, unit) -> None:
        """Copy previous source/context metadata from another unit."""
        if not unit.has_previous():
            self.clear_previous()
            return
        self.prev_source = getattr(unit, "prev_source", None)
        self.prev_context = getattr(unit, "prev_context", "")
        self.prev_target = getattr(unit, "prev_target", None)

    def set_as_previous(self, unit) -> None:
        """Store another unit's current source/context as this unit's previous one."""
        self.prev_source = unit.source
        self.prev_context = unit.getpreviouscontext()
        self.prev_target = unit.target

    def getalttrans(self, origin=None):
        """Return alternate translations derived from previous metadata."""
        if origin is not None or not self.prev_source or not self.isfuzzy():
            return []
        unit = type(self)(self.prev_source)
        target = self.target
        if isinstance(self.prev_source, multistring):
            count = len(self.prev_source.strings)
            if isinstance(target, multistring):
                target_strings = list(target.strings)
                if len(target_strings) < count:
                    target_strings += [target_strings[-1] if target_strings else ""] * (
                        count - len(target_strings)
                    )
                target = multistring(target_strings[:count])
            else:
                target = multistring([target or ""] * count)
        unit.target = target
        unit.setcontext(self.prev_context)
        return [unit]

    def getnotes(self, origin=None):
        """
        Returns all notes about this unit.

        It will probably be freeform text or something reasonable that can be
        synthesised by the format.
        It should not include location comments (see
        :meth:`~.TranslationUnit.getlocations`).
        """
        return getattr(self, "notes", "")

    def addnote(
        self,
        text: str,
        origin: str | None = None,
        position: Literal["append", "replace", "merge"] = "append",
    ) -> None:
        """
        Adds a note (comment).

        :param text: Usually just a sentence or two.
        :param origin: Specifies who/where the comment comes from.
                       Origin can be one of the following text strings:
                       - 'translator'
                       - 'developer', 'programmer', 'source code' (synonyms)
        """
        if position == "append" and getattr(self, "notes", None):
            self.notes += f"\n{text}"
        else:
            self.notes = text

    def removenotes(self, origin=None) -> None:
        """Remove all the translator's notes."""
        self.notes = ""

    def adderror(self, errorname: str, errortext: str) -> None:
        """
        Adds an error message to this unit.

        :param errorname: A single word to id the error.
        :param errortext: The text describing the error.
        """

    @staticmethod
    def geterrors() -> dict[str, str]:
        """Get all error messages."""
        return {}

    def markreviewneeded(self, needsreview=True, explanation=None) -> None:
        """
        Marks the unit to indicate whether it needs review.

        :keyword needsreview: Defaults to True.
        :keyword explanation: Adds an optional explanation as a note.
        """

    def istranslated(self):
        """
        Indicates whether this unit is translated.

        This should be used rather than deducing it from .target,
        to ensure that other classes can implement more functionality
        (as XLIFF does).
        """
        return self._has_target_text() and not self.isfuzzy()

    def _has_target_text(self) -> bool:
        forms = self._get_plural_forms()  # pylint: disable=assignment-from-none
        return any(forms.values()) if forms is not None else bool(self.target)

    def istranslatable(self):
        """
        Indicates whether this unit can be translated.

        This should be used to distinguish real units for translation from
        header, obsolete, binary or other blank units.
        """
        return bool(self.source)

    def marktranslatable(self, value: bool) -> None:
        """Marks the unit as translatable or not."""

    @staticmethod
    def isfuzzy() -> bool:
        """Indicates whether this unit is fuzzy."""
        return False

    def markfuzzy(self, value=True) -> None:
        """Marks the unit as fuzzy or not."""

    @staticmethod
    def isobsolete() -> bool:
        """Indicate whether a unit is obsolete."""
        return False

    def makeobsolete(self) -> None:
        """Make a unit obsolete."""

    @staticmethod
    def isheader() -> bool:
        """Indicates whether this unit is a header."""
        return False

    @staticmethod
    def isreview() -> bool:
        """Indicates whether this unit needs review."""
        return False

    def isblank(self) -> bool:
        """
        Used to see if this unit has no source or target string.

        .. note::

           This is probably used more to find translatable units,
           and we might want to move in that direction rather and
           get rid of this.
        """
        return not (self.source or self.target)

    @staticmethod
    def hasplural() -> bool:
        """Tells whether or not this specific unit has plural strings."""
        # TODO: Reconsider
        return False

    def _get_plural_forms(self) -> dict[str, str] | None:
        return None

    def _replace_plural_forms(self, forms: dict[str, str]) -> None:
        raise NotImplementedError

    @property
    def plural_forms(self) -> Mapping[str, str] | None:
        """An immutable snapshot of the explicitly present target forms."""
        forms = self._get_plural_forms()  # pylint: disable=assignment-from-none
        return None if forms is None else MappingProxyType(forms)

    @plural_forms.setter
    def plural_forms(self, forms: Mapping[str, str]) -> None:
        if self._get_plural_forms() is None:
            raise NotImplementedError("Unit has no named plural forms")
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in forms.items()):
            raise TypeError("Plural identifiers and values must be strings")
        self._replace_plural_forms(dict(forms))

    def update_plural_forms(self, changes: Mapping[str, str | None]) -> None:
        """Patch named target forms, deleting entries with a value of None."""
        forms = self._get_plural_forms()  # pylint: disable=assignment-from-none
        if forms is None:
            raise NotImplementedError("Unit has no named plural forms")
        for key, value in changes.items():
            if not isinstance(key, str):
                raise TypeError("Plural identifiers must be strings")
            if value is None:
                forms.pop(key, None)
            elif isinstance(value, str):
                forms[key] = value
            else:
                raise TypeError("Plural values must be strings or None")
        self._replace_plural_forms(forms)

    def getsourcelanguage(self):
        return self._store.getsourcelanguage()  # ty:ignore[missing-union-attribute]

    def gettargetlanguage(self):
        return self._store.gettargetlanguage()  # ty:ignore[missing-union-attribute]

    def merge(
        self, otherunit, overwrite=False, comments=True, authoritative=False
    ) -> None:
        """Do basic format agnostic merging."""
        if not overwrite and self._has_target_text():
            return
        donor_forms = otherunit._plural_forms_for_merge()
        if donor_forms is not None and (current := self.plural_forms) is not None:
            # Formats can retain nonstandard identifiers already on the unit.
            compatible = {
                tag: value
                for tag, value in donor_forms.items()
                if tag in cldr_plural_categories or tag in current
            }
            if donor_forms and not compatible:
                raise ValueError(
                    f"No compatible plural identifiers: {', '.join(donor_forms)}"
                )
            self._merge_named_target(compatible)
            return
        target = otherunit.target
        if isinstance(target, str) and not isinstance(target, multistring):
            forms = self.plural_forms
            if forms is not None:
                tag = next(iter(forms)) if len(forms) == 1 else "other"
                self._merge_scalar_target(tag, target)
                return
        if isinstance(target, multistring) and isinstance(self, NamedPluralUnit):
            self.target = multistring(target.strings)
        else:
            self.rich_target = otherunit.rich_target

    def _plural_forms_for_merge(self) -> Mapping[str, str] | None:
        """Return named donor values when their identities are known."""
        return self.plural_forms

    def _merge_named_target(self, forms: Mapping[str, str]) -> None:
        self.plural_forms = forms

    def _merge_scalar_target(self, tag: str, text: str) -> None:
        """Update the default translation without interpreting a scalar as position zero."""
        self.update_plural_forms({tag: text})

    def unit_iter(self) -> Generator[Self]:
        """Iterator that only returns this unit."""
        yield self

    def getunits(self):
        """This unit in a list."""
        return [self]

    @classmethod
    def buildfromunit(cls, unit: TranslationUnit) -> Self:
        """
        Build a native unit from a foreign unit.

        Preserving as much information as possible.
        """
        if type(unit) is cls and hasattr(unit, "copy") and callable(unit.copy):
            return unit.copy()  # ty:ignore[invalid-explicit-return]
        newunit = cls(unit.source)
        newunit.target = unit.target
        newunit.markfuzzy(unit.isfuzzy())
        newunit.setid(unit.getid())
        locations = unit.getlocations()
        if locations:
            newunit.addlocations(locations)
        notes = unit.getnotes()
        if notes:
            newunit.addnote(notes)
        newunit.copy_previous(unit)
        return newunit

    xid = property(lambda self: None, lambda self, value: None)
    rid = property(lambda self: None, lambda self, value: None)

    def get_state_id(self, n=None):
        if n is None:
            n = self.get_state_n()
        for state_id, state_range in self.STATE.items():
            if state_range[0] <= n < state_range[1]:
                return state_id
        if self.STATE:
            raise ValueError(f"No state containing value {n}")
        return n

    def get_state_n(self):
        if self.STATE:
            return self._state_n
        return self.S_UNREVIEWED if self.istranslated() else self.S_EMPTY

    def set_state_n(self, value) -> None:
        self._state_n = value

    def infer_state(self) -> None:
        """
        Empty method that should be overridden in sub-classes to infer the
        current state(_n) of the unit from its current state.
        """

    @staticmethod
    def get_plural_strings(target: list[str] | str | multistring) -> list[str]:
        """Get plural strings from target."""
        if isinstance(target, multistring):
            # Coerce all items to string, they might be multistrings
            return [str(string) for string in target.strings]
        if isinstance(target, list):
            return [str(string) for string in target]
        return [target]

    @staticmethod
    def sync_plural_count(
        target: list[str] | str | multistring, plural_tags: list[str]
    ) -> list[str]:
        """Ensure that plural count in string matches tags definition."""
        plural_strings = TranslationUnit.get_plural_strings(target)

        # Add missing strings
        missing = len(plural_tags) - len(plural_strings)
        if missing:
            plural_strings += [""] * missing

        # Remove extra ones
        return plural_strings[: len(plural_tags)]


def _base_locale_code(locale: str | None) -> str:
    if not locale:
        return "en"
    # Handle b+ style language codes and standardize
    return locale.removeprefix("b+").replace("_", "-").replace("+", "-").split("-")[0]


class NamedPluralUnit(TranslationUnit):
    """A named target mapping with a legacy positional view."""

    _minimum_named_forms = 1
    _allows_empty_plural_group = False
    _forms: dict[str, str] | None = None
    _projection: tuple[str, ...] = ()
    # None is a valid store language. Ellipsis marks a projection awaiting its first store.
    _projection_language: str | EllipsisType | None = ...

    _detached_language: str | EllipsisType | None = ...

    @staticmethod
    def _merge_positional(
        target: multistring, tags: tuple[str, ...], existing: dict[str, str] | None
    ) -> dict[str, str]:
        strings = target.strings
        if len(strings) > len(tags):
            raise ValueError(
                f"Cannot map {len(strings)} positional forms to {', '.join(tags)}"
            )
        forms = dict(existing or {})
        for tag in tags[len(strings) :]:
            forms.pop(tag, None)
        for tag, value in zip(tags, strings, strict=False):
            if existing is None or str(value) or tag in forms:
                forms[tag] = str(value)
        # Even an all-empty replacement needs a key to represent the group.
        if existing == {}:
            return forms
        return forms or dict.fromkeys(tags[: len(strings)], "")

    @staticmethod
    def _tags_for_locale(locale: str | None, count: int) -> list[str]:
        return get_cldr_plural_tags(locale or "en", count)

    @classmethod
    def _positional_tags(cls, store, target: multistring) -> tuple[str, ...]:
        locale = (
            store.get_base_locale_code()
            if store.gettargetlanguage() is not None
            else None
        )
        return tuple(cls._tags_for_locale(locale, len(target.strings)))

    def bind_plural_projection(self, store) -> None:
        """Resolve a newly constructed positional unit against its destination."""
        if not isinstance(self.target, multistring):
            return
        if not self._projection:
            tags = self._positional_tags(store, self.target)
            self._forms = self._merge_positional(self.target, tags, None)
            self._projection = tags
        elif self._detached_language is not ...:
            # Label pending appends before the destination store owns the unit.
            self._merge_positional(self.target, self._current_projection(), self._forms)
        if self._projection_language is ...:
            self._projection_language = store.gettargetlanguage()

    def copy(self) -> Self:
        """Copy native fields and preserve category labels for detached edits."""
        self.snapshot_plural_locale()
        return deepcopy(self, {id(self._store): None})

    def _set_target_from_rich(self, target: multistring) -> None:
        # A rich target carries the edited values but no category labels.
        tags = self._current_projection()
        if (
            tags
            and len(target.strings) == len(tags)
            and self._same_plural_order(
                self._receiver_projection_language(self._projection_language), target
            )
        ):
            forms = self._merge_positional(target, tags, self._forms)
            self.set_plural_projection(forms, tags)
        elif not isinstance(self.target, multistring) and len(target.strings) == 1:
            self.target = str(target)
        else:
            super()._set_target_from_rich(target)

    def _receiver_projection_language(self, fallback):
        """Prefer the receiving store's current or saved locale to donor metadata."""
        if self._store is not None:
            return self._store.gettargetlanguage()
        if self._detached_language is not ...:
            return self._detached_language
        return fallback

    def _available_tags(self, target: multistring) -> tuple[str, ...]:
        if self._store is not None:
            return self._positional_tags(self._store, target)
        language = self._receiver_projection_language(self._projection_language)
        if language is ...:
            return self._projection
        locale = _base_locale_code(language) if language is not None else None
        return tuple(self._tags_for_locale(locale, len(target.strings)))

    @classmethod
    def buildfromunit(cls, unit: TranslationUnit) -> Self:
        newunit = super().buildfromunit(unit)
        if type(unit) is not cls and (forms := unit._plural_forms_for_merge()):
            # A foreign positional view can omit named translations or put a
            # lone category in a slot with a different destination meaning.
            named = {tag: forms[tag] for tag in cldr_plural_categories if tag in forms}
            if len(named) >= cls._minimum_named_forms:
                newunit._projection = tuple(named)
                newunit._replace_plural_forms(named)
        return newunit

    def snapshot_plural_locale(self) -> None:
        """Resolve appended positions and remember the locale for detached edits."""
        if self._store is not None:
            self._current_projection()
            self._detached_language = self._store.gettargetlanguage()

    def _current_projection(self) -> tuple[str, ...]:
        target = self.target
        tags = self._projection
        if (
            not isinstance(target, multistring)
            or not tags
            or len(target.strings) <= len(tags)
        ):
            return tags
        available = self._available_tags(target)
        expanded = (tags + tuple(tag for tag in available if tag not in tags))[
            : len(target.strings)
        ]
        if len(expanded) == len(target.strings):
            # Once a position has a label it travels with the unit.
            self._projection = expanded
            if self._store is not None and self._store._indexes_ready:
                self._invalidate_store_indexes()
        return expanded

    def _get_plural_forms(self) -> dict[str, str] | None:
        if not isinstance(self.target, multistring) or not self._projection:
            return None
        return self._merge_positional(
            self.target, self._current_projection(), self._forms
        )

    def set_plural_projection(self, forms: dict[str, str], tags) -> None:
        """Load explicit forms and the labels used for positional access."""
        self._forms = forms
        self._projection = tuple(tags)
        self._target = multistring([forms.get(tag, "") for tag in self._projection])
        self._rich_source = None
        self._rich_target = None
        self._invalidate_store_indexes()

    def _same_plural_order(self, language, target: multistring) -> bool:
        saved = self._projection_language
        if saved == language:
            return True
        if saved is ... or language is ...:
            return False
        count = len(target.strings)
        previous = _base_locale_code(saved) if saved is not None else None
        current = _base_locale_code(language) if language is not None else None
        return self._tags_for_locale(previous, count) == self._tags_for_locale(
            current, count
        )

    def isblank(self) -> bool:
        return super().isblank() and not self._has_target_text()

    def istranslatable(self) -> bool:
        return super().istranslatable() or self._has_target_text()

    def _merge_scalar_target(self, tag: str, text: str) -> None:
        super()._merge_scalar_target(tag, text)
        self._refresh_merged_projection()

    def _merge_named_target(self, forms: Mapping[str, str]) -> None:
        # Keep an empty group representable in formats requiring a category.
        if not forms and not self._allows_empty_plural_group:
            forms = dict.fromkeys(self._projection, "")
        super()._merge_named_target(forms)
        self._refresh_merged_projection()

    def _refresh_merged_projection(self) -> None:
        """Expose a merged target in the destination's actual positional order."""
        tags = self._available_tags(self.target)
        if self._projection != tags:
            forms = self._get_plural_forms()
            if forms is not None:
                self.set_plural_projection(forms, tags)
        self._projection_language = self._receiver_projection_language(
            self._projection_language
        )

    def _replace_plural_forms(self, forms: dict[str, str]) -> None:
        if (not forms and not self._allows_empty_plural_group) or any(
            tag not in cldr_plural_categories for tag in forms
        ):
            raise ValueError("Expected at least one recognized plural category")
        language = self._receiver_projection_language(self._projection_language)
        tags = self._projection
        if not self._same_plural_order(language, self.target):
            tags = self._available_tags(self.target)
        self.set_plural_projection(forms, tags)
        self._projection_language = language

    @TranslationUnit.target.setter
    def target(self, target) -> None:
        if isinstance(target, multistring) and (
            self._store is not None or self._projection
        ):
            language = self._projection_language
            if self._store is not None:
                language = self._store.gettargetlanguage()
            elif target is not self._target and self._detached_language is not ...:
                language = self._detached_language
            if target is self._target and self._same_plural_order(language, target):
                tags = self._current_projection()
            else:
                tags = self._available_tags(target)

            # Capture edits to mutable legacy strings before changing their labels.
            existing = (
                self._get_plural_forms() if tags != self._projection else self._forms
            )
            self._forms = self._merge_positional(target, tags, existing)
            self._projection = tags
            self._projection_language = language
        else:
            self._forms = None
            self._projection = ()
            self._projection_language = ...
        self._rich_source = None
        self._rich_target = None
        self._target = target
        self._invalidate_store_indexes()


class MetadataTranslationUnit(TranslationUnit):
    """
    Base class for translation units that store field data in an internal dictionary.

    This class provides a common implementation for storage formats (catkeys, omegat,
    utx, wordfast, ARB, RESJSON) that manage unit data through an internal dictionary
    accessible via a `metadata` property with getters and setters.
    """

    def __init__(self, *args, metadata=None, **kwargs) -> None:
        """
        Initialize the internal dictionary.

        Note: _metadata_dict is initialized before calling super().__init__() because
        the parent class (TranslationUnit) may set properties (like source)
        that depend on the dictionary being available.

        :param metadata: Optional initial metadata dictionary
        """
        self._metadata_dict: dict[str, Any] = metadata or {}
        super().__init__(*args, **kwargs)

    def getmetadata(self) -> dict[str, Any]:
        """
        Get the dictionary of metadata/field values for this unit.

        :return: The internal dictionary containing field values
        """
        return self._metadata_dict

    def setmetadata(self, newdict: dict[str, Any]) -> None:
        """
        Set the dictionary of metadata/field values for this unit.

        :param newdict: A new dictionary with field values
        """
        self._metadata_dict = newdict

    metadata = property(getmetadata, setmetadata)

    def __eq__(self, other: object) -> bool:
        """
        Compare two units including their metadata.

        Metadata dictionaries are compared by considering only non-empty values
        to handle cases where parsed units have all fields (including empty strings)
        while programmatically created units only have set fields.

        :param other: Another TranslationUnit
        :return: True if units are equal including metadata
        """
        # First check the base equality (source, target, id)
        if not super().__eq__(other):
            return False

        # Then check metadata if the other unit has it
        if isinstance(other, MetadataTranslationUnit):
            # Filter out empty string values for comparison
            # This handles the case where parsed units have all fields (with empty strings)
            # while created units only have the fields that were set
            def filter_empty(d):
                return {k: v for k, v in d.items() if v}

            return filter_empty(self._metadata_dict) == filter_empty(
                other._metadata_dict
            )

        return True

    def __hash__(self):
        """
        Generate hash including metadata.

        Only non-empty metadata values are included in the hash to match
        the equality behavior.

        :return: Hash value for the unit
        """
        # Hash the base attributes plus the non-empty metadata dict items
        base_hash = super().__hash__()
        # Filter out empty values to match __eq__ behavior
        metadata_items = tuple(
            sorted((k, v) for k, v in self._metadata_dict.items() if v)
        )
        return hash((base_hash, metadata_items))


U = TypeVar("U", bound=TranslationUnit)


class TranslationStore(Generic[U]):
    """Base class for stores for multiple translation units of type UnitClass."""

    UnitClass: type[U] = TranslationUnit  # ty:ignore[invalid-assignment]
    """The class of units that will be instantiated and used by this class"""
    Name = "Base translation store"
    """The human usable name of this store type"""
    Mimetypes: ClassVar[list[str]] = []
    """A list of MIME types associated with this store type"""
    Extensions: ClassVar[list[str]] = []
    """A list of file extensions associated with this store type"""
    _binary = False
    """Indicates whether a file should be accessed as a binary file."""
    _bound_parse_input = False
    suggestions_in_format = False
    """Indicates if format can store suggestions and alternative translation
    for a unit"""

    default_encoding = "utf-8"
    sourcelanguage = None
    targetlanguage = None

    def __init__(self, unitclass=None, encoding=None) -> None:
        """Construct a blank TranslationStore."""
        self.units = []
        if unitclass:
            self.UnitClass = unitclass
        self._encoding = encoding
        self.locationindex = {}
        self.sourceindex = {}
        self.id_index = {}
        self._indexes_ready = False
        self._plural_tags_cache: dict[tuple[str | None, int | None], list[str]] = {}

    @property
    def encoding(self):
        # self._encoding is either defined by __init__ or auto-detected from parsed file
        if self._encoding == "auto":
            return "utf-8"
        return self._encoding or self.default_encoding

    @encoding.setter
    def encoding(self, value) -> None:
        if value == "CHARSET" or value is None:
            return
        if value == "ascii":
            value = "utf-8"
        self._encoding = value

    def getsourcelanguage(self) -> str | None:
        """Get the source language for this store."""
        return self.sourcelanguage

    def setsourcelanguage(self, sourcelanguage: str) -> None:
        """Set the source language for this store."""
        self.sourcelanguage = sourcelanguage

    def gettargetlanguage(self) -> str | None:
        """Get the target language for this store."""
        return self.targetlanguage

    def settargetlanguage(self, targetlanguage: str | None) -> None:
        """Set the target language for this store."""
        self.targetlanguage = targetlanguage

    def getprojectstyle(self):
        """Get the project type for this store."""
        return getattr(self, "_project_style", None)

    def setprojectstyle(self, project_style) -> None:
        """Set the project type for this store."""
        self._project_style = project_style

    def unit_iter(self) -> Generator[U]:
        """Iterator over all the units in this store."""
        yield from self.units

    def getunits(self) -> list[U]:
        """Return a list of all units in this store."""
        return list(self.unit_iter())

    def addunit(self, unit: U) -> None:
        """
        Append the given unit to the object's list of units.

        This method should always be used rather than trying to modify the
        list manually.

        :param unit: The unit that will be added.
        """
        remaining = _parsed_unit_limit.get()
        if remaining is not None:
            if remaining == 0:
                raise ParseError("translation file exceeds the unit extraction limit")
            _parsed_unit_limit.set(remaining - 1)
        self._indexes_ready = False
        unit._store = self
        self.units.append(unit)

    def removeunit(self, unit: U) -> None:
        """
        Remove the given unit from the store and detach it.

        This method should always be used rather than trying to modify the
        list manually.

        :param unit: The unit that will be removed.
        """
        if isinstance(unit, NamedPluralUnit):
            unit.snapshot_plural_locale()
        self.units.remove(unit)
        self.remove_unit_from_index(unit)
        self._indexes_ready = False
        unit._store = None

    def addsourceunit(self, source: str) -> U:
        """Add and returns a new unit with the given source string."""
        unit = self.UnitClass(source)
        self.addunit(unit)
        return unit

    def findid(self, id):
        """Find unit with matching id by checking id_index."""
        self.require_index()
        return self.id_index.get(id)

    def findunit(self, source: str) -> U | None:
        """Find the unit with the given source string."""
        self.require_index()
        if source in self.sourceindex:
            return self.sourceindex[source][0]
        return None

    def findunits(self, source: str) -> list[U] | None:
        """Find the units with the given source string."""
        self.require_index()
        if source in self.sourceindex:
            return self.sourceindex[source]
        return None

    def translate(self, source: str) -> str | None:
        """Return the translated string for a given source string."""
        unit = self.findunit(source)
        if unit and unit.target:
            return unit.target
        return None

    def remove_unit_from_index(self, unit) -> None:
        """Remove a unit from source and locaton indexes."""
        unit_id = unit.getid()
        if self.id_index.get(unit_id) is unit:
            del self.id_index[unit_id]
            # makeindex() selects the last nonblank, nonheader unit for an ID.
            # Keep that behavior when removing one of several duplicates.
            for candidate in reversed(self.units):
                if (
                    candidate is not unit
                    and candidate.getid() == unit_id
                    and not (candidate.isheader() or candidate.isblank())
                ):
                    self.id_index[unit_id] = candidate
                    break

        def remove_source(source) -> None:
            if source in self.sourceindex:
                self.sourceindex[source].remove(unit)
                if len(self.sourceindex[source]) == 0:
                    del self.sourceindex[source]

        if unit.hasplural():
            for source in unit.source.strings:
                remove_source(source)
        else:
            remove_source(unit.source)

        for location in unit.getlocations():
            if location in self.locationindex and self.locationindex[location] == unit:
                del self.locationindex[location]

    def add_unit_to_index(self, unit) -> None:
        """Add a unit to source and location indices."""
        unit_id = unit.getid()
        if unit_id is not None:
            self.id_index[unit_id] = unit

        def insert_unit(source) -> None:
            if source is None:
                return
            if source not in self.sourceindex:
                self.sourceindex[source] = [unit]
            else:
                self.sourceindex[source].append(unit)

        if unit.hasplural():
            for source in unit.source.strings:
                insert_unit(source)
        else:
            insert_unit(unit.source)

        for location in unit.getlocations():
            # If locations aren't unique, keep the first unit.
            if location not in self.locationindex:
                # FIXME: maybe better store a list of units like sourceindex in
                # case there are several units with the same location.
                self.locationindex[location] = unit

    def _invalidate_indexes(self) -> None:
        """Discard indexes so the next lookup rebuilds them."""
        self._indexes_ready = False
        self.locationindex = {}
        self.sourceindex = {}
        self.id_index = {}

    def makeindex(self) -> None:
        """
        Indexes the items in this store. At least .sourceindex should be
        useful.
        """
        self._indexes_ready = False
        self.locationindex = {}
        self.sourceindex = {}
        self.id_index = {}
        for index, unit in enumerate(self.units):
            unit.index = index
            if not (unit.isheader() or unit.isblank()):
                self.add_unit_to_index(unit)
        self._indexes_ready = True

    def require_index(self) -> None:
        """Make sure source index exists."""
        if not self._indexes_ready:
            self.makeindex()

    def getids(self):
        """Return a list of unit ids."""
        self.require_index()
        return self.id_index.keys()

    def __getstate__(self):
        odict = self.__dict__.copy()
        # fileobj is generally not picklable
        odict["fileobj"] = None
        return odict

    def __bytes__(self) -> bytes:
        out = BytesIO()
        self.serialize(out)
        return out.getvalue()

    def serialize(self, out: IO[bytes]) -> None:
        """
        Converts to a bytes representation that can be parsed back using
        :meth:`~.TranslationStore.parsestring`.
        `out` should be an open file-like objects to write to.

        .. note::

           This method should be overridden by subclasses to provide
           format-specific serialization.
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} does not implement serialize(). "
            "Subclasses must provide their own serialization method."
        )

    def isempty(self):
        """Return True if the object doesn't contain any translation units."""
        if len(self.units) == 0:
            return True
        return all(not unit.istranslatable() for unit in self.units)

    def _assignname(self) -> None:
        """
        Tries to work out what the name of the filesystem file is and
        assigns it to .filename.
        """
        fileobj = getattr(self, "fileobj", None)
        if fileobj:
            filename = getattr(fileobj, "name", None)
            if not filename:
                filename = getattr(fileobj, "filename", None)
            if filename:
                self.filename = filename

    @classmethod
    def parsestring(cls, storestring):
        """Convert the string representation back to an object."""
        newstore = cls()
        if isinstance(storestring, str):
            cls._check_parse_input_size(storestring)
            # parse() is expecting bytes
            storestring = storestring.encode(cls.default_encoding)
        newstore.parse(storestring)
        return newstore

    @staticmethod
    def fallback_detection(text: bytes) -> EncodingDict:
        """Simple detection based on BOM in case chardet is not available."""
        for bom, encoding in ENCODING_BOMS:
            if text.startswith(bom):
                return {"encoding": encoding, "confidence": 1.0}
        return {"encoding": None, "confidence": None}

    def detect_encoding(
        self, text: bytes, default_encodings: list[str] | None = None
    ) -> tuple[str | None, str | None]:
        """
        Try to detect a file encoding from `text`, using either the chardet lib
        or by trying to decode the file.

        With automatic detection, text with non-ASCII characters is read as
        UTF-8 if it is valid UTF-8 without NUL bytes. Set the encoding of the
        store to read it in a different one.
        """
        if not default_encodings:
            default_encodings = ["utf-8"]

        # Purposefully accessed the internal _encoding, as encoding is never 'auto'
        if self._encoding == "auto" and not text.isascii() and b"\0" not in text:
            # Text in another encoding is hardly ever valid UTF-8, while the
            # detection can mistake short UTF-8 text for a different encoding.
            encoding = "utf-8-sig" if text.startswith(codecs.BOM_UTF8) else "utf-8"
            try:
                return text.decode(encoding), encoding
            except UnicodeDecodeError:
                pass

        detected_encoding: EncodingDict
        try:
            # ruff:ignore[import-outside-top-level]
            # pylint: disable-next=import-outside-toplevel
            from charset_normalizer import detect
        except ImportError:
            detected_encoding = self.fallback_detection(text)
        else:
            detected_encoding = detect(text)
            if (
                detected_encoding["confidence"] is None
                or detected_encoding["confidence"] < 0.48
            ):
                detected_encoding["encoding"] = None
            elif detected_encoding["encoding"] == "ascii":
                detected_encoding["encoding"] = self.encoding
            elif detected_encoding["encoding"]:
                detected_encoding["encoding"] = detected_encoding["encoding"].lower()

        encodings = []
        # Purposefully accessed the internal _encoding, as encoding is never 'auto'
        if self._encoding == "auto":
            if (
                detected_encoding["encoding"]
                and detected_encoding["encoding"] not in encodings
            ):
                encodings.append(detected_encoding["encoding"])
            for encoding in default_encodings:
                if encoding not in encodings:
                    encodings.append(encoding)
        elif detected_encoding["encoding"]:
            if "-" in detected_encoding["encoding"]:
                encoding, suffix = detected_encoding["encoding"].rsplit("-", 1)
            else:
                encoding = detected_encoding["encoding"]
                suffix = None

            # Different charset, just with BOM
            if encoding == self.encoding and suffix == "sig":
                encodings.append(detected_encoding["encoding"])
            elif detected_encoding["encoding"] != self.encoding:
                logger.warning(
                    "trying to parse %s with encoding: %s but "
                    "detected encoding is %s (confidence: %s)",
                    self.filename,
                    self.encoding,
                    detected_encoding["encoding"],
                    detected_encoding["confidence"],
                )
            encodings.append(self.encoding)
        else:
            encodings.append(self.encoding)

        for encoding in encodings:
            try:
                r_text = str(text, encoding)
                r_encoding = encoding
                break
            except UnicodeDecodeError:
                r_text = None
                r_encoding = None
        if r_encoding == "ascii":
            r_encoding = "utf-8"
        return r_text, r_encoding

    def parse(self, data) -> None:
        """
        Parser to process the given source string.

        .. note::

           This method should be overridden by subclasses to provide
           format-specific parsing.
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} does not implement parse(). "
            "Subclasses must provide their own parsing method."
        )

    def savefile(self, storefile) -> None:
        """Write the string representation to the given file (or filename)."""
        self._write_savefile(storefile, self.serialize)

    def _write_savefile(self, storefile, write: Callable[[IO[bytes]], object]) -> None:
        if isinstance(storefile, (str, os.PathLike)):
            storefile = open(storefile, "wb")
        self.fileobj = storefile
        self._assignname()
        try:
            write(storefile)
        finally:
            storefile.close()

    def _get_save_filename(self) -> str:
        fileobj = getattr(self, "fileobj", None)
        if fileobj:
            fileobj.close()
            filename = getattr(fileobj, "name", getattr(fileobj, "filename", None))
        else:
            filename = getattr(self, "filename", None)
        if not filename:
            raise ValueError("No file or filename to save to")
        return filename

    def save(self) -> None:
        """Save to the file that data was originally read from, if available."""
        with open(self._get_save_filename(), "wb") as fileobj:
            self.savefile(fileobj)

    @classmethod
    def _parse_input_byte_limit(cls) -> int | None:
        if (
            cls._bound_parse_input
            and (remaining := get_parsed_unit_limit()) is not None
        ):
            return max(1024 * 1024, 1024 * remaining)
        return None

    @classmethod
    def _check_parse_input_size(cls, data: str | bytes) -> None:
        limit = cls._parse_input_byte_limit()
        if limit is None:
            return
        if len(data) > limit:
            raise ParseError(f"input exceeds the {limit} byte parse limit")
        if isinstance(data, str) and len(data) > limit // 4 and not data.isascii():
            size = 0
            for start in range(0, len(data), _PARSE_INPUT_CHUNK_SIZE):
                chunk = data[start : start + _PARSE_INPUT_CHUNK_SIZE]
                size += len(chunk.encode("utf-8", errors="surrogatepass"))
                if size > limit:
                    raise ParseError(f"input exceeds the {limit} byte parse limit")

    @classmethod
    def _read_parse_input(cls, handle: IO[Any]) -> str | bytes:
        limit = cls._parse_input_byte_limit()
        if limit is None:
            return handle.read()
        chunks: list[Any] = []
        size = 0
        binary = False
        while True:
            remaining = limit - size
            if binary:
                request = min(_PARSE_INPUT_CHUNK_SIZE, remaining + 1)
            else:
                # Until the first read, assume this may be a text stream.
                request = max(1, min(_PARSE_INPUT_CHUNK_SIZE, remaining) // 4)
            chunk = handle.read(request)
            if not chunk:
                break
            binary = not isinstance(chunk, str)
            size += (
                len(chunk)
                if binary
                else len(chunk.encode("utf-8", errors="surrogatepass"))
            )
            if size > limit:
                raise ParseError(f"input exceeds the {limit} byte parse limit")
            chunks.append(chunk)
        if isinstance(chunk, str):
            return "".join(chunks)
        return b"".join(chunks)

    @classmethod
    def _from_handle(cls, storehandle):
        storestring = cls._read_parse_input(storehandle)
        newstore = cls.parsestring(storestring)
        newstore.fileobj = storehandle
        newstore._assignname()
        return newstore

    @classmethod
    def parsefile(cls, storefile):
        """
        Read and parse the given file path or file-like object.

        When passed a filename, this method opens and closes the file
        internally. When passed an existing readable file object, it consumes
        and closes that handle for compatibility with the historical API.
        """
        if isinstance(storefile, str):
            with open(storefile, "rb") as storehandle:
                return cls._from_handle(storehandle)
        mode = getattr(storefile, "mode", "rb")
        # For some reason GzipFile returns 1, so we have to test for that here
        if mode == 1 or "r" in mode:
            newstore = cls._from_handle(storefile)
            storefile.close()
            return newstore

        newstore = cls()
        newstore.fileobj = storefile
        newstore._assignname()
        return newstore

    @property
    def merge_on(self) -> str:
        """
        The matching criterion to use when merging on.

        :return: The default matching criterion for all the subclasses.
        """
        return "id"

    def get_base_locale_code(self) -> str:
        return _base_locale_code(self.gettargetlanguage())

    def get_plural_tags(
        self, target: list[str] | str | multistring | None = None
    ) -> list[str]:
        plural_count = None
        if target is not None:
            if isinstance(target, multistring):
                plural_count = len(target.strings)
            elif isinstance(target, list):
                plural_count = len(target)
            else:
                plural_count = 1
        cache_key = (self.gettargetlanguage(), plural_count)
        if cache_key not in self._plural_tags_cache:
            self._plural_tags_cache[cache_key] = get_cldr_plural_tags(
                self.get_base_locale_code(), plural_count
            )
        return self._plural_tags_cache[cache_key]


class UnitId:
    KEY_SEPARATOR = "."
    INDEX_SEPARATOR = ""

    def __init__(self, parts) -> None:
        self.parts = parts

    def __str__(self) -> str:
        def fmt(element, key) -> str:
            if element == "key":
                return f"{self.KEY_SEPARATOR}{key}"
            if element == "index":
                return f"{self.INDEX_SEPARATOR}[{key}]"
            raise ValueError(f"Unsupported element: {element}")

        return "".join(starmap(fmt, self.parts))

    def extend(self, key, value):
        return self.__class__([*self.parts, (key, value)])

    @classmethod
    def from_key(cls, text: str) -> UnitId:
        return cls([("key", text)])

    @classmethod
    def from_string(cls, text: str) -> UnitId:
        result: list[tuple[Literal["key", "index"], str | int]] = []
        # Strip possible leading separator
        text = text.removeprefix(cls.KEY_SEPARATOR)
        for item in text.split(cls.KEY_SEPARATOR):
            bracepos = item.find("[")
            endbracepos = item.find("]")
            while (
                (bracepos := item.find("[")) != -1
                and (endbracepos := item.find("]")) != -1
                and item[bracepos + 1 : endbracepos].isdigit()
            ):
                if bracepos > 0:
                    result.append(("key", item[:bracepos]))
                    item = item[bracepos:]
                    endbracepos -= bracepos
                    bracepos = 0
                result.append(("index", int(item[bracepos + 1 : endbracepos])))
                item = item[endbracepos + 1 :]
            if item:
                result.append(("key", item))
        if not result:
            result.append(("key", ""))
        return cls(result)

    def __eq__(self, other):
        return self.parts == other.parts

    def __repr__(self) -> str:
        return f"<UnitId:{self.parts}>"


class DictUnit(TranslationUnit):
    """
    A unit whose ID is a path of keys and indexes.

    The shared ``validate_id`` checks basic safety only. A path can be
    normalized or interpreted differently by a concrete dictionary format;
    it does not promise an exact round trip for JSON, TOML, YAML, or plist.
    """

    IdClass = UnitId
    # Factory for mappings created while serializing nested values.
    dict_factory: Callable[[], dict] = dict

    def __init__(self, source=None) -> None:
        super().__init__(source)
        self._unitid = None

    def get_unitid(self) -> UnitId:
        if self._unitid is None:
            self._unitid = self.IdClass.from_string(self._id)
        return self._unitid

    def storevalue(self, output, value, override_key=None, unset=False) -> None:
        if isinstance(value, multistring):
            value = str(value)
        parent = target = output
        parts = self.get_unitid().parts
        key = None
        for pos, part in enumerate(parts[:-1]):
            element, key = part
            use_list = parts[pos + 1][0] == "index"
            default = list if use_list else self.dict_factory
            if element == "index":
                while len(target) <= key and not unset:
                    target.append(default())
            elif element == "key":
                if key not in target:
                    target[key] = default()
            else:
                raise ValueError(f"Unsupported element: {element}")
            if not use_list and isinstance(target[key], list):
                # Convert list to dict if needed
                target[key] = dict(enumerate(target[key]))
            elif use_list and isinstance(target[key], dict):
                # Replace with an empty list if needed (this loses previous content)
                target[key] = []
            elif not isinstance(target[key], list if use_list else dict):
                # Replace a stale scalar when the structure has changed
                target[key] = default()
            parent = target
            target = target[key]
        if override_key:
            child_element, child_key = "key", override_key
        else:
            child_element, child_key = parts[-1]
        if child_element == "key":
            if unset:
                del target[child_key]
                # Remove empty dict from parent
                if not target and key:
                    del parent[key]
            elif target.get(child_key, MISSING) != value:
                target[child_key] = value
        elif child_element == "index":
            if len(target) <= child_key:
                if not unset:
                    # Add placeholders to the list
                    while len(target) < child_key:
                        target.append(None)
                    target.append(value)
            elif unset:
                del target[child_key]
            else:
                target[child_key] = value
        else:
            raise ValueError(f"Unsupported element: {child_element}")

    def storevalues(self, output) -> None:
        raise NotImplementedError

    def getvalue(self):
        """Returns dictionary for serialization."""
        result = {}
        self.storevalues(result)
        return result

    def setid(self, value, unitid=None) -> None:
        self._invalidate_store_indexes()
        if self._store is not None:
            self._store._rename_unit(self, unitid or self.IdClass.from_string(value))
        self._id = value
        self._unitid = unitid

    def set_unitid(self, unitid) -> None:
        # Set _unitid first to avoid need to re-construct it from id
        self.setid(str(unitid), unitid)


T = TypeVar("T", bound=DictUnit)


class DictStore(TranslationStore[T]):
    def _rename_unit(self, unit: T, unitid: UnitId) -> None:
        """Update any retained document when an attached unit changes its key."""

    def _get_rename_parent(self, document, unit: T, new: UnitId):
        """Validate an in-place mapping-key rename in a retained document."""
        old = unit.get_unitid()
        if old.parts == new.parts:
            return None
        if any(
            other is not unit and other.get_unitid().parts == new.parts
            for other in self.units
        ):
            raise ValueError(f"Key already exists: {new}")
        self._check_document_key(document, new)
        if not old.parts:
            return None
        parent = document
        try:
            for _kind, key in old.parts[:-1]:
                parent = parent[key]
            _ = parent[old.parts[-1][1]]
        except (KeyError, IndexError, TypeError):
            # A newly added unit might not have been serialized yet.
            return None
        if (
            not new.parts
            or old.parts[:-1] != new.parts[:-1]
            or old.parts[-1][0] != "key"
            or new.parts[-1][0] != "key"
        ):
            raise ValueError("Renaming is only supported within the same mapping")
        return parent

    @staticmethod
    def _check_document_key(document, unitid: UnitId) -> None:
        """Reject existing keys, including entries not represented by units."""
        if not unitid.parts:
            return
        try:
            for _kind, key in unitid.parts:
                document = document[key]
        except (KeyError, IndexError, TypeError):
            return
        raise ValueError(f"Key already exists: {unitid}")

    def get_root_node(self):
        if self.units and all(
            unit.get_unitid().parts[0][0] == "index" for unit in self.units
        ):
            return []
        return {}

    def serialize_units(self, output) -> None:
        for unit in self.unit_iter():
            unit.storevalues(output)
