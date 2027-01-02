#
# Copyright 2004-2014 Zuza Software Foundation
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

r"""
Classes that hold units of .properties, and similar, files that are used in
translating Java, Mozilla, MacOS and other software.

The :class:`propfile` class is a monolingual class with :class:`propunit`
providing unit level access.

The .properties store has become a general key value pair class with
:class:`Dialect` providing the ability to change the behaviour of the
parsing and handling of the various dialects.

Currently we support:

- Java .properties
- Mozilla .properties
- Adobe Flex files
- MacOS X .strings files
- Skype .lang files
- XWiki .properties

The following provides references and descriptions of the various
dialects supported:

Java
    Java .properties are supported completely except for the ability to drop
    pairs that are not translated.

    The following `.properties file description
    <https://docs.oracle.com/javase/7/docs/api/java/util/Properties.html#load(java.io.Reader)>`_
    gives a good references to the .properties specification.

    Properties file may also hold Java `MessageFormat
    <https://docs.oracle.com/javase/7/docs/api/java/text/MessageFormat.html>`_
    messages.  No special handling is provided in this storage class for
    MessageFormat, but this may be implemented in future.

    All delimiter types, comments, line continuations and spaces handling in
    delimiters are supported.

Mozilla
    Mozilla files use '=' as a delimiter, are UTF-8 encoded and thus don't
    need \\u escaping.  Any \\U values will be converted to correct Unicode
    characters.

Strings
    Mac OS X strings files are implemented using
    `these <https://developer.apple.com/library/mac/#documentation/MacOSX/Conceptual/BPInternational/Articles/StringsFiles.html>`_
    `two <https://developer.apple.com/library/mac/#documentation/Cocoa/Conceptual/LoadingResources/Strings/Strings.html>`_
    articles as references.

Flex
    Adobe Flex files seem to be normal .properties files but in UTF-8 just like
    Mozilla files. This
    `page <https://flex.apache.org/doc/flex/using/flx_l10n_ln.html>`_
    provides the information used to implement the dialect.

Skype
    Skype .lang files seem to be UTF-16 encoded .properties files.

XWiki
    XWiki translations files are standard Java .properties but with specific escaping
    support for simple quotes, and support of missing translations.
    This
    `XWiki document <https://dev.xwiki.org/xwiki/bin/view/Community/XWiki%20Translations%20Formats/>`_
    provides the information used to implement the dialect.

A simple summary of what is permissible follows.

Comments supported:

.. code-block:: properties

   # a comment
   // a comment (only at the beginning of a line)

   # The following are # escaped to render in docs
   # ! is standard but not widely supported
   #! a comment
   # /* is non-standard but used on some implementations
   #/* a comment (not across multiple lines) */


Name and Value pairs:

.. code-block:: properties

   # Delimiters
   key = value
   key : value
   # Whitespace delimiter
   # key[sp]value

   # Space in key and around value
   \ key\ = \ value

   # Note that the b and c are escaped for reST rendering
   b = a string with escape sequences \\t \\n \\r \\\\ \\" \\' \\ (space) \u0123
   c = a string with a continuation line \\
       continuation line

   # Special cases
   # key with no value
   //key (escaped; doesn't render in docs)
   # value no key (extractable in prop2po but not mergeable in po2prop)
   =value

   # .strings specific
   "key" = "value";

"""

from __future__ import annotations

import re
from codecs import BOM_UTF16_LE, BOM_UTF32_LE, iterencode
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Self, TypeVar

from lxml import etree

from translate.lang import data
from translate.misc.multistring import multistring
from translate.misc.quote import (
    java_utf8_properties_encode,
    javapropertiesencode,
    mozillaescapemarginspaces,
    propertiesdecode,
    rstripeol,
    xwiki_properties_decode,
    xwiki_properties_encode,
)
from translate.misc.xml_helpers import extract_xml_prolog, get_safe_xml_parser
from translate.storage import base

labelsuffixes = (".label", ".title")
"""Label suffixes: entries with this suffix are able to be comibed with accesskeys
found in in entries ending with :attr:`.accesskeysuffixes`"""
accesskeysuffixes = (".accesskey", ".accessKey", ".akey")
"""Accesskey Suffixes: entries with this suffix may be combined with labels
ending in :attr:`.labelsuffixes` into accelerator notation"""


# the rstripeols convert dos <-> unix nicely as well
# output will be appropriate for the platform

eol = "\n"


def is_line_continuation(line: str) -> bool:
    r"""
    Determine whether *line* has a line continuation marker.

    .properties files can be terminated with a backslash (\\) indicating
    that the 'value' continues on the next line.  Continuation is only
    valid if there are an odd number of backslashses (an even number
    would result in a set of N/2 slashes not an escape)

    :param line: A properties line
    :return: Does *line* end with a line continuation
    """
    return (len(line) - len(line.rstrip("\\"))) % 2 == 1


def get_comment_one_line(line: str) -> str | None:
    """
    Determine whether a *line* is a one-line comment.

    :param line: A properties line
    :return: True if line is a one-line comment
    """
    stripped = line.strip()
    line_starters = ("#", "!", "//", ";")
    for starter in line_starters:
        if stripped.startswith(starter):
            return stripped[len(starter) :].strip()
    if stripped.startswith("/*") and stripped.endswith("*/"):
        return stripped[2:-2].strip()
    return None


def get_comment_start(line: str) -> str | None:
    """
    Determine whether a *line* starts a new multi-line comment.

    :param line: A properties line
    :return: True if line starts a new multi-line comment
    """
    stripped = line.strip()
    if stripped.startswith("/*") and not stripped.endswith("*/"):
        return line[2:].strip()
    return None


def get_comment_end(line: str) -> str | None:
    """
    Determine whether a *line* ends a new multi-line comment.

    :param line: A properties line
    :return: True if line ends a new multi-line comment
    """
    stripped = line.strip()
    if not stripped.startswith("/*") and stripped.endswith("*/"):
        return line[:-2].strip()
    return None


# Characters that Java skips in front of a value. str.lstrip() without arguments
# would also remove no-break spaces and other Unicode whitespace that belong to the value.
_VALUE_LEADING_WHITESPACE = " \t\f"


def _is_escaped(line: str, pos: int) -> bool:
    """
    Determine whether the character at *pos* in *line* is escaped.

    It is escaped when an odd number of backslashes precede it, an even
    number is a run of escaped backslashes.
    """
    start = pos
    while start > 0 and line[start - 1] == "\\":
        start -= 1
    return (pos - start) % 2 == 1


def _key_strip(key: str) -> str:
    """
    Cleanup whitespace found around a key.

    :param key: A properties key
    :return: Key without any unneeded whitespace
    """
    newkey = key.rstrip()
    # If string now ends in an escaping \ we put back the whitespace that was
    # escaped
    if _is_escaped(newkey, len(newkey)):
        newkey += key[len(newkey) : len(newkey) + 1]
    return newkey.lstrip()


