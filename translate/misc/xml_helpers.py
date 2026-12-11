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

"""Helper functions for working with XML."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, BinaryIO, Literal, TextIO
from xml.parsers.expat import XML_PARAM_ENTITY_PARSING_NEVER, ParserCreate

from lxml import etree

if TYPE_CHECKING:
    import os

# some useful xpath expressions
xml_preserve_ancestors = etree.XPath(
    "ancestor-or-self::*[attribute::xml:space='preserve']"
)
"""All ancestors with xml:space='preserve'"""

xml_space_ancestors = etree.XPath("ancestor-or-self::*/attribute::xml:space")
"""All xml:space attributes in the ancestors"""

string_xpath = etree.XPath("string()")
"""Return a non-normalized string in the node subtree"""

string_xpath_normalized = etree.XPath("normalize-space()")
"""Return a (space) normalized string in the node subtree"""


def get_safe_xml_parser(
    *,
    encoding: str | None = None,
    strip_cdata: bool = False,
    collect_ids: bool = True,
) -> etree.XMLParser:
    """Return an XML parser suitable for untrusted input."""
    return etree.XMLParser(
        collect_ids=collect_ids,
        encoding=encoding,
        strip_cdata=strip_cdata,
        resolve_entities=False,
        no_network=True,
    )


def get_safe_xml_pull_parser(
    events: tuple[Literal["start", "end", "start-ns", "end-ns", "comment", "pi"], ...],
) -> etree.XMLPullParser:
    """Return a pull parser suitable for untrusted input."""
    return etree.XMLPullParser(
        events=events,
        collect_ids=False,
        strip_cdata=False,
        resolve_entities=False,
        no_network=True,
    )


def parse_xml(
    xml: str | bytes,
    *,
    encoding: str | None = None,
    strip_cdata: bool = False,
    collect_ids: bool = True,
) -> etree._Element:
    """Parse XML using the shared safe parser defaults."""
    return etree.fromstring(
        xml,
        parser=get_safe_xml_parser(
            encoding=encoding,
            strip_cdata=strip_cdata,
            collect_ids=collect_ids,
        ),
    )


def parse_xml_file(
    source: str | bytes | os.PathLike[str] | os.PathLike[bytes] | BinaryIO | TextIO,
    *,
    encoding: str | None = None,
    strip_cdata: bool = False,
    collect_ids: bool = True,
) -> etree._ElementTree:
    """Parse an XML document source using the shared safe parser defaults."""
    return etree.parse(
        source,
        parser=get_safe_xml_parser(
            encoding=encoding,
            strip_cdata=strip_cdata,
            collect_ids=collect_ids,
        ),
    )


class _XMLRootFound(Exception):
    """Stop scanning once the XML root start tag has been reached."""


def extract_xml_prolog(xml: bytes) -> bytes:
    """
    Return the original bytes before the root element of an XML document.

    Like XMLTextParser, use parser byte offsets to preserve original markup.
    Stop before parsing the root contents; callers must validate the document
    separately. External entities are never loaded.
    """
    parser = ParserCreate()
    parser.SetParamEntityParsing(XML_PARAM_ENTITY_PARSING_NEVER)
    root_start = 0

    def root_found(_name, _attributes) -> None:
        nonlocal root_start
        root_start = parser.CurrentByteIndex
        raise _XMLRootFound

    parser.StartElementHandler = root_found
    try:
        parser.Parse(xml, True)
    except _XMLRootFound:
        return xml[:root_start]
    return b""


class XMLTextParser:
    """Process XML character data while preserving the original markup."""

    EMIT_DEPTH = 1
    FOREIGN_DTD = True
    STRIP_CHARS: str | None = None

    def __init__(self, text: str) -> None:
        self.text = text.encode("utf-8")
        self.output: list[str] = []
        self.emit_start: int | None = None
        self.character_data = False
        self.raw_string = True
        self.in_string = False
        self.do_cleanup = False
        self.depth = 0
        self.parser = parser = ParserCreate()
        if self.FOREIGN_DTD:
            parser.UseForeignDTD(self.FOREIGN_DTD)
        parser.SetParamEntityParsing(XML_PARAM_ENTITY_PARSING_NEVER)
        parser.StartElementHandler = self.StartElementHandler
        parser.EndElementHandler = self.EndElementHandler
        parser.CharacterDataHandler = self.CharacterDataHandler
        parser.StartCdataSectionHandler = self.StartCdataSectionHandler
        parser.EndCdataSectionHandler = self.EndCdataSectionHandler
        parser.DefaultHandler = self.DefaultHandler

    def process_string(self, content: str) -> tuple[str, bool, bool]:
        """Transform a character-data section and return cleanup flags."""
        return content, False, False

    def cleanup_text(self, text: str) -> str:
        """Remove leading whitespace from the first transformed section."""
        if not self.output:
            return text.lstrip(self.STRIP_CHARS)
        return text

    def emit(self) -> None:
        """Emit the raw or transformed input since the previous parser event."""
        if self.emit_start is not None:
            text = self.text[self.emit_start : self.parser.CurrentByteIndex].decode(
                "utf-8"
            )
            self.do_cleanup = not self.raw_string
            if not self.raw_string:
                text, cleanup_start, self.do_cleanup = self.process_string(text)
                if cleanup_start:
                    text = self.cleanup_text(text)
            self.output.append(text)
            self.emit_start = None
        self.character_data = False
        self.raw_string = True
        self.in_string = False

    def StartElementHandler(self, _name, _attributes) -> None:
        self.emit()
        if self.depth >= self.EMIT_DEPTH:
            self.emit_start = self.parser.CurrentByteIndex
        self.depth += 1

    def EndElementHandler(self, _name) -> None:
        self.emit()
        if self.depth >= self.EMIT_DEPTH:
            self.emit_start = self.parser.CurrentByteIndex
        self.depth -= 1

    def CharacterDataHandler(self, _data) -> None:
        if not self.character_data and not self.in_string:
            self.emit()
            self.emit_start = self.parser.CurrentByteIndex
            self.raw_string = False
            self.in_string = True

    def StartCdataSectionHandler(self) -> None:
        self.emit()
        self.character_data = True
        self.emit_start = self.parser.CurrentByteIndex

    def EndCdataSectionHandler(self) -> None:
        self.character_data = False

    def DefaultHandler(self, _data) -> None:
        if self.depth >= self.EMIT_DEPTH:
            self.emit()
            self.emit_start = self.parser.CurrentByteIndex

    def parse(self) -> str:
        """Parse and return the transformed XML text."""
        self.parser.Parse(self.text, True)
        if self.depth >= self.EMIT_DEPTH:
            self.emit()
        if self.do_cleanup and self.output:
            self.output[-1] = self.output[-1].rstrip(self.STRIP_CHARS)
        return "".join(self.output)


def getText(node, xml_space="preserve"):
    """
    Extracts the plain text content out of the given node.

    This method resolves the effective xml:space attribute of the given node,
    and takes an optional default to use in case nothing is specified on the
    node or its ancestors.
    """
    xml_space = getXMLspaceInherited(node, xml_space)
    if xml_space == "default":
        return str(string_xpath_normalized(node))  # specific to lxml.etree
    return str(string_xpath(node))  # specific to lxml.etree


XML_NS = "http://www.w3.org/XML/1998/namespace"


def getXMLlang(node):
    """Gets the xml:lang attribute on node."""
    return node.get(f"{{{XML_NS}}}lang")


def setXMLlang(node, lang) -> None:
    """Sets the xml:lang attribute on node."""
    node.set(f"{{{XML_NS}}}lang", lang)


def getXMLspace(node, default=None):
    """Gets the xml:space attribute on node."""
    value = node.get(f"{{{XML_NS}}}space")
    if value is None:
        return default
    return value


def getXMLspaceInherited(node, default=None):
    """Gets the nearest xml:space attribute on node or its ancestors."""
    values = xml_space_ancestors(node)
    if values:
        return str(values[-1])
    return default


def setXMLspace(node, value) -> None:
    """Sets the xml:space attribute on node."""
    node.set(f"{{{XML_NS}}}space", value)


def namespaced(namespace, name):
    """
    Returns name in Clark notation within the given namespace.

    For example namespaced("source") in an XLIFF document might return::

      {urn:oasis:names:tc:xliff:document:1.1}source

    This is needed throughout lxml.
    """
    if namespace:
        return f"{{{namespace}}}{name}"
    return name


MULTIWHITESPACE_PATTERN = r"[\n\r\t ]+"
MULTIWHITESPACE_RE = re.compile(MULTIWHITESPACE_PATTERN, re.MULTILINE)


def normalize_space(text: str):
    """Normalize the given text for implementation of ``xml:space="default"``."""
    return MULTIWHITESPACE_RE.sub(" ", text)


def normalize_xml_space(node, xml_space: str, remove_start: bool = False) -> None:
    """
    Normalize spaces following the nodes xml:space, or alternatively the
    given xml_space parameter.
    """
    parent = node.getparent()
    tail_space = (
        getXMLspaceInherited(parent, xml_space) if parent is not None else xml_space
    )
    xml_space = getXMLspace(node) or xml_space

    last_text_node: etree._Element | None = None

    def normalize_element(element, inherited_space: str) -> None:
        nonlocal remove_start, last_text_node
        element_space = getXMLspace(element) or inherited_space

        # Empty inline elements represent placeholders between text runs.
        if not element.text and len(element) == 0:
            remove_start = False
            last_text_node = None
        if element.text:
            if element_space != "preserve":
                element.text = normalize_space(element.text)
                if remove_start:
                    element.text = element.text.lstrip(" ")
            if element.text:
                remove_start = element.text[-1] in " \t\r\n"
                last_text_node = (
                    element
                    if len(element) == 0 and element_space != "preserve"
                    else None
                )

        for child in element:
            if isinstance(child.tag, str):
                normalize_element(child, element_space)
            elif child.tag is etree.Entity:
                remove_start = False
                last_text_node = None
            # Tails belong to the parent, including tails of preserved children.
            if child.tail:
                if element_space != "preserve":
                    child.tail = normalize_space(child.tail)
                    if remove_start:
                        child.tail = child.tail.lstrip(" ")
                if child.tail:
                    remove_start = child.tail[-1] in " \t\r\n"
                    last_text_node = None

    normalize_element(node, xml_space)
    if node.tail and tail_space != "preserve":
        node.tail = normalize_space(node.tail)

    # Delay trimming until all following text and placeholders are accounted for.
    if last_text_node is not None and last_text_node.text:
        last_text_node.text = last_text_node.text.rstrip(" ")


def reindent(
    elem,
    level: int = 0,
    indent: str = "  ",
    max_level: int = 4,
    skip: set[str] | None = None,
    toplevel=True,
    leaves: set[str] | None = None,
    *,
    inline_tags: set[str] | None = None,
    ignore_preserve: set[str] | None = None,
    trailing_eol: bool = False,
) -> None:
    """
    Adjust indentation to match specification.

    Each nested tag is identified by indent string, up to
    max_level depth, possibly skipping tags listed in skip. Preserve mixed
    content when a child is one of the specified inline tags.
    """
    if ignore_preserve is None:
        ignore_preserve = set()
    if skip is None:
        skip = set()
    if leaves is None:
        leaves = set()
    if elem.tag is etree.Entity or elem.tag is etree.Comment:
        return
    # Strip possible namespace from tag
    tag_name = elem.tag.split("}", 1)[-1]

    i = f"\n{indent * level}"
    if tag_name in skip:
        next_level = level
        extra_i = i
    else:
        next_level = level + 1
        extra_i = i + indent
    if level < max_level:
        is_leave = tag_name in leaves or (
            inline_tags is not None
            and len(elem)
            and any(
                elem.find(tag if tag.startswith("{") else f"{{*}}{tag}") is not None
                for tag in inline_tags
            )
        )

        if (
            (not elem.text or not elem.text.strip())
            and (getXMLspace(elem) != "preserve" or tag_name in ignore_preserve)
            and len(elem)
            and elem[0].tag is not etree.Entity
            and not is_leave
        ):
            elem.text = extra_i
        if not elem.tail or not elem.tail.strip():
            elem.tail = i
        if not is_leave and len(elem):
            for child in elem:
                reindent(
                    elem=child,
                    level=next_level,
                    indent=indent,
                    max_level=max_level,
                    skip=skip,
                    toplevel=False,
                    leaves=leaves,
                    inline_tags=inline_tags,
                    ignore_preserve=ignore_preserve,
                    trailing_eol=trailing_eol,
                )

            # Adjust last element
            child = elem[-1]
            if (
                not child.tail or not child.tail.strip()
            ) and child.tag is not etree.Entity:
                child.tail = i
    if toplevel:
        if trailing_eol:
            elem.tail = "\n"
        elif not elem.tail or not elem.tail.strip():
            elem.tail = ""
    elif not elem.tail or not elem.tail.strip():
        elem.tail = i


def expand_closing_tags(elem) -> None:
    """
    Changes value of empty XML tags to empty string.

    This changes lxml behavior to render these tags as
    <tag></tag> instead of <tag />
    """
    elements = [elem]
    while elements:
        elem = elements.pop()
        if elem.tag is etree.Entity:
            continue
        if elem.text is None:
            elem.text = ""
        elements.extend(elem)


# Characters which will get rejected by lxml, based on
# https://github.com/lxml/lxml/blob/3ccc7d583e325ceb0ebdf8fc295bbb7fc8cd404d/src/lxml/apihelpers.pxi#L1474-L1503
# and
# https://github.com/GNOME/libxml2/blob/723b4de04015c5acccd3cda5dd60db7d00702064/include/libxml/chvalid.h#L108-L110
XML_INVALID_CHARS_TRANS = str.maketrans(
    dict.fromkeys(
        (
            "\x00",  # Unicode Character 'NULL' (U+0000)
            "\x01",  # Unicode Character 'START OF HEADING' (U+0001)
            "\x02",  # Unicode Character 'START OF TEXT' (U+0002)
            "\x03",  # Unicode Character 'END OF TEXT' (U+0003)
            "\x04",  # Unicode Character 'END OF TRANSMISSION' (U+0004)
            "\x05",  # Unicode Character 'ENQUIRY' (U+0005)
            "\x06",  # Unicode Character 'ACKNOWLEDGE' (U+0006)
            "\x07",  # Unicode Character 'BELL' (U+0007), "\a" in Python
            "\x08",  # Unicode Character 'BACKSPACE' (U+0008), "\b" in Python
            "\x0b",  # Unicode Character 'LINE TABULATION' (U+000B), "\v" in Python
            "\x0c",  # Unicode Character 'FORM FEED (FF)' (U+000C), "\f" in Python
            "\x0e",  # Unicode Character 'SHIFT OUT' (U+000E)
            "\x0f",  # Unicode Character 'SHIFT IN' (U+000F)
            "\x10",  # Unicode Character 'DATA LINK ESCAPE' (U+0010)
            "\x11",  # Unicode Character 'DEVICE CONTROL ONE' (U+0011)
            "\x12",  # Unicode Character 'DEVICE CONTROL TWO' (U+0012)
            "\x13",  # Unicode Character 'DEVICE CONTROL THREE' (U+0013)
            "\x14",  # Unicode Character 'DEVICE CONTROL FOUR' (U+0014)
            "\x15",  # Unicode Character 'NEGATIVE ACKNOWLEDGE' (U+0015)
            "\x16",  # Unicode Character 'SYNCHRONOUS IDLE' (U+0016)
            "\x17",  # Unicode Character 'END OF TRANSMISSION BLOCK' (U+0017)
            "\x18",  # Unicode Character 'CANCEL' (U+0018)
            "\x19",  # Unicode Character 'END OF MEDIUM' (U+0019)
            "\x1a",  # Unicode Character 'SUBSTITUTE' (U+001A)
            "\x1b",  # Unicode Character 'ESCAPE' (U+001B)
            "\x1c",  # Unicode Character 'INFORMATION SEPARATOR FOUR' (U+001C)
            "\x1d",  # Unicode Character 'INFORMATION SEPARATOR THREE' (U+001D)
            "\x1e",  # Unicode Character 'INFORMATION SEPARATOR TWO' (U+001E)
            "\x1f",  # Unicode Character 'INFORMATION SEPARATOR ONE' (U+001F)
            "\ufffe",  # Invalid character
            "\uffff",  # Invalid character
            *(chr(x) for x in range(0xD800, 0xDFFF + 1)),
        )
    )
)


def valid_chars_only(text: str) -> str:
    """Prevent to crash libxml with unexpected chars."""
    return text.translate(XML_INVALID_CHARS_TRANS)


def safely_set_text(node, text: str) -> None:
    """
    Safe updating of ElementTree text of a node.

    In case of ValueError it strips any characters refused by lxml.
    """
    try:
        node.text = text
    except ValueError:
        # Prevents "All strings must be XML compatible" when string contains a control characters
        node.text = valid_chars_only(text)


def clear_content(node) -> None:
    """
    Removes XML node content.

    Unlike clear() this is not removing attributes.
    """
    for child in node.iterchildren(reversed=True):
        node.remove(child)
    node.text = None
