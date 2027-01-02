#
# Copyright 2025 translate-toolkit contributors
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

r"""Class that manages TOML data files for translation."""

from __future__ import annotations

import uuid
from datetime import date, time
from typing import IO, TYPE_CHECKING, Any

from tomlkit import TOMLDocument, document, loads
from tomlkit.exceptions import TOMLKitError
from tomlkit.items import AbstractTable
from tomlkit.items import Comment as TOMLComment

from translate.lang.data import cldr_plural_categories
from translate.misc.multistring import multistring
from translate.storage import base

if TYPE_CHECKING:
    from collections.abc import Generator
    from io import BytesIO


class TOMLUnit(base.DictUnit):
    """
    A TOML translation unit.

    Represents a single translatable string extracted from a TOML file.
    """

    def __init__(self, source=None, **kwargs) -> None:
        """Initialize a TOML unit with optional source text."""
        # Ensure we have ID (for serialization)
        if source:
            self.source = source
            self._id = hex(hash(source))
        else:
            self._id = str(uuid.uuid4())
        super().__init__(source)

    def setid(self, value, unitid=None) -> None:
        """Set the unit ID, stripping leading separator if present."""
        self._invalidate_store_indexes()
        # Strip leading separator from the string representation
        if isinstance(value, str) and value.startswith(self.IdClass.KEY_SEPARATOR):
            value = value[len(self.IdClass.KEY_SEPARATOR) :]
        super().setid(value, unitid)

    @property
    def source(self):
        """Source text (alias for target in monolingual format)."""
        return self.target

    @source.setter
    def source(self, source) -> None:
        """Set the source text (alias for target in monolingual format)."""
        self._invalidate_store_indexes()
        self.target = source

    def getid(self):
        """Get the unit identifier."""
        return self._id

    def getcontext(self):
        return self._id

    def getlocations(self):
        """Get the location(s) of this unit (returns the ID as a single-element list)."""
        return [self.getid()]

    def convert_target(self):
        """Convert the target value for serialization (returns as-is for plain TOML)."""
        return self.target

    def storevalues(self, output: dict[str, Any] | list[Any]) -> None:
        """Store this unit's value in the output structure."""
        self.storevalue(output, self.convert_target())


