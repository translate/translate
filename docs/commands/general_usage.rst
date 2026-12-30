
.. _general_usage:

General Usage
*************

The tools follow a general usage convention which is helpful to understand.

.. _general_usage#input_&_output:

Input & Output
==============

The last two arguments of your command are the input and output
files/directories::

  moz2po <input> <output>

You can of course still use the :opt:`-i` and :opt:`-o` options which allows
you to reorder commands ::

  moz2po -o <output> -i <input>

Standard input
--------------

Use ``-`` in place of the input filename to read from a pipe. For example::

  cat messages.json | json2po - messages.po
  cat messages.yaml | yaml2po - messages.po

A converter can infer the input format when it accepts a single concrete
format. A converter with several input formats needs an explicit rule for
standard input. For example, ``yaml2po`` accepts both ``.yaml`` and ``.yml`` and
provides such a rule. If the format is ambiguous, use a filename with the
appropriate extension.

For Python callers, ``RecursiveOptionParser.openinputfile(options, None)``
reads standard input to the end and returns a seekable binary stream named
``<stdin>``. The converter adds the extension when it can infer a single
format. Copying a template without input leaves standard input untouched.

When converting one catalog against a directory of templates,
``--timestamp`` can skip an output newer than both the catalog and its
template. Standard input and named pipes always require conversion.

.. _general_usage#error_reporting:

Error Reporting
===============

All tools accept the option :opt:`--errorlevel`.  If you find a bug, add this
option and send the traceback to the developers. ::

  moz2po <other-options> --errorlevel=traceback

When a converter, or a tool such as ``pofilter`` or ``pogrep``, cannot process
a file, it carries on with the remaining files and then exits with status 1.
Warnings, such as a file skipped because it has no template, do not change the
exit status. :opt:`--errorlevel` only controls how much is shown.

.. _general_usage#templates:

Templates
=========

If you are working with any file format and you wish to preserve comments and
layout then use your source file as a template. ::

  po2dtd -t <source-file> <input> <output>

This will use the files in ``<source-file>`` as a template, merge the PO files
in ``<input>``, and create new DTD files in ``<output>``

If you ran this without the templates you would get valid DTD files but they
would not preserve the layout or all the comments from the source DTD file

The same concept of templates is also used when you merge files. ::

  pomerge -t <old> <fixes> <new>

This would take the ``<old>`` files merge in the ``<fixes>`` and output new PO
files, preserving formatting, into ``<new>``.  You can use the same directory
for ``<old>`` and ``<new>`` if you want the merges to overwrite files in
``<old>``.

.. _general_usage#source2target:

source2target
=============

The converters all follow this convention:

* source = the format from which you are converting e.g. in :doc:`oo2po
  <oo2po>` we are converting from OpenOffice.org SDF/GSI
* target = the format into which you are converting e.g. in :doc:`oo2po
  <oo2po>` we are converting to Gettext PO

.. _general_usage#getting_help:

Getting Help
============

The :opt:`--help` option will always list the available commands for the tool. ::

  moz2po --help
