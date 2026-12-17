#
# Copyright 2004-2014 Zuza Software Foundation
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

"""Convert IDML files to PO localization files."""

from translate.convert import convert
from translate.misc.xml_helpers import parse_xml
from translate.storage import factory
from translate.storage.extraction_limits import ExtractionBudget
from translate.storage.idml import iter_text_runs, open_idml


def convert_idml(
    inputfile, outputfile, template, *, budget: ExtractionBudget | None = None
) -> bool:
    """Convert an IDML package to PO."""
    store = factory.getobject(outputfile)

    for filename, data in open_idml(inputfile, budget=budget).items():
        if budget is not None:
            budget.add_xml_bytes(len(data))
            budget.count_elements(data)
        tree = parse_xml(data).getroottree()
        for context, source, _, _ in iter_text_runs(filename, tree):
            if budget is not None:
                budget.count_unit()
            unit = store.addsourceunit(source)
            unit.setcontext(context)
            unit.addlocation(filename)

    store.save()
    return True


def main(argv=None) -> None:
    formats = {
        "idml": ("po", convert_idml),
    }
    parser = convert.ConvertOptionParser(formats, description=__doc__)
    parser.run(argv)


if __name__ == "__main__":
    main()