class TOMLFile(base.DictStore[TOMLUnit]):
    """
    A TOML localization file.

    Handles plain TOML files with key-value pairs and nested structures.
    Uses tomlkit library to preserve formatting and comments during roundtrips.
    """

    UnitClass = TOMLUnit

    def __init__(self, inputfile=None, **kwargs) -> None:
        """Construct a TOML file, optionally reading from inputfile."""
        super().__init__(**kwargs)
        self.filename = ""
        self._original = self.get_root_node()
        if inputfile is not None:
            self.parse(inputfile)

    def get_root_node(self) -> TOMLDocument:
        """Return an empty root node for serialization."""
        return document()

    def serialize(self, out: IO[bytes]) -> None:
        """Serialize the store to a file."""
        # Always start with valid root even if original file was empty
        if self._original is None:
            self._original = self.get_root_node()

        self.serialize_units(self._original)

        # Convert TOMLDocument to string
        result = self._original.as_string()
        # Add trailing newline if not empty and not already present
        if result and not result.endswith("\n"):
            result += "\n"

        # Write to file
        out.write(result.encode(self.encoding))

    def _get_key_comment(
        self, table: AbstractTable | TOMLDocument | None, key: str | int | None
    ) -> str | None:
        """
        Extract the comment that appears before a key in a TOML table.

        TOML comments appear in the body as (None, Comment) tuples.
        Returns comment text without the '#' prefix, or None if no comment.
        """
        if not isinstance(table, (AbstractTable, TOMLDocument)):
            return None

        # Check if the table has a body attribute
        if not hasattr(table, "body"):
            return None

        # Find comments that appear before this key in the body
        comments = []

        for item in table.body:  # ty:ignore[not-iterable]
            if not isinstance(item, tuple) or len(item) != 2:
                continue

            item_key, item_value = item

            # If this is our key, we found it
            if item_key is not None and str(item_key).strip() == str(key):
                # Return the collected comments for this key
                return "\n".join(comments) if comments else None

            # If we hit another key before finding ours, reset comments
            if item_key is not None:
                comments = []
                continue

            # Collect comments that appear before our key
            # Check if this is a Comment (not Whitespace)
            if item_key is None and isinstance(item_value, TOMLComment):
                # Get the comment text directly
                comment_text = str(item_value)
                if comment_text.startswith("#"):
                    comments.append(comment_text[1:].strip())

        return None

    def _parse_dict(
        self,
        data: AbstractTable | TOMLDocument,
        prev: base.UnitId,
    ) -> Generator[tuple[base.UnitId, str | TOMLUnit, str | None]]:
        """Parse a TOML table/dictionary recursively, yielding units."""
        for k, v in data.items():
            yield from self._flatten(v, prev.extend("key", k), parent_map=data, key=k)

    def _flatten(
        self,
        data: AbstractTable | TOMLDocument,
        prev: base.UnitId | None = None,
        parent_map: AbstractTable | TOMLDocument | None = None,
        key: str | int | None = None,
    ) -> Generator[tuple[base.UnitId, str | TOMLUnit, str | None]]:
        """
        Flatten TOML structure recursively into translatable units.

        Converts nested TOML structures into flat units with hierarchical IDs
        and extracts comments associated with keys when available.
        """
        if prev is None:
            prev = self.UnitClass.IdClass([])
        if isinstance(data, (AbstractTable, TOMLDocument)):
            yield from self._parse_dict(data, prev)
        elif isinstance(data, str):
            yield (prev, data, self._get_key_comment(parent_map, key))
        elif isinstance(data, (bool, int, float)):
            yield (prev, str(data), self._get_key_comment(parent_map, key))
        elif isinstance(data, list):
            for k, v in enumerate(data):
                yield from self._flatten(
                    v, prev.extend("index", k), parent_map=data, key=k
                )
        elif data is None or isinstance(data, (date, time)):
            # Dates and times are not translatable; left as is in the output.
            pass
        else:
            raise ValueError(
                "We don't handle these values:\n"
                f"Type: {type(data)}\n"
                f"Data: {data}\n"
                f"Previous: {prev}"
            )

    def parse(self, input: str | bytes | BytesIO) -> None:  # ty:ignore[lost-keyword-for-regular-parameter]
        """
        Parse the given file, file object, or string content.

        Extracts translatable units from TOML content and stores them
        with their associated comments.
        """
        if hasattr(input, "name"):
            self.filename = input.name
        elif not getattr(self, "filename", ""):
            self.filename = ""
        if hasattr(input, "read"):
            src = input.read()  # ty:ignore[not-callable]
            input.close()  # ty:ignore[missing-union-attribute]
            input = src
        if isinstance(input, bytes):
            input = input.decode(self.encoding)
        try:
            self._original = loads(input)
        except TOMLKitError as e:
            raise base.ParseError(e) from e

        for k, data, comment in self._flatten(self._original):
            unit = data if isinstance(data, TOMLUnit) else self.UnitClass(data)
            unit.set_unitid(k)
            if comment:
                unit.addnote(comment, origin="developer")
            self.addunit(unit)

    def removeunit(self, unit: TOMLUnit) -> None:
        """Remove a unit from the store and its underlying TOML structure."""
        if self._original is not None:
            unit.storevalue(self._original, None, unset=True)
        super().removeunit(unit)

    def _rename_unit(self, unit: TOMLUnit, unitid: base.UnitId) -> None:
        previous = unit.get_unitid()
        parent = self._get_rename_parent(self._original, unit, unitid)
        if parent is None:
            return
        old_key = previous.parts[-1][1]
        new_key = unitid.parts[-1][1]
        # tomlkit's container replacement retains the key's position, trivia,
        # and preceding comments; pop/assignment would move it to the end.
        container = parent.value if isinstance(parent, AbstractTable) else parent
        value = container.item(old_key)
        if hasattr(value, "invalidate_display_name"):
            value.invalidate_display_name()
        container._replace(old_key, new_key, value)
        # Renaming a scalar updates the body and key map, but tomlkit leaves
        # the dict backing the container (and its enclosing table) unchanged.
        dict.update(container, {new_key: value.value})
        if isinstance(parent, AbstractTable):
            dict.pop(parent, old_key)
            dict.update(parent, {new_key: value})


