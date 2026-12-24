#
# Copyright 2018 BhaaL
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

"""Module for handling flat XML files."""

from lxml import etree

from translate.misc.xml_helpers import (
    get_safe_xml_pull_parser,
    getText,
    namespaced,
    parse_xml,
    reindent,
    safely_set_text,
)
from translate.storage import base

_XML_FEED_SIZE = 8 * 1024


def _check_xml_structure(xml: str | bytes, value_name: str, max_units: int) -> None:
    """Count units and other XML nodes before building the retained tree."""
    limit = base.get_parse_structure_limit(max_units)
    parser = get_safe_xml_pull_parser(("start", "end", "start-ns", "comment", "pi"))
    events = parser.read_events()
    depth = 0
    structures = 0
    units = 0
    for start in range(0, len(xml), _XML_FEED_SIZE):
        parser.feed(xml[start : start + _XML_FEED_SIZE])
        for event, node in events:
            if event == "start":
                structures += 1 + len(node.attrib)
                if depth == 1 and node.tag == value_name:
                    units += 1
                    if units > max_units:
                        raise base.ParseError(
                            "translation file exceeds the unit extraction limit"
                        )
                depth += 1
            elif event == "end":
                depth -= 1
                if depth:
                    node.clear()
            else:
                structures += 1

            if structures > limit:
                raise base.ParseError(
                    f"flatXML exceeds the {limit} structure parse limit"
                )
            if (
                event in {"end", "comment", "pi"}
                and (parent := node.getparent()) is not None
            ):
                while node.getprevious() is not None:
                    del parent[0]
    parser.close()


class FlatXMLUnit(base.TranslationUnit):
    """A single term in the XML file."""

    DEFAULT_NAMESPACE = None
    DEFAULT_ELEMENT_NAME = "str"
    DEFAULT_ATTRIBUTE_NAME = "key"

    def __init__(
        self,
        source=None,
        namespace=None,
        element_name=None,
        attribute_name=None,
        **kwargs,
    ) -> None:
        self.namespace = namespace or self.DEFAULT_NAMESPACE
        self.element_name = element_name or self.DEFAULT_ELEMENT_NAME
        self.attribute_name = attribute_name or self.DEFAULT_ATTRIBUTE_NAME
        self.xmlelement = etree.Element(self.namespaced(self.element_name))
        super().__init__(source, **kwargs)

    def __str__(self) -> str:
        # "unicode" encoding keeps the unicode status of the output
        return etree.tostring(self.xmlelement, encoding="unicode")

    @property
    def source(self):
        """Unique identifier of this unit."""
        return self.xmlelement.get(self.attribute_name)

    @source.setter
    def source(self, source) -> None:
        """Updates the unique identifier of this unit."""
        self._invalidate_store_indexes()
        self.xmlelement.set(self.attribute_name, source)

    @property
    def target(self):
        """Translated string of this unit."""
        return self.node_text

    @target.setter
    def target(self, target) -> None:
        """Updates the translated string of this unit."""
        if self.target == target:
            return
        safely_set_text(self.xmlelement, target)

    def namespaced(self, name):
        """Returns name in Clark notation."""
        return namespaced(self.namespace, name)

    @property
    def node_text(self):
        """Rext content of the XML element."""
        if self.xmlelement is None:
            return None

        return getText(self.xmlelement)

    @classmethod
    def createfromxmlElement(
        cls, element, namespace=None, element_name="str", attribute_name="key"
    ):
        """
        Attempts to create a unit from the passed element.

        element must not be None and must match the given element name
        (including namespace); otherwise None will be returned.
        """
        if element is None:
            return None
        if element.tag != namespaced(namespace, element_name):
            return None
        unit = cls(
            source=None,
            namespace=namespace,
            element_name=element_name,
            attribute_name=attribute_name,
        )
        unit.xmlelement = element
        return unit


class NOTPROVIDED:
    pass


