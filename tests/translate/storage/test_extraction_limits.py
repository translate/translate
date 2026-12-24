"""Resource budgets for compressed translation inputs."""

from __future__ import annotations

import bz2
import gzip
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pytest

from translate.convert import po2idml, xliff2odf
from translate.misc import zipfile_helpers
from translate.storage import factory, flatxml, jsonl10n, po
from translate.storage.base import ParseError, limit_parsed_units
from translate.storage.extraction_limits import ExtractionBudget
from translate.storage.idml import (
    INLINE_ELEMENTS,
    NO_TRANSLATE_ELEMENTS,
    copy_idml,
    open_idml,
)
from translate.storage.odf_io import copy_odf, open_odf
from translate.storage.odf_shared import inline_elements, no_translate_content_elements
from translate.storage.xliff import Xliff1File
from translate.storage.xml_extract.extract import (
    IdMaker,
    ParseState,
    build_idml_store,
    build_store,
    make_postore_adder,
)

OFFICE_NS = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
TEXT_NS = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"


def test_copied_contexts_consume_unit_limits_independently(tmp_path) -> None:
    path = tmp_path / "message.lang"
    path.write_bytes(b";one\ntwo\n")

    with limit_parsed_units(1), ThreadPoolExecutor(max_workers=2) as executor:
        contexts = [copy_context(), copy_context()]
        futures = [
            executor.submit(context.run, factory.getobject, str(path))
            for context in contexts
        ]
        for future in futures:
            assert [unit.source for unit in future.result(5).units] == ["one"]

        assert len(factory.getobject(str(path)).units) == 1
        with pytest.raises(ParseError, match="unit extraction limit"):
            factory.getobject(str(path))


def _odf_xml(paragraphs: int) -> bytes:
    start = (
        f'<office:document-content xmlns:office="{OFFICE_NS}" '
        f'xmlns:text="{TEXT_NS}"><office:body><office:text>'
    )
    body = "".join(f"<text:p>Unique paragraph {i}</text:p>" for i in range(paragraphs))
    return (
        start + body + "</office:text></office:body></office:document-content>"
    ).encode()


def test_odf_xml_size_limit_precedes_read(tmp_path) -> None:
    archive = tmp_path / "large.odt"
    xml = _odf_xml(100)
    with ZipFile(archive, "w", ZIP_DEFLATED) as output:
        output.writestr("content.xml", xml)

    with pytest.raises(ParseError, match="byte extraction limit"):
        open_odf(archive, budget=ExtractionBudget(max_xml_bytes=len(xml) - 1))


def test_odf_element_and_unit_limits() -> None:
    xml = _odf_xml(12)
    state = ParseState(no_translate_content_elements, inline_elements)
    store = Xliff1File()
    with pytest.raises(ParseError, match="element extraction limit"):
        build_store(
            BytesIO(xml), store, state, budget=ExtractionBudget(max_elements=10)
        )
    assert not store.units

    state = ParseState(no_translate_content_elements, inline_elements)
    store = Xliff1File()
    with pytest.raises(ParseError, match="unit extraction limit"):
        build_store(BytesIO(xml), store, state, budget=ExtractionBudget(max_units=5))
    assert len(store.units) == 5


def test_odf_element_limit_is_cumulative_across_members() -> None:
    budget = ExtractionBudget(max_elements=9)
    store = Xliff1File()
    build_store(
        BytesIO(_odf_xml(3)),
        store,
        ParseState(no_translate_content_elements, inline_elements),
        budget=budget,
    )
    with pytest.raises(ParseError, match="element extraction limit"):
        build_store(
            BytesIO(_odf_xml(3)),
            store,
            ParseState(no_translate_content_elements, inline_elements),
            budget=budget,
        )


def test_idml_xml_size_limit_is_cumulative(tmp_path) -> None:
    archive = tmp_path / "large.idml"
    with ZipFile(archive, "w", ZIP_DEFLATED) as output:
        output.writestr("Stories/Story_1.xml", b"<Story/>")
        output.writestr("Stories/Story_2.xml", b"<Story/>")
    with pytest.raises(ParseError, match="byte extraction limit"):
        open_idml(archive, budget=ExtractionBudget(max_xml_bytes=15))


def test_idml_unit_limit() -> None:
    archive = Path(__file__).parents[1] / "convert" / "test.idml"
    budget = ExtractionBudget(max_units=1)
    store = po.pofile()
    id_maker = IdMaker()

    def extract_stories() -> None:
        for filename, data in open_idml(archive, budget=budget).items():
            build_idml_store(
                BytesIO(data),
                store,
                ParseState(NO_TRANSLATE_ELEMENTS, INLINE_ELEMENTS),
                store_adder=make_postore_adder(store, id_maker, filename),
                budget=budget,
            )

    with pytest.raises(ParseError, match="unit extraction limit"):
        extract_stories()


