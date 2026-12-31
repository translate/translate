#
# Copyright 2008-2009 Zuza Software Foundation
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
Tests for Qt Linguist storage class.

Reference implementation & tests:
https://code.qt.io/cgit/qt/qttools.git/tree/tests/auto/linguist/lconvert/data
"""

import pytest

from translate.storage import ts2 as ts
from translate.storage.placeables import parse, xliff

from . import test_base

TS_NUMERUS = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1">
<context>
    <name>Dialog2</name>
    <message numerus="yes">
        <location filename="../tools/qtconfig/mainwindow.cpp" line="+202"/>
        <location filename="../somewhere-else.cpp" line="+2"/>
        <source>%n files</source>
        <translation type="unfinished">
            <numerusform></numerusform>
        </translation>
    </message>
    <message id="this_is_some_id" numerus="yes">
        <source>%n cars</source>
        <translation type="unfinished">
            <numerusform></numerusform>
        </translation>
    </message>
    <message>
        <source>Age: %1</source>
        <translation type="unfinished"></translation>
    </message>
    <message id="this_is_another_id">
        <source>func3</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <source>&quot;Qt Linguist&apos;s&quot; format ain&apos;t that easy.
The other line&apos;s&#xa0;translation may have quotes, too (&quot;&apos;&quot;,
&apos;&quot;&apos;)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <source>Line 1

Line 3</source>
        <translation type="unfinished"></translation>
    </message>
</context>
</TS>
"""

TS_CONTEXT_QT4 = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.0" language="cs">
<defaultcodec>UTF-8</defaultcodec>
<context>
    <name></name>
    <message>
        <source>Hello, world!</source>
        <translation>Ahoj svete!</translation>
    </message>
</context>
<context>
    <name>Second</name>
    <message>
        <source>Obsolete</source>
        <translation type="obsolete">Thanks</translation>
    </message>
</context>
</TS>
"""

TS_CONTEXT_QT5 = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="cs" sourcelanguage="en">
<context>
    <name></name>
    <message>
        <source>Hello, world!</source>
        <translation>Ahoj svete!</translation>
    </message>
</context>
<context>
    <name>Second</name>
    <message>
        <source>Obsolete</source>
        <translation type="vanished">Thanks</translation>
    </message>
    <message>
        <source>Vanished</source>
        <translation type="vanished">Thanks a lot</translation>
    </message>
</context>
</TS>
"""

xliffparsers = []
for attrname in dir(xliff):
    attr = getattr(xliff, attrname)
    if (
        type(attr) is type
        and attrname not in ("XLIFFPlaceable")
        and hasattr(attr, "parse")
        and attr.parse is not None
    ):
        xliffparsers.append(attr.parse)


def rich_parse(s):
    return parse(s, xliffparsers)


class TestTSUnit(test_base.TestTranslationUnit):
    UnitClass = ts.tsunit