class Dialect:
    """Settings for the various behaviours in key=value files."""

    name: str
    default_encoding: str = "iso-8859-1"
    delimiters: list[str] = []
    pair_terminator: str = ""
    key_wrap_char: str = ""
    value_wrap_char: str = ""
    skip_key_quote_re: re.Pattern[str] | None = None
    drop_comments: list[str] = []
    hidden_comments: list[str] = []
    preserve_blank_lines: bool = False
    has_plurals: bool = False

    @staticmethod
    def encode(string: str, encoding: str | None = None) -> str:
        """Encode the string."""
        # FIXME: dialects are a bad idea, not possible for subclasses
        # to override key methods
        return javapropertiesencode(string or "", encoding)

    @staticmethod
    def decode(string: str) -> str:
        return propertiesdecode(string)

    @classmethod
    def find_delimiter(cls, line: str) -> tuple[str | None, int]:
        """
        Find the type and position of the delimiter in a property line.

        Property files can be delimited by "=", ":" or whitespace (any whitespace character).
        We find the position of each delimiter, then find the one that appears
        first.

        :param line: A properties line
        :param delimiters: valid delimiters
        :return: delimiter character and offset within *line*
        """
        # Figure out starting position
        start_pos = len(line) - len(line.lstrip())  # Skip initial whitespace
        if (
            cls.key_wrap_char
            and start_pos < len(line)
            and line[start_pos] == cls.key_wrap_char
        ):
            # Skip the key if it is delimited by some char
            start_pos += 1
            escaped = False
            while start_pos < len(line):
                char = line[start_pos]
                if char == cls.key_wrap_char and not escaped:
                    break
                escaped = char == "\\" and not escaped
                start_pos += 1
        mindelimiter = None
        minpos = -1
        for delimiter in cls.delimiters:
            if delimiter == " ":
                continue
            # Later searches only need matches before the current delimiter.
            end = len(line) if minpos == -1 else minpos + len(delimiter) - 1
            pos = line.find(delimiter, start_pos, end)
            while pos != -1:
                if not _is_escaped(line, pos):
                    mindelimiter = delimiter
                    minpos = pos
                    break
                pos = line.find(delimiter, pos + 1, end)

        if " " in cls.delimiters:
            spacepos = -1
            end = len(line) if minpos == -1 else minpos
            pos = start_pos
            whitespace = re.compile(r"\s")
            while match := whitespace.search(line, pos, end):
                pos = match.start()
                if not _is_escaped(line, pos):
                    spacepos = pos
                    break
                pos += 1
            if mindelimiter is None:
                return (" ", spacepos) if spacepos != -1 else (None, -1)
            # Retain the negative-index slice when whitespace is absent.
            if spacepos < minpos and line[spacepos:minpos].strip():
                return (" ", spacepos)
        return (mindelimiter, minpos)

    @staticmethod
    def key_strip(key: str) -> str:
        """Strip unneeded characters from the key."""
        return _key_strip(key)

    # Whitespace a dialect skips in front of a value. None strips every Unicode
    # whitespace character; the Java dialects skip only space, tab and form feed.
    value_leading_whitespace: str | None = _VALUE_LEADING_WHITESPACE

    @classmethod
    def strip_leading_whitespace(cls, value: str) -> str:
        """Strip the whitespace this dialect skips in front of a value."""
        return value.lstrip(cls.value_leading_whitespace)

    @classmethod
    def value_strip(cls, value: str) -> str:
        """Strip unneeded characters from the value."""
        return value.lstrip(cls.value_leading_whitespace)

    @staticmethod
    def is_line_continuation(line: str) -> bool:
        return is_line_continuation(line)

    @staticmethod
    def strip_line_continuation(value: str) -> str:
        return value[:-1]

    @staticmethod
    def get_key_cldr_name(key: str) -> tuple[str, str]:
        return (key, "other")

    @staticmethod
    def get_cldr_names_order() -> list[str]:
        return ["other"]

    @staticmethod
    def get_expand_output_target_mapping(names: list[str]) -> list[str]:
        return names


_DialectT = TypeVar("_DialectT", bound=Dialect)

dialects: dict[str, type[Dialect]] = {}
default_dialect = "java"


def register_dialect(dialect: type[_DialectT]) -> type[_DialectT]:
    """Decorator that registers the dialect."""
    dialects[dialect.name] = dialect
    return dialect


def get_dialect(dialect=default_dialect):
    return dialects.get(dialect)


@register_dialect
class DialectJava(Dialect):
    name = "java"
    default_encoding = "iso-8859-1"
    delimiters = ["=", ":", " "]


@register_dialect
class DialectJavaUtf8(DialectJava):
    name = "java-utf8"
    default_encoding = "utf-8"
    delimiters = ["=", ":", " "]

    @staticmethod
    def encode(string, encoding=None):
        return javapropertiesencode(string or "", "utf-8")


@register_dialect
class DialectJavaUtf16(DialectJava):
    name = "java-utf16"
    default_encoding = "utf-16"
    delimiters = ["=", ":", " "]

    @staticmethod
    def encode(string, encoding=None):
        return javapropertiesencode(string or "", "utf-16")


@register_dialect
class DialectXWiki(DialectJava):
    """
    XWiki dialect is mainly a Java properties behaviour but with special handling of
    simple quotes: they are escaped by doubling them when an argument on the form "{X}"
    is provided, X being a number.
    """

    name = "xwiki"
    default_encoding = "iso-8859-1"
    delimiters = ["=", ":", " "]
    has_plurals = True

    @staticmethod
    def encode(string, encoding=None):
        return xwiki_properties_encode(string or "", encoding)

    @staticmethod
    def decode(string):
        return xwiki_properties_decode(string)


@register_dialect
class DialectFlex(DialectJava):
    name = "flex"
    default_encoding = "utf-8"


@register_dialect
class DialectMozilla(DialectJavaUtf8):
    name = "mozilla"
    delimiters = ["="]

    @staticmethod
    def encode(string, encoding=None):
        """Encode the string."""
        string = java_utf8_properties_encode(string or "")
        return mozillaescapemarginspaces(string or "")


@register_dialect
class DialectGaia(DialectMozilla):
    name = "gaia"
    delimiters = ["="]


