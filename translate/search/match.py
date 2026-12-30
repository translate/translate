#
# Copyright 2006-2009 Zuza Software Foundation
#
# This file is part of the Translate Toolkit.
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, see <https://www.gnu.org/licenses/>.

"""
Class to perform translation memory matching from a store of translation
units.
"""

from __future__ import annotations

import heapq
import re
from operator import itemgetter

from translate.misc.multistring import multistring
from translate.search import lshtein, terminology
from translate.storage import base, po


def sourcelen(unit):
    """Returns the length of the source string."""
    return len(unit.source)


def _lowercase_with_offsets(
    original: str, limit: int | None = None
) -> tuple[str, list[int]]:
    """
    Lowercase ``original`` and remember where each lowered character came from.

    Lowercasing can change the number of code points ("İ" becomes two), so a
    match found in the lowered text can cover a different number of characters
    in the original. Consumers slice the original string, so offsets have to be
    mapped back; building the table once per search keeps that cheap.

    ``limit`` bounds the table to the part of the text that is actually
    searched, so a long source unit does not pay for an offset per character.
    """
    # Lowercase the whole string: Greek final sigma depends on its position in the
    # word, so a per-character pass turns ΚΟΣΜΟΣ into κοσμοσ instead of κοσμος.
    lowered = original.lower()
    if limit is not None:
        lowered = lowered[:limit]
    offsets = []
    for index, char in enumerate(original):
        # Unicode's context-sensitive mapping (final sigma) keeps the code-point
        # count, so each character's own length still describes `lowered`.
        offsets.extend([index] * len(char.lower()))
        if len(offsets) >= len(lowered):
            break
    del offsets[len(lowered) :]
    # Sentinel: one past the last original character the table covers.
    offsets.append(offsets[-1] + 1 if offsets else 0)
    return lowered, offsets


def _original_span(offsets: list[int], pos: int, length: int) -> tuple[int, int]:
    """Map a span in the lowered text back to ``(start, end)`` in the original."""
    if length <= 0:
        return offsets[pos], offsets[pos]
    # A match can end inside an expansion ("i" of "İ"): offsets[pos + length]
    # still names that same original character, so the span must include it.
    return offsets[pos], offsets[pos + length - 1] + 1


def _sort_matches(matches, match_info) -> None:
    """
    This function will sort a list of matches according to the match's starting
    position, putting the one with the longer source text first, if two are the
    same.
    """
    matches.sort(key=lambda x: len(x.source), reverse=True)
    matches.sort(key=lambda x: match_info[x.source]["pos"])


