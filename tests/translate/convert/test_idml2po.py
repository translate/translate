import os
from zipfile import ZipFile

import pytest

from translate.convert import idml2po
from translate.storage import po
from translate.storage.base import ParseError
from translate.storage.extraction_limits import ExtractionBudget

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


def test_idml_extraction_budget_across_stories(tmp_path) -> None:
    source = tmp_path / "source.idml"
    target = tmp_path / "output.po"
    with ZipFile(source, "w") as archive:
        for index in range(2):
            archive.writestr(
                f"Stories/Story_{index}.xml",
                f"<ParagraphStyleRange><Content>Text {index}</Content></ParagraphStyleRange>",
            )

    for budget, message in (
        (ExtractionBudget(max_elements=3), "element extraction limit"),
        (ExtractionBudget(max_units=1), "unit extraction limit"),
    ):
        with target.open("wb") as output, pytest.raises(ParseError, match=message):
            idml2po.convert_idml(source, output, None, budget=budget)

    budget = ExtractionBudget(max_elements=4, max_units=2)
    with target.open("wb") as output:
        idml2po.convert_idml(source, output, None, budget=budget)
    assert (budget.elements, budget.units) == (4, 2)
    store = po.pofile.parsefile(str(target))
    assert [unit.source for unit in store.units if unit.source] == ["Text 0", "Text 1"]
