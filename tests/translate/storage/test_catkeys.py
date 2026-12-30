from pytest import mark

from translate.storage import catkeys

from . import test_base


class TestCatkeysUnit(test_base.TestTranslationUnit):
    UnitClass = catkeys.CatkeysUnit

    def test_difficult_escapes(self) -> None:
        r"""
        Catkeys files need to perform magic with escapes.

        Catkeys does not accept line breaks in its TM (even though they would
        be valid in CSV) thus we turn \\n into \n and reimplement the base
        class test but eliminate a few of the actual tests.
        """
        unit = self.unit
        specials = ['\\"', "\\ ", "\\\n", "\\\t", "\\\\r", '\\\\"']
        for special in specials:
            unit.source = special
            print("unit.source:", f"{unit.source!r}|")
            print("special:", f"{special!r}|")
            assert unit.source == special

    def test_newlines(self) -> None:
        """Wordfast does not like real newlines."""
        unit = self.UnitClass("One\nTwo")
        assert unit.metadata["source"] == "One\\nTwo"

    @mark.parametrize(
        ("text", "escaped"),
        [
            ("One\nTwo", r"One\nTwo"),
            ("One\tTwo", r"One\tTwo"),
            (r"C:\new", r"C:\\new"),
            ("One\\\nTwo", r"One\\\nTwo"),
            ('Say "hi"', r"Say \"hi\""),
        ],
    )
    def test_escapes(self, text: str, escaped: str) -> None:
        """Check that text is escaped and read back the way Haiku does it."""
        unit = self.UnitClass(text)
        unit.target = text
        assert unit.metadata["source"] == unit.metadata["target"] == escaped
        assert unit.source == unit.target == text

    @mark.parametrize(
        ("escaped", "text"),
        [
            (r"\x41\x42C", "ABC"),
            (r"One\xe2\x80\xa6", "One…"),
            (r"C:\\x41", r"C:\x41"),
            (r"One\rTwo", "One\rTwo"),
        ],
    )
    def test_unescape(self, escaped: str, text: str) -> None:
        """Check escapes that Haiku reads, but does not write."""
        unit = self.UnitClass()
        unit.metadata = {"source": escaped}
        assert unit.source == text

    def test_unknown_escape(self) -> None:
        """Haiku drops the backslash before characters that need no escaping."""
        unit = self.UnitClass()
        unit.metadata = {"source": r"\"One\"", "target": r"\«Un\»"}
        assert unit.source == '"One"'
        assert unit.target == "«Un»"

    def test_istranslated(self) -> None:
        unit = self.UnitClass()
        assert not unit.istranslated()
        unit.source = "Test"
        assert not unit.istranslated()
        unit.target = "Rest"
        assert unit.istranslated()

    def test_note_sanity(self) -> None:
        """Override test, since the format doesn't support notes."""


class TestCatkeysFile(test_base.TestTranslationStore):
    StoreClass = catkeys.CatkeysFile

    def test_serialize_omits_untranslated_units(self) -> None:
        store = self.StoreClass()
        translated = store.addsourceunit("Translated source")
        translated.target = "Translated target"
        store.addsourceunit("Untranslated source")
        fuzzy = store.addsourceunit("Fuzzy source")
        fuzzy.target = "Fuzzy target"
        fuzzy.markfuzzy()
        unchanged = store.addsourceunit("Same source and target")
        unchanged.target = unchanged.source

        fingerprint = store._compute_fingerprint()
        header, *units = bytes(store).decode().splitlines()

        assert header.split("\t")[-1] == str(fingerprint)
        assert units == [
            "Translated source\t\t\tTranslated target",
            "Same source and target\t\t\tSame source and target",
        ]

    def test_checksum(self) -> None:
        """Tests that the checksum for a file is properly calculated."""
        # The following test is based on: https://github.com/haiku/haiku/blob/d30c60446a40ba4aa1418a548c82e6aaf72b409a/data/catalogs/add-ons/disk_systems/fat/tr.catkeys
        store = self.StoreClass()
        unit1 = store.addsourceunit("Auto (default)")
        unit1.setcontext("FAT_Initialize_Parameter")
        unit2 = store.addsourceunit("FAT bits:")
        unit2.setcontext("FAT_Initialize_Parameter")
        unit3 = store.addsourceunit("Name:")
        unit3.setcontext("FAT_Initialize_Parameter")
        assert store._compute_fingerprint() == 2766737426

        # setting translations should not change the fingerprint
        unit1.target = "Otomatik (öntanımlı)"
        unit2.target = "FAT bitleri:"
        unit3.target = "Ad:"
        assert store._compute_fingerprint() == 2766737426

        # changing a source string should change the fingerprint
        unit1.source = "Auto(no longer default)"
        assert store._compute_fingerprint() != 2766737426

    def test_checksum_escapes(self) -> None:
        """Tests that the checksum is calculated from the unescaped text."""
        # https://github.com/haiku/haiku/blob/ef1afc3551f23a3d5ced7b8f0cced48cb61911b9/data/catalogs/apps/overlayimage/de.catkeys
        content = r"""1	german	x-vnd.Haiku-OverlayImage	2139426213
OverlayImage	System name		OverlayImage
Enable \"Show replicants\" in Deskbar.\nDrag & drop an image.\nDrag the replicant to the Desktop.	Main view		\"Replikanten einblenden\" in Deskbar aktivieren.\nBilddatei über dem Fenster fallenlassen.\nReplikant auf den Desktop ziehen.
""".encode()
        store = self.StoreClass.parsestring(content)
        assert store.units[1].source.startswith('Enable "Show replicants" in')
        assert bytes(store) == content
