import os

from translate.convert import idml2po
from translate.storage import po

from . import test_convert


class TestIDML2POCommand(test_convert.TestConvertCommand):
    """Tests running actual idml2po commands on files."""

    convertmodule = idml2po

    def test_convert(self) -> None:
        self.run_command(
            o="simple.po",
            i=os.path.join(os.path.dirname(__file__), "test.idml"),
        )
        store = po.pofile.parsefile(self.get_testfilename("simple.po"))
        assert any(unit.source == "THE HEADLINE HERE" for unit in store.units)
