.. _idml2po:
.. _po2idml:

idml2po and po2idml
*******************

Convert Adobe InDesign Markup Language (IDML) packages to Gettext PO
localization files, and create translated IDML packages from those PO files.

.. _idml2po#usage:

Usage
=====

.. code-block:: console

  idml2po [options] <original_idml> <po>
  po2idml [options] -t <original_idml> <po> <translated_idml>

For example:

.. code-block:: console

  $ idml2po english.idml english_french.po
  $ po2idml -t english.idml english_french.po french.idml

``idml2po`` extracts plain text from IDML stories, splitting messages at markup
boundaries so each translation keeps its character style. Keep the PO context
intact so ``po2idml`` can match each message to its original text in the story.
Empty, whitespace-only, fuzzy, and obsolete translations leave the template
text unchanged.

Legacy catalogs
===============

When ``po2idml`` reads legacy IDML PO catalogs with XPath references and
XLIFF-style ``<g>`` and ``<x>`` paragraph placeables, keep those PO references
intact. Translators must preserve placeable identifiers, tag types, and parent
placeables, and can reorder siblings. Literal ampersands and angle brackets in
translation text are escaped as needed. Empty and whitespace-only targets
retain the template text. A target consisting only of the source placeables can
intentionally clear the text while preserving the inline elements. Fuzzy
translations are skipped.
