import os
from bz2 import BZ2File
from codecs import BOM_UTF16_BE, BOM_UTF16_LE
from gzip import GzipFile
from io import BytesIO

import pytest

from translate.storage import factory, po, poxliff, wordfast, xliff, xliff2
from translate.storage.base import ParseError


def classname(filename):
    """Returns the classname to ease testing."""
    classinstance = factory.getclass(filename)
    return str(classinstance.__name__).lower()


def givefile(filename, content):
    """Returns a file dummy object with the given content."""
    file = BytesIO(content)
    file.name = filename
    return file


class BaseTestFactory:
    def setup_method(self, method) -> None:
        """Sets up a test directory."""
        self.testdir = f"{self.__class__.__name__}_testdir"
        self.cleardir(self.testdir)
        os.mkdir(self.testdir)

    def teardown_method(self, method) -> None:
        """Removes the attributes set up by setup_method."""
        self.cleardir(self.testdir)

    @staticmethod
    def cleardir(dirname) -> None:
        """Removes the given directory."""
        if os.path.exists(dirname):
            for dirpath, subdirs, filenames in os.walk(dirname, topdown=False):
                for name in filenames:
                    os.remove(os.path.join(dirpath, name))
                for name in subdirs:
                    os.rmdir(os.path.join(dirpath, name))
        if os.path.exists(dirname):
            os.rmdir(dirname)
        assert not os.path.exists(dirname)

    def test_getclass(self) -> None:
        assert classname("file.po") == "pofile"
        assert classname("file.pot") == "pofile"
        assert classname("file.dtd.po") == "pofile"

        assert classname("file.tmx") == "tmxfile"
        assert classname("file.af.tmx") == "tmxfile"
        assert classname("file.tbx") == "tbxfile"
        assert classname("file.po.xliff") == "xliff1file"

        assert classname("file.po") != "tmxfile"
        assert classname("file.po") != "xliff1file"

        assert classname("file.po.gz") == "pofile"
        assert classname("file.pot.gz") == "pofile"
        assert classname("file.dtd.po.gz") == "pofile"

        assert classname("file.tmx.gz") == "tmxfile"
        assert classname("file.af.tmx.gz") == "tmxfile"
        assert classname("file.tbx.gz") == "tbxfile"
        assert classname("file.po.xliff.gz") == "xliff1file"

        assert classname("file.po.gz") != "tmxfile"
        assert classname("file.po.gz") != "xliff1file"

        assert classname("file.po.bz2") == "pofile"
        assert classname("file.pot.bz2") == "pofile"
        assert classname("file.dtd.po.bz2") == "pofile"

        assert classname("file.tmx.bz2") == "tmxfile"
        assert classname("file.af.tmx.bz2") == "tmxfile"
        assert classname("file.tbx.bz2") == "tbxfile"
        assert classname("file.po.xliff.bz2") == "xliff1file"

        assert classname("file.po.bz2") != "tmxfile"
        assert classname("file.po.bz2") != "xliff1file"

    def test_getobject_store(self) -> None:
        """Tests that we get a valid object."""
        fileobj = givefile(self.filename, self.file_content)  # ty:ignore[missing-attribute]
        store = factory.getobject(fileobj)
        assert isinstance(store, self.expected_instance)  # ty:ignore[missing-attribute]
        assert store == factory.getobject(store)

    def test_getobject(self) -> None:
        """Tests that we get a valid object."""
        fileobj = givefile(self.filename, self.file_content)  # ty:ignore[missing-attribute]
        store = factory.getobject(fileobj)
        assert isinstance(store, self.expected_instance)  # ty:ignore[missing-attribute]

    def test_get_noname_object(self) -> None:
        """Tests that we get a valid object from a file object without a name."""
        fileobj = BytesIO(self.file_content)  # ty:ignore[missing-attribute]
        assert not hasattr(fileobj, "name")
        store = factory.getobject(fileobj)
        assert isinstance(store, self.expected_instance)  # ty:ignore[missing-attribute]

    def test_gzfile(self) -> None:
        """Test that we can open a gzip file correctly."""
        filename = os.path.join(self.testdir, f"{self.filename}.gz")  # ty:ignore[missing-attribute]
        gzfile = GzipFile(filename, mode="wb")
        gzfile.write(self.file_content)  # ty:ignore[missing-attribute]
        gzfile.close()
        store = factory.getobject(filename)
        assert isinstance(store, self.expected_instance)  # ty:ignore[missing-attribute]

    def test_bz2file(self) -> None:
        """Test that we can open a gzip file correctly."""
        filename = os.path.join(self.testdir, f"{self.filename}.bz2")  # ty:ignore[missing-attribute]
        with BZ2File(filename, mode="wb") as bz2file:
            bz2file.write(self.file_content)  # ty:ignore[missing-attribute]
        store = factory.getobject(filename)
        assert isinstance(store, self.expected_instance)  # ty:ignore[missing-attribute]

    def test_directory(self) -> None:
        """Test that a directory is correctly detected."""
        with pytest.raises(ValueError):
            factory.getobject(self.testdir)


class TestPOFactory(BaseTestFactory):
    expected_instance = po.pofile
    filename = "dummy.po"
    file_content = b"""#: test.c\nmsgid "test"\nmsgstr "rest"\n"""


class TestXliffFactory(BaseTestFactory):
    expected_instance = xliff.Xliff1File
    filename = "dummy.xliff"
    file_content = b"""<?xml version="1.0" encoding="utf-8"?>
<xliff version="1.1" xmlns="urn:oasis:names:tc:xliff:document:1.1">
<file>
<body>
  <trans-unit>
    <source>test</source>
    <target>rest</target>
  </trans-unit>
</body>
</file>
</xliff>"""