class TestTSfile(test_base.TestTranslationStore):
    StoreClass = ts.tsfile

    @pytest.mark.parametrize("version", ["2.0", "2.1"])
    def test_accepts_modern_version(self, version: str) -> None:
        ts.tsfile.parsestring(f'<TS version="{version}"></TS>')

    @pytest.mark.parametrize("version", ["1.0", "1.1", "3.0", "invalid"])
    def test_rejects_incompatible_version(self, version: str) -> None:
        with pytest.raises(
            ValueError,
            match=rf"TS version '{version}'.*TS 2\.x format",
        ):
            ts.tsfile.parsestring(f'<TS version="{version}"></TS>')

    def test_basic(self) -> None:
        tsfile = ts.tsfile()
        assert tsfile.units == []
        tsfile.addsourceunit("Bla")
        assert len(tsfile.units) == 1
        newfile = ts.tsfile.parsestring(bytes(tsfile))
        print(bytes(tsfile))
        assert len(newfile.units) == 1
        assert newfile.units[0].source == "Bla"
        assert newfile.findunit("Bla").source == "Bla"
        assert newfile.findunit("dit") is None

    def test_source(self) -> None:
        tsfile = ts.tsfile()
        tsunit = tsfile.addsourceunit("Concept")
        tsunit.source = "Term"
        newfile = ts.tsfile.parsestring(bytes(tsfile))
        print(bytes(tsfile))
        assert newfile.findunit("Concept") is None
        assert newfile.findunit("Term") is not None

    def test_target(self) -> None:
        tsfile = ts.tsfile()
        tsunit = tsfile.addsourceunit("Concept")
        tsunit.target = "Konsep"
        newfile = ts.tsfile.parsestring(bytes(tsfile))
        print(bytes(tsfile))
        assert newfile.findunit("Concept").target == "Konsep"

    @pytest.mark.parametrize("namespace", ["", ' xmlns="urn:catalog"'])
    def test_inline_bytes(self, namespace: str) -> None:
        store = ts.tsfile.parsestring(
            f'<TS version="2.1"{namespace}><context><name>Print</name><message>'
            '<source>Page<byte value="32"/>break</source>'
            '<translation> <byte value="xc"/> </translation>'
            "</message></context></TS>"
        )
        unit = store.units[0]
        assert unit.source == "Page break"
        assert unit.target == " \f "
        original = bytes(store)
        assert ts.tsfile.parsestring(original).units[0].target == " \f "
        assert store.findunit("Page break") is unit

        unit.source = "Page break"
        assert bytes(store) == original

        # Removing the encoded space must replace the old inline element.
        unit.source = "Pagebreak"
        unit.target = "\f Next \f"
        assert unit.target == "\f Next \f"
        result = ts.tsfile.parsestring(bytes(store)).units[0]
        assert result.source == "Pagebreak"
        assert result.target == "\f Next \f"

    def test_byte_in_plural_forms(self) -> None:
        store = ts.tsfile.parsestring(
            '<TS version="2.1"><context><name>Print</name><message numerus="yes">'
            '<source>%n<byte value="x20"/>pages</source><translation>'
            '<numerusform>One<byte value="12"/>page</numerusform>'
            '<numerusform>Many<byte value="x20"/>pages</numerusform>'
            "</translation></message></context></TS>"
        )
        unit = store.units[0]
        assert unit.source == ["%n pages"]
        assert unit.target == ["One\fpage", "Many pages"]
        assert ts.tsfile.parsestring(bytes(store)).units[0].target == unit.target
        unit.source = "%n\fpages"
        unit.target = ["\f", "%n\f \fpages"]
        result = ts.tsfile.parsestring(bytes(store)).units[0]
        assert result.source == ["%n\fpages"]
        assert result.target == ["\f", "%n\f \fpages"]

    @pytest.mark.parametrize(
        ("first_forms", "second_forms"),
        [
            (("one", 'a<byte value="xc"/>b'), ("one", "ab")),
            (('a<byte value="xc"/>', "b"), ("a", '<byte value="xc"/>b')),
        ],
    )
    def test_remove_plural_unit_with_inline_byte(
        self, first_forms, second_forms
    ) -> None:
        def message(forms) -> str:
            return (
                '<message numerus="yes"><source>%n items</source><translation>'
                f"<numerusform>{forms[0]}</numerusform><numerusform>{forms[1]}</numerusform>"
                "</translation></message>"
            )

        store = ts.tsfile.parsestring(
            '<TS version="2.1"><context><name>Print</name>'
            + message(first_forms)
            + message(second_forms)
            + "</context></TS>"
        )
        first = store.units[0]
        second = store.units[1]
        assert first != second
        store.removeunit(second)
        assert store.units[0] is first
        assert ts.tsfile.parsestring(bytes(store)).units[0].target == first.target

    @pytest.mark.parametrize(
        ("encoded", "character"),
        [
            ("xfffe", "\ufffe"),
            ("65535", "\uffff"),
            ("xd800", "\ud800"),
            ("xdfff", "\udfff"),
            ("x10000", "\x00"),
        ],
    )
    def test_edit_xml_forbidden_byte(self, encoded: str, character: str) -> None:
        store = ts.tsfile.parsestring(
            '<TS version="2.1"><context><name>Print</name><message><source>Note</source>'
            f'<translation>A<byte value="{encoded}"/>B</translation>'
            "</message></context></TS>"
        )
        unit = store.units[0]
        assert unit.target == f"A{character}B"
        unit.target += "!"
        assert ts.tsfile.parsestring(bytes(store)).units[0].target == f"A{character}B!"

    def test_utf16_byte_pair(self) -> None:
        store = ts.tsfile.parsestring(
            '<TS version="2.1"><context><name>Notes</name><message>'
            "<source>Review</source><translation>Note "
            '<byte value="xd83d"/><byte value="xde0a"/> ici</translation>'
            "</message></context></TS>"
        )
        assert store.units[0].target == "Note 😊 ici"

    def test_plurals(self) -> None:
        """Test basic plurals."""
        tsfile = ts.tsfile()
        tsunit = tsfile.addsourceunit("File(s)")
        tsunit.target = ["Leêr", "Leêrs"]
        newfile = ts.tsfile.parsestring(bytes(tsfile))
        print(bytes(tsfile))
        checkunit = newfile.findunit("File(s)")
        assert checkunit.target == ["Leêr", "Leêrs"]
        assert checkunit.hasplural()

    def test_nplural(self) -> None:
        tsstr = """<!DOCTYPE TS>
<TS version="2.0" language="xx" sourcelanguage="de">
</TS>
"""
        tsfile = ts.tsfile.parsestring(tsstr)
        assert tsfile.nplural() == 1
        tsfile = ts.tsfile.parsestring(TS_CONTEXT_QT4)
        assert tsfile.nplural() == 3

    def test_language(self) -> None:
        """Check that we can get and set language and sourcelanguage in the header."""
        tsstr = """<!DOCTYPE TS>
<TS version="2.0" language="fr" sourcelanguage="de">
</TS>
"""
        tsfile = ts.tsfile.parsestring(tsstr)
        assert tsfile.gettargetlanguage() == "fr"
        assert tsfile.getsourcelanguage() == "de"
        tsfile.settargetlanguage("pt_BR")
        assert "pt_BR" in bytes(tsfile).decode("utf-8")
        assert tsfile.gettargetlanguage() == "pt-br"
        # We convert en_US to en
        tsstr = """<!DOCTYPE TS>
<TS version="2.0" language="fr" sourcelanguage="en_US">
</TS>
"""
        tsfile = ts.tsfile.parsestring(tsstr)
        assert tsfile.getsourcelanguage() == "en"

    def test_edit(self) -> None:
        """Test editing works well."""
        tsstr = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.0" language="hu">
