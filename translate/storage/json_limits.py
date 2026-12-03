"""Count JSON structure and translation entries without building a document."""

from __future__ import annotations

import re
from json import JSONDecodeError, JSONDecoder
from typing import TYPE_CHECKING, NamedTuple

from translate.storage import base

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

_WHITESPACE = re.compile(r"[ \t\r\n]*")
_STRING_SPECIAL = re.compile(r'["\\\x00-\x1f]')
_ESCAPE = re.compile(r'["\\/bfnrt]|u[0-9a-fA-F]{4}')
_SCALAR = re.compile(
    r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|"
    r"true|false|null|NaN|-?Infinity"
)
_MAX_DEPTH = 128
_KEY_DECODER = JSONDecoder()


class JsonMember(NamedTuple):
    is_string: bool
    units: int


_COUNTED_STRINGS = (JsonMember(True, 0), JsonMember(True, 1))
_COUNTED_SCALARS = (JsonMember(False, 0), JsonMember(False, 1))


def matches_filter(stop, key, parent_key) -> bool:
    return stop is None or (key if isinstance(key, str) else parent_key) in stop


class JsonPreflight:
    """Scan JSON with one cursor, retaining only information needed to count units."""

    def __init__(self, text: str, max_units: int, *, line_comments: bool) -> None:
        self.text = text
        self.position = 0
        self.max_units = max_units
        self.structure_limit = base.get_parse_structure_limit(max_units)
        self.line_comments = line_comments
        self.depth = 0
        self.structures = 0

    def _error(self, message: str) -> JSONDecodeError:
        return JSONDecodeError(message, self.text, self.position)

    def _add_structure(self) -> None:
        self.structures += 1
        if self.structures > self.structure_limit:
            raise base.ParseError(
                f"JSON exceeds the {self.structure_limit} structure parse limit"
            )

    def check_units(self, units: int) -> None:
        if units > self.max_units:
            raise base.ParseError("translation file exceeds the unit extraction limit")

    def kind(self) -> str:
        """Return the next non-whitespace character without consuming it."""
        while True:
            whitespace = _WHITESPACE.match(self.text, self.position)
            assert whitespace is not None
            self.position = whitespace.end()
            if not self.line_comments or not self.text.startswith("//", self.position):
                return self.text[self.position : self.position + 1]
            newline = self.text.find("\n", self.position + 2)
            self.position = len(self.text) if newline == -1 else newline + 1

    def finish(self) -> None:
        if self.kind():
            raise self._error("Extra data")

    def _items(self, closing: str) -> Iterator[int]:
        self._add_structure()
        self.depth += 1
        if self.depth > _MAX_DEPTH:
            raise base.ParseError(f"JSON exceeds the {_MAX_DEPTH} nesting parse limit")
        self.position += 1
        index = 0
        if self.kind() != closing:
            while True:
                yield index
                separator = self.kind()
                if separator == closing:
                    break
                if separator != ",":
                    raise self._error("Expecting ',' delimiter")
                self._add_structure()
                self.position += 1
                index += 1
        self.position += 1
        self.depth -= 1

    def _skip_string(self) -> None:
        self.position += 1
        while match := _STRING_SPECIAL.search(self.text, self.position):
            self.position = match.end()
            if match[0] == '"':
                return
            if match[0] != "\\":
                raise self._error("Invalid control character")
            escape = _ESCAPE.match(self.text, self.position)
            if escape is None:
                raise self._error("Invalid escape")
            self.position = escape.end()
        raise self._error("Unterminated string")

    def _object_key(self, *, decode: bool) -> str:
        if self.kind() != '"':
            raise self._error("Expecting property name enclosed in double quotes")
        key = ""
        if decode:
            # The opening quote ensures the decoder reads only this key.
            key, self.position = _KEY_DECODER.raw_decode(self.text, self.position)
        else:
            self._skip_string()
        if self.kind() != ":":
            raise self._error("Expecting ':' delimiter")
        self.position += 1
        return key

    def _keys(self) -> Iterator[str]:
        for _ in self._items("}"):
            yield self._object_key(decode=True)

    def skip(self) -> None:
        """Validate one value's syntax and bounds without constructing its value."""
        kind = self.kind()
        if kind == "{":
            for _ in self._items("}"):
                self._object_key(decode=False)
                self.skip()
        elif kind == "[":
            for _ in self._items("]"):
                self.skip()
        elif kind == '"':
            self._skip_string()
        else:
            scalar = _SCALAR.match(self.text, self.position)
            if scalar is None:
                raise self._error("Expecting value")
            self.position = scalar.end()

    def count_entries(
        self,
        kind: str,
        *,
        wrapper: str | None = None,
        key_group: Callable[[str], str | None] | None = None,
        stable: bool = True,
    ) -> int:
        """Count immediate entries, optionally in the last value of a wrapper key."""
        if wrapper is not None and self.kind() == "{":
            count = 0
            for key in self._keys():
                if key == wrapper:
                    count = self.count_entries(kind, key_group=key_group, stable=False)
                else:
                    self.skip()
            return count
        if wrapper is not None or self.kind() != kind:
            self.skip()
            return 0

        if kind == "[":
            count = 0
            for index in self._items("]"):
                count = min(index + 1, self.max_units + 1)
                if stable:
                    self.check_units(count)
                self.skip()
            return count

        seen: set[str] = set()
        for key in self._keys():
            group = key if key_group is None else key_group(key)
            if group is not None and len(seen) <= self.max_units:
                seen.add(group)
                if stable:
                    self.check_units(len(seen))
            self.skip()
        return len(seen)

    def count_nested(
        self,
        stop,
        groups: Callable[[Mapping[str, JsonMember]], Iterator[tuple[str, list[str]]]]
        | None,
        *,
        name: str | int | None = None,
        parent_name: str | int | None = None,
        stable: bool = True,
    ) -> JsonMember:
        """Count scalar leaves, accounting for replacements and plural groups."""
        kind = self.kind()
        if kind == "{":
            members: dict[str, JsonMember] = {}
            for key in self._keys():
                member = self.count_nested(
                    stop, groups, name=key, parent_name=name, stable=False
                )
                if member.units or groups is not None:
                    members[key] = member
                else:
                    members.pop(key, None)
            if groups is None:
                count = sum(member.units for member in members.values())
            else:
                count = 0
                for key, plural in groups(members):
                    count += 1 if plural else members[key].units
                    if count > self.max_units:
                        break
        elif kind == "[":
            count = 0
            for index in self._items("]"):
                if count > self.max_units:
                    self.skip()
                    continue
                count += self.count_nested(
                    stop, groups, name=index, parent_name=name, stable=stable
                ).units
                if stable:
                    self.check_units(count)
        else:
            self.skip()
            selected = name is not None and matches_filter(stop, name, parent_name)
            return (_COUNTED_STRINGS if kind == '"' else _COUNTED_SCALARS)[selected]
        return JsonMember(False, min(count, self.max_units + 1))
