
.. _properties:

Mozilla and Java properties files
*********************************

The Translate Toolkit can manage Java .properties files with the
:doc:`/commands/prop2po` and po2prop tool. As part of the Mozilla localisation
process, the :doc:`/commands/moz2po` tool handles the properties files along
with the other files. The tools can also handle Skype .lang files. Some related
formats with their own documentation:

* :doc:`Mac OSX strings <strings>`
* :doc:`Adobe Flex <flex>` properties files.

.. _properties#features:

Features
========

* Fully manage Java escaping (Mozilla non-escaped form is also handled)
* Preserves the layout of the original source file in the translated version

.. versionadded:: 1.12.0

* Mozilla accelerators -- if a unit has an associated access key entry then
  these are combined into a single unit

GWT plural groups expose the default key as ``other`` and the ``[none]``
variant as ``zero``. Named edits require the default and at least one named
variant.

.. _properties#delimiters:

Keys and delimiters
===================

As in Java's ``Properties.load()``, a delimiter (``=``, ``:`` or whitespace) is
escaped only when an odd number of backslashes precede it. After an even number
of backslashes, which are escaped backslashes, the delimiter ends the key:

.. code-block:: properties

  # key "key\" (written key\\), value "value"
  key\\=value
  # key "key=name" (written key\=name), value "value"
  key\=name=value

Translate Toolkit 3.21.3 and earlier treated every delimiter after a backslash
as escaped, so it read ``key\\=value`` as the key ``key\\=value`` with an empty
value, and ``path\\ =old`` as the key ``path\\`` with a trailing space. The
keys are used as PO locations by :doc:`/commands/prop2po`, so for such entries
PO files extracted with an older version have different locations; regenerate
them from the source file.

.. _properties#whitespace:

Whitespace in front of a value

As in Java's ``Properties.load()``, only space, tab and form feed are skipped in
front of a value. Other Unicode whitespace, such as a no-break space, belongs to
the value and survives a read and write round trip, on the first line and on
continuation lines:

.. code-block:: properties

  # value "\u00a0a": the no-break space is part of it
  key=\u00a0a

Earlier releases used a plain ``lstrip()`` here, which also removed a no-break
space and the other Unicode whitespace that Java keeps, so a value starting with
one lost it when the file was read back.

The Apple ``.strings`` dialects are the exception: they strip every whitespace
character in front of a value, as they always have, and Joomla files strip both
ends of the value.
.. _properties#leading_space:

Leading spaces

Java skips whitespace between the delimiter and the value, so a value starting
with a space is written with a backslash before it:

.. code-block:: properties

  # value " Files"
  key=\ Files

Mozilla files use ``\u0020`` instead, for both leading and trailing spaces.

.. _properties#not_implemented:

Not implemented
===============

* We don't allow filtering of unchanged values.  In Java you can inherit
  translations, if the key is missing from a file then Java will look to other
  files in the hierarchy to determine the translation.

.. _properties#examples:

Examples
========

.. code-block:: properties

  editmenu.label = "Edit"
  saveas.label = "Save As"

.. _properties#references:

References
==========

- Java Properties Class's `load()
  <https://docs.oracle.com/javase/7/docs/api/java/util/Properties.html#load(java.io.Reader)>`_
  describes the properties format.
- https://www.oracle.com/webfolder/technetwork/jsc/dtd/properties.dtd --
  alternate XML based property representation
