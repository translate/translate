#
# Copyright 2002-2006 Zuza Software Foundation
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
classes that hold units of comma-separated values (.csv) files (csvunit)
or entire files (csvfile) for use with localisation.
"""

from __future__ import annotations

import csv

# csv.get_dialect() returns the C dialect type, which csv does not re-export.
from _csv import Dialect as RegisteredDialect  # ruff: ignore[import-private-name]
from io import StringIO
from typing import TypeAlias

from translate.storage import base

Dialect: TypeAlias = str | type[csv.Dialect] | csv.Dialect | RegisteredDialect


class DefaultDialect(csv.excel):
    skipinitialspace = True
    quoting = csv.QUOTE_ALL


csv.register_dialect("default", DefaultDialect)


class csvunit(base.TranslationUnit):
    spreadsheetescapes = {"+", "-", "=", "@"}

    def __init__(self, source=None) -> None:
        super().__init__(source)
        self.location = ""
        self.source = source or ""
        self.target = ""
        self.id = ""
        self.fuzzy = "False"
        self.developer_comments = ""
        self.translator_comments = ""
        self.context = ""

    def getid(self):
        if self.id:
            return self.id

        result = self.source
        context = self.context
        if context:
            result = f"{context}\04{result}"

        return result

    def setid(self, value) -> None:
        self._invalidate_store_indexes()
        self.id = value

    def getlocations(self):
        # FIXME: do we need to support more than one location
        return [self.location]

    def addlocation(self, location) -> None:
        self.location = location

    def getcontext(self):
        return self.context

    def setcontext(self, value) -> None:  # ty:ignore[lost-keyword-for-regular-parameter]
        self._invalidate_store_indexes()
        self.context = value

    def getnotes(self, origin=None):
        if origin is None:
            result = self.translator_comments
            if self.developer_comments:
                if result:
                    result += f"\n{self.developer_comments}"
                else:
                    result = self.developer_comments
            return result
        if origin == "translator":
            return self.translator_comments
        if origin in {"programmer", "developer", "source code"}:
            return self.developer_comments
        raise ValueError("Comment type not valid")

    def addnote(self, text, origin=None, position="append") -> None:
        if origin in {"programmer", "developer", "source code"}:
            if position == "append" and self.developer_comments:
                self.developer_comments += f"\n{text}"
            elif position == "prepend" and self.developer_comments:
                self.developer_comments = f"{text}\n{self.developer_comments}"
            else:
                self.developer_comments = text
        elif position == "append" and self.translator_comments:
            self.translator_comments += f"\n{text}"
        elif position == "prepend" and self.translator_comments:
            self.translator_comments = f"{self.translator_comments}\n{text}"
        else:
            self.translator_comments = text

    def removenotes(self, origin=None) -> None:
        self.translator_comments = ""

    def isfuzzy(self):
        return self.fuzzy.lower() in {"1", "x", "true", "yes", "fuzzy"}

    def markfuzzy(self, value=True) -> None:
        if value:
            self.fuzzy = "True"
        else:
            self.fuzzy = "False"

    def match_header(self):
        """See if unit might be a header."""
        some_value = False
        for key, value in self.todict().items():
            if value:
                some_value = True
            if key.lower() != "fuzzy" and value and key.lower() != value.lower():
                return False
        return some_value

    def add_spreadsheet_escape(self, value):
        """Add a spreadsheet escape to a string when it starts like a formula."""
        if isinstance(value, str) and value[:1] in self.spreadsheetescapes:
            return f"'{value}"
        return value

    def fromdict(self, cedict, encoding="utf-8") -> None:
        for key, value in cedict.items():
            rkey = fieldname_map.get(key, key)
            if value is None or key is None or key == EXTRA_KEY:
                continue
            if rkey == "id":
                self.id = value
            elif rkey == "source":
                self.source = value
            elif rkey == "target":
                self.target = value
            elif rkey == "location":
                self.location = value
            elif rkey == "fuzzy":
                self.fuzzy = value
            elif rkey == "context":
                self.context = value
            elif rkey == "translator_comments":
                self.translator_comments = value
            elif rkey == "developer_comments":
                self.developer_comments = value

    def todict(self, **kwargs):
        # FIXME: use apis?
        def maybe_escape(value):
            if kwargs.get("escape_formulas"):
                return self.add_spreadsheet_escape(value)
            return value

        return {
            "location": maybe_escape(self.location),
            "source": maybe_escape(self.source),
            "target": maybe_escape(self.target),
            "id": maybe_escape(self.id),
            "fuzzy": str(self.fuzzy),
            "context": maybe_escape(self.context),
            "translator_comments": maybe_escape(self.translator_comments),
            "developer_comments": maybe_escape(self.developer_comments),
        }

    def __str__(self) -> str:
        return str(self.todict())


fieldname_map = {
    "original": "source",
    "untranslated": "source",
    "translated": "target",
    "translation": "target",
    "identified": "id",
    "key": "id",
    "label": "id",
    "translator comments": "translator_comments",
    "notes": "translator_comments",
    "developer comments": "developer_comments",
    "state": "fuzzy",
}


EXTRA_KEY = "__CSVL10N__EXTRA__"


def try_dialects(
    inputfile: StringIO,
    fieldnames: list[str] | None,
    dialect: Dialect,
    has_header: bool = False,
    *,
    allow_fallback: bool = True,
) -> csv.DictReader:
    """
    Create a CSV DictReader with the appropriate dialect.

    Args:
        inputfile: CSV file to read
        fieldnames: Field names to use, or None to use first row
        dialect: CSV dialect to use
        has_header: Whether file has a header row
        allow_fallback: Whether to try another dialect after a dialect error

    """
    # If file has a header row, pass None to DictReader to use the first row as field names
    # Otherwise, pass explicit fieldnames
    fieldnames_param = None if has_header else fieldnames

    try:
        inputfile.seek(0)
        return csv.DictReader(
            inputfile, fieldnames=fieldnames_param, dialect=dialect, restkey=EXTRA_KEY
        )
    except csv.Error:
        if not allow_fallback:
            raise
        try:
            inputfile.seek(0)
            return csv.DictReader(
                inputfile,
                fieldnames=fieldnames_param,
                dialect="default",
                restkey=EXTRA_KEY,
            )
        except csv.Error:
            inputfile.seek(0)
            return csv.DictReader(
                inputfile,
                fieldnames=fieldnames_param,
                dialect="excel",
                restkey=EXTRA_KEY,
            )


def valid_fieldnames(fieldnames: list[str]) -> bool:
    """
    Check if fieldnames are valid.

    For bilingual CSV files, at least one field should be identified as "source".
    For monolingual CSV files, we accept files with "id", "context", or "target"
    fields without requiring a "source" field.
    """
    # Check if we have a source field (bilingual CSV)
    has_source = any(
        fieldname == "source" or fieldname_map.get(fieldname) == "source"
        for fieldname in fieldnames
    )
    if has_source:
        return True

    # Check if we have id, context, or target fields (monolingual CSV)
    monolingual_fields = {"id", "context", "target"}
    mapped_fields = {
        fieldname_map.get(fieldname, fieldname) for fieldname in fieldnames
    }
    return bool(monolingual_fields & mapped_fields)


def detect_header(
    inputfile: StringIO,
    dialect: Dialect,
    fieldnames: list[str],
    *,
    allow_fallback: bool = True,
) -> tuple[list[str], bool]:
    """
    Test if file has a header or not.

    Args:
        inputfile: CSV file to read
        dialect: CSV dialect to use
        fieldnames: Default field names if no header found
        allow_fallback: Whether to try another dialect after a dialect error

    Returns:
        Tuple of (fieldnames, has_header) where has_header is True
        if the first row is a valid header.

    """
    try:
        reader = csv.reader(inputfile, dialect)
    except csv.Error:
        if not allow_fallback:
            raise
        try:
            inputfile.seek(0)
            reader = csv.reader(inputfile, "default")
        except csv.Error:
            inputfile.seek(0)
            reader = csv.reader(inputfile, "excel")

    header = next(reader)
    columncount = max(len(header), 3)
    if valid_fieldnames(header):
        return header, True
    return fieldnames[:columncount], False


class csvfile(base.TranslationStore):
    """
    This class represents a .csv file with various lines.  The default
    format contains three columns: location, source, target.
    """

    UnitClass = csvunit
    Name = "Comma Separated Value"
    Mimetypes = ["text/comma-separated-values", "text/csv"]
    Extensions = ["csv"]

    def __init__(
        self,
        inputfile=None,
        fieldnames=None,
        encoding="auto",
        escape_formulas=False,
        *,
        dialect: Dialect | None = None,
        has_header: bool | None = None,
    ) -> None:
        super().__init__(encoding=encoding)
        if not fieldnames:
            self.fieldnames = [
                "location",
                "source",
                "target",
                "id",
                "fuzzy",
                "context",
                "translator_comments",
                "developer_comments",
            ]
        else:
            self.fieldnames = fieldnames
        self.filename = getattr(inputfile, "name", "")
        self._configured_dialect = dialect
        self._configured_has_header = has_header
        self._write_header = has_header is not False
        self.dialect: Dialect = "default" if dialect is None else dialect
        self.escape_formulas = escape_formulas
        self._automatic_encoding = encoding == "auto"
        if inputfile is not None:
            csvsrc = inputfile.read()
            inputfile.close()
            self.parse(csvsrc)

    def parse(  # ty:ignore[lost-keyword-for-regular-parameter]
        self,
        csvsrc,
        sample_length: int | None = 1024,
        *,
        dialect: Dialect | None = None,
        has_header: bool | None = None,
    ) -> None:
        """Parse CSV with an optional fixed dialect and header policy."""
        if dialect is None:
            dialect = self._configured_dialect
        if dialect is not None:
            # Validate the dialect before changing the store's active settings.
            csv.reader((), dialect)
        if has_header is None:
            has_header = self._configured_has_header
        if self._encoding == "auto":
            self._automatic_encoding = True
            text, encoding = self.detect_encoding(
                csvsrc, default_encodings=["utf-8", "utf-16"]
            )
            if text is None:
                raise ValueError("Could not detect encoding!")
            self.encoding = encoding or "utf-8"
        else:
            self._automatic_encoding = False
            text = csvsrc.decode(self.encoding)

        if dialect is not None:
            self.dialect = dialect
        else:
            sample = text[:sample_length] if sample_length else text
            try:
                sniffed_dialect = csv.Sniffer().sniff(sample)
            except csv.Error:
                self.dialect = "default"
            else:
                if sniffed_dialect.quoting == csv.QUOTE_MINIMAL:
                    # HACKISH: most probably a default, not real detection
                    sniffed_dialect.quoting = csv.QUOTE_ALL
                    sniffed_dialect.doublequote = True
                elif sniffed_dialect.quoting == csv.QUOTE_NONNUMERIC:
                    # QUOTE_NONNUMERIC causes csv.reader to convert unquoted values to floats
                    # which fails for non-numeric strings like header names
                    sniffed_dialect.quoting = csv.QUOTE_ALL
                    sniffed_dialect.doublequote = True
                # Add delimiter for single value CSV where none is present or is obviously invalid
                if not sniffed_dialect.delimiter or sniffed_dialect.delimiter in {
                    '"',
                    "\r",
                    "\n",
                }:
                    sniffed_dialect.delimiter = ","
                self.dialect = sniffed_dialect

        inputfile = StringIO(text, newline="")
        detected_header = False
        if has_header is None:
            try:
                fieldnames, detected_header = detect_header(
                    inputfile,
                    self.dialect,
                    self.fieldnames,
                    allow_fallback=dialect is None,
                )
                self.fieldnames = fieldnames
            except csv.Error:
                if dialect is not None:
                    raise

        reader = try_dialects(
            inputfile,
            self.fieldnames,
            self.dialect,
            detected_header if has_header is None else has_header,
            allow_fallback=dialect is None,
        )
        if has_header is True:
            header = reader.fieldnames
            if header is None:
                raise csv.Error("CSV header is missing")
            self.fieldnames = list(header)
        self._write_header = has_header is not False

        first_row = True
        for row in reader:
            newce = self.UnitClass()
            newce.fromdict(row)
            newce._line_number = reader.line_num
            if has_header is not None or not first_row or not newce.match_header():
                self.addunit(newce)
            first_row = False

    def serialize(self, out) -> None:
        """Write to file."""
        source = self.getoutput()
        try:
            output = source.encode(self.encoding)
        except UnicodeEncodeError:
            reraise = True
            if self._automatic_encoding:
                # Try fallback to utf-8
                try:
                    output = source.encode("utf-8")
                except UnicodeEncodeError:
                    pass
                else:
                    self.encoding = "utf-8"
                    reraise = False
            if reraise:
                # Raise the original exception
                raise

        out.write(output)

    def getoutput(self):
        output = StringIO()
        writer = csv.DictWriter(
            output, self.fieldnames, extrasaction="ignore", dialect=self.dialect
        )
        if self._write_header:
            writer.writeheader()
        for ce in self.units:
            writer.writerow(ce.todict(escape_formulas=self.escape_formulas))
        return output.getvalue()