@pytest.mark.parametrize(
    ("suffix", "compress"), [("gz", gzip.compress), ("bz2", bz2.compress)]
)
def test_factory_compressed_limits(tmp_path, suffix, compress) -> None:
    path = tmp_path / f"many.po.{suffix}"
    content = b"".join(
        f'msgid "string {i}"\nmsgstr "translation {i}"\n\n'.encode() for i in range(10)
    )
    path.write_bytes(compress(content))

    with pytest.raises(ParseError, match="byte extraction limit"):
        factory.getobject(str(path), max_decompressed_bytes=len(content) - 1)
    with pytest.raises(ParseError, match="unit extraction limit"):
        factory.getobject(str(path), max_units=5)
    assert len(factory.getobject(str(path), max_units=10).units) == 10


@pytest.mark.parametrize(
    ("suffix", "store_class", "source"),
    [
        ("json", jsonl10n.JsonFile, b'{"a":"one","b":"two"}'),
        ("xml", flatxml.FlatXMLFile, b'<root><str key="a"/><str key="b"/></root>'),
    ],
)
def test_factory_unit_limits(tmp_path, suffix, store_class, source) -> None:
    path = tmp_path / f"catalog.{suffix}"
    path.write_bytes(source)
    classes = {suffix: store_class}

    with pytest.raises(ParseError, match="unit extraction limit"):
        factory.getobject(str(path), classes=classes, max_units=1)
    assert len(factory.getobject(str(path), classes=classes, max_units=2).units) == 2


@pytest.mark.parametrize("size", [2**21, 2**23])
def test_factory_bounded_input_reads(size) -> None:
    bytes_read = 0

    class Catalog(BytesIO):
        name = "catalog.json"

        def read(self, size=-1):
            nonlocal bytes_read
            assert 0 < size <= 64 * 1024
            data = super().read(size)
            bytes_read += len(data)
            return data

    with (
        Catalog(b'{"message":"' + b"x" * size + b'"}') as stream,
        pytest.raises(ParseError, match="byte parse limit"),
    ):
        factory.getobject(stream, classes={"json": jsonl10n.JsonFile}, max_units=1)
    assert bytes_read == 1024 * 1024 + 1


def test_factory_compressed_json_input_limits(tmp_path, monkeypatch) -> None:
    path = tmp_path / "catalog.json.gz"
    path.write_bytes(gzip.compress(b'{"message":"' + b"x" * (2**21) + b'"}'))
    real_read = gzip.GzipFile.read
    sizes = []

    def record_read(stream, size=-1):
        data = real_read(stream, size)
        sizes.append(len(data))
        return data

    monkeypatch.setattr(gzip.GzipFile, "read", record_read)
    classes = {"json": jsonl10n.JsonFile}
    with pytest.raises(ParseError, match="byte parse limit"):
        factory.getobject(str(path), classes=classes, max_units=1)
    assert sum(sizes) == 1024 * 1024 + 1

    sizes.clear()
    with pytest.raises(ParseError, match="decompressed file"):
        factory.getobject(
            str(path), classes=classes, max_units=1, max_decompressed_bytes=128
        )
    assert sum(sizes) == 129


def test_json_input_limit_counts_utf8_bytes() -> None:
    source = '{"message":"' + "é" * (2**19) + '"}'
    with limit_parsed_units(1):
        for data in (source, StringIO(source)):
            with pytest.raises(ParseError, match="byte parse limit"):
                jsonl10n.JsonFile(data)


def test_json_text_reads_probe_one_character_at_the_byte_limit() -> None:
    requests = []

    class Catalog(StringIO):
        def read(self, size=-1):
            requests.append(size)
            return super().read(size)

    byte_limit = 1024 * 1024
    # Leave three bytes in the budget before the next four-byte character.
    prefix = '{"message":"' + "x" * (byte_limit - len('{"message":"') - 3)
    stream = Catalog(prefix + "🌍" * 100 + '"}')
    with limit_parsed_units(1), pytest.raises(ParseError, match="byte parse limit"):
        jsonl10n.JsonFile(stream)
    assert stream.closed
    assert requests[-1] == 1


