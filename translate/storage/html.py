#
# Copyright 2004-2006,2008 Zuza Software Foundation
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
#

"""module for parsing html files for translation."""

import html.parser
import re
from html.entities import html5

from translate.lang.data import is_rtl
from translate.storage import base
from translate.storage.base import ParseError

DEFAULT_MAX_NESTING_DEPTH = 256
DEFAULT_MAX_METADATA_BYTES = 16 * 1024 * 1024


class HTMLLimitError(ParseError):
    """The HTML parser exceeded its nesting or metadata budget."""


class htmlunit(base.TranslationUnit):
    """A unit of translatable/localisable HTML content."""

    def __init__(self, source=None) -> None:
        super().__init__(source)
        self.locations = []
        self._context = ""

    def addlocation(self, location) -> None:
        self.locations.append(location)

    def getlocations(self):
        """Get the list of locations for this unit."""
        return self.locations

    def getcontext(self):
        """Get the message context."""
        return self._context

    def setcontext(self, context) -> None:
        """Set the message context."""
        self._invalidate_store_indexes()
        self._context = context or ""

    def getid(self):
        """Returns a unique identifier for this unit."""
        if self._context:
            return f"{self._context}\04{self.source}"
        return self.source


class htmlfile(html.parser.HTMLParser, base.TranslationStore):
    UnitClass = htmlunit

    TRANSLATABLE_ELEMENTS = [
        "address",
        "article",
        "aside",
        "blockquote",
        "button",
        "caption",
        "dd",
        "dt",
        "div",
        "figcaption",
        "footer",
        "header",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "label",
        "li",
        "main",
        "nav",
        "option",
        "p",
        "pre",
        "section",
        "span",
        "td",
        "th",
        "title",
    ]
    """These HTML elements (tags) will be extracted as translation units, unless
    they lack translatable text content.
    In case one translatable element is embedded in another, the outer translation
    unit will be split into the parts before and after the inner translation unit,
    except for elements listed in INLINE_TRANSLATABLE_ELEMENTS."""

    INLINE_TRANSLATABLE_ELEMENTS = {"span"}
    """These elements start a translation unit only when they are not already
    contained in one. This allows standalone inline content to be translated without
    splitting an enclosing translation unit."""

    TRANSLATABLE_ATTRIBUTES = [
        "abbr",  # abbreviation for a table header cell
        "alt",
        "aria-braillelabel",
        "aria-brailleroledescription",
        "aria-colindextext",
        "aria-description",
        "aria-label",
        "aria-placeholder",
        "aria-roledescription",
        "aria-rowindextext",
        "aria-valuetext",
        "summary",
        "title",  # tooltip text for an element
        "value",
    ]
    """Text from these HTML attributes will be extracted as translation units.
    Note: the content attribute of meta tags is a special case."""

    TRANSLATABLE_ATTRIBUTE_TAGS = {
        "download": {"a", "area"},
        "label": {"optgroup", "option", "track"},
        "lang": {"html"},
        "placeholder": {"input", "textarea"},
    }

    TRANSLATABLE_METADATA = [
        "description",
        "keywords",
        "og:title",
        "og:description",
        "og:site_name",
        "og:image:alt",
        "twitter:title",
        "twitter:description",
        "twitter:image:alt",
        "video:actor:role",
        "video:tag",
        "article:section",
        "article:tag",
        "payment:description",
    ]
    """Document metadata from meta elements with these names will be extracted as translation units.
    Includes standard meta tags and common social media tags (Open Graph and Twitter Cards).
    Reference `<https://developer.mozilla.org/en-US/docs/Web/HTML/Element/meta/name>`_"""

    EMPTY_HTML_ELEMENTS = [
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
    ]
    """An empty element is an element that cannot have any child nodes (i.e., nested
    elements or text nodes). In HTML, using a closing tag on an empty element is
    usually invalid.
    Reference `<https://developer.mozilla.org/en-US/docs/Glossary/Empty_element>`_"""

    WHITESPACE_RE = re.compile(r"\s+")

    LEADING_WHITESPACE_RE = re.compile(r"^(\s+)")

    TRAILING_WHITESPACE_RE = re.compile(r"(\s+)$")

    ATTRIBUTE_BARE_AMPERSAND_RE = re.compile(
        r"&(?!(?:#[0-9]+|#[xX][0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9._:-]*);)"
    )

    META_RE = re.compile(
        rb"<meta\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>",
        re.IGNORECASE,
    )

    META_ATTRIBUTE_RE = re.compile(
        rb"""(?P<name>[^\s"'<>/=]+)\s*=\s*(?:
            "(?P<double>[^\"]*)"
            |'(?P<single>[^']*)'
            |(?P<bare>[^\s"'=<>`]+)
        )""",
        re.VERBOSE,
    )

    ENCODING_RE = re.compile(
        rb"(?:^|[;\s])charset\s*=\s*[\"']?\s*([^\s\"'/>;]+)",
        re.IGNORECASE,
    )

    def __init__(
        self,
        inputfile=None,
        callback=None,
        *,
        max_nesting_depth: int | None = DEFAULT_MAX_NESTING_DEPTH,
        max_metadata_bytes: int | None = DEFAULT_MAX_METADATA_BYTES,
    ) -> None:
        super().__init__(convert_charrefs=False)
        base.TranslationStore.__init__(self)
        if any(
            limit is not None and limit < 0
            for limit in (max_nesting_depth, max_metadata_bytes)
        ):
            raise ValueError("HTML parser limits must be nonnegative")
        self._max_nesting_depth = max_nesting_depth
        self._remaining_metadata_bytes = max_metadata_bytes

        # store parameters
        self.filename = getattr(inputfile, "name", None)
        if callback is None:
            self.callback = self._simple_callback
        else:
            self.callback = callback

        # initialize state
        self.filesrc = ""
        self.tag_path = []
        self._translation_unit_element_stack = []
        self._element_markup_stack = []
        self.tu_content = []
        self.tu_location = None
        self.tu_docpath = None
        self.tu_inherited_metadata = {}
        self.ignore_depth = 0  # Track nesting level of ignored elements
        self.comment_ignore = False  # Track if inside <!-- translate:off -->
        self.ignore_tag_stack = []  # Track which tags have ignore attribute
        self.ancestor_id_stack = []  # stack of ancestor ids (top is nearest)
        self._id_pushed_stack = []  # parallel to tag stack: did this element push an id?
        self._id_depth_stack = []  # indices into tag_path where ids were pushed
        self._id_pos_stack = []  # positions (line, col) where ancestor ids start
        self._ancestor_id_label_stack = []  # labels for ancestor ids (id or id:line-col)
        self._id_seen = set()  # track seen ids to disambiguate labels
        self._units_by_source = {}  # Track units by normalized source to add context only when needed for disambiguation
        self._units_by_src_ctx = {}  # Fast lookup for units created with explicit context: (source, context) -> unit
        # Stack of dicts for sibling tag counts at each nesting level (for docpath)
        self._sibling_counts = [{}]
        # Stack of (tag, index) tuples for current docpath
        self._docpath_stack = []
        # Track translated language value when <html lang=""> is translated, used to sync og:locale
        self._translated_lang = None

        # parse
        if inputfile is not None:
            htmlsrc = inputfile.read()
            inputfile.close()
            self.parse(htmlsrc)

    @staticmethod
    def _simple_callback(string):
        return string

    def translate_value(self, string: str, **kwargs) -> str:
        """Translate a value, passing context to callbacks that support it."""
        if getattr(self.callback, "context_aware", False):
            return self.callback(string, **kwargs)
        return self.callback(string)

    def guess_encoding(self, htmlsrc):
        """
        Returns the encoding of the html text.

        We look for 'charset=' within a meta tag to do this.
        """
        declarations = []
        for meta_match in self.META_RE.finditer(htmlsrc):
            for attribute_match in self.META_ATTRIBUTE_RE.finditer(meta_match.group()):
                name = attribute_match.group("name").lower()
                value = next(
                    group for group in attribute_match.groups()[1:] if group is not None
                )
                if name == b"charset":
                    declarations.append(value.strip())
                elif name == b"content":
                    encoding_match = self.ENCODING_RE.search(value)
                    if encoding_match:
                        declarations.append(encoding_match.group(1))
        if declarations:
            self.encoding = declarations[-1].decode("ascii")
        return self.encoding

    def do_encoding(self, htmlsrc):
        """Return the html text properly encoded based on a charset."""
        self.guess_encoding(htmlsrc)
        return htmlsrc.decode(self.encoding)

    def parse(self, htmlsrc) -> None:  # ty:ignore[lost-keyword-for-regular-parameter]
        # Reset translation state for new parse
        self._translated_lang = None
        htmlsrc = self.do_encoding(htmlsrc)
        self.feed(htmlsrc)

    def parse_pi(self, i: int) -> int:
        # Allow embedded '>' in processing instructions, including PHP code.
        end = self.rawdata.find("?>", i + 2)
        if end == -1:
            return -1
        self.handle_pi(self.rawdata[i + 2 : end])
        return end + 2

    def is_extraction_ignored(self):
        """Check if we're currently in an ignored section."""
        return self.ignore_depth > 0 or self.comment_ignore

    def suspend_translation_unit_for_ignored_content(self) -> None:
        """Finish queued text before entering an ignored section."""
        if not self.is_extraction_ignored() and self.tu_location:
            self.end_translation_unit()

    def resume_translation_unit_after_ignored_content(self) -> None:
        """Resume an enclosing translation unit after an ignored section."""
        if self.is_extraction_ignored() or self.tu_location is not None:
            return
        active_element = self.get_active_translation_unit_element()
        if (
            active_element is not None
            and self.prepare_resumed_translation_unit_elements()
        ):
            self.begin_translation_unit(
                self.get_active_translation_unit_metadata(active_element)
            )

    def get_active_translation_unit_element(self) -> int | None:
        """Return the open element that owns the current translation unit."""
        active_element = None
        for index, tag in enumerate(self.tag_path):
            if tag not in self.TRANSLATABLE_ELEMENTS:
                continue
            if tag in self.INLINE_TRANSLATABLE_ELEMENTS and active_element is not None:
                continue
            active_element = index
        return active_element

    def prepare_resumed_translation_unit_elements(self) -> bool:
        """Mark open element boundaries needed by a resumed translation unit."""
        started_elements = [
            index
            for index, started in enumerate(self._translation_unit_element_stack)
            if started
        ]
        if started_elements:
            first_resumed_element = started_elements[-1]
        else:
            first_resumed_element = next(
                (
                    index
                    for index, tag in enumerate(self.tag_path)
                    if tag in self.TRANSLATABLE_ELEMENTS
                ),
                None,
            )
        if first_resumed_element is None:
            return False

        for index in range(
            first_resumed_element, len(self._translation_unit_element_stack)
        ):
            self._translation_unit_element_stack[index] = True
        return True

    def get_active_translation_unit_metadata(
        self, active_element: int | None = None
    ) -> dict:
        """Collect metadata inherited from currently open elements."""
        if active_element is None:
            active_element = self.get_active_translation_unit_element()
        active_markup = (
            self._element_markup_stack[active_element:]
            if active_element is not None
            else []
        )
        return {
            "translate_context": next(
                (
                    markup["translate_context"]
                    for markup in active_markup
                    if "translate_context" in markup
                ),
                None,
            ),
            "context_hint": next(
                (
                    markup["context_hint"]
                    for markup in active_markup
                    if "context_hint" in markup
                ),
                None,
            ),
            "translate_comments": [
                markup["translate_comment"]
                for markup in active_markup
                if "translate_comment" in markup
            ],
            "preformatted": "pre" in self.tag_path,
        }

    def _charge_metadata(self, characters: int) -> None:
        if self._remaining_metadata_bytes is not None:
            # Strings can use up to four bytes per character in memory.
            self._remaining_metadata_bytes -= 4 * characters
            if self._remaining_metadata_bytes < 0:
                raise HTMLLimitError("HTML translation metadata exceeds the byte limit")

    def _id_context(self, value: str, line: int, column: int) -> tuple[str, str]:
        filename = str(self.filename)
        if value in self._id_seen:
            position = f":{line}-{column}"
            label_length = len(value) + len(position)
            self._charge_metadata(2 * label_length + len(filename) + 1)
            label = f"{value}{position}"
            return label, f"{filename}+{label}"
        self._charge_metadata(len(filename) + 1 + len(value))
        self._id_seen.add(value)
        return value, f"{filename}:{value}"

    def _ancestor_context(self) -> str:
        line, column = self.getpos()
        ancestor_line, ancestor_column = (
            self._id_pos_stack[-1] if self._id_pos_stack else (1, 1)
        )
        position = f":{line - ancestor_line}-{column + 1 - ancestor_column}"
        depth = self._id_depth_stack[-1] if self._id_depth_stack else -1
        tags = self.tag_path[depth + 1 :]
        label = (
            self._ancestor_id_label_stack[-1]
            if self._ancestor_id_label_stack
            else self.ancestor_id_stack[-1]
        )
        path_length = len(label) + sum(len(tag) + 1 for tag in tags)
        filename = str(self.filename)
        self._charge_metadata(len(filename) + 1 + path_length + len(position))
        if tags:
            self._charge_metadata(path_length)
            label = ".".join([label, *tags])
        return f"{filename}+{label}{position}"

    def _build_docpath(self, attrname: str = "") -> str:
        """Build the current document path from the docpath stack."""
        self._charge_metadata(
            sum(len(tag) + len(str(index)) + 3 for tag, index in self._docpath_stack)
            + (len(attrname) + 2 if attrname else 0)
        )
        path = "/".join(f"{tag}[{index}]" for tag, index in self._docpath_stack)
        return f"{path}[{attrname}]" if attrname else path

    def _build_location(self, attrname: str = "") -> str:
        filename = str(self.filename)
        line, column = self.getpos()
        position = f":{line}-{column + 1}"
        self._charge_metadata(
            len(filename)
            + sum(len(tag) + 1 for tag in self.tag_path)
            + len(position)
            + (len(attrname) + 2 if attrname else 0)
        )
        path = ".".join(self.tag_path)
        suffix = f"[{attrname}]" if attrname else ""
        return f"{filename}+{path}{suffix}{position}"

    def begin_translation_unit(self, inherited_metadata=None) -> None:
        # at the start of a translation unit:
        # this interrupts any translation unit in progress, so process the queue
        # and prepare for the new.
        self.emit_translation_unit()
        self.tu_content = []
        self.tu_location = self._build_location()
        self.tu_docpath = self._build_docpath()
        self.tu_inherited_metadata = inherited_metadata or {}

    def end_translation_unit(self) -> None:
        # at the end of a translation unit:
        # process the queue and reset state.
        self.emit_translation_unit()
        self.tu_content = []
        self.tu_location = None
        self.tu_docpath = None
        self.tu_inherited_metadata = {}

    def append_markup(self, markup) -> None:
        # if within a translation unit: add to the queue to be processed later.
        # otherwise handle immediately.
        # However, if we're in an ignored section, output directly to filesrc
        # to avoid including ignored content in parent translation units
        if self.is_extraction_ignored():
            self.filesrc += markup["html_content"]
        elif self.tu_location:
            self.tu_content.append(markup)
        else:
            self.emit_attribute_translation_units(markup)
            self.filesrc += markup["html_content"]

    def emit_translation_unit(self) -> None:
        # If we're in an ignored section, just output the raw content
        if self.is_extraction_ignored():
            for markup in self.tu_content:
                self.filesrc += markup["html_content"]
            return

        # scan through the queue:
        # - find the first and last translatable markup elements: the captured
        #   interval [start, end)
        # - match start and end tags
        start = 0
        end = 0
        tagstack = []
        tagmap = {}
        tag = None
        do_normalize = not self.tu_inherited_metadata.get("preformatted", False)
        for pos, content in enumerate(self.tu_content):
            if content["type"] != "endtag" and tag in self.EMPTY_HTML_ELEMENTS:
                match = tagstack.pop()
                tag = None

            if self.has_translatable_content(content):
                if end == 0:
                    start = pos
                end = pos + 1
            elif content["type"] == "starttag":
                tagstack.append(pos)
                tag = content["tag"]
                if tag == "pre":
                    do_normalize = False
            elif content["type"] == "endtag":
                if tagstack:
                    match = tagstack.pop()
                    tagmap[match] = pos
                    tagmap[pos] = match
                tag = None

        # if no translatable content found: process all the content in the queue
        # as if the translation unit didn't exist.
        if end == 0:
            for markup in self.tu_content:
                self.emit_attribute_translation_units(markup)
                self.filesrc += markup["html_content"]
            return

        # scan the start and end tags captured between translatable content;
        # extend the captured interval to include the matching tags
        for pos in range(start + 1, end - 1):
            if self.tu_content[pos]["type"] in {"starttag", "endtag"} and pos in tagmap:
                match = tagmap[pos]
                start = min(start, match)
                end = max(end, match + 1)

        # emit leading uncaptured markup elements
        for markup in self.tu_content[0:start]:
            if markup["type"] != "comment":
                self.emit_attribute_translation_units(markup)
                self.filesrc += markup["html_content"]

        # emit captured markup elements
        if start < end:
            html_content = []
            for markup in self.tu_content[start:end]:
                if markup["type"] != "comment":
                    if "untranslated_html" in markup:
                        html_content.append(markup["untranslated_html"])
                    else:
                        html_content.append(markup["html_content"])
            html_content = "".join(html_content)
            if do_normalize:
                normalized_content = self.WHITESPACE_RE.sub(" ", html_content.strip())
            else:
                normalized_content = html_content.strip()
            assert normalized_content  # shouldn't be here otherwise

            # Determine context from data-translate-context (outermost wins)
            # tu_content starts at the unit's opening tag, so the first
            # translate_context encountered is the correct one.
            explicit_context = self.tu_inherited_metadata.get(
                "translate_context"
            ) or next(
                (
                    m["translate_context"]
                    for m in self.tu_content
                    if "translate_context" in m
                ),
                None,
            )

            # If an explicit context is present, reuse an existing unit with the
            # same source+context instead of creating a duplicate unit.
            unit = None
            if explicit_context:
                unit = self._units_by_src_ctx.get(
                    (normalized_content, explicit_context)
                )
            unit_reused = unit is not None
            if unit is None:
                unit = self.addsourceunit(normalized_content)
                if explicit_context:
                    unit.setcontext(explicit_context)
                    # Register for faster lookups
                    self._units_by_src_ctx[normalized_content, explicit_context] = unit

            unit.addlocation(self.tu_location)
            if self.tu_docpath:
                unit.setdocpath(self.tu_docpath)

            # If no explicit context, capture a context hint (from id/ancestor) for potential disambiguation
            context_hint = None
            if not explicit_context:
                context_hint = self.tu_inherited_metadata.get("context_hint") or next(
                    (m["context_hint"] for m in self.tu_content if "context_hint" in m),
                    None,
                )
                # Register the unit for potential disambiguation using context hints
                self._register_unit_for_disambiguation(
                    unit, normalized_content, context_hint
                )

            # Extract comment text from HTML comment elements within the translation unit
            comments = [
                markup["note"]
                for markup in self.tu_content
                if markup["type"] == "comment"
            ]

            # Extract translator comments from data-translate-comment attributes on any tags within the translation unit
            inherited_translate_comments = self.tu_inherited_metadata.get(
                "translate_comments", []
            )
            previous_notes = unit.getnotes(origin="source code") if unit_reused else ""
            if unit_reused and inherited_translate_comments:
                self._charge_metadata(len(previous_notes))
                existing_comments = set(previous_notes.splitlines())
                inherited_translate_comments = [
                    comment
                    for comment in inherited_translate_comments
                    if comment not in existing_comments
                ]
            translate_comments = [
                *inherited_translate_comments,
                *(
                    markup["translate_comment"]
                    for markup in self.tu_content
                    if "translate_comment" in markup
                ),
            ]

            # Combine and add all comments to the unit
            all_comments = comments + translate_comments
            if all_comments:
                self._charge_metadata(
                    sum(len(comment) + 1 for comment in all_comments)
                    + len(previous_notes)
                )
                unit.addnote("\n".join(all_comments), origin="source code")

            html_content = (
                self.get_leading_whitespace(html_content)
                + self.translate_value(
                    normalized_content,
                    context=explicit_context or context_hint,
                    location=self.tu_location,
                    docpath=self.tu_docpath,
                )
                + self.get_trailing_whitespace(html_content)
            )
            self.filesrc += html_content

        # emit trailing uncaptured markup elements
        for markup in self.tu_content[end : len(self.tu_content)]:
            if markup["type"] != "comment":
                self.emit_attribute_translation_units(markup)
                self.filesrc += markup["html_content"]

    @staticmethod
    def has_translatable_content(markup):
        # processing instructions count as translatable content, because PHP
        return markup["type"] in {"data", "pi"} and markup["html_content"].strip()

    def extract_translatable_attributes(self, tag, attrs):
        # Don't extract attributes if we're in an ignored section
        if self.is_extraction_ignored():
            return []

        result = []
        for attrname, attrvalue in attrs:
            source = self.attribute_source(tag, attrname, attrvalue, attrs)
            if source:
                result.append(
                    {
                        "html_content": source,
                        "attrname": attrname,
                        "location": self.get_attribute_location(attrname),
                        "docpath": self.get_attribute_docpath(attrname),
                    }
                )
        return result

    @staticmethod
    def metadata_name(attrs):
        attributes = dict(attrs)
        return (attributes.get("name") or attributes.get("property") or "").lower()

    @staticmethod
    def extra_translatable_attributes(attrs) -> set[str]:
        """Return lowercase attribute names listed in data-translate-attribute."""
        raw = dict(attrs).get("data-translate-attribute")
        if not raw:
            return set()
        names = {part.lower() for part in raw.replace(",", " ").split()}
        names.discard("data-translate-attribute")
        return names

    def attribute_source(self, tag, attrname, attrvalue, attrs):
        """Return the normalized source used for both extraction and lookup."""
        if not attrvalue:
            return ""
        if attrname.lower() not in self.extra_translatable_attributes(attrs):
            if tag == "meta" and attrname == "content":
                name = self.metadata_name(attrs)
                if name not in self.TRANSLATABLE_METADATA and not (
                    name == "application-name" and dict(attrs).get("name")
                ):
                    return ""
            elif (
                attrname not in self.TRANSLATABLE_ATTRIBUTES
                and tag not in self.TRANSLATABLE_ATTRIBUTE_TAGS.get(attrname, ())
            ):
                return ""
        return self.WHITESPACE_RE.sub(" ", attrvalue).strip()

    def get_attribute_location(self, attrname: str) -> str:
        return self._build_location(attrname)

    def get_attribute_docpath(self, attrname: str) -> str:
        return self._build_docpath(attrname)

    def emit_attribute_translation_units(self, markup) -> None:
        if "attribute_tus" in markup:
            for tu in markup["attribute_tus"]:
                # Attribute context: prefer explicit translate_context; otherwise use context_hint only if needed
                attr_suffix = f"[{tu.get('attrname')}]" if tu.get("attrname") else ""
                explicit = markup.get("translate_context")
                if explicit:
                    self._charge_metadata(len(explicit) + len(attr_suffix))
                full_explicit = f"{explicit}{attr_suffix}" if explicit else None

                # If explicit context exists, reuse an existing unit (source+context)
                unit = None
                if full_explicit:
                    unit = self._units_by_src_ctx.get(
                        (tu["html_content"], full_explicit)
                    )
                if unit is None:
                    unit = self.addsourceunit(tu["html_content"])
                    if full_explicit:
                        unit.setcontext(full_explicit)
                        # Register for faster lookups
                        self._units_by_src_ctx[tu["html_content"], full_explicit] = unit
                unit.addlocation(tu["location"])
                if tu.get("docpath"):
                    unit.setdocpath(tu["docpath"])

                if not full_explicit:
                    hint_base = markup.get("context_hint")
                    if hint_base:
                        self._charge_metadata(len(hint_base) + len(attr_suffix))
                    hint = f"{hint_base}{attr_suffix}" if hint_base else None
                    self._register_unit_for_disambiguation(
                        unit, tu["html_content"], hint
                    )

    def translate_attributes(self, tag, attrs):
        if not attrs:
            return []
        if self.is_extraction_ignored():
            return attrs
        result = []
        translated_lang = None

        # First pass: check if lang is being translated on html tag
        if tag == "html":
            attrs_dict = dict(attrs)
            if attrs_dict.get("lang"):
                normalized_value = self.WHITESPACE_RE.sub(
                    " ", attrs_dict["lang"]
                ).strip()
                translated_value = self.translate_value(
                    normalized_value,
                    location=self.get_attribute_location("lang"),
                    docpath=self.get_attribute_docpath("lang"),
                )
                if translated_value != normalized_value:
                    translated_lang = translated_value
                    # Store translated language for og:locale synchronization
                    self._translated_lang = translated_value

        for attrname, attrvalue in attrs:
            # When translating the lang attribute on the <html> tag, we intentionally discard
            # any existing dir attribute and set it based on the translated language below.
            # This ensures dir reflects the text directionality of the target language.
            if tag == "html" and attrname == "dir" and translated_lang:
                continue
            if (
                tag == "meta"
                and attrname == "content"
                and attrvalue
                and self._translated_lang
                and self.metadata_name(attrs) == "og:locale"
            ):
                result.append(
                    (attrname, self.escape_attribute_value(self._translated_lang))
                )
                continue
            source = self.attribute_source(tag, attrname, attrvalue, attrs)
            if source:
                translation = self.translate_value(
                    source,
                    location=self.get_attribute_location(attrname),
                    docpath=self.get_attribute_docpath(attrname),
                )
                if translation != source:
                    result.append((attrname, self.escape_attribute_value(translation)))
                    continue
            result.append((attrname, attrvalue))

        # Set dir attribute on html tag when lang is being translated
        if tag == "html" and translated_lang:
            result.append(("dir", "rtl" if is_rtl(translated_lang) else "ltr"))

        return result

    @staticmethod
    def escape_attribute_value(value: str) -> str:
        """Escape text for double-quoted HTML attributes, preserving entities."""
        return (
            htmlfile.ATTRIBUTE_BARE_AMPERSAND_RE.sub("&amp;", value)
            .replace('"', "&quot;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

    @staticmethod
    def create_start_tag(tag, attrs=None, startend=False) -> str:
        attr_strings = []
        attrs = attrs or []
        for attrname, attrvalue in attrs:
            if attrvalue is None:
                attr_strings.append(f" {attrname}")
            else:
                # The parser decodes &quot; and accepts quotes inside of '...'
                attrvalue = attrvalue.replace('"', "&quot;")
                attr_strings.append(f' {attrname}="{attrvalue}"')
        return f"<{tag}{''.join(attr_strings)}{' /' if startend else ''}>"

    def _pop_docpath_level(self) -> None:
        """Pop the current docpath level (sibling counts and path entry)."""
        if self._docpath_stack:
            self._docpath_stack.pop()
        if len(self._sibling_counts) > 1:
            self._sibling_counts.pop()

    def _start_element(self, tag: str) -> None:
        self.auto_close_empty_element()
        if (
            self._max_nesting_depth is not None
            and len(self.tag_path) >= self._max_nesting_depth
        ):
            raise HTMLLimitError(
                f"HTML nesting exceeds {self._max_nesting_depth} open elements"
            )
        self.tag_path.append(tag)
        counts = self._sibling_counts[-1]
        counts[tag] = counts.get(tag, 0) + 1
        self._docpath_stack.append((tag, counts[tag]))
        self._sibling_counts.append({})

    def auto_close_empty_element(self) -> None:
        if self.tag_path and self.tag_path[-1] in self.EMPTY_HTML_ELEMENTS:
            self.tag_path.pop()
            self._translation_unit_element_stack.pop()
            self._element_markup_stack.pop()
            self._pop_docpath_level()

    def starts_translation_unit(self, tag: str) -> bool:
        """Return whether this element should start a translation unit."""
        return tag in self.TRANSLATABLE_ELEMENTS and (
            tag not in self.INLINE_TRANSLATABLE_ELEMENTS or self.tu_location is None
        )

    def get_leading_whitespace(self, text: str):
        match = self.LEADING_WHITESPACE_RE.search(text)
        return match.group(1) if match else ""

    def get_trailing_whitespace(self, text: str):
        match = self.TRAILING_WHITESPACE_RE.search(text)
        return match.group(1) if match else ""

    # From here on below, follows the methods of the HTMLParser

    def handle_starttag(self, tag, attrs) -> None:
        self._start_element(tag)

        # Check for data-translate-ignore attribute
        attrs_dict = dict(attrs)
        has_ignore_attr = "data-translate-ignore" in attrs_dict

        if has_ignore_attr:
            self.suspend_translation_unit_for_ignored_content()
            self.ignore_depth += 1
            self.ignore_tag_stack.append(tag)

        # Only begin translation unit if not in ignored section
        starts_translation_unit = (
            not self.is_extraction_ignored() and self.starts_translation_unit(tag)
        )
        self._translation_unit_element_stack.append(starts_translation_unit)
        if starts_translation_unit:
            self.begin_translation_unit()

        translated_attrs = self.translate_attributes(tag, attrs)
        markup = {
            "type": "starttag",
            "tag": tag,
            "html_content": self.create_start_tag(tag, translated_attrs),
            "untranslated_html": self.create_start_tag(tag, attrs),
            "attribute_tus": self.extract_translatable_attributes(tag, attrs),
        }

        # Extract data-translate-comment attribute
        if attrs_dict.get("data-translate-comment") is not None:
            markup["translate_comment"] = attrs_dict["data-translate-comment"]

        # Extract data-translate-context attribute
        if "data-translate-context" in attrs_dict:
            context_raw = attrs_dict.get("data-translate-context") or ""
            self._charge_metadata(len(context_raw))
            context_value = self.WHITESPACE_RE.sub(" ", context_raw).strip()
            if context_value:
                markup["translate_context"] = context_value
            # Even with explicit context, record that no id was pushed
            self._id_pushed_stack.append(False)
        elif "id" in attrs_dict:
            # Fallback: use element id as context if present, prefixed with filename
            id_raw = attrs_dict.get("id") or ""
            self._charge_metadata(len(id_raw))
            id_value = self.WHITESPACE_RE.sub(" ", id_raw).strip()
            if id_value:
                id_line, id_col = self.getpos()[0], self.getpos()[1] + 1
                id_label, markup["context_hint"] = self._id_context(
                    id_value, id_line, id_col
                )
                self.ancestor_id_stack.append(id_value)
                self._ancestor_id_label_stack.append(id_label)
                self._id_pushed_stack.append(True)
                self._id_depth_stack.append(len(self.tag_path) - 1)
                self._id_pos_stack.append((id_line, id_col))
        else:
            # No explicit context and no own id; if within ancestor with id, use path
            if self.ancestor_id_stack:
                markup["context_hint"] = self._ancestor_context()
            self._id_pushed_stack.append(False)

        self.append_markup(markup)
        self._element_markup_stack.append(markup)

    def handle_endtag(self, tag) -> None:
        try:
            popped = self.tag_path.pop()
            started_translation_unit = self._translation_unit_element_stack.pop()
            self._element_markup_stack.pop()
        except IndexError:
            raise ParseError(
                f"Mismatched tags: no more tags: line {self.getpos()[0]}"
            ) from None
        if popped != tag and popped in self.EMPTY_HTML_ELEMENTS:
            popped = self.tag_path.pop()
            started_translation_unit = self._translation_unit_element_stack.pop()
            self._element_markup_stack.pop()
            self._pop_docpath_level()
        if popped != tag:
            raise ParseError(
                "Mismatched closing tag: "
                f"expected '{popped}' got '{tag}' at line {self.getpos()[0]}"
            )

        self._pop_docpath_level()

        self.append_markup({"type": "endtag", "html_content": f"</{tag}>"})

        # Check if this closing tag corresponds to an ignored tag
        # We match from the end of the stack because tags are properly nested
        resume_after_ignored_content = False
        if self.ignore_tag_stack and self.ignore_tag_stack[-1] == tag:
            self.ignore_tag_stack.pop()
            self.ignore_depth -= 1
            resume_after_ignored_content = not self.is_extraction_ignored()

        if started_translation_unit and self.tu_location is not None:
            self.end_translation_unit()
            if not self.is_extraction_ignored() and any(
                self._translation_unit_element_stack
            ):
                self.begin_translation_unit(self.get_active_translation_unit_metadata())

        # Pop ancestor id if closing the element that defined it
        if self._id_pushed_stack:
            pushed = self._id_pushed_stack.pop()
            if pushed and self.ancestor_id_stack:
                self.ancestor_id_stack.pop()
                if self._id_depth_stack:
                    self._id_depth_stack.pop()
                if self._id_pos_stack:
                    self._id_pos_stack.pop()
                if self._ancestor_id_label_stack:
                    self._ancestor_id_label_stack.pop()

        if resume_after_ignored_content:
            self.resume_translation_unit_after_ignored_content()

    def handle_startendtag(self, tag, attrs) -> None:
        self._start_element(tag)

        # Check for data-translate-ignore attribute
        attrs_dict = dict(attrs)
        has_ignore_attr = "data-translate-ignore" in attrs_dict

        # For self-closing tags with ignore attribute, temporarily set ignore state
        if has_ignore_attr:
            self.suspend_translation_unit_for_ignored_content()
            self.ignore_depth += 1

        starts_translation_unit = (
            not self.is_extraction_ignored() and self.starts_translation_unit(tag)
        )
        if starts_translation_unit:
            self.begin_translation_unit()

        translated_attrs = self.translate_attributes(tag, attrs)
        markup = {
            "type": "startendtag",
            "html_content": self.create_start_tag(tag, translated_attrs, startend=True),
            "untranslated_html": self.create_start_tag(tag, attrs, startend=True),
            "attribute_tus": self.extract_translatable_attributes(tag, attrs),
        }

        # Extract data-translate-comment attribute
        if attrs_dict.get("data-translate-comment") is not None:
            markup["translate_comment"] = attrs_dict["data-translate-comment"]

        # Extract data-translate-context attribute
        if "data-translate-context" in attrs_dict:
            context_raw = attrs_dict.get("data-translate-context") or ""
            self._charge_metadata(len(context_raw))
            context_value = self.WHITESPACE_RE.sub(" ", context_raw).strip()
            if context_value:
                markup["translate_context"] = context_value
                self._id_pushed_stack.append(False)
        elif "id" in attrs_dict:
            id_raw = attrs_dict.get("id") or ""
            self._charge_metadata(len(id_raw))
            id_value = self.WHITESPACE_RE.sub(" ", id_raw).strip()
            if id_value:
                id_line, id_col = self.getpos()[0], self.getpos()[1] + 1
                id_label, markup["context_hint"] = self._id_context(
                    id_value, id_line, id_col
                )
                # temporary ancestor; will be popped below
                self.ancestor_id_stack.append(id_value)
                self._ancestor_id_label_stack.append(id_label)
                self._id_pushed_stack.append(True)
                self._id_depth_stack.append(len(self.tag_path) - 1)
                self._id_pos_stack.append((id_line, id_col))
        else:
            # No explicit context and no own id; if within ancestor with id, use path as hint
            if self.ancestor_id_stack:
                markup["context_hint"] = self._ancestor_context()
            self._id_pushed_stack.append(False)

        self.append_markup(markup)

        resume_parent_translation_unit = False
        if starts_translation_unit:
            self.end_translation_unit()
            resume_parent_translation_unit = any(self._translation_unit_element_stack)

        # Restore ignore state if we set it
        if has_ignore_attr:
            self.ignore_depth -= 1

        self.tag_path.pop()
        self._pop_docpath_level()
        # For startend, if we pushed an id, pop it now
        if self._id_pushed_stack:
            pushed = self._id_pushed_stack.pop()
            if pushed and self.ancestor_id_stack:
                self.ancestor_id_stack.pop()
                if self._id_depth_stack:
                    self._id_depth_stack.pop()
                if self._id_pos_stack:
                    self._id_pos_stack.pop()
                if self._ancestor_id_label_stack:
                    self._ancestor_id_label_stack.pop()

        if has_ignore_attr:
            self.resume_translation_unit_after_ignored_content()
        elif resume_parent_translation_unit:
            self.begin_translation_unit(self.get_active_translation_unit_metadata())

    def _register_unit_for_disambiguation(self, unit, source, context_hint) -> None:
        bucket = self._units_by_source.setdefault(source, [])
        bucket.append((unit, context_hint))
        if len(bucket) == 2:
            for u, hint in bucket:
                if hint and not u.getcontext():
                    u.setcontext(hint)
        elif len(bucket) > 2 and context_hint and not unit.getcontext():
            unit.setcontext(context_hint)

    def handle_data(self, data) -> None:
        self.auto_close_empty_element()
        self.append_markup({"type": "data", "html_content": data})

    def handle_charref(self, name) -> None:
        """Handle entries in the form &#NNNN; e.g. &#8417;."""
        if name.lower().startswith("x"):
            self.handle_data(chr(int(name[1:], 16)))
        else:
            self.handle_data(chr(int(name)))

    def handle_entityref(self, name) -> None:
        """Handle named entities of the form &aaaa; e.g. &rsquo;."""
        converted = html5.get(f"{name};")
        if name in {"gt", "lt", "amp"} or not converted:
            self.handle_data(f"&{name};")
        else:
            self.handle_data(converted)

    def handle_comment(self, data) -> None:
        self.auto_close_empty_element()

        # Check for translate:off and translate:on directives
        stripped_data = data.strip()
        if stripped_data == "translate:off":
            self.suspend_translation_unit_for_ignored_content()
            self.comment_ignore = True
            self.append_markup(
                {"type": "comment", "html_content": f"<!--{data}-->", "note": data}
            )
        elif stripped_data == "translate:on":
            was_ignored = self.comment_ignore
            self.append_markup(
                {"type": "comment", "html_content": f"<!--{data}-->", "note": data}
            )
            self.comment_ignore = False
            if was_ignored:
                self.resume_translation_unit_after_ignored_content()
        else:
            self.append_markup(
                {"type": "comment", "html_content": f"<!--{data}-->", "note": data}
            )

    def handle_decl(self, decl) -> None:
        self.auto_close_empty_element()
        self.append_markup({"type": "decl", "html_content": f"<!{decl}>"})

    def handle_pi(self, data) -> None:
        self.auto_close_empty_element()
        self.append_markup({"type": "pi", "html_content": f"<?{data}?>"})

    def unknown_decl(self, data) -> None:
        self.auto_close_empty_element()
        self.append_markup({"type": "cdecl", "html_content": f"<![{data}]>"})


class POHTMLParser(htmlfile):
    pass