class matcher:
    """
    A class that will do matching and store configuration for the matching
    process.
    """

    sort_reverse = False

    def __init__(
        self,
        store,
        max_candidates=10,
        min_similarity=75,
        max_length=70,
        comparer=None,
        usefuzzy=False,
    ) -> None:
        """
        max_candidates is the maximum number of candidates that should be
        assembled, min_similarity is the minimum similarity that must be
        attained to be included in the result, comparer is an optional Comparer
        with similarity() function.
        """
        if comparer is None:
            comparer = lshtein.LevenshteinComparer(max_length)
        self.comparer = comparer
        self.setparameters(max_candidates, min_similarity, max_length)
        self.usefuzzy = usefuzzy
        self.inittm(store)
        self.addpercentage = True

    def usable(self, unit) -> bool:
        """Returns whether this translation unit is usable for TM."""
        # TODO: We might want to consider more attributes, such as approved, reviewed, etc.
        source = unit.source
        target = unit.target
        if source and target and (self.usefuzzy or not unit.isfuzzy()):
            if len(source) < 2:
                return False
            if source in self.existingunits and self.existingunits[source] == target:
                return False
            self.existingunits[source] = target
            return True
        return False

    def inittm(self, stores, reverse=False) -> None:
        """
        Initialises the memory for later use. We use simple base units for
        speedup.
        """
        # reverse is deprecated - just use self.sort_reverse
        self.existingunits = {}
        self.candidates = base.TranslationStore()

        if isinstance(stores, base.TranslationStore):
            stores = [stores]
        for store in stores:
            self.extendtm(store.units, store=store, sort=False)
        self.candidates.units.sort(key=sourcelen, reverse=self.sort_reverse)

    def extendtm(self, units, store=None, sort=True) -> None:
        """
        Extends the memory with extra unit(s).

        :param units: The units to add to the TM.
        :param store: Optional store from where some metadata can be retrieved
                      and associated with each unit.
        :param sort: Optional parameter that can be set to False to suppress
                     sorting of the candidates list. This should probably
                     only be used in :meth:`matcher.inittm`.
        """
        if isinstance(units, base.TranslationUnit):
            units = [units]
        for candidate in (unit for unit in units if self.usable(unit)):
            simpleunit = base.TranslationUnit("")
            # We need to ensure that we don't pass multistrings further, since
            # some modules (like the native Levenshtein) can't use it.
            if isinstance(candidate.source, multistring):
                if len(candidate.source.strings) > 1:
                    simpleunit.orig_source = candidate.source  # ty:ignore[missing-attribute]
                    simpleunit.orig_target = candidate.target  # ty:ignore[missing-attribute]
                simpleunit.source = str(candidate.source)
                simpleunit.target = str(candidate.target)
            else:
                simpleunit.source = candidate.source
                simpleunit.target = candidate.target
            # If we now only get translator comments, we don't get programmer
            # comments in TM suggestions (in Pootle, for example). If we get all
            # notes, pot2po adds all previous comments as translator comments
            # in the new po file
            simpleunit.addnote(candidate.getnotes(origin="translator"))
            simpleunit.fuzzy = candidate.isfuzzy()  # ty:ignore[missing-attribute]
            self.candidates.units.append(simpleunit)
        if sort:
            self.candidates.units.sort(key=sourcelen, reverse=self.sort_reverse)

    def setparameters(
        self, max_candidates=10, min_similarity=75, max_length=70
    ) -> None:
        """
        Sets the parameters without reinitialising the tm. If a parameter is
        not specified, it is set to the default, not ignored.
        """
        self.MAX_CANDIDATES = max_candidates
        self.MIN_SIMILARITY = min_similarity
        self.MAX_LENGTH = max_length

    def getstoplength(self, min_similarity, text):
        """
        Calculates a length beyond which we are not interested.  The extra
        fat is because we don't use plain character distance only.
        """
        return min(len(text) / (min_similarity / 100.0), self.MAX_LENGTH)

    @staticmethod
    def getstartlength(min_similarity, text):
        """
        Calculates the minimum length we are interested in.  The extra fat
        is because we don't use plain character distance only.
        """
        return max(len(text) * (min_similarity / 100.0), 1)

    def matches(self, text: str) -> list[base.TranslationUnit]:
        """
        Returns a list of possible matches for given source text.

        :param text: The text that will be search for in the translation memory
        :return: a list of units with the source and target strings from the
                 translation memory. If :attr:`self.addpercentage` is
                 *True* (default) the match quality is given as a
                 percentage in the notes.
        """
        bestcandidates = [(0.0, None)] * self.MAX_CANDIDATES
        # We use self.MIN_SIMILARITY, but if we already know we have max_candidates
        # that are better, we can adjust min_similarity upwards for speedup
        min_similarity = self.MIN_SIMILARITY

        # We want to limit our search in self.candidates, so we want to ignore
        # all units with a source string that is too short or too long. We use
        # a binary search to find the shortest string, from where we start our
        # search in the candidates.

        # minimum source string length to be considered
        startlength = self.getstartlength(min_similarity, text)
        startindex = 0
        endindex = len(self.candidates.units)
        while startindex < endindex:
            mid = (startindex + endindex) // 2
            if sourcelen(self.candidates.units[mid]) < startlength:
                startindex = mid + 1
            else:
                endindex = mid

        # maximum source string length to be considered
        stoplength = self.getstoplength(min_similarity, text)
        lowestscore = 0

        for candidate in self.candidates.units[startindex:]:
            cmpstring = candidate.source
            if len(cmpstring) > stoplength:
                break
            similarity = self.comparer.similarity(text, cmpstring, min_similarity)
            if similarity < min_similarity:
                continue
            if similarity > lowestscore:
                heapq.heapreplace(bestcandidates, (similarity, candidate))
                lowestscore = bestcandidates[0][0]
                if lowestscore >= 100:
                    break
                if min_similarity < lowestscore:
                    min_similarity = lowestscore
                    stoplength = self.getstoplength(min_similarity, text)

        # Remove the empty ones:
        bestcandidates = [item for item in bestcandidates if item[0] != 0]
        # Sort for use as a general list, and reverse so the best one is at index 0
        bestcandidates.sort(key=itemgetter(0), reverse=True)
        return self.buildunits(bestcandidates)

    def buildunits(self, candidates):
        """
        Builds a list of units conforming to base API, with the score
        in the comment.
        """
        units = []
        for score, candidate in candidates:
            if hasattr(candidate, "orig_source"):
                candidate.source = candidate.orig_source
                candidate.target = candidate.orig_target
            newunit = po.pounit(candidate.source)
            newunit.target = candidate.target
            newunit.markfuzzy(candidate.fuzzy)
            candidatenotes = candidate.getnotes().strip()
            if candidatenotes:
                newunit.addnote(candidatenotes)
            if self.addpercentage:
                newunit.addnote(f"{score}%")
            units.append(newunit)
        return units


