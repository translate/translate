JSON
====

.. versionadded:: 1.9.0

:wp:`JSON` is a common format for web data interchange.

Example:

.. code-block:: json

   {
       "firstName": "John",
       "lastName": "Smith",
       "age": 25,
       "address": {
           "streetAddress": "21 2nd Street",
           "city": "New York",
           "state": "NY",
           "postalCode": 10021
       },
       "phoneNumbers": [
           {
               "type": "home",
               "number": "212 555-1234"
           },
           {
               "type": "fax",
               "number": "646 555-4567"
           }
       ]
   }

Following JSON dialects are supported

* Plain JSON files.
* i18next v3 & v4.
  When the number of forms stays the same, v3 preserves the original plural
  suffixes even when a key is renamed, the locale is unknown, or its CLDR
  plural rules differ.
* Web Extension i18n
* `go-i18n v1 & v2 <https://github.com/nicksnyder/go-i18n>`_
  V1 translation objects preserve explicit plural identifiers and empty forms. Use ``unit.plural_forms`` to edit them by name.
* `gotext <https://pkg.go.dev/golang.org/x/text/cmd/gotext>`_
  Plural selectors expose their category cases through ``plural_forms``.
  Named edits retain the selector argument and existing case metadata.
* `ARB <https://github.com/google/app-resource-bundle/wiki/ApplicationResourceBundleSpecification>`_
  Use ``unit.removenotes()`` to remove the description of a message while keeping its placeholders and other metadata.
* `FormatJS <https://formatjs.io/docs/getting-started/message-extraction/>`_
* `RESJSON <https://docs.rws.com/en-US/sdl-passolo-help-785448/add-in-for-javascript-object-notation-json-file-format-types-410873>`_ (JavaScript Resource File)

Parsing limits
--------------

When loading a registered JSON store through
``translate.storage.factory.getobject()``, pass ``max_units=N`` to limit unit
extraction. When using a JSON store directly, wrap the parse or store
construction in ``translate.storage.base.limit_parsed_units(N)``.

With a limit active, the parser accepts up to the greater of 1 MiB and 1 KiB
per remaining unit, counting text input in UTF-8 bytes. Before decoding
the JSON document, each built-in store counts units according to its
rules for metadata, grouped plurals, and duplicate object names. It allows
up to ``max(1024, 32 * N + 1)`` object and array openings and separators
outside strings, where ``N`` is the remaining unit allowance. Object and array
nesting can reach 128 levels. Exceeding any limit raises
``translate.storage.base.ParseError``.

Go-i18n v2 plural objects
-------------------------

Use ``unit.plural_forms`` to edit categories by name. A JSON object with one
category remains an object, including when it has no description. A scalar
translation without notes remains a scalar. Adding notes serializes it as an
object with the fields ``description`` and ``other``.

Boolean targets
---------------

When a unit originates from a JSON boolean, serialization handles targets as
follows:

* ``None`` serializes as ``null`` and boolean values are preserved.
* String targets are trimmed with ``str.strip()`` and matched
  case-insensitively: ``"true"`` serializes as ``true`` and ``"false"``
  serializes as ``false``.
* Any other string (such as ``""`` or ``"maybe"``) is serialized verbatim as
  a JSON string rather than coerced to a boolean.
* Other non-string values (such as ``0`` or ``1``) are converted with
  ``bool()``.