@pytest.mark.parametrize(
    ("member", "opener", "copier"),
    [
        ("Stories/Story.xml", open_idml, copy_idml),
        ("content.xml", open_odf, copy_odf),
    ],
)
def test_whole_package_limits(tmp_path, member, opener, copier) -> None:
    source = tmp_path / "package.zip"
    xml = b"<document/>"
    with ZipFile(source, "w", ZIP_DEFLATED) as archive:
        archive.writestr(member, xml)
        archive.writestr("assets/", b"")
        for index in range(50):
            archive.writestr(f"assets/{index}", b"x")

    for budget, message in (
        (ExtractionBudget(max_archive_members=51), "51 member limit"),
        (ExtractionBudget(max_archive_bytes=len(xml) + 49), "byte limit"),
    ):
        with pytest.raises(ParseError, match=message):
            opener(source, budget=budget)
        with (
            ZipFile(source) as archive,
            ZipFile(BytesIO(), "w") as output,
            pytest.raises(ParseError, match=message),
        ):
            copier(archive, output, {member}, budget=budget)
        assert not output.infolist()

    budget = ExtractionBudget(max_archive_members=52, max_archive_bytes=len(xml) + 50)
    assert opener(source, budget=budget) == {member: xml}
    with ZipFile(source) as archive, ZipFile(BytesIO(), "w") as output:
        copier(archive, output, {member}, budget=budget)
        assert len(output.infolist()) == 51


@pytest.mark.parametrize("copier", [copy_idml, copy_odf])
@pytest.mark.parametrize("method", [ZIP_STORED, ZIP_DEFLATED])
def test_package_copy_checks_actual_bytes(copier, method) -> None:
    source = BytesIO()
    with ZipFile(source, "w", method) as archive:
        archive.writestr("first", b"abc")
        archive.writestr("second", b"hidden")

    with ZipFile(source) as archive, ZipFile(BytesIO(), "w") as output:
        info = archive.getinfo("second")
        info.file_size = 0
        info.CRC = 0
        with pytest.raises(ParseError, match="3 byte limit"):
            copier(archive, output, set(), budget=ExtractionBudget(max_archive_bytes=3))
        assert output.namelist() == ["first"]


@pytest.mark.parametrize("member", ["Stories/Story.xml", "content.xml"])
def test_package_conversion_budget(tmp_path, monkeypatch, member) -> None:
    source = tmp_path / "template.zip"
    target = tmp_path / "output.zip"
    xml = b'<office:document xmlns:office="urn:test"/>'
    with ZipFile(source, "w", ZIP_DEFLATED) as archive:
        archive.comment = b"package"
        archive.writestr(member, xml)
        asset = ZipInfo("asset", (2020, 1, 2, 3, 4, 6))
        asset.comment = b"asset"
        asset.external_attr = 0o644 << 16
        asset.extra = b"\xfe\xca\x00\x00"
        archive.writestr(asset, b"data")
        mimetype = ZipInfo("mimetype")
        mimetype.extra = asset.extra
        archive.writestr(mimetype, b"type", compress_type=ZIP_DEFLATED)

    monkeypatch.setattr(zipfile_helpers, "MAX_ARCHIVE_TOTAL_SIZE", 1)
    small = ExtractionBudget(max_archive_bytes=len(xml) + 7)
    budget = ExtractionBudget(max_archive_bytes=len(xml) + 8, max_archive_members=3)
    if member == "content.xml":
        with pytest.raises(ParseError, match="byte limit"):
            xliff2odf.translate_odf(source, po.pofile(), budget=small)
        trees = xliff2odf.translate_odf(source, po.pofile(), budget=budget)
        with pytest.raises(ParseError, match="byte limit"):
            xliff2odf.write_odf(source, target, trees, budget=small)
        assert not target.exists()
        xliff2odf.write_odf(source, target, trees, budget=budget)
    else:
        with pytest.raises(ParseError, match="byte limit"):
            po2idml.translate_idml(source, po.pofile(), [member], budget=small)
        trees = po2idml.translate_idml(source, po.pofile(), [member], budget=budget)
        with ZipFile(source) as template:
            with pytest.raises(ParseError, match="byte limit"):
                po2idml.write_idml(template, target, trees, budget=small)
            assert not target.exists()
            po2idml.write_idml(template, target, trees, budget=budget)

    with ZipFile(target) as output:
        assert output.comment == b"package"
        assert output.read("asset") == b"data"
        copied = output.getinfo("asset")
        assert copied.date_time == asset.date_time
        assert copied.external_attr == asset.external_attr
        assert copied.comment == asset.comment
        assert copied.extra == asset.extra
        assert copied.compress_type == asset.compress_type
        assert output.read(member).startswith(b"<?xml")
        assert output.getinfo(member).compress_type == ZIP_DEFLATED
        assert output.read("mimetype") == b"type"
        if member == "content.xml":
            assert output.namelist()[0] == "mimetype"
            assert output.getinfo("mimetype").compress_type == ZIP_STORED
            assert output.getinfo("mimetype").extra == b""