class TestXliff2Factory(BaseTestFactory):
    expected_instance = xliff2.Xliff2File
    filename = "dummy.xliff"
    file_content = b"""<?xml version="1.0" encoding="utf-8"?>
<xliff version="2.0" xmlns="urn:oasis:names:tc:xliff:document:2.0" srcLang="en" trgLang="de">
<file id="f1">
  <unit id="u1">
    <segment>
      <source>test</source>
      <target>rest</target>
    </segment>
  </unit>
</file>
</xliff>"""


class TestXliff2NamespaceOnlyFactory(TestXliff2Factory):
    filename = "dummy.xlf"
    file_content = TestXliff2Factory.file_content.replace(b'version="2.0" ', b"")


@pytest.mark.parametrize("mode", ["path", "binary", "text"])
@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (TestXliffFactory.file_content, xliff.Xliff1File),
        (
            TestXliffFactory.file_content.replace(
                b"<xliff ", b'<!-- <xliff version="2.0"> -->\n<xliff ', 1
            ),
            xliff.Xliff1File,
        ),
        (
            TestXliffFactory.file_content.replace(
                b"<xliff ", b'<xliff xmlns:m="urn:m" m:version="2.0" ', 1
            ),
            xliff.Xliff1File,
        ),
        (TestXliff2Factory.file_content, xliff2.Xliff2File),
        (
            TestXliff2Factory.file_content.replace(
                b"<xliff ", b"<!-- " + b"x" * 2000 + b" -->\n<xliff ", 1
            ),
            xliff2.Xliff2File,
        ),
    ],
    ids=["v1", "v1-comment", "v1-attribute", "v2", "v2-long-comment"],
)
def test_xliff_version_from_root(tmp_path, content, expected, mode) -> None:
    """Only the version of the root element selects the XLIFF parser."""
    path = tmp_path / "test.xlf"
    path.write_bytes(content)
    if mode == "path":
        store = factory.getobject(str(path))
    elif mode == "binary":
        store = factory.getobject(path.open("rb"))
    else:
        store = factory.getobject(path.open(encoding="utf-8"))
    assert type(store) is expected
    assert len(store.units) == 1


def test_xliff_version_decompression_limit(tmp_path, monkeypatch) -> None:
    """Looking for the root element stays within the decompression limit."""
    total = 0
    original_read = GzipFile.read

    def counting_read(self, size=-1):
        nonlocal total
        data = original_read(self, size)
        total += len(data)
        return data

    content = TestXliff2Factory.file_content
    path = tmp_path / "test.xlf.gz"
    with GzipFile(path, "wb") as handle:
        handle.write(content.replace(b"<xliff ", b" " * 100_000 + b"<xliff ", 1))
    monkeypatch.setattr(GzipFile, "read", counting_read)

    with pytest.raises(ParseError, match="extraction limit"):
        factory.getobject(str(path), max_decompressed_bytes=5000)
    assert total <= 5001

    store = factory.getobject(str(path), max_decompressed_bytes=200_000)
    assert type(store) is xliff2.Xliff2File


class TestPOXliffFactory(BaseTestFactory):
    expected_instance = poxliff.PoXliffFile
    filename = "dummy.xliff"
    file_content = b"""<?xml version="1.0" encoding="utf-8"?>
<xliff version="1.1" xmlns="urn:oasis:names:tc:xliff:document:1.1">
<file datatype="po" original="file.po" source-language="en-US"><body><trans-unit approved="no" id="1" restype="x-gettext-domain-header" xml:space="preserve">
<source>MIME-Version: 1.0
Content-Type: text/plain; charset=UTF-8
Content-Transfer-Encoding: 8bit
</source>
<target>MIME-Version: 1.0
Content-Type: text/plain; charset=UTF-8
Content-Transfer-Encoding: 8bit
</target>
</trans-unit></body></file></xliff>"""


class TestWordfastFactory(BaseTestFactory):
    expected_instance = wordfast.WordfastTMFile
    filename = "dummy.txt"
    file_content = (
        b"""%20070801~103212	%User ID,S,S SMURRAY,SMS Samuel Murray-Smit,SM Samuel Murray-Smit,MW Mary White,DS Deepak Shota,MT! Machine translation (15),AL! Alignment (10),SM Samuel Murray,	%TU=00000075	%AF-ZA	%Wordfast TM v.5.51r/00	%EN-ZA	%---80597535	Subject (5),EL,EL Electronics,AC Accounting,LE Legal,ME Mechanics,MD Medical,LT Literary,AG Agriculture,CO Commercial	Client (5),LS,LS LionSoft Corp,ST SuperTron Inc,CA CompArt Ltd			"""
        b"""20070801~103248	SM	0	AF-ZA	Langeraad en duimpie	EN-ZA	Big Ben and Little John	EL	LS"""
    )

    @pytest.mark.parametrize(
        ("encoding", "bom"),
        [("utf-16-le", BOM_UTF16_LE), ("utf-16-be", BOM_UTF16_BE)],
    )
    def test_utf16_getobject(self, encoding: str, bom: bytes) -> None:
        content = bom + self.file_content.decode("iso-8859-1").encode(encoding)
        store = factory.getobject(givefile(self.filename, content))
        assert isinstance(store, self.expected_instance)
        assert store.encoding == "utf-16"

    @pytest.mark.parametrize(
        ("encoding", "bom"),
        [("utf-16-le", BOM_UTF16_LE), ("utf-16-be", BOM_UTF16_BE)],
    )
    def test_utf16_getobject_without_name(self, encoding: str, bom: bytes) -> None:
        content = bom + self.file_content.decode("iso-8859-1").encode(encoding)
        store = factory.getobject(BytesIO(content))
        assert isinstance(store, self.expected_instance)
        assert store.encoding == "utf-16"