@register_dialect
class DialectGwt(DialectJavaUtf8):
    plural_regex = re.compile(r"(.*?)(?:\[(.+)\])?")
    name = "gwt"
    delimiters = ["="]
    has_plurals = True

    gwt_plural_categories = [
        ("", "other"),
        ("none", "zero"),
        ("one", "one"),
        ("two", "two"),
        ("few", "few"),
        ("many", "many"),
    ]

    gwt2cldr = dict(gwt_plural_categories)
    cldr2gwt = {b: a for a, b in gwt_plural_categories}

    @classmethod
    def get_key_cldr_name(cls, key):
        match = cls.plural_regex.fullmatch(key)
        basekey = match.group(1)  # ty:ignore[missing-union-attribute]
        variant = match.group(2)  # ty:ignore[missing-union-attribute]
        if variant is None:
            variant = ""

        try:
            variant = cls.gwt2cldr[variant]
        except KeyError:
            return (key, "other")
        return (basekey, variant)

    @classmethod
    def get_cldr_names_order(cls):
        return [y for _x, y in cls.gwt_plural_categories]

    @classmethod
    def get_key(cls, key, variant) -> str:
        variant = cls.cldr2gwt.get(variant)

        # Some sanity checks
        if not variant:
            raise ValueError(f'Key "{key}" variant "{variant}" is invalid')
        return f"{key}[{variant}]"

    @classmethod
    def encode(cls, string, encoding=None):
        if encoding not in {"utf-8", "utf-16"}:
            encoding = None
        result = javapropertiesencode(string or "", encoding)
        return result.replace("'", "''")

    @classmethod
    def decode(cls, string):
        result = super().decode(string)
        return result.replace("''", "'")

    @staticmethod
    def get_expand_output_target_mapping(names: list[str]) -> list[str]:
        if "other" not in names:
            return ["other", *names]
        return names


@register_dialect
class DialectSkype(Dialect):
    name = "skype"
    default_encoding = "utf-16"
    delimiters = ["="]

    @staticmethod
    def encode(string, encoding=None):
        return java_utf8_properties_encode(string or "")


@register_dialect
class DialectStrings(Dialect):
    name = "strings"
    default_encoding = "utf-16"
    delimiters = ["="]
    pair_terminator = ";"
    key_wrap_char = '"'
    value_wrap_char = '"'
    out_ending = ";"
    out_delimiter_wrappers = " "
    drop_comments = []
    hidden_comments = ["/* No comment provided by engineer. */"]
    preserve_blank_lines = True
    skip_key_quote_re = re.compile(r"^NS.*Description$")
    # The .strings format strips every whitespace character in front of a value.
    value_leading_whitespace = None
    encode_trans = str.maketrans(
        {
            "\\": "\\\\",
            "\n": r"\n",
            "\t": r"\t",
        }
    )

    @staticmethod
    def key_strip(key):
        """Strip unneeded characters from the key."""
        stripped = key.strip()
        if len(stripped) >= 2 and stripped[0] == stripped[-1] == '"':
            return stripped[1:-1].replace('\\"', '"')
        newkey = key.rstrip().rstrip('"')
        # If string now ends in \ we put back the char that was escaped
        if newkey[-1:] == "\\":
            newkey += key[len(newkey) : len(newkey) + 1]
        ret = newkey.lstrip().lstrip('"')
        return ret.replace('\\"', '"')

    @staticmethod
    def strip_inline_comments_from_line(line: str) -> tuple[str, list[str]]:
        """
        Strip all C-style ``/* */`` comments from a line, respecting quoted strings.

        Returns tuple of (line_without_comments, list_of_comments_found)

        This handles comments that can appear anywhere in .strings files:

        - Between key and equals: ``"key" /* comment */ = "value";``
        - Between equals and value: ``"key" = /* comment */ "value";``
        - After value: ``"key" = "value" /* comment */;``
        """
        comments = []
        # Most lines carry no comment at all, nothing to strip there
        if "/*" not in line:
            return line, comments

        result = []
        length = len(line)
        i = 0
        in_quote = False
        escape_next = False

        while i < length:
            char = line[i]

            # Handle escape sequences
            if escape_next:
                result.append(char)
                escape_next = False
                i += 1
                continue

            # Handle quotes
            if char == '"':
                in_quote = not in_quote
                result.append(char)
                i += 1
                continue

            if char == "\\":
                escape_next = True
                result.append(char)
                i += 1
                continue

            # Only process comments outside of quotes
            if not in_quote and line.startswith("/*", i):
                # Trim trailing whitespace before comment from result
                while result and result[-1] in " \t":
                    result.pop()

                # Found start of comment, find the end
                comment_end = line.find("*/", i + 2)
                if comment_end == -1:
                    # If no closing */ found, treat rest of line as comment
                    comments.append(line[i:])
                    break
                comment_end += 2
                comments.append(line[i:comment_end])
                # Skip whitespace after comment
                i = comment_end
                while i < length and line[i] in " \t":
                    i += 1
            else:
                result.append(char)
                i += 1

        return "".join(result), comments

    @classmethod
    def value_strip(cls, value: str) -> str:
        """Strip unneeded characters from the value."""
        newvalue = value.rstrip().rstrip(";").rstrip('"')
        # If string now ends in an odd number of \ we put back the char that was
        # escaped, an even number is backslashes escaping each other
        if is_line_continuation(newvalue):
            newvalue += value[len(newvalue) : len(newvalue) + 1]
        ret = newvalue.lstrip().lstrip('"')
        return ret.replace('\\"', '"')

    @classmethod
    def encode(cls, string, encoding=None):  # ruff:ignore[unused-class-method-parameter]
        return string.translate(cls.encode_trans)

    @classmethod
    def is_line_continuation(cls, line: str) -> bool:
        stripped = line.rstrip()
        return not stripped or stripped[-1] != ";"

    @staticmethod
    def strip_line_continuation(value):
        return value


@register_dialect
class DialectStringsUtf8(DialectStrings):
    name = "strings-utf8"
    default_encoding = "utf-8"


def validate_property_key(value: str, personality: Dialect) -> None:
    """
    Check serialized key spelling, including Java backslash escapes.

    Java ``getid()`` returns the key as written in the file, not its decoded
    value. Keeping that spelling ensures a parsed unit round trips unchanged.
    """
    if not isinstance(value, str):
        raise TypeError("Property key must be a string")
    quoted_key: bool = bool(personality.key_wrap_char) and not (
        personality.skip_key_quote_re and personality.skip_key_quote_re.match(value)
    )
    # Tab is allowed only inside quoted keys
    control_chars = r"[\x00-\x08\x0a-\x1f\x7f]" if quoted_key else r"[\x00-\x1f\x7f]"
    if re.search(control_chars, value):
        raise ValueError("Property key cannot be represented safely")
    if is_line_continuation(value):
        raise ValueError("Property key cannot be represented safely")
    if not quoted_key and value.endswith("\\"):
        # The property parser treats the following output delimiter as escaped.
        raise ValueError("Property key cannot be represented safely")
    if quoted_key:
        backslashes = 0
        for char in value:
            if char == "\\":
                backslashes += 1
            else:
                if char == personality.key_wrap_char and backslashes % 2:
                    raise ValueError("Property key cannot be represented safely")
                backslashes = 0
        if backslashes % 2:
            raise ValueError("Property key cannot be represented safely")
        return
    if personality.key_wrap_char and not re.fullmatch(r"[A-Za-z0-9_$/:.-]+", value):
        raise ValueError("Property key cannot be represented safely")
    if personality.name == "joomla" and (
        not value
        or any(char.isspace() or char in '?{}|&~!()^"[]=;$' for char in value)
        or value.lower() in {"null", "yes", "no", "true", "false", "on", "off", "none"}
    ):
        raise ValueError("Property key cannot be represented safely")
    escaped = False
    for pos, char in enumerate(value):
        if char == "\\":
            escaped = not escaped
            continue
        if (
            not personality.key_wrap_char
            and escaped
            and char == "u"
            and not re.fullmatch(r"[0-9A-Fa-f]{4}", value[pos + 1 : pos + 5])
        ):
            raise ValueError("Property key cannot be represented safely")
        if (
            (
                char in personality.delimiters
                or (" " in personality.delimiters and char.isspace())
            )
            and not escaped
        ) or (personality.key_wrap_char and char in {'"', ";"}):
            raise ValueError("Property key cannot be represented safely")
        escaped = False
    if (
        get_comment_one_line(value) is not None
        or get_comment_start(value) is not None
        or personality.key_strip(value) != value
    ):
        raise ValueError("Property key cannot be represented safely")


