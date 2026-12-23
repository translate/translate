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
tagname_re = re.compile(rf"<\s*(/?{_name}*).*?(/)?\s*>", re.DOTALL)

# We allow escaped quotes, probably for old escaping style of OOo helpcontent
# TODO: remove escaped strings once usage is audited
property_re = re.compile(
    rf"""\s({_name}+)\s*=\s*((\\?".*?\\?")|(\\?'.*?\\?'))""", re.DOTALL
)

# The whole tag. Quoted attribute values may contain '>', so a tag
# cannot be matched by stopping at the first '>': <span title="a > b">
# must match as one tag, or the leftover quote would be mistaken for a
# quotation mark by checks that strip markup first (see filterxml).
#
# A tag starts with a name (or '/' for a closing tag), and a '<' never
# occurs inside it: quoted values therefore stop at a '<' as well, so
# that a quote left open by malformed markup cannot pair up with a
# quote in the text that follows and swallow the text in between.
# Declarations, CDATA sections and processing instructions hold no
# attributes, so they keep ending at the first '>'. Comments end at
# their own delimiter instead: their content is not attribute text
# either, but it may contain '>' and quotes, and stopping at the
# first '>' would leave the rest of the comment behind as if it were
# text. The comment alternative cannot contain '--', so it always
# ends at the first closing delimiter.
#
# A quote only opens an attribute value when it follows '=' (with
# optional whitespace): a quote anywhere else in the span is text that
# merely looks like markup (e.g. a<b and "x > y"), and treating it as a
# value delimiter would hide it from the checks. Without a quoted
# value, the quote-aware match fails and the last alternative matches
# the tag up to the first '>' instead, like the original expression
# did: malformed markup then stays visible to the checks instead of
# leaking into the text.
#
# A value that crosses '>' is admitted in two shapes only, and
# each is a subset of the single loop a greedy reading would span.
# In the first, values that do not cross lead — told apart from the
# crossing one by the '>' itself, so the scan stays deterministic —
# and the crossing value is the tag's last attribute: prose that
# merely looks like markup, such as a<b and x="1 > 2" and c>d, has
# text after its quoted string, so it cannot finish there and falls
# through. In the second, every attribute is an assignment, so a
# bare prose token ends the match just the same; this is the shape
# that admits a crossing value followed by further attributes, as
# in <span title="a > b" class="c">. A boolean attribute after a
# crossing value matches neither shape and falls through too.
#
# Within an alternative the tokens are told apart by the first
# non-space character, and whitespace rides at the head of each
# token (and once more after the group), so a run of whitespace has
# a single possible owner and the engine never retries segments in
# combination: '=' either leads a quoted value or, when no quoted
# value follows (the lookahead), stands alone. When a quote follows
# '=' but the value is never closed, no alternative matches at the
# '=' and the span fails there at once. The crossing value's first
# class stops at the first '>' for good: letting it hold '>' as
# well would let the split between the two classes slide over a
# run of '>' characters, retrying every split in turn, which is
# quadratic in the run's length.
#
# A tag name starts with the characters tagname_re reads as a name
# (the _name class above, which also covers digits in placeholder
# tags like <1> and printf placeholders like <%s>), or with '/' for
# a closing tag, and whitespace may follow the '<' (< b>): tagname_re
# accepts all of these, and the original expression matched them,
# so a span it reads as a tag must not be invisible here — xmltags
# could not see the tag dropped, and filterxml could not strip it.
# The quote-aware alternative nevertheless asks for the name right
# after the '<', with no whitespace between: a '<' followed by a
# space does not open a tag, it opens prose — a comparison like
# a < b and x="1 > 2" and c > d lives there, and letting the
# quote-aware alternative read its quoted string as an attribute
# value would swallow the comparison whole, hiding a quotation
# mark the checks are meant to see. Spans with the space fall to
# the original alternative below, which stops at the first '>' —
# the reading the base gave them — and placeholder spans like
# < b> still match there, so they stay visible and strippable.
#
# The last alternative is the original expression itself: the
# original matched every non-empty span from '<' to the next '>' —
# <"hi">, <="b">, <=> and < > included — and a span it read as
# markup must not turn invisible just because it does not start
# with a name character. It only fires where the quote-aware
# alternatives do not match, so it cannot reopen the backtracking
# they removed: like them, it is linear in the span it scans.
_name_start = rf"(?:{_name}|/)"
tag_re = re.compile(
    rf"""<{_name_start}(?:\s*(?:[^>"'<=\s]|=\s*"[^"<>]*"|=\s*'[^'<>]*'|=(?!\s*["'])))*\s*=\s*(?:"[^"<>]*>[^"<]*"|'[^'<>]*>[^'<]*')\s*/?>"""
    rf"""|<(?:{_name}|/){_name}*(?:\s+{_name}+\s*=\s*(?:"[^"<]*"|'[^'<]*'|[^\s>"'<]+))*\s*/?>"""
    rf"""|<!--(?:[^-]|-(?!-))*-->"""
    rf"""|<[!?][^>]*>"""
    rf"""|<[^>]+>"""
)

TagProperty = tuple[str | None, str | None, str | None]
_Tag = tuple[TagProperty, ...]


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


def tagproperties(matches: list[str], ignore: list[TagProperty]) -> list[TagProperty]:
    """
    Returns all the properties in the XML/HTML tag string as (tagname,
    propertyname, propertyvalue), but ignore those combinations specified in
    ignore.
    """
    properties: list[TagProperty] = []

    for match in matches:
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
    """Compare tag sequences while allowing structurally identical siblings to move."""
    if source == target:
        return True
    if [tag[0] for tag in source] != [tag[0] for tag in target]:
        return False

    shapes: dict[tuple[str, tuple[int, ...]], int] = {}
    subtrees: dict[tuple[int, _Tag, tuple[int, ...]], int] = {}

    def signature(tags: list[_Tag]) -> tuple[int, ...] | None:
        # Walk backwards so HTML void tags and unmatched openings can be
        # treated as leaves while matching the surrounding opening and closing tags.
        nodes: list[tuple[int, int]] = []
        closing_tags: list[tuple[str, int]] = []
        for tag in reversed(tags):
            name = tag[0][0] or ""
            children: list[tuple[int, int]] = []
            if name.startswith("/"):
                closing_tags.append((name[1:], len(nodes)))
            elif closing_tags and name == closing_tags[-1][0]:
                _, start = closing_tags.pop()
                children = nodes[start:]
                del nodes[start:]

            # Keep child tag shapes in order and compare complete subtrees
            # within that shape, so a declaration moves with its descendants.
            shape = (name, tuple(child_shape for child_shape, _ in children))
            shape_id = shapes.setdefault(shape, len(shapes))
            subtree = (shape_id, tag, tuple(sorted(child for _, child in children)))
            subtree_id = subtrees.setdefault(subtree, len(subtrees))
            nodes.append((shape_id, subtree_id))

        # A stray closing tag makes the structure ambiguous. In this case
        # only an exact match of normalized tags is accepted.
        if closing_tags:
            return None
        return tuple(sorted(subtree_id for _, subtree_id in nodes))

    source_signature = signature(source)
    return source_signature is not None and source_signature == signature(target)
