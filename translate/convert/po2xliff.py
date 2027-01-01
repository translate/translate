#
# Copyright 2005, 2006 Zuza Software Foundation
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
Convert Gettext PO localization files to XLIFF localization files.

See: https://docs.translatehouse.org/projects/translate-toolkit/en/latest/commands/xliff2po.html
for examples and usage instructions.
"""

from translate.convert import convert
from translate.misc.multistring import multistring
from translate.storage import po, poxliff


class po2xliff:
    @staticmethod
    def _string_list(value):
        if isinstance(value, multistring):
            return value.strings
        return [value]

    def addalttrans(self, unit, alternative) -> None:
        """Add an alternate translation, preserving plural alternatives when possible."""
        sources = self._string_list(alternative.source)
        targets = self._string_list(alternative.target)
        context = alternative.getcontext()
        if unit.hasplural():
            for index, source in enumerate(sources[: len(unit.units)]):
                target = targets[index] if index < len(targets) else targets[-1]
                unit.units[index].addalttrans(
                    target, origin="previous", sourcetxt=source, context=context
                )
            return
        for index, source in enumerate(sources):
            target = targets[index] if index < len(targets) else targets[-1]
            unit.addalttrans(
                target, origin="previous", sourcetxt=source, context=context
            )

    def convertunit(self, outputstore, inputunit, filename):
        """Creates a transunit node."""
        source = inputunit.source
        target = inputunit.target
        if inputunit.isheader():
            unit = outputstore.addheaderunit(target, filename)
        else:
            unit = outputstore.addsourceunit(source, filename, True)
            unit.target = target
            # Explicitly marking the fuzzy state will ensure that normal (translated)
            # units in the PO file end up as approved in the XLIFF file.
            if target:
                unit.markfuzzy(inputunit.isfuzzy())
            else:
                unit.markapproved(False)

            # Handle #: location comments
            for location in inputunit.getlocations():
                unit.createcontextgroup(
                    "po-reference", self.contextlist(location), purpose="location"
                )

            # Handle msgctxt. getcontext() also returns KDE-style msgid
            # comments, which are not a context, so read the msgctxt itself.
            context = inputunit.getpreviouscontext()
            if context:
                unit.createcontextgroup(
                    "po-msgctxt", [("x-po-msgctxt", context)], purpose="information"
                )

            # Handle #. automatic comments
            comment = inputunit.getnotes("developer")
            if comment:
                unit.createcontextgroup(
                    "po-entry", [("x-po-autocomment", comment)], purpose="information"
                )
                unit.addnote(comment, origin="developer")

            # TODO: x-format, etc.

        # Handle # other comments
        comment = inputunit.getnotes("translator")
        if comment:
            unit.createcontextgroup(
                "po-entry", [("x-po-trancomment", comment)], purpose="information"
            )
            unit.addnote(comment, origin="po-translator")

        # Handle the previous msgid and msgctxt last: the XLIFF 1.1 schema
        # puts alt-trans after every context-group and note, so the
        # alternatives cannot be written before the groups above.
        if not inputunit.isheader():
            for alternative in inputunit.getalttrans():
                self.addalttrans(unit, alternative)

        return unit

    @staticmethod
    def contextlist(location):
        sourcefile, linenumber = location, None
        if ":" in location:
            head, tail = location.rsplit(":", 1)
            if head and tail.isdigit():
                sourcefile, linenumber = head, tail
        contexts = [("sourcefile", sourcefile)]
        if linenumber:
            contexts.append(("linenumber", linenumber))
        return contexts

    def convertstore(self, inputstore, templatefile=None, **kwargs):
        """Converts a .po file to .xlf format."""
        if not kwargs.get("targetlanguage"):
            kwargs["targetlanguage"] = inputstore.parseheader().get("Language")
        if templatefile is None:
            outputstore = poxliff.PoXliffFile(**kwargs)
        else:
            outputstore = poxliff.PoXliffFile(templatefile, **kwargs)
        filename = inputstore.filename
        for inputunit in inputstore.units:
            if inputunit.isblank():
                continue
            self.convertunit(outputstore, inputunit, filename)
        return bytes(outputstore)


def convertpo(inputfile, outputfile, templatefile) -> int:
    """Reads in stdin using fromfileclass, converts using convertorclass, writes to stdout."""
    inputstore = po.pofile(inputfile)
    if inputstore.isempty():
        return 0
    convertor = po2xliff()
    outputstring = convertor.convertstore(inputstore, templatefile)
    outputfile.write(outputstring)
    return 1


def main(argv=None) -> None:
    formats = (
        ("po", ("xlf", convertpo)),
        (("po", "xlf"), ("xlf", convertpo)),
        ("po", ("xliff", convertpo)),
        (("po", "xliff"), ("xliff", convertpo)),
    )
    parser = convert.ConvertOptionParser(
        formats, usetemplates=True, description=__doc__
    )
    parser.run(argv)


if __name__ == "__main__":
    main()