def validate_property_key_encoding(value: str, encoding: str) -> None:
    """Reject keys the store would fail to encode during serialization."""
    try:
        value.encode(encoding)
    except UnicodeEncodeError as error:
        raise ValueError(
            "Property key cannot be represented in file encoding"
        ) from error


class proppluralunit(base.TranslationUnit):
    KEY = "other"

    def __init__(self, source="", personality="java") -> None:
        """Construct a blank propunit."""
        self.personality = get_dialect(personality)
        super().__init__(source)
        self.units = {}
        self.name = ""

    _detached_target_language: str | None = None
    _detached_source_tags: tuple[str, ...] = ()

    def copy(self) -> Self:
        members = {id(child): child.copy() for child in self.units.values()}
        result = deepcopy(self, {id(self._store): None, **members})
        result._detached_source_tags = tuple(self._get_source_mapping())
        if self._store is not None:
            result._detached_target_language = self._store.get_base_locale_code()
        return result

    def _target_mapping(self, target=None):
        if (
            self.personality.name == "gwt"
            and isinstance(target, (list, multistring))
            and len(self.get_plural_strings(target)) == 1
        ):
            return [self.KEY]
        if self._store is None:
            if self._detached_target_language is not None:
                count = None if target is None else len(self.get_plural_strings(target))
                return data.get_cldr_plural_tags(self._detached_target_language, count)
            return self._get_existing_mapping()
        return self._store.get_plural_tags(target)

    def __eq__(self, other):
        return super().__eq__(other) and (
            not isinstance(other, proppluralunit)
            or self.plural_forms == other.plural_forms
        )

    __hash__ = base.TranslationUnit.__hash__

    @staticmethod
    def _get_language_mapping(lang):
        if lang:
            locale = lang.replace("_", "-").split("-")[0]
            return data.get_cldr_plural_tags(locale)
        return None

    def _get_existing_mapping(self):
        existing = self.units.keys()
        return [key for key in data.cldr_plural_categories if key in existing]

    def _get_source_mapping(self):
        if self._store is None:
            return self._detached_source_tags or self._get_existing_mapping()
        cldr_mapping = self._get_language_mapping(self._store.sourcelanguage)
        if cldr_mapping:
            return cldr_mapping
        return self._get_existing_mapping()

    def _new_variant(self, tag):
        child = propunit("", self.personality.name)
        child._store = self._store
        if self._store is None and self.KEY in self.units:
            child._encoding = self.units[self.KEY].encoding
        child.name = self.personality.get_key(self.name, tag)
        return child

    def _get_units(self, mapping, *, create=False):
        ret = []
        if len(self.units) > 1:
            for name in mapping:
                if name not in self.units:
                    unit = self._new_variant(name)
                    if create:
                        self.units[name] = unit
                else:
                    unit = self.units[name]
                ret.append(unit)
        else:
            ret.append(self.units[proppluralunit.KEY])
        return ret

    @staticmethod
    def _get_strings(strings, mapping):
        ret = []
        if len(strings) > 1:
            for i in range(len(mapping)):
                if i < len(strings):
                    ret.append(strings[i])
                else:
                    ret.append("")
        else:
            ret.append(strings[0])
        return ret

    def _get_source_unit(self):
        return self.units[proppluralunit.KEY]

    def _get_plural_forms(self) -> dict[str, str] | None:
        if self.personality.name != "gwt" or not self.hasplural():
            return None
        return {
            tag: child.target
            if child.translation or child.explicit_empty_target
            else child.source
            for tag, child in self.units.items()
        }

    def _merge_named_target(self, forms) -> None:
        if self.KEY not in forms or len(forms) < 2:
            forms = {**dict.fromkeys(self.units, ""), **forms}
        self._write_plural_forms(forms, merging=True)

    def _replace_plural_forms(self, forms: dict[str, str]) -> None:
        self._write_plural_forms(forms, merging=False)

    def _write_plural_forms(self, forms: dict[str, str], *, merging: bool) -> None:
        if "other" not in forms or len(forms) < 2:
            raise ValueError("A GWT plural group needs a default and a named variant")
        if forms.keys() - set(self.personality.get_cldr_names_order()):
            raise ValueError("Unknown GWT plural variant")
        current = self._get_plural_forms()
        for tag in self.units.keys() - forms:
            del self.units[tag]
        for tag, value in forms.items():
            if not merging and current is not None and current.get(tag) == value:
                continue
            child = self.units.get(tag)
            if child is None:
                child = self._new_variant(tag)
                self.units[tag] = child
            child.target = value
            child.explicit_empty_target = not value
        self._rich_source = self._rich_target = None
        self._invalidate_store_indexes()

    def _has_target_text(self) -> bool:
        return any(child.target for child in self.units.values())

    def hasplural(self, key=None):
        if key is None:
            return len(self.units) > 1
        return key in self.units

    def settarget(self, text) -> None:
        mapping = None
        if isinstance(text, multistring):
            strings = [str(x) for x in text.strings]
        elif isinstance(text, list):
            strings = text
        elif isinstance(text, dict):
            mapping, strings = map(list, zip(*text.items(), strict=True))
        else:
            strings = [text]
        if mapping is None:
            mapping = self._target_mapping(text)

        removed: set[str] = set()
        if (
            self.personality.name == "gwt"
            and self.hasplural()
            and isinstance(text, (multistring, list))
        ):
            if len(strings) > len(mapping):
                raise ValueError(
                    f"Cannot map {len(strings)} positional forms to {', '.join(mapping)}"
                )
            if len(strings) == len(mapping) and strings == self.get_plural_strings(
                self.target
            ):
                return
            removed = set(mapping[len(strings) :])
            if (
                self.KEY in removed
                or len((self.units.keys() | set(mapping[: len(strings)])) - removed) < 2
            ):
                raise ValueError(
                    "A GWT plural group needs a default and a named variant"
                )
            mapping = mapping[: len(strings)]

        strings = self._get_strings(strings, mapping)
        sparse = (
            self.personality.name == "gwt"
            and self.hasplural()
            and isinstance(text, (list, multistring))
        )
        units = self._get_units(mapping, create=not sparse)
        if len(strings) != len(units):
            raise ValueError(
                f'Not same plural counts between "{strings}" and "{units}"'
            )

        for tag in self.units.keys() & removed:
            del self.units[tag]
        for tag, value, child in zip(mapping, strings, units, strict=False):
            if (sparse or child.explicit_empty_target) and value == child.target:
                continue
            if sparse:
                self.units[tag] = child
            child.target = value
            if (sparse or isinstance(text, dict)) and not value:
                child.explicit_empty_target = True
        self._rich_source = self._rich_target = None
        self._invalidate_store_indexes()
        self.units = {
            key: self.units[key]
            for key in self.personality.get_cldr_names_order()
            if key in self.units
        }

    def gettarget(self):
        ll = [x.target for x in self._get_units(self._target_mapping())]
        if len(ll) > 1:
            return multistring(ll)
        return ll[0]

    target = property(gettarget, settarget)

    def getsource(self):
        ll = [x.source for x in self._get_units(self._get_source_mapping())]
        if len(ll) > 1:
            return multistring(ll)
        return ll[0]

    def setsource(self, text) -> None:
        self._invalidate_store_indexes()
        mapping = None
        if isinstance(text, multistring):
            strings = text.strings
        elif isinstance(text, list):
            strings = text
        elif isinstance(text, dict):
            mapping, strings = tuple(map(list, zip(*text.items(), strict=True)))
        else:
            strings = [text]
        if mapping is None:
            mapping = self._get_source_mapping()

        strings = self._get_strings(strings, mapping)
        units = self._get_units(mapping, create=True)
        if len(strings) != len(units):
            raise ValueError(
                f'Not same plural counts between "{strings}" and "{units}"'
            )

        for a, b in zip(strings, units, strict=True):
            b.source = a

    source = property(getsource, setsource)

    def getvalue(self):
        value = self._get_source_unit().value
        return multistring(value) if value is not None else None

    def setvalue(self, value) -> None:
        if isinstance(value, multistring):
            strings = value.strings
        elif isinstance(value, list):
            strings = value
        else:
            strings = [value]
        self._get_source_unit().value = strings[0]

    value = property(getvalue, setvalue)

    def getcomments(self):
        return self._get_source_unit().comments

    def setcomments(self, comments) -> None:
        self._get_source_unit().comments = comments

    comments = property(getcomments, setcomments)

    def getdelimiter(self):
        return self._get_source_unit().delimiter

    def setdelimiter(self, delimiter) -> None:
        self._get_source_unit().delimiter = delimiter

    delimiter = property(getdelimiter, setdelimiter)

    def getnotes(self, origin=None):
        return self._get_source_unit().getnotes(origin)

    def getlocations(self):
        return self._get_source_unit().getlocations()

    def add_unit(self, unit, variant) -> None:
        if self._store is not None:
            unit._store = self._store
        self.units[variant] = unit

    def isblank(self) -> bool:
        """
        Returns whether this is a blank element, containing only
        comments.
        """
        return not (self.name or self.value)

    def istranslatable(self):
        return bool(self.name)

    def getid(self):
        return self.name

    def validate_id(self, value: str) -> None:
        super().validate_id(value)
        previous = self.name
        validate_property_key(value, self.personality)
        if not value:
            raise ValueError("Property plural base cannot be empty")
        encoding = (
            self._store.encoding
            if self._store is not None
            else self.personality.default_encoding
        )
        validate_property_key_encoding(value, encoding)
        if self.personality.get_key_cldr_name(value) != (value, self.KEY):
            raise ValueError("Property key changes plural base or variant")
        for variant, unit in self.units.items():
            name = (
                value
                if variant == self.KEY and unit.name == previous
                else self.personality.get_key(value, variant)
            )
            unit.validate_id(name)
            if self.personality.get_key_cldr_name(name) != (value, variant):
                raise ValueError("Property key changes plural base or variant")

    def setid(self, value) -> None:
        previous = self.name
        self.validate_id(value)
        names = {
            variant: (
                value
                if variant == self.KEY and unit.name == previous
                else self.personality.get_key(value, variant)
            )
            for variant, unit in self.units.items()
        }
        self._invalidate_store_indexes()
        self.name = value
        for variant, unit in self.units.items():
            unit.setid(names[variant])

    @property
    def missing(self):
        return self._get_source_unit().missing

    @missing.setter
    def missing(self, missing) -> None:
        self._get_source_unit().missing = missing

    def __str__(self) -> str:
        """
        Convert to a string. Double check that unicode is handled
        somehow here.
        """
        return self.getoutput()

    def getoutput(self):
        return "".join(unit.getoutput() for unit in self.units.values())

    @property
    def encoding(self):
        if self._store:
            return self._store.encoding
        return self.personality.default_encoding