class GoI18nTOMLUnit(base.NamedPluralUnit, TOMLUnit):
    """
    A TOML entry for Go i18n format with plural support.

    Handles CLDR plural categories (zero, one, two, few, many, other) for
    pluralized strings used in Go applications and Hugo static sites.
    """

    _minimum_named_forms = 2
    rich_source = base.TranslationUnit.rich_target

    def hasplural(self) -> bool:
        """Check if this unit contains plural strings (more than one form)."""
        return isinstance(self.target, multistring) and len(self.target.strings) > 1

    @staticmethod
    def _merge_positional(target, tags, existing):
        forms = base.NamedPluralUnit._merge_positional(target, tags, existing)
        if existing and len(forms) < 2 <= len(existing):
            raise ValueError("Go-i18n plural tables require at least two categories")
        return forms

    def _get_plural_forms(self) -> dict[str, str] | None:
        forms = super()._get_plural_forms()
        return forms if forms is not None and len(forms) >= 2 else None

    def _merge_named_target(self, forms) -> None:
        if len(forms) < 2:
            forms = {**dict.fromkeys(self.plural_forms or {}, ""), **forms}
        super()._merge_named_target(forms)

    def _replace_plural_forms(self, forms: dict[str, str]) -> None:
        if len(forms) < self._minimum_named_forms:
            raise ValueError("Go-i18n plural tables require at least two categories")
        super()._replace_plural_forms(forms)

    def storevalues(self, output) -> None:
        forms = self._get_plural_forms()
        if forms is None:
            super().storevalues(output)
            return
        table = output
        try:
            for _, key in self.get_unitid().parts:
                table = table[key]
        except (KeyError, IndexError, TypeError):
            table = None
        if not isinstance(table, dict):
            self.storevalue(output, forms)
            return
        for tag in list(table):
            if tag not in forms:
                del table[tag]
        for tag, value in forms.items():
            if table.get(tag) != value:
                table[tag] = value

    def convert_target(self) -> str | dict[str, str | None]:
        """
        Convert the target value for serialization.

        For Go i18n format, returns a dict with CLDR plural category keys.
        Singular strings are wrapped in {"other": value} to preserve structure.
        """
        if not isinstance(self.target, multistring):
            # For Go i18n format, even singular strings should be in a dict with "other" key
            # to preserve the table structure
            return {"other": self.target}

        tags = self._store.get_plural_tags(self.target)  # ty:ignore[missing-union-attribute]

        # Sync plural_strings elements to plural_tags count.
        strings = self.sync_plural_count(self.target, tags)
        if any(strings):
            # Replace blank strings by None to distinguish not completed translations
            strings = [string or None for string in strings]

        # Return a dict with plural tags as keys
        return dict(zip(tags, strings, strict=True))


class GoI18nTOMLFile(TOMLFile):
    """
    TOML file for Go i18n format with plural support.

    This format uses CLDR plural categories (zero, one, two, few, many, other)
    as keys for pluralized strings. It's commonly used by:
    - Go applications using the go-i18n library
    - Hugo static site generators (e.g., Anatole theme)
    - Let's Encrypt website translations

    Example::

        [reading_time]
        one = "One minute to read"
        other = "{{ .Count }} minutes to read"

        [category]
        other = "category"  # Single "other" key treated as singular

    """

    UnitClass = GoI18nTOMLUnit

    def addunit(self, unit) -> None:
        if isinstance(unit, GoI18nTOMLUnit):
            unit.bind_plural_projection(self)
        super().addunit(unit)

    def _parse_dict(
        self,
        data: AbstractTable | TOMLDocument,
        prev: base.UnitId,
    ) -> Generator[tuple[base.UnitId, str | TOMLUnit, str | None]]:
        """
        Parse a TOML table, checking for plural forms.

        Detects pluralized strings where all keys are CLDR plural categories.
        Special case: a table with only "other" key is treated as singular.
        """
        # Special case: table with only "other" key is treated as singular
        if data and len(data) == 1 and "other" in data:
            yield (prev, str(data["other"]), None)
            return

        # Does this look like a plural?
        # Need at least 2 keys and all keys must be CLDR plural categories
        if data and len(data) >= 2 and all(x in cldr_plural_categories for x in data):
            forms = dict(data.items())
            tags = [tag for tag in cldr_plural_categories if tag in forms]
            unit = self.UnitClass()
            assert isinstance(unit, GoI18nTOMLUnit)
            if not all(isinstance(text, str) for text in forms.values()):
                raise base.ParseError("Plural forms must contain strings")
            unit.set_plural_projection(forms, tags)
            yield prev, unit, None
            return

        # Handle normal dict
        yield from super()._parse_dict(data, prev)
