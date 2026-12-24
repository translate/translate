#
# Copyright 2004-2006 Zuza Software Foundation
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
Convert Gettext PO localization files to Qt Linguist (.ts) files.

See: https://docs.translatehouse.org/projects/translate-toolkit/en/latest/commands/ts2po.html
for examples and usage instructions.
"""

from translate.convert import convert
from translate.misc.multistring import multistring
from translate.storage import po, ts2


class po2ts:
    @staticmethod
    def _merge_plural_forms(singular, plural):
        """
        Merge singular and plural forms into (s) notation for TS format.

        For example: "item" and "items" becomes "item(s)"
                     "day ago" and "days ago" becomes "day(s) ago"
        Returns the merged form if possible, otherwise returns the plural form.

        Note: This is necessary because the Qt Linguist TS format does not support
        separate singular and plural source forms like Gettext PO does. As a result,
        we merge the forms into a single string using (s) notation where possible.
        """
        if not singular or not plural:
            return plural or singular

        # Try to find where they differ
        min_len = min(len(singular), len(plural))

        # Find the first difference
        first_diff = min_len
        for i in range(min_len):
            if singular[i] != plural[i]:
                first_diff = i
                break

        # If they're identical up to the end of the shorter string
        if first_diff == min_len:
            # Check if plural is just singular + 's'
            if len(plural) == len(singular) + 1 and plural == f"{singular}s":
                return f"{singular}(s)"
            # Check if plural is just singular + 'es'
            if len(plural) == len(singular) + 2 and plural == f"{singular}es":
                return f"{singular}(es)"
        # They differ somewhere in the middle
        # Check if the difference is just an 's' insertion
        # e.g., "day ago" vs "days ago"
        elif (
            len(plural) == len(singular) + 1
            and singular[:first_diff] == plural[:first_diff]
            and plural[first_diff] == "s"
            and singular[first_diff:] == plural[first_diff + 1 :]
        ):
            return f"{plural[:first_diff]}(s){plural[first_diff + 1 :]}"

        # If we can't merge intelligently, return the plural form
        return plural

    @staticmethod
    def convertstore(inputstore, outputfile, templatefile=None, context=None) -> None:
        """Converts a .po file to .ts format (using a template .ts file if given)."""
        tsfile = ts2.tsfile() if templatefile is None else ts2.tsfile(templatefile)
        # Messages already in the template get the translation in place;
        # adding them again would leave the untranslated copy first. The key
        # matches the msgctxt ts2po writes: the disambiguation, else the id.
        template_units = {}
        for unit in tsfile.units:
            key = (
                unit.getcontextname(),
                unit.source,
                unit._get_disambiguation() or unit.xmlelement.get("id", ""),
            )
            template_units.setdefault(key, []).append(unit)
        for inputunit in inputstore.units:
            if inputunit.isheader() or inputunit.isblank():
                continue
            source = inputunit.source
            # For plural forms, merge singular and plural into (s) notation
            if inputunit.hasplural() and isinstance(source, multistring):
                if len(source.strings) > 1:
                    singular = source.strings[0]
                    plural = source.strings[1]
                    source = po2ts._merge_plural_forms(singular, plural)
                elif len(source.strings) == 1:
                    source = source.strings[0]
                # If strings is empty, source remains as multistring (will be handled by tsunit)
            translation = inputunit.target
            developer_comments = inputunit.getnotes("developer")
            developer_comment_lines = developer_comments.splitlines()
            is_obsolete = "(obsolete)" in developer_comment_lines
            developer_comments = "\n".join(
                line for line in developer_comment_lines if line != "(obsolete)"
            )
            translator_comments = inputunit.getnotes("translator")
            locations = inputunit.getlocations()
            # If there are no locations, we still need to add the unit
            # Use the provided context or an empty string as default
            if not locations:
                locations = [""]
            for sourcelocation in locations:
                if context is None:
                    if sourcelocation and "#" in sourcelocation:
                        contextname = sourcelocation[: sourcelocation.find("#")]
                    elif sourcelocation:
                        contextname = sourcelocation
                    else:
                        # No location and no context provided, use empty string
                        contextname = ""
                else:
                    contextname = context
                # ts2po --duplicates=merge writes one PO unit for messages that
                # are repeated in the template, so fill every one of them.
                matches = template_units.get(
                    (contextname, source, inputunit.getcontext())
                )
                if matches:
                    for tsunit in matches:
                        tsunit.target = translation
                        if developer_comments:
                            tsunit.addnote(
                                developer_comments,
                                origin="developer",
                                position="replace",
                            )
                        if translator_comments:
                            tsunit.addnote(
                                translator_comments,
                                origin="translator",
                                position="replace",
                            )
                        if is_obsolete:
                            tsunit.set_state_n(tsunit.S_OBSOLETE)
                        else:
                            tsunit.markfuzzy(not inputunit.istranslated())
                    continue
                tsunit = ts2.tsunit(source)
                tsunit.target = translation
                tsunit._set_disambiguation(inputunit.getcontext())
                if developer_comments:
                    tsunit.addnote(developer_comments, origin="developer")
                if translator_comments:
                    tsunit.addnote(translator_comments, origin="translator")
                if is_obsolete:
                    tsunit.set_state_n(tsunit.S_OBSOLETE)
                elif not inputunit.istranslated():
                    tsunit.markfuzzy()
                tsfile.addunit(tsunit, True, contextname, createifmissing=True)
        tsfile.serialize(outputfile)


def convertpo(inputfile, outputfile, templatefile, context) -> int:
    """Reads in stdin using fromfileclass, converts using convertorclass, writes to stdout."""
    inputstore = po.pofile(inputfile)
    if inputstore.isempty():
        return 0
    convertor = po2ts()
    convertor.convertstore(inputstore, outputfile, templatefile, context)
    return 1


def main(argv=None) -> None:
    formats = {"po": ("ts", convertpo), ("po", "ts"): ("ts", convertpo)}
    parser = convert.ConvertOptionParser(
        formats, usepots=False, usetemplates=True, description=__doc__
    )
    parser.add_option(
        "-c",
        "--context",
        dest="context",
        default=None,
        help="use supplied context instead of the one in the .po file comment",
    )
    parser.passthrough.append("context")
    parser.run(argv)


if __name__ == "__main__":
    main()
