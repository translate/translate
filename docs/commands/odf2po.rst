.. _odf2po:
.. _po2odf:

odf2po and po2odf
*****************

Convert OpenDocument (ODF) packages to Gettext PO localization files, and
create translated ODF packages from those PO files.

Usage
=====

::

  odf2po [options] <original_odf> <po>
  po2odf [options] -t <original_odf> <po> <translated_odf>

For example::

  odf2po english.odt english_french.po
  po2odf -t english.odt english_french.po french.odt

The PO references identify both the XML path and package member for each
message. Keep these references intact: ``po2odf`` uses them to put translations
back into the right paragraph, style, metadata, or embedded ODF object.
Repeated messages are disambiguated with location-based PO contexts.

Inline ODF markup is represented by XLIFF-style ``<g>`` and ``<x>``
placeables in PO messages. Translators must preserve their identifiers, tag
types, and parent placeables, and can reorder siblings. Literal ampersands
and angle brackets in translation text are escaped as needed. Empty and
whitespace-only targets retain the template text. A target consisting only of
the source placeables can intentionally clear the text while preserving the
inline elements. ``po2odf`` skips fuzzy translations. The same fragment rules
apply when ``po2idml`` reads legacy IDML catalogs with paragraph placeables.

``idml2po`` extracts plain text, splitting messages at markup boundaries so
each translation keeps its character style. Keep the PO context intact so
``po2idml`` can match each message to its original text in the story.