@register_dialect
class DialectJoomla(Dialect):
    name = "joomla"
    default_encoding = "utf-8"
    delimiters = ["="]
    out_delimiter_wrappers = ""
    encode_trans = str.maketrans(
        {
            "\n": r"\n",
            "\t": r"\t",
            '"': '"_QQ_"',
        }
    )
    # Joomla strips every whitespace character in front of a value.
    value_leading_whitespace = None

    @staticmethod
    def value_strip(value):
        """Strip unneeded characters from the value."""
        return value.strip()

    @classmethod
    def decode(cls, string):
        string = super().decode(string)
        if len(string) > 2 and string[0] == '"' and string[-1] == '"':
            string = string[1:-1]
        return string.replace('"_QQ_"', '"')

    @classmethod
    def encode(cls, string, encoding=None):  # ruff:ignore[unused-class-method-parameter]
        """Encode the string."""
        if not string:
            return string
        return f'"{string.translate(cls.encode_trans)}"'


class propunit(base.TranslationUnit):
    """
    An element of a properties file i.e. a name and value, and any comments
    associated.
    """

    _encoding: str | None = None

    def copy(self) -> Self:
        """Copy a native unit without retaining its store or losing its encoding."""
        result = deepcopy(self, {id(self._store): None})
        result._encoding = self.encoding
        return result

    def __init__(self, source="", personality="java") -> None:
        """Construct a blank propunit."""
        self.personality = get_dialect(personality)
        super().__init__(source)
        self.name = ""
        self.value = ""
        self.explicit_empty_target = False
        self.translation = ""
        self.delimiter = "="
        self.comments = []
        self.source = source
        # a pair of symbols to enclose delimiter on the output
        # (a " " can be used for the sake of convenience)
        self.out_delimiter_wrappers = getattr(
            self.personality, "out_delimiter_wrappers", ""
        )
        # symbol that should end every property sentence
        # (e.g. ";" is required for Mac OS X strings)
        self.out_ending = getattr(self.personality, "out_ending", "")
        self.explicitly_missing = False
        self.output_missing = False

    @property
    def missing(self):
        return self.explicitly_missing or (
            not bool(self.translation) and not bool(self.source)
        )

    @missing.setter
    def missing(self, missing) -> None:
        self.explicitly_missing = missing

    @staticmethod
    def get_missing_part() -> str:
        """Return the string representing a missing translation."""
        return ""

    @staticmethod
    def strip_missing_part(line):
        """Remove the missing prefix from the line."""
        return line

    @staticmethod
    def represents_missing(line) -> bool:
        """The line represents a missing translation."""
        return False

    @property
    def source(self):
        return self.personality.decode(self.value)

    @source.setter
    def source(self, source) -> None:
        self._invalidate_store_indexes()
        self._rich_source = None
        self.value = self.personality.encode(source or "", self.encoding)

    @property
    def target(self):
        return re.sub(r"\\ ", " ", self.personality.decode(self.translation))

    @target.setter
    def target(self, target) -> None:
        self._rich_target = None
        self.explicit_empty_target = False
        self.translation = self.personality.encode(target or "", self.encoding)
        self.explicitly_missing = not bool(target)

    @property
    def encoding(self):
        if self._store:
            return self._store.encoding
        return self._encoding or self.personality.default_encoding

    def __str__(self) -> str:
        """Convert to a string."""
        return self.getoutput()

    def getoutput(self):
        """Convert the element back into formatted lines for a .properties file."""
        notes = "\n".join(self.comments)
        if notes or (self.comments and self.personality.preserve_blank_lines):
            notes = f"{notes}\n"
        if self.isblank():
            return notes or "\n"
        # encode key, if needed
        key = self.name
        kwc = self.personality.key_wrap_char
        if kwc and not (
            self.personality.skip_key_quote_re
            and self.personality.skip_key_quote_re.match(key)
        ):
            key = key.replace(kwc, f"\\{kwc}")
            key = f"{kwc}{key}{kwc}"
        # encode value, if needed
        value = (
            self.translation
            if self.explicit_empty_target
            else self.translation or self.value
        )
        vwc = self.personality.value_wrap_char
        if vwc:
            value = value.replace(vwc, f"\\{vwc}")
            value = f"{vwc}{value}{vwc}"
        wrappers = self.out_delimiter_wrappers
        delimiter = f"{wrappers}{self.delimiter}{wrappers}"
        ending = self.out_ending
        missing_prefix = ""
        if self.output_missing and self.missing:
            missing_prefix = self.get_missing_part()
        return f"{notes}{missing_prefix}{key}{delimiter}{value}{ending}\n"

    def getlocations(self):
        return [self.name]

    def addnote(self, text, origin=None, position="append") -> None:
        if origin in {"programmer", "developer", "source code", None}:
            if get_comment_one_line(text) is None and get_comment_start(text) is None:
                text = f"/* {text} */" if "\n" in text else f"// {text}"
            self.comments.append(text)
        else:
            super().addnote(text, origin=origin, position=position)

    def getnotes(self, origin=None):
        if origin in {"programmer", "developer", "source code", None}:
            hidden = {c.strip() for c in self.personality.hidden_comments}
            skip_blank = self.personality.preserve_blank_lines
            output = []
            inmultilinecomment = False
            for line in self.comments:
                if line.strip() in hidden or (
                    skip_blank and not line and not inmultilinecomment
                ):
                    continue
                if (
                    not inmultilinecomment
                    and (parsed := get_comment_one_line(line)) is not None
                ):
                    output.append(parsed)
                elif (
                    not inmultilinecomment
                    and (parsed := get_comment_start(line)) is not None
                ):
                    output.append(parsed)
                    inmultilinecomment = True
                elif (
                    inmultilinecomment and (parsed := get_comment_end(line)) is not None
                ):
                    output.append(parsed)
                    inmultilinecomment = False
                else:
                    output.append(line)
            return "\n".join(output)
        return super().getnotes(origin)

    def removenotes(self, origin=None) -> None:
        self.comments = []

    def isblank(self) -> bool:
        """Returns whether this is a blank element, containing only comments."""
        return not (self.name or self.value)

    def istranslatable(self):
        return bool(self.name)

    def getid(self):
        return self.name

    def validate_id(self, value: str) -> None:
        super().validate_id(value)
        validate_property_key(value, self.personality)
        validate_property_key_encoding(value, self.encoding)

    def setid(self, value) -> None:
        self.validate_id(value)
        self._invalidate_store_indexes()
        self.name = value


