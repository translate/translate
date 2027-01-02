#
# Copyright 2004-2011 Zuza Software Foundation
# 2013, 2016 F Wolff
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

"""Parsing of the XML/HTML tags found in translation units."""

from __future__ import annotations

import re

# Read names up to a markup delimiter, including namespace prefixes.
_name = r"""[^\s/<>=!?"']"""
tagname_re = re.compile(rf"<\s*(/?{_name}*).*?(/)?\s*>\Z", re.DOTALL)

# We allow escaped quotes, probably for old escaping style of OOo helpcontent
# TODO: remove escaped strings once usage is audited
property_re = re.compile(
    rf"""\s({_name}+)\s*=\s*((\\?".*?\\?")|(\\?'.*?\\?'))""", re.DOTALL
)

# Comments, CDATA and processing instructions have their own terminators.
# Only ordinary tags need attribute quoting to protect a literal >.
tag_re = re.compile(
    r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<\?.*?\?>|"
    r"""<(?:[^<>"']|"[^"]*"|'[^']*')+>""",
    re.DOTALL,
)

TagProperty = tuple[str | None, str | None, str | None]
_Tag = tuple[TagProperty, ...]

_HTML_VOID_ELEMENTS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)


def tagname(string: str) -> str:
    """Returns the name of the XML/HTML tag in string."""
    tagname_match = tagname_re.match(string)
    assert tagname_match is not None, f"Expected tag in string: {string}"
    # Extract the tag name (group 1) and optional slash (group 2)
    group1 = tagname_match.group(1) or ""
    group2 = tagname_match.group(2) or ""
    return group1 + group2


def intuplelist(pair: TagProperty, patterns: list[TagProperty]) -> TagProperty:
    """
    Tests to see if pair == (a,b,c) is in list, but handles None entries in
    list as wildcards (only allowed in positions "a" and "c"). We take a
    shortcut by only considering "c" if "b" has already matched.
    """
    a, b, c = pair

    if (b, c) == (None, None):
        # This is a tagname
        return pair

    for pattern in patterns:
        x, y, z = pattern

        if (x, y) in {(a, b), (None, b)} and z in {None, c}:
            return pattern

    return pair


# Ignore spacing between declaration fields, preserving whitespace in quoted values.
_declaration_token = re.compile(r"""'[^']*'|"[^"]*"|[^\s='"]+|[='"]""")


def _declaration_signature(match: str) -> str:
    end = "?>" if match.startswith("<?") else ">"
    fields = _declaration_token.findall(match[2 : -len(end)])
    normalized = (
        repr(field[1:-1]) if field.startswith(("'", '"')) else field for field in fields
    )
    return match[:2] + " ".join(normalized) + end


def tagproperties(matches: list[str], ignore: list[TagProperty]) -> list[TagProperty]:
    """
    Returns all the properties in the XML/HTML tag string as (tagname,
    propertyname, propertyvalue), but ignore those combinations specified in
    ignore.
    """
    properties: list[TagProperty] = []

    for match in matches:
        if match.startswith("<!--"):
            properties.append(("!--", None, None))
            continue
        if match.startswith("<![CDATA["):
            properties.append(("![CDATA[", None, None))
            continue
        if match.startswith(("<?", "<!")):
            if re.match(r"<(?:\?xml|!DOCTYPE)\s", match):
                match = _declaration_signature(match)
            properties.append((match, None, None))
            continue
        tag = tagname(match)
        properties += [(tag, None, None)]
        # Now we isolate the attribute pairs.
        pairs = property_re.findall(match)

        for attribute, value, _a, _b in pairs:
            # Strip the quotes:
            pair = (tag, attribute, value[1:-1])
            if pair not in ignore and intuplelist(pair, ignore) == pair:
                properties.append(pair)

    return properties


def match_reordered_tags(source: list[_Tag], target: list[_Tag]) -> bool:
    """Compare tag trees while allowing sibling subtrees to move."""
    if source == target:
        return True

    subtrees: dict[tuple[_Tag, tuple[int, ...], int | None], int] = {}

    def signature(tags: list[_Tag]) -> tuple[int, ...] | None:
        # Walk backwards to match closing tags while treating void elements
        # and self-closing tags as leaves.
        nodes: list[int] = []
        closing_tags: list[tuple[str, int]] = []
        for index, tag in enumerate(reversed(tags)):
            name = tag[0][0] or ""
            children: list[int] = []
            position = None
            if name.startswith("<!"):
                # Declarations keep their document position.
                position = index
            elif name.startswith("<?"):
                # Each completed sibling occupies one slot regardless of its depth.
                position = len(nodes) - (closing_tags[-1][1] if closing_tags else 0)
            elif name.startswith("/"):
                closing_tags.append((name[1:], len(nodes)))
            elif closing_tags and name == closing_tags[-1][0]:
                _, start = closing_tags.pop()
                children = nodes[start:]
                del nodes[start:]
            elif (
                name not in {"", "!--", "![CDATA["}
                and not name.endswith("/")
                and name.lower() not in _HTML_VOID_ELEMENTS
            ):
                # An unmatched opening can be an implicit parent in HTML.
                return None

            # Word order can change in translation. Sort siblings, keeping each
            # element's full name, attributes and descendants together.
            subtree = (tag, tuple(sorted(children)), position)
            nodes.append(subtrees.setdefault(subtree, len(subtrees)))

        # A stray closing tag also makes the structure ambiguous.
        if closing_tags:
            return None
        return tuple(sorted(nodes))

    source_signature = signature(source)
    return source_signature is not None and source_signature == signature(target)