<context>
    <name>MainWindow</name>
    <message>
        <source>ObsoleteString</source>
        <translation type="obsolete">Groepen</translation>
    </message>
    <message>
        <source>SourceString</source>
        <translation>TargetString</translation>
    </message>
</context>
</TS>
"""
        tsfile = ts.tsfile.parsestring(tsstr)
        tsfile.units[1].target = "TestTarget"
        tsfile.units[1].markfuzzy(True)
        newtsstr = tsstr.replace(">TargetString", ' type="unfinished">TestTarget')
        assert newtsstr == bytes(tsfile).decode("utf-8")

    def test_obsolete(self) -> None:
        tsfile = ts.tsfile.parsestring(TS_CONTEXT_QT4)
        assert tsfile.units[0].istranslatable()
        assert not tsfile.units[0].isobsolete()
        assert not tsfile.units[1].istranslatable()
        assert tsfile.units[1].isobsolete()
        tsfile = ts.tsfile.parsestring(TS_CONTEXT_QT5)
        assert tsfile.units[0].istranslatable()
        assert not tsfile.units[0].isobsolete()
        assert not tsfile.units[1].istranslatable()
        assert tsfile.units[1].isobsolete()
        assert not tsfile.units[2].istranslatable()
        assert tsfile.units[2].isobsolete()

    def test_locations(self) -> None:
        """Test that locations work well."""
        tsstr = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.0" language="hu">
<context>
    <name>MainWindow</name>
    <message>
        <location filename="../tools/qtconfig/mainwindow.cpp" line="+202"/>
        <source>Desktop Settings (Default)</source>
        <translation>Asztali beállítások (Alapértelmezett)</translation>
    </message>
    <message>
        <location line="+5"/>
        <source>Choose style and palette based on your desktop settings.</source>
        <translation>Stílus és paletta alapú kiválasztása az asztali beállításokban.</translation>
    </message>
    <message>
        <location />
        <source>Choose style and palette based on your desktop settings.</source>
        <translation>Stílus és paletta alapú kiválasztása az asztali beállításokban.</translation>
    </message>
    <message>
        <source>Choose style and palette based on your desktop settings.</source>
        <translation>Stílus és paletta alapú kiválasztása az asztali beállításokban.</translation>
    </message>
</context>
</TS>
"""
        tsfile = ts.tsfile.parsestring(tsstr)
        assert len(tsfile.units) == 4
        assert tsfile.units[0].getlocations() == [
            "../tools/qtconfig/mainwindow.cpp:202"
        ]
        assert tsfile.units[1].getlocations() == [
            "../tools/qtconfig/mainwindow.cpp:207"
        ]
        assert tsfile.units[2].getlocations() == []
        assert tsfile.units[3].getlocations() == []

    def test_merge_with_fuzzies(self) -> None:
        """Test that merge with fuzzy works well."""
        tsstr1 = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.0" language="hu">
