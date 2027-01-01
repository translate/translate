
.. _xliff:

XLIFF
*****

XLIFF [#f1]_ is the `OASIS <https://www.oasis-open.org/>`_ standard for translation.

.. [#f1] XML Localization Interchange File Format

.. _xliff#versions:

Versions
========

The Translate Toolkit supports both XLIFF 1.x and XLIFF 2.0:

* **XLIFF 1.x** (1.1 and 1.2) - Available via ``translate.storage.xliff``
* **XLIFF 2.0** - Available via ``translate.storage.xliff2`` (added in version 3.17.0)

.. warning::

   XLIFF 2.0 is not compatible with XLIFF 1.x.

References
----------
- `XLIFF 1.2 Standard
  <https://docs.oasis-open.org/xliff/xliff-core/xliff-core.html>`_
- `XLIFF 2.0 Standard
  <https://docs.oasis-open.org/xliff/xliff-core/v2.0/xliff-core-v2.0.html>`_
- `OASIS XLIFF Technical Committee
  <https://www.oasis-open.org/committees/tc_home.php?wg_abbrev=xliff>`_ website

.. _xliff#flavours:

Flavours
========

XLIFF 1.2 also has documents that specify the conversion from various standard
source documents and localisation formats.

* PO -- For conformance to the po2xliff spec, see :doc:`xliff2po
  </commands/xliff2po>`.

  * Draft `XLIFF 1.2 Representation Guide for Gettext PO
    <https://docs.oasis-open.org/xliff/v1.2/xliff-profile-po/xliff-profile-po-1.2.html>`_
* HTML -- not implemented

  * Draft `XLIFF 1.2 Representation Guide for HTML
    <https://docs.oasis-open.org/xliff/v1.2/xliff-profile-html/xliff-profile-html-1.2.html>`_
* Java (includes .properties and Java resource bundles) -- not implemented

  * Draft `XLIFF 1.2 Representation Guide for Java Resource Bundles
    <https://docs.oasis-open.org/xliff/v1.2/xliff-profile-java/xliff-profile-java-v1.2.html>`_
* ICU Resource Bundles -- not officially being developed by XLIFF -- Proposed
  `representation guide
  <https://www.icu-project.org/repos/icu/icuhtml/trunk/design/locale/xliff-profile-icuresourcebundle-1.2.htm>`_

.. _xliff#po_msgctxt:

PO msgctxt
----------

``po2xliff`` writes the ``msgctxt`` of a PO entry as a context group named
``po-msgctxt``, with the context type ``x-po-msgctxt``:

.. code-block:: xml

   <context-group name="po-msgctxt" purpose="information">
     <context context-type="x-po-msgctxt">verb</context>
   </context-group>

``xliff2po`` reads that group back into the ``msgctxt`` of the converted entry,
so two entries that share a ``msgid`` and differ only in context stay separate
units after a round trip.

An empty ``msgctxt`` cannot round-trip: it is written as no context group at
all, and ``pounit.setcontext("")`` clears the context instead of storing an
empty one, so the entry comes back with no ``msgctxt``.

.. _xliff#apple_xliff:

Apple XLIFF
-----------

Apple has developed a custom variant of XLIFF 1.2 that encodes iOS/macOS .stringsdict
plural information directly in XLIFF trans-units. This format is supported via
``translate.storage.applestrings_xliff``.

The Apple XLIFF variant uses a special ID naming convention to represent plural forms:

* ``key:variable:dict`` - Marks a plural variable (source: ``NSStringPluralRuleType``)
* ``key:variable:dict/:string`` - Specifies the format value type (e.g., ``d`` for integer)
* ``key:variable:dict/PLURAL_FORM:dict/:string`` - Contains the actual plural form strings
  (e.g., ``one``, ``other``, ``zero``)

Example
^^^^^^^

.. code-block:: xml

   <?xml version="1.0" encoding="UTF-8"?>
   <xliff xmlns="urn:oasis:names:tc:xliff:document:1.2" version="1.2">
     <file original="Localizable.strings" source-language="en" target-language="en">
       <body>
         <!-- Plural variable marker -->
         <trans-unit id="items:count:dict">
           <source>NSStringPluralRuleType</source>
           <target>NSStringPluralRuleType</target>
         </trans-unit>

         <!-- Format type -->
         <trans-unit id="items:count:dict/:string">
           <source>d</source>
           <target>d</target>
         </trans-unit>

         <!-- Plural forms -->
         <trans-unit id="items:count:dict/one:dict/:string">
           <source>One item</source>
           <target>One item</target>
         </trans-unit>
         <trans-unit id="items:count:dict/other:dict/:string">
           <source>%d items</source>
           <target>%d items</target>
         </trans-unit>
       </body>
     </file>
   </xliff>

The Translate Toolkit parses Apple XLIFF files and **folds** each plural group
(marker + format-type + individual form trans-units) into a single
:class:`~translate.storage.applestrings_xliff.AppleStringsXliffUnit` whose
``source`` and ``target`` are :class:`~translate.misc.multistring.multistring`
objects.  The strings list follows the same ordering as
:func:`translate.lang.data.plural_tags` for the target language, with ``zero``
always included first (Apple convention).

This mirrors the behaviour of the :doc:`stringsdict` format and makes Apple
XLIFF plural units compatible with the rest of the Translate Toolkit's plural
pipeline.

.. _xliff#standard_conformance:

Standard conformance
====================

.. _xliff#done:

Done
----

* File creation and parsing
* API can create multiple files in one XLIFF (some tools only read the first
  file)
* source-language attribute
* trans-unit with
   * note: addnote() and getnotes()
   * state
      * fuzzy: isfuzzy() and markfuzzy()
      * translated: marktranslated()
      * approved
      * needs-review-translation: isreview(), markreviewneeded()
   * id: setid()
   * context-group: createcontextgroup()
* context groups
* alt-trans

.. _xliff#xliff_and_other_tools:

XLIFF and other tools
=====================

Here is a small report on :doc:`XLIFF support by Windows programs
<guide:guide/tools/xliff_support_by_ms_windows_programs>`.

Apple XLIFF folded plural groups expose explicit target values through
``plural_forms``. Deleting a target keeps the corresponding source unit.
An explicitly empty string retains an empty target element.
Nonempty edits confined to a single text node preserve inline markup. Plain-text replacements spanning multiple
inline text nodes raise ``ValueError`` because code placement would be ambiguous.