# We don't want to miss certain forms of words that only change a little
# at the end. Now we are tying this code to English, but it should serve
# us well. For example "category" should be found in "categories",
# "copy" should be found in "copied"
#
# The tuples define a regular expression to search for, and with what it
# should be replaced.
ignorepatterns = [
    (r"y\s*$", "ie"),  # category/categories, identify/identifies, apply/applied
    (r"[\s-]+", ""),  # down time / downtime, pre-order / preorder
    (r"-", " "),  # pre-order / pre order
    (r" ", "-"),  # pre order / pre-order
]
ignorepatterns_re = [(re.compile(a), b) for (a, b) in ignorepatterns]

context_re = re.compile(r"\s+\(.*\)\s*$")


class terminologymatcher(matcher):
    """A matcher with settings specifically for terminology matching."""

    comparer: terminology.TerminologyComparer
    sort_reverse = True

    def __init__(
        self, store, max_candidates=10, min_similarity=75, max_length=500, comparer=None
    ) -> None:
        if comparer is None:
            comparer = terminology.TerminologyComparer(max_length)
        super().__init__(
            store,
            max_candidates,
            min_similarity=10,
            max_length=max_length,
            comparer=comparer,
        )
        self.addpercentage = False
        self.match_info = {}

    def inittm(self, store) -> None:  # ty:ignore[incompatible-method-override]
        """Normal initialisation, but convert all source strings to lower case."""
        super().inittm(store)
        extras = []
        for unit in self.candidates.units:
            source = unit.source = context_re.sub("", unit.source).lower()
            for ignorepattern_re, replacement in ignorepatterns_re:
                (newterm, occurrences) = ignorepattern_re.subn(replacement, source)
                # we'll add it as long as we only replaced one thing, but not
                # something like "are-you-sure-you-want-to" due to (" ", "-")
                if occurrences == 1:
                    new_unit = type(unit).buildfromunit(unit)
                    new_unit.source = newterm
                    # We mark it fuzzy to indicate that it isn't pristine
                    unit.markfuzzy()
                    extras.append(new_unit)
        if extras:
            self.extendtm(extras, sort=False)
        # The sources were changed above (context removed), and matches()
        # binary-searches the candidates by source length, so sort after
        # adding the altered forms. The sort is stable, so for equal lengths
        # the altered forms stay behind the original terms and are considered
        # last.
        self.candidates.units.sort(key=sourcelen, reverse=self.sort_reverse)

    def getstartlength(self, min_similarity, text) -> int:
        # Let's number false matches by not working with terms of two
        # characters or less
        return 3

    def getstoplength(self, min_similarity, text) -> int:
        # Let's ignore terms with more than 50 characters. Perhaps someone
        # gave a file with normal (long) translations
        return 50

    def usable(self, unit):
        """Returns whether this translation unit is usable for terminology."""
        if not unit.istranslated():
            return False
        length = len(context_re.sub("", unit.source))
        return self.getstartlength(None, None) <= length <= self.MAX_LENGTH

    def matches(self, text):
        """
        Normal matching after converting text to lower case. Then replace
        with the original unit to retain comments, etc.
        """
        comparer = self.comparer
        # The base terminology search only looks at the first MAX_LEN code points, so the
        # offset table only needs that prefix even when the unit is much longer. A subclass
        # or an instance can replace similarity() to search further, so resolve the callable
        # that is actually invoked (a bound method's __func__, or nothing for a plain function).
        limit = (
            comparer.MAX_LEN
            if getattr(comparer.similarity, "__func__", None)
            is terminology.TerminologyComparer.similarity
            else None
        )
        text, offsets = _lowercase_with_offsets(text, limit)
        # Measure the query after lowercasing: it can add code points ("İ" becomes two),
        # and both the minimum-length guard and the candidate cutoff refer to the text searched
        if len(text) < self.getstartlength(0, ""):  # parameters unused
            # impossible to return anything
            return []
        text_l = len(text)
        comparer.match_info = {}
        match_info = {}
        matches = []
        known = set()

        # We want to limit our search in self.candidates, so we want to ignore
        # all units with a source string that is too long. We use binary search
        # to find the first string short enough to occur in text, from where we
        # start our search in the candidates.

        # the maximum possible length is text_l
        startindex = 0
        endindex = len(self.candidates.units)
        while startindex < endindex:
            mid = (startindex + endindex) // 2
            if sourcelen(self.candidates.units[mid]) > text_l:
                startindex = mid + 1
            else:
                endindex = mid

        for cand in self.candidates.units[startindex:]:
            source = cand.source
            if (source, cand.target) in known:
                continue
            if comparer.similarity(text, source, self.MIN_SIMILARITY):
                info = comparer.match_info[source]
                # a match admitted by the wider cutoff may cover a different span in the original
                start, end = _original_span(offsets, info["pos"], len(source))
                match_info[source] = {"pos": start, "newtermlen": end - start}
                matches.append(cand)
                known.add((source, cand.target))

        final_matches = []
        lastend = 0
        _sort_matches(matches, match_info)
        for match in matches:
            info = match_info[match.source]
            start_pos = info["pos"]
            if start_pos < lastend:
                continue
            end = start_pos + info["newtermlen"]

            final_matches.append(match)

            # Get translations for the placeable
            for m in matches:
                if m is match:
                    continue
                m_info = match_info[m.source]
                if m_info["pos"] > start_pos:
                    # we past valid possibilities in the list
                    break
                m_end = m_info["pos"] + m_info["newtermlen"]
                if start_pos == m_info["pos"] and end == m_end:
                    # another match for the same term
                    final_matches.append(m)

            lastend = end
        if final_matches:
            self.match_info = match_info
        return final_matches


# utility functions used by virtaal and tmserver to convert matching units in easily marshallable dictionaries
def unit2dict(unit):
    """Converts a pounit to a simple dict structure for use over the web."""
    return {
        "source": unit.source,
        "target": unit.target,
        "quality": _parse_quality(unit.getnotes()),
        "context": unit.getcontext(),
    }


def _parse_quality(comment):
    """Extracts match quality from po comments."""
    quality = re.search(r"([0-9]+)%", comment)
    if quality:
        return quality.group(1)
    return None
