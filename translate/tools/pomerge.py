#
# Copyright 2002-2010 Zuza Software Foundation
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
Merges XLIFF and Gettext PO localization files.

Snippet file produced by e.g. :doc:`pogrep </commands/pogrep>` and updated by a
translator can be merged back into the original files.

See: https://docs.translatehouse.org/projects/translate-toolkit/en/latest/commands/pomerge.html
for examples and usage instructions.
"""

import logging

from translate.convert import convert
from translate.misc.quote import rstripeol
from translate.storage import factory, pypo
from translate.storage.poheader import poheader

logger = logging.getLogger(__name__)


def _po_merge_key(unit: pypo.pounit) -> tuple[str | None, str | None, str]:
    """Distinguish absent contexts from explicitly empty ones."""
    context = unit.getpreviouscontext() if unit.msgctxt else None
    kde_context = unit.msgidcomment if unit.msgidcomments else None
    # Gettext identifies a plural entry by its singular msgid.
    return context, kde_context, str(unit.source)


def mergestores(
    store1, store2, mergeblanks, mergefuzzy, mergecomments, keep_missing=False
):
    """Take any new translations in store2 and write them into store1."""
    if keep_missing and not (
        isinstance(store1, pypo.pofile) and isinstance(store2, pypo.pofile)
    ):
        raise ValueError("--keep-missing requires Python PO stores")
    po_units = {}
    if keep_missing:
        for unit in store1.units:
            if unit.isheader() or unit.isblank():
                continue
            key = _po_merge_key(unit)
            # A message can return to the template alongside its archived copy.
            if key not in po_units or not unit.isobsolete():
                po_units[key] = unit
    obsolete = {}
    for unit2 in store2.units:
        if unit2.isheader():
            if isinstance(store1, poheader):
                store1.mergeheaders(store2)
            continue
        unit1 = (
            po_units.get(_po_merge_key(unit2))
            if keep_missing
            else store1.findid(unit2.getid())
        )
        # Falling back to the source could overwrite a different PO context.
        if unit1 is None and not keep_missing:
            unit1 = store1.findunit(unit2.source)
        if unit1 is None and keep_missing:
            targets = unit2.target.strings if unit2.hasplural() else [unit2.target]
            if not any(text.strip() for text in targets) or (
                not mergefuzzy and unit2.isfuzzy()
            ):
                continue
            key = _po_merge_key(unit2)
            if key not in obsolete or not unit2.isobsolete():
                obsolete[key] = unit2
        elif unit1 is None:
            logger.error("The template does not contain the following unit:\n%s", unit2)
        else:
            if not mergeblanks and len(unit2.target.strip()) == 0:
                continue
            if not mergefuzzy and unit2.isfuzzy():
                continue
            if keep_missing and mergecomments and unit2.msgidcomments:
                # Equal KDE contexts can wrap differently after a round trip.
                # Align the fragments so merge() won't append them as new comments.
                unit1.msgidcomments = unit2.msgidcomments.copy()
            unit1.merge(unit2, overwrite=True, comments=mergecomments)
    # Appending invalidates the template's index, so finish lookups first.
    for unit2 in obsolete.values():
        missing = store1.UnitClass(unit2.source)
        # KDE metadata embedded in the source must survive either comment policy.
        missing.msgctxt = unit2.msgctxt.copy()
        missing.msgidcomments = unit2.msgidcomments.copy()
        missing.msgid_pluralcomments = unit2.msgid_pluralcomments.copy()
        missing.merge(unit2, overwrite=True, comments=mergecomments)
        missing.makeobsolete()
        # Detached units use LF, including for comments kept on obsolete entries.
        for comments in (missing.othercomments, missing.typecomments):
            comments[:] = [rstripeol(line) + store1.newline for line in comments]
        store1.addunit(missing)
    return store1


def str2bool(option: str) -> bool:
    """
    Convert a string value to boolean.

    :param option: yes, true, 1, no, false, 0

    """
    option = option.lower()
    if option in {"yes", "true", "1"}:
        return True
    if option in {"no", "false", "0"}:
        return False
    raise ValueError(f"invalid boolean value: {option!r}")


def mergestore(
    inputfile,
    outputfile,
    templatefile,
    mergeblanks="no",
    mergefuzzy="no",
    mergecomments="yes",
    keep_missing=False,
) -> int:
    try:
        mergecomments = str2bool(mergecomments)
    except ValueError as error:
        raise ValueError(f"invalid mergecomments value: {mergecomments!r}") from error
    try:
        mergeblanks = str2bool(mergeblanks)
    except ValueError as error:
        raise ValueError(f"invalid mergeblanks value: {mergeblanks!r}") from error
    try:
        mergefuzzy = str2bool(mergefuzzy)
    except ValueError as error:
        raise ValueError(f"invalid mergefuzzy value: {mergefuzzy!r}") from error
    # libgettextpo omits obsolete plurals when the first translation is empty.
    classes = {"po": pypo.pofile, "pot": pypo.pofile} if keep_missing else None
    inputstore = factory.getobject(inputfile, classes=classes)
    if templatefile is None:
        # just merge nothing
        templatestore = type(inputstore)()
    else:
        templatestore = factory.getobject(templatefile, classes=classes)
    outputstore = mergestores(
        templatestore, inputstore, mergeblanks, mergefuzzy, mergecomments, keep_missing
    )
    if outputstore.isempty() and not (
        keep_missing and any(unit.isobsolete() for unit in outputstore.units)
    ):
        return 0
    outputstore.serialize(outputfile)
    return 1


def main() -> None:
    formats = {
        ("po", "po"): ("po", mergestore),
        ("po", "pot"): ("po", mergestore),
        ("pot", "po"): ("po", mergestore),
        ("pot", "pot"): ("pot", mergestore),
        "po": ("po", mergestore),
        "pot": ("po", mergestore),
        ("xlf", "po"): ("po", mergestore),
        ("xlf", "pot"): ("po", mergestore),
        ("xlf", "xlf"): ("xlf", mergestore),
        ("po", "xlf"): ("xlf", mergestore),
        ("xliff", "po"): ("po", mergestore),
        ("xliff", "pot"): ("po", mergestore),
        ("xliff", "xliff"): ("xliff", mergestore),
        ("po", "xliff"): ("xliff", mergestore),
    }
    mergeblanksoption = convert.optparse.Option(
        "",
        "--mergeblanks",
        dest="mergeblanks",
        action="store",
        default="yes",
        help="whether to overwrite existing translations with blank translations (yes/no). Default is yes.",
    )
    mergefuzzyoption = convert.optparse.Option(
        "",
        "--mergefuzzy",
        dest="mergefuzzy",
        action="store",
        default="yes",
        help="whether to consider fuzzy translations from input (yes/no). Default is yes.",
    )
    mergecommentsoption = convert.optparse.Option(
        "",
        "--mergecomments",
        dest="mergecomments",
        action="store",
        default="yes",
        help="whether to merge comments as well as translations (yes/no). Default is yes.",
    )
    parser = convert.ConvertOptionParser(
        formats, usetemplates=True, description=__doc__
    )
    parser.add_option(mergeblanksoption)
    parser.passthrough.append("mergeblanks")
    parser.add_option(mergefuzzyoption)
    parser.passthrough.append("mergefuzzy")
    parser.add_option(mergecommentsoption)
    parser.passthrough.append("mergecomments")
    parser.add_option(
        "--keep-missing",
        action="store_true",
        default=False,
        help="keep translations missing from the PO template as obsolete messages",
    )
    parser.passthrough.append("keep_missing")
    parser.run()


if __name__ == "__main__":
    main()
