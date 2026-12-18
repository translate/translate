from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from translate.misc import zipfile_helpers
from translate.storage import odf_io


def test_open_odf_rejects_large_members(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(zipfile_helpers, "MAX_ARCHIVE_MEMBER_SIZE", 32)
    archive = tmp_path / "large.odt"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as zip_file:
        zip_file.writestr("content.xml", b"A" * 33)
        zip_file.writestr("meta.xml", b"B")
        zip_file.writestr("styles.xml", b"C")

    with pytest.raises(ValueError, match="too large after decompression"):
        odf_io.open_odf(archive)


def test_copy_odf_rejects_large_members(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(zipfile_helpers, "MAX_ARCHIVE_MEMBER_SIZE", 32)
    archive = tmp_path / "large-template.odt"
    output = tmp_path / "out.odt"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as zip_file:
        zip_file.writestr("content.xml", b"A")
        zip_file.writestr("meta.xml", b"B")
        zip_file.writestr("styles.xml", b"C")
        zip_file.writestr("other.bin", b"D" * 33)

    with (
        ZipFile(archive, "r") as input_zip,
        ZipFile(output, "w") as output_zip,
        pytest.raises(ValueError, match="too large after decompression"),
    ):
        odf_io.copy_odf(input_zip, output_zip, {"content.xml"})


def test_copy_odf_rejects_large_total_size(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(zipfile_helpers, "MAX_ARCHIVE_TOTAL_SIZE", 12)
    archive = tmp_path / "large-total-template.odt"
    output = tmp_path / "out-large-total.odt"
    member_size = 4
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as zip_file:
        zip_file.writestr("content.xml", b"A")
        zip_file.writestr("meta.xml", b"B")
        zip_file.writestr("styles.xml", b"C")
        zip_file.writestr("asset-1.bin", b"D" * member_size)
        zip_file.writestr("asset-2.bin", b"E" * member_size)
        zip_file.writestr("asset-3.bin", b"F" * member_size)
        zip_file.writestr("asset-4.bin", b"G" * member_size)

    with (
        ZipFile(archive, "r") as input_zip,
        ZipFile(output, "w") as output_zip,
        pytest.raises(ValueError, match="archive members are too large"),
    ):
        odf_io.copy_odf(input_zip, output_zip, {"content.xml"})


@pytest.mark.parametrize("member", ["content.xml", "styles.xml"])
def test_open_odf_accepts_optional_members(tmp_path, member) -> None:
    archive = tmp_path / "minimal.odt"
    with ZipFile(archive, "w") as zip_file:
        zip_file.writestr(member, f"<{member.removesuffix('.xml')}/>")

    assert list(odf_io.open_odf(archive)) == [member]


def test_open_odf_requires_content_or_styles(tmp_path) -> None:
    archive = tmp_path / "metadata-only.odt"
    with ZipFile(archive, "w") as zip_file:
        zip_file.writestr("meta.xml", b"<meta/>")

    with pytest.raises(KeyError, match=r"neither content\.xml nor styles\.xml"):
        odf_io.open_odf(archive)


def test_open_odf_skips_reference_scan_without_embedded_documents(
    tmp_path, monkeypatch
) -> None:
    archive = tmp_path / "plain.odt"
    content = b"<document><paragraph>Text</paragraph></document>"
    with ZipFile(archive, "w") as zip_file:
        zip_file.writestr("content.xml", content)

    def unexpected_parse(*_args, **_kwargs):
        pytest.fail("plain ODF should not be parsed to order embedded documents")

    monkeypatch.setattr(odf_io, "parse_xml", unexpected_parse)
    assert odf_io.open_odf(archive) == {"content.xml": content}


def test_discovery_shares_budget_and_reuses_content(tmp_path, monkeypatch) -> None:
    source = tmp_path / "embedded.odt"
    manifest = f"""<manifest xmlns:m="{odf_io.MANIFEST_NS}">
        <m:file-entry m:full-path="Object/" m:media-type="{odf_io.ODF_MIMETYPE_PREFIX}text"/>
    </manifest>""".encode()
    content = b'<document href="Object/"/>'
    embedded = b"<text/>"
    with ZipFile(source, "w", ZIP_DEFLATED) as archive:
        archive.writestr("META-INF/manifest.xml", manifest)
        archive.writestr("content.xml", content)
        archive.writestr("Object/content.xml", embedded)

    total = len(manifest) + len(content) + len(embedded)
    monkeypatch.setattr(zipfile_helpers, "MAX_ARCHIVE_TOTAL_SIZE", total)
    assert odf_io.open_odf(source) == {
        "content.xml": content,
        "Object/content.xml": embedded,
    }
    monkeypatch.setattr(zipfile_helpers, "MAX_ARCHIVE_TOTAL_SIZE", total - 1)
    with pytest.raises(ValueError, match="members are too large"):
        odf_io.open_odf(source)


def test_write_counts_only_copied_members(tmp_path, monkeypatch) -> None:
    source = tmp_path / "template.odt"
    target = tmp_path / "output.odt"
    with ZipFile(source, "w", ZIP_DEFLATED) as archive:
        archive.writestr("content.xml", b"original")
        archive.writestr("mimetype", b"type")
        archive.writestr("asset", b"asset")

    monkeypatch.setattr(zipfile_helpers, "MAX_ARCHIVE_TOTAL_SIZE", 9)
    with odf_io.ODFPackage(source) as package:
        with pytest.raises(ValueError, match="members are too large"):
            package.write(target, {})
        package.write(target, {"content.xml": b"new"})

    with ZipFile(target) as archive:
        assert archive.namelist() == ["mimetype", "content.xml", "asset"]
        assert archive.read("content.xml") == b"new"
        assert archive.read("asset") == b"asset"


@pytest.mark.parametrize("member", ["mimetype", "asset"])
def test_odf_copy_and_write_check_actual_size(tmp_path, member) -> None:
    source = tmp_path / "template.odt"
    with ZipFile(source, "w", ZIP_DEFLATED) as archive:
        archive.writestr(member, b"hidden")

    with odf_io.ODFPackage(source) as package:
        info = package.archive.getinfo(member)
        info.file_size = 0
        info.CRC = 0
        with pytest.raises(ValueError, match="incorrect size"):
            package.write(tmp_path / "rewritten.odt", {})
        with (
            ZipFile(tmp_path / "copy.odt", "w") as output,
            pytest.raises(ValueError, match="incorrect size"),
        ):
            odf_io.copy_odf(package.archive, output, set())