<context>
    <name>MainWindow</name>
    <message>
        <location filename="../tools/qtconfig/mainwindow.cpp" line="+202"/>
        <source>Desktop Settings (Default)</source>
        <translation type="unfinished">Asztali beállítások (Alapértelmezett)</translation>
    </message>
    <message>
        <location line="+5"/>
        <source>Choose style and palette based on your desktop settings.</source>
        <translation>Stílus és paletta alapú kiválasztása az asztali beállításokban.</translation>
    </message>
</context>
</TS>
"""

        tsstr2 = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.0" language="hu">
<context>
    <name>MainWindow</name>
    <message>
        <location filename="../tools/qtconfig/mainwindow.cpp" line="+202"/>
        <source>Desktop Settings (Default)</source>
        <translation type="unfinished"/>
    </message>
    <message>
        <location line="+5"/>
        <source>Choose style and palette based on your desktop settings.</source>
        <translation type="unfinished"/>
    </message>
</context>
</TS>
"""
        tsfile = ts.tsfile.parsestring(tsstr1)
        tsfile2 = ts.tsfile.parsestring(tsstr2)
        assert len(tsfile.units) == 2
        assert len(tsfile2.units) == 2

        tsfile2.units[0].merge(tsfile.units[0])  # fuzzy
        tsfile2.units[1].merge(tsfile.units[1])  # not fuzzy
        assert tsfile2.units[0].isfuzzy()
        assert not tsfile2.units[1].isfuzzy()

    def test_getid(self) -> None:
        """Test that getid works well."""
        tsfile = ts.tsfile.parsestring(TS_NUMERUS)
        assert tsfile.units[0].getid() == "Dialog2%n files"
        assert tsfile.units[1].getid() == "Dialog2\nthis_is_some_id%n cars"
        assert tsfile.units[3].getid() == "Dialog2\nthis_is_another_idfunc3"

    def test_backnforth(self) -> None:
        """Test that ts files are read and output properly."""
        tsfile = ts.tsfile.parsestring(TS_NUMERUS)
        assert bytes(tsfile).decode("utf-8") == TS_NUMERUS

    def test_context(self) -> None:
        tsfile = ts.tsfile.parsestring(TS_NUMERUS)
        unit = tsfile.units[0]

        contexts = [unit.getcontextname()]
        commentnode = unit.xmlelement.find(unit.namespaced("comment"))
        if commentnode is not None and commentnode.text is not None:
            contexts.append(commentnode.text)
        message_id = unit.xmlelement.get("id")
        if message_id is not None:
            contexts.append(message_id)
        context = "\n".join(filter(None, contexts))
        assert unit.getcontext() == context
        # setting the context does nothing atm - if the unit is inserted
        unit.setcontext("FOO")
        assert unit.getcontext() == context

        # setting the context on a non-inserted unit works tho
        newunit = unit.__class__("New unit")
        assert newunit.getcontext() == ""
        newunit.setcontext("")
        assert newunit.getcontext() == ""
        newunit.setcontext("Some context")
        assert newunit.getcontext() == "Some context"

    def test_roundtrip_context(self) -> None:
        tsfile = ts.tsfile.parsestring(TS_CONTEXT_QT4)
        assert bytes(tsfile).decode("utf-8") == TS_CONTEXT_QT4
        tsfile = ts.tsfile.parsestring(TS_CONTEXT_QT5)
        assert bytes(tsfile).decode("utf-8") == TS_CONTEXT_QT5

    def test_duplicate_context_name_uses_first_node(self) -> None:
        store = ts.tsfile.parsestring(
            '<TS version="2.1"><context><name>Shared</name></context>'
            "<context><name>Shared</name></context></TS>"
        )
        contexts = store.document.getroot().findall("context")

        unit = ts.tsunit("New source")
        store.addunit(unit, contextname="Shared")

        assert unit.xmlelement.getparent() is contexts[0]
        assert len(contexts[0].findall("message")) == 1
        assert not contexts[1].findall("message")

    def test_many_contexts_are_indexed_once(self, monkeypatch) -> None:
        context_count = 100
        content = (
            '<TS version="2.1">'
            + "".join(
                f"<context><name>Context {index}</name><message><source>Source</source>"
                "</message></context>"
                for index in range(context_count)
            )
            + "</TS>"
        )
        get_name = ts.tsfile._getcontextname
        calls = 0

        def counted_get_name(store, context):
            nonlocal calls
            calls += 1
            return get_name(store, context)

        monkeypatch.setattr(ts.tsfile, "_getcontextname", counted_get_name)
        store = ts.tsfile.parsestring(content)

        assert len(store.units) == context_count
        assert calls == context_count

    def test_edit_missing_translation(self) -> None:
        """Test editing with missing translation element works well."""
        tsstr = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.0" language="hu">
