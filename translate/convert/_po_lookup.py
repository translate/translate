# SPDX-License-Identifier: GPL-3.0-or-later

"""Match template occurrences to PO entries."""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from translate.storage.base import TranslationStore, TranslationUnit


# A filename and a front matter key can both contain colons. Index each
# possible boundary and look it up with the template's complete location suffix.
_LOCATION_BOUNDARY = re.compile(r":(?=[0-9]+\Z|frontmatter(?:\.|\[))")


class POTranslationLookup:
    """Look up a target by source text and the context emitted during extraction."""

    def __init__(self, store: TranslationStore, includefuzzy: bool) -> None:
        self.store = store
        self.includefuzzy = includefuzzy
        self._contexts: dict[str, dict[str, TranslationUnit]] = {}
        self._resolved_paths: dict[str, str | None] = {}
        self._resolved_contexts: dict[
            str, dict[tuple[str, str], TranslationUnit | None]
        ] = {}

    def _source_contexts(self, source: str) -> dict[str, TranslationUnit]:
        if source not in self._contexts:
            contexts: dict[str, TranslationUnit] = {}
            for unit in self.store.findunits(source) or ():
                if unit.istranslatable():
                    contexts.setdefault(unit.getcontext(), unit)
            self._contexts[source] = contexts
        return self._contexts[source]

    def _resolve_path(self, filename: str) -> str | None:
        if filename not in self._resolved_paths:
            try:
                resolved = os.path.normcase(os.path.realpath(filename))
            except ValueError:
                # An apparent path boundary may actually be inside a YAML key.
                resolved = None
            self._resolved_paths[filename] = resolved
        return self._resolved_paths[filename]

    def _match_resolved_location(
        self,
        source: str,
        contexts: dict[str, TranslationUnit],
        location: str,
        filename: str,
    ) -> TranslationUnit | None:
        if not location.startswith(f"{filename}:"):
            return None
        template_path = self._resolve_path(filename)
        if template_path is None:
            return None
        if source not in self._resolved_contexts:
            index: dict[tuple[str, str], TranslationUnit | None] = {}
            for context, unit in contexts.items():
                for boundary in _LOCATION_BOUNDARY.finditer(context):
                    split = boundary.start()
                    if (
                        split
                        and (resolved := self._resolve_path(context[:split]))
                        is not None
                    ):
                        key = resolved, context[split:]
                        index[key] = None if key in index else unit
            self._resolved_contexts[source] = index
        key = template_path, location[len(filename) :]
        return self._resolved_contexts[source].get(key)

    def __call__(
        self,
        source: str,
        location: str | None,
        *,
        filename: str | None = None,
        preserve_context: bool = False,
    ) -> str | None:
        """
        Look up a target, using a shared entry only when no context matches.

        With preserve_context, return the source for a matched but unusable
        contextual entry so the renderer does not try another source key.
        """
        contexts = self._source_contexts(source)
        unit = contexts.get(location) if location else None
        if (
            unit is None
            and contexts
            and location
            and isinstance(filename, str)
            and filename
        ):
            unit = self._match_resolved_location(source, contexts, location, filename)
        if unit is not None:
            target = self._target(unit)
            return source if target is None and preserve_context else target
        shared = contexts.get("")
        return self._target(shared) if shared is not None else None

    def _target(self, unit: TranslationUnit) -> str | None:
        if unit.istranslated() or (self.includefuzzy and unit.isfuzzy()):
            return unit.target or None
        return None
