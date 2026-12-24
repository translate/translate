#
# Copyright 2014 Zuza Software Foundation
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

"""
Takes an IDML template file and a PO file containing translations of
strings in the IDML template. It creates a new IDML file using the translations
of the PO file.
"""

import copy
from functools import partial
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree

from translate.convert import convert
from translate.misc.xml_helpers import parse_xml
from translate.storage import factory
from translate.storage.extraction_limits import ExtractionBudget
from translate.storage.idml import (
    INLINE_ELEMENTS,
    NO_TRANSLATE_ELEMENTS,
    copy_idml,
    iter_text_runs,
    open_idml,
)
from translate.storage.xml_extract.extract import ParseState, process_idml_translatable
from translate.storage.xml_extract.generate import (
    apply_translations,
    get_po_source_target_doms,
    replace_dom_text,
)
from translate.storage.xml_extract.unit_tree import XPathTree, build_unit_tree


def translate_idml(
    template, input_file, translatable_files, *, budget: ExtractionBudget | None = None
):
    def load_dom_trees(template):
        """
        Return a dict with translatable files in the template IDML package.

        The keys are the filenames inside the IDML package, and the values are
        the etrees for each of those translatable files.
        """
        idml_data = open_idml(template, budget=budget)
        return {
            filename: parse_xml(data, strip_cdata=False).getroottree()
            for filename, data in idml_data.items()
        }

    def load_unit_tree(store):
        """
        Return a dict with the translations grouped by files IDML package.

        The keys are the filenames inside the template IDML package, and the
        values are XPathTree instances for each of those files.
        """

        def extract_unit_tree(filename, root_dom_element_name):
            """
            Find the subtree in 'tree' which corresponds to the data in XML
            file 'filename'.
            """
            tree = build_unit_tree(store, filename)

            try:
                file_tree = tree.children[root_dom_element_name, 0]
            except KeyError:
                file_tree = XPathTree()

            return (filename, file_tree)

        return dict(
            extract_unit_tree(filename, "idPkg:Story")
            for filename in translatable_files
        )

    def translate_dom_trees(unit_trees, dom_trees):
        """
        Return a dict with the translated files for the IDML package.

        The keys are the filenames for the translatable files inside the
        template IDML package, and the values are etree ElementTree instances
        for each of those files.
        """

        def make_parse_state():
            return ParseState(NO_TRANSLATE_ELEMENTS, INLINE_ELEMENTS)

        for filename, dom_tree in dom_trees.items():
            for context, source, node, field in iter_text_runs(filename, dom_tree):
                target = translations.get((context, source))
                if target is not None:
                    setattr(node, field, target)

            # Legacy catalogs identify paragraphs by XPath and contain placeables.
            file_unit_tree = unit_trees[filename]
            apply_translations(
                dom_tree.getroot(),
                file_unit_tree,
                replace_dom_text(
                    make_parse_state,
                    dom_retriever=partial(
                        get_po_source_target_doms, skip_untranslated=True
                    ),
                    process_translatable=process_idml_translatable,
                ),
            )
        return dom_trees

    dom_trees = load_dom_trees(template)
    store = factory.getobject(input_file)
    translations = {
        (unit.getcontext(), unit.source): unit.target
        for unit in store.units
        if unit.getcontext()
        and not unit.isobsolete()
        and unit.istranslated()
        and unit.target.strip()
    }
    unit_trees = load_unit_tree(store)
    return translate_dom_trees(unit_trees, dom_trees)


def write_idml(
    template_zip, output_file, dom_trees, *, budget: ExtractionBudget | None = None
) -> None:
    """Write the translated IDML package."""
    if budget is not None:
        budget.check_archive(template_zip.infolist())
    with ZipFile(output_file, "w", compression=ZIP_DEFLATED) as output_zip:
        copy_idml(template_zip, output_zip, dom_trees.keys(), budget=budget)
        for filename, dom_tree in dom_trees.items():
            try:
                info = copy.copy(template_zip.getinfo(filename))
            except KeyError:
                info = filename
            output_zip.writestr(
                info,
                etree.tostring(
                    dom_tree,
                    encoding="UTF-8",
                    xml_declaration=True,
                    standalone="yes",  # ty:ignore[invalid-argument-type]
                ),
            )


def convertpo(
    input_file, output_file, template, *, budget: ExtractionBudget | None = None
) -> bool:
    """Create a translated IDML using an IDML template and a PO file."""
    with ZipFile(template, "r") as template_zip:
        translatable_files = (
            info.filename
            for info in template_zip.infolist()
            if info.filename.startswith("Stories/") and not info.is_dir()
        )
        dom_trees = translate_idml(
            template, BytesIO(input_file.read()), translatable_files, budget=budget
        )
        write_idml(template_zip, output_file, dom_trees, budget=budget)
    output_file.close()
    return True


def main(argv=None) -> None:
    formats = {
        ("po", "idml"): ("idml", convertpo),
    }
    parser = convert.ConvertOptionParser(
        formats, usetemplates=True, description=__doc__
    )
    parser.run(argv)


if __name__ == "__main__":
    main()