<context>
    <name>MainWindow</name>
    <message>
        <source>SourceString</source>
    </message>
</context>
</TS>
"""
        tsfile = ts.tsfile.parsestring(tsstr)
        tsfile.units[0].markfuzzy(True)
        tsfile.units[0].target = "TestTarget"
        newtsstr = tsstr.replace(
            "/source>",
            '/source>\n        <translation type="unfinished">TestTarget</translation>',
        )
        assert newtsstr == bytes(tsfile).decode("utf-8")

    def test_missing_source(self) -> None:
        tsstr = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="en_EN">
<context>
    <name>About</name>
    <message>
        <location filename="../qml/app/views/AboutView.qml" line="26"/>
        <translation>Versions</translation>
    </message>
</context>
</TS>
"""

        tsfile = ts.tsfile.parsestring(tsstr)
        assert tsfile.units[0].isblank() is False

    def test_relative_locations_after_absolute(self) -> None:
        """Relative line offsets must work after absolute line numbers."""
        tsstr = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="fr">
<context>
    <name>Main</name>
    <message>
        <location filename="main.cpp" line="10"/>
        <location line="+5"/>
        <source>First</source>
        <translation>Premier</translation>
    </message>
    <message>
        <location line="-3"/>
        <source>Second</source>
        <translation>Deuxieme</translation>
    </message>
</context>
</TS>
"""
        store = ts.tsfile.parsestring(tsstr)
        assert store.units[0].getlocations() == ["main.cpp:10", "main.cpp:15"]
        assert store.units[1].getlocations() == ["main.cpp:12"]

    def test_serialize_hook_without_trailing_newline(self) -> None:
        """serialize_hook must terminate when treestring ends with '>' or lacks '>'."""
        store = ts.tsfile()
        result = store.serialize_hook("<TS><source>a'b\"c</source></TS>")
        assert result == b"<TS><source>a&apos;b&quot;c</source></TS>"
        assert store.serialize_hook("<TS>a'b") == b"<TS>a&apos;b"
        assert store.serialize_hook("<unclosed") == b"<unclosed"

    def test_relative_location_after_non_numeric_line(self) -> None:
        """Relative line offsets after non-numeric lines fall back to offset 0."""
        tsstr = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="fr">
<context>
    <name>Main</name>
    <message>
        <location filename="main.cpp" line="abc"/>
        <location line="+2"/>
        <source>First</source>
        <translation>Premier</translation>
    </message>
</context>
</TS>
"""
        store = ts.tsfile.parsestring(tsstr)
        assert store.units[0].getlocations() == ["main.cpp:abc", "main.cpp:2"]