class FlatXMLFile(base.TranslationStore):
    """Class representing a flat XML file store."""

    UnitClass = FlatXMLUnit
    _bound_parse_input = True
    _name = "Flat XML File"
    Mimetypes = ["text/xml"]
    Extensions = ["xml"]

    DEFAULT_ROOT_NAME = "root"
    DEFAULT_VALUE_NAME = "str"
    DEFAULT_KEY_NAME = "key"
    DEFAULT_NAMESPACE = None
    DEFAULT_INDENT_CHARS = "  "
    DEFAULT_TRAILING_EOL = True
    XML_DECLARATION = True

    def __init__(
        self,
        inputfile=None,
        sourcelanguage="en",
        targetlanguage=None,
        root_name=None,
        value_name=None,
        key_name=None,
        namespace=None,
        indent_chars=NOTPROVIDED,
        trailing_eol=None,
        **kwargs,
    ) -> None:
        self.root_name = root_name or self.DEFAULT_ROOT_NAME
        self.value_name = value_name or self.DEFAULT_VALUE_NAME
        self.key_name = key_name or self.DEFAULT_KEY_NAME
        self.namespace = namespace or self.DEFAULT_NAMESPACE
        self.indent_chars = (
            self.DEFAULT_INDENT_CHARS if indent_chars is NOTPROVIDED else indent_chars
        )
        self.trailing_eol = (
            self.DEFAULT_TRAILING_EOL if trailing_eol is None else trailing_eol
        )

        super().__init__(**kwargs)
        if inputfile is not None:
            self.parse(inputfile)
        else:
            self.make_empty_file()
            self.setsourcelanguage(sourcelanguage)
            self.settargetlanguage(targetlanguage)

    def addunit(self, unit, new=True) -> None:
        unit.namespace = self.namespace
        super().addunit(unit)
        if new:
            self.root.append(unit.xmlelement)

    def removeunit(self, unit) -> None:
        super().removeunit(unit)
        self.root.remove(unit.xmlelement)

    def reindent(self) -> None:
        """Reindents the backing document to be consistent."""
        # no elements? nothing to do.
        if not len(self.root):
            return

        if self.indent_chars is None:
            # indent None means: linearize
            self.root.text = None
            for child in self.root:
                child.tail = None
        else:
            reindent(self.root, indent=self.indent_chars)

        if self.trailing_eol:
            # ensure trailing EOL for VCS
            self.root.tail = "\n"

    def serialize(self, out) -> None:
        self.reindent()
        self.document.write(
            out, xml_declaration=self.XML_DECLARATION, encoding=self.encoding
        )

    def make_empty_file(self) -> None:
        """Initializes the backing document to be an empty root element."""
        self.root = etree.Element(self.namespaced(self.root_name))
        self.document = self.root.getroottree()

    def parse(self, xml) -> None:  # ty:ignore[lost-keyword-for-regular-parameter]
        """Parses the passed xml file into the backing document."""
        if not hasattr(self, "filename"):
            self.filename = getattr(xml, "name", "")
        if hasattr(xml, "read"):
            xml.seek(0)
            xml = self._read_parse_input(xml)
        else:
            self._check_parse_input_size(xml)

        if (max_units := base.get_parsed_unit_limit()) is not None:
            _check_xml_structure(xml, self.namespaced(self.value_name), max_units)
        self.root = parse_xml(xml, strip_cdata=False)
        self.document = self.root.getroottree()
        self.encoding = self.document.docinfo.encoding

        root_name = self.namespaced(self.root_name)
        assert self.root.tag == root_name, (
            f"expected root name to be {root_name} but got {self.root.tag}"
        )
        if len(self.root):
            # we'd expect at least one child element to have the correct
            # name and attributes; otherwise the name parameters might've
            # been wrong/typo'd and need to be addressed in order to avoid
            # coming up empty when the file actually contains entries.
            value_name = self.namespaced(self.value_name)
            first_match = next(self.root.iterchildren(value_name), None)
            assert first_match is not None, (
                f"expected value name to be {value_name} but first node is {self.root[0].tag}"
            )

            assert first_match.get(self.key_name), (
                f"expected key attribute to be {self.key_name}, found attribute(s): {','.join(first_match.attrib)}"
            )

        for entry in self.root:
            unit = self.UnitClass.createfromxmlElement(
                entry,
                namespace=self.namespace,
                element_name=self.value_name,
                attribute_name=self.key_name,
            )
            if unit is not None:
                self.addunit(unit, new=False)

    def namespaced(self, name):
        """Returns name in Clark notation."""
        return namespaced(self.namespace, name)