class xwikiunit(propunit):
    """
    Represents an XWiki translation unit. The difference with a propunit is twofold:
            1. the dialect used is xwiki for simple quote escape handling
            2. missing translations are output with a dedicated "### Missing: " prefix.
    """

    def __init__(self, source="", personality="xwiki") -> None:
        super().__init__(source, personality)
        self.output_missing = True

    @staticmethod
    def get_missing_part() -> str:
        """Return the string representing a missing translation."""
        return "### Missing: "

    @classmethod
    def strip_missing_part(cls, line):
        """Remove the missing prefix from the line."""
        return line.replace(cls.get_missing_part(), "")

    @classmethod
    def represents_missing(cls, line):
        """Return true if the line represents a missing translation."""
        return line.startswith(cls.get_missing_part())


@dataclass
class _ParseState:
    """Mutable state while parsing a properties file."""

    unit: propunit
    in_multiline_value: bool = False
    key_parts: list[str] = field(default_factory=list)
    in_multiline_comment: bool = False
    was_header: bool = False
    unit_start_line: int = 1


class propfile(base.TranslationStore):
    """this class represents a .properties file, made up of propunits."""

    UnitClass = propunit

    def addsourceunit(self, source: str) -> propunit:
        unit = self.UnitClass("", self.personality.name)
        self.addunit(unit)
        # Encode only once the unit uses the store's encoding
        unit.source = source
        return unit

    def addunit(self, unit: base.TranslationUnit) -> None:
        super().addunit(unit)
        if isinstance(unit, proppluralunit):
            for member in unit.units.values():
                member._store = self

    def __init__(self, inputfile=None, personality="java", encoding=None) -> None:
        """Construct a propfile, optionally reading in from inputfile."""
        super().__init__()
        self.personality = get_dialect(personality)
        self.encoding = encoding or self.personality.default_encoding
        self.filename = getattr(inputfile, "name", "")
        if inputfile is not None:
            propsrc = inputfile.read()
            inputfile.close()
            self.parse(propsrc)
            self.makeindex()

    def parse(self, propsrc) -> None:  # ty:ignore[lost-keyword-for-regular-parameter]
        """Read the source of a properties file in and include them as units."""
        text, encoding = self.detect_encoding(
            propsrc,
            default_encodings=[self.personality.default_encoding, "utf-8", "utf-16"],
        )
        if not text and propsrc:
            raise OSError(
                "Cannot detect encoding for %s." % (self.filename or "given string")
            )
        self.encoding = encoding
        if text is None:
            text = ""
        state = _ParseState(unit=self.UnitClass("", self.personality.name))

        lines = text.split("\n")
        for linenum, line in enumerate(lines, start=1):
            line = rstripeol(line)
            if state.in_multiline_value:
                self._append_multiline_value(state, line, linenum)
            elif state.key_parts:
                self._append_multiline_key(state, line, linenum)
            elif self._is_comment_line(state, line):
                self._consume_comment_line(state, line)
            elif not line.strip():
                self._consume_blank_line(state, linenum)
            else:
                self._consume_entry_line(state, line, linenum)
        # see if there is a leftover one...
        if state.key_parts:
            self._consume_entry_line(state, "".join(state.key_parts), len(lines))
        if state.in_multiline_value or any(state.unit.comments):
            self._finalize_current_unit(state)

        if self.personality.has_plurals:
            self.fold()

    def _new_unit(self) -> propunit:
        return self.UnitClass("", self.personality.name)

    def _finalize_current_unit(
        self, state: _ParseState, next_line: int | None = None
    ) -> None:
        state.unit._line_number = state.unit_start_line
        self.addunit(state.unit)
        state.unit = self._new_unit()
        if next_line is not None:
            state.unit_start_line = next_line

    def _append_comment(self, state: _ParseState, comment: str) -> None:
        if comment not in self.personality.drop_comments:
            state.unit.comments.append(comment)

    def _is_comment_line(self, state: _ParseState, line: str) -> bool:
        # FIXME handle // inline comments
        if self.UnitClass.represents_missing(line):
            return False
        return (
            state.in_multiline_comment
            or get_comment_one_line(line) is not None
            or get_comment_start(line) is not None
        )

    def _consume_comment_line(self, state: _ParseState, line: str) -> None:
        one_line_comment = get_comment_one_line(line)
        comment_start = get_comment_start(line)
        comment_end = get_comment_end(line)
        self._append_comment(state, line)
        if state.in_multiline_comment and comment_end is not None:
            state.in_multiline_comment = False
            return
        if one_line_comment is not None:
            return
        if not state.in_multiline_comment and comment_start is not None:
            state.in_multiline_comment = True

    def _consume_blank_line(self, state: _ParseState, linenum: int) -> None:
        if state.unit.name:
            self._finalize_current_unit(state, linenum + 1)
        else:
            state.unit.comments.append("")

        if not state.was_header and str(state.unit).strip():
            self._finalize_current_unit(state, linenum + 1)
            state.was_header = True

    def _strip_missing_marker(self, line: str) -> tuple[str, bool]:
        if self.UnitClass.represents_missing(line):
            return self.UnitClass.strip_missing_part(line), True
        return line, False

    def _strip_inline_comments(self, line: str) -> tuple[str, list[str]]:
        if hasattr(self.personality, "strip_inline_comments_from_line"):
            return self.personality.strip_inline_comments_from_line(line)
        return line, []

    def _add_inline_comments(
        self, state: _ParseState, inline_comments: list[str]
    ) -> None:
        for comment in inline_comments:
            self._append_comment(state, comment)

    def _consume_entry_line(self, state: _ParseState, line: str, linenum: int) -> None:
        line, ismissing = self._strip_missing_marker(line)
        line, inline_comments = self._strip_inline_comments(line)
        state.unit.delimiter, delimiter_pos = self.personality.find_delimiter(line)
        state.unit.missing = state.unit.explicitly_missing or ismissing
        self._add_inline_comments(state, inline_comments)

        if delimiter_pos == -1:
            if issubclass(self.personality, DialectJava) and is_line_continuation(line):
                # With nothing before the backslash, the entry starts on the next
                # line, which can still be a comment or blank.
                if key_part := line[:-1].lstrip():
                    state.key_parts.append(key_part)
                return
            state.unit.name = self.personality.key_strip(line)
            state.unit.value = ""
            state.unit.delimiter = ""
            self._finalize_current_unit(state, linenum + 1)
            return

        state.unit.name = self.personality.key_strip(line[:delimiter_pos])
        value_part = line[delimiter_pos + 1 :]
        stripped_value = self.personality.strip_leading_whitespace(value_part)
        if self.personality.is_line_continuation(stripped_value):
            state.in_multiline_value = True
            state.unit.value = self.personality.strip_line_continuation(stripped_value)
            return

        state.unit.value = self.personality.value_strip(value_part)
        self._finalize_current_unit(state, linenum + 1)

    def _append_multiline_key(
        self, state: _ParseState, line: str, linenum: int
    ) -> None:
        line = line.lstrip()
        # Look for the delimiter in the new part only, as the key can be long.
        if (
            is_line_continuation(line)
            and self.personality.find_delimiter(line)[1] == -1
        ):
            state.key_parts.append(line[:-1])
            return
        line = "".join([*state.key_parts, line])
        state.key_parts.clear()
        self._consume_entry_line(state, line, linenum)

    def _append_multiline_value(
        self, state: _ParseState, line: str, linenum: int
    ) -> None:
        state.unit.value += self.personality.strip_leading_whitespace(line)
        state.in_multiline_value = self.personality.is_line_continuation(
            state.unit.value
        )
        if state.in_multiline_value:
            state.unit.value = self.personality.strip_line_continuation(
                state.unit.value
            )
            return

        state.unit.value = self.personality.value_strip(state.unit.value)
        self._finalize_current_unit(state, linenum + 1)

    def fold(self) -> None:
        old_units = self.units
        self.units = []
        plurals = {}
        for unit in old_units:
            if not unit.istranslatable():
                self.addunit(unit)
                continue
            (key, variant) = self.personality.get_key_cldr_name(unit.name)
            if key not in plurals or plurals[key].hasplural(variant):
                # Generate fake unit for each keys (MUST use None as source)
                new_unit = proppluralunit(None, self.personality.name)
                new_unit.name = key
                self.addunit(new_unit)
                plurals[key] = new_unit

            # Put the unit
            plurals[key].add_unit(unit, variant)

    def serialize(self, out) -> None:
        """Write the units back to file."""
        # Thanks to iterencode, a possible BOM is written only once
        for chunk in iterencode(
            (unit.getoutput() for unit in self.units), self.encoding
        ):
            out.write(chunk)


