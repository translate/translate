
.. _csv2po:
.. _po2csv:

csv2po
******

Convert between CSV (Comma Separated Value) files and the PO format.  This is
useful for those translators who can only use a Spreadsheet, a modern
spreadsheet can open CSV files for editing.  It is also useful if you have
other data such as translation memory in CSV format and you wish to use it with
your PO translations.

If you are starting out with your own CSV files (not created by po2csv), take
note of the assumptions of the column layout explained below.

.. _csv2po#usage:

Usage
=====

::

  csv2po [options] <csv> <po>
  po2csv [options] <po> <csv>

Where:

+--------+----------------------------------------------+
| <csv>  | is a file or directory containing CSV files  |
+--------+----------------------------------------------+
| <po>   | is a file or directory containing PO files   |
+--------+----------------------------------------------+

Options (csv2po):

--version             show program's version number and exit
-h, --help            show this help message and exit
--manpage             output a manpage based on the help
--progress=PROGRESS    show progress as: :doc:`dots, none, bar, names, verbose <option_progress>`
--errorlevel=ERRORLEVEL
                      show errorlevel as: :doc:`none, message, exception,
                      traceback <option_errorlevel>`
-i INPUT, --input=INPUT     read from INPUT in csv format
-x EXCLUDE, --exclude=EXCLUDE    exclude names matching EXCLUDE from input paths
-o OUTPUT, --output=OUTPUT   write to OUTPUT in po, pot formats
-t TEMPLATE, --template=TEMPLATE   read from TEMPLATE in po, pot, pot formats
-S, --timestamp       skip conversion if the output file has newer timestamp
-P, --pot             output PO Templates (.pot) rather than PO files (.po)
--encoding=ENCODING, --charset=ENCODING
                      override the encoding of the input file
--columnorder=COLUMNORDER   specify the order and position of columns (location,source,target,context)
--duplicates=DUPLICATESTYLE
                      what to do with duplicate strings (identical source
                      text): :doc:`merge, msgctxt <option_duplicates>`
                      (default: 'msgctxt')


Options (po2csv):

--version             show program's version number and exit
-h, --help            show this help message and exit
--manpage             output a manpage based on the help
--progress=PROGRESS    show progress as: :doc:`dots, none, bar, names, verbose <option_progress>`
--errorlevel=ERRORLEVEL
                      show errorlevel as: :doc:`none, message, exception,
                      traceback <option_errorlevel>`
-i INPUT, --input=INPUT    read from INPUT in po, pot formats
-x EXCLUDE, --exclude=EXCLUDE   exclude names matching EXCLUDE from input paths
-o OUTPUT, --output=OUTPUT   write to OUTPUT in csv format
-S, --timestamp       skip conversion if the output file has newer timestamp
--columnorder=COLUMNORDER    specify the order and position of columns (location,source,target,context)


.. _csv2po#csv_file_layout:

CSV file layout
===============

The resultant CSV file has the following layout

+--------+-----------------+---------------------------------------------+
| Column | Data            | Description                                 |
+========+=================+=============================================+
|  A     | Location        | All the PO #: location comments.  These are |
|        |                 | needed to reconstruct or merge the CSV back |
|        |                 | into the PO file                            |
+--------+-----------------+---------------------------------------------+
|  B     | Source Language | The msgid or source string                  |
+--------+-----------------+---------------------------------------------+
|  C     | Target Language | The msgstr or target language               |
+--------+-----------------+---------------------------------------------+

The layout can be customized by ``--columnorder``, you can add, or remove columns using that as well, for example ``--columnorder=context,source,target``.

.. _csv2po#examples:

Examples
========

These examples demonstrate the use of csv2po::

  po2csv -P pot csv

We use the :opt:`-P` option to recognise POT files found in *pot* and convert
them to CSV files placed in *csv*::

  csv2po csv po

Convert CSV files in *csv* to PO files placed in *po*::

  csv2po --charset=windows-1250 -t pot csv po

User working on Windows will often return files encoded in everything but
Unicode.  In this case we convert CSV files found in *csv* from *windows-1250*
to UTF-8 and place the correctly encoded files in *po*.  We use the templates
found in *pot* to ensure that we preserve formatting and other data.  Note that
UTF-8 is the only available destination encoding.

::

  csv2po --columnorder=location,target,source fr.csv fr.po

In case the CSV file has the columns in a different order you may use
``--columnorder``.

Importing a spreadsheet with custom headings
--------------------------------------------

A first row with custom headings is treated as a data row. If a spreadsheet
uses its own column names, select the columns you need and write them under
the standard CSV headings before converting.

Download the `sample Japanese order CSV
<https://spreadsheettoapp.ai/examples/japanese-order-csv/orders-cp932.csv>`_.
Spreadsheet to App publishes this synthetic fixture for its CSV Viewer.
The file's SHA-256 is
``277c5dd81c3f45de09999fe241a072ba944d58a2b2550bafab5b580f7fb4e3f6``.
It uses CP932 and contains a memo with a comma, a memo with a line break, and
the character ``髙``. This example extracts the memos as source strings and uses
each order ID as a context. The target fields start empty:

.. code-block:: python

   import csv

   with (
       open("orders-cp932.csv", encoding="cp932", newline="") as source,
       open("messages.csv", "w", encoding="utf-8", newline="") as messages,
   ):
       writer = csv.writer(messages)
       writer.writerow(("context", "source", "target"))
       for row in csv.DictReader(source):
           writer.writerow((row["注文ID"], row["メモ"], ""))

Convert the prepared CSV into a translation template::

  csv2po --pot messages.csv messages.pot

The resulting template has four messages plus the Gettext header. Contexts
``0007`` and ``7`` are distinct, and the memo for ``0102`` contains the original
line break.


To review an English-to-Persian translation, export the PO file as CSV::

  po2csv fa.po review.csv

Open ``review.csv`` in a CSV viewer. Compare the ``source`` and ``target``
columns. For example, if the source contains ``£175.50`` and the target
contains ``£۱۵۷٫۵۰`` (£157.50), the amount has changed. Use the
``location`` column to find the source reference in ``fa.po`` and correct
the translation there.

.. _csv2po#bugs:

Bugs
====

* Translation comments #[space] and KDE comments _: are not available in CSV
  mode which effects the translators effectiveness
* Locations #: that are not conformant to PO (i.e. have spaces) will get messed
  up by PO tools.
