#
# Copyright 2006-2007 Zuza Software Foundation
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
Convert Comma-Separated Value (.csv) files to a TermBase eXchange (.tbx)
glossary file.

See: https://docs.translatehouse.org/projects/translate-toolkit/en/latest/commands/csv2tbx.html
for examples and usage instructions
"""

import csv
import re

from translate.convert import convert
from translate.misc.xml_helpers import setXMLlang
from translate.storage import csvl10n, tbx


class csv2tbx:
    """
    a class that takes translations from a .csv file and puts them in a .tbx
    file.
    """

    def __init__(self, charset=None) -> None:
        """Construct the converter..."""
        # Retained for compatibility with callers constructing this class directly.
        # Input decoding is handled by csvl10n.csvfile before conversion.
        self.charset = charset

    def convertfile(self, csvfile, sourcelanguage="en", targetlanguage="xx"):
        """
        Converts a csvfile to a tbxfile, and returns it. uses templatepo if
        given at construction.
        """
        mightbeheader = True
        self.tbxfile = tbx.tbxfile(
            sourcelanguage=sourcelanguage, targetlanguage=targetlanguage
        )
        for csvunit in csvfile.units:
            if mightbeheader:
                # ignore typical header strings...
                mightbeheader = False
                if csvunit.match_header():
                    continue
                if (
                    len(csvunit.location.strip()) == 0
                    and csvunit.source.find("Content-Type:") != -1
                ):
                    continue
            term = tbx.tbxunit.buildfromunit(csvunit)
            # buildfromunit creates detached source and target nodes with default tags.
            for node, language in zip(
                term.getlanguageNodes(), (sourcelanguage, targetlanguage), strict=False
            ):
                setXMLlang(node, language)
            # TODO: we might want to get the location or other information
            # from CSV
            self.tbxfile.addunit(term)
        return self.tbxfile


def convertcsv(
    inputfile,
    outputfile,
    templatefile,
    charset=None,
    columnorder=None,
    delimiter=None,
    sourcelanguage="en",
    targetlanguage="xx",
) -> int:
    """
    Reads in inputfile using csvl10n, converts using csv2tbx, writes to
    outputfile.
    """
    dialect = None
    if delimiter is not None:
        dialect = csv.reader((), delimiter=delimiter).dialect
    inputstore = csvl10n.csvfile(
        inputfile, fieldnames=columnorder, encoding=charset or "auto", dialect=dialect
    )
    convertor = csv2tbx()
    outputstore = convertor.convertfile(inputstore, sourcelanguage, targetlanguage)
    if len(outputstore.units) == 0:
        return 0
    outputstore.serialize(outputfile)
    return 1


def delimiter_callback(option, opt, value, parser) -> None:
    if len(value) != 1 or value in '\r\n\0"':
        parser.error(
            f"{opt} requires one character other than a newline, NUL or double quote"
        )
    setattr(parser.values, option.dest, value)


# RFC 5646 section 2.1: grandfathered tags with a single-letter primary subtag.
_GRANDFATHERED_I_TAGS = {
    "i-ami",
    "i-bnn",
    "i-default",
    "i-enochian",
    "i-hak",
    "i-klingon",
    "i-lux",
    "i-mingo",
    "i-navajo",
    "i-pwn",
    "i-tao",
    "i-tay",
    "i-tsu",
}


def _has_language_tag_shape(language: str) -> bool:
    """Check basic subtag shape, not registry membership or full BCP 47 syntax."""
    return (
        language.lower() in _GRANDFATHERED_I_TAGS
        or re.fullmatch(
            r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*|[xX](?:-[a-zA-Z0-9]{1,8})+",
            language,
        )
        is not None
    )


class TBXOptionParser(convert.ConvertOptionParser):
    def verifyoptions(self, options) -> None:
        for language in (options.sourcelanguage, options.targetlanguage):
            if not _has_language_tag_shape(language):
                self.error(f"invalid language tag: {language!r}")
        if options.sourcelanguage.lower() == options.targetlanguage.lower():
            self.error("source and target languages must differ")


def main(argv=None) -> None:
    formats = {
        ("csv", "tbx"): ("tbx", convertcsv),
        ("csv", None): ("tbx", convertcsv),
    }
    parser = TBXOptionParser(formats, usetemplates=False, description=__doc__)
    parser.add_encoding_option(
        aliases=("--charset",),
        dest="charset",
    )
    parser.add_option(
        "",
        "--columnorder",
        dest="columnorder",
        default=None,
        help="specify the order and position of columns (comment,source,target)",
    )
    parser.passthrough.append("columnorder")
    parser.add_option(
        "--delimiter",
        action="callback",
        callback=delimiter_callback,
        type="str",
        help="use a single field separator instead of automatic detection",
    )
    parser.passthrough.append("delimiter")
    parser.add_option(
        "--source-language",
        dest="sourcelanguage",
        default="en",
        metavar="LANG",
        help="set the source language code (default: en)",
    )
    parser.add_option(
        "-l",
        "--language",
        dest="targetlanguage",
        default="xx",
        metavar="LANG",
        help="set the target language code (default: xx)",
    )
    parser.passthrough.extend(["sourcelanguage", "targetlanguage"])
    parser.run(argv)


if __name__ == "__main__":
    main()