class xwikifile(propfile):
    Name = "XWiki Properties"
    Extensions = ["properties"]
    UnitClass = xwikiunit

    def __init__(self, *args, **kwargs) -> None:
        kwargs["personality"] = "xwiki"
        kwargs["encoding"] = "iso-8859-1"
        super().__init__(*args, **kwargs)


class javafile(propfile):
    Name = "Java Properties"
    Extensions = ["properties"]

    def __init__(self, *args, **kwargs) -> None:
        kwargs["personality"] = "java"
        kwargs["encoding"] = "auto"
        super().__init__(*args, **kwargs)


class javautf8file(propfile):
    Name = "Java Properties (UTF-8)"
    Extensions = ["properties"]

    def __init__(self, *args, **kwargs) -> None:
        kwargs["personality"] = "java-utf8"
        kwargs["encoding"] = "utf-8"
        super().__init__(*args, **kwargs)


class javautf16file(propfile):
    Name = "Java Properties (UTF-16)"
    Extensions = ["properties"]

    def __init__(self, *args, **kwargs) -> None:
        kwargs["personality"] = "java-utf16"
        kwargs["encoding"] = "utf-16"
        super().__init__(*args, **kwargs)


class gwtfile(propfile):
    Name = "Gwt Properties"
    Extensions = ["properties"]

    def __init__(self, *args, **kwargs) -> None:
        kwargs["personality"] = "gwt"
        kwargs["encoding"] = "utf-8"
        super().__init__(*args, **kwargs)


