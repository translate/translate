#
# Copyright 2005-2008,2010 Zuza Software Foundation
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
Conflict finder for Gettext PO localization files.

See: https://docs.translatehouse.org/projects/translate-toolkit/en/latest/commands/poconflicts.html
for examples and usage instructions.
"""

import os
import sys

from translate.misc import optrecurse
from translate.storage import factory, po


class ConflictOptionParser(optrecurse.RecursiveOptionParser):
    """a specialized Option Parser for the conflict tool..."""

    def setformats(self, formats, usetemplates) -> None:
        """Sets the formats and customizes the input/output option help text."""
        super().setformats(formats, usetemplates)
        # Override the input/output option help text to be more descriptive
        inputoption = optrecurse.RecursiveOption(
            "-i",
            "--input",
            dest="input",
            action="append",
            default=None,
            metavar="INPUT",
            help="read from INPUT (directory or file(s)) in po format",
        )
        inputoption.optionalswitch = True
        inputoption.required = True
        self.define_option(inputoption)
        outputoption = optrecurse.RecursiveOption(
            "-o",
            "--output",
            dest="output",
            default=None,
            metavar="OUTPUT",
            help="write to OUTPUT (directory) in po format",
        )
        outputoption.optionalswitch = True
        outputoption.required = True
        self.define_option(outputoption)

    def parse_args(self, args=None, values=None):
        """Parses the command line options, handling implicit input/output args."""
        (options, args) = optrecurse.optparse.OptionParser.parse_args(
            self, args, values
        )
        # some intelligence as to what reasonable people might give on the command line
        if args and not options.input:
            if not options.output:
                options.input = args[:-1]
                args = args[-1:]
            else:
                options.input = args
                args = []
        if args and not options.output:
            options.output = args[-1]
            args = args[:-1]
        if not options.output:
            self.error("output file is required")
        if args:
            self.error(
                "You have used an invalid combination of --input, --output and freestanding args"
            )
        if isinstance(options.input, list) and len(options.input) == 1:
            options.input = options.input[0]
        return (options, args)

    def set_usage(self, usage=None) -> None:
        """Sets the usage string - if usage not given, uses getusagestring for each option."""
        if usage is None:
            self.usage = f"%prog {' '.join(self.getusagestring(option) for option in self.option_list)}\n  %prog [options] <po-directory> <output-directory>\n  %prog [options] <po-file(s)>... <output-directory>\n\nInput is searched for PO files, output directory will contain PO files named after conflicting strings.\nBoth -i/--input and -o/--output are optional when using positional arguments."
        else:
            super().set_usage(usage)

    def recursiveprocess(self, options) -> None:
        """Recurse through directories and process files."""
        if self.isrecursive(options.input, "input") and getattr(
            options, "allowrecursiveinput", True
        ):
            if not self.isrecursive(options.output, "output"):
                self.warning("Output directory does not exist. Attempting to create")
                try:
                    os.mkdir(options.output)
                except Exception:
                    self.error(
                        optrecurse.optparse.OptionValueError(
                            "Output directory does not exist, attempt to create failed"
                        )  # ty:ignore[invalid-argument-type]
                    )
            if isinstance(options.input, list):
                inputfiles = self.recurseinputfilelist(options)
            else:
                inputfiles = self.recurseinputfiles(options)
        elif options.input:
            inputfiles = [os.path.basename(options.input)]
            options.input = os.path.dirname(options.input)
        else:
            inputfiles = [options.input]
        self.textmap = {}
        progress_bar = optrecurse.ProgressBar(options.progress, inputfiles)
        for inputpath in inputfiles:
            fullinputpath = self.getfullinputpath(options, inputpath)
            try:
                success = self.processfile(None, options, fullinputpath)
            except Exception:
                self.warning(
                    f"Error processing: input {fullinputpath}",
                    options,
                    sys.exc_info(),
                )
                success = False
            progress_bar.report_progress(inputpath, success)
        self.buildconflictmap(per_string=getattr(options, "per_string", False))
        self.outputconflicts(options)

    @staticmethod
    def clean(string, options):
        """Returns the cleaned string that contains the text to be matched."""
        if options.ignorecase:
            string = string.lower()
        for accelerator in options.accelchars:
            string = string.replace(accelerator, "")
        return string.strip()

    def processfile(self, fileprocessor, options, fullinputpath) -> bool:  # ty:ignore[incompatible-method-override]
        """Process an individual file."""
        inputfile = self.openinputfile(options, fullinputpath)
        inputfile = factory.getobject(inputfile)
        for unit in inputfile.units:
            if unit.isheader() or not unit.istranslated():
                continue
            if unit.hasplural():
                continue
            if not options.invert:
                source = self.clean(unit.source, options)
                target = self.clean(unit.target, options)
            else:
                target = self.clean(unit.source, options)
                source = self.clean(unit.target, options)
            self.textmap.setdefault(source, []).append((target, unit, fullinputpath))
        return True

    @staticmethod
    def flatten(text, joinchar):
        """Flattens text to just be words."""
        flattext = ""
        for c in text:
            if c.isalnum():
                flattext += c
            elif flattext[-1:].isalnum():
                flattext += joinchar
        return flattext.rstrip(joinchar)

    def buildconflictmap(self, *, per_string=False) -> None:
        """Work out which strings are conflicting."""
        self.conflictmap = {}
        for source, translations in self.textmap.items():
            if per_string:
                if not source:
                    continue
            elif len(self.flatten(source, " ")) <= 1:
                continue
            if len(translations) > 1:
                uniquetranslations = dict.fromkeys(
                    [target for target, unit, filename in translations]
                )
                if len(uniquetranslations) > 1:
                    self.conflictmap[source] = translations

    def grouped_conflicts(self):
        """Group conflicts by their longest word, merging simple plurals."""
        reducedmap = {}

        for source, translations in self.conflictmap.items():
            # Whitespace split only: Z-A / N/A must not reduce to "a".
            words = []
            for word in source.split():
                # Scan offsets and slice once: trimming char by char
                # copies the word each time (quadratic on long runs).
                start, end = 0, len(word)
                while start < end and not word[start].isalnum():
                    start += 1
                while end > start and not word[end - 1].isalnum():
                    end -= 1
                if start < end:
                    words.append(word[start:end])
            if words:
                words.sort(key=len)
                reducedmap.setdefault(words[-1], []).extend(translations)
        # reduce plurals
        plurals = {}
        for word in reducedmap:
            if len(word) > 1 and f"{word}s" in reducedmap:
                plurals[word] = f"{word}s"
        for word, pluralword in plurals.items():
            if word in reducedmap and pluralword in reducedmap:
                reducedmap[word].extend(reducedmap.pop(pluralword))
        return reducedmap

    def outputconflicts(self, options) -> None:
        """Saves the result of the conflict match."""
        print(
            f"{len(self.conflictmap)}/{len(self.textmap)} different strings have conflicts"
        )
        per_string = getattr(options, "per_string", False)
        conflicts = sorted(
            self.conflictmap.items() if per_string else self.grouped_conflicts().items()
        )
        # Seed with Windows reserved device names so grouped reports
        # never try to create e.g. CON.po; they get a suffix instead.
        used_stems = {
            "con",
            "prn",
            "aux",
            "nul",
            *(f"com{i}" for i in range(1, 10)),
            *(f"lpt{i}" for i in range(1, 10)),
        }
        # Next suffix to try per stem: restarting at 2 for every report
        # sharing a stem makes filename allocation quadratic.
        next_suffix = {}
        for position, (source, translations) in enumerate(conflicts, 1):
            if per_string:
                # A numeric prefix prevents collisions between similar names
                # and avoids reserved filename stems such as CON on Windows.
                stem = f"{position:04d}-{self.flatten(source[:48], '-') or 'message'}"
            else:
                # Keep hyphens; replace other unsafe characters with "_".
                # Truncate to 48 chars like --per-string; suffix on collision.
                stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in source)[
                    :48
                ]
                # Casefold: Foo/foo must not overwrite each other on
                # case-insensitive filesystems.
                suffix = next_suffix.get(stem.casefold(), 1)
                while True:
                    candidate = stem if suffix == 1 else f"{stem}-{suffix}"
                    suffix += 1
                    if candidate.casefold() not in used_stems:
                        break
                next_suffix[stem.casefold()] = suffix
                stem = candidate
                used_stems.add(stem.casefold())
            fulloutputpath = os.path.join(options.output, f"{stem}{os.extsep}po")
            conflictfile = po.pofile()
            for _target, unit, filename in translations:
                unit.othercomments.append(f"# (poconflicts) {filename}\n")
                conflictfile.units.append(unit)
            with open(fulloutputpath, "wb") as fh:
                conflictfile.serialize(fh)


def main() -> None:
    formats = {"po": ("po", None), None: ("po", None)}
    parser = ConflictOptionParser(formats)
    parser.add_option(
        "-I",
        "--ignore-case",
        dest="ignorecase",
        action="store_true",
        default=False,
        help="ignore case distinctions",
    )
    parser.add_option(
        "-v",
        "--invert",
        dest="invert",
        action="store_true",
        default=False,
        help="invert the conflicts thus extracting conflicting destination words",
    )
    parser.add_option(
        "",
        "--accelerator",
        dest="accelchars",
        default="",
        metavar="ACCELERATORS",
        help="ignores the given accelerator characters when matching",
    )
    parser.add_option(
        "--per-string",
        action="store_true",
        default=False,
        help="write a separate report for each complete conflicting string",
    )
    parser.set_usage()
    parser.description = __doc__
    parser.run()


if __name__ == "__main__":
    main()