class stringsfile(propfile):
    Name = "OS X Strings"
    Extensions = ["strings"]

    def __init__(self, *args, **kwargs) -> None:
        kwargs["personality"] = "strings"
        super().__init__(*args, **kwargs)


class stringsutf8file(stringsfile):
    Name = "OS X Strings (UTF-8)"
    Extensions = ["strings"]

    def __init__(self, *args, **kwargs) -> None:
        kwargs["personality"] = "strings-utf8"
        kwargs["encoding"] = "utf-8"
        super().__init__(*args, **kwargs)


class joomlafile(propfile):
    Name = "Joomla Translations"
    Extensions = ["ini"]

    def __init__(self, *args, **kwargs) -> None:
        kwargs["personality"] = "joomla"
        super().__init__(*args, **kwargs)


class XWikiPageProperties(xwikifile):
    """
    Represents an XWiki Page containing translation properties as described in
    https://dev.xwiki.org/xwiki/bin/view/Community/XWiki%20Translations%20Formats/#HXWikiPageProperties.
    """

    Name = "XWiki Page Properties"
    Extensions = ["xml"]
    XML_HEADER = '<?xml version="1.1" encoding="UTF-8"?>\n'

    XWIKI_BASIC_XML = """<xwikidoc>
    <translation>0</translation>
    <language/>
    <title/>
    <content/>
    </xwikidoc>
    """

    def __init__(self, *args, **kwargs) -> None:
        kwargs["personality"] = "xwiki"
        kwargs["encoding"] = "utf-8"
        self.root = None
        self.xml_prolog = self.XML_HEADER.encode("utf-8")
        self.xml_encoding = "utf-8"
        super(xwikifile, self).__init__(*args, **kwargs)

    def is_source_file(self):
        return self.getsourcelanguage() == self.gettargetlanguage()

    @staticmethod
    def get_parser():
        return get_safe_xml_parser(strip_cdata=False)

    def extract_language(self) -> None:
        language_node = self.root.find("language")  # ty:ignore[missing-union-attribute]
        if language_node is not None and language_node.text:
            self.setsourcelanguage(language_node.text)
        else:
            language_node = self.root.find("defaultLanguage")  # ty:ignore[missing-union-attribute]
            if language_node is not None and language_node.text:
                self.setsourcelanguage(language_node.text)

    def parse_xwiki_xml(self, propsrc) -> None:
        """Read the XML wrapper and preserve its original prolog and encoding."""
        self.root = None
        self.xml_prolog = self.XML_HEADER.encode(self.encoding)
        self.xml_encoding = "utf-8"
        if propsrc != b"\n":
            self.root = etree.XML(propsrc, self.get_parser())
            self.xml_prolog = extract_xml_prolog(propsrc)
            self.xml_encoding = self.root.getroottree().docinfo.encoding
            # The prolog already contains any BOM. Use an explicit byte order
            # so encoding the body and final newline does not insert another.
            if self.xml_encoding.upper() == "UTF-16":
                self.xml_encoding = (
                    "UTF-16LE" if propsrc.startswith(BOM_UTF16_LE) else "UTF-16BE"
                )
            elif self.xml_encoding.upper() == "UTF-32":
                self.xml_encoding = (
                    "UTF-32LE" if propsrc.startswith(BOM_UTF32_LE) else "UTF-32BE"
                )

    def parse(self, propsrc) -> None:
        self.parse_xwiki_xml(propsrc)
        if self.root is not None:
            content = "".join(self.root.find("content").itertext())
            content = content.encode(self.encoding)
            self.extract_language()
            super().parse(content)

    def set_xwiki_xml_attributes(self, newroot) -> None:
        for child in newroot.findall("object"):
            newroot.remove(child)
        for child in newroot.findall("attachment"):
            newroot.remove(child)
        newroot.find("translation").text = "1"
        language_node = newroot.find("language")

        if self.gettargetlanguage():
            language_node.text = self.gettargetlanguage()
        else:
            language_node.text = self.getsourcelanguage()

        if language_node.text:
            newroot.set("locale", language_node.text)

    def write_xwiki_xml(self, newroot, out) -> None:
        xml_content = etree.tostring(
            newroot, encoding=self.xml_encoding, method="xml", xml_declaration=False
        )
        out.write(self.xml_prolog)
        out.write(xml_content)
        out.write("\n".encode(self.xml_encoding))

    def serialize(self, out) -> None:
        if self.root is None:
            self.root = etree.XML(self.XWIKI_BASIC_XML, self.get_parser())
        newroot = deepcopy(self.root)
        # We add a line break to ensure to have a line break before
        # closing of content tag.
        newroot.find(
            "content"
        ).text = f"{''.join(unit.getoutput() for unit in self.units).strip()}\n"
        # We only modify the XML attributes if we are editing a translation file
        # if we are editing the source file we should not modify it.
        if not self.is_source_file():
            self.set_xwiki_xml_attributes(newroot)
            # We only want a single line break before the closing node.
            newroot.find("content").tail = "\n"
        self.write_xwiki_xml(newroot, out)


class XWikiFullPage(XWikiPageProperties):
    """
    Represents a full XWiki Page translation: this file does not contains properties
    but its whole content needs to be translated.
    More information on
    https://dev.xwiki.org/xwiki/bin/view/Community/XWiki%20Translations%20Formats/#HXWikiFullContentTranslation.
    """

    Name = "XWiki Full Page"

    def parse(self, propsrc) -> None:
        self.parse_xwiki_xml(propsrc)
        if self.root is not None:
            content = "".join(self.root.find("content").itertext()).replace("\n", "\\n")
            title = "".join(self.root.find("title").itertext())
            forparsing = ""
            if content:
                forparsing += f"content={content}\n"
            if title:
                forparsing += f"title={title}\n"
            self.extract_language()
            super(XWikiPageProperties, self).parse(forparsing.encode(self.encoding))

    @staticmethod
    def output_unit(unit):
        value = unit.personality.encode(unit.source, unit.encoding)
        translation = unit.personality.encode(unit.target, unit.encoding)
        return translation or value

    def serialize(self, out) -> None:
        unit_title = self.findid("title")
        unit_content = self.findid("content")
        if self.root is None:
            self.root = etree.XML(self.XWIKI_BASIC_XML, self.get_parser())
        newroot = deepcopy(self.root)
        if unit_title is not None:
            newroot.find("title").text = self.output_unit(unit_title)
        if unit_content is not None:
            newroot.find("content").text = self.output_unit(unit_content).replace(
                "\\n", "\n"
            )
        # We only modify the XML attributes if we are editing a translation file
        # if we are editing the source file we should not modify it.
        if not self.is_source_file():
            self.set_xwiki_xml_attributes(newroot)
        self.write_xwiki_xml(newroot, out)
