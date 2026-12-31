#
# Copyright 2004-2011 Zuza Software Foundation
# 2013, 2016 F Wolff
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

"""The standard set of checks for (source, target) translation pairs."""

import re
from bisect import bisect_left, bisect_right, insort
from collections import Counter, deque
from collections.abc import Callable
from itertools import starmap
from operator import itemgetter

from translate.filters import decoration, helpers, prefilters, spelling
from translate.filters.checks.checker import TranslationChecker
from translate.filters.checks.exceptions import FilterFailure, SeriousFilterFailure
from translate.filters.checks.tags import (
    TagProperty,
    intuplelist,
    match_reordered_tags,
    tag_re,
    tagproperties,
)
from translate.filters.decorators import cosmetic, critical, extraction, functional

# These are some regular expressions that are compiled for use in some tests

# printf syntax based on https://en.wikipedia.org/wiki/Printf which doesn't
# cover everything we leave \w instead of specifying the exact letters as
# this should capture printf types defined in other platforms.
# Extended to support Python named format specifiers and objective-C special
# "%@" format specifier
# (see https://developer.apple.com/library/mac/documentation/Cocoa/Conceptual/Strings/Articles/formatSpecifiers.html)
printf_pat = re.compile(
    r"""
        %(                          # initial %
        (?P<boost_ord>\d+)%         # boost::format style variable order, like %1%
        |
              (?:(?P<ord>\d+)\$|    # variable order, like %1$s
              \((?P<key>\w+)\))?    # Python style variables, like %(var)s
        (?P<fullvar>
            [+#'-]*                 # flags
            (?:\d+)?                # width
            (?:\.\d+)?              # precision
            (hh\|h\|l\|ll)?         # length formatting
            (?P<type>[\w@]))        # type (%s, %d, etc.)
        )""",
    re.VERBOSE,
)

anonvar_re = re.compile(r"^{[0-9]*}$")


def _orphaned_closer_test(
    text: str,
    marks: list[tuple[int, str]],
    completed: frozenset[tuple[int, int]],
    candidate_positions: set[int],
) -> tuple[Callable[[int], bool], dict[int, int], dict[int, int]]:
    """
    The orphaned-closer test of a witness reading, and the
    reading's pairs by the mark that closes them.

    Whether a candidate is the real closer of the pair the
    witness closed early at a word-final ’ is judged from
    the reading's own pairs and the text outside them,
    off indexes built once here: for every mark, the
    nearest completed pair before it whose closer is a
    candidate, and the running counts of the text's
    characters outside every completed pair, so what
    stands between two marks is a comparison of counts,
    never a scan or a slice per candidate. The filter's
    decision phase reads the test off the reading of the
    text with the runs neutralized; a run's head is read
    off the first reading's test instead, before the run
    is neutralized (see filtercurlyapostrophes).
    """
    index_of = {pos: index for index, (pos, _char) in enumerate(marks)}
    closers = {close for _open, close in completed}
    # The indexes the decisions below read, each
    # built once in a single sweep: for every mark,
    # the nearest completed pair before it whose
    # closer is a candidate — met in mark order, so
    # the last such closer before a mark is the one
    # standing — and the running count of the
    # text's non-whitespace characters, so that
    # "nothing but whitespace between" two positions
    # is a comparison of two counts. No decision
    # below ever walks the pairs or slices the span
    # between two marks: a scan per candidate over
    # the pairs, or a slice per candidate over a
    # span the next candidate slices again, is
    # quadratic in exactly the dense texts this
    # path exists for.
    prev_candidate_closer: list[int | None] = []
    last_candidate_closer: int | None = None
    for index, (mark_pos, _char) in enumerate(marks):
        prev_candidate_closer.append(last_candidate_closer)
        if index in closers and mark_pos in candidate_positions:
            last_candidate_closer = index
    # The same count read outside every completed
    # pair — a pair's marks and the text it wraps
    # left out — so what stands between two marks
    # can be read without the pairs between them:
    # a completed pair standing between an
    # early-closed pair's closer and a later mark
    # is the outer pair's own content, which its
    # closer answers for, where free text between
    # them is a phrase of the sentence.
    covered = [0] * (len(text) + 1)
    for open_, close in completed:
        covered[marks[open_][0]] += 1
        covered[marks[close][0] + 1] -= 1
    bare_nonws_prefix = [0]
    bare_word_prefix = [0]
    bare_wordrun_prefix = [0]
    depth = 0
    previous_bare_word = False
    for offset, char in enumerate(text):
        depth += covered[offset]
        bare = depth == 0
        is_word = char.isalnum() or char == "_"
        bare_nonws_prefix.append(bare_nonws_prefix[-1] + (not char.isspace() and bare))
        bare_word_prefix.append(bare_word_prefix[-1] + (is_word and bare))
        bare_wordrun_prefix.append(
            bare_wordrun_prefix[-1] + (is_word and bare and not previous_bare_word)
        )
        previous_bare_word = is_word and bare

    # The witness's pairs by the mark that closes
    # them, their opening marks in order, and the
    # unpaired marks in order: the indexes the
    # claimed reading below is served from, each
    # built once, so no candidate's question ever
    # walks the pairs or the loose marks.
    pairs_by_closer = {close: open_ for open_, close in completed}
    pairs_by_opener = dict(completed)
    # The closers of the pairs the witness
    # completed backwards from a ’ opener, in mark
    # order — the spent real closers the chain
    # clause of orphaned_closer reads — and, for
    # each mark index, the index the text reaches
    # when every pair opening at or after it is
    # stepped over whole: the reach of a mark
    # that opens a completed pair is the reach of
    # the mark just past that pair's closer, and
    # of any other mark the mark itself, so the
    # reach of the mark just after a backwards
    # pair's closer landing exactly on a later
    # mark reads that everything between them is
    # consumed by completed pairs. The spent
    # closers are then indexed by the mark their
    # reach lands on: the chain clause of a
    # candidate at that mark reads its own list
    # only, each spent closer standing in exactly
    # one list, so no candidate ever scans the
    # run of spent closers a dense text stands in
    # a row. One landing is read off the mark
    # itself, not off its reach: a mark that opens
    # a backwards pair is a candidate standing at
    # that mark — the pair it opens is the
    # witness's hypothesis about it, not text a
    # pair consumed — and the candidate the chain
    # serves may be that very mark, as the bon’ of
    # ‘users’ «file»’ et ‘très bon’ et ‘fin’ is:
    # the witness pairs it backwards over ‘fin’,
    # and stepping over that pair landed the spent
    # ‘très on fin’, past the closer it spent.
    backwards_spent = sorted(
        close
        for close, open_ in pairs_by_closer.items()
        if marks[open_][1] == "’" and marks[close][1] == "‘"
    )
    reach = [0] * (len(marks) + 1)
    reach[len(marks)] = len(marks)
    for reach_index in range(len(marks) - 1, -1, -1):
        if reach_index in pairs_by_opener:
            reach[reach_index] = reach[pairs_by_opener[reach_index] + 1]
        else:
            reach[reach_index] = reach_index
    chain_source: dict[int, list[int]] = {}
    for spent_closer in backwards_spent:
        landing = spent_closer + 1
        if landing not in pairs_by_opener or marks[landing][1] not in closingmarks:
            landing = reach[landing]
        chain_source.setdefault(landing, []).append(spent_closer)

    def orphaned_closer(pos: int) -> bool:
        # A candidate standing directly before an
        # opening mark is an elision, and an elision is
        # no pair's closer: it belongs to the quotation
        # after it, as the claimed rules of the readings
        # and of the witness path itself decline an
        # elision closer on the same terms. The l’ of
        # l’« assistant » may not take the pair ‘files’
        # closed an instant before it, however bare the
        # text between that closer and it: the pair's
        # text runs on over its own content to a closer,
        # never to the mark that opens the next
        # quotation. An ASCII double quote opens the
        # quotation after it as any opening mark does:
        # the l’ of l’"doc" belongs to that quotation,
        # not to the pair ‘files’ closed before it.
        # The mark after the candidate opens that
        # quotation only when it is no pair's closer
        # over the candidate, though: a mark that
        # closes the pair enclosing the candidate —
        # the " of "the users’" — is that pair's own
        # closer, and the candidate glued to it is
        # read on the enclosing pair's own terms.
        if (
            pos in candidate_positions
            and pos + 1 < len(text)
            and text[pos + 1] in openingmarks + '"'
            and not (
                pairs_by_closer.get(index_of[pos] + 1) is not None
                and pairs_by_closer[index_of[pos] + 1] < index_of[pos]
            )
        ):
            return False
        # Whether pos is the real closer of the pair
        # the witness closed early at a word-final ’:
        # the nearest completed pair before pos whose
        # closer is such a mark, with nothing between
        # that closer and pos but pos's own word and
        # the pairs the outer pair contains. The
        # pair's text runs on to pos over its own
        # content, as it runs on to ici’ over the
        # nested pair in ‘users’ «file» ici’, and
        # over the word alone in ‘les fichiers des
        # users’ ici’; where free text stands between
        # them — ‘files’ et users’ — pos is no closer
        # but the possessive standing after that
        # pair. The pair is read off the sweep above,
        # and the text between off the counts outside
        # the pairs: the word walk is over pos's own
        # word, whose characters no other candidate's
        # walk reads.
        index = index_of[pos]
        closer_index = prev_candidate_closer[index]
        if closer_index is None:
            return False
        closer_pos = marks[closer_index][0]
        word_start = pos
        while word_start and (
            text[word_start - 1].isalnum() or text[word_start - 1] == "_"
        ):
            word_start -= 1
        if bare_nonws_prefix[word_start] == bare_nonws_prefix[closer_pos + 1]:
            return True
        # Or pos closes a pair the witness
        # completed backwards further down the
        # text. The witness spends the pair's real
        # closer — the mark that passes the test
        # above — as the opener of a backwards
        # pair against the next quotation's
        # opening mark, so that quotation's own
        # closer is left loose in its turn: in
        # ‘users’ «file»’ et ‘très bon’, the ’
        # after «file» is the pair's closer, the
        # witness pairs it backwards with ‘très,
        # and bon’ stands loose. What stands
        # inside that following pair is its own
        # text, however many words it carries and
        # however many pairs it nests — it is not
        # bare text between the early-closed pair
        # and its closer, and the readings at one
        # pair close the pair there as this path
        # must: in ‘les users’ «file» ici’ the
        # pair after the spent mark is the «»
        # itself, whose content runs on to its
        # own » before ici’. And the spent mark
        # may trail one word of its own — the ’
        # after «file» in ‘users’ «file» ici ’
        # trails ici — as the claimed rule admits
        # one word trailing the pair a closer
        # belongs to: that word is the spent
        # mark's own trailing, part of what the
        # pair's text runs over, where a phrase
        # of bare text or a bare mark of
        # punctuation between the early-closed
        # pair and the spent mark is free text,
        # and the spent mark is no link in this
        # pair's chain. The chain is read off an
        # index built below: for each mark, the
        # spent closers the text reaches exactly
        # at it when every pair opening after
        # them is stepped over whole — so a
        # candidate reads only its own spent
        # closers, in mark order, and never scans
        # the run of them a dense text stands in
        # a row, where answering every loose
        # candidate by walking the whole run is
        # quadratic in exactly the texts this
        # path exists for. Each spent closer
        # stands in exactly one mark's list, so
        # the candidates' readings together cost
        # the run once. One of them passes when
        # it stands below the early-closed pair's
        # own closer — past which no spent mark
        # of this pair stands — and the bare text
        # between that closer and it is its one
        # trailing word at most, read off the
        # bare counts: every bare character a
        # word character, and no more than one
        # bare word among them — apart from the
        # sentence marks the spent mark hugs,
        # which are that mark's own closing
        # cluster, not text between (see the
        # reading of the span below).
        sources = chain_source.get(index)
        if sources:
            for spent_closer in sources[bisect_right(sources, closer_index) :]:
                spent_index = pairs_by_closer[spent_closer]
                spent_pos = marks[spent_index][0]
                # The sentence marks the spent mark
                # hugs are no bare text between the
                # pair and it either: a mark standing
                # against the spent mark, with no
                # whitespace between, is the closing
                # cluster of the sentence the spent
                # mark closes (the ! of ici!’, which
                # its pair's sentence ends on), as the
                # trailing leg reads the same hugging
                # on its own terms — where a mark
                # stands after whitespace it is free
                # text, and it answers here as before.
                # Only the bare marks of the cluster
                # are read off: a mark inside a pair
                # was never in the bare counts, and it
                # is no part of this span's account.
                hugged = 0
                while (
                    spent_pos - 1 - hugged > closer_pos
                    and text[spent_pos - 1 - hugged] in sentence_endmarks
                    and bare_nonws_prefix[spent_pos - hugged]
                    - bare_nonws_prefix[spent_pos - 1 - hugged]
                    == 1
                ):
                    hugged += 1
                if (
                    bare_nonws_prefix[spent_pos]
                    - bare_nonws_prefix[closer_pos + 1]
                    - hugged
                    == bare_word_prefix[spent_pos] - bare_word_prefix[closer_pos + 1]
                    and bare_wordrun_prefix[spent_pos]
                    - bare_wordrun_prefix[closer_pos + 1]
                    <= 1
                ):
                    return True
        return False

    return orphaned_closer, pairs_by_closer, pairs_by_opener


def filtercurlyapostrophes(text: str) -> str:
    """
    Remove the curly apostrophes that are not quotation marks.

    An apostrophe inside a word (l’utilisateur, c’est) is an elision:
    it is removed before any pairing is considered, so it never
    enters the mark space and cannot corrupt the pairing of the
    marks around it. Every other ’ is decided from the pairing
    structure of the whole text — the maximal readings of its
    marks (see _pairing_readings) — not from the marks that happen
    to surround it. A ’ at the end of a word is a possessive, and
    is removed, when it closes nothing and stands outside every
    pair: when no maximal reading completes a pair at it or
    holds it inside one. A reading that completes a pair at
    it only by leaving an earlier word-final ’ unpaired
    inside that pair, with no completed pair of the pair's
    own inside it, does not make it a closer either, when
    a phrase of the text stands between that earlier ’
    and it besides its own word: the pair closed at the
    earlier ’, and this mark is the possessive standing
    after the pair, as in ‘files’ et users’. When nothing
    but its own word stands between them, the pair's text
    runs on to the mark: the completion is its own, and
    the earlier ’ is a possessive the pair contains, as in
    ‘les fichiers des users’ ici’ — whatever its word
    looks like, a plural adjective included, as in ‘les
    fichiers des users’ disponibles’. As with the users’ of ‘Open users’
    files’, where no ‘ stands for it to close and the only
    other quotes are ASCII, and the users’ of ‘Open «doc» and
    users’ file’, which follows a pair it does not belong to,
    with its noun still standing after it. Inside a completed
    pair it stays: the other side of a comparison may render
    that possessive as a pair's own closer or leave the same
    mark standing, and the pairing comparison judges the
    readings against each other. It also stays when it is the
    text's last mark and the text ends on it, with nothing
    but whitespace after it, and some reading completes a
    pair before it: a trailing ’ there is indistinguishable
    from a pair's own closer — the twin text of ‘Open the
    «files» and users’’ reads the same mark as the closer of
    ‘files’ — so the comparison judges it, not this filter.
    A trailing ’ with sentence punctuation after it — the
    users’ of ‘Open 'doc' for the users’.’ — stands inside
    its sentence, not at the text's edge: it is decided by
    the same flat rule as any other mark that closes nothing
    and stands outside every pair. It is also removed
    when the only readings that complete a pair at it complete it
    by taking the pair from an earlier word-final ’ the same
    reading leaves unpaired inside that pair. Standing before an
    opening mark, that is the elision that belongs to the
    quotation after it (the l’ of l’« assistant », which may not
    take the pair ‘files’ closed an instant before). And when a
    pair closes around it with exactly one completed pair in
    between, that pair following it directly, it stood before
    the nested quotation, the place a possessive stands,
    whatever family the outer pair is in (‘users’ «file» ici’,
    ‘ users’ « file » ’, and the users’ of « users’ « file » »
    alike): it is removed, and the pair's own closer stays. A
    trailing ’ that completes a pair in some reading is not
    filtered either way: by itself it is indistinguishable from
    a pair's own closer, so the comparison judges it. The claim
    is not made when the
    pair's closer is a ’ that stands in opening position —
    after a bracket or a slash, where a ’ opens rather than
    closes — nor when it is an elision, which belongs to the
    quotation after it. Every
    other ’ stays: one that closes a pair in some reading on its
    own terms, and every ’ that does not end a word — a stray
    closer is judged by the pairing comparison against the other
    side, not filtered here. When the readings of a text cannot
    be enumerated within the budget — or the text carries more
    marks than the filter will read (200), a size at which the
    pairing comparison is in its own budget territory — the
    witness reading decides instead (see _witness_reading): a
    word-final ’ the witness leaves unpaired, outside every
    pair it completes, is removed — and so is one that stands
    directly before an opening mark, nothing but whitespace
    between it and the mark, closing no pair in the witness,
    inside a pair or not: the witness may pair such an
    elision backwards over the very quotation it belongs
    to, with a later opening mark, where the readings above
    leave it shadowed and unpaired, and an elision before a
    nested quotation closes nothing either. A word-final ’
    inside a pair, with a phrase of the text between it and
    the next opening mark, belongs to no quotation after
    it: it is the possessive inside the pair around it,
    which the readings above keep, and this path reads it
    the same way. A pair a ’ opened is a
    backwards pair, though — the shadow of the mark that
    stole the opening it completes at — and a word-final ’
    held only by such pairs is no quotation's content:
    the phrase between it and the opening after it is no
    shelter for it, as it is none outside every pair. A
    backwards pair of another family (”…“, »…«) is a
    quotation the text wrote in that convention, and it
    holds the marks inside it as a forwards pair does.
    One that stands outside every pair,
    between two quotations, is no pair's closer and no
    elision of the quotation after it, whatever phrase
    stands between: the flat rule above removes it, and
    this path reads it the same way. A word-final ’
    the witness leaves unpaired after a pair it closed at
    another word-final ’ stays, when nothing stands
    between that closer and it but its own word and the
    pairs the outer pair contains — the pair's own
    content, which its closer answers for: it is that
    pair's own closer, orphaned by the witness's early
    close, as ici’ is in ‘les fichiers des users’ ici’ at
    this scale and in ‘users’ «file» ici’ alike; where
    free text stands between them it is
    the possessive after the pair, and it is removed. And a
    word-final ’ that opens a pair the witness completes
    is read as the elision it is: the suspects are derived
    from the one reading — the pair it opens, and the run
    of like-shaped marks standing directly below it on the
    scan's stack, each of which would open the same shadow
    against the same mark in its turn — the witness is
    read once more with the whole run neutralized, and the
    neutralized marks are removed. A mark the derivation
    would take for a shadow is no suspect when it is a
    pair's own closer whose opening an earlier shadow took:
    read with the earlier runs neutralized, in the order
    the cascade reaches them, it closes its own pair — at
    the top of the stack, with an inner pair of another
    family closed between its opening and it, alike — and
    it stays (see _witness_reading). A trailing ’ — the
    text's last mark, the text ending on it, with a pair
    completed before it in the witness — is not decided
    here either: it is indistinguishable from a pair's own
    closer, as the readings above leave it, whether the
    sentence carries its terminator inside its last pair
    or the pair simply ends the text. And a pair the
    witness completes at a word-final ’ whose own closer
    stands after it — loose, or opening a pair backwards
    in the witness, which pairs it with the opening after
    it where the readings read it as this pair's closer —
    with exactly one completed pair
    between the mark and that closer, the nested pair
    following the mark directly and nothing but a word
    trailing it, is read as the claimed rule of the
    readings above reads it: the mark stood before the
    nested quotation, and it is removed, the orphaned
    closer staying for the comparison to judge. Every
    other ’ stays. The witness's one reading is
    completed where its scan left a backwards pair of
    another family unpaired in one gap — the pair's
    closer is an opening mark, which never resolves the
    crossing a candidate's own backwards frame raises —
    so the decisions above judge the same pairs the
    readings complete (see _complete_gap_pairs).
    The witness is the one reading the degradation guard
    itself trusts to measure a text too dense to enumerate;
    and the case the possessive rule above used to decide
    without readings — a word-final ’ that is the first mark
    of a text holding no ‘, which no reading could complete a
    pair at, hold inside one, or complete a pair before — is
    one the witness reads the same way: unpaired, outside
    every pair.
    """
    removed: set[int] = set()
    for pos, char in enumerate(text):
        if char != "’":
            continue
        before = text[pos - 1] if pos else ""
        after = text[pos + 1] if pos + 1 < len(text) else ""
        if (before.isalnum() or before == "_") and (after.isalnum() or after == "_"):
            removed.add(pos)
    if removed:
        text = "".join(char for pos, char in enumerate(text) if pos not in removed)
        removed = set()
    candidates: list[int] = []
    for pos, char in enumerate(text):
        if char != "’":
            continue
        before = text[pos - 1] if pos else ""
        if before.isalnum() or before == "_":
            candidates.append(pos)
    if candidates:
        marks = [(pos, char) for pos, char in enumerate(text) if char in quotationmarks]
        readings = _pairing_readings(text, None) if len(marks) <= 200 else None
        index_of = {pos: index for index, (pos, _char) in enumerate(marks)}
        if readings is None:
            # A word-final ’ that opens a pair the witness
            # completes has been read as a quotation mark: a
            # closing mark opens only a backwards pair, and an
            # elision or possessive standing before a quotation
            # is exactly the mark the scan pairs backwards over
            # that quotation, taking the opening mark of the
            # next quotation as its pair's closer — the pair is
            # the elision's shadow, and it orphans the real
            # closer of the quotation it stole the opening
            # from, which then stands as if it were loose (the
            # ’ of ‘autre’, once l’ has taken its ‘). Such a
            # mark is no quotation mark. The suspects are
            # derived from the one reading (see
            # _witness_reading): every backwards pair it
            # completes at a word-final ’, together with the
            # run of like-shaped marks standing directly below
            # it on the scan's stack, each of which would open
            # the same shadow against the same mark in its
            # turn — five thousand elisions shadowing one ‘
            # are one run, derived once, not five thousand
            # re-readings. The witness is then read once more
            # with the whole run neutralized, and the decisions
            # below are that reading's. The neutralized marks
            # are removed outright: they are the elisions and
            # possessives the witness itself exposes, removed
            # on the witness's own terms.
            candidate_positions = set(candidates)
            runs: list[list[int]] = []
            rescued_heads: set[int] = set()
            witness = _witness_reading(
                text,
                lenient=False,
                candidates=candidate_positions,
                runs=runs,
                rescued_heads=rescued_heads,
            )
            if witness is None:
                runs = []
                rescued_heads = set()
                witness = _witness_reading(
                    text,
                    lenient=True,
                    candidates=candidate_positions,
                    runs=runs,
                    rescued_heads=rescued_heads,
                )
            if witness is not None and runs:
                # A run's head is judged once more before the
                # run is neutralized. The derivation reads a
                # head as a shadow from the pairs its reading
                # completes, but a head may be the real closer
                # of a pair that reading closed early — the
                # pair's text running on over the closer it
                # spent, to the mark that truly closes it —
                # and such a mark is no shadow, as the
                # decisions below read the same shape off the
                # active reading. The derivation cannot see
                # it: the early-closed pair stands complete
                # in its reading, and the head's own backwards
                # pair is the only pair it completes there.
                # Read off the first reading itself, the
                # orphaned-closer test acquits such a head,
                # and its run is dropped whole: a rescued
                # head's walk claims nothing, and the frames
                # below the head are judged by their own
                # derivations, not swept into a run whose head
                # was never a shadow.
                first_marks = [
                    (pos, char)
                    for pos, char in enumerate(text)
                    if char in quotationmarks
                ]
                orphaned_first, _by_closer, _by_opener = _orphaned_closer_test(
                    text, first_marks, witness[0], candidate_positions
                )
                runs = [run for run in runs if not orphaned_first(run[0])]
            neutralized: set[int] = set()
            for run in runs:
                neutralized.update(run)
            active = text
            if neutralized or rescued_heads:
                active = "".join(
                    "\ue000" if pos in neutralized else char
                    for pos, char in enumerate(text)
                )
                # The re-reading bars the heads the
                # derivation acquitted against a thief
                # no derivation judges, as it
                # neutralizes the ones it swept: both
                # are judged marks, and such a head left
                # to pair backwards in this reading
                # takes the next quotation's opening for
                # its pair and leaves that quotation's
                # own closer loose, to be read below as
                # a shadow — the bon’ over ‘fin’, whose
                # own fin’ the derivation never judged.
                # The one question the re-reading does
                # not ask of its own marks is whether a
                # buried mark still stands later in the
                # text (see _backwardsopens): the marks
                # the neutralization took are gone from
                # the active text, and their absence is
                # the derivation's doing, not the text's,
                # so that question is read off the text
                # the derivation read.
                gate_positions: dict[str, list[int]] = {}
                for pos, char in enumerate(text):
                    if char in quotationmarks:
                        gate_positions.setdefault(char, []).append(pos)
                witness = _witness_reading(
                    active,
                    lenient=False,
                    barred=rescued_heads or None,
                    rereading=True,
                    gate_positions=gate_positions,
                )
                if witness is None:
                    witness = _witness_reading(
                        active,
                        lenient=True,
                        barred=rescued_heads or None,
                        rereading=True,
                        gate_positions=gate_positions,
                    )
            if witness is not None:
                completed, unpaired = witness
                active_marks = [
                    (pos, char)
                    for pos, char in enumerate(active)
                    if char in quotationmarks
                ]
                active_index_of = {
                    pos: index for index, (pos, _char) in enumerate(active_marks)
                }
                # The mark indices of each character, in
                # mark order, built once over the reading:
                # a question below asks after the last
                # mark of a character inside a span, and
                # walking the marks for it once per
                # candidate made a repeated shape pay
                # for the whole text on every candidate.
                indices_by_char: dict[str, list[int]] = {}
                for mark_index, (_pos, mark_char) in enumerate(active_marks):
                    indices_by_char.setdefault(mark_char, []).append(mark_index)
                # The reading the decisions below judge is
                # completed first: the scan leaves a backwards
                # pair of another family unpaired in one gap
                # whenever a candidate's own backwards frame
                # stood between the pair's two marks, and the
                # questions below are asked of the pairs the
                # readings complete, not of the scan's
                # unfinished pass (see _complete_gap_pairs).
                # The derivation's own reading, from which the
                # runs and the rescued heads above were
                # derived, is not the reading completed here.
                completed, unpaired = _complete_gap_pairs(
                    completed,
                    unpaired,
                    active_marks,
                    {active_index_of[pos] for pos in rescued_heads},
                )
                loose = {index for index, _role in unpaired}
                # The marks inside a completed pair, found by a
                # sweep over the pairs in opening order: the pairs
                # of a reading are laminar, so the pairs still open
                # at a mark are a stack, and the mark is inside
                # exactly when the stack is not empty — instead of
                # walking the span of every pair, which is
                # quadratic on nested pairs. The sweep also keeps
                # the count of the open pairs no ’ opened: a pair
                # a ’ opened is a backwards pair, the shadow of
                # the mark that stole the opening it completes
                # at, and a mark held only by such pairs is no
                # quotation's content — the decisions below read
                # it as standing outside every pair. A backwards
                # pair of another family (”…“, »…«) is a
                # quotation the text wrote in that convention,
                # and it holds the marks inside it as a forwards
                # pair does.
                inside: set[int] = set()
                inside_genuine: set[int] = set()
                # The innermost completed pair holding
                # each mark, off the same sweep: after
                # the pops the stack's top is the pair
                # whose span contains the mark and no
                # pair inside it does.
                innermost: dict[int, tuple[int, int]] = {}
                spans = sorted(completed)
                stack: list[tuple[int, int]] = []
                genuine_open = 0
                span_index = 0
                for index in range(len(active_marks)):
                    while span_index < len(spans) and spans[span_index][0] < index:
                        stack.append(spans[span_index])
                        if active_marks[spans[span_index][0]][1] != "’":
                            genuine_open += 1
                        span_index += 1
                    while stack and stack[-1][1] <= index:
                        if active_marks[stack[-1][0]][1] != "’":
                            genuine_open -= 1
                        stack.pop()
                    if stack:
                        inside.add(index)
                        innermost[index] = stack[-1]
                        if genuine_open:
                            inside_genuine.add(index)
                nonws_prefix = [0]
                word_prefix = [0]
                wordrun_prefix = [0]
                previous_word = False
                for char in active:
                    is_word = char.isalnum() or char == "_"
                    nonws_prefix.append(nonws_prefix[-1] + (not char.isspace()))
                    word_prefix.append(word_prefix[-1] + is_word)
                    wordrun_prefix.append(
                        wordrun_prefix[-1] + (is_word and not previous_word)
                    )
                    previous_word = is_word
                closers = {close for _open, close in completed}
                orphaned_closer, pairs_by_closer, pairs_by_opener = (
                    _orphaned_closer_test(
                        active, active_marks, completed, candidate_positions
                    )
                )
                sorted_opens = sorted(pairs_by_opener)
                loose_indices = sorted(index for index, _role in unpaired)
                # The marks a claimed pair's own closer can
                # stand at, in mark order: the loose ’ marks,
                # and the ’ marks that open a pair backwards —
                # the witness pairs such a mark backwards with
                # the opening after it, where the readings
                # read it as the outer pair's own closer (the
                # ’ of ‘users’ «file»’, which the witness
                # pairs with the ‘ of ‘ok’ after it). The
                # claimed question below is served from this
                # index, never by walking the loose marks: a
                # scan per candidate over loose marks of other
                # families standing in between is quadratic in
                # exactly the dense texts this path exists for.
                closer_candidates = sorted(
                    [index for index in loose_indices if active_marks[index][1] == "’"]
                    + [
                        open_
                        for open_, _close in completed
                        if active_marks[open_][1] == "’"
                    ]
                )
                # The unpaired marks indexed by the mark
                # and the role it stands in, in mark
                # order: the dissolution question below
                # is asked once per candidate the claim
                # reaches, and the marks that can answer
                # it for a pair are the counterparts of
                # the pair's two ends — one mark per end
                # and role — so the question is served
                # from this index, never by walking the
                # unpaired marks: a scan per candidate
                # over the whole set is quadratic in
                # exactly the dense texts this path
                # exists for.
                unpaired_by_mark: dict[tuple[str, str], list[int]] = {}
                for other, role in unpaired:
                    unpaired_by_mark.setdefault(
                        (active_marks[other][1], role), []
                    ).append(other)
                for bucket in unpaired_by_mark.values():
                    bucket.sort()

                def next_closes_enclosing(index: int) -> bool:
                    # Whether the mark just after the mark at
                    # index closes a pair that encloses that
                    # mark. The elision questions below ask
                    # whether the mark after a candidate opens
                    # the quotation after it, and a raw
                    # character in the opening marks is no
                    # answer: a mark that closes the pair
                    # enclosing the candidate — the " of
                    # "the users’", the “ of ”users’“ —
                    # opens nothing, it is that pair's own
                    # closer, and the candidate glued to it
                    # is read on the enclosing pair's own
                    # terms, never as the elision of a
                    # quotation that does not follow. The
                    # pairs of the reading are laminar, so
                    # the mark after a mark closes an
                    # enclosing pair exactly when the pair
                    # it closes opened before the mark.
                    opener = pairs_by_closer.get(index + 1)
                    return opener is not None and opener < index

                def trailing_kept(pos: int) -> bool:
                    # Whether pos is a trailing ’ the exact
                    # readings leave to the comparison, read the
                    # same way here: the text's last mark, the
                    # text ending on it, with a pair completed
                    # before it in the witness — indistinguishable
                    # from a pair's own closer, so this path does
                    # not decide it either, whether the sentence
                    # carries its terminator inside its last pair
                    # or the pair simply ends the text.
                    index = active_index_of[pos]
                    return (
                        index == len(active_marks) - 1
                        and not active[pos + 1 :].strip()
                        and any(close < index for close in pairs_by_closer)
                    )

                def claim_dissolved(opening: int, closing: int, skip: int) -> bool:
                    # Whether an unpaired counterpart of one of
                    # the pair's ends stands inside it, on
                    # either side of the mark being judged —
                    # the honesty the exact claimed rule reads
                    # off a whole reading (see pair_dissolved),
                    # read here off the witness's one reading:
                    # a pair an unpaired counterpart of one of
                    # its own ends stands inside is the remains
                    # of that mark's own pair, not a quotation
                    # of the text between, and a claim read off
                    # the remains is read off a pair the text
                    # does not form (the ‘ pair spanning
                    # ‘ » a’ « b’ » ’, which holds the
                    # unpaired b’ inside it: the pair is the
                    # remains of the b’’s own pair read over
                    # the whole text, not a quotation holding
                    # the a’ the claim was read over). The
                    # counterpart of an end is one mark per
                    # role — the closing mark whose opener
                    # the end is, the opening mark whose
                    # closer the end is — so the question is
                    # the index's four buckets at most, each
                    # settled by a bisect over the pair's
                    # span, the skipped mark stepped over
                    # where it is the span's only answer.
                    def dissolved_in(char: str, role: str) -> bool:
                        bucket = unpaired_by_mark.get((char, role))
                        if not bucket:
                            return False
                        at = bisect_right(bucket, opening)
                        while at < len(bucket) and bucket[at] < closing:
                            if bucket[at] != skip:
                                return True
                            at += 1
                        return False

                    opening_char = active_marks[opening][1]
                    closing_char = active_marks[closing][1]
                    counterparts = {
                        (char, "closing")
                        for char, opener in pairedopeners.items()
                        if opener in {opening_char, closing_char}
                    } | {
                        (char, "opening")
                        for char, closer in pairedclosers.items()
                        if closer in {opening_char, closing_char}
                    }
                    return any(starmap(dissolved_in, counterparts))

                def claimed_inside_another_pair(
                    pos: int, index: int, enclosing: bool = False
                ) -> bool:
                    # Whether pos stood before a nested
                    # quotation inside a pair of another
                    # family, as the exact readings' claimed
                    # rule reads the same shape there (see
                    # claimed): pos closes nothing in the
                    # witness — a pair of another family it
                    # cannot close at the mark itself, so
                    # the mark stands unpaired inside a
                    # completed pair — the pair the pair
                    # contains follows pos directly, and
                    # nothing but a word of the text trails
                    # that pair before the outer pair's own
                    # closer: the place a possessive
                    # stands, whatever family the outer
                    # pair is in. Read on the enclosing
                    # pair's terms (see
                    # claimed_by_enclosing_pair), the pair
                    # pos closes may stand nested inside
                    # the pair that contains pos: that pair
                    # is the witness's own pairing of the
                    # frames below, and the claim is read
                    # off the container over it, on the
                    # same terms. The shape is read off the
                    # pair that contains pos — the
                    # innermost one, for a word trailing
                    # the nested pair before an outer
                    # closer crosses the inner pair's own
                    # closer, a mark no word count reads
                    # as a word, so the shape can hold for
                    # the innermost container alone.
                    container = innermost.get(index)
                    if container is None:
                        return False
                    opening, closing = container
                    if index in pairs_by_opener or (
                        index in pairs_by_closer
                        and not (enclosing and pairs_by_closer[index] > opening)
                    ):
                        return False
                    if enclosing and active_marks[opening][1] != "‘":
                        # The enclosing relaxation reads
                        # the claim off a pairing the
                        # readings hold and the witness
                        # does not: the mark pos closes
                        # spent on the enclosing pair
                        # instead of the pair below it.
                        # That second pairing exists only
                        # where the two pairs share a
                        # family — a ‘ end can close
                        # either ‘ frame, so the frames
                        # can exchange the mark between
                        # them — and no reading pairs a
                        # ‘ with a foreign end, so over a
                        # container of another family the
                        # pair pos closes stands as the
                        # witness paired it and there is
                        # no second pairing to read the
                        # claim off (the ‘a’ nested in
                        # « ‘a’ «file» », whose closer the
                        # claim deleted on the strength of
                        # a swap no reading performs).
                        return False
                    if active_marks[opening][1] == "’":
                        # The pair around pos must be a
                        # quotation the text wrote, forwards
                        # or backwards, as the exact rule
                        # reads it: a pair a ’ opened is a
                        # backwards pair a shadow opened, and
                        # no claim is read off a shadow's
                        # pair — the nested pair below is
                        # refused for the same mark.
                        return False
                    after = bisect_right(sorted_opens, index)
                    if after >= len(sorted_opens):
                        return False
                    nested_open = sorted_opens[after]
                    if nested_open >= closing:
                        return False
                    if active_marks[nested_open][1] == "’":
                        # The pair between pos and the
                        # closer must be a quotation the
                        # text opens, as above: a pair a
                        # closing mark opened is a
                        # backwards pair a ’ opened.
                        return False
                    nested_close = pairs_by_opener[nested_open]
                    if nested_close >= closing:
                        return False
                    # Exactly one pair at the top level
                    # between pos and the closer, counted
                    # as above: no opening stands between
                    # the nested pair's closer and the
                    # outer pair's own.
                    if bisect_right(sorted_opens, nested_close) != bisect_left(
                        sorted_opens, closing
                    ):
                        return False
                    if claim_dissolved(opening, closing, index):
                        return False
                    if (
                        nonws_prefix[active_marks[nested_open][0]]
                        != nonws_prefix[pos + 1]
                    ):
                        return False
                    closer_pos = active_marks[closing][0]
                    nested_close_pos = active_marks[nested_close][0]
                    if (
                        nonws_prefix[closer_pos] - nonws_prefix[nested_close_pos + 1]
                        != word_prefix[closer_pos] - word_prefix[nested_close_pos + 1]
                        or wordrun_prefix[closer_pos]
                        - wordrun_prefix[nested_close_pos + 1]
                        > 1
                    ):
                        return False
                    if active_marks[closing][1] != "’":
                        return True
                    # A closer that is itself an elision does
                    # not claim the pair — it belongs to the
                    # quotation after it — nor does a ’
                    # standing in opening position, after a
                    # bracket or a slash, as the exact rule
                    # declines both (see claimed). A closer
                    # glued to the closing mark of the pair
                    # enclosing it is no elision: that mark
                    # opens no quotation after it (see
                    # next_closes_enclosing).
                    before_closer = active[closer_pos - 1] if closer_pos else ""
                    after_closer = (
                        active[closer_pos + 1] if closer_pos + 1 < len(active) else ""
                    )
                    if (
                        closer_pos in candidate_positions
                        and after_closer
                        and after_closer in openingmarks + '"'
                        and not next_closes_enclosing(closing)
                    ):
                        return False
                    return (
                        before_closer not in "([{/"
                        and before_closer not in openingmarks
                    )

                def claimed_by_witness(pos: int) -> bool:
                    # Whether the pair the witness completes at
                    # pos was closed early there, as the exact
                    # readings' claimed rule reads the same
                    # shape: the pair's own closer stands after
                    # pos, with exactly one completed pair
                    # between pos and it, counted at the top
                    # level — a pair nested inside the pair
                    # between is that pair's content, not
                    # another pair standing between, and the
                    # derivation's spent-closer question
                    # counts the pairs between its two marks
                    # in the same vocabulary (see
                    # thief_is_spent_closer), so the two
                    # questions never read a nested quotation
                    # («file “x”») as one pair on one side and
                    # two on the other — that pair following
                    # pos directly, and nothing but a word of
                    # the text trailing it before the closer —
                    # so pos stood before the nested quotation,
                    # the place a possessive stands, and the
                    # pair the reading signs is the one that
                    # closes at that mark. The closer stands
                    # loose, or opens a pair backwards in the
                    # witness — the witness pairs it with the
                    # opening after it, where the readings read
                    # it as this pair's closer and pair that
                    # opening with its own mark instead. The
                    # claim is not made when that closer is an
                    # elision, which belongs to the quotation
                    # after it, nor when it stands in opening
                    # position, after a bracket or a slash, as
                    # the exact rule declines it there too.
                    index = active_index_of[pos]
                    opener = pairs_by_closer.get(index)
                    if opener is None or active_marks[opener][1] != "‘":
                        # No pair of the ‘ family closes at
                        # pos in the witness: the shape may
                        # still stand inside a pair of
                        # another family, read on its own
                        # terms.
                        return claimed_inside_another_pair(pos, index)
                    after = bisect_right(sorted_opens, index)
                    if after >= len(sorted_opens):
                        return False
                    nested_open = sorted_opens[after]
                    if active_marks[nested_open][1] == "’":
                        # The pair between pos and its
                        # closer must be a quotation the
                        # text opens. A pair a closing
                        # mark opened is a backwards pair
                        # — a shadow's pair, the stray ’
                        # after ‘fin’ that the witness
                        # pairs backwards with the ‘a
                        # after it — and no nesting inside
                        # this pair at all: reading it as
                        # one would delete this pair's own
                        # closer on the strength of a pair
                        # that is no quotation.
                        return False
                    nested_close = pairs_by_opener[nested_open]
                    closer_at = bisect_right(closer_candidates, nested_close)
                    if closer_at >= len(closer_candidates):
                        return False
                    closer_index = closer_candidates[closer_at]
                    # The pairs standing between pos and its
                    # closer, counted at the top level: the
                    # pair pos stands before is at the top
                    # level exactly when no opening stands
                    # between its closer and pos's own —
                    # an opening there opens a second
                    # top-level pair, and every opening
                    # the nested pair contains closes
                    # inside it, the pairs of a reading
                    # being laminar. Two bisects settle
                    # the count; a slice and a pass over
                    # the span, taken once per candidate
                    # over spans the next candidate slices
                    # again, is quadratic in the dense
                    # texts this path exists for.
                    if bisect_right(sorted_opens, nested_close) != bisect_left(
                        sorted_opens, closer_index
                    ):
                        return False
                    if claim_dissolved(opener, closer_index, index):
                        return False
                    if (
                        nonws_prefix[active_marks[nested_open][0]]
                        != nonws_prefix[pos + 1]
                    ):
                        return False
                    closer_pos = active_marks[closer_index][0]
                    nested_close_pos = active_marks[nested_close][0]
                    # Nothing but a word of the text may trail
                    # the nested pair before the closer — read
                    # off the counts, as every question here
                    # is: the span's non-whitespace characters
                    # are exactly its word characters, and they
                    # form a single run. The counts alone
                    # cannot see a space inside the span — a
                    # phrase of two words has the same counts
                    # as one word of the same letters — so the
                    # runs are counted too: the exact rule
                    # reads the trailing text itself and
                    # declines it when a space stands inside
                    # it, and a phrase is not a word however
                    # many letters it carries ('est ici' is
                    # not the trailing of 'users' «file» ici’).
                    if (
                        nonws_prefix[closer_pos] - nonws_prefix[nested_close_pos + 1]
                        != word_prefix[closer_pos] - word_prefix[nested_close_pos + 1]
                        or wordrun_prefix[closer_pos]
                        - wordrun_prefix[nested_close_pos + 1]
                        > 1
                    ):
                        return False
                    before_closer = active[closer_pos - 1] if closer_pos else ""
                    after_closer = (
                        active[closer_pos + 1] if closer_pos + 1 < len(active) else ""
                    )
                    if (
                        closer_pos in candidate_positions
                        and after_closer
                        and after_closer in openingmarks + '"'
                        and not next_closes_enclosing(closer_index)
                    ):
                        return False
                    return (
                        before_closer not in "([{/"
                        and before_closer not in openingmarks
                    )

                def claimed_by_enclosing_pair(pos: int) -> bool:
                    # Whether the pair that encloses pos
                    # claims it, on the terms the
                    # inside-another-pair question reads
                    # for a mark that closes nothing (see
                    # claimed_inside_another_pair): pos
                    # closes a pair of the ‘ family in
                    # the witness — the greedy scan pairs
                    # the stacked ‘ frames below it
                    # nearest-first — but a reading pairs
                    # those frames the other way, the
                    # mark the witness spent on the inner
                    # pair closing an earlier frame
                    # instead, and leaves pos loose
                    # inside the enclosing pair, before
                    # the one pair nested in it, with
                    # that pair's own closer spent
                    # closing the enclosing pair itself —
                    # outside the candidates the claim at
                    # pos walks, which are the loose
                    # marks and the marks that open a
                    # pair backwards. The enclosing
                    # pair's closer is that spent mark,
                    # and the claim is read off the
                    # container over the pair pos closes,
                    # with every guard the
                    # inside-another-pair question
                    # carries: the container no shadow's
                    # pair, the nested pair a quotation
                    # the text opens, the pair
                    # undissolved, the closer no elision
                    # and in no opening position (the
                    # second a’ of ‘ ‘ ‘ a’ ” a’ » « ’,
                    # which the witness closes the
                    # middle ‘ with, claimed by the
                    # outer pair whose own closer is
                    # the text's last mark).
                    index = active_index_of[pos]
                    if index not in pairs_by_closer or index in pairs_by_opener:
                        return False
                    if active_marks[pairs_by_closer[index]][1] != "‘":
                        return False
                    return claimed_inside_another_pair(pos, index, enclosing=True)

                def rescued_kept(pos: int) -> bool:
                    # Whether a head the derivation
                    # acquitted against a thief no
                    # derivation judges stands by that
                    # acquittal here. rescued_heads is
                    # the single source of truth for such
                    # a head — barred in the re-reading,
                    # it stands loose there by
                    # construction, and the branches below
                    # would delete the very closer the
                    # derivation kept, re-judging by the
                    # loose and elision branches a
                    # retention the derivation already
                    # judged. The one reading the record
                    # does not keep is the elision's: a
                    # candidate glued to the opening mark
                    # after it — that mark the very next
                    # character — belongs to the quotation
                    # after it (the l’ of l’« c ») — the
                    # record bars such a mark in the
                    # re-reading, for its backwards pair
                    # there would orphan that quotation's
                    # own closer, but keeping it is the
                    # elision branch's to refuse below, on
                    # the decision's own terms. Glue is
                    # read off the character itself, as
                    # every other question here reads
                    # adjacency: a space of the text
                    # between the mark and the next
                    # opening is no glue — ‘très bon’
                    # ‘fin’ is one quotation ended and
                    # another begun, and the acquitted
                    # closer stands by its acquittal
                    # across the space, as it does before
                    # «c» or "c".
                    if pos not in rescued_heads:
                        return False
                    index = active_index_of[pos]
                    if index + 1 >= len(active_marks):
                        return True
                    if next_closes_enclosing(index):
                        # The mark after it closes the pair
                        # enclosing it: no quotation opens
                        # after it for the mark to belong
                        # to, so the glue is no elision's
                        # glue and the record stands (see
                        # next_closes_enclosing).
                        return True
                    return not (
                        pos + 1 < len(active) and active[pos + 1] in openingmarks + '"'
                    )

                def elision_defers_to_claimed(pos: int, index: int) -> bool:
                    # Whether the elision branch below must
                    # leave a mark standing inside a genuine
                    # pair, directly before the opening of a
                    # pair nested in the pair that holds it.
                    # Inside the pair, the branch may take
                    # the mark only in the shape the claimed
                    # question reads (see claimed and
                    # claimed_inside_another_pair): the
                    # nested pair is the one pair standing
                    # between the mark and the holding
                    # pair's own closer, and nothing but a
                    # word of the text trails the nested
                    # pair before that closer — the place a
                    # possessive stands, whose pair's text
                    # runs over it. The witness's own
                    # pairing cannot be asked for that
                    # shape directly: where the holding
                    # pair's closer is spent as the opener
                    # of a backwards pair against the
                    # quotation after it (the » of « users’
                    # « file » here », spent against the «
                    # of « very good »), the reading pairs
                    # the holding pair on to that later
                    # quotation's closer, and the claimed
                    # question read off the reading counts
                    # the spent pair as a second pair
                    # standing between. So the shape is
                    # read off the marks themselves: the
                    # mark after the nested pair's closer
                    # must be the holding pair's own
                    # closer in position — its character
                    # is the closer the holding pair's
                    # opening mark pairs with, and no
                    # other pair closes at it: the mark
                    # that closes the holding pair in this
                    # reading, that closing mark spent as
                    # a backwards opener, or that closing
                    # mark left unpaired by a reading the
                    # strays after it defeated, are the
                    # one position in its three readings.
                    # The closer is resolved in every
                    # family the readings pair (see
                    # pairclosers): a deferral that
                    # resolved it off the forwards
                    # families alone fired on every
                    # nested shape inside "..." and
                    # inside a backwards pair, where it
                    # fired on none inside «...» — and
                    # the source of a comparison in the
                    # languages this check serves reads
                    # its "..." as «...» under
                    # conversion, so the two sides of
                    # one comparison were read on
                    # different terms. And the text
                    # between the nested pair's closer
                    # and that mark is read on the
                    # claimed question's own test. That
                    # question takes the mark where
                    # nothing but a word of the text
                    # trails the nested pair before the
                    # closer — a word of the text
                    # standing there, the users’ of
                    # « users’ « file » here », whose
                    # pair's text runs over the word
                    # before its closer — or nothing at
                    # all, the nested pair closing at
                    # the holding pair's own closer.
                    # Where the trail holds a character
                    # that is no word character — the
                    # pair's own sentence mark standing
                    # there alone, as the users’ of
                    # ‘users’ «file»!’, whose pair's
                    # sentence ends at the nested pair,
                    # or standing after the pair's
                    # running word, as the users’ of
                    # « users’ « file » here! » — the
                    # mark is no elision the branch may
                    # take over the claimed question:
                    # claimed_inside_another_pair
                    # declines the shape on that very
                    # test, as the exact readings'
                    # claimed does, and both keep the
                    # mark. The running-word half of
                    # that decline is read only where
                    # the trail runs to the holding
                    # pair's own closer in this reading
                    # — the mark after the nested pair
                    # closing the holding pair here —
                    # for where that mark is spent as a
                    # backwards opener and the holding
                    # pair closes further on, the word
                    # in the trail is the pair's
                    # running text on the settled
                    # terms, as the stray shapes inside
                    # ‘...’ settle it. The deferral is scoped to
                    # that decline: a trail of word
                    # characters alone is the branch's
                    # settled ground inside a pair, at
                    # one word and at a phrase alike,
                    # and no other reading of the
                    # claimed question is imported for
                    # it. Where the nested pair never
                    # closes in this reading, the
                    # deferral fires only where the
                    # nested opener's own closer never
                    # arrives inside the holding pair
                    # — the “ of ‘users’ “ hi’, which
                    # no ” before the holding pair's
                    # own closer answers, and whose
                    # mark the exact readings keep. A
                    # closer arriving only after the
                    # holding pair has closed answers
                    # the pair it closes there, a pair
                    # of its own standing after the
                    # holding pair — the ” of
                    # “autre” — and no more closes
                    # the nested pair inside the
                    # holding pair than it closes the
                    # holding pair itself: the scan
                    # that read the whole text for it
                    # let that later pair kill a
                    # deferral whose shape stands
                    # complete inside the holding
                    # pair. Where the nested pair's
                    # closer does arrive inside the
                    # holding pair and only this
                    # reading leaves the pair
                    # unpaired — the s2’ inside
                    # “ ... ”, whose nested « a
                    # re-reading leaves standing
                    # while its » stands below — there
                    # is no trail to read either, but
                    # the settled verdict deletes the
                    # mark, and the deferral does not
                    # fire. The arrival is read off
                    # the mark indices kept by
                    # character (see indices_by_char),
                    # never by walking the marks past
                    # the candidate once per
                    # candidate.
                    if index not in inside_genuine:
                        return False
                    container = innermost.get(index)
                    if container is None or active_marks[container[0]][1] == "’":
                        return False
                    if (
                        nonws_prefix[active_marks[index + 1][0]]
                        != nonws_prefix[pos + 1]
                    ):
                        # The candidate does not stand
                        # directly before the nested
                        # pair's opening: the branch's
                        # inside-a-pair clause does not
                        # govern it, and the deferral,
                        # which guards that clause's
                        # shape alone, does not reach it.
                        return False
                    nested_close = pairs_by_opener.get(index + 1)
                    if nested_close is None:
                        if pairs_by_closer.get(index + 1) == index:
                            # The mark after the candidate
                            # closes the candidate's own
                            # backwards pair in this
                            # reading (the ‘ of h2’ ‘, the
                            # head's own closing mark
                            # standing after it): no nested
                            # pair stands between the
                            # candidate and the holding
                            # pair's closer at all, and the
                            # deferral, which guards the
                            # nested shape alone, does not
                            # reach it.
                            return False
                        nested_closer = pairclosers.get(active_marks[index + 1][1])
                        if nested_closer is None:
                            return False
                        # The closer arrives for this
                        # deferral only inside the
                        # holding pair, and only where
                        # it arrives unspent: a mark of
                        # its character at or before
                        # the holding pair's own closer
                        # that a pair already completed
                        # inside the holding pair took
                        # for its own closer — the ” of
                        # the inner pair “x” standing
                        # after the nested “ in
                        # « users’ “ hi “x” a! » — is
                        # that pair's closer, not the
                        # nested pair's: it stands
                        # inside the holding pair
                        # answering another opening,
                        # and its presence there no
                        # more closes the nested pair
                        # than the ” of “autre” after
                        # the holding pair does. The
                        # arrival that counts is a
                        # closer of the character inside
                        # the holding pair that no pair
                        # opened after the nested
                        # opening has taken: unpaired
                        # in this reading, or closing a
                        # pair that opened at or before
                        # the nested opening. The marks
                        # are read off the indices kept
                        # by character, between the
                        # nested opening and the holding
                        # pair's own closer.
                        places = indices_by_char.get(nested_closer, [])
                        first = bisect_right(places, index + 1)
                        last = bisect_right(places, container[1])
                        return all(
                            (opener := pairs_by_closer.get(places[k])) is not None
                            and index + 1 < opener
                            for k in range(first, last)
                        )
                    after_nested = nested_close + 1
                    if after_nested >= len(active_marks):
                        return False
                    if active_marks[after_nested][1] != pairclosers.get(
                        active_marks[container[0]][1]
                    ) or pairs_by_closer.get(after_nested) not in {
                        None,
                        container[0],
                    }:
                        return True
                    closer_pos = active_marks[after_nested][0]
                    nested_close_pos = active_marks[nested_close][0]
                    # The trail between the nested pair's
                    # closer and the holding pair's own
                    # closer. A trail of punctuation
                    # alone — no word of the text
                    # standing in it — defers on the
                    # settled test, in every reading of
                    # the position after the nested
                    # pair. A trail that carries a word
                    # of the text and punctuation with
                    # it (ici!) defers on the claimed
                    # question's own test — that
                    # question declines a trail holding
                    # a character that is no word
                    # character — only where the mark
                    # after the nested pair is the
                    # holding pair's own closer in
                    # this reading, so the trail runs
                    # to that closer here: where the
                    # mark is spent as a backwards
                    # opener or left unpaired, the
                    # holding pair closes further on
                    # in this reading, the trail does
                    # not run to its closer, and the
                    # word the trail carries is the
                    # pair's running text on the
                    # settled terms (the stray hugging
                    # its sentence mark inside
                    # ‘users’ «file» ici!’, whose pair
                    # the reading closes past the mark
                    # the nested pair's closer is
                    # followed by).
                    nonws_diff = (
                        nonws_prefix[closer_pos] - nonws_prefix[nested_close_pos + 1]
                    )
                    # The mark after the nested pair is
                    # the holding pair's own closer in
                    # this reading, or it is spent as a
                    # backwards opener against the
                    # quotation after it and the holding
                    # pair closes at that quotation's
                    # closer instead: in the second
                    # reading the trail still runs to the
                    # holding pair's own closer in
                    # position — the spent mark is that
                    # closer, read as the later pair's
                    # opener — and the claimed question's
                    # decline is read on the same terms
                    # as where the pair closes at the
                    # mark itself, as the exact readings
                    # read both (see the deferral's
                    # prose above: the one position in
                    # its three readings).
                    after_closes_container = (
                        pairs_by_closer.get(after_nested) == container[0]
                        or pairs_by_opener.get(after_nested) is not None
                    )
                    return (
                        wordrun_prefix[closer_pos]
                        - wordrun_prefix[nested_close_pos + 1]
                        == 0
                        and nonws_diff > 0
                    ) or (
                        nonws_diff
                        > word_prefix[closer_pos] - word_prefix[nested_close_pos + 1]
                        and after_closes_container
                    )

                removed.update(neutralized)
                removed.update(
                    pos
                    for pos in candidates
                    if pos not in neutralized
                    and not rescued_kept(pos)
                    and not trailing_kept(pos)
                    and (
                        (
                            active_index_of[pos] not in inside
                            and active_index_of[pos] in loose
                            and not orphaned_closer(pos)
                        )
                        or claimed_by_witness(pos)
                        or claimed_by_enclosing_pair(pos)
                        or (
                            # An elision standing before the
                            # quotation it belongs to (the l' of
                            # l'« assistant »): the witness may
                            # pair it backwards over that very
                            # quotation, with a later opening mark,
                            # where the readings above would leave
                            # it shadowed and unpaired. It is no
                            # pair's own closer — a mark that closes
                            # a pair in the witness stays — and
                            # standing inside a pair is no shelter
                            # for it: an elision before a nested
                            # quotation (the l’ of « l’« hi » »)
                            # closes nothing either. Inside a
                            # pair, it belongs to that quotation
                            # only when it stands directly before
                            # its opening mark — nothing but
                            # whitespace between, read off the
                            # counts above: a possessive inside a
                            # pair, with a phrase of the text
                            # between it and the nested pair after
                            # it (the users’ of ‘users’ old
                            # « file »’), belongs to no quotation
                            # after it, and the exact reading at
                            # one pair keeps it, as this path
                            # must. Outside every pair the witness
                            # completes, the text between is no
                            # shelter either: a word-final ’
                            # standing between two quotations,
                            # with a phrase before the next
                            # opening mark (the users’ between
                            # ‘autre’ and l’« aide »), closes
                            # nothing and is no pair's closer —
                            # the readings at one pair remove it
                            # by the flat rule, and this path
                            # reads it the same way. And a pair
                            # a closing mark opened is no
                            # quotation either: it is a backwards
                            # pair, the shadow of the mark that
                            # stole the opening it completes at,
                            # and a word-final ’ held only by
                            # such pairs is no quotation's
                            # content — the phrase between it
                            # and the opening after it is no
                            # shelter for it, as it is none
                            # outside every pair (the a’ of the
                            # cascade that took ‘a’'s opening
                            # for ici’, which pairs backwards
                            # over the words of the heads the
                            # derivation already swept, inside
                            # the pair users’ opened backwards
                            # over the text's last ‘).
                            active_index_of[pos] not in closers
                            and not orphaned_closer(pos)
                            and active_index_of[pos] + 1 < len(active_marks)
                            and active_marks[active_index_of[pos] + 1][1]
                            in openingmarks + '"'
                            and not next_closes_enclosing(active_index_of[pos])
                            and not elision_defers_to_claimed(pos, active_index_of[pos])
                            and (
                                active_index_of[pos] not in inside
                                or active_index_of[pos] not in inside_genuine
                                or nonws_prefix[
                                    active_marks[active_index_of[pos] + 1][0]
                                ]
                                == nonws_prefix[pos + 1]
                            )
                        )
                    )
                )
        if readings is not None:
            word_final = {index_of[pos] for pos in candidates}

            def shadowed(
                completed: frozenset[tuple[int, int]],
                unpaired: frozenset[tuple[int, str]],
                index: int,
                separated: bool,
            ) -> bool:
                # Whether some word-final ’ is left unpaired inside
                # the pair index completes in this reading — with a
                # completed pair between it and index, when
                # separated is asked for, or without one.
                opener = next(open_ for open_, close in completed if close == index)
                for other, _role in unpaired:
                    if other not in word_final or not opener < other < index:
                        continue
                    if not separated or not any(
                        other < open_ and close < index for open_, close in completed
                    ):
                        return True
                return False

            def honestly_completing(
                reading: tuple[frozenset[tuple[int, int]], frozenset[tuple[int, str]]],
                index: int,
            ) -> bool:
                # Whether the pair this reading completes at index
                # is the mark's own pair. It is not when the pair
                # holds an unpaired word-final ’ and no completed
                # pair of its own, and a phrase of the text stands
                # between that shadow and the mark besides the
                # mark's own word: the pair closed at the shadow,
                # and the mark is the possessive standing after
                # it, as in ‘files’ et users’. When nothing but
                # the mark's own word stands between the nearest
                # shadow and the mark, the pair's text runs on to
                # the mark: the completion is its own, and the
                # shadow is a possessive the pair contains, as in
                # ‘les fichiers des users’ ici’ — whatever the
                # mark's word looks like, a plural adjective
                # included, as in ‘les fichiers des users’
                # disponibles’. A pair that holds a completed
                # pair of its own is a quotation containing a
                # quotation, and its closer answers for the whole
                # of it, the inner possessive included.
                completed, unpaired = reading
                opener = next(open_ for open_, close in completed if close == index)
                shadows = [
                    other
                    for other, _role in unpaired
                    if other in word_final and opener < other < index
                ]
                if not shadows:
                    return True
                if any(opener < open_ and close < index for open_, close in completed):
                    return True
                pos = marks[index][0]
                start = pos
                while start and (text[start - 1].isalnum() or text[start - 1] == "_"):
                    start -= 1
                return not text[marks[max(shadows)][0] + 1 : start].strip()

            def dissolution_mark(
                opening: int, closing: int, other: int, role: str
            ) -> bool:
                # Whether the loose mark `other` is an unpaired
                # counterpart of one of the pair's ends: a closing
                # mark the opening end was there to meet, an
                # opening mark the closing end was, or a mark of
                # either role answering the end it stands in the
                # span of — on either side of the mark being
                # judged, as _pairing_admissible reads the same
                # shape on a whole reading.
                return (
                    (
                        role == "closing"
                        and marks[opening][1] == pairedopeners.get(marks[other][1], "")
                    )
                    or (
                        role == "opening"
                        and marks[closing][1] == pairedclosers.get(marks[other][1], "")
                    )
                    or (
                        role == "closing"
                        and marks[closing][1] == pairedopeners.get(marks[other][1], "")
                    )
                    or (
                        role == "opening"
                        and marks[opening][1] == pairedclosers.get(marks[other][1], "")
                    )
                )

            def pair_dissolved(
                opening: int,
                closing: int,
                unpaired: frozenset[tuple[int, str]],
                skip: int,
            ) -> bool:
                # Whether an unpaired counterpart of one of the
                # pair's ends stands anywhere inside it, on either
                # side of the mark being judged: the pair is the
                # remains of that mark's own pair, not a quotation
                # of the text between — the same judgement
                # _pairing_admissible passes on a reading, read
                # here off the one pair.
                return any(
                    other != skip
                    and opening < other < closing
                    and dissolution_mark(opening, closing, other, role)
                    for other, role in unpaired
                )

            family_mates: dict[str, dict[int, int]] = {}

            def forwards_mate_of(opening: int) -> int | None:
                # The mark the text's own forwards pairing
                # gives the opening mark at `opening`: the
                # family's marks paired left to right, each
                # closer taking the nearest pending opener —
                # the same pairing the witness path's ledgers
                # read. Built once per family over the mark
                # list. A closer the pairing gives to another
                # opening is that pair's own; only the end's
                # own mate speaks for the end.
                opener = marks[opening][1]
                if opener not in family_mates:
                    closer = pairedclosers[opener]
                    mates: dict[int, int] = {}
                    pending: list[int] = []
                    for slot, (_pos, char) in enumerate(marks):
                        if char == opener:
                            pending.append(slot)
                        elif char == closer and pending:
                            other = pending.pop()
                            mates[other] = slot
                            mates[slot] = other
                    family_mates[opener] = mates
                return family_mates[opener].get(opening)

            def inside_pair(index: int) -> bool:
                # Whether some reading leaves index unpaired inside
                # a completed pair: a possessive inside a quotation.
                # The pair that shelters the mark is its innermost
                # one, and it shelters only while no loose mark
                # inside it dissolves it — the same four
                # conditions the claim's honesty reads (see
                # pair_dissolved), on containers of either
                # direction: a dissolved backwards container
                # (»...«, ”...“) is the remains of the loose
                # mark's own pair, not a quotation holding the
                # mark, exactly as a forwards one is. Two
                # shelters survive the full reading. A loose
                # mark dissolves nothing when it and what
                # follows it are the tail of the one quotation
                # the pair also reads: the loose mark is the
                # mark immediately after the judged one, a
                # closing mark, the word-final ’ after it is
                # the pair's own last mark before its closing
                # end, and that end is the loose mark's own
                # backwards pair — the second ” inside
                # ” users’ ” admins’ “, the admins’ the pair
                # holds and the “ that answers the ” are the
                # closing of the one quotation, and the
                # shelter stands. The tail is the pair's own
                # only where its closing end completes
                # nothing forwards: an end the text's own
                # forwards pairing gives a closer of its own
                # — the “ of ” users’ ” admins’ “ ”, which
                # opens the trailing pair that end completes
                # after it — is the next quotation's opener
                # standing between the loose mark and the
                # pair's end, not this pair's tail, and the
                # loose mark before it dissolves the pair, as
                # the witness path's completion of the middle
                # closer reads it. The mate question is asked
                # only of an end whose mark opens a family, as
                # the guard on the shelter's other clause above
                # asks it: an end that is itself a closing mark
                # — the » ending a plain forwards pair — has no
                # forwards mate to ask after, and no exemption
                # is read off a question the end cannot answer.
                # Anything standing between —
                # another mark of the text, a whole pair — or
                # a loose mark that opens forwards (the « of
                # « users’ «file» « admins’ », whose pair the
                # closing end completes in the other
                # direction) leaves the dissolution standing:
                # a second possessive or elision somewhere
                # later inside the pair is the pair's content
                # or another dissolved pair's remains, not
                # this mark's tail. And a mark standing
                # immediately before the pair's closing end,
                # with nothing but whitespace between, when
                # that end is an opening mark the text's own
                # forwards pairing completes — the closer it
                # gives that very end stands later in the
                # text — stands before that quotation, not
                # inside this pair: the » users’ «file» » «
                # whose users’ hugs the final « is read as
                # the witness path reads it at scale, no
                # shelter. A later closer the pairing gives
                # to another opening (the » of «autre» after
                # » users’ «) is that pair's own and completes
                # nothing here, and an end nothing completes
                # (the “ of ” users’ ” admins’ “, which the
                # pair's own text runs on to) closes the pair
                # that holds the mark; a word of the pair's
                # own text between the mark and the end
                # (» users’ old«) leaves the shelter
                # standing too.
                for completed, unpaired in readings:
                    if not any(index == other for other, _role in unpaired):
                        continue
                    holding = [
                        (open_, close)
                        for open_, close in completed
                        if open_ < index < close
                    ]
                    if not holding:
                        continue
                    opening, closing = min(holding, key=lambda pair: pair[1] - pair[0])
                    if (
                        marks[closing][1] in openingmarks
                        and not text[marks[index][0] + 1 : marks[closing][0]].strip()
                        and forwards_mate_of(closing) is not None
                    ):
                        continue
                    if not any(
                        other != index
                        and opening < other < closing
                        and dissolution_mark(opening, closing, other, role)
                        and not (
                            closing == other + 2
                            and other + 1 in word_final
                            and other + 1 != index
                            and marks[other][1] in closingmarks
                            and marks[closing][1] in openingmarks
                            and forwards_mate_of(closing) is None
                        )
                        for other, role in unpaired
                    ):
                        return True
                return False

            def claimed(
                reading: tuple[frozenset[tuple[int, int]], frozenset[tuple[int, str]]],
                index: int,
            ) -> bool:
                # Whether a pair closes around index in this reading
                # with exactly one completed pair between index and
                # the closer, counted at the top level — a pair
                # nested inside the pair between is that pair's
                # content, not another pair standing between, as
                # the witness path's claimed question and the
                # derivation's spent-closer question count them
                # (see claimed_by_witness and
                # thief_is_spent_closer), so the three questions
                # never read a nested quotation («file “x”») as
                # one pair on one side and two on the other — that
                # pair following index directly: index then stood
                # before the nested quotation, the place a
                # possessive stands, whatever family the outer
                # pair is in. A closer that is itself an elision —
                # a word-final ’ before an opening mark — does not
                # claim the pair: it belongs to the quotation after
                # it. Neither does a ’ standing in opening
                # position, after a bracket or slash.
                completed, unpaired = reading
                if not any(index == other for other, _role in unpaired):
                    return False
                for opening, closing in completed:
                    if not opening < index < closing:
                        continue
                    # The pairs standing between index and the
                    # closer, counted at the top level: the
                    # pairs in opening order, a pair whose
                    # closer falls inside an earlier pair's span
                    # being that pair's content — the pairs of
                    # a reading are laminar, so a running
                    # furthest closer tells a nested pair from
                    # a standing one in one pass over the span.
                    top_level: list[tuple[int, int]] = []
                    covered = index
                    for open_, close in sorted(
                        (open_, close)
                        for open_, close in completed
                        if index < open_ and close < closing
                    ):
                        if close > covered:
                            top_level.append((open_, close))
                            covered = close
                    if len(top_level) != 1:
                        continue
                    nested_open, nested_close = top_level[0]
                    # The pair must be a container this
                    # reading itself signs: a mark one of
                    # the pair's ends was there to meet,
                    # left unpaired inside the pair,
                    # dissolves the pair into the
                    # remains of that mark's own pair, and
                    # a claim read off the remains is read
                    # off a pair the text does not form —
                    # the honesty the signature comparison
                    # asks of a whole reading, asked here
                    # of the one pair the claim rests on.
                    # The counterpart may stand on either
                    # side of index: the judgment the
                    # pairing's honesty makes is of the
                    # pair's whole span, and a counterpart
                    # after the claimed mark dissolves
                    # the container the same way — the
                    # loose « after users’ in « users’
                    # «file» « », standing before the
                    # pair's own », is the closing end's
                    # counterpart, and the pair read
                    # around it is that «'s own pair read
                    # backwards. In ‘»users’ old« et bon’
                    # twice over,
                    # the claim over the first bon’ rests
                    # on the backwards pair »…« spanning
                    # both copies, and the « of the first
                    # copy stands unpaired inside it,
                    # before the bon’: that pair is the
                    # «'s own pair read backwards, not a
                    # quotation holding the bon’, and the
                    # witness path's standing-opener scan
                    # refuses the same container there
                    # (see _arriving_closes_backwards).
                    if pair_dissolved(opening, closing, unpaired, index):
                        continue
                    if marks[nested_open][1] == "’":
                        # The pair between index and the
                        # closer must be a quotation the text
                        # opens, as the witness readings ask
                        # of the same shape: a pair a closing
                        # mark opened is a backwards pair a ’
                        # opened.
                        continue
                    if text[marks[index][0] + 1 : marks[nested_open][0]].strip():
                        continue
                    trailing = text[
                        marks[nested_close][0] + 1 : marks[closing][0]
                    ].strip()
                    if trailing and not all(
                        char.isalnum() or char == "_" for char in trailing
                    ):
                        continue
                    if marks[closing][1] != "’":
                        return True
                    closer_pos = marks[closing][0]
                    before_closer = text[closer_pos - 1] if closer_pos else ""
                    after_closer = (
                        text[closer_pos + 1] if closer_pos + 1 < len(text) else ""
                    )
                    # The closer is read as an elision only
                    # when the mark after it opens a
                    # following quotation: a mark that
                    # closes the pair enclosing the closer
                    # in this reading — the " of
                    # "‘users’ «file» ici’" — opens
                    # nothing, and the claim stands over it.
                    if (
                        closing in word_final
                        and after_closer
                        and after_closer in openingmarks + '"'
                        and not any(
                            close == closing + 1 and open_ < closing
                            for open_, close in completed
                        )
                    ):
                        continue
                    if before_closer in "([{/" or before_closer in openingmarks:
                        continue
                    return True
                return False

            for pos in candidates:
                index = index_of[pos]
                completing = [
                    (completed, unpaired)
                    for completed, unpaired in readings
                    if any(close == index for _open, close in completed)
                ]
                # A trailing ’ — the text's last mark, and the
                # text ends on it, with nothing but whitespace
                # after it — that some reading completes a pair
                # before is not decided here: it is
                # indistinguishable from a pair's own closer,
                # which the twin text of the comparison may read
                # it as, so it stays for the comparison to judge.
                # A mark with sentence punctuation after it
                # stands inside its sentence, not at the text's
                # edge, and the flat rule decides it like any
                # other mark that closes nothing.
                trailing = index == len(marks) - 1 and not text[pos + 1 :].strip()
                if (
                    not any(
                        honestly_completing(reading, index) for reading in completing
                    )
                    and not inside_pair(index)
                    and not (
                        trailing
                        and any(
                            close < index
                            for completed, _unpaired in readings
                            for _open, close in completed
                        )
                    )
                ):
                    removed.add(pos)
                    continue
                if completing:
                    after = text[pos + 1] if pos + 1 < len(text) else ""
                    # A completing reading reads the mark as
                    # an elision only when the mark after it
                    # opens a following quotation in that
                    # reading: a mark that closes the pair
                    # enclosing this one there — the " of
                    # "‘les fichiers des users’ ici’" —
                    # opens nothing, and the pair's own
                    # closer stands on the pair's own terms.
                    if (
                        after
                        and after in openingmarks + '"'
                        and all(
                            shadowed(completed, unpaired, index, separated=False)
                            and not any(
                                close == index + 1 and open_ < index
                                for open_, close in completed
                            )
                            for completed, unpaired in completing
                        )
                    ):
                        removed.add(pos)
                        continue
                if any(claimed(reading, index) for reading in readings):
                    removed.add(pos)
    return "".join(char for pos, char in enumerate(text) if pos not in removed)


# Quotation marks other than the ASCII single quote. punctranslate()
# turns paired ', " and “” into «» for some languages, so these are
# the marks a translation may use to render a converted pair.
quotationmarks = '"“”‘’«»'

# The directional members of quotationmarks. A converted pair has an
# opening and a closing mark; a translation may render the pair with
# any of the marks, but the balance of opening and closing marks may
# not change: a closing mark may not turn into an opening one (or the
# other way round). The ASCII double quote is directionless and can
# stand in for either side of a pair, so it only counts in the total.
openingmarks = "“‘«"
closingmarks = "”’»"

# The closing mark that pairs with each typographic opening mark, and
# the opening mark that pairs with each closing one.
pairedclosers = {"«": "»", "“": "”", "‘": "’"}
pairedopeners = {closer: opener for opener, closer in pairedclosers.items()}

# The mark a pair opened by a mark closes with, in every family the
# readings pair: the forwards families above, the directionless
# ASCII mark (a pair it opens closes with itself), and the backwards
# families, whose pairs are opened by a closing mark and closed by
# the opening mark that pairs with it.
pairclosers = {**pairedclosers, '"': '"', "”": "“", "»": "«"}

# The marks that end a sentence, for the languages this filter
# serves: the ASCII three, the Arabic question mark ؟ (U+061F) and
# the Arabic full stop ۔ (U+06D4), the sentence terminators of the
# Arabic-script languages. The Arabic comma ، and semicolon ؛ are
# not here: they stand inside a sentence, as the comma and semicolon
# do. The ellipsis … is not here either: no text this filter has
# been judged on reads it as a sentence end standing between a pair
# and its closer, and the hugged shapes measured without it
# (ici…’) already classify as the pair's own text.
sentence_endmarks = ".!?؟۔"


def _pairingroles(expected: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    """The roles of the marks left unpaired, in stack order."""
    return tuple(
        "closing"
        if mark in pairedopeners.values()
        else '"'
        if mark == '"'
        else "opening"
        for mark in expected
    )


def _family_balance(
    positions: dict[str, list[int]],
    opener: str,
    balances: dict[str, tuple[list[int], list[int], list[int]]] | None = None,
) -> tuple[list[int], list[int], list[int]]:
    # The plain balance of one quotation family over the
    # whole text: the family's combined mark positions in
    # order, the balance after each (an opening mark +1, a
    # closing mark -1), and the suffix minima of that
    # balance. Built once per family for the caller that
    # asks, and kept in the caller's cache when it passes
    # one: the buried-closer question is asked once per
    # buried mark, and the balance answers each asking in
    # the time of a search, where walking the family's
    # remaining marks for each asking is quadratic in
    # exactly the dense texts that ask it most.
    if balances is not None and opener in balances:
        return balances[opener]
    closer = pairedclosers[opener]
    merged = [(place, 1) for place in positions.get(opener, [])]
    merged += [(place, -1) for place in positions.get(closer, [])]
    merged.sort()
    places = [place for place, _delta in merged]
    balance: list[int] = []
    level = 0
    for _place, delta in merged:
        level += delta
        balance.append(level)
    suffix_min = [0] * (len(balance) + 1)
    # The sentinel stands past the last mark: with no mark
    # left, the balance never returns anywhere.
    suffix_min[len(balance)] = 10**9
    for slot in range(len(balance) - 1, -1, -1):
        suffix_min[slot] = min(balance[slot], suffix_min[slot + 1])
    result = (places, balance, suffix_min)
    if balances is not None:
        balances[opener] = result
    return result


def _backwardsopens(
    positions: dict[str, list[int]],
    pos: int,
    opener: str,
    innermost: str | None,
    balances: dict[str, tuple[list[int], list[int], list[int]]] | None = None,
    open_quotes: int = 1,
    buried_positions: dict[str, list[int]] | None = None,
) -> bool:
    """
    Whether a buried closing mark opens a backwards pair instead.

    The mark is waited for by an outer pair while another pair is
    nested inside it. It can still open a backwards pair of its own
    when that pair's opener arrives before the innermost pair's
    closer does: the backwards pair then lives and dies inside the
    innermost pair, and the outer pair is closed by its own mark
    later. When the innermost closer comes first, the two pairs
    would cross, and the mark cannot open here. When the
    innermost closer never arrives at all, the answer turns on
    what the innermost frame is. A frame a closing mark opened
    — a pair written backwards, an elision's shadow — is no
    container the text wrote: the marks in its span stand there
    on the shadow's own terms, and a backwards pair opened in
    that span is read as it is read anywhere else in it (the
    ”file“ inside the span of users’, in “users’ ”file“”, is
    the backwards pair the text wrote there, and the users’
    is judged as standing before it). A frame that waits for
    nothing — a leftover half a repair holds open, in the
    exploration's terms — is no container either, and the
    mark is read the same way. A frame an opening mark
    opened is a quotation the text wrote, and a closer that
    never arrives means there is no such pair: the buried mark
    is read against the pairs below the dead frame, as the
    crossing machinery reads it — a backwards pair opened over
    a frame that never closes spends the closers of the pairs
    that do stand, and the marks they hold are judged on a
    pairing no reading completes (the » of « users’ « hi “x »,
    spent backwards against a later « because the “ inside the
    nested pair was never answered, left the container's own
    closer to close a pair two quotations on and the container
    itself unclosed).
    """

    def nextpos(mark: str | None) -> int | None:
        places = positions.get(mark, [])
        index = bisect_right(places, pos)
        return places[index] if index < len(places) else None

    opening = nextpos(opener)
    if opening is None:
        return False
    # The arrangement above has a last clause: the
    # outer pair is closed by its own mark later. A
    # mark of the buried character must stand after
    # the opener that would close the backwards pair —
    # where none stands, the backwards pair spends the
    # only closer the outer pair will ever see, and
    # the marks it holds are judged on a pairing no
    # reading completes: the » of « users’ » «, spent
    # backwards against the final «, left the « pair
    # unclosed and the possessive loose outside every
    # pair, where the readings close the « pair at the
    # » and hold the possessive inside it. The mark
    # that remains need not be that pair's own closer
    # in the event — a later buried mark may itself
    # open backwards in its turn, and be refused or
    # not on the same terms — but with no mark of the
    # character left at all, the refusal is already
    # decided here.
    # The mark that stands later is read off the
    # text the pairing is about (buried_positions,
    # where a caller supplies it): a re-reading over
    # marks a derivation neutralized reads that
    # derivation's leavings in its own marks, and an
    # absence there may be the derivation's own
    # doing — a shadow it already judged spends
    # nothing, and the outer pair's own mark is not
    # refused on the word of a text the derivation
    # rewrote. The t’ of “ !’ ‘a x’ h1’ ‘b « t’ ‘c »
    # h2’ ‘d ” opens its backwards pair in the
    # re-reading against the ‘ after it: the ’ that
    # stands after that ‘ in the text is the h2’,
    # and the re-reading's own marks, which no
    # longer hold it, would read its absence as the
    # text's and refuse a pair the text signs.
    buried_places = (buried_positions or positions).get(pairedclosers[opener], [])
    if bisect_right(buried_places, opening) >= len(buried_places):
        return False
    closing = nextpos(innermost)
    if closing is None:
        return innermost is None or innermost in openingmarks
    frame_opener = pairedopeners.get(innermost) if innermost else None
    if frame_opener is None or frame_opener == innermost:
        if innermost == '"':
            # The " frame's closer is a " mark of its own.
            # With a single " frame standing, the " marks
            # after the candidate pair among themselves:
            # only an odd remainder reaches the frame. An
            # even count — the two marks of "autre", a pair
            # of the text's own — leaves the frame with no
            # closer at all, and the answer is the one the
            # no-closer case gives. With two or more "
            # frames standing, the text is inside a nested
            # " structure the marks continue: the first of
            # them closes the innermost frame, as the rank
            # rule reads the same shape in frame_dead, and
            # the ordinary comparison decides.
            quote_places = positions.get('"', [])
            if (
                len(quote_places) - bisect_right(quote_places, pos)
            ) % 2 == 0 and open_quotes < 2:
                return False
        return opening < closing
    # The question the balance answers is only whether the
    # frame has a closer of its own at all: the first mark
    # of the frame's family that a pair of that family
    # opened in between does not speak for. A later balanced
    # pair of the family (the “y” after an unclosed “)
    # supplies a closer of its own; counting it as the
    # frame's validates a backwards pair the frame's span
    # cannot hold, on a closer that was never the frame's.
    # Where a closer of the family does stand unspoken for,
    # the frame's closer arrives, and the comparison above
    # stands as it was — the order read off the next mark
    # of the closer's character, nested pairs and all: the
    # balance does not re-read an order the text settles, it
    # only refuses to read a frame's death off another
    # pair's closer. Where no closer stands unspoken for,
    # the frame's closer never arrives, and the answer is
    # the one the no-closer case gives, by the frame's kind.
    # The balance reads the walk's own depth: read from the
    # candidate on, the depth under the family's marks is
    # the balance less its level at the candidate, and a
    # closer stands unspoken for exactly where that depth
    # would fall below nothing — where the balance dips
    # under the level it stood at at the candidate.
    places, balance, suffix_min = _family_balance(positions, frame_opener, balances)
    start = bisect_right(places, pos)
    base = balance[start - 1] if start else 0
    if suffix_min[start] < base:
        return opening < closing
    return innermost is None or innermost in openingmarks


def _arriving_closes_backwards(
    positions: dict[str, list[int]],
    marks: list[tuple[int, str]],
    index: int,
    char: str,
    empty_pair: bool = True,
) -> bool:
    """
    Whether an opening mark arriving over a backwards pair is
    that pair's own closer, rather than a nested pair's opener.

    The mark opens a pair nested inside the backwards pair only
    when that pair closes inside it: its own closer arriving
    before the next mark of the arriving mark's own character,
    the mark that would close the backwards pair in the nested
    reading (see _backwardsopens, which reads a buried closing
    mark on the same terms). Where that order does not stand —
    no nested closer ahead of it, or the next mark of its own
    character first — no nested pair closes inside, and the
    arriving mark is the backwards pair's closer. One nested
    reading is read on its face: a closer arriving as the very
    next mark makes the arriving mark the opener of an empty
    pair standing as a unit (the « of « »), a pair the greedy
    reading completes on the spot, and such a mark is no
    backwards pair's closer either.

    The very next mark is read off the mark list at the
    arriving mark's own index — the marks stand in text
    order, so the next mark of any character is the list's
    next entry — never by scanning every character's
    positions for the least of them, a scan whose cost a
    repeated shape paid once per arriving mark.
    """
    pos = marks[index][0]

    def nextpos(mark: str) -> int | None:
        places = positions.get(mark, [])
        place = bisect_right(places, pos)
        return places[place] if place < len(places) else None

    nested_close = nextpos(pairedclosers[char])
    if nested_close is None:
        return True
    # The arriving mark opens a pair that closes at
    # the very next mark — an empty pair standing
    # as a unit (the « of « » after l’) — and a
    # pair the greedy reading completes on the spot
    # is no backwards pair's closer: the backwards
    # pair it was asked over is left standing, as
    # the readings leave it. The unit is read only
    # where the question is asked on the retirement's
    # terms (empty_pair): completing the pair below
    # there retires the ’ frames standing over it, a
    # destructive completion the unit defeats. Where
    # the pair below is the scan's top frame and the
    # completion is the scan's own first move, the
    # order alone decides: the “ of “users’ ”file“”
    # is followed by its own closer as the very next
    # mark, and the pair the text wrote is the
    # backwards ”file“ it closes, not the “” the two
    # marks would spell after it.
    if empty_pair and index + 1 < len(marks) and marks[index + 1][0] == nested_close:
        return False
    next_same = nextpos(char)
    if next_same is None or next_same < nested_close:
        return True
    # The nested reading the order above admits —
    # the arriving mark opens a pair that closes at
    # nested_close, and the backwards pair closes at
    # next_same — stands only where the marks between
    # the arriving mark and its closer are the nested
    # pair's own content: an opening mark among them
    # whose pair is still open at nested_close would
    # stand inside the nested pair and close outside
    # it, so the two pairs cross and no reading signs
    # the nesting. The closer that arrives there is
    # then no nested pair's closer at all: it is the
    # first mark of a shape of its own — the » of a
    # following ‘»...«’, which opens that copy's
    # backwards pair and is answered by its own « —
    # and the arriving mark is the backwards pair's
    # closer, as the readings of the single copy read
    # it. A closing mark among them closes the
    # innermost pair the scan has open, or is a
    # pair's content or an outer pair's closer, and
    # answers nothing here: only an opener left
    # standing breaks the nesting. The scan is the
    # marks between the two, read once: the closer's
    # own character never stands among them, by the
    # order that named it the next of its character.
    unclosed: list[str] = []
    for next_index in range(index + 1, len(marks)):
        next_pos, next_char = marks[next_index]
        if next_pos >= nested_close:
            break
        if next_char in pairedclosers:
            unclosed.append(pairedclosers[next_char])
        elif next_char == '"':
            if unclosed and unclosed[-1] == '"':
                unclosed.pop()
            else:
                unclosed.append('"')
        elif unclosed and unclosed[-1] == next_char:
            unclosed.pop()
    return bool(unclosed)


def _outer_pair_reads_head(
    positions: dict[str, list[int]],
    marks: list[tuple[int, str]],
    frames: list[tuple[int, str, str]],
    open_forward: list[int],
    consumed_closers: set[int],
    container: int,
    open_index: int,
    frame_answer: dict[int, int | None],
) -> bool:
    """
    Whether a forwards pair still open around a closed
    container is the head's own reading pair.

    The pair reads the head as its content where it
    completes around it: a forwards frame that opened
    before the container, whose own closer arrives after
    the head and is no completed pair's closer taken by
    an opener standing inside the frame — and over
    which no pair still open inside it awaits the same
    closer: a head standing inside a pair still open
    is read by that pair's cascade, the innermost one
    standing over it, and an outer pair beyond it is
    not the pair the head is read by, however its own
    closer stands. A loose opener fails the question
    on its face — its closer never arrives, or its
    only closer was taken by a pair opened inside
    it — and no cascade of its own ever reads the
    head (see _backwardsopens, which reads the marks
    ahead on the same terms).

    The pair reads the head, further, only where the
    head is one of a cascade standing inside it:
    another head — a backwards pair's frame — stands
    between the frame and this head, in flight in the
    same derivation. A frame is a head of the cascade
    on the derivation's own record: the frame holds a
    claim, the opening a walk of the cascade
    registered it claiming (see frame_answer in
    _witness_reading_pass). A ’ frame holding no
    claim — a possessive no walk registered, the
    admins’ standing inside the pair on its way
    nowhere, its claim asked and answered with no
    opening — is a bystander standing in the pair,
    not a head of any cascade: its standing between
    the frame and the head reads the head into no
    cascade, and the pair around it reads the head
    no more than it reads the bystander. The steal
    shapes are that cascade: the “ that closes at the
    text's end over a repeated unit reads every head
    of the unit because the units' derivations
    interlock, each head judged while another head of
    the cascade stands below it. A lone head under a
    closed pair is read by its own container's
    cascade, however the pair stands around it: a
    “ ... ” closed over a single « l’ ‘ » and the
    head after it satisfies every clause above on
    the pair's own terms, and standing the leg down
    for it acquitted a head no cascade was reading —
    the head is an elision of its own text, and the
    pair around it a bystander. The same refusal ends
    the wrapped cascade's peeling: under a different
    family's wrapper each unit's head stands alone in
    its derivation, so no unit is read by the
    wrapper's cascade either.

    The closer positions a completed pair already
    took are the caller's to keep, one O(1) entry per
    completion (see _witness_reading_pass): a closer
    standing there closed the pair that took it, not
    this frame's. A completed pair spanning the frame
    itself cannot stand — the frame stands open — so
    every consumed closer after the head was taken by
    a pair opened inside the frame. The frame's own
    awaited closer is read off its opening mark (see
    pairclosers), never rebuilt from the stack.
    """
    head_pos = marks[open_index][0]
    # The two questions the loop asks of the stack are
    # read off the stack once, not once per forwards
    # frame: the last frame awaiting each character
    # (a frame still open inside the pair awaiting the
    # same closer is the greatest frame awaiting it),
    # and the ’ frames holding a claim, in stack order
    # (the cascade question is a search over that
    # order). Asked per frame over the whole stack,
    # the two scans made the question cubic over a
    # repeated shape: a head for every unit, a
    # forwards frame for every wrapper, and the whole
    # stack walked for each pair of them.
    last_awaiting: dict[str, int] = {}
    cascade: list[int] = []
    for f_index, awaited, f_own in frames:
        last_awaiting[awaited] = f_index
        if f_own == "’" and frame_answer.get(f_index) is not None:
            cascade.append(f_index)
    for frame in open_forward:
        if frame >= container:
            continue
        awaited = pairclosers[marks[frame][1]]
        if last_awaiting.get(awaited, -1) > frame:
            continue
        slot = bisect_right(cascade, frame)
        if slot >= len(cascade) or cascade[slot] >= open_index:
            continue
        places = positions.get(awaited, [])
        # The closers after the head are indexed, not
        # sliced: copying the suffix of the family's
        # places for every head paid the family's
        # whole remaining length per head.
        for place in range(bisect_right(places, head_pos), len(places)):
            if places[place] not in consumed_closers:
                return True
    return False


def quotepairing(text: str) -> tuple[tuple[int, ...], tuple[str, ...]] | None:
    """
    Return the pairing signature of text, or None on a crossing mismatch.

    The signature is the depth of each completed pair, in completion
    order, followed by the roles of the marks left unpaired: "opening"
    for an opening mark left unclosed, "closing" for a closing mark
    whose backwards pair is left open, and '"' for an unpaired ASCII
    double quote. The family and the direction of a pair do not enter
    the signature: a converted pair may be rendered with any of the
    typographic marks, forwards or backwards. What is judged is that
    the pairs nest the same way and that the same roles are left over.

    A typographic opening mark is closed by the mark of its own family:
    ‘ is closed by ’, not by ». Marks of different families therefore
    cannot cancel each other out. A pair written backwards (»…«) scans
    as a pair too, as it did before this check existed, also nested
    inside another pair: a closing mark that no open pair is waiting
    for starts such a backwards pair, whose opener is due later. A
    closing mark that an outer pair is waiting for, arriving while
    another pair is nested inside it, opens a backwards pair of its
    own when that pair closes inside the innermost pair (see
    _backwardsopens); only when the two readings would cross is the
    signature None, and the caller judges by the counts alone. The
    ASCII double quote is directionless and pairs with itself; the
    ASCII single quote is not judged here, its counts are the
    caller's.
    """
    positions: dict[str, list[int]] = {}
    for pos, char in enumerate(text):
        if char in quotationmarks:
            positions.setdefault(char, []).append(pos)
    balances: dict[str, tuple[list[int], list[int], list[int]]] = {}

    expected: list[str] = []
    waiting: Counter[str] = Counter()
    completed: list[int] = []
    for pos, char in enumerate(text):
        if char in pairedclosers:
            if expected and expected[-1] == char:
                # This opener closes a pair written backwards.
                completed.append(len(expected))
                expected.pop()
                waiting[char] -= 1
            else:
                expected.append(pairedclosers[char])
                waiting[pairedclosers[char]] += 1
        elif char in closingmarks:
            if expected and expected[-1] == char:
                completed.append(len(expected))
                expected.pop()
                waiting[char] -= 1
            elif waiting[char] == 0:
                # No open pair is waiting for this mark: it starts a
                # pair written backwards, whose opener is due later.
                expected.append(pairedopeners[char])
                waiting[pairedopeners[char]] += 1
            elif _backwardsopens(
                positions,
                pos,
                pairedopeners[char],
                expected[-1],
                balances,
                expected.count('"'),
            ):
                # An outer pair is waiting for this mark, but it opens
                # a backwards pair that closes inside the innermost
                # pair instead of crossing the two.
                expected.append(pairedopeners[char])
                waiting[pairedopeners[char]] += 1
            else:
                return None
        elif char == '"':
            if expected and expected[-1] == '"':
                completed.append(len(expected))
                expected.pop()
                waiting['"'] -= 1
            else:
                expected.append('"')
                waiting['"'] += 1
    return (tuple(completed), _pairingroles(expected))


def _leftoverrole(char: str) -> str:
    """The role of a mark left unpaired: what it leaves open."""
    if char in pairedclosers:
        return "opening"
    if char in closingmarks:
        return "closing"
    return '"'


# The exploration of alternative pairing readings is bounded: a
# comparison with a side whose readings cannot be enumerated
# within the budget is judged by the counts the check used before
# the pairing comparison existed (see _pairing_verdict). The
# budget is a cost bound, not a second semantics, and it is what
# keeps a text of hundreds of pairs anywhere near the greedy
# scan's cost.
_SIGNATURE_BUDGET = 5_000


def _pairing_doomed(
    marks: list[tuple[int, str]],
    completed: frozenset[tuple[int, int]],
    leftovers: frozenset[tuple[int, str]],
    stack: tuple[tuple[int, str | None, str], ...],
) -> bool:
    """
    Whether a partial reading can never become maximal.

    Two leftovers of one family with opposite roles (or two ASCII
    double quotes) are a dissolution when they sit in the same gap
    of the pairing forest (see _pairing_maximal). A completed pair
    that holds one of them in and the other out separates them for
    good, and an open pair whose opener sits between them may
    still complete around the later one and separate them; with
    neither, no completion to come can separate them — every pair
    completed later either holds both or neither — so the partial
    reading is already the dissolution the maximality check would
    reject at the end, and it is pruned here instead. The prune
    changes no verdict: it only stops exploring readings whose
    outcome is already decided.
    """
    items = sorted(leftovers)
    spans = list(completed)
    openers = [entry[0] for entry in stack]
    for first, (u, role_u) in enumerate(items):
        for second in range(first + 1, len(items)):
            v, role_v = items[second]
            char_u, char_v = marks[u][1], marks[v][1]
            if char_u == '"' or char_v == '"':
                if char_u != char_v:
                    continue
            else:
                family_u = char_u if char_u in pairedclosers else pairedopeners[char_u]
                family_v = char_v if char_v in pairedclosers else pairedopeners[char_v]
                if family_u != family_v or role_u == role_v:
                    continue
            if any(
                (open_ < u < close) != (open_ < v < close) for open_, close in spans
            ):
                continue
            if any(u < opener < v for opener in openers):
                continue
            return True
    return False


def _one_word_between(
    text: str, marks: list[tuple[int, str]], opening: int, closing: int
) -> bool:
    """Whether the text between two marks is exactly one word."""
    span = text[marks[opening][0] + 1 : marks[closing][0]]
    return bool(span) and span.isalpha()


def _backwards_blocked(
    text: str,
    marks: list[tuple[int, str]],
    open_marks: tuple[tuple[int, str | None, str], ...],
    completed: frozenset[tuple[int, int]],
    leftovers: frozenset[tuple[int, str]],
    opener: int,
    closing: int,
    hug_cache: dict[tuple[int, int], bool],
) -> bool:
    """
    Whether completing the backwards pair opened at opener is
    already the laundering _pairing_admissible rejects at the end.

    The pair completes into the level of the pair below it on the
    stack (or the top level): an unpaired opening mark of that
    level, before the pair and inside no completed pair, has the
    pair's own container set whatever the pairs around them go on
    to do — the completed pairs that will hold the mark are exactly
    the ones that will hold the pair. So the end check's verdict
    on this pair is already decided, and the reading is pruned
    here instead of at the end. The prune changes no verdict: it
    only stops exploring readings whose outcome is decided. A
    pair that hugs a single word is never the laundering — it is
    a word citation (see _pairing_admissible) — so it is never
    blocked here either.
    """
    hug = hug_cache.get((opener, closing))
    if hug is None:
        hug = hug_cache[opener, closing] = _one_word_between(
            text, marks, opener, closing
        )
    if hug:
        return False
    parent = open_marks[-2][0] if len(open_marks) >= 2 else -1
    return any(
        role == "opening"
        and parent < index < opener
        and not any(open_ < index < close for open_, close in completed)
        for index, role in leftovers
    )


def _pairing_admissible(
    text: str,
    marks: list[tuple[int, str]],
    completed: frozenset[tuple[int, int]],
    unpaired: frozenset[tuple[int, str]],
) -> bool:
    """
    Whether a maximal reading is an honest reading of the marks.

    Both properties are judged on the finished reading, not on
    the steps that produced it. First, no retired mark may be one
    that could have completed a pair. A leftover held directly
    inside a completed pair of its own family — a closing mark
    under that family's opener, or an opening mark over its
    closer — is a mark one of the pair's ends was there to meet:
    reading the pair as complete around it, and the mark as a
    stray, dissolves the structure the marks form (in ‘A «B» C’
    the stray » inside the outer pair is the closer the pair
    crossed to reach, not a stray the text wrote). Only the
    innermost pair holding the mark is judged: a mark inside a
    deeper pair is that pair's business, and a mark of another
    family inside a pair is an ordinary stray. The ASCII double
    quote has no family and is never judged this way. In a pair
    written backwards the two ends stand exchanged — a closing
    mark opens the pair, an opening mark closes it — and the
    judgment is the same at either end: a leftover that is the
    counterpart of the pair's closing end, or of its opening
    end, is a mark one of the ends was there to meet, and
    reading the pair as complete around it dissolves the pair
    the same way.

    Second, a pair written backwards (»…«) is a quotation of the
    text between its marks. Read at a level where an unpaired
    opening mark precedes it in the same gap — inside the same
    completed pairs, or none — the backwards pair is not a
    quotation the text wrote: it is the remains of that opening
    mark's own pair, laundered into a pair the marks do not form
    (the ‘ of ‘File» does not pair with the « that follows it).
    The greedy scan never produces such a reading — it leaves the
    opening mark's pair open around the backwards one — so the
    exploration may not produce it either. Unless the backwards
    pair hugs a single word: a word citation is a quotation in
    its own right, and a loose opening earlier in the gap does
    not explain it away (in ‘note and »File« the backwards pair
    renders the source's pair for File, not the remains of the
    unclosed note's).

    A backwards pair may not hold, directly inside it, a
    completed pair its own closing mark opens, either: that
    pair is a quotation the closing mark wrote, and the
    backwards pair read around it is made of the quotation's
    frame, not of the text between its marks. A pair the
    closing mark opens deeper down, inside a pair of another
    family the backwards pair legitimately holds, is that
    pair's business, not the backwards pair's. And at the top level, a backwards pair spanning more
    than one word in a reading that leaves a closing mark
    unpaired at that level is not a quotation either: the level
    holds a closer nothing pairs with, and the span read
    backwards between two of the level's closing marks is the
    level's own structure, not a quotation inside it.
    """
    spans = list(completed)
    for index, role in unpaired:
        char = marks[index][1]
        if char == '"':
            continue
        innermost: tuple[int, int] | None = None
        for span in spans:
            if span[0] < index < span[1] and (
                innermost is None or span[1] - span[0] < innermost[1] - innermost[0]
            ):
                innermost = span
        if innermost is None:
            continue
        if role == "closing" and marks[innermost[0]][1] == pairedopeners[char]:
            return False
        if role == "opening" and marks[innermost[1]][1] == pairedclosers[char]:
            return False
        if role == "closing" and marks[innermost[1]][1] == pairedopeners[char]:
            return False
        if role == "opening" and marks[innermost[0]][1] == pairedclosers[char]:
            return False
    for opening, closing in spans:
        char = marks[opening][1]
        if char not in closingmarks or pairedopeners[char] != marks[closing][1]:
            continue
        if _one_word_between(text, marks, opening, closing):
            continue
        if any(
            marks[inner_open][1] == marks[closing][1]
            and not any(
                opening < between_open < inner_open
                and inner_close < between_close < closing
                for between_open, between_close in spans
            )
            for inner_open, inner_close in spans
            if opening < inner_open and inner_close < closing
        ):
            return False
        containers = frozenset(
            span for span in spans if span[0] < opening and closing < span[1]
        )
        for index, role in unpaired:
            if (
                frozenset(span for span in spans if span[0] < index < span[1])
                != containers
            ):
                continue
            if role == "opening" and index < opening:
                return False
            if role == "closing" and not containers:
                return False
    return True


def _pairing_signatures(
    text: str, repair: bool
) -> set[tuple[tuple[int, ...], tuple[str, ...]]] | None:
    """
    The pairing signatures text admits, or None over budget.

    A signature is the multiset of the depths of the completed
    pairs — a pair's depth is one plus the number of pairs that
    contain it and are themselves completed, so a completed pair
    inside an unclosed pair counts at depth 1, and reordering
    sibling clauses cannot change the multiset — followed by the
    roles of the marks left unpaired, in text order. The greedy
    scan of quotepairing() returns one reading; the same marks
    often admit others (a mark read as a closer can open a pair
    written backwards instead, nested where the greedy scan saw a
    sibling), and the readings are the same quotation structure,
    so both sides of the comparison are given their whole space of
    readings. With repair, the readings also include the ones that
    match two leftover halves of opposite roles as the pair they
    belong to: a source whose own marks are mismatched («note”)
    may be rendered by a target that pairs them («note»), in
    either family and either direction. A repair reading must
    extend one single admissible plain reading of the same
    text — the witness set is filtered by the same honesty as
    the readings themselves, since a repair that extends a
    reading the comparison would not sign only carries that
    reading's dishonesty into a pair: its
    completed pairs include that reading's pairs, its leftovers
    are among that reading's leftovers, and the pairs it adds
    pair only marks that reading left over — a pair a plain
    reading completes is never dissolved to feed a repair, and
    two readings' leftovers are never pooled into a structure
    neither reading has. Only maximal readings count — a reading
    that leaves two marks of a pair unpaired while they could
    have paired with each other is a dissolution of the
    structure, not a reading of it (see _pairing_maximal) — and
    a reading that is not honest about its own marks is not a
    reading either (see _pairing_admissible). The exploration
    is a dynamic program over the marks, bounded by a state
    budget.
    """
    readings = _admissible_readings(text, repair)
    if readings is None:
        return None
    signatures = set()
    signatures.update(starmap(_reading_signature, readings))
    return signatures


def _reading_signature(
    completed: frozenset[tuple[int, int]],
    unpaired: frozenset[tuple[int, str]],
) -> tuple[tuple[int, ...], tuple[str, ...]]:
    """The signature of one reading: pair depths, leftover roles."""
    roles = tuple(role for _index, role in sorted(unpaired))
    depths = tuple(
        sorted(
            1
            + sum(
                1
                for other_open, other_close in completed
                if other_open < opening and closing < other_close
            )
            for opening, closing in completed
        )
    )
    return (depths, roles)


def _admissible_readings(
    text: str, repair: bool
) -> set[tuple[frozenset[tuple[int, int]], frozenset[tuple[int, str]]]] | None:
    """
    The admissible maximal readings of text, or None over budget.

    The reading construction of _pairing_signatures: with
    repair, the repair readings that extend one admissible
    plain reading; the survivors are filtered by the same
    honesty the signature comparison applies.
    """
    marks = [(pos, char) for pos, char in enumerate(text) if char in quotationmarks]
    if repair:
        plain = _pairing_readings(text, None)
        if plain is None:
            return None
        plain = {
            (completed, unpaired)
            for completed, unpaired in plain
            if _pairing_admissible(text, marks, completed, unpaired)
        }
        repairable = frozenset(
            index for _completed, unpaired in plain for index, _role in unpaired
        )
        readings = _pairing_readings(text, repairable)
        if readings is not None:
            readings = {
                (completed, unpaired)
                for completed, unpaired in readings
                if any(
                    plain_completed <= completed and unpaired <= plain_unpaired
                    for plain_completed, plain_unpaired in plain
                )
            }
    else:
        readings = _pairing_readings(text, None)
    if readings is None:
        return None
    return {
        (completed, unpaired)
        for completed, unpaired in readings
        if _pairing_admissible(text, marks, completed, unpaired)
    }


def _pairing_readings(
    text: str, repairable: frozenset[int] | None
) -> set[tuple[frozenset[tuple[int, int]], frozenset[tuple[int, str]]]] | None:
    """
    The maximal readings of text, as (completed, unpaired) pairs.

    With repairable None, no repair readings are explored. With a
    set of mark indices, the readings also include the repairs
    that re-pair two of those marks (see _pairing_signatures).
    Returns None when the state budget is exceeded.
    """
    marks = [(pos, char) for pos, char in enumerate(text) if char in quotationmarks]
    positions: dict[str, list[int]] = {}
    for pos, char in enumerate(text):
        if char in quotationmarks:
            positions.setdefault(char, []).append(pos)
    balances: dict[str, tuple[list[int], list[int], list[int]]] = {}
    # A backwards pair whose marks hug one word (»hi«) is a
    # quotation of that word; a closer that could close the
    # innermost pair may open such a pair instead, and a closer
    # that starts a backwards pair further away may not. glued[i]
    # tells whether mark i is a closer whose backwards opener is
    # the very next mark and whose in-between text is exactly one
    # word — letters only, no space, no punctuation.
    glued = [
        char in closingmarks
        and index + 1 < len(marks)
        and marks[index + 1][1] == pairedopeners[char]
        and bool(text[pos + 1 : marks[index + 1][0]])
        and text[pos + 1 : marks[index + 1][0]].isalpha()
        for index, (pos, char) in enumerate(marks)
    ]
    # A state is the stack of open marks (their index, the mark
    # that completes them — None for a broken half kept for repair
    # — and the mark itself), the completed pairs (their two
    # indices), and the marks retired as leftovers. A completed
    # pair's depth is the number of completed pairs around it, so
    # it is read off the pair spans at the end and needs no
    # bookkeeping of its own. Two broken halves repair each other
    # only as consecutive leftovers — no leftover mark between
    # them — which the leftover set already records.
    states: set[
        tuple[
            tuple[tuple[int, str | None, str], ...],
            frozenset[tuple[int, int]],
            frozenset[tuple[int, str]],
        ]
    ] = {((), frozenset(), frozenset())}
    hug_cache: dict[tuple[int, int], bool] = {}
    spent = 0
    for index, (pos, char) in enumerate(marks):
        role = _leftoverrole(char)
        awaited = pairedclosers.get(char) or pairedopeners.get(char) or '"'
        new: set = set()
        for stack, completed, leftovers in states:
            # Retiring innermost open marks as leftovers is a choice
            # at every mark, so expand the retire variants first. A
            # frame whose awaited mark is the current one is not
            # retired at it: a mark that completes the innermost
            # pair is not read as skipping that pair to complete an
            # outer one — the marks pair innermost first, as the
            # greedy scan reads them, and a frame left open by its
            # own closer arriving is a frame the text closed.
            variants = [(stack, leftovers)]
            rest, retired = stack, leftovers
            while rest and rest[-1][1] != char:
                retired |= {(rest[-1][0], _leftoverrole(rest[-1][2]))}
                rest = rest[:-1]
                variants.append((rest, retired))
            for open_marks, gone in variants:
                matching = bool(open_marks) and open_marks[-1][1] == char
                if matching and not (
                    open_marks[-1][2] in closingmarks
                    and _backwards_blocked(
                        text,
                        marks,
                        open_marks,
                        completed,
                        gone,
                        open_marks[-1][0],
                        index,
                        hug_cache,
                    )
                ):
                    # The mark completes the innermost open pair.
                    new.add(
                        (
                            open_marks[:-1],
                            completed | {(open_marks[-1][0], index)},
                            gone,
                        )
                    )
                # The mark opens a pair of its own, or is a leftover.
                # A closing mark that does not complete the innermost
                # pair opens a pair written backwards on the greedy
                # scan's own terms: when no open pair waits for the
                # mark, or when its backwards pair closes inside the
                # innermost pair (see _backwardsopens). Instead of
                # completing the innermost pair, a mark may open a
                # backwards pair only when glued to its opener
                # around one word.
                if char in pairedclosers or char == '"':
                    opens = True
                elif matching:
                    opens = glued[index]
                else:
                    opens = not any(entry[1] == char for entry in open_marks) or (
                        bool(open_marks)
                        and _backwardsopens(
                            positions,
                            pos,
                            pairedopeners[char],
                            open_marks[-1][1],
                            balances,
                            sum(1 for entry in open_marks if entry[1] == '"'),
                        )
                    )
                if opens:
                    new.add(
                        (
                            (*open_marks, (index, awaited, char)),
                            completed,
                            gone,
                        )
                    )
                new.add((open_marks, completed, gone | {(index, role)}))
                if repairable is not None and role != '"' and index in repairable:
                    # The mark is a leftover half pair, kept open so
                    # a later leftover of the other role can repair
                    # it, or it repairs the innermost broken half —
                    # only when no leftover mark sits between the
                    # two halves. Both halves must be marks a plain
                    # maximal reading leaves unpaired (the repairable
                    # set), so a repair never dissolves a pair a
                    # plain reading completes.
                    new.add(
                        (
                            (*open_marks, (index, None, char)),
                            completed,
                            gone,
                        )
                    )
                    if (
                        open_marks
                        and open_marks[-1][1] is None
                        and open_marks[-1][0] in repairable
                        and _leftoverrole(open_marks[-1][2]) != role
                        and not any(
                            open_marks[-1][0] < leftover_index
                            for leftover_index, _role in gone
                        )
                        and not (
                            open_marks[-1][2] in closingmarks
                            and pairedopeners[open_marks[-1][2]] == char
                            and _backwards_blocked(
                                text,
                                marks,
                                open_marks,
                                completed,
                                gone,
                                open_marks[-1][0],
                                index,
                                hug_cache,
                            )
                        )
                    ):
                        new.add(
                            (
                                open_marks[:-1],
                                completed | {(open_marks[-1][0], index)},
                                gone,
                            )
                        )
        states = {
            state
            for state in new
            if len(state[2]) < 2
            or not _pairing_doomed(marks, state[1], state[2], state[0])
        }
        spent += len(states)
        if spent > _SIGNATURE_BUDGET:
            return None
    readings = set()
    for stack, completed, leftovers in states:
        unpaired = leftovers | {(entry[0], _leftoverrole(entry[2])) for entry in stack}
        if not _pairing_maximal(marks, completed, unpaired):
            continue
        readings.add((completed, unpaired))
    return readings


def _pairing_maximal(
    marks: list[tuple[int, str]],
    completed: frozenset[tuple[int, int]],
    unpaired: frozenset[tuple[int, str]],
) -> bool:
    """
    Whether a reading leaves no two leftovers that could pair.

    Two unpaired marks of one family, one of each role (or two
    ASCII double quotes), form a pair of their own whenever no
    completed pair holds one of them in and the other out — they
    sit in the same gap of the pairing forest. A reading that
    leaves such a pair unpaired is not a reading of the text's
    structure but a dissolution of it, so it does not count: the
    nested pair of «He said “hi”» may not be read as two strays
    just because the sibling rendering «He» «hi» needs the marks
    unpaired elsewhere.
    """
    spans = list(completed)
    gaps: dict[frozenset[tuple[int, int]], list[tuple[int, str]]] = {}
    for index, role in unpaired:
        gap = frozenset(span for span in spans if span[0] < index < span[1])
        gaps.setdefault(gap, []).append((index, role))
    for gap_leftovers in gaps.values():
        roles_by_family: dict[str, set[str]] = {}
        for index, role in gap_leftovers:
            char = marks[index][1]
            if char == '"':
                if '"' in roles_by_family:
                    return False
                roles_by_family['"'] = set()
                continue
            family = char if char in pairedclosers else pairedopeners[char]
            roles = roles_by_family.setdefault(family, set())
            roles.add(role)
            if roles == {"opening", "closing"}:
                return False
    return True


def _push_pending(
    pending: list[int],
    pending_counts: Counter[str],
    pending_depths: dict[str, list[int]],
    index: int,
    char: str,
) -> None:
    """Enter a frame on the completion's stack, and on its records."""
    pending_depths.setdefault(char, []).append(len(pending))
    pending.append(index)
    pending_counts[char] += 1


def _cut_pending(
    pending: list[int],
    pending_counts: Counter[str],
    pending_depths: dict[str, list[int]],
    quote_depths: list[int],
    spoken_stack: list[tuple[int, int]],
    marks: list[tuple[int, str]],
    cut: int,
) -> None:
    """Cut the completion's stack back to a depth, its records with it."""
    for retired in pending[cut:]:
        pending_counts[marks[retired][1]] -= 1
    del pending[cut:]
    for depths in pending_depths.values():
        while depths and depths[-1] >= cut:
            depths.pop()
    while quote_depths and quote_depths[-1] >= cut:
        quote_depths.pop()
    while spoken_stack and spoken_stack[-1][0] >= cut:
        spoken_stack.pop()


def _complete_gap_pairs(
    completed: frozenset[tuple[int, int]],
    unpaired: frozenset[tuple[int, str]],
    marks: list[tuple[int, str]],
    barred: set[int],
) -> tuple[frozenset[tuple[int, int]], frozenset[tuple[int, str]]]:
    """
    A reading with the backwards pairs of the other families
    completed inside each gap.

    The witness scan is one greedy pass, and a backwards pair
    of another family defeats it: the pair is opened by a
    closing mark (the ” of ”…“, the » of »…«), but its closer
    is an opening mark, and an opening mark never resolves a
    crossing — it only opens a pair of its own. When a
    candidate's backwards frame stands innermost at that
    closer's arrival — the frame the scan opened at the
    possessive between the pair's two marks, because no pair
    waited for its ’ — the closer opens a pair instead of
    completing this one, and the pair's frame is retired at
    the next crossing or left standing at the scan's end:
    the pair the readings complete, by leaving the candidate
    unpaired, never stands in the witness's one reading, and
    the marks it held are judged as if no pair were there.
    The pairs of a reading are laminar, so the marks left
    unpaired fall into gaps — the marks one set of completed
    pairs holds, read off the innermost pair holding each —
    and two leftovers of one family with opposite roles in
    one gap are the two halves of a pair the maximality the
    readings enforce would not leave unpaired (see
    _pairing_maximal). The completion pairs them here, in
    text order, with the scan's own stack discipline: a
    leftover closing mark of another family opens the
    pending pair, a leftover opening mark of that family
    closes the innermost pending one, and the directionless
    " closes the innermost pending " or opens a pending one
    in its turn. Two terms of that discipline carry their
    own derivations. A leftover opening mark that finds no
    pending pair of its family to close stands on the stack
    as a forwards frame, and a leftover closing mark of
    its family answers it before opening a pending pair of
    its own: the two halves of a forwards pair the scan
    left over in one gap (the « and the » of
    « users’ old » standing either side of the pair a
    later » completed backwards over them) are leftovers
    of one family with opposite roles in one gap on the
    same terms as the backwards halves, and maximality
    leaves neither standing. And an opening mark that is
    the last of its character in its gap closes the
    outermost pending pair of its family, not the
    innermost: no later mark of the family stands in the
    gap to close the frames below the innermost, so the
    pair the readings complete at it is the outer one
    (the “ of ” users’ ” admins’ “, completed over the
    outer ”, holds both possessives inside it; completed
    over the inner ” it would leave the earlier one
    outside every pair). Where a later mark of the family
    does stand in the gap, the innermost closes as the
    scan closes it, and the outer frames take their own
    closers in their turn — the pairs never cross. The ’ family
    does not enter: a backwards pair a ’ opens is the shadow
    the derivation reads, not a quotation, and no candidate
    changes its role — the marks that open and close a pair
    completed here are never a ’, so a candidate standing
    between them is the pair's content, as it is in the
    reading that completes the pair. A barred mark neither
    opens nor closes one: it stands set aside, as the
    re-reading that barred it left it.
    """
    if not unpaired:
        return completed, unpaired
    spans = sorted(completed)
    innermost: dict[int, tuple[int, int]] = {}
    stack: list[tuple[int, int]] = []
    span_index = 0
    for index in range(len(marks)):
        while span_index < len(spans) and spans[span_index][0] < index:
            stack.append(spans[span_index])
            span_index += 1
        while stack and stack[-1][1] <= index:
            stack.pop()
        if stack:
            innermost[index] = stack[-1]
    gaps: dict[tuple[int, int] | None, list[int]] = {}
    for index, _role in unpaired:
        if index not in barred:
            gaps.setdefault(innermost.get(index), []).append(index)
    paired: set[int] = set()
    new_pairs: list[tuple[int, int]] = []
    for gap in gaps.values():
        # One stack for the whole gap, as the scan's
        # own stack discipline keeps: a leftover
        # closing mark opens a pending pair on top of
        # the ones already pending, and a leftover
        # opening mark closes the innermost pending
        # pair of its own family, retiring the
        # pending pairs above that one — they stay
        # unpaired, inside the pair that completes
        # below them, as the readings retire the
        # frames above the pair a mark completes.
        # The pairs completed here are the reading's
        # pairs, and a reading's pairs never cross:
        # two pending lists kept apart by family
        # completed across each other on ” » “ «,
        # each family's deepest pending pair closing
        # at the other family's opening mark past it,
        # and every lookup read off the completion —
        # the pair holding a mark, the pair a closer
        # belongs to — read the crossing as the
        # text's own nesting. The directionless "
        # stands on the stack with the rest: it closes
        # the innermost pending ", and the pending
        # marks above that one retire unpaired, as
        # they retire above any pair a mark completes
        # on the one stack — the ” left over between
        # the two marks of "users’ ” old" is no pair
        # the closing " waits for, and the readings
        # complete the ASCII pair over it and keep
        # the possessive inside it — unless a pending
        # mark above the " is spoken for, its own
        # opener arriving later in the gap to
        # complete its pair there (the ” of
        # " a ” b " users’ c “, whose “ stands after
        # the second "): the " then opens a pending
        # one of its own instead, and the spoken-for
        # pair completes above it. A " that finds no
        # pending " opens a pending one likewise.
        # A pending pair is looked up only when one
        # stands on the stack, read off the counts
        # and the per-character depths kept beside
        # the stack (see pending_depths below): the
        # lookup retires the pair's own frame and
        # every frame above it, so a frame leaves
        # the records at most once across the whole
        # gap, and a gap of closers of one family
        # followed by openers of another, none of
        # them pairing, costs the counts and never a
        # scan of a stack that does not shrink.
        pending: list[int] = []
        pending_counts: Counter[str] = Counter()
        # The last mark of the gap at which each opening
        # character stands: a pending frame above the
        # innermost pending " is spoken for — and the "
        # may not retire it — when its own opener arrives
        # later in the gap, the pair it opens completing
        # there instead (the ” of " a ” b " users’ c “,
        # whose “ stands after the second ", and which
        # the readings pair across the completed
        # («file»-shaped) span: the pair (”, “) stands,
        # and the second " opens a pending one).
        # The gap in mark order, read once: the last
        # mark of each character is the last in that
        # order, and the pass below reads the gap in
        # the same order — a set's own iteration order
        # is the process's hash order, and a last mark
        # read off it stood wherever the hash left it,
        # so the spoken-for question below answered
        # differently from process to process over
        # one and the same gap.
        sorted_gap = sorted(gap)
        last_of_char: dict[str, int] = {}
        for gap_index in sorted_gap:
            last_of_char[marks[gap_index][1]] = gap_index
        # The depths of the pending " frames, and of
        # the pending frames spoken for (see below),
        # each in stack order beside the stack itself:
        # the " question asks after the innermost
        # pending " and the highest spoken-for frame
        # above it, and walking the stack for them on
        # every " paid for every frame standing over
        # a spoken-for one, on every arrival, though
        # neither answer moves while the stack stands.
        # A spoken-for frame is entered with the mark
        # its own opener last stands at — its expiry:
        # it is spoken for exactly while the scan
        # stands before that mark, and never again
        # after, so a frame whose expiry has passed is
        # dropped from the record the first time the
        # question is asked past it, and each frame
        # leaves the record once. Both records are cut
        # back with the stack wherever the stack is.
        quote_depths: list[int] = []
        spoken_stack: list[tuple[int, int]] = []
        # The depths of the pending frames of each
        # character, in stack order beside the stack
        # itself: the two legs below ask after the
        # innermost pending frame of one family and
        # after the innermost and outermost of
        # another, and walking the stack for them on
        # every arrival paid for every frame standing
        # — a gap of closers of one family awaiting
        # openers of another scanned the whole stack
        # at every mark, though neither answer moves
        # while the stack stands. The record is cut
        # back with the stack wherever the stack is,
        # each depth leaving it once, where its frame
        # leaves the stack.
        pending_depths: dict[str, list[int]] = {}

        for index in sorted_gap:
            char = marks[index][1]
            if char == '"':
                starter = None
                if pending_counts['"']:
                    # The innermost pending " is the
                    # deepest " depth on record; it is
                    # the starter unless a spoken-for
                    # frame stands above it — the
                    # highest on its own record, once
                    # the entries whose expiry this
                    # mark has passed are dropped (each
                    # is dropped once, here or where
                    # the stack is cut back).
                    while spoken_stack and spoken_stack[-1][1] <= index:
                        spoken_stack.pop()
                    if not spoken_stack or spoken_stack[-1][0] < quote_depths[-1]:
                        starter = quote_depths[-1]
                if starter is None:
                    quote_depths.append(len(pending))
                    _push_pending(pending, pending_counts, pending_depths, index, '"')
                else:
                    opener_index = pending[starter]
                    _cut_pending(
                        pending,
                        pending_counts,
                        pending_depths,
                        quote_depths,
                        spoken_stack,
                        marks,
                        starter,
                    )
                    new_pairs.append((opener_index, index))
                    paired.update((opener_index, index))
            elif char in closingmarks and char != "’":
                # A closing mark first answers a
                # forwards frame awaiting it: a
                # leftover opening mark of its family
                # standing on the stack (the « of
                # « users’ old » left over beside the
                # pair that took the marks around it)
                # is the pair this mark completes, the
                # frames above it retiring unpaired as
                # frames above a completed pair retire.
                # Only where no forwards frame awaits
                # it does the mark open a pending
                # backwards frame of its own — and it
                # opens one, forwards frame or not,
                # where a later mark of its family's
                # opening character stands in the gap:
                # the mark is then spoken for as that
                # pair's opener, on the same terms a
                # pending frame is spoken for by its
                # own opener arriving later (the » of
                # « " » " «, which the later « closes
                # backwards, and which no forwards
                # reading of the first « takes).
                starter_depth = None
                if last_of_char.get(pairedopeners.get(char, ""), -1) <= index:
                    # The innermost pending frame of
                    # this mark's family is the deepest
                    # depth on that family's own record
                    # (see pending_depths above): the
                    # frames of the family are exactly
                    # the pending marks the scan below
                    # this comment used to walk the
                    # stack for, and the count beside
                    # the stack says whether one stands.
                    opener = pairedopeners.get(char)
                    if opener is not None and pending_counts[opener]:
                        starter_depth = pending_depths[opener][-1]
                if starter_depth is not None:
                    starter = pending[starter_depth]
                    _cut_pending(
                        pending,
                        pending_counts,
                        pending_depths,
                        quote_depths,
                        spoken_stack,
                        marks,
                        starter_depth,
                    )
                    new_pairs.append((starter, index))
                    paired.update((starter, index))
                else:
                    _push_pending(pending, pending_counts, pending_depths, index, char)
                    spoken_for = pairedopeners.get(char)
                    if spoken_for is not None:
                        expiry = last_of_char.get(spoken_for, -1)
                        if expiry > index:
                            spoken_stack.append((len(pending) - 1, expiry))
            elif char in pairedclosers and char != "‘":
                if pending_counts[pairedclosers[char]]:
                    # The arriving mark closes a
                    # pending backwards frame of its
                    # family: the innermost, as the
                    # scan closes it — unless this
                    # mark is the last of its
                    # character in the gap, when no
                    # later mark of the family can
                    # close the frames below, and the
                    # outermost frame of the family is
                    # the one it closes (the “ of
                    # ” users’ ” admins’ “, which the
                    # readings complete over the outer
                    # ”, holding both possessives
                    # inside the pair; completed over
                    # the inner ” instead, the earlier
                    # possessive stands outside every
                    # pair the completion signs).
                    # The pending backwards frames of
                    # this mark's family are the depths
                    # on its closer's own record (see
                    # pending_depths above): the
                    # outermost is the first of them,
                    # the innermost the last, and no
                    # walk of the stack reads them.
                    depths = pending_depths[pairedclosers[char]]
                    depth = depths[0] if last_of_char.get(char) == index else depths[-1]
                    starter = pending[depth]
                    _cut_pending(
                        pending,
                        pending_counts,
                        pending_depths,
                        quote_depths,
                        spoken_stack,
                        marks,
                        depth,
                    )
                    new_pairs.append((starter, index))
                    paired.update((starter, index))
                else:
                    # No backwards frame of its family
                    # stands pending: the mark stands
                    # as a forwards frame, awaiting
                    # the closing mark of its family
                    # among the gap's later leftovers.
                    _push_pending(pending, pending_counts, pending_depths, index, char)
    if not new_pairs:
        return completed, unpaired
    return completed | frozenset(new_pairs), frozenset(
        (index, role) for index, role in unpaired if index not in paired
    )


def _witness_reading(
    text: str,
    lenient: bool,
    candidates: set[int] | None = None,
    runs: list[list[int]] | None = None,
    barred: set[int] | None = None,
    rescued_heads: set[int] | None = None,
    rereading: bool = False,
    gate_positions: dict[str, list[int]] | None = None,
) -> tuple[frozenset[tuple[int, int]], frozenset[tuple[int, str]]] | None:
    """
    One reading of the marks of text, as (completed, unpaired).

    A derivation pass (see _witness_reading_pass) is run
    first as it always was. When the pass derived runs, the
    heads the orphaned-closer test acquits on the pass's own
    reading — the heads whose runs the caller drops whole,
    as filtercurlyapostrophes does — are then standing
    heads: their pairs are never neutralized, so a closer
    of theirs is no judged pair's closer for the standing
    question (see take_stands_in_every_reading), and
    registering it as one refuses acquittals downstream
    for a neutralization that never happens — the thief
    after such a head, whose way ran through the head's
    pair, is read as depending on a judged pair when the
    pair stands in every reading the decision signs. The
    pass is therefore run again with those heads standing,
    and again for as long as a re-run's runs acquit a head
    not already standing: the orphaned test reads only
    the reading's pairs, which no pass's derivation can
    change, so the standing set grows monotonically over
    a fixed predicate and the iteration reaches its fixed
    point — the passes agree with the caller's own
    dropping of the runs, head for head.
    """
    result = _witness_reading_pass(
        text,
        lenient,
        candidates,
        runs,
        barred,
        rescued_heads,
        None,
        rereading,
        gate_positions,
    )
    if result is None or runs is None or candidates is None:
        return result
    marks = [(pos, char) for pos, char in enumerate(text) if char in quotationmarks]
    index_of = {pos: index for index, (pos, _char) in enumerate(marks)}
    standing: set[int] = set()
    while True:
        orphaned_first, _by_closer, _by_opener = _orphaned_closer_test(
            text, marks, result[0], candidates
        )
        dropped = {index_of[run[0]] for run in runs if orphaned_first(run[0])}
        if dropped <= standing:
            return result
        standing |= dropped
        pass_runs: list[list[int]] = []
        pass_rescued: set[int] = set()
        pass_result = _witness_reading_pass(
            text,
            lenient,
            candidates,
            pass_runs,
            barred,
            pass_rescued,
            standing,
            rereading,
            gate_positions,
        )
        if pass_result is None:
            return result
        runs[:] = pass_runs
        if rescued_heads is not None:
            rescued_heads.clear()
            rescued_heads.update(pass_rescued)
        result = pass_result


def _witness_reading_pass(
    text: str,
    lenient: bool,
    candidates: set[int] | None = None,
    runs: list[list[int]] | None = None,
    barred: set[int] | None = None,
    rescued_heads: set[int] | None = None,
    standing_heads: set[int] | None = None,
    rereading: bool = False,
    gate_positions: dict[str, list[int]] | None = None,
) -> tuple[frozenset[tuple[int, int]], frozenset[tuple[int, str]]] | None:
    """
    One reading of the marks of text, as (completed, unpaired).

    The scan is quotepairing's, followed mark by mark so the
    reading carries indices: an opening mark opens a pair, a
    closing mark completes the innermost pair waiting for it or
    opens a pair written backwards, and " pairs with itself.
    Strict, the scan returns None where the greedy scan itself
    returns None — a closing mark an outer pair waits for,
    arriving while another pair is nested inside it, whose
    backwards pair would close only after the innermost pair's
    closer, so the two readings cross. Lenient, the scan
    retires the innermost open pair at such a crossing — the
    pair becomes a leftover — and reads the mark again, so a
    witness reading always exists: retiring can only shrink
    the stack, so the mark is read after finitely many
    retirements. The lenient reading is a witness, not a
    reading the comparison signs: it exists so the shape of a
    crossed text can still be measured.

    When barred positions are given, a mark standing at one
    of them opens no pair in this reading: it may still
    complete a pair the stack is waiting for, but where it
    would have opened a pair — forwards or backwards — it
    stands unpaired instead, with the role of a loose mark
    of its kind. A caller that reads a template off the
    reading bars the marks it suspects are no quotation
    marks, so a suspect opens no shadow pair over the next
    quotation's opening and shifts no genuine pair's
    attribution: the pairs of the text are read as they
    would stand with every suspect already set aside, and
    the suspects are then judged against that reading.

    When a rescued_heads set is given with the runs, the
    derivation records in it the position of every mark it
    judges a stolen pair's real closer against a thief no
    derivation judges, and so does not neutralize: a head
    at its judgment, a frame a walk rescues below a head
    at the registration of its taking, and a candidate
    frame still standing when the scan ends, on the claim
    question asked of it there — the one acquittal, in
    the three places the derivation reaches it, under the
    one set of derived conditions everywhere: the
    container, if any, still open; the thief's take
    standing in every reading; and the thief no spent
    closer of an early-closed pair the decision cannot
    repair. A head's judgment reaches one more thief: a
    standing head (see _witness_reading), whose pair a
    derivation did judge but no neutralization follows —
    a real closer acquitted against that pair is
    recorded on the same terms, for the re-reading
    replays no cascade over a pair that stands there.
    The caller re-reads with those
    marks barred (see above), for the thief's pair stands
    in every reading a plain re-reading can take, so the
    mark can never be read there as the opening's closer —
    left to pair backwards over the next quotation's
    opening, it leaves that quotation's own closer loose
    to be judged a shadow in its turn.

    When candidates (positions of marks a caller suspects are
    no quotation marks) and a runs list are given, each
    backwards pair this reading completes at a candidate is
    recorded in runs together with the run of candidate
    frames of the same shape standing directly below it on
    the stack: read again with the pair's opener neutralized,
    each of those frames would open the same backwards pair
    against the same closing mark in its turn, so the whole
    run is derived from this one reading instead of being
    uncovered one re-reading at a time. The walk below a
    head is served by an index built as each frame is
    pushed: a candidate frame is static-plain when neither
    rescue question can ever take it — the opening just
    before it is not stolen by a pair already taken, which
    is final before the frame is pushed since that pair
    completed at the opening itself, and the nearest
    opening of the family it awaits that is still viable
    before it is not stolen either, which is final because
    an opening leaves the viable set after the push only
    by completing genuinely, impossible for an opening
    whose frame stands below this one, or by being taken
    as a rescue, and a rescue takes only a stolen opening
    — and each frame records the first frame at or below
    it where a walk for its shape must stop. A walk
    therefore jumps over a block of static-plain frames in
    one step, so a run that the head's own rescue then
    discards — five thousand frames below each of five
    thousand rescued heads — costs the index, not a visit
    to every frame. A frame a walk does examine and finds
    claiming nothing is recorded plain then, on the same
    derivation, its link patched from the frames below it,
    so the next walk jumps the block whole even when the
    first walk was a discarded one. The rescue claims of
    the frames a walk examines are decided together, in
    cascade order — the order of the text, in which the
    cascade that re-reads after each neutralization
    reaches them — not in the stack order the walk
    collects them in: the earliest frame claiming an
    opening takes it, and the run stops there, the taker
    and every frame below it no part of the run. The frame
    the walk stops at may be such a closer itself: a closer
    that is no candidate — so no derivation of its own will
    ever judge it — or one of another shape, whose own
    pair's opening an earlier run took, closes its own pair
    ahead of every frame the walk examined, and its taking
    is registered in this derivation as theirs is, the run
    stopping above it. A frame whose own pair's opening
    mark an earlier run's pair took is such a closer: read
    with that earlier run neutralized, it closes its own
    pair — it is a stolen pair's real closer, not a shadow
    in this run. The first rescue question is asked of an
    opening no rescued closer has taken: an opening a
    rescued closer took is closed, that closer's pair, and
    a frame still pointing at it reads the second question
    instead — so a block of frames pointing at one spent
    opening is claimless as a block, and is recorded plain
    as one. And frames standing one below another that
    were answered by the same opening as each was pushed —
    the same closing mark and the same candidacy, and that
    one opening returned for each of them, whatever
    openings stand before each of them besides: a balanced
    pair apiece between the frames does not divide them
    when the pair's opening is already spent, nor does a
    pair of another family standing between them — share
    its answer at every moment, so a
    walk that has
    examined such a group whole and found its answer alive
    records the group, and a later walk asks the question
    once, of the group's first frame, re-read on the spot,
    and jumps the group; a group a committed run has
    claimed into is never jumped, a claimed frame being a
    barrier a walk must stop inside of. And a
    candidate is no shadow at all, neither as a run's head
    nor as a frame in one, when it is itself such a closer:
    the nearest opening mark of the family it awaits that
    no genuine pair consumed was taken as a closer by a
    pair an earlier run claimed — or by a closer an
    earlier rescue kept, which steals the next opening in
    its turn — and no rescued closer has taken that
    opening yet — read in cascade order, with the earlier
    runs neutralized, the mark closes that opening's pair
    (autre’ closes ‘autre’ once l’ is neutralized, and
    fin’ closes it ahead of the later elision standing
    above it on the stack). A later frame claiming the
    same opening claimed another pair's closer, not its
    own: it is the head's shadow as the cascade reads it
    in its turn, and the run takes it (the users’ above
    autre’ is l’'s shadow once autre’ has taken the
    rescue, though the stack order alone would have
    granted the rescue to the users’). The openings that
    reading could pair it with may stand anywhere before
    it — an inner pair of another family may close between
    the stolen opening and it — so the rescue reads the
    family's openings off an index of them in mark order,
    never off the nearest opening mark alone.
    """
    marks = [(pos, char) for pos, char in enumerate(text) if char in quotationmarks]
    positions: dict[str, list[int]] = {}
    for pos, char in enumerate(text):
        if char in quotationmarks:
            positions.setdefault(char, []).append(pos)
    balances: dict[str, tuple[list[int], list[int], list[int]]] = {}
    # The slots of each family's balance standing at each
    # level, built once per family beside the balances
    # above and kept with them: the buried-closer question
    # reads the next slot at an opener's level off this
    # index in the time of a search, where scanning the
    # family's remaining slots for every buried mark is
    # quadratic in exactly the dense texts that ask it
    # most.
    balance_levels: dict[str, dict[int, list[int]]] = {}
    # The ’ marks of the text split by the parity of
    # the " marks standing before each of them, as
    # lists of ’ slots in mark order, built once beside
    # the balances above: the buried question's first
    # leg asks whether any ’ after a place stands at an
    # even " offset from the arriving mark, and the
    # answer is read off this index in the time of a
    # search, where walking the ’ marks ahead for every
    # arriving " is quadratic in exactly the dense
    # texts that ask it most.
    apos_parity: dict[int, list[int]] = {}
    # The opening marks of each family, in mark order: the
    # index the rescue below reads a candidate's family off,
    # built once, so no pass over the marks ever walks a
    # collection looking for the opening that concerns it.
    openings_by_char: dict[str, list[int]] = {}
    for index, (_pos, char) in enumerate(marks):
        if char in openingmarks:
            openings_by_char.setdefault(char, []).append(index)
    # The marks of each character, in mark order: the
    # spent-closer question reads the mark of a thief's
    # own kind just before it off this index (see
    # thief_is_spent_closer), never off a walk.
    indices_by_char: dict[str, list[int]] = {}
    for index, (_pos, char) in enumerate(marks):
        indices_by_char.setdefault(char, []).append(index)
    # The balances of each quotation family over the whole
    # text, built once per family per pass: the family's
    # combined mark positions in order, and two ledgers over
    # them, one per direction. The family's marks pair two
    # ways over the one sequence: left to right, a closing
    # mark takes the nearest pending opening mark (a pair
    # written forwards); right to left, a closing mark takes
    # the nearest opening mark to its right (a pair written
    # backwards). The forwards ledger counts a mark the
    # backwards pairing leaves alone — an opening mark +1, a
    # closing mark -1 — and nothing for a mark of a backwards
    # pair: such a pair spends nothing of the forwards
    # direction, and its closing mark is no closer of any
    # forwards frame standing before it. The backwards
    # ledger is the mirror: a closing mark the forwards
    # pairing leaves alone counts +1, an opening mark -1,
    # and a forwards pair counts nothing. A frame the scan
    # holds is dead — no reading completes its pair while
    # it stands — exactly when the ledger of its own
    # direction, read strictly after the candidate that
    # asks, never returns to the level it stood at before
    # the frame's own mark: every mark after the candidate
    # that could close the frame is spoken for, by a pair
    # of its own direction opened after it or by a pair of
    # the other direction standing in its span. Presence of
    # the closing mark somewhere later in the text is not
    # the question; the ledger is, and a return the balance
    # made before the candidate is not the frame's either.
    family_balance: dict[
        str,
        tuple[
            list[int], list[int], list[int], list[int], list[int], list[int], list[int]
        ],
    ] = {}

    def balance_of(
        opener: str,
    ) -> tuple[
        list[int], list[int], list[int], list[int], list[int], list[int], list[int]
    ]:
        if opener not in family_balance:
            closer = pairedclosers[opener]
            merged = [(place, 1) for place in positions.get(opener, [])]
            merged += [(place, -1) for place in positions.get(closer, [])]
            merged.sort()
            places = [place for place, _delta in merged]
            deltas = [delta for _place, delta in merged]
            # The two pairings of the one sequence. Left to
            # right, a closing mark takes the nearest pending
            # opening mark; right to left, a closing mark
            # takes the nearest opening mark to its right.
            forwards_mate = [-1] * len(merged)
            pending: list[int] = []
            for slot, delta in enumerate(deltas):
                if delta > 0:
                    pending.append(slot)
                elif pending:
                    other = pending.pop()
                    forwards_mate[other] = slot
                    forwards_mate[slot] = other
            backwards_mate = [-1] * len(merged)
            pending = []
            for slot in range(len(merged) - 1, -1, -1):
                if deltas[slot] > 0:
                    pending.append(slot)
                elif pending:
                    other = pending.pop()
                    backwards_mate[other] = slot
                    backwards_mate[slot] = other

            def ledger(counted: list[int]) -> tuple[list[int], list[int]]:
                balance: list[int] = []
                level = 0
                for delta in counted:
                    level += delta
                    balance.append(level)
                suffix_min = [0] * (len(balance) + 1)
                # The sentinel stands past the last mark:
                # with no mark left, the balance never
                # returns anywhere.
                suffix_min[len(balance)] = 10**9
                for slot in range(len(balance) - 1, -1, -1):
                    suffix_min[slot] = min(balance[slot], suffix_min[slot + 1])
                return balance, suffix_min

            # A pair is discounted in the other direction's
            # ledger only when the end of it that stands
            # later in the text is not itself paired in
            # that other direction: an opening mark the
            # forwards pairing took (the « of ‘très «,
            # whose » the same pairing gives it) is a pair
            # of the text in that direction, and a backwards
            # pairing that reaches it from a closing mark
            # before it (the » of the pair before it, in a
            # run of balanced pairs) does not dissolve it —
            # the frame it opened stands on its own ledger.
            # The mirror holds in the backwards ledger: a
            # forwards pair whose closing mark the backwards
            # pairing took (the «file» a standing » answers
            # past, in ‘ » bon’ «file» « ») is a pair of the
            # text in that direction too, and discounting
            # it whole would leave the »'s own +1 standing
            # with nothing after it ever returning to it —
            # the pair the backwards reading completes at
            # the later « is read off the marks the discount
            # keeps, not off the ones it dissolves.
            def forwards_counted(slot: int, delta: int) -> int:
                mate = backwards_mate[slot]
                if forwards_mate[max(slot, mate)] < 0 <= mate:
                    return 0
                return delta

            def backwards_counted(slot: int, delta: int) -> int:
                mate = forwards_mate[slot]
                if backwards_mate[max(slot, mate)] < 0 <= mate:
                    return 0
                return -delta

            forwards_balance, forwards_suffix_min = ledger(
                list(starmap(forwards_counted, enumerate(deltas)))
            )
            backwards_balance, backwards_suffix_min = ledger(
                list(starmap(backwards_counted, enumerate(deltas)))
            )
            family_balance[opener] = (
                places,
                forwards_balance,
                forwards_suffix_min,
                backwards_balance,
                backwards_suffix_min,
                forwards_mate,
                backwards_mate,
            )
        return family_balance[opener]

    def frame_dead(
        frame: tuple[int, str, str],
        quote_rank: int,
        quotes_left: int,
        block_quotes: int,
        pos: int,
    ) -> bool:
        # Whether no reading completes this frame's pair,
        # read on the text after the candidate at pos.
        # quote_rank, quotes_left and block_quotes judge
        # the " frames. block_quotes counts every " frame
        # standing on the stack, below the pair the
        # candidate closes as above it: the marks after
        # the candidate close the standing frames
        # innermost first, whichever side of that pair
        # they stand on, so the rule is chosen by the
        # whole stack's count, not the block's alone.
        # With two or more " frames standing, the text is
        # inside a nested " structure the marks after the
        # candidate continue: they close the standing
        # frames innermost first, one mark apiece, and a
        # frame is met exactly when its rank from the top
        # does not exceed the marks left — an even count
        # is no absence of a closer there, for the first
        # mark closes the innermost frame and the second
        # the one below it (the two " frames of
        # ‘ " “ " bon’ " ” " ’, each answered by one of
        # the two marks that follow; and the outer " of
        # " ‘ " bon’ "autre" ’, standing below the ‘,
        # whose inner frame the first mark of "autre"
        # closes and whose own closer is the second).
        # With a single " frame standing in all, the
        # marks after the candidate are read as the
        # following text's own sequence: they pair among
        # themselves first, and only an odd remainder
        # reaches the frame — a raw count, or the rank
        # rule, reads a pair of the text's own (the two
        # marks of "autre") as a closer standing ready
        # for it.
        f_index, _awaited, own = frame
        if own == '"':
            if block_quotes >= 2:
                return quotes_left < quote_rank
            return quotes_left % 2 == 0
        opener = own if own in openingmarks else pairedopeners[own]
        places, forwards, forwards_min, backwards, backwards_min, f_mate, b_mate = (
            balance_of(opener)
        )
        slot = bisect_left(places, marks[f_index][0])
        start = bisect_right(places, pos)
        if own in openingmarks:
            before = forwards[slot - 1] if slot else 0
            if f_mate[slot] < 0 <= b_mate[slot]:
                # The frame's own mark stands discounted in
                # its ledger, as the opening half of a
                # backwards pair the discount dissolved: the
                # pair's closing mark stands before it, and
                # its discounted -1 raised every level from
                # there to the frame's own mark by one — the
                # level before the frame's mark included.
                # The frame is judged against the level its
                # own mark rose from, not the raised one.
                before -= 1
            return forwards_min[start] > before
        before = backwards[slot - 1] if slot else 0
        if b_mate[slot] < 0 <= f_mate[slot]:
            # The mirror: the frame's closing mark stands
            # discounted as the closing half of a forwards
            # pair the backwards pairing leaves alone,
            # whose opening mark's discounted -1 in this
            # ledger raised the level before it by one.
            before -= 1
        return backwards_min[start] > before

    # The frames standing, indexed for the dead-block
    # question: frames_by_awaited maps the mark a frame
    # awaits to the stack of its slots, live_stack holds
    # the slots of the frames not yet proven dead in
    # increasing order, and quote_prefix counts the "
    # frames up to each slot. push_frame and pop_frame
    # are the only places the stack of frames changes,
    # and they keep all three true of it. A frame proven
    # dead leaves live_stack for good — deadness is read
    # after a candidate, and a later candidate stands
    # later in the text, so a frame dead at one is dead
    # at every one after — except a " frame, whose
    # deadness is read against the block standing over
    # the candidate that asks, and a later candidate's
    # block may hold more " frames than this one's:
    # a " frame leaves for good only when no " mark is
    # left in the text (see dead_block). A frame that
    # pops leaves every record with it.
    frames_by_awaited: dict[str, list[int]] = {}
    live_stack: list[int] = []
    quote_prefix: list[int] = []
    # The slots of the frames the re-reading's crossing
    # cannot see through: a frame whose own mark is no
    # opening mark and no backwards opener (» or ”) — a
    # ’ frame, another candidate's shadow, or a " frame
    # standing in the way. Kept in push_frame and
    # pop_frame beside the records above, so the
    # re-reading's crossing test (see the ’ branch) reads
    # the topmost ‘ frame and the topmost blocker below
    # the stack's top in O(1) instead of rescanning the
    # frames between them for every candidate.
    blocker_stack: list[int] = []
    # Two more readings of the stack's shape, kept in
    # push_frame and pop_frame beside the records above:
    # open_frame_stack holds the slots of the frames an
    # opening mark opened, and nonsingle_stack the slots
    # of the frames whose own mark is no ’. The buried
    # question (see arriving_answers_buried) reads the
    # innermost opener standing over the buried frame
    # off the first stack's top, the run of ’ frames
    # over that opener off the second stack's top, and
    # the frames between the opener and the buried one
    # off a count over the first — each in the time of
    # a search, where slicing the frames above the
    # buried one and scanning the slice for every
    # arriving " is quadratic in exactly the dense
    # texts that ask it most.
    open_frame_stack: list[int] = []
    nonsingle_stack: list[int] = []

    def dead_block(char: str, pos: int) -> int:
        # The frames standing over the innermost frame this
        # closing mark closes, counted when every one of
        # them is dead: the candidate's crossing retires the
        # whole block, at whatever depth the dead frames
        # stand and of whatever family — a forwards opener
        # never answered, a backwards frame whose opening
        # mark its ledger never returns to it, a " the text
        # has no closing " left for. Zero when no frame
        # below awaits this mark, or when any frame over the
        # pair may yet complete its own. The frames over
        # the pair are read off live_stack, top down: a
        # frame already proven dead is not judged again,
        # and the first frame that may yet complete its
        # pair ends the reading — so a call that retires
        # nothing pays for the one living frame it met,
        # and a frame's death is paid for once, by the
        # call that proves it. One exception: a " frame's
        # death is not monotone in the candidate — the
        # block over a later candidate may hold more "
        # frames than the block over this one, and the
        # rank rule reads the same marks against the new
        # block — so a " frame judged dead is read again
        # at the next call, and leaves live_stack for
        # good only when no " mark is left in the text
        # at all, a death no later block can undo. Its
        # judgement is O(1) arithmetic, so the reading
        # walks live_stack by index and steps over it.
        awaiting = frames_by_awaited.get(char)
        if not awaiting:
            return 0
        target = awaiting[-1]
        if target == len(frames) - 1:
            return 0
        quote_places = positions.get('"', [])
        quotes_left = len(quote_places) - bisect_right(quote_places, pos)
        block_quotes = quote_prefix[-1]
        evict: list[int] = []
        slot_at = len(live_stack) - 1
        while slot_at >= 0 and live_stack[slot_at] > target:
            slot = live_stack[slot_at]
            frame = frames[slot]
            # The rank of a " frame among the stack's "
            # frames, counted from the top down: the
            # innermost " frame of the stack is rank 1.
            quote_rank = block_quotes - quote_prefix[slot] + 1 if frame[2] == '"' else 0
            if not frame_dead(frame, quote_rank, quotes_left, block_quotes, pos):
                break
            if frame[2] != '"' or quotes_left == 0:
                evict.append(slot_at)
            slot_at -= 1
        else:
            for at in evict:
                del live_stack[at]
            return len(frames) - 1 - target
        for at in evict:
            del live_stack[at]
        return 0

    def crossing_open() -> bool:
        # Whether some ‘ frame stands below the stack's
        # top with only pass-through frames between it
        # and the top — the frames the nesting stacked
        # over it, written forwards or backwards, that
        # the re-reading's crossing reads through (see
        # the ’ branch). Only the topmost ‘ frame below
        # the top can qualify: a lower one has the
        # topmost's own frame between it and the top,
        # and that frame is pass-through, so the two
        # stand or fall together — and a blocker above
        # the topmost breaks every ‘ below it alike.
        # Both tops are maintained as the stack moves
        # (frames_by_awaited and blocker_stack), so the
        # test is O(1) where scanning the frames between
        # for every candidate was Θ(k) apiece.
        awaiting = frames_by_awaited.get("’")
        if not awaiting:
            return False
        top_squote = awaiting[-1]
        if blocker_stack and blocker_stack[-1] == len(frames) - 1:
            top_blocker = blocker_stack[-2] if len(blocker_stack) > 1 else -1
        elif blocker_stack:
            top_blocker = blocker_stack[-1]
        else:
            top_blocker = -1
        return top_squote > top_blocker

    def arriving_answers_buried(index: int) -> bool:
        # Whether the " arriving at index answers the
        # topmost buried " frame across the frames
        # standing over it, rather than opening a pair
        # of its own inside the innermost of them (see
        # the " branch, which retires those frames on
        # this answer). The frames over the buried one
        # must stand in the shape the retirement reads
        # — forwards openers, with at most a run of ’
        # frames over the innermost of them, or one or
        # more orphaned backwards ”/» closers (with no
        # intervening ’ frame, checked in O(1) via
        # frames_by_awaited["‘"]) under an outer ‘
        # frame context (or a word-final ’ that closed
        # ‘ immediately before the buried ") whose
        # matching opener (checked per family over
        # frames_by_awaited in O(log n)) does not
        # appear before that ‘'s closer, or orphaned
        # backwards ”/» closers in any stack order
        # with a word-final ’ frame above the buried "
        # whose top possessive
        # is not directly before a nested " pair when
        # retiring exposes no later unclosed word-final
        # ’ in (pos, quote_places[-1]) (unless an
        # unclosed ‘ stands in (pos, first_exp_pos) —
        # either the last ‘ before first_exp_pos has no
        # following standalone ’ before first_exp_pos
        # or ‘ marks in (pos, first_exp_pos) outnumber
        # standalone ’ marks after the first ‘ — or a
        # lone direct possessive stands in (pos,
        # quote_places[first+1]) with at least three
        # trailing quotes and a clean or matching-
        # opener tail from first+2 onward), or one or
        # more orphaned backwards ”/» closers (with no
        # intervening word-final ’ frame — admitting a
        # standalone ’ frame above the buried ") before
        # a direct possessive with at least three
        # trailing quotes when at least one gap from
        # first+2 onward is clean (or holds a frame's
        # matching opener) and retiring exposes no
        # later word-final ’ in (quote_places[first+1],
        # quote_places[-1]), or an unclosed «/“ (with
        # only forward openers or ’ frames below it)
        # with a word-final ’ frame above the buried "
        # (in any stack order) not directly
        # before a nested " pair under the same exposed
        # word-final ’ guard — read off the stack's
        # standing records in O(log n).
        #
        # apos_parity is populated once per pass (keyed
        # by integer buckets, with -99 as sentinel) in
        # O(len(text) + len(apos_places) log |"|):
        #   -5     : quote_places gap indices k whose
        #            stripped text between quote_places[k]
        #            and quote_places[k+1] is empty or a
        #            single identifier word
        #   -4     : non-word-final (standalone) ’ slots
        #   -3     : all word-final ’ slots
        #   -1     : direct word-final ’ slots (only
        #            whitespace before the next ", and
        #            no later ’ before that ")
        #   10 + p : word-final ’ slots at quote-slot
        #            parity p that are not trailing-at-
        #            end-of-text (so exposing them
        #            outside every pair strips them)
        #   20 + p : non-direct word-final ’ slots at
        #            quote-slot parity p
        #   30 + p : direct word-final ’ slots at
        #            quote-slot parity p
        #   40 + p : word-final ’ slots in bucket 10 + p
        #            that do not close an open ‘ in
        #            left-to-right ‘/’ matching
        #
        # Leg A: a ‘ pair stands open on the stack, a ’
        # stands in (pos, quote_places[nxt]), a full "
        # pair (quote_places[nxt], quote_places[nxt+1])
        # precedes a later ’, and retiring does not
        # expose an unclaimed word-final ’ at exposed
        # parity 1 - (first % 2) before or at the first
        # ’ after quote_places[nxt+1] (or before any
        # later "). Without an outer ‘, the nested pair
        # must not enclose an unmatched closer ’. With
        # an outer ‘ below buried and last_is_direct,
        # a direct prior possessive between open_pos
        # and pos vetoes retirement when the nested
        # pair encloses no ’, and a non-trailing
        # word-final ’ past the outer ‘'s standalone
        # closer and past the last " also vetoes
        # retirement; with non-direct last, retiring is
        # permitted when no exposed non-direct
        # possessive follows quote_places[nxt] and
        # either (a) an inner ‘ stands over buried with
        # an exposed direct possessive after
        # quote_places[nxt], or (b) a ‘ stands in
        # (apos_places[at], quote_places[nxt]) with no
        # exposed direct possessive after
        # quote_places[nxt].
        #
        # Leg B: the innermost opener's own closer
        # stands strictly after pos (closer_pos > pos).
        # hi_inner excludes closer_pos itself (so ‘...’
        # openers are not blocked by their own closer
        # ’), while hi_after starts strictly after
        # closer_pos.
        #   - span == 1: when opener_char == ‘ and
        #     closer_pos is a word-final ’ with a
        #     standalone ’ after quote_places[last],
        #     re-seat closer_pos to that standalone ’
        #     and judge on the span >= 2 branch;
        #     otherwise never retire if any ’ stands
        #     in (pos, closer_pos) — or at closer_pos
        #     when closer_pos is a word-final ’. When
        #     trailing == 0, retire if closer_pos is
        #     followed by an opener of the same family
        #     with a word-final ’ between them (letting
        #     closer_pos pair in reverse to shelter
        #     that possessive), unless that next opener
        #     closes over its own possessive or the
        #     possessive is an elision glued to it;
        #     when trailing > 0, do not retire on even
        #     trailing count when an exposed word-final
        #     ’ (non-direct when trailing >= 4, or any
        #     unclosed word-final ’ when trailing == 2)
        #     stands in (closer_pos, quote_places[last])
        #     (letting the later " shelter it via
        #     backwards-closer retirement); otherwise
        #     retire on even trailing count, or on odd
        #     trailing count when either a bare next
        #     opener of the same family shelters an
        #     intervening word-final ’ in reverse, or a
        #     sheltered word-final ’ stands strictly
        #     before the last " and the next opener
        #     does not close over its own possessive.
        #   - span >= 2: never retire if any ’ stands
        #     in (quote_places[last - 1], closer_pos)
        #     or if any non-direct word-final ’ in
        #     (pos, quote_places[last - 1]) stands at
        #     exposed parity 1 - (first % 2). On odd
        #     span, retire on even trailing count or
        #     when an exposed direct possessive stands
        #     inside the span. On even span >= 4 with
        #     has_direct, retire when trailing == 0 or
        #     no following word-final ’ is exposed by
        #     retiring (at the post-closer exposed
        #     parity — shifted to first % 2 when a «/“
        #     closer sits alone before quote_places[last]
        #     so quote_places[last] opens a new " pair,
        #     otherwise 1 - (first % 2) — unless that
        #     shifted possessive sits before the final
        #     two quotes where the buried " shelters it
        #     via orphaned-closer retirement with no
        #     later exposed possessive — and not
        #     closing a later ‘). On span == 2
        #     with has_direct, retire when trailing >= 2,
        #     no following word-final ’ is exposed by
        #     retiring, and at least one trailing
        #     " ... " gap is clean (empty or a single
        #     identifier word).
        awaiting = frames_by_awaited.get('"')
        if not awaiting:
            return False
        buried = awaiting[-1]
        pos = marks[index][0]
        quote_places = positions.get('"', [])
        first = bisect_left(quote_places, pos)
        apos_places = positions.get("’", [])
        if -99 not in apos_parity:
            apos_parity[-99] = [1]
            sq_opens = positions.get("‘", [])
            sq_open_at = 0
            sq_depth = 0
            for slot_at, apos_pos in enumerate(apos_places):
                while sq_open_at < len(sq_opens) and sq_opens[sq_open_at] < apos_pos:
                    sq_depth += 1
                    sq_open_at += 1
                closes_sq = sq_depth > 0
                if closes_sq:
                    sq_depth -= 1
                q_slot = bisect_left(quote_places, apos_pos)
                p = q_slot % 2
                is_wf = apos_pos > 0 and (
                    text[apos_pos - 1].isalnum() or text[apos_pos - 1] == "_"
                )
                if is_wf:
                    apos_parity.setdefault(-3, []).append(slot_at)
                    is_direct = (
                        q_slot < len(quote_places)
                        and (
                            slot_at + 1 == len(apos_places)
                            or apos_places[slot_at + 1] > quote_places[q_slot]
                        )
                        and not text[apos_pos + 1 : quote_places[q_slot]].strip()
                    )
                    if is_direct:
                        apos_parity.setdefault(-1, []).append(slot_at)
                        apos_parity.setdefault(30 + p, []).append(slot_at)
                    else:
                        apos_parity.setdefault(20 + p, []).append(slot_at)
                    if q_slot < len(quote_places) or (
                        slot_at + 1 == len(apos_places)
                        and bool(text[apos_pos + 1 :].strip())
                    ):
                        apos_parity.setdefault(10 + p, []).append(slot_at)
                        if not closes_sq:
                            apos_parity.setdefault(40 + p, []).append(slot_at)
                else:
                    apos_parity.setdefault(-4, []).append(slot_at)
            for q_at in range(len(quote_places) - 1):
                gap = text[quote_places[q_at] + 1 : quote_places[q_at + 1]].strip()
                if not gap or all(ch.isalnum() or ch == "_" for ch in gap):
                    apos_parity.setdefault(-5, []).append(q_at)
        exposed_p = 1 - (first % 2)
        apos_frames = frames_by_awaited.get("‘")
        if not open_frame_stack or open_frame_stack[-1] <= buried:
            above = len(frames) - buried - 1
            buried_mark = frames[buried][0]
            prev_pos = marks[buried_mark - 1][0] if buried_mark > 0 else 0
            has_outer_squote = bool(frames_by_awaited.get("’")) or (
                buried_mark > 0
                and buried_mark - 1 in closer_to_opener
                and marks[closer_to_opener[buried_mark - 1]][1] == "‘"
                and prev_pos > 0
                and (text[prev_pos - 1].isalnum() or text[prev_pos - 1] == "_")
            )
            if (
                has_outer_squote
                and above >= 1
                and (not apos_frames or apos_frames[-1] <= buried)
            ):
                after_pos = bisect_right(apos_places, pos)
                if after_pos < len(apos_places):
                    standalone = apos_parity.get(-4, [])
                    sa_at = bisect_left(standalone, after_pos)
                    has_standalone = sa_at < len(standalone)
                    close_slot = (
                        standalone[sa_at] if has_standalone else len(apos_places) - 1
                    )
                    squote_close_pos = apos_places[close_slot]
                    if all(
                        not (
                            (f_slots := frames_by_awaited.get(op))
                            and f_slots[-1] > buried
                        )
                        or (
                            bisect_right(positions.get(op, []), pos)
                            >= bisect_left(positions.get(op, []), squote_close_pos)
                            and (
                                has_standalone
                                or len(positions.get(op, []))
                                - bisect_right(positions.get(op, []), pos)
                                <= len(positions.get(cl, []))
                                - bisect_right(positions.get(cl, []), pos)
                            )
                        )
                        for op, cl in (("«", "»"), ("“", "”"))
                    ):
                        wf_exp = apos_parity.get(10 + exposed_p, [])
                        if bisect_left(wf_exp, close_slot + 1) >= len(wf_exp):
                            return True
            if (
                above >= 2
                and nonsingle_stack
                and nonsingle_stack[-1] > buried
                and apos_frames
                and apos_frames[-1] > buried
            ):
                top_apos_pos = marks[frames[apos_frames[-1]][0]][0]
                if not (
                    top_apos_pos > 0
                    and (
                        text[top_apos_pos - 1].isalnum()
                        or text[top_apos_pos - 1] == "_"
                    )
                ):
                    wf_all = apos_parity.get(-3, [])
                    wf_hi = bisect_left(wf_all, bisect_left(apos_places, top_apos_pos))
                    top_apos_pos = (
                        apos_places[wf_all[wf_hi - 1]]
                        if wf_hi > 0
                        and apos_places[wf_all[wf_hi - 1]] > marks[frames[buried][0]][0]
                        else -1
                    )
                if top_apos_pos > 0 and (
                    text[top_apos_pos - 1].isalnum() or text[top_apos_pos - 1] == "_"
                ):
                    top_slot = bisect_left(apos_places, top_apos_pos)
                    direct_slots = apos_parity.get(-1, [])
                    d_at = bisect_left(direct_slots, top_slot)
                    top_is_direct = (
                        d_at < len(direct_slots) and direct_slots[d_at] == top_slot
                    )
                    rem_q = len(quote_places) - first - 1
                    if not (top_is_direct and rem_q >= 2):
                        wf_exp = apos_parity.get(40 + exposed_p, [])
                        exp_at = bisect_left(wf_exp, bisect_right(apos_places, pos))
                        if (
                            exp_at >= len(wf_exp)
                            or apos_places[wf_exp[exp_at]] > quote_places[-1]
                        ):
                            return True
                        first_exp_pos = apos_places[wf_exp[exp_at]]
                        sq_opens = positions.get("‘", [])
                        sq_first = bisect_right(sq_opens, pos)
                        sq_end = bisect_left(sq_opens, first_exp_pos)
                        if sq_first < sq_end:
                            standalone = apos_parity.get(-4, [])
                            sa_end = bisect_left(
                                standalone, bisect_left(apos_places, first_exp_pos)
                            )
                            sa_after_last = bisect_left(
                                standalone,
                                bisect_right(apos_places, sq_opens[sq_end - 1]),
                            )
                            sa_after_first = bisect_left(
                                standalone,
                                bisect_right(apos_places, sq_opens[sq_first]),
                            )
                            if sa_after_last >= sa_end or (
                                sq_end - sq_first > sa_end - sa_after_first
                            ):
                                return True
                        if rem_q >= 3:
                            clean_gaps = apos_parity.get(-5, [])
                            has_clean_tail = bisect_left(clean_gaps, first + 2) < len(
                                clean_gaps
                            ) or any(
                                (f_slots := frames_by_awaited.get(op))
                                and f_slots[-1] > buried
                                and bisect_right(
                                    positions.get(op, []), quote_places[first + 2]
                                )
                                < bisect_left(positions.get(op, []), quote_places[-1])
                                for op in ("«", "“", "‘")
                            )
                            if has_clean_tail:
                                wf_nondeg = apos_parity.get(20 + exposed_p, [])
                                nondeg_at = bisect_left(
                                    wf_nondeg, bisect_right(apos_places, pos)
                                )
                                if (
                                    nondeg_at >= len(wf_nondeg)
                                    or apos_places[wf_nondeg[nondeg_at]]
                                    > quote_places[-1]
                                ):
                                    exp_after = bisect_left(
                                        wf_exp,
                                        bisect_right(
                                            apos_places, quote_places[first + 1]
                                        ),
                                    )
                                    if (
                                        exp_after >= len(wf_exp)
                                        or apos_places[wf_exp[exp_after]]
                                        > quote_places[-1]
                                    ):
                                        return True
            b1_top_apos_pos = (
                marks[frames[apos_frames[-1]][0]][0]
                if apos_frames and apos_frames[-1] > buried
                else -1
            )
            if (
                above >= 1
                and nonsingle_stack
                and nonsingle_stack[-1] > buried
                and (
                    b1_top_apos_pos < 0
                    or not (
                        b1_top_apos_pos > 0
                        and (
                            text[b1_top_apos_pos - 1].isalnum()
                            or text[b1_top_apos_pos - 1] == "_"
                        )
                    )
                )
            ):
                rem_q = len(quote_places) - first - 1
                if rem_q >= 3:
                    clean_gaps = apos_parity.get(-5, [])
                    has_clean_tail = bisect_left(clean_gaps, first + 2) < len(
                        clean_gaps
                    ) or any(
                        (f_slots := frames_by_awaited.get(op))
                        and f_slots[-1] > buried
                        and bisect_right(positions.get(op, []), quote_places[first + 2])
                        < bisect_left(positions.get(op, []), quote_places[-1])
                        for op in ("«", "“", "‘")
                    )
                    if has_clean_tail:
                        direct_slots = apos_parity.get(-1, [])
                        lo_d = bisect_left(direct_slots, bisect_right(apos_places, pos))
                        if (
                            lo_d < len(direct_slots)
                            and apos_places[direct_slots[lo_d]]
                            < quote_places[first + 1]
                        ):
                            wf_exp = apos_parity.get(10 + exposed_p, [])
                            exp_at = bisect_left(
                                wf_exp,
                                bisect_right(apos_places, quote_places[first + 1]),
                            )
                            if (
                                exp_at >= len(wf_exp)
                                or apos_places[wf_exp[exp_at]] > quote_places[-1]
                            ):
                                return True
            return False
        split = open_frame_stack[-1]
        if not nonsingle_stack or nonsingle_stack[-1] != split:
            return False
        first_open = bisect_left(open_frame_stack, buried + 1)
        only_forward_above = (
            split - buried - 1 == len(open_frame_stack) - 1 - first_open
        )
        if not only_forward_above and (
            len(nonsingle_stack) - 1 - bisect_right(nonsingle_stack, buried)
            != len(open_frame_stack) - 1 - first_open
        ):
            return False
        opener = frames[split]
        open_pos = marks[opener[0]][0]
        squote_frames = frames_by_awaited.get("’")
        if only_forward_above and squote_frames:
            at = bisect_right(apos_places, pos)
            nxt = bisect_right(quote_places, pos)
            if (
                at < len(apos_places)
                and nxt + 1 < len(quote_places)
                and apos_places[at] < quote_places[nxt]
            ):
                after = bisect_right(apos_places, quote_places[nxt])
                after_pair = bisect_right(apos_places, quote_places[nxt + 1])
                if after_pair < len(apos_places):
                    outer_squote = squote_frames[0] < buried
                    squote_opens = positions.get("‘", [])
                    pair_has_unmatched_apos = after_pair - after > bisect_left(
                        squote_opens, quote_places[nxt + 1]
                    ) - bisect_right(squote_opens, quote_places[nxt])
                    direct_slots = apos_parity.get(-1, [])
                    direct_at = bisect_left(direct_slots, after - 1)
                    last_is_direct = (
                        direct_at < len(direct_slots)
                        and direct_slots[direct_at] == after - 1
                    )
                    wf_exp = apos_parity.get(10 + exposed_p, [])
                    if last_is_direct:
                        wf_all = apos_parity.get(-3, [])
                        open_apos = bisect_right(apos_places, open_pos)
                        has_prior_wf = bisect_left(wf_all, open_apos) < bisect_left(
                            wf_all, at
                        )
                        if outer_squote:
                            has_prior_direct = bisect_left(
                                direct_slots, open_apos
                            ) < bisect_left(direct_slots, at)
                            standalone = apos_parity.get(-4, [])
                            sa_at = bisect_left(standalone, after_pair)
                            has_trailing_poss_after_squote = False
                            if sa_at < len(standalone):
                                sq_close = standalone[sa_at]
                                wf_tail = apos_parity.get(
                                    40 + (len(quote_places) % 2), []
                                )
                                t_at = bisect_left(wf_tail, sq_close + 1)
                                if (
                                    t_at < len(wf_tail)
                                    and apos_places[wf_tail[t_at]] > quote_places[-1]
                                ):
                                    has_trailing_poss_after_squote = True
                            if (
                                not (has_prior_direct and after == after_pair)
                                and not has_trailing_poss_after_squote
                            ):
                                return True
                        elif (
                            at == after - 1
                            and not has_prior_wf
                            and not pair_has_unmatched_apos
                        ):
                            exp_at = bisect_left(wf_exp, after)
                            if exp_at >= len(wf_exp):
                                return True
                            # A word-final ’ strictly after a
                            # non-word-final closer ’ and after
                            # the last " in the text stands
                            # outside every greedy pair either
                            # way; do not let it block retiring
                            # over bon’.
                            first_exp = wf_exp[exp_at]
                            if (
                                first_exp > after_pair
                                and apos_places[first_exp] > quote_places[-1]
                            ):
                                return True
                    elif outer_squote:
                        wf_nondeg = apos_parity.get(20 + exposed_p, [])
                        if bisect_left(wf_nondeg, after) >= len(wf_nondeg):
                            wf_dir = apos_parity.get(30 + exposed_p, [])
                            if squote_frames[-1] > buried and bisect_left(
                                wf_dir, after
                            ) < len(wf_dir):
                                return True
                            if bisect_right(
                                squote_opens, apos_places[at]
                            ) < bisect_left(
                                squote_opens, quote_places[nxt]
                            ) and bisect_left(wf_dir, after) >= len(wf_dir):
                                return True
        opener_char = opener[2]
        places, balance, _mins = _family_balance(positions, opener_char, balances)
        levels = balance_levels.get(opener_char)
        if levels is None:
            levels = {}
            for slot_at, level_at in enumerate(balance):
                levels.setdefault(level_at, []).append(slot_at)
            balance_levels[opener_char] = levels
        slot = bisect_left(places, open_pos)
        level = balance[slot - 1] if slot else 0
        at_level = levels.get(level, [])
        next_at = bisect_right(at_level, slot)
        if next_at >= len(at_level):
            if opener_char in {"«", "“"} and apos_frames and apos_frames[-1] > buried:
                top_apos_pos = marks[frames[apos_frames[-1]][0]][0]
                if not (
                    top_apos_pos > 0
                    and (
                        text[top_apos_pos - 1].isalnum()
                        or text[top_apos_pos - 1] == "_"
                    )
                ):
                    wf_all = apos_parity.get(-3, [])
                    wf_hi = bisect_left(wf_all, bisect_left(apos_places, top_apos_pos))
                    top_apos_pos = (
                        apos_places[wf_all[wf_hi - 1]]
                        if wf_hi > 0
                        and apos_places[wf_all[wf_hi - 1]] > marks[frames[buried][0]][0]
                        else -1
                    )
                if top_apos_pos > 0 and (
                    text[top_apos_pos - 1].isalnum() or text[top_apos_pos - 1] == "_"
                ):
                    top_slot = bisect_left(apos_places, top_apos_pos)
                    direct_slots = apos_parity.get(-1, [])
                    d_at = bisect_left(direct_slots, top_slot)
                    top_is_direct = (
                        d_at < len(direct_slots) and direct_slots[d_at] == top_slot
                    )
                    rem_q = len(quote_places) - first - 1
                    if not (top_is_direct and rem_q >= 2):
                        wf_exp = apos_parity.get(40 + exposed_p, [])
                        exp_at = bisect_left(wf_exp, bisect_right(apos_places, pos))
                        if (
                            exp_at >= len(wf_exp)
                            or apos_places[wf_exp[exp_at]] > quote_places[-1]
                        ):
                            return True
                        first_exp_pos = apos_places[wf_exp[exp_at]]
                        sq_opens = positions.get("‘", [])
                        sq_first = bisect_right(sq_opens, pos)
                        sq_end = bisect_left(sq_opens, first_exp_pos)
                        if sq_first < sq_end:
                            standalone = apos_parity.get(-4, [])
                            sa_end = bisect_left(
                                standalone, bisect_left(apos_places, first_exp_pos)
                            )
                            sa_after_last = bisect_left(
                                standalone,
                                bisect_right(apos_places, sq_opens[sq_end - 1]),
                            )
                            sa_after_first = bisect_left(
                                standalone,
                                bisect_right(apos_places, sq_opens[sq_first]),
                            )
                            if sa_after_last >= sa_end or (
                                sq_end - sq_first > sa_end - sa_after_first
                            ):
                                return True
                        if rem_q >= 3:
                            clean_gaps = apos_parity.get(-5, [])
                            has_clean_tail = bisect_left(clean_gaps, first + 2) < len(
                                clean_gaps
                            ) or (
                                bisect_right(
                                    positions.get("‘", []), quote_places[first + 2]
                                )
                                < bisect_left(positions.get("‘", []), quote_places[-1])
                            )
                            if has_clean_tail:
                                wf_nondeg = apos_parity.get(20 + exposed_p, [])
                                nondeg_at = bisect_left(
                                    wf_nondeg, bisect_right(apos_places, pos)
                                )
                                if (
                                    nondeg_at >= len(wf_nondeg)
                                    or apos_places[wf_nondeg[nondeg_at]]
                                    > quote_places[-1]
                                ):
                                    exp_after = bisect_left(
                                        wf_exp,
                                        bisect_right(
                                            apos_places, quote_places[first + 1]
                                        ),
                                    )
                                    if (
                                        exp_after >= len(wf_exp)
                                        or apos_places[wf_exp[exp_after]]
                                        > quote_places[-1]
                                    ):
                                        return True
            return False
        if not only_forward_above:
            return False
        closer_slot = at_level[next_at]
        closer_pos = places[closer_slot]
        if closer_pos <= pos:
            return False
        last = bisect_left(quote_places, closer_pos)
        span = last - first
        trailing = len(quote_places) - bisect_right(quote_places, closer_pos)
        lo_apos = bisect_right(apos_places, pos)
        hi_inner = bisect_left(apos_places, closer_pos)
        hi_after = bisect_right(apos_places, closer_pos)
        if span == 1:
            closer_is_wf = (
                opener_char == "‘"
                and closer_pos > 0
                and (text[closer_pos - 1].isalnum() or text[closer_pos - 1] == "_")
            )
            if closer_is_wf and last < len(quote_places):
                standalone = apos_parity.get(-4, [])
                sa_at = bisect_left(
                    standalone, bisect_right(apos_places, quote_places[last])
                )
                if (
                    sa_at < len(standalone)
                    and bisect_left(quote_places, apos_places[standalone[sa_at]])
                    == first + 2
                ):
                    closer_pos = apos_places[standalone[sa_at]]
                    closer_slot = bisect_left(places, closer_pos)
                    level = balance[closer_slot]
                    at_level = levels.get(level, [])
                    next_at = bisect_left(at_level, closer_slot)
                    last = bisect_left(quote_places, closer_pos)
                    span = last - first
                    trailing = len(quote_places) - bisect_right(
                        quote_places, closer_pos
                    )
                    hi_inner = bisect_left(apos_places, closer_pos)
                    hi_after = bisect_right(apos_places, closer_pos)
        if span == 1:
            closer_is_wf = (
                opener_char == "‘"
                and closer_pos > 0
                and (text[closer_pos - 1].isalnum() or text[closer_pos - 1] == "_")
            )
            hi_span1 = hi_after if closer_is_wf else hi_inner
            if lo_apos < hi_span1:
                return False
            if trailing <= 0:
                if closer_slot + 1 < len(places) and balance[closer_slot + 1] > level:
                    next_opener_pos = places[closer_slot + 1]
                    next_apos = bisect_left(apos_places, next_opener_pos)
                    wf_all = apos_parity.get(-3, [])
                    wf_lo = bisect_left(wf_all, hi_after)
                    wf_hi = bisect_left(wf_all, next_apos)
                    if wf_lo < wf_hi:
                        if next_at + 1 >= len(at_level):
                            return True
                        next_closer_pos = places[at_level[next_at + 1]]
                        next_closer_apos = bisect_left(apos_places, next_closer_pos)
                        if bisect_left(wf_all, next_apos) >= bisect_left(
                            wf_all, next_closer_apos
                        ) and bool(
                            text[
                                apos_places[wf_all[wf_hi - 1]] + 1 : next_opener_pos
                            ].strip()
                        ):
                            return True
                return False
            if trailing % 2 == 0:
                wf_exp_span1 = apos_parity.get(
                    (40 if trailing == 2 else 20) + exposed_p, []
                )
                next_q_apos = bisect_left(apos_places, quote_places[last])
                return bisect_left(wf_exp_span1, hi_after) >= bisect_left(
                    wf_exp_span1, next_q_apos
                )
            if closer_slot + 1 < len(places) and balance[closer_slot + 1] > level:
                next_opener_pos = places[closer_slot + 1]
                next_apos = bisect_left(apos_places, next_opener_pos)
                wf_all = apos_parity.get(-3, [])
                if next_at + 1 < len(at_level):
                    next_closer_pos = places[at_level[next_at + 1]]
                    next_closer_apos = bisect_left(apos_places, next_closer_pos)
                    if bisect_left(wf_all, next_apos) < bisect_left(
                        wf_all, next_closer_apos
                    ):
                        return False
                elif bisect_left(wf_all, hi_after) < bisect_left(wf_all, next_apos):
                    return True
            wf_sheltered = apos_parity.get(10 + (first % 2), [])
            sh_at = bisect_left(wf_sheltered, hi_after)
            return (
                sh_at < len(wf_sheltered)
                and apos_places[wf_sheltered[sh_at]] < quote_places[-1]
            )
        tail_apos = bisect_right(apos_places, quote_places[last - 1])
        if tail_apos < hi_inner:
            return False
        wf_nondirect = apos_parity.get(20 + exposed_p, [])
        if bisect_left(wf_nondirect, lo_apos) < bisect_left(wf_nondirect, tail_apos):
            return False
        wf_direct = apos_parity.get(30 + exposed_p, [])
        has_direct = bisect_left(wf_direct, lo_apos) < bisect_left(wf_direct, tail_apos)
        if span % 2 == 1:
            if trailing % 2 == 0:
                return True
            return has_direct
        if has_direct:
            shifted = (
                opener_char in {"«", "“"}
                and last < len(quote_places)
                and hi_after == bisect_left(apos_places, quote_places[last])
            )
            after_exp_p = first % 2 if shifted else exposed_p
            wf_after_exp = apos_parity.get(40 + after_exp_p, [])
            exp_at = bisect_left(wf_after_exp, hi_after)
            no_exposed_after = (
                exp_at >= len(wf_after_exp)
                or apos_places[wf_after_exp[exp_at]] > quote_places[-1]
                or (
                    trailing % 2 == 1
                    and bisect_right(positions.get(opener_char, []), closer_pos)
                    >= len(positions.get(opener_char, []))
                )
            )
            if (
                not no_exposed_after
                and shifted
                and trailing % 2 == 0
                and bisect_right(positions.get(opener_char, []), closer_pos)
                >= len(positions.get(opener_char, []))
            ):
                exp_slot = wf_after_exp[exp_at]
                q_exp = bisect_left(quote_places, apos_places[exp_slot])
                if q_exp == len(quote_places) - 2:
                    wf_post = apos_parity.get(40 + exposed_p, [])
                    p_at = bisect_left(
                        wf_post, bisect_right(apos_places, quote_places[q_exp])
                    )
                    if (
                        p_at >= len(wf_post)
                        or apos_places[wf_post[p_at]] > quote_places[-1]
                    ):
                        no_exposed_after = True
            if (
                no_exposed_after
                and closer_slot + 1 < len(places)
                and balance[closer_slot + 1] > level
                and next_at + 1 < len(at_level)
            ):
                next_opener_pos = places[closer_slot + 1]
                next_closer_pos = places[at_level[next_at + 1]]
                next_apos = bisect_left(apos_places, next_opener_pos)
                next_closer_apos = bisect_left(apos_places, next_closer_pos)
                wf_all = apos_parity.get(-3, [])
                if bisect_left(wf_all, next_apos) < bisect_left(
                    wf_all, next_closer_apos
                ):
                    no_exposed_after = False
            if span >= 4:
                if trailing == 0 or no_exposed_after:
                    return True
            elif trailing >= 2 and no_exposed_after:
                clean_gaps = apos_parity.get(-5, [])
                if bisect_left(clean_gaps, last) < len(clean_gaps):
                    return True
        return False

    def find_viable(char: str, slot: int) -> int:
        slots = viable[char]
        root = slot
        while root >= 0 and slots[root] != root:
            root = slots[root]
        while slot >= 0 and slots[slot] != root:
            slots[slot], slot = root, slots[slot]
        return root

    # How many openings of each family have actually
    # retired: the standing question's record reads it
    # to tell a stable base from a moved one (see
    # take_stands_in_every_reading).
    retire_epochs: dict[str, int] = {}

    opening_slots: dict[str, dict[int, int]] = {
        char: {opening: slot for slot, opening in enumerate(openings)}
        for char, openings in openings_by_char.items()
    }
    viable: dict[str, list[int]] = {
        char: list(range(len(openings))) for char, openings in openings_by_char.items()
    }

    def retire_opening(char: str, opening: int) -> None:
        slot = opening_slots[char][opening]
        if viable[char][slot] == slot:
            viable[char][slot] = find_viable(char, slot - 1)
            retire_epochs[char] = retire_epochs.get(char, 0) + 1
            # The standing record's ground moved (see
            # stands_memo): every entry resting on this
            # opening's standing, and every entry whose
            # skipped openings' claims this family's new
            # viability can re-answer, is decertified.
            for link in list(dep_entries.get(opening, ())):
                invalidate_link(link)
            for link in list(family_skipped_entries.get(char, ())):
                invalidate_link(link)

    closer_to_opener: dict[int, int] = {}
    # The completed pairs read the other way, opener to
    # closer, written at the same completions: the
    # spent-closer question reads the pairs standing
    # between two marks off it (see
    # thief_is_spent_closer).
    opener_to_closer: dict[int, int] = {}
    # The standing frames' claims, read the other way:
    # for each opening, the frames standing whose claim
    # answer (see claim_of) is that opening as pushed,
    # kept true as frames are pushed, rescued openers
    # are taken and frames pop (see push_frame,
    # take_rescue, pop_frame). A frame's claim is born
    # when the frame is pushed and moves only when the
    # opening it answers is taken by a rescue — a
    # genuine pair completing over it is impossible
    # while the frame stands, by the stack's own
    # order — so the record names, at every moment,
    # exactly the frames whose pair would close at
    # that opening. The standing question reads it to
    # ask whether a standing frame already claims an
    # opening a chain lands on (see
    # claimed_by_standing). frame_answer is each
    # standing closing frame's current answer, the
    # record a pop cleans up by; claims_epoch counts
    # the pops of frames that held an answer, the
    # second half of the standing record's stability
    # (see take_stands_in_every_reading).
    standing_claims: dict[int, set[int]] = {}
    frame_answer: dict[int, int | None] = {}
    # The text positions of the standing frames that
    # hold a claim answer, kept beside frame_answer: a
    # run that sweeps such a frame into claimed retires
    # the claim it held without the frame popping, and
    # the sweep must count in the same epoch the pops
    # count in, or a standing verdict memoized over the
    # frame's skip outlives the ground it read (see
    # derive_run's commit and pop_frame).
    claimant_positions: set[int] = set()
    # The openings a rescue has retired whose
    # claimants have not yet been re-read to their
    # new answers: the migration take_rescue used to
    # run inline, once per rescue, re-indexing every
    # claimant of the opening each time — a burst of
    # rescues over one claim group paid that cost per
    # rescue for an index no question reads between
    # rescues. The migration is deferred to the next
    # standing question (see flush_claims), which the
    # index serves exactly: until then a claimant
    # physically stands in the set its recorded
    # answer names, so a pop cleans it up by that
    # answer, stale or not, exactly as it finds it.
    dirty_claims: set[int] = set()
    claims_epoch = 0
    frames: list[tuple[int, str, str]] = []
    # The length of the run of ’ frames standing at
    # the top of the stack, kept beside the stack
    # itself, one entry per frame: the entry at a
    # frame is the run that ends at that frame — its
    # own length when the frame is a ’ frame, the
    # entry below it plus one, and zero at any other
    # frame. The retirement below (see the pairedclosers
    # and " branches) reads the run where a backwards
    # pair completes under one, and counting the run
    # off the stack on every arrival recounted the
    # whole of it at every mark that followed a long
    # run without retiring it — the same run paid for
    # once per arrival over it. Kept in lockstep with
    # the stack, the run is read in O(1) and a pop
    # restores the run of the stack that remains from
    # the entry the frame below recorded, as the
    # stack's own records are handed down (see
    # pop_frame).
    trailing_apos: list[int] = []
    # The openings that complete a backwards pair while a
    # pair this reading reads forwards stands open below
    # the thief's frame: such an opening is that pair's
    # content, and the backwards pair over it is nested
    # inside a genuine pair — the ‘ of «!’‘», which the
    # « pair around it already speaks for. The container
    # is recorded by name — the innermost forwards
    # opener standing below the thief's frame at the
    # completion — not by a count of forwards frames:
    # a depth count cannot tell a container that has
    # since closed («!’‘», whose » pops the « before any
    # head outside it is judged) from one still open
    # around the head that asks (« !’ et ‘très bon’ et
    # ‘fin’ », where the « that holds the thief holds
    # the head too, and the pair inside it is read by
    # the cascade of that same container). The stack of
    # the forwards openers standing, kept with the
    # frames, serves both the recording and the question
    # in O(1) where the head's claim route below asks it.
    # The question the stack serves is membership — is
    # the recorded container still open around the head
    # that asks — not innermost-ness: a forwards pair
    # opened inside the container and still open itself
    # stands on top of it without closing it (the “ of
    # ‘très “ bon’, open over the « that holds them
    # both), so the stack is kept as a set beside the
    # list, in the same lockstep, and the question reads
    # the set. A container that has closed is off both
    # — «!’‘» stays isolated, for its » removes the «
    # from the set as it pops it from the list.
    container_of: dict[int, int] = {}
    open_forward: list[int] = []
    open_forward_set: set[int] = set()
    # Beside open_forward, in the same lockstep: for each
    # of its prefixes, the mark of the innermost opener of
    # the prefix whose pair the text completes — an opener
    # is live when its family's forwards ledger (see
    # balance_of), read after its own mark, returns to
    # the level before it, with the same correction
    # frame_dead reads it with when the opener's own mark
    # stands discounted there. The forwards ledger is the
    # evidence of the opener's own direction: a backwards
    # pair standing after it (»foo«) is discounted there
    # whole, and its closing mark returning the family's
    # plain balance to the opener's level is no closer of
    # the opener's — the plain balance read the stray «
    # before »foo« live on exactly that return. A stray
    # opener with no closer anywhere in the text is dead
    # weight on the stack: it encloses nothing, and the
    # scope question in derive_run reads this stack, not
    # the raw one. Liveness is a property of the text, so
    # it is judged once, when the frame is pushed.
    open_forward_live: list[int | None] = []
    waiting: Counter[str] = Counter()
    completed: set[tuple[int, int]] = set()
    # The opener of the pair the scan completed last,
    # kept beside the pairs themselves: the pairs are
    # laminar and complete in the order of their
    # closers, so the last pair completed before a
    # head's own completion is the widest ground the
    # trimming below reads a plain segment's
    # separation off (see derive_run's commit) — a
    # completed pair standing between a segment and
    # the head separates them exactly when the last
    # such pair's opener stands after the segment's
    # top frame, for a pair completed over a frame
    # still standing below the head would have
    # retired that frame as it completed.
    last_completed_opener: int | None = None
    # The text positions of the closers the completed
    # pairs took, kept one O(1) entry per completion
    # beside the pairs themselves: the acquittal gate
    # reads the set whole on every question (see
    # _outer_pair_reads_head), and rebuilding it from
    # the pairs on each question made a repeated shape
    # pay for every pair completed before it.
    consumed_closers: set[int] = set()
    leftovers: set[tuple[int, str]] = set()
    claimed: set[int] = set()
    # The openers of the pairs this reading completes on
    # their own terms — an opening mark closed by its own
    # family's closer — and the stolen openings a rescued
    # closer has already taken: the two sets the rescue
    # below reads, each updated in O(1) as the scan goes.
    genuine_openers: set[int] = set()
    rescued: set[int] = set()
    # The positions of the marks whose backwards pairs
    # took an opening mark for a closer and which are no
    # shadows themselves — an earlier run claimed them,
    # they were rescued as a stolen pair's real closer,
    # or they are no candidates at all, so no run can
    # ever neutralize them and their take stands in every
    # re-reading: a theft by any of them leaves the
    # opening's own closer standing after it, awaiting
    # the opening it lost.
    taken_by: set[int] = set()
    # The mark indices, by closing character, of the
    # closers whose backwards pairs no derivation judges
    # (their openers are no candidates, so the elif in the
    # scan registers their take where it happens). Such a
    # closer is no shadow and keeps no rescue: it stands
    # in the text for good, and a stolen opening whose own
    # closer is one of them is awaited by that closer, not
    # by a later asker (see stolen_opening_for). A take is
    # registered where its pair completes, and nested
    # pairs complete inside-out, so completion order is
    # not opening order: each take is inserted at its
    # opening's place, and each list stays sorted by
    # opening for the question's bisect to read. The
    # writes are one per unjudged pair in the whole scan
    # and the insertion moves pointers in C; the reads —
    # one bisect per rescue question — stay O(log n).
    unjudged_takes: dict[str, list[int]] = {}
    # The same takes as a set of opener indices, for the
    # rescue question's premise: whether the pair that
    # took an opening was one no derivation judges is
    # asked once per question and stays O(1).
    unjudged_openers: set[int] = set()
    # The mark indices at which a judged backwards pair
    # completed — a pair a derivation ran for, whose
    # opener is a candidate — in the order they
    # completed, which is mark order, so membership is
    # a bisect, never a walk. Such a pair does not
    # stand in the re-reading the caller takes: its
    # opener is neutralized or barred there, and its
    # closer is read again on other terms. Whether a
    # take by an unjudged thief stands in every reading
    # is asked of the thief's own way to the opening it
    # took (see take_stands_in_every_reading): a judged
    # pair cleared that way only when the opening the
    # thief would have closed in the re-reading — the
    # nearest opening of the thief's family standing
    # before the thief — is one a judged pair took for
    # its closer, and no rescue has claimed it since. A
    # judged pair that took any other opening, however
    # early in the text, cleared nothing for this
    # thief: the elision pair that consumed an ‘autre
    # three quotations back leaves a later thief to
    # open backwards on its own terms once another
    # frame has taken that ‘autre for its own closer.
    # A standing head's closer is never registered
    # here (see _witness_reading): the head the
    # orphaned-closer test acquits is no shadow, its
    # run is dropped whole by the caller, and its pair
    # stands in the re-reading like any pair the text
    # completes — a thief whose way ran through it
    # took its opening in every reading, and the
    # registration would read that take as a judged
    # pair's leavings. The standing heads are named
    # by their opener's mark index, as the set below
    # is keyed.
    standing = standing_heads if standing_heads is not None else frozenset()
    judged_closers: list[int] = []
    # The positions of the frames that have taken a stolen
    # opening as its real closer in a walk below — the taker
    # and every claimant a walk registered before judging
    # its head, and the closer a walk stopped at. Such a
    # frame's pair is real: it stands in every later walk
    # as the barrier the cascade stops at, as a claimed
    # frame does for a group, and no later run sweeps it.
    # A group or block holding one at its bottom is jumped
    # only from the first frame above it that has not
    # taken one: the taken frame stands below the segment
    # as the barrier it is, and the jumps advance their
    # recorded bottoms past it (see derive_run).
    rescued_frames: set[int] = set()
    # The rescues no committed run stands behind. A walk
    # whose head is itself a stolen pair's real closer
    # commits no run (see derive_run), but the claimants
    # its walk registered stay registered: the frames it
    # rescued are real closers, and their takings stand.
    # What does not stand is a judgment of the frames
    # below them — that walk's parts are gone, and no
    # committed walk has judged those frames since. So a
    # frame rescued by such a walk bounds a later walk
    # only while its claim lives; a frame a committed
    # run's walk rescued is a barrier whether its claim
    # lives or not, for its judgment stands in the run
    # that committed it. The set is kept as walks end: a
    # walk that commits clears the frames it rescued, a
    # walk that commits nothing leaves them marked.
    uncommitted_rescues: set[int] = set()

    def note_rescued(f_index: int) -> None:
        # Record a frame that has taken a stolen opening:
        # its position joins rescued_frames, the one set
        # every later question reads — the group and block
        # jumps ask it of the frame itself, at their own
        # bottoms, and keep no count of their own beside it.
        pos = marks[f_index][0]
        if pos in rescued_frames:
            return
        rescued_frames.add(pos)
        # The rescued frame's claim is read no longer,
        # and the rescue can re-answer the claims of its
        # whole family: the standing record's ground
        # moved (see stands_memo). The answer read is
        # the one the frame holds now: a rescue earlier
        # in the same burst may have moved it since the
        # record was last flushed, and invalidating the
        # retired answer instead would leave the entries
        # resting on the live one standing — so the
        # record is flushed before it is read, as
        # everywhere the record is asked.
        flush_claims()
        rescued_answer = frame_answer.get(f_index)
        if rescued_answer is not None:
            invalidate_claim(rescued_answer)
        rescued_family = pairedopeners.get(marks[f_index][1])
        if rescued_family is not None:
            for link in list(family_skipped_entries.get(rescued_family, ())):
                invalidate_link(link)

    # The run walk's index, maintained only when runs are
    # derived. static_plain and skip_to are recorded per
    # frame as it is pushed: a candidate frame is
    # static-plain when neither rescue question can ever
    # take it — the opening just before it was not stolen
    # by a pair already taken, which is final before the
    # push since that pair completed at the opening
    # itself, and the nearest opening of the frame's
    # family still viable before it is not stolen either.
    # The second answer is final too: an opening leaves
    # the viable set after the push only by completing
    # genuinely — impossible for an opening whose frame
    # stands below this one, which cannot complete before
    # this frame pops — or by being taken as a rescue, and
    # a rescue takes only a stolen opening, so a nearest
    # viable opening that is not stolen is never retired
    # and the question reads it forever. (A stolen opening
    # anywhere earlier in the family's prefix settles
    # nothing: the question reads the nearest viable
    # opening, not the prefix.) A frame a walk examines
    # live and finds claiming nothing is recorded plain
    # then, on the same derivation, and its link is
    # patched from the frames below it. skip_to is the
    # stack slot of the first frame at or below the frame
    # where a walk for its shape stops — another shape, no
    # candidate, not static-plain or already claimed — or
    # None at the stack's bottom. A frame's slot never
    # moves while it stands, and a claim lands only on the
    # segment directly below the completing head, so no
    # recorded link ever goes stale.
    static_plain: dict[int, bool] = {}
    skip_to: dict[int, int | None] = {}
    # The descent links of the walk below a dead
    # uncommitted rescue (see derive_run): for a frame a
    # walk descended past, the frame it landed on — the
    # first frame below the descended run it did not
    # descend past — or None when the run reached the
    # stack's bottom. A frame the descent passes is
    # transparent forever: its claim is dead, and an
    # answer never revives; it can never be rescued,
    # for a rescue is a claimant's or a barrier's and
    # both read a live claim; and it leaves
    # uncommitted_rescues only in a committing walk's
    # rescued set, which it can never join. So the run
    # a walk descended is descended once, and the walks
    # to come land where it landed — the landing is
    # re-read where it stands, and a landing that has
    # since popped leaves the link stale and the walk
    # steps down as before. The links are compressed as
    # they are followed: a frame whose link a walk
    # follows joins that walk's descent run, and the
    # flush at the walk's landing records its link
    # again at the landing actually reached, so no walk
    # hops a chain of descents link by link. A frame
    # that is no candidate, met in a descent with its
    # claim dead, is linked the same way — and its link
    # is followed only in a descent, never by a walk
    # that meets it standing on its own. The mark
    # itself is the rule (see derive_run); the link is
    # only its cost. A descent's landing may itself be
    # a static-plain frame: the walk folds that frame's
    # plain jump into the descent (see fold_plain in
    # derive_run) and crosses the block as part of the
    # same descent, so a stack alternating dead rescues
    # and plain frames — where each table's jump stops
    # at the other table's frames, and every walk over
    # it hopped the alternation pair by pair — is
    # crossed by one descent, its dead frames linked to
    # the one landing, and its plain frames collected
    # as one composite part the commit reads by
    # substance, not by span.
    dead_skip: dict[int, int | None] = {}
    # The plain floor of each descent link whose
    # compressed edge crossed plain frames, kept beside
    # the links themselves: the slot of the lowest
    # plain frame the edge crosses, recorded at the
    # flush that records the link, when a plain fold
    # came after the frame entered that walk's descent;
    # the entry is rewritten at a flush that records
    # the link again (with the new crossing's floor, or
    # removed when no fold came after its entry), and
    # removed at the commit of a composite part whose
    # span covers the frame — that commit claims the
    # plain frames the crossing stood for, and the
    # record's errand is done (see derive_run). A link
    # absent from the table crossed no plain frame:
    # following it lends the descent no crossing and
    # does not extend the descent's own plain floor
    # (see derive_run). The floor is what bounds the
    # composite part a committing walk emits — the
    # part is (descent_top, plain floor), never the
    # whole span down to the landing — where a boolean
    # crossing flag let every unit pushed onto an
    # already-committed compressed stack re-emit the
    # composite over the entire stack below it and
    # charged that span to every committing head.
    # Following a link in the table
    # lends the descent the crossing the edge stands
    # for (see derive_run): a walk that compressed a
    # link over a folded plain block — its own walk
    # discarded, its part gone — left the landing
    # recorded and the crossing forgotten, and every
    # committing walk that followed the link after it
    # emitted no composite part for the plain frames
    # below, which leaked one by one into the text.
    dead_skip_plain_bottom: dict[int, int] = {}
    # The claim groups of the walk, maintained beside the
    # index above and only when runs are derived. Frames
    # standing one below another that were answered by the
    # same opening as each was pushed share that answer at
    # every moment, and the group is keyed by the answer
    # itself (see push_frame), not by the question's raw
    # inputs — the opening just before the frame and the
    # count of its family's openings before it — which
    # differ frame by frame where every opening between
    # them and the answer is already spent, shattering the
    # group into singletons the walk then re-asks one by
    # one. The sharing is derived, not assumed: a claim is
    # never born after its frame is pushed — the first
    # question's thief either stands before the frame, and
    # then it stands in taken_by already as the frame is
    # pushed, the pair it closes ending at the thief
    # itself, or it stands after the frame, and then the
    # pair it closes is a pair the frame stands inside,
    # which completes only once the frame above it has
    # popped; and the second question's nearest viable
    # opening is never rescued when it is not stolen, and
    # cannot complete genuinely while a frame above it
    # stands — so an answer can
    # only die or move down to the next viable opening —
    # and it moves the same for every frame of the group:
    # two frames answered by one opening through the first
    # question stand after that same opening, so no
    # opening mark stands between them for their second
    # questions to read differently; and two answered
    # through the second question, or one through each,
    # have no viable opening of the family standing
    # between the earlier frame and the later frame's
    # push — a viable one there would have been the later
    # frame's own nearest, and its answer another — and
    # an opening only ever leaves the viable set, so none
    # stands between them later either. The answer a walk
    # relies on is re-read on the spot in any case (see
    # derive_run); the key only decides which frames may
    # be asked together, and it is never invalidated,
    # because the equality it records is permanent. Such a
    # run of frames is a group, named by its first (deepest)
    # frame: group_of maps a frame to its group, and groups
    # records, per group, the stack slot of its first frame,
    # the frame a recording walk may jump from, and how many
    # of its frames committed runs have claimed. A walk
    # that has examined a whole group and found its shared
    # answer alive records the group; a later walk meeting
    # the recorded frame asks the question once, of the
    # group's first frame, and jumps the group (see
    # derive_run) — where asking it once per frame, for
    # every head above the group, is the quadratic this
    # reading exists in dense texts to avoid: five thousand
    # frames below each of five thousand heads, each frame
    # pointing at the one stolen opening the head before it
    # spent, or at the next one standing. A group a
    # committed run has claimed into is never jumped — the
    # claimed count is kept as runs commit, below — because
    # a claimed frame is a barrier the walk must stop at,
    # and a group is jumped only whole. A group whose first
    # frame has popped is gone with it: a walk meets only
    # standing frames, and the recorded frame of a group
    # that no longer stands is never met again.
    group_of: dict[int, int] = {}
    groups: dict[int, dict] = {}
    # The claim blocks of the walk, maintained beside the
    # groups and only when runs are derived. A group serves
    # frames that share one answer; the frames of a dense
    # text may share nothing but their shape — each x’
    # below a row of stolen pairs is answered by the opening
    # its own predecessor took, a different opening frame by
    # frame, so every group is a singleton and every head
    # above them re-walks them all. What a walk needs of
    # such a run of frames is not their answers but the
    # deepest claimant among them: the cascade takes the
    # earliest claimant in the text, the frames above it are
    # the head's shadows whatever they claim, and the frames
    # below it are no part of the run. So a walk that has
    # examined a contiguous run of frames, every one of
    # them claiming, records the run as a block, named by
    # its deepest frame: a later walk meeting the block's
    # top frame asks the question once, of that deepest
    # frame, re-read on the spot, and jumps the block,
    # collecting its frames as one segment with the deepest
    # frame standing among the claims — the same jump a
    # group serves, over frames that share no answer. A
    # walk that examines frames standing directly above a
    # block it jumped extends the block over them, when
    # every one of them claims: the deepest claimant does
    # not move, and the frames join the block above it. A
    # block a committed run has claimed into is never
    # jumped, as a group is not — the claimed count is kept
    # as runs commit, below. When the re-read finds the
    # deepest frame's answer dead, the block is dissolved
    # and read from the bottom up only until the first
    # frame that still claims: the frames below it are
    # claimless forever (a frame a walk examines and finds
    # claiming nothing can never claim — see derive_run)
    # and are recorded plain where they stand, and the
    # claiming frame founds the block anew over the frames
    # above it, which the walk does not read — so a block
    # whose answer dies frame by frame from the bottom
    # costs each frame once, not the block at every head.
    # A block never covers a frame of a claim group of two
    # or more: those frames are the group index's to
    # serve, and a block standing over them would be
    # probed and dissolved in their place.
    blocks: dict[int, dict] = {}
    block_of: dict[int, int] = {}
    block_top: dict[int, int] = {}

    def group_size_of(f_index: int) -> int:
        # The number of frames of the frame's claim group
        # standing on the stack at the moment of the
        # question, kept in the group record as frames are
        # pushed and popped. The count is never built once
        # over group_of: runs are derived inline during
        # the scan, before the later frames of a group are
        # pushed, and a count frozen at the first question
        # read every group founded afterwards as a
        # singleton — its trimming and its exclusion from
        # the block index both stood down on a number the
        # stack no longer stood in. A frame in a group of
        # two or more is the group index's to serve; the
        # block index is for the frames no group jump can
        # carry — the singleton groups' frames.
        gid = group_of.get(f_index)
        return groups[gid]["size"] if gid is not None else 1

    index_of_pos: dict[int, int] = {
        pos: index for index, (pos, _char) in enumerate(marks)
    }

    def stolen_opening_for(index: int, own: str) -> int | None:
        # The opening the candidate at index would take as
        # a stolen pair's real closer, or None (see the
        # docstring): the nearest opening of the family it
        # awaits that no genuine pair consumed and no
        # rescued closer has taken, when that opening was
        # itself taken as a closer by a pair an earlier run
        # claimed — or by a closer an earlier rescue kept,
        # which steals the next opening in its turn. That
        # nearest opening is the only one the candidate
        # could close — the scan's stack discipline pairs a
        # closer with the innermost opening still standing
        # — so the question stops there either way, and the
        # union-find above hands it over without a walk.
        # The question is pure: which candidate takes the
        # opening is the cascade's to decide, in text order,
        # and the rescue is registered only then.
        openings = openings_by_char.get(pairedopeners[own])
        if not openings:
            return None
        slot = find_viable(pairedopeners[own], bisect_left(openings, index) - 1)
        if slot < 0:
            return None
        opening = openings[slot]
        stolen_by = closer_to_opener.get(opening)
        if stolen_by is not None and stolen_by in unjudged_openers:
            # The thief is a pair no derivation judges: it
            # stands in every reading, so the opening it
            # took is not awaiting a closer in any of
            # them — the rescue this question serves is
            # for an opening a neutralization can free,
            # one a claimed run or a rescued closer took.
            # The opening's own closer, when there is one,
            # is served by claim_of's first question,
            # which reads its own pair's opening, not by
            # this one.
            return None
        if stolen_by is not None and marks[stolen_by][0] in taken_by:
            # One more stop: the opening's own closer may
            # already stand between the thief and the asker
            # as a closer no derivation judged — after
            # punctuation, say, so no run will ever
            # neutralize it and no walk registered it. Such
            # a closer took an opening of its own in an
            # unjudged pair, and in the re-reading it is
            # this opening's closer, standing first: the
            # asker, further along, closes nothing of this
            # opening's. (The ’ of ‘autre!’ in the barrier
            # shapes: l’ took ‘autre’ for its closer, but
            # autre’ itself took ‘users’ in an unjudged
            # pair, and it is autre’ that closes ‘autre’
            # once l’ is gone — not the l’ of l’« c »
            # further down the text, which the theft alone
            # would have handed the opening to.)
            unjudged = unjudged_takes.get(own)
            if unjudged:
                # The search starts at the opening, not at
                # the thief: a take standing before the
                # opening — between the thief and the
                # opening, say a valid reverse pair nested
                # inside the thief's own pair — precedes
                # the opening in the text and closes
                # nothing of it; only a take standing after
                # the opening is this opening's closer in
                # the re-reading.
                first = bisect_left(unjudged, opening + 1)
                if first < len(unjudged) and unjudged[first] < index:
                    return None
            return opening
        return None

    def take_rescue(opening: int) -> None:
        rescued.add(opening)
        retire_opening(marks[opening][1], opening)
        # The frames that stood claiming this opening
        # claim it no longer: a rescued opening is
        # closed, and their answer has moved to the
        # next opening that stands for them, or died.
        # The opening is marked for migration and the
        # claimants are re-read when the standing
        # index is next asked (see flush_claims): a
        # burst of rescues retires many openings
        # before any question is asked, and re-reading
        # the claimants at each rescue re-indexed the
        # same frames once per rescue, to answers the
        # next rescue in the burst moved again.
        if standing_claims.get(opening):
            dirty_claims.add(opening)

    def flush_claims() -> None:
        # The deferred half of take_rescue: re-read
        # the claimants of every opening a rescue has
        # retired since the record was last asked, once
        # per claim group — frames that share an answer
        # share its fate at every moment (see the claim
        # groups' index) — reading each group's answer
        # off the ground as it stands now, so a frame a
        # burst of rescues moved three times is
        # re-indexed once, to its final answer. After
        # the flush the record names, exactly as it did
        # when the migration ran at each rescue, every
        # opening a standing frame claims and no opening
        # one has left. claim_of never names a rescued
        # opening, so no frame is migrated into a set
        # this same flush still has to drain.
        while dirty_claims:
            opening = dirty_claims.pop()
            claimants = standing_claims.pop(opening, None)
            invalidate_claim(opening)
            if not claimants:
                continue
            by_group: dict[int | None, list[int]] = {}
            for f_index in claimants:
                by_group.setdefault(group_of.get(f_index), []).append(f_index)
            for members in by_group.values():
                rep = members[0]
                new_answer = claim_of(rep, marks[rep][1])
                if new_answer is not None:
                    invalidate_claim(new_answer)
                for f_index in members:
                    frame_answer[f_index] = new_answer
                    if new_answer is not None:
                        standing_claims.setdefault(new_answer, set()).add(f_index)

    def claim_of(f_index: int, f_own: str) -> int | None:
        # The opening a frame would take as a stolen pair's
        # real closer, or None — the two rescue questions,
        # in their order, asked purely: the nearest
        # opening of the frame's own family before the
        # frame, read off that family's index — a frame
        # awaiting « cannot close a ‘ pair whatever took
        # that ‘ for a closer (the stray » of ‘» autre’,
        # which would otherwise be handed the ‘ the l’
        # above it took, ahead of autre’ itself), and an
        # inner pair of another family closing between
        # that opening and the frame stands in neither's
        # way (the «x» nested in ‘ok «x» ok’, whose »
        # closes an instant before ok’, which is ‘ok's
        # own closer all the same — the nearest opening
        # mark before ok’ is that «, and reading the
        # question off it left the ‘ok behind it
        # unasked) — when the pair that took it as a
        # closer stands in taken_by and no rescued closer
        # has taken the opening itself; else the nearest
        # viable opening of the frame's family, when a
        # claimed pair took that one. Nothing is registered
        # here: a frame whose own pair's opening mark an
        # earlier run's pair took — the ’ of ‘autre’ after
        # l’ took its ‘ — closes its own pair read with that
        # earlier run neutralized, and so does a frame that
        # is itself a stolen pair's real closer; but when
        # two frames claim one opening, the cascade reaches
        # the earlier in the text first, and the walk
        # decides the claims together (see derive_run). An
        # opening a rescued closer has already taken is
        # closed — it is that closer's pair, and a frame
        # still pointing at it claims a pair that is no
        # longer standing: its answer is read from the
        # second question instead, whose openings are the
        # viable ones, from which a rescued opening has
        # already left. A block of frames pointing at one
        # rescued opening is therefore claimless as a block,
        # and is recorded plain as one (see derive_run).
        openings = openings_by_char.get(pairedopeners[f_own])
        opening_before = None
        if openings:
            slot = bisect_left(openings, f_index) - 1
            if slot >= 0:
                opening_before = openings[slot]
        if opening_before is not None and opening_before not in rescued:
            stolen_by = closer_to_opener.get(opening_before)
            if stolen_by is not None and marks[stolen_by][0] in taken_by:
                return opening_before
        return stolen_opening_for(f_index, f_own)

    # The standing question's answers, recorded per
    # thief: a thief's way to the opening it took runs
    # over openings and thieves that all stand before
    # it in the text, so the answer the chain reaches
    # is the answer for every thief on the chain, and
    # a later question over the same chain reads the
    # record instead of walking it again — chained
    # thieves are answered in O(1) amortized time,
    # never once per link per frame that asks. The
    # record is kept honest about the ground it was
    # read off: an entry carries one link's own
    # segment — the landings that link itself walked
    # and the openings it skipped over a standing
    # frame's claim — and the link below it, whose
    # answer this link's answer rests on. The segment
    # is the unit of the record because the suffix was
    # the cliff in it: a long chain's entries carried
    # the whole suffix below each link, a suffix past
    # the carrying limit was recorded with no
    # landings at all and read only on the unmoved
    # ground, and the ground moves at every rescue —
    # so a chain of k links was walked again, and its
    # suffixes re-read, once per thief the scan's end
    # asked about, at the cost of the chain's length a
    # third time over. A link's own segment is short
    # by the walk's own shape — the openings one link
    # examines before it lands or the chain moves on —
    # and it answers for its own link, the span its
    # question was asked over, never for the thief at
    # the chain's head.
    # An entry is (answer, the link's own landings,
    # the openings it skipped, the link below it, the
    # landing its continuation read as unjudged). Its
    # honesty is kept eagerly, not re-derived at each
    # reading: every event that can move the ground a
    # segment stands on — an opening of the family
    # retiring, a standing claim on one of its openings
    # being born, dying, migrating or swept, a landing
    # of its chain becoming a judged pair's closer —
    # invalidates the entries that rest on it, and the
    # invalidation runs up the chain to every link
    # whose answer rested on an invalidated one (see
    # the hooks at retire_opening, push_frame,
    # pop_frame, flush_claims, the derivation's commit
    # sweep, note_rescued and the judged completion).
    # A recorded answer is read only while its entry
    # stands valid, which the reading checks in O(1):
    # the chain is certified once, when it is
    # recorded, and decertified by the event itself,
    # never re-walked per question.
    stands_memo: dict[
        int,
        tuple[bool, tuple[int, ...], tuple[int, ...], int | None, int | None],
    ] = {}
    stands_valid: dict[int, bool] = {}
    dep_entries: dict[int, set[int]] = {}
    claim_dep_entries: dict[int, set[int]] = {}
    skipped_families: dict[int, str] = {}
    family_skipped_entries: dict[str, set[int]] = {}
    pred_entries: dict[int, set[int]] = {}
    judged_dep_entries: dict[int, set[int]] = {}

    def invalidate_link(link: int) -> None:
        stack = [link]
        while stack:
            current = stack.pop()
            if not stands_valid.get(current):
                continue
            stands_valid[current] = False
            stack.extend(pred_entries.get(current, ()))

    def invalidate_claim(opening: int) -> None:
        for link in list(claim_dep_entries.get(opening, ())):
            invalidate_link(link)

    def deregister_link(link: int, family: str) -> None:
        old = stands_memo.get(link)
        if old is None:
            return
        _result, landings, skipped, successor, judged_dep = old
        for opening in landings:
            dep_entries.get(opening, set()).discard(link)
        for opening in skipped:
            claim_dep_entries.get(opening, set()).discard(link)
        if landings:
            claim_dep_entries.get(landings[-1], set()).discard(link)
        if skipped:
            family_skipped_entries.get(family, set()).discard(link)
            skipped_families.pop(link, None)
        if successor is not None:
            pred_entries.get(successor, set()).discard(link)
        if judged_dep is not None:
            judged_dep_entries.get(judged_dep, set()).discard(link)
        stands_valid[link] = False

    def register_link(
        link: int,
        family: str,
        entry: tuple[bool, tuple[int, ...], tuple[int, ...], int | None, int | None],
    ) -> None:
        deregister_link(link, family)
        stands_memo[link] = entry
        _result, landings, skipped, successor, judged_dep = entry
        for opening in landings:
            dep_entries.setdefault(opening, set()).add(link)
        for opening in skipped:
            claim_dep_entries.setdefault(opening, set()).add(link)
        if landings:
            claim_dep_entries.setdefault(landings[-1], set()).add(link)
        if skipped:
            skipped_families[link] = family
            family_skipped_entries.setdefault(family, set()).add(link)
        if successor is not None:
            pred_entries.setdefault(successor, set()).add(link)
        if judged_dep is not None:
            judged_dep_entries.setdefault(judged_dep, set()).add(link)
        stands_valid[link] = True

    def claimed_by_standing(opening: int, thief: int) -> bool:
        # Whether a frame standing on the stack
        # already claims opening as its own pair's
        # closer, read on the spot: the frames the
        # standing claims record names for the
        # opening (see standing_claims), one re-read
        # per claim group, a frame the cascade has
        # already swept or rescued reading no claim
        # here. Only a frame standing before the
        # thief can speak for the opening ahead of
        # the thief's own reading: a frame after the
        # thief is read after it, and in that reading
        # the thief closes what stands open when it
        # is reached. The deferred migrations land
        # first (see flush_claims): the record this
        # question reads is the record as it stands
        # now, never a rescue's unfinished business.
        flush_claims()
        claimants = standing_claims.get(opening)
        if not claimants:
            return False
        seen: set[int] = set()
        for f_index in claimants:
            if f_index >= thief:
                continue
            gid = group_of.get(f_index)
            key = gid if gid is not None else -f_index - 1
            if key in seen:
                continue
            seen.add(key)
            pos = marks[f_index][0]
            if pos in claimed or pos in rescued_frames:
                continue
            if claim_of(f_index, marks[f_index][1]) == opening:
                return True
        return False

    def stands_entry_valid(
        entry: tuple[bool, tuple[int, ...], tuple[int, ...], int | None, int | None],
        family: str,
        thief: int,
    ) -> bool:
        # Whether a recorded standing answer may
        # still be read for its thief: the entry
        # stands until an event that moves its
        # ground decertifies it (see the record
        # above), so the reading is the flag, never
        # a re-walk of the chain.
        return stands_valid.get(thief, False)

    def take_stands_in_every_reading(thief: int) -> bool:
        # Whether the thief's take stands in every
        # reading, judged by the thief's own way to the
        # opening it took: the thief opened backwards
        # over that opening because the opening it would
        # have closed — the nearest opening of its
        # family standing before it — was not standing
        # for it in this reading. When that opening was
        # taken as a judged pair's closer and no rescue
        # has claimed it since, the take depended on
        # the judged pair: read with that pair
        # neutralized, the opening stands again, the
        # thief is read as its closer, the pair the
        # thief opened here dissolves, and the opening
        # it took is read on its own terms (the ‘autre
        # a judged elision's pair consumed, leaving the
        # !’ after it to open backwards over ‘users,
        # where the re-reading reads ‘autre standing and
        # !’ as its closer). A judged pair that took
        # any other opening cleared nothing for this
        # thief, and an opening a rescue has since
        # claimed has a closer of its own in the cascade
        # that signs the re-reading — the thief's way
        # no longer runs through the judged pair at all
        # (that same ‘autre, claimed by the autre’
        # standing after it before the !’ is ever asked
        # about, in the walk that very claim is
        # registered in or in the standing frames'
        # cascade at the scan's end). Standing is the
        # viability search's word, not the raw nearest
        # opening's: an opening a genuine pair consumed
        # and an opening a rescued closer has taken do
        # not stand, and the question passes over them
        # to the nearest opening that does — a genuine
        # pair (‘x’) standing between a judged-stolen
        # opening and the thief no more masks the
        # stolen one than the rescued ‘autre above
        # acquits a thief whose way runs past it to a
        # judged-stolen opening still standing behind
        # it, for in the re-reading the thief closes
        # the first opening it finds unclosed, and the
        # consumed and the taken are closed there
        # already, by their own closers.
        # The way is followed whole, not one hop: when
        # the standing opening was itself taken by a
        # thief no derivation judges, that thief's take
        # is the next link of the same way — read with
        # the judged pair at the chain's root
        # neutralized, each unjudged thief in turn
        # closes the opening the link before it freed,
        # and the whole chain dissolves together (the
        # ?’ that took ‘mid only because a judged l’
        # had taken ‘autre, and the !’ after it that
        # took ‘users only because ?’ had taken ‘mid:
        # with l’ neutralized ?’ closes ‘autre, !’
        # closes ‘mid, and ‘users stands open). A chain
        # that reaches no judged pair — an opening no
        # pair took, or a taker a derivation judged
        # whose pair is no neutralization's — stands at
        # every link. The openings along a chain fall
        # strictly in the text, so the walk terminates;
        # the answer is recorded for every thief on the
        # chain (see the record above).
        # One landing is no landing at all: an opening
        # a frame standing on the stack already claims
        # as its own pair's closer (see
        # claimed_by_standing) is not standing for the
        # thief, however the judged pairs read it — in
        # the re-reading the caller's cascade signs,
        # that frame is read before the thief and
        # closes the opening itself, so the thief's
        # way runs past it to the next opening that
        # stands, exactly as it runs past a consumed
        # or a rescued one. The frame may stand where
        # no walk of this derivation has reached —
        # below a container's barrier, its pair
        # unjudged — and the question reads its claim
        # on the spot all the same: a claim is a fact
        # of the stack that stands, not of the walks
        # that have passed. And because a claim can
        # die — its frame popped, its opening taken by
        # a rescue — after an answer is recorded, no
        # recorded answer is read off a moved ground
        # without the landings being re-read (see the
        # record above): the record never caches a
        # verdict whose base has already changed
        # under it.
        family = pairedopeners.get(marks[thief][1])
        if family is None:
            return True
        entry = stands_memo.get(thief)
        if entry is not None and stands_entry_valid(entry, family, thief):
            return entry[0]
        chain: list[int] = []
        chain_set: set[int] = set()
        seg_landings: list[int] = []
        seg_skipped: list[int] = []
        landings: list[int] = []
        skipped: list[int] = []
        judged_dep_of: dict[int, int] = {}
        end_successor: int | None = None
        current = thief
        while True:
            if current != thief:
                sub = stands_memo.get(current)
                if sub is not None and stands_entry_valid(sub, family, current):
                    result = sub[0]
                    end_successor = current
                    break
            chain.append(current)
            chain_set.add(current)
            seg_landings.append(len(landings))
            seg_skipped.append(len(skipped))
            openings = openings_by_char.get(family)
            if not openings:
                result = True
                break
            slot = find_viable(family, bisect_left(openings, current) - 1)
            before = None
            while slot >= 0:
                candidate_opening = openings[slot]
                landings.append(candidate_opening)
                # The standing question is this link's own:
                # the frames that can claim the candidate
                # before the link lands are the ones standing
                # between the candidate and the link, not the
                # ones standing before the chain's head — a
                # frame past the link claims nothing for it,
                # and the memo entry this segment records is
                # validated against the link's own index, so
                # the record and its validation read the same
                # span.
                if claimed_by_standing(candidate_opening, current):
                    skipped.append(candidate_opening)
                    slot = find_viable(family, slot - 1)
                    continue
                before = candidate_opening
                break
            if before is None:
                result = True
                break
            at = bisect_left(judged_closers, before)
            if at < len(judged_closers) and judged_closers[at] == before:
                result = False
                break
            judged_dep_of[current] = before
            prev = closer_to_opener.get(before)
            if prev is None or prev not in unjudged_openers or prev in chain_set:
                result = True
                break
            current = prev
        for position, link in enumerate(chain):
            start = seg_landings[position]
            end = (
                seg_landings[position + 1]
                if position + 1 < len(chain)
                else len(landings)
            )
            skip_start = seg_skipped[position]
            skip_end = (
                seg_skipped[position + 1] if position + 1 < len(chain) else len(skipped)
            )
            successor = (
                chain[position + 1] if position + 1 < len(chain) else end_successor
            )
            register_link(
                link,
                family,
                (
                    result,
                    tuple(landings[start:end]),
                    tuple(skipped[skip_start:skip_end]),
                    successor,
                    judged_dep_of.get(link),
                ),
            )
        return result

    # The text's prefix counts, built once, on the first
    # spent-closer question that needs them: the
    # non-whitespace, word, word-run and
    # sentence-punctuation counts at every position —
    # the counts the decision's claimed question reads
    # its shape off (see claimed_by_witness), read here
    # off this reading's own text, so the shape is
    # asked in one vocabulary on both sides of the
    # derivation.
    spent_prefixes: tuple[list[int], list[int], list[int], list[int]] | None = None

    def text_prefixes() -> tuple[list[int], list[int], list[int], list[int]]:
        nonlocal spent_prefixes
        if spent_prefixes is None:
            nonws_prefix = [0]
            word_prefix = [0]
            wordrun_prefix = [0]
            endmark_prefix = [0]
            previous_word = False
            for char in text:
                is_word = char.isalnum() or char == "_"
                nonws_prefix.append(nonws_prefix[-1] + (not char.isspace()))
                word_prefix.append(word_prefix[-1] + is_word)
                wordrun_prefix.append(
                    wordrun_prefix[-1] + (is_word and not previous_word)
                )
                endmark_prefix.append(endmark_prefix[-1] + (char in sentence_endmarks))
                previous_word = is_word
            spent_prefixes = (
                nonws_prefix,
                word_prefix,
                wordrun_prefix,
                endmark_prefix,
            )
        return spent_prefixes

    def claimed_shape_holds(
        spent: int, between: list[tuple[int, int]], thief: int
    ) -> bool:
        # Whether the decision's claimed question reads
        # the pair the spent closer closed as closed
        # early there, with the thief as its own closer
        # — the shape claimed_by_witness reads off the
        # active reading, read here off this reading's
        # pairs and the text itself: exactly one pair
        # stands between the spent closer and the thief,
        # that pair is a quotation the text opens and
        # follows the spent closer directly, and nothing
        # but a word trails it before the thief; the
        # thief is no elision of the quotation after it,
        # and it does not stand in opening position,
        # after a bracket, a slash or an opening mark.
        if len(between) != 1:
            return False
        nested_open, nested_close = between[0]
        if marks[nested_open][1] == marks[spent][1] or marks[nested_open][1] == "’":
            # The pair between is no quotation the text
            # opens: a pair a closing mark of the pair's
            # own family opened — or a ’, the mark the
            # decision's claimed question reads every
            # pair against — is a shadow's pair, and no
            # nesting inside the early-closed pair at
            # all. A pair another family opened
            # backwards, or a quotation the text opens
            # in any family, is nesting the claimed
            # question reads as nesting: claimed_by_witness
            # declines only the same-family backwards
            # pair, and "...", »…« and ”…“ nested inside
            # the early-closed pair are judged the same
            # on both sides of the derivation.
            return False
        nonws_prefix, word_prefix, wordrun_prefix, _endmark_prefix = text_prefixes()
        spent_pos = marks[spent][0]
        thief_pos = marks[thief][0]
        if nonws_prefix[marks[nested_open][0]] != nonws_prefix[spent_pos + 1]:
            return False
        nested_close_pos = marks[nested_close][0]
        if (
            nonws_prefix[thief_pos] - nonws_prefix[nested_close_pos + 1]
            != word_prefix[thief_pos] - word_prefix[nested_close_pos + 1]
            or wordrun_prefix[thief_pos] - wordrun_prefix[nested_close_pos + 1] > 1
        ):
            return False
        if (
            candidates is not None
            and thief_pos in candidates
            and thief_pos + 1 < len(text)
            and text[thief_pos + 1] in openingmarks + '"'
        ):
            return False
        before = text[thief_pos - 1] if thief_pos else ""
        return before not in "([{/" and before not in openingmarks

    spent_takes: dict[int, bool] = {}

    def thief_is_spent_closer(thief: int) -> bool:
        # Whether the thief is the spent closer of a
        # pair this reading closed early, in the one
        # shape the decision cannot repair itself: the
        # mark of the thief's own kind just before it is
        # the closer of a pair that opened forwards in
        # the thief's family, a completed pair stands
        # between that closer and the thief, and the
        # claimed shape does not hold for them — so the
        # decision keeps the spent closer, and the frame
        # the thief's take concerns is judged by that
        # pair's own terms there (see orphaned_closer
        # and claimed_by_witness), not acquitted here.
        # Where the claimed shape holds, the decision
        # reads the pair as closed early and removes
        # the spent closer itself, and the acquittal
        # stands as it stands for any unjudged thief.
        # Where no pair stands between the closer and
        # the thief, the thief is no pair's closer at
        # all: it is a stray of the text's own geometry,
        # a closing mark the other side of the
        # comparison answers with a stray of its own,
        # and its take is an unjudged thief's like any
        # other (the ’ that renders a », standing after
        # a pair that closed at its own closer). And a
        # second stray after the same pair spent
        # nothing: the mark of its kind just before it
        # is the first stray, which is no pair's closer
        # in this reading. The classification has a
        # scope, and it is the early-closed pair's own
        # geometry: the closer before the thief must be
        # a candidate — a closer no derivation could
        # remove spent nothing the decision reads — and
        # the pair between must be the one pair of the
        # claimed shape, following that closer
        # directly, as the claimed question itself
        # requires of the pair it reads between a
        # closer and its own: an early-closed pair's
        # remaining content is that one pair, beginning
        # at its early closer, where a closer that
        # closed its own pair in full, with prose and
        # further pairs after it anywhere in the text,
        # is a sequence the text moved on from, and a
        # stray after it is a stray of the text's own
        # geometry again (the
        # ’ after ‘a’ et «file» et, whose ‘a’ closed at
        # its own closer a sentence before the stray
        # that renders a »). And the trailing between
        # the pair between and the thief must carry a
        # word of the text, and no sentence punctuation
        # may stand between the pair's running text and
        # the thief — the early-closed pair's own
        # running text reaching toward its closer, the
        # ground the count cancellation of the pinned
        # dual-span case is judged on: a trailing the
        # pair's sentence ends inside, with the thief
        # standing after the sentence mark as its own
        # token, as after «file» ici! , leaves the
        # thief a stray of the text's own geometry
        # again, no pair's closer at all — the ’ after
        # ‘a’ «file»!, where
        # the pair the mark before the thief closed
        # stands complete at its own closer, the pair
        # between is the next quotation over, and the
        # stray renders a stray of the other side, as
        # the mark after «file» ici la carries the
        # pair's words and is its closer in the count's
        # terms. A comma ends no sentence — the pair's
        # text runs on through it, as after «file»
        # ici, — and the mark after it is its closer in
        # the count's terms all the same; and a
        # sentence mark the thief hugs, with no
        # whitespace between it and the thief, as
        # after «file» ici!’, is the closing cluster of
        # the pair's own sentence, which the thief
        # closes hugging its mark, no sentence end
        # standing between the pair's text and its
        # closer either. The pairs between are
        # counted as the claimed question counts them:
        # at the top level, a pair nested inside the
        # pair between being that pair's content, not
        # another pair standing between — the two
        # questions once counted a nested quotation
        # («file “x”») in two vocabularies, this one
        # reading the one pair that stands between and
        # the decision counting both openings inside
        # it, and they acquitted and kept against each
        # other on the same text. The answer is final
        # once the thief's pair has completed — every
        # pair standing wholly between the two marks
        # completed before it did — and is recorded per
        # thief, so a dense text asks it once per thief,
        # never once per frame that thief concerns.
        if thief in spent_takes:
            return spent_takes[thief]
        char = marks[thief][1]
        family = pairedopeners.get(char)
        result = False
        if family is not None:
            peers = indices_by_char[char]
            slot = bisect_left(peers, thief) - 1
            if slot >= 0:
                spent = peers[slot]
                opener = closer_to_opener.get(spent)
                if (
                    opener is not None
                    and marks[opener][1] == family
                    and (candidates is None or marks[spent][0] in candidates)
                ):
                    between: list[tuple[int, int]] = []
                    mark = spent + 1
                    while mark < thief:
                        close = opener_to_closer.get(mark)
                        if close is not None and close < thief:
                            between.append((mark, close))
                            mark = close + 1
                        else:
                            mark += 1
                    if len(between) == 1:
                        nonws_prefix, word_prefix, _, endmark_prefix = text_prefixes()
                        adjacent = (
                            nonws_prefix[marks[between[0][0]][0]]
                            == nonws_prefix[marks[spent][0] + 1]
                        )
                        trailing_words = (
                            word_prefix[marks[thief][0]]
                            - word_prefix[marks[between[0][1]][0] + 1]
                        )
                        trailing_endmarks = (
                            endmark_prefix[marks[thief][0]]
                            - endmark_prefix[marks[between[0][1]][0] + 1]
                        )
                        # The run of sentence marks the
                        # thief hugs — the maximal run of
                        # them ending immediately before
                        # it, back to the pair's own closer
                        # at the furthest — is the closing
                        # cluster of the pair's own
                        # sentence: ici!’ and ici!?’ alike
                        # carry their sentence end inside
                        # the pair, one mark or a cluster,
                        # and no sentence end stands
                        # between the pair's text and its
                        # closer. A sentence mark standing
                        # apart from the thief (ici! ’) is
                        # another sentence's end, and the
                        # thief after it is a stray: the
                        # trailing marks then outnumber
                        # the hugged run, which is none.
                        hugged_run = 0
                        cursor = marks[thief][0] - 1
                        while (
                            cursor > marks[between[0][1]][0]
                            and text[cursor] in sentence_endmarks
                        ):
                            hugged_run += 1
                            cursor -= 1
                        if (
                            adjacent
                            and trailing_words
                            and trailing_endmarks == hugged_run
                            and not claimed_shape_holds(spent, between, thief)
                        ):
                            result = True
        spent_takes[thief] = result
        return result

    def acquittal_recorded(opening: int, thief: int | None) -> bool:
        # Whether a mark the derivation acquits
        # against the thief that took opening is
        # recorded for the caller's re-reading (see
        # _witness_reading): the one acquittal, asked
        # in the three places the derivation reaches
        # it — a frame a walk rescues, a head at its
        # judgment, a candidate frame standing when
        # the scan ends — under the one set of derived
        # conditions everywhere. The thief is one no
        # neutralization reaches: a pair no derivation
        # judges, or a standing head, whose run the
        # caller drops whole — a judged thief that is
        # no standing head is read by the cascade
        # that judged it, and no record is made for
        # it here. The thief's take stands in every
        # reading (see take_stands_in_every_reading);
        # the thief is no spent closer of an
        # early-closed pair the decision cannot
        # repair (see thief_is_spent_closer); and the
        # container the opening stands in, if any, is
        # still open — a take inside a container that
        # has closed was spoken for by that
        # container's own cascade, and no mark
        # outside it is acquitted by it, at a head's
        # record as at its judgment, where the
        # question has always been asked.
        if thief is None:
            return False
        if thief not in unjudged_openers and thief not in standing:
            return False
        if not take_stands_in_every_reading(thief):
            return False
        if thief_is_spent_closer(thief):
            return False
        return container_still_open(opening)

    def container_still_open(opening: int) -> bool:
        # Whether the container the opening stands
        # in, if any, is still open at this point of
        # the scan: a take inside a container that
        # has closed was spoken for by that
        # container's own cascade, and no mark
        # outside it is acquitted by it. The leg is a
        # property of the opening's container, not of
        # the thief that took the opening, and every
        # place that acquits over a take asks it — the
        # acquittal above and the head's judgment in
        # derive_run alike, for a judged thief as for
        # a standing one.
        container = container_of.get(opening)
        return container is None or container in open_forward_set

    def push_frame(awaited: str, own: str) -> None:
        if candidates is not None:
            pos = marks[index][0]
            plain = False
            answer = None
            if own in closingmarks:
                answer = claim_of(index, own)
                if pos in candidates:
                    plain = answer is None
            if own in closingmarks:
                # The frame's claim group (see the index
                # above): it joins the group of the frame
                # just below it when that frame shares the
                # rescue answer, and founds its own group
                # otherwise. The group is keyed by the
                # answer itself — the opening claim_of
                # returns for the frame as it is pushed —
                # not by the question's raw inputs: two
                # frames can stand after different openings
                # and different counts of their family's
                # openings and still be answered by the one
                # standing opening, when every opening
                # between those inputs and that answer is
                # already spent — the x’ after a « ‘ ’ »
                # apiece, whose inner ‘ closed genuinely
                # before each of them was pushed, are all
                # answered by the one stolen opening below
                # them, where keying the group on the raw
                # inputs shattered them into singletons and
                # every head above them re-walked them all.
                # Frames sharing the answer as pushed share
                # it at every moment (see the index above),
                # so the key never needs invalidating: what
                # a later walk asks is re-read on the spot
                # regardless, and it reads the same for
                # every frame of the group. The group is
                # named by its first frame, whose stack
                # slot is recorded as the frame is pushed:
                # a frame's slot never moves while it
                # stands.
                key = (own, answer, pos in candidates)
                gid = None
                if frames:
                    below_gid = group_of.get(frames[-1][0])
                    if below_gid is not None and groups[below_gid]["key"] == key:
                        gid = below_gid
                if gid is None:
                    gid = index
                    groups[gid] = {
                        "key": key,
                        "bottom_slot": len(frames),
                        "live_bottom": len(frames),
                        "recorded": False,
                        "top_recorded": None,
                        "claimed_inside": 0,
                        "size": 1,
                    }
                else:
                    groups[gid]["size"] += 1
                group_of[index] = gid
            if own in closingmarks:
                # The frame's claim enters the standing
                # claims record under the answer it was
                # pushed with (see standing_claims).
                frame_answer[index] = answer
                if answer is not None:
                    standing_claims.setdefault(answer, set()).add(index)
                    claimant_positions.add(marks[index][0])
                    invalidate_claim(answer)
            static_plain[index] = plain
            if pos not in candidates or not plain or pos in claimed:
                skip_to[index] = len(frames)
            elif not frames:
                skip_to[index] = None
            else:
                below_index, below_awaited, below_own = frames[-1]
                below_pos = marks[below_index][0]
                if (
                    (below_own, below_awaited) != (own, awaited)
                    or below_pos not in candidates
                    or not static_plain.get(below_index)
                    or below_pos in claimed
                ):
                    skip_to[index] = len(frames) - 1
                else:
                    skip_to[index] = skip_to[below_index]
        frames.append((index, awaited, own))
        frames_by_awaited.setdefault(awaited, []).append(len(frames) - 1)
        live_stack.append(len(frames) - 1)
        if own not in openingmarks and own not in "»”":
            blocker_stack.append(len(frames) - 1)
        if own in openingmarks:
            open_frame_stack.append(len(frames) - 1)
        if own != "’":
            nonsingle_stack.append(len(frames) - 1)
        quote_prefix.append(
            (quote_prefix[-1] if quote_prefix else 0) + (1 if own == '"' else 0)
        )
        if own == "’":
            trailing_apos.append((trailing_apos[-1] if trailing_apos else 0) + 1)
        else:
            trailing_apos.append(0)
        if own in openingmarks:
            open_forward.append(index)
            open_forward_set.add(index)
            places, forwards, forwards_min, _b, _b_min, f_mate, b_mate = balance_of(own)
            slot = bisect_left(places, marks[index][0])
            before = forwards[slot - 1] if slot else 0
            if f_mate[slot] < 0 <= b_mate[slot]:
                # The opener's own mark stands discounted
                # in the forwards ledger, as the opening
                # half of a backwards pair the discount
                # dissolved: it is judged against the level
                # its own mark rose from, as frame_dead
                # reads the same frame there.
                before -= 1
            live = forwards_min[slot + 1] <= before
            open_forward_live.append(
                index
                if live
                else (open_forward_live[-1] if open_forward_live else None)
            )

    def live_scope_below(bottom_index: int) -> bool:
        # Whether a live forwards opener still stands below
        # the frame at bottom_index: an opener the text
        # completes, whose pair encloses what stands over
        # it. A stray opener with no closer in the text
        # encloses nothing — the segment over it stands on
        # the top level, a sibling of the head, not content
        # of a container that was never written.
        scope_at = bisect_left(open_forward, bottom_index)
        return scope_at > 0 and open_forward_live[scope_at - 1] is not None

    def retire(index: int, awaited: str) -> None:
        leftovers.add((index, _pairingroles((awaited,))[0]))

    def derive_run(open_index: int, own: str, char: str) -> None:
        # The run a standing head shadows, derived from this
        # one reading: the candidate frames of the same shape
        # standing directly below the head on the stack would
        # open the same shadow pair against the same closing
        # mark, each in turn. The stack is walked by index,
        # never copied: the frames below the top are read
        # where they stand. The walk is collected before it
        # is committed, because the head itself may turn out
        # to be no shadow (below), and then nothing in its
        # walk was ever claimed. The walk follows the index
        # recorded as the frames were pushed: a static-plain
        # frame can take no opening for itself, so the walk
        # jumps over the whole block of them at once and
        # collects it as one segment of stack slots, read out
        # into positions only if the run commits — a walk the
        # head's rescue discards costs the jumps, not a visit
        # to every frame it passed.
        assert runs is not None
        assert candidates is not None
        nonlocal claims_epoch
        run_claimed = {marks[open_index][0]}
        parts: list[tuple[int, int]] = []
        # The parts the walk took as claimless segments —
        # a plain jump, a group whose re-read answer was
        # dead, a dissolved block's claimless frames:
        # their frames take nothing and close nothing, a
        # fact the trimming below reads when a taker
        # stands above one of them (see there).
        plain_parts: set[tuple[int, int]] = set()
        examined: list[int] = []
        jumped: list[int] = []
        jumped_groups: list[int] = []
        jumped_blocks: list[int] = []
        jumped_singletons: list[tuple[int, int]] = []
        claims: dict[int, int | None] = {}
        # The taking of the frame the walk stops at, when
        # that frame is itself a real closer (see the walk).
        barrier_claim: tuple[int, int] | None = None
        # Whether the walk has descended past a rescued
        # frame whose claim died (see the walk): below such
        # a frame, this walk is the only judgment the
        # frames there will ever get.
        descended = False
        # The frames this walk has descended past in one
        # run, waiting for the frame the run lands on:
        # when the walk stops descending, every frame of
        # the run is linked to that landing (see
        # dead_skip), by this walk as by a discarded one —
        # a descent is a registration, not a part. Each
        # frame is recorded with the descent's fold count
        # at its entry: a plain fold that comes after the
        # frame entered crosses it, and the link the
        # flush records for the frame carries that
        # crossing and its floor (see
        # dead_skip_plain_bottom); a fold that
        # came before its entry stands below it and is no
        # part of its link.
        descent_run: list[tuple[int, int]] = []
        # The stack slot of the first frame the current
        # descent has crossed, and whether the descent
        # has folded a plain block into itself (see
        # fold_plain): a descent that crosses plain
        # frames collects them as one composite part
        # spanning the crossed interval down to the
        # lowest plain frame it crossed, appended when
        # the descent is flushed — never a part per
        # plain block per walk, which is the cost the
        # alternation of dead and plain frames below a
        # row of rescued heads otherwise charges every
        # head in turn. A descent that crosses no plain
        # frame collects nothing, as before.
        descent_top: int | None = None
        descent_plain = False
        # The plain folds the current descent has made —
        # its own folds of a landing's plain block, and
        # the crossings it took up from recorded links
        # (see follow_descent_link) — counted as they
        # happen, so the flush can tell, for each frame
        # of the run, whether a fold stands between the
        # frame and the landing its link is recorded at,
        # and the floor of each fold — the slot of the
        # lowest plain frame that fold crossed — kept
        # beside the count, so the flush can read the
        # floor of the folds that came after any frame's
        # entry off the suffix of the one list.
        descent_folds = 0
        descent_fold_bottoms: list[int] = []
        # The composite parts this walk has appended,
        # read at the commit: their frames are extended
        # into the run by their substance — the
        # claimless candidates among them — not by
        # their span, which also covers the dead
        # rescues and the marks no candidate claims,
        # and those are no part of any run.
        composite_parts: set[tuple[int, int]] = set()

        def flush_descent(target: int | None) -> None:
            nonlocal descent_top, descent_plain, descent_folds
            # The floor of the folds from any point of
            # the descent on: the folds stand in the
            # order they were made, so one suffix pass
            # gives every frame of the run the floor of
            # the folds that came after its entry — the
            # lowest plain frame its own link crosses.
            fold_floor = list(descent_fold_bottoms)
            for at in range(len(fold_floor) - 2, -1, -1):
                fold_floor[at] = min(fold_floor[at], fold_floor[at + 1])
            for d_index, entry_folds in descent_run:
                dead_skip[d_index] = target
                if descent_folds > entry_folds:
                    dead_skip_plain_bottom[d_index] = fold_floor[entry_folds]
                else:
                    dead_skip_plain_bottom.pop(d_index, None)
            descent_run.clear()
            if descent_plain and descent_top is not None:
                # The part spans the crossed interval
                # down to the descent's plain floor —
                # the lowest plain frame any fold of
                # this descent crossed — not down to
                # the landing: the frames below the
                # floor are the landing's own, dead
                # rescues and marks no candidate claims,
                # and a part spanning them charged the
                # whole stack below to every committing
                # walk that followed the compressed
                # links over it, unit by unit.
                part = (descent_top, fold_floor[0])
                parts.append(part)
                composite_parts.add(part)
                # A composite part is a plain part for
                # the trimming's question too: its
                # substance is claimless candidates, as
                # a plain segment's is, and the trimming
                # below a taker keeps a claimless part on
                # that substance, not on the manner of
                # its collecting — a part the walk
                # collected by crossing, dropped whole
                # for standing outside the plain parts,
                # took the plain frames it crossed down
                # with it and they leaked unswept.
                plain_parts.add(part)
            descent_top = None
            descent_plain = False
            descent_folds = 0
            descent_fold_bottoms.clear()

        def fold_plain() -> None:
            # Fold the plain block the descent has just
            # landed on into the descent itself: a
            # static-plain frame the walk meets after
            # following a descent link is collected by
            # the same jump the walk would have taken
            # over it (see the walk), but the segment is
            # not emitted here — it joins the descent's
            # composite part, appended whole when the
            # descent is flushed, and dropped whole when
            # the walk is discarded. A walk that lands on
            # a plain block, emits its part, and steps
            # onto the next dead frame below it pays a
            # part and a link-follow per pair of frames,
            # at every head above the stack: the descent
            # and the plain jump are one crossing, and
            # they are recorded as one — the flush at the
            # descent's landing links every dead frame it
            # crossed to that landing, so the next walk
            # follows one link over the whole alternation
            # and emits nothing at all.
            nonlocal f_slot, descent_plain, descent_folds
            if f_slot < 0:
                return
            l_index, l_awaited, l_own = frames[f_slot]
            l_pos = marks[l_index][0]
            if (
                l_own == own
                and l_awaited == char
                and l_pos in candidates
                and l_pos not in claimed
                and l_pos not in run_claimed
                and l_pos not in rescued_frames
                and static_plain.get(l_index)
            ):
                descent_plain = True
                descent_folds += 1
                target = skip_to[l_index]
                # The fold's floor: the lowest plain
                # frame of the block it folds — the
                # first frame above the frame the block's
                # skip lands on, or the stack's bottom.
                descent_fold_bottoms.append(target + 1 if target is not None else 0)
                f_slot = target if target is not None else -1

        def note_descent(f_index: int) -> None:
            # Record a frame the walk's descent crosses,
            # with the descent's fold count at its entry,
            # and open the descent's span at the first
            # frame crossed: the flush at the landing
            # reads the count back to tell whether the
            # frame's link crosses a plain fold (see
            # flush_descent).
            nonlocal descent_top
            descent_run.append((f_index, descent_folds))
            if descent_top is None:
                descent_top = f_slot

        def follow_descent_link(f_index: int) -> None:
            # Take up the crossing a recorded link stands
            # for: a link whose edge crossed plain frames
            # lends this descent that crossing — the walk
            # counts it as a fold of its own, so the
            # frames above the link are linked over the
            # plain frames too, and a committing walk
            # emits the composite part for plain frames it
            # never visits, which a link recorded without
            # the crossing left unswept below it. The
            # fold the descent takes up carries the
            # link's own floor: the plain frames the edge
            # crosses reach exactly as low as they
            # reached for the walk that recorded it, and
            # a clean link — one that crossed no plain
            # frame — lends nothing and extends no floor.
            nonlocal descent_plain, descent_folds
            link_floor = dead_skip_plain_bottom.get(f_index)
            if link_floor is not None:
                descent_plain = True
                descent_folds += 1
                descent_fold_bottoms.append(link_floor)

        f_slot = len(frames) - 2
        while f_slot >= 0:
            f_index, f_awaited, f_own = frames[f_slot]
            f_pos = marks[f_index][0]
            if not (
                f_own == own
                and f_awaited == char
                and f_pos in candidates
                and f_pos not in claimed
                and f_pos not in run_claimed
                and f_pos not in rescued_frames
            ):
                # A frame an earlier walk rescued has
                # already been judged by the cascade — its
                # taking is registered, and no later run
                # takes it — but a rescue no committed run
                # stands behind bounds the judgment of the
                # frames below it only while its claim
                # lives. When the claim has since died — the
                # opening it pointed at was taken by an
                # earlier claimant, and an answer never
                # revives (see the index above) — the frame
                # closes nothing and defends nothing: the
                # walk descends past it and judges the frames
                # below on their own claims, a claimant there
                # taking its opening and standing rescued
                # like any claimant, a claimless frame
                # collected as the plain segment it is in
                # substance (a real pair shelters a frame
                # with a pair or a claim of its own below it,
                # not a frame with neither — see the
                # trimming). A rescued frame whose claim
                # still lives is no such passage: it is read
                # as the barrier below, and the cascade stops
                # at it as before. What a discarded walk
                # leaves of a descent is what it leaves of
                # any walk: the registrations the descent's
                # claimants made — never its parts.
                if (
                    f_own == own
                    and f_awaited == char
                    and f_pos in candidates
                    and f_pos not in claimed
                    and f_pos not in run_claimed
                    and f_pos in rescued_frames
                    and f_pos in uncommitted_rescues
                    and claim_of(f_index, f_own) is None
                ):
                    descended = True
                    if f_index in dead_skip:
                        # A recorded descent over this
                        # frame: the walk resumes at the
                        # recorded landing, re-read where
                        # it stands — a landing that has
                        # since popped leaves the link
                        # stale, and the walk steps down
                        # as before. The separation the
                        # mark measures is untouched: the
                        # link skips the descent's steps,
                        # never its question, which this
                        # frame's own reading above has
                        # just answered again. The frame
                        # joins this walk's descent run
                        # before the jump, and the run is
                        # NOT flushed to it here: the
                        # flush at the walk's landing
                        # records the link of every frame
                        # of the run — this frame among
                        # them — at the landing the walk
                        # actually reaches, so a chain of
                        # links, each recorded at the
                        # next dead frame down, is
                        # compressed whole by the first
                        # walk that follows it, and no
                        # later walk hops the chain link
                        # by link.
                        link = dead_skip[f_index]
                        if link is None:
                            note_descent(f_index)
                            follow_descent_link(f_index)
                            f_slot = -1
                            continue
                        target_slot = bisect_left(frames, link, key=itemgetter(0))
                        if target_slot < len(frames) and frames[target_slot][0] == link:
                            note_descent(f_index)
                            follow_descent_link(f_index)
                            f_slot = target_slot
                            fold_plain()
                            continue
                    note_descent(f_index)
                    f_slot -= 1
                    continue
                # In the descent below such a frame, a
                # like-shaped frame that is no candidate —
                # a ’ after punctuation, which no derivation
                # of its own will ever judge — is passed
                # over, not collected: the descent exists
                # to judge the candidate frames below the
                # dead rescue, which no other walk reaches,
                # and a frame that is no candidate is no
                # part of that judgment. The filter deletes
                # the marks a derivation judges shadows;
                # a mark no derivation judges is the
                # comparison's to judge by the counts, as a
                # stray closer is judged everywhere else
                # here — collecting it as a plain part
                # deleted it on this walk's say-so alone,
                # and a faithful mark, one the other side
                # of the comparison also stands, went with
                # it. The walk descends past it to the
                # candidates below and takes nothing of it.
                # A frame there whose claim lives is read
                # as the barrier below, as any stop frame
                # is.
                if (
                    descended
                    and f_own == own
                    and f_awaited == char
                    and f_pos not in claimed
                    and f_pos not in run_claimed
                    and f_pos not in rescued_frames
                    and claim_of(f_index, f_own) is None
                ):
                    if f_pos in candidates:
                        flush_descent(f_index)
                        f_slot -= 1
                        continue
                    # A frame that is no candidate, met
                    # in the descent: its claim is dead,
                    # and an answer never revives, so the
                    # descent over it is recorded like a
                    # rescued frame's — it joins the
                    # descent run, its link is recorded
                    # at the landing, and a later walk
                    # that reaches it in a descent
                    # follows the link instead of
                    # stepping over every such frame one
                    # by one. The link is followed only
                    # here, under the descent: a walk
                    # that meets the frame standing on
                    # its own stops at it, as at any
                    # boundary. And the frame is
                    # collected nowhere — it enters no
                    # part and no plain part, here as
                    # before; the descent records its
                    # passing, never its taking, and the
                    # counts judge the mark as they did.
                    if f_index in dead_skip:
                        link = dead_skip[f_index]
                        if link is None:
                            note_descent(f_index)
                            follow_descent_link(f_index)
                            f_slot = -1
                            continue
                        target_slot = bisect_left(frames, link, key=itemgetter(0))
                        if target_slot < len(frames) and frames[target_slot][0] == link:
                            note_descent(f_index)
                            follow_descent_link(f_index)
                            f_slot = target_slot
                            fold_plain()
                            continue
                    note_descent(f_index)
                    f_slot -= 1
                    continue
                # The frame the walk stops at is no part of
                # the run, but it may still be a real closer
                # standing in the cascade's way: a closer
                # that is no candidate — so no derivation of
                # its own will ever judge it — or one of
                # another shape, whose own pair's opening an
                # earlier run took. Read with that run
                # neutralized, it closes its own pair ahead
                # of every frame the walk examined — it
                # stands below them all, the earliest in the
                # text — and its taking belongs to this
                # derivation as much as any examined frame's:
                # left unregistered, the opening would stand
                # viable for the head itself to be rescued
                # by, and the real closer would be read as a
                # shadow in its turn (the ’ of ‘autre!’,
                # which is no candidate, closing ‘autre’
                # ahead of the elision above it). A frame
                # already claimed is a shadow the cascade has
                # taken; it takes nothing here.
                if (
                    f_own in closingmarks
                    and f_pos not in claimed
                    and f_pos not in run_claimed
                ):
                    barrier_opening = claim_of(f_index, f_own)
                    if barrier_opening is not None:
                        barrier_claim = (f_slot, barrier_opening)
                flush_descent(f_index)
                break
            flush_descent(f_index)
            if static_plain.get(f_index):
                target = skip_to[f_index]
                bottom = target + 1 if target is not None else 0
                parts.append((f_slot, bottom))
                plain_parts.add((f_slot, bottom))
                f_slot = bottom - 1
                continue
            bkey = block_top.get(f_index)
            if bkey is not None and not blocks[bkey]["claimed_inside"]:
                # A block an earlier walk examined whole and
                # recorded: its frames share no answer, as a
                # group's do, but the walk needs only the
                # deepest claimant among them, so the question
                # is asked once, of the block's deepest frame,
                # re-read on the spot, and the block is jumped
                # — its frames collected as one segment, the
                # deepest frame standing among the claims. The
                # answer dead, the block is dissolved and read
                # from the bottom up to the first frame that
                # still claims (see the index above): the
                # claimless frames below it are recorded plain
                # where they stand, with their links patched
                # from the frames below them, and the claiming
                # frame founds the block anew over the frames
                # above it, which this walk does not read.
                bottom_slot = blocks[bkey]["bottom_slot"]
                while marks[frames[bottom_slot][0]][0] in rescued_frames:
                    # The block's deepest frame has taken
                    # an opening itself: it stands below
                    # the block as the barrier it is, and
                    # the block serves from the first frame
                    # above it that has taken none — the
                    # deepest claimant still standing. The
                    # advance is kept in the record and the
                    # taken frames leave the block, so the
                    # walks to come jump the block again
                    # instead of walking it frame by frame
                    # at every head, and each frame is
                    # passed once in the block's life, not
                    # once per walk. The advance always
                    # stops inside the block: its top frame
                    # has taken nothing, or the walk would
                    # have stopped at it above.
                    block_of.pop(frames[bottom_slot][0], None)
                    bottom_slot += 1
                blocks[bkey]["bottom_slot"] = bottom_slot
                block_claim = claim_of(frames[bottom_slot][0], f_own)
                if block_claim is not None:
                    parts.append((f_slot, bottom_slot))
                    jumped.append(bottom_slot)
                    claims[bottom_slot] = block_claim
                    jumped_blocks.append(bkey)
                    f_slot = bottom_slot - 1
                    continue
                claimless = [bottom_slot]
                new_bottom = None
                new_claim = None
                for slot in range(bottom_slot + 1, f_slot + 1):
                    s_index, _s_awaited, s_own = frames[slot]
                    s_claim = claim_of(s_index, s_own)
                    if s_claim is not None:
                        new_bottom = slot
                        new_claim = s_claim
                        break
                    claimless.append(slot)
                for slot in range(bottom_slot, f_slot + 1):
                    block_of.pop(frames[slot][0], None)
                del block_top[f_index]
                del blocks[bkey]
                for slot in claimless:
                    s_index, s_awaited, s_own = frames[slot]
                    static_plain[s_index] = True
                    if slot == 0:
                        skip_to[s_index] = None
                        continue
                    b_index, b_awaited, b_own = frames[slot - 1]
                    b_pos = marks[b_index][0]
                    if (
                        (b_own, b_awaited) != (s_own, s_awaited)
                        or b_pos not in candidates
                        or not static_plain.get(b_index)
                        or b_pos in claimed
                    ):
                        skip_to[s_index] = slot - 1
                    else:
                        skip_to[s_index] = skip_to[b_index]
                parts.append((claimless[-1], claimless[0]))
                plain_parts.add((claimless[-1], claimless[0]))
                if new_bottom is not None:
                    new_key = frames[new_bottom][0]
                    blocks[new_key] = {
                        "bottom_slot": new_bottom,
                        "top_slot": f_slot,
                        "top_index": f_index,
                        "claimed_inside": 0,
                    }
                    block_top[f_index] = new_key
                    for slot in range(new_bottom, f_slot + 1):
                        block_of[frames[slot][0]] = new_key
                    parts.append((f_slot, new_bottom))
                    jumped.append(new_bottom)
                    claims[new_bottom] = new_claim
                    jumped_blocks.append(new_key)
                f_slot = bottom_slot - 1
                continue
            gid = group_of.get(f_index)
            if (
                gid is not None
                and groups[gid]["recorded"]
                and groups[gid]["top_recorded"] == f_index
                and not groups[gid]["claimed_inside"]
            ):
                # A group an earlier walk examined whole and
                # recorded: its frames share the rescue
                # question's answer, so the walk asks it
                # once, of the group's first frame, and
                # jumps the group — the frames above the
                # first are collected as one segment, and the
                # first frame stands among the claims as the
                # group's claimant. The answer is re-read on
                # the spot, never trusted from the recording:
                # alive, the jump stands; spent — the group's
                # openings are taken — the group is plain
                # whole, is marked so with its links patched
                # from the frames below it, and is jumped as
                # any plain block is.
                bottom_slot = groups[gid]["live_bottom"]
                while (
                    bottom_slot <= f_slot
                    and marks[frames[bottom_slot][0]][0] in rescued_frames
                ):
                    # The group's deepest standing frame
                    # has taken an opening itself: it stands
                    # below the segment as the barrier the
                    # cascade stops at, and the frames above
                    # it are jumped with the first frame that
                    # has taken none as their claimant — its
                    # answer is theirs, re-read on the spot
                    # like any jump's. Every taken frame at
                    # the bottom is stepped over, not only
                    # the first: a frame that has taken an
                    # opening closes the pair it took, and
                    # asking its claim again would hand it
                    # a second opening to retire. The
                    # advance is kept in the record, so the
                    # frames it passes are passed once in
                    # the group's life, not once per jump. A
                    # group whose standing frames are all
                    # taken has nothing to jump: its top
                    # frame is examined below like any frame
                    # the walk stops at — it cannot be taken
                    # itself, or the walk would have stopped
                    # at it above.
                    bottom_slot += 1
                groups[gid]["live_bottom"] = bottom_slot
                if bottom_slot <= f_slot:
                    group_claim = claim_of(frames[bottom_slot][0], f_own)
                else:
                    group_claim = None
                if bottom_slot <= f_slot:
                    if group_claim is not None:
                        parts.append((f_slot, bottom_slot))
                        jumped.append(bottom_slot)
                        jumped_groups.append(bottom_slot)
                        claims[bottom_slot] = group_claim
                        if group_size_of(f_index) == 1:
                            jumped_singletons.append((bottom_slot, f_slot))
                        f_slot = bottom_slot - 1
                        continue
                    groups[gid]["recorded"] = False
                    for slot in range(bottom_slot, f_slot + 1):
                        g_index, g_awaited, g_own = frames[slot]
                        static_plain[g_index] = True
                        if slot > bottom_slot:
                            skip_to[g_index] = skip_to[frames[slot - 1][0]]
                            continue
                        if slot == 0:
                            skip_to[g_index] = None
                            continue
                        b_index, b_awaited, b_own = frames[slot - 1]
                        b_pos = marks[b_index][0]
                        if (
                            (b_own, b_awaited) != (g_own, g_awaited)
                            or b_pos not in candidates
                            or not static_plain.get(b_index)
                            or b_pos in claimed
                        ):
                            skip_to[g_index] = slot - 1
                        else:
                            skip_to[g_index] = skip_to[b_index]
                    target = skip_to[f_index]
                    bottom = target + 1 if target is not None else 0
                    parts.append((f_slot, bottom))
                    plain_parts.add((f_slot, bottom))
                    f_slot = bottom - 1
                    continue
            parts.append((f_slot, f_slot))
            examined.append(f_slot)
            run_claimed.add(f_pos)
            f_slot -= 1
        flush_descent(None)
        # The rescue claims of the examined frames are
        # decided together, in cascade order — the order of
        # the text, in which the cascade that re-reads after
        # each neutralization reaches the frames — not in
        # the stack order the walk collected them in: the
        # earliest frame claiming an opening is that
        # opening's real closer, and takes it. A frame
        # standing above it on the stack that claimed the
        # same opening claimed another pair's closer, not
        # its own: autre’ closes ‘autre’ once l’ is
        # neutralized, ahead of the users’ standing above
        # it, and the users’ is the head's shadow as the
        # cascade reads it in its turn — it is no closer,
        # and the run takes it. The taker is no part of the
        # run, and neither is any frame below it: its pair
        # stands between the head and any frame below, as
        # the cascade stops there. The claims are asked
        # purely, before any is registered, so one frame's
        # taking cannot change another's answer; and the
        # takings are registered before the head is judged,
        # so the head cannot take the same opening for its
        # own rescue and leave this closer to be neutralized
        # after all. The registration is per opening, not
        # per walk: a frame above the taker that is the
        # earliest claimant of another opening takes that
        # opening too, and stands rescued beside the taker —
        # registering only the taker's taking would leave
        # its opening for the head to take, and the closer
        # that claimed it first in the text would read
        # spent in every later walk and be swept as a
        # shadow by the next head above it.
        for slot in examined:
            claims[slot] = claim_of(frames[slot][0], frames[slot][2])
        # The groups this walk examined whole are recorded
        # for the walks to come: a group whose examined
        # frames reach its first frame, with no frame of it
        # left out between them, and whose shared answer —
        # one answer, as the group shares the question — is
        # alive. A group a committed run has claimed into is
        # not recorded: it is never jumped (see the walk).
        by_group: dict[int, list[int]] = {}
        for slot in examined:
            slot_gid = group_of.get(frames[slot][0])
            if slot_gid is not None:
                by_group.setdefault(slot_gid, []).append(slot)
        for slot_gid, slots in by_group.items():
            record = groups[slot_gid]
            if record["recorded"] or record["claimed_inside"]:
                continue
            low = min(slots)
            if low != record["bottom_slot"] or max(slots) - low + 1 != len(slots):
                continue
            answers = {claims[slot] for slot in slots}
            if len(answers) == 1:
                answer = answers.pop()
                if answer is not None:
                    record["recorded"] = True
                    record["top_recorded"] = frames[max(slots)][0]
        taker_slot: int | None = None
        rescued_slots: set[int] = set()
        # Every opening's earliest claimant takes it, as
        # the cascade decides the claims together (see the
        # walk above): the deepest claimant is the taker
        # the run stops at, and a claimant above it that
        # took another opening is a real closer too — no
        # part of the run either, for its pair stands where
        # it stands, and the head may not take for its own
        # rescue an opening a frame below it has already
        # taken in cascade order, leaving that closer to be
        # swept by a later head once its answer reads spent.
        # The frame the walk stopped at is one claimant
        # among them — the deepest, so the cascade reaches
        # it first — not a reason to leave the claims above
        # it unregistered: the run stops above that closer,
        # but a registration is not the run, and a claimant
        # above the barrier whose taking was never
        # registered leaves its opening viable for the head
        # itself to take, ahead of the closer that claimed
        # it first in the text (fin’ above autre!’, whose
        # ‘fin the head l’ then took, and l’ was rescued
        # instead of neutralized).
        claimants = examined + jumped
        if barrier_claim is not None:
            barrier_slot, barrier_opening = barrier_claim
            claims[barrier_slot] = barrier_opening
            claimants.append(barrier_slot)
        taken_openings: set[int] = set()
        for slot in sorted(claimants, key=lambda s: frames[s][0]):
            opening = claims[slot]
            if opening is not None and opening not in taken_openings:
                taken_openings.add(opening)
                take_rescue(opening)
                note_rescued(frames[slot][0])
                rescued_slots.add(slot)
                if taker_slot is None:
                    taker_slot = slot
        if rescued_heads is not None:
            # The record of the marks acquitted against
            # a thief no derivation judges is not the
            # head's alone (see the head's judgment
            # below): a frame this walk rescued — a
            # claimant, a taker, the closer it stopped
            # at — whose taken opening that same kind of
            # thief stole is the same judgment in a lower
            # place. Its pair stands in every reading
            # too, and left out of the record the frame
            # is barred nowhere: in the re-reading it
            # pairs backwards over the next quotation's
            # opening, orphans that quotation's own
            # closer, and the decision sweeps them both
            # (the a’ of ‘a’, rescued in l’'s walk
            # against the unjudged !’, pairing backwards
            # over ‘ok in the re-reading and taking ok’
            # with it). The container question is the
            # head's own: a take inside a container that
            # has closed is no acquittal, here as there.
            # And the take must stand in every reading
            # (see take_stands_in_every_reading): a
            # theft a judged pair cleared the way for —
            # the ‘users an unjudged !’ took only
            # because a judged elision's pair had
            # consumed the ‘autre that awaited it —
            # acquits no one here, for the re-reading
            # reads that opening standing and its
            # marks on their own terms.
            for slot in rescued_slots:
                opening = claims[slot]
                if opening is None:
                    continue
                if acquittal_recorded(opening, closer_to_opener.get(opening)):
                    rescued_heads.add(marks[frames[slot][0]][0])
        if taker_slot is not None:
            # A part the taker stands at the bottom of — a
            # jumped group whose first frame the taker is —
            # is trimmed to the frames above the taker, not
            # dropped whole: those frames are the head's
            # shadows like any frame above the taker, and
            # only the taker itself and the frames below it
            # stand outside the run. A part that lies below
            # the taker is dropped whole, as before, and a
            # part above it is kept whole. A claimless part
            # below the taker is kept whole too, though:
            # its frames take nothing and close nothing,
            # so no pair of their own stands between the
            # head and them — the taker's pair is the
            # taker's, and it shelters a frame with a pair
            # or a claim of its own below it, not a frame
            # that has neither. (The s2’ of the shape with
            # one steal fewer: the cascade of answers had
            # already given its last opening to a deeper
            # claimant a walk earlier, so at the last
            # head's walk it stood claimless under the
            # taker s3’, and dropping its segment left it
            # standing as a possessive the counts fail.)
            # A jumped group of two or more whose claimant
            # lost to the barrier is trimmed at the
            # claimant, as a part is trimmed at the taker
            # it stands on: the segment was collected on
            # the claimant's credit — it stands among the
            # claims for the whole group — and the barrier
            # is not one of the walk's claimants: the walk
            # stopped at it because it could not examine
            # it, and its taking is registered against the
            # head, so the head cannot take the opening —
            # not against the claimants the walk placed in
            # the claims above it.
            # The frames above the claimant are the head's
            # shadows like any frame above the taker, and
            # the claimant itself — the segment's floor,
            # the frame the group's one question was asked
            # of — stands outside the run. A singleton
            # claimant has no frame above it in its
            # segment: there is nothing to trim, and it is
            # swept as any defeated claimant is. (The
            # group of the shape whose steal before s1’
            # dropped: s0’ and s1’ share one answer, the
            # jumped claimant s0’ lost to the !’ the walk
            # stopped at, and sweeping the segment whole
            # took one mark too many; a third frame
            # sharing the answer changes nothing — the
            # floor is the claimant, however many stand
            # above it.)
            # The rule is the group's, not the jump's: a
            # group the committing walk is the first to
            # visit is examined frame by frame, its
            # claimant collected as a part of its own, and
            # the same question decides it — the claimant
            # stands, its part leaves the run, and the
            # frames above it are swept by their own parts
            # as any frames above the taker are. Firing
            # only for a group an earlier walk happened to
            # record made one and the same group stand or
            # fall by the history of visits, not by its
            # answer: the size that decides it is the
            # group's standing size at this walk (see
            # group_size_of), and the manner of the visit
            # — jumped or examined — is no part of it.
            jumped_group_set = set(jumped_groups)
            examined_set = set(examined)
            kept_parts: list[tuple[int, int]] = []
            for top, bottom in parts:
                bottom_gid = group_of.get(frames[bottom][0])
                group_defeated = (
                    bottom_gid is not None
                    and groups[bottom_gid]["live_bottom"] == bottom
                    and groups[bottom_gid]["size"] > 1
                    and barrier_claim is not None
                    and taker_slot == barrier_claim[0]
                    and claims.get(bottom) == barrier_claim[1]
                    and bottom not in rescued_slots
                )
                if group_defeated and top > bottom and bottom in jumped_group_set:
                    kept_parts.append((top, bottom + 1))
                elif group_defeated and top == bottom and bottom in examined_set:
                    continue
                elif top > taker_slot:
                    kept_parts.append((top, max(bottom, taker_slot + 1)))
                elif (top, bottom) in plain_parts:
                    kept_parts.append((top, bottom))
            parts = kept_parts
            # A part whose claimant was itself rescued — a
            # jumped group or block whose first frame took
            # an opening above the taker, or an examined
            # frame that took one — is no part of the run:
            # that frame is a real closer, and the frames
            # standing with it in its segment share its
            # answer, as a group's frames do. A plain
            # segment's frames claim nothing and are never
            # rescued, so no plain part is dropped here.
            parts = [
                (top, bottom) for top, bottom in parts if bottom not in rescued_slots
            ]
        # The blocks this walk read are recorded for the
        # walks to come. The recording runs after the
        # claimants loop above, not before it: a block must
        # never span a frame that loop rescued, for a
        # rescued frame is a real closer standing as a
        # barrier, and a later walk jumping the block whole
        # would sweep it — and every frame below it — into
        # a run. Recorded after the loop, the scan reads
        # this walk's rescues off rescued_frames itself and
        # treats a rescued frame as a boundary, as it
        # treats a frame of a group of two or more. No
        # later rescue can land inside a standing block
        # either: a walk reaches a block's frames only at
        # its top, the bottom frames it jumps leave the
        # block as the jump advances past them when they
        # are rescued, and the top frame, once rescued,
        # stops every walk before the jump. The recording
        # runs over the slots
        # the walk examined, the ranges it took by block
        # jumps, and the ranges of singleton groups it
        # jumped — never over a range a group of two or
        # more served: the group index already carries
        # those frames, and re-recording over them would
        # charge the range's length to every walk that
        # jumps it. Over each maximal run of recorded-over
        # slots, a block is any maximal run whose deepest
        # slot is a frame this walk read a live claim for,
        # and which no frame of a block this walk did not
        # jump interrupts: such a block standing in the run
        # is a barrier the recording stops at, as a walk
        # does. A block never covers a frame of a claim
        # group of two or more (see the index above). The
        # block is named by its deepest frame, and a block
        # this walk jumped that the run covers whole is
        # absorbed into it: the deepest claimant does not
        # move, and the frames above it are a head's
        # shadows whatever they claim, so only the deepest
        # frame's answer is ever re-read at the jump. A
        # range a jumped block covers whole is not re-read
        # slot by slot: the block over it already stands
        # under the name the recording would give it, its
        # frames are the block's own (no frame of a group
        # of two or more among them, and no other owner),
        # so the scan steps over the range in one move and
        # the recording extends that block in place over
        # the frames above it, writing only the frames it
        # newly covers. Re-reading the covered range at
        # every walk charged the whole cascade below to
        # every head above it — the walk itself jumps the
        # block with one question, and the recording must
        # cost no more than the walk does.
        if examined or jumped_blocks or jumped_singletons:
            jumped_keys = set(jumped_blocks)
            spans = [(slot, slot) for slot in examined]
            spans += [
                (blocks[key]["bottom_slot"], blocks[key]["top_slot"])
                for key in jumped_blocks
            ]
            spans += jumped_singletons
            spans.sort()
            recorded_runs: list[tuple[int, int]] = []
            for span_bottom, span_top in spans:
                if recorded_runs and span_bottom <= recorded_runs[-1][1] + 1:
                    run_bottom, run_top = recorded_runs[-1]
                    recorded_runs[-1] = (run_bottom, max(run_top, span_top))
                else:
                    recorded_runs.append((span_bottom, span_top))
            for descent_bottom, descent_top in recorded_runs:
                slot = descent_bottom
                while slot <= descent_top:
                    owner = block_of.get(frames[slot][0])
                    if (
                        claims.get(slot) is None
                        or group_size_of(frames[slot][0]) > 1
                        or (owner is not None and owner not in jumped_keys)
                        or marks[frames[slot][0]][0] in rescued_frames
                    ):
                        slot += 1
                        continue
                    end = slot
                    base_key = None
                    # The jumped blocks the scan steps
                    # over inside this segment, collected
                    # as it steps: they are exactly the
                    # blocks the segment absorbs. Reading
                    # them off the stepping itself — never
                    # off a scan of every block this walk
                    # jumped, per segment — is what keeps
                    # the recording at the walk's own cost:
                    # a segment per jumped block, each
                    # re-scanning the jumped set, charged
                    # the whole set to every segment and
                    # the cascade to the cube of the text.
                    stepped: list[int] = []
                    if (
                        owner is not None
                        and owner in jumped_keys
                        and blocks[owner]["bottom_slot"] == slot
                    ):
                        # The segment starts at the bottom
                        # of a block this walk jumped: the
                        # block over its range already
                        # stands, and the scan steps over
                        # the range whole, as the walk did.
                        base_key = owner
                        stepped.append(owner)
                        end = blocks[owner]["top_slot"]
                    while end + 1 <= descent_top:
                        next_owner = block_of.get(frames[end + 1][0])
                        if (
                            next_owner is not None
                            and next_owner in jumped_keys
                            and blocks[next_owner]["bottom_slot"] == end + 1
                        ):
                            stepped.append(next_owner)
                            end = blocks[next_owner]["top_slot"]
                            continue
                        if group_size_of(frames[end + 1][0]) > 1:
                            break
                        if next_owner is not None and next_owner not in jumped_keys:
                            break
                        if marks[frames[end + 1][0]][0] in rescued_frames:
                            break
                        end += 1
                    if end > slot:
                        absorbed = stepped
                        if base_key is not None and end == blocks[base_key]["top_slot"]:
                            # The block stands exactly as
                            # recorded; nothing is rewritten.
                            pass
                        elif base_key is not None:
                            # The block is extended in place
                            # over the frames above it: only
                            # the frames it newly covers are
                            # written, and the blocks it
                            # absorbs above its old top are
                            # deleted into it.
                            old_top = blocks[base_key]["top_slot"]
                            for key in absorbed:
                                if key == base_key:
                                    continue
                                del block_top[blocks[key]["top_index"]]
                                del blocks[key]
                            del block_top[blocks[base_key]["top_index"]]
                            blocks[base_key]["top_slot"] = end
                            blocks[base_key]["top_index"] = frames[end][0]
                            block_top[frames[end][0]] = base_key
                            for member in range(old_top + 1, end + 1):
                                block_of[frames[member][0]] = base_key
                        else:
                            for key in absorbed:
                                del block_top[blocks[key]["top_index"]]
                                del blocks[key]
                            new_key = frames[slot][0]
                            blocks[new_key] = {
                                "bottom_slot": slot,
                                "top_slot": end,
                                "top_index": frames[end][0],
                                "claimed_inside": 0,
                            }
                            block_top[frames[end][0]] = new_key
                            for member in range(slot, end + 1):
                                block_of[frames[member][0]] = new_key
                    slot = end + 1
        # A frame the walk examined and found claiming
        # nothing can never claim: its first answer is
        # final, and its second reads a nearest viable
        # opening that is not stolen, which no later rescue
        # retires (see the index above). It is recorded
        # plain, and its link is patched from the frames
        # below it — read where they stand now, in ascending
        # slot order, so a link it copies is already final —
        # and the next walk over this block jumps it whole,
        # even when this walk is the one the head's rescue
        # discards.
        for slot in sorted(s for s in examined if claims[s] is None):
            f_index, f_awaited, f_own = frames[slot]
            static_plain[f_index] = True
            if slot == 0:
                skip_to[f_index] = None
                continue
            below_index, below_awaited, below_own = frames[slot - 1]
            below_pos = marks[below_index][0]
            if (
                (below_own, below_awaited) != (f_own, f_awaited)
                or below_pos not in candidates
                or not static_plain.get(below_index)
                or below_pos in claimed
            ):
                skip_to[f_index] = slot - 1
            else:
                skip_to[f_index] = skip_to[below_index]
        # The head is judged last, after the frames below it
        # have taken the stolen openings that are theirs by
        # cascade order: a head that is itself a stolen pair's
        # real closer — autre’ after l’ took ‘autre’, standing
        # at the top of the stack with no frame below it to
        # stop at — opens no run at all, and its uncommitted
        # walk claims nothing. Either way the head's pair
        # took this opening mark for a closer, and the theft
        # stands for the closers that follow: a rescued head
        # steals the next opening in its turn, as a claimed
        # one does.
        # The head is judged by the viable-openings
        # question first, as it always was; a head that
        # question declines is asked the claim question,
        # and that answer acquits it only over an
        # opening that stands free, and under the one
        # acquittal's conditions (see
        # acquittal_recorded), the same at a rescued
        # slot and at a standing frame: the thief's
        # take stands in every reading (see
        # take_stands_in_every_reading), and the thief
        # is no spent closer of an early-closed pair the
        # decision cannot repair (see
        # thief_is_spent_closer). A head acquitted
        # without them is kept by a judgment the
        # derivation itself refuses at the two lower
        # places — the possessive of the barrier shape,
        # whose thief's take ran through a judged pair,
        # acquitted as a head while the same take
        # acquitted no frame below one. For
        # a judged thief, the cascade that judged the
        # thief reads the head in its turn — the claims
        # below a head are registered before the head
        # is judged, and a head the cascade acquits is
        # acquitted there, not here. And an opening
        # that stands inside a pair this reading reads
        # forwards is that pair's content: the cascade
        # of the pair around it reads the marks inside
        # it, the head among them, as it reads any
        # content (the ‘ of «!’‘», whose own » closes
        # the pair two marks later). An unjudged pair
        # over a free opening stands in every reading,
        # so no cascade will ever read its real closer:
        # the claim question is the only judgment that
        # closer can get — the ’ after «file» took
        # ‘très in a pair no derivation judges, and
        # the bon’ after it is ‘très's own closer,
        # which the viable-openings question alone
        # left a shadow to be swept.
        head_opening = stolen_opening_for(open_index, own)
        if head_opening is not None:
            # The viable-openings answer is read on the
            # record's own terms when the thief is a
            # standing head (see acquittal_recorded):
            # that pair is judged but never
            # neutralized, so no cascade reads this
            # head in its turn, and the acquittal
            # stands only where the one acquittal's
            # conditions hold — a take inside a
            # container that has closed acquits no
            # head outside it. The container leg of
            # those conditions is not the standing
            # thief's alone: it is a property of the
            # opening's container, and a take inside a
            # container that has closed was spoken
            # for by that container's own cascade
            # whichever thief took the opening — a
            # judged thief inside « l’ ‘ » closed its
            # container over the take as a standing
            # one does, and a head outside the pair
            # acquitted over it was acquitted by a
            # cascade that had already spoken, in this
            # pass as in every later one: read on the
            # first pass, the refusal is every unit's
            # at once, where reading it only once a
            # thief turned standing peeled one unit
            # per pass off a repeated shape. The leg
            # is asked where the cascade that closed
            # the container has finished speaking —
            # and a forwards pair still open around
            # the closed container speaks for the
            # take only where it is the head's own
            # reading pair: a forwards frame that
            # opened before the container, whose own
            # closer arrives after the head and is
            # no completed pair's closer taken by an
            # opener inside the frame, so the pair
            # completes around the head and its
            # cascade is the one reading the head as
            # its content — the “ of the steal
            # shapes, which closes at the text's end
            # over every head inside it. A loose
            # opener speaks for nothing: the “ before
            # « l’ ‘ » whose ” never arrives at all,
            # and the « wrapping a repeated shape,
            # inside which a pair still open — each
            # unit's own « — awaits the same » the
            # wrapper awaits, so the head is read by
            # the unit's cascade, not the wrapper's
            # — are no pair the head is read by, and
            # standing the leg down for them
            # acquitted the users’ outside the
            # container on their word, and peeled the
            # wrapped cascade one unit per pass as it
            # did the bare one. Against a judged
            # thief the remaining conditions are the
            # cascade's to read in its turn, as they
            # always were.
            thief = closer_to_opener.get(head_opening)
            # The question below reads frame_answer
            # through _outer_pair_reads_head, and it is
            # asked here on a path that never passes the
            # standing question: a head judged against a
            # thief in taken_by, whose pair no walk
            # re-reads through claimed_by_standing, meets
            # the record as the last flush left it — and
            # a burst of rescues since then has moved the
            # answers of the frames standing in the pair,
            # the cascade the question reads. The record
            # is flushed before it is read, as the
            # standing question flushes it when it is
            # asked there: a standing frame whose claimed
            # opening a rescue already took reads here
            # with the answer it holds now, not the one
            # the rescue retired.
            flush_claims()
            if thief is not None and (
                (
                    not container_still_open(head_opening)
                    and not _outer_pair_reads_head(
                        positions,
                        marks,
                        frames,
                        open_forward,
                        consumed_closers,
                        container_of[head_opening],
                        open_index,
                        frame_answer,
                    )
                )
                or (thief in standing and not acquittal_recorded(head_opening, thief))
            ):
                head_opening = None
        if head_opening is None:
            claim_answer = claim_of(open_index, own)
            if claim_answer is not None and acquittal_recorded(
                claim_answer, closer_to_opener.get(claim_answer)
            ):
                head_opening = claim_answer
        if head_opening is not None:
            # A head acquitted against a pair no
            # derivation judges is recorded for the
            # caller's re-reading (see
            # _witness_reading): its thief's pair
            # stands in every reading, so no plain
            # re-reading can read the head as the
            # opening's closer, and left to pair
            # backwards there it orphans the next
            # quotation's own closer. A head
            # acquitted against a judged thief needs
            # no such record: the cascade that
            # acquitted it is the one the re-reading
            # replays, and its pairs stand there as
            # the derivation left them. A head
            # acquitted against a standing head's
            # pair needs the record on the same
            # terms, though: that pair is judged but
            # never neutralized — its run is the one
            # the caller drops whole — so the
            # re-reading replays nothing for it
            # either: the standing pair completes
            # there again, the opening stays taken,
            # and the head, left unbarred, pairs
            # backwards over the next quotation's
            # opening and orphans its closer in its
            # turn (the bon’ over ‘fin’, once ici’ —
            # the real closer of the pair ‘users’
            # closed early over its nested pair —
            # stood in the re-reading and took ‘très
            # again before it).
            if rescued_heads is not None and acquittal_recorded(
                head_opening, closer_to_opener.get(head_opening)
            ):
                rescued_heads.add(marks[open_index][0])
            # The walk commits nothing: the frames it
            # rescued stay rescued, but no committed run
            # stands behind their rescue (see the index
            # above), and they are marked for the walks to
            # come.
            uncommitted_rescues.update(
                marks[frames[slot][0]][0] for slot in rescued_slots
            )
            take_rescue(head_opening)
            taken_by.add(marks[open_index][0])
        else:
            # The run commits: the frames this walk
            # rescued stand in a committed run now, and
            # any mark an earlier uncommitted walk left
            # on them is cleared.
            uncommitted_rescues.difference_update(
                marks[frames[slot][0]][0] for slot in rescued_slots
            )
            run = [marks[open_index][0]]
            for top, bottom in parts:
                if (top, bottom) in composite_parts:
                    # A composite part spans a descent the
                    # walk crossed without collecting (see
                    # fold_plain): the claimless candidates
                    # inside it are the run's, as a plain
                    # segment's frames are, and the frames
                    # the descent passed over — the dead
                    # rescues, whose takings stand, and the
                    # marks no derivation judges — are no
                    # part of it, as they were no part of
                    # the walk's collecting. The commit
                    # spends the crossing the part stands
                    # for: the plain frames inside it are
                    # claimed by this run, and no walk to
                    # come needs the descent links' plain
                    # floors over them again — left standing,
                    # every later walk that followed the
                    # same compressed link re-emitted the
                    # part and re-read its whole span for
                    # frames already claimed, charging the
                    # span to every head above it. The
                    # clearing is the commit's, not the
                    # flush's: a part a walk is trimmed out
                    # of, or a walk the head's acquittal
                    # discards, sweeps nothing, and the
                    # flags over its frames stand for the
                    # walks that will sweep them.
                    for slot in range(top, bottom - 1, -1):
                        dead_skip_plain_bottom.pop(frames[slot][0], None)
                        pos = marks[frames[slot][0]][0]
                        if (
                            pos in candidates
                            and pos not in rescued_frames
                            and pos not in claimed
                        ):
                            run.append(pos)
                elif (
                    (top, bottom) in plain_parts
                    and taker_slot is None
                    and last_completed_opener is not None
                    and last_completed_opener > open_index
                    and live_scope_below(frames[bottom][0])
                ):
                    # A plain segment is the head's shadow
                    # only under a taker: the trimming
                    # keeps it, below a taker, because its
                    # frames would open the same shadow
                    # against the opening the taker took
                    # from the head. A walk that met no
                    # taker took no opening from the head,
                    # and a claimless segment the walk
                    # jumped below the head is no shadow
                    # of it where a completed pair stands
                    # between the segment and the head:
                    # the segment is the stack's own
                    # content standing in the pairs that
                    # hold it, which the decision reads on
                    # its own terms — the admins’ inside
                    # the “...” of the gate shape, a
                    # possessive of the outer pair's own
                    # text standing before the « l’ ‘ »
                    # the scan completed between it and
                    # the head l’« a », swept into that
                    # head's run on the word of a segment
                    # it never claimed into, in a walk
                    # that stopped at nothing. The
                    # separation is read off the last
                    # pair the scan completed before this
                    # head's own (see last_completed_opener),
                    # and only where that pair stands
                    # inside the head's own pair — its
                    # opener after the head's own mark, a
                    # pair completed after the head was
                    # pushed, on the far side of the
                    # head's own content from the segment.
                    # A pair completed before the head was
                    # pushed stands between the segment
                    # and the head in the text and
                    # separates nothing: the pairs are
                    # laminar, and such a pair is a
                    # sibling of both on their level,
                    # inside whatever scope holds them,
                    # as the «foo» of x’ «foo» x’ ‘a’ is
                    # at the top level — the »a« and the
                    # »b« of « et x’ »a« »b« x’ ‘c’,
                    # completed over the standing « frame
                    # before the head x’ was pushed, are
                    # such siblings, and read with the
                    # head neutralized the first x’ opens
                    # the same shadow against the same ‘
                    # in its turn, so it contributes to
                    # the head's run as a sibling does.
                    # A plain segment with no completed
                    # pair between it and the head is the
                    # head's own sibling on its level —
                    # the first x’ of x’ x’ ‘a’ at the
                    # top level, which read with the
                    # head neutralized opens the same
                    # shadow against ‘a in its turn — and
                    # it contributes its frames to this
                    # run as it always did. The segment
                    # separated from the head contributes
                    # no frame to this run.
                    # The separation is one of scope, not
                    # of any completed pair: the pair
                    # between separates only when it stands
                    # inside a scope that encloses the
                    # segment too — a live forwards opener
                    # still standing below the segment's
                    # own bottom frame, one the text
                    # completes: a stray opener with no
                    # closer anywhere (the “ a text never
                    # answers) encloses nothing, and the
                    # segment over it is the head's sibling
                    # on the top level. The pairs are laminar,
                    # so a completed pair standing between
                    # a top-level segment and the head is a
                    # sibling of both (the «foo» of x’
                    # «foo» x’ ‘a’), and it separates
                    # nothing: the segment is the head's
                    # sibling on its level and contributes
                    # as the x’ x’ shape always did. Inside
                    # a container — the admins’ inside the
                    # “...” — the completed pair between
                    # the segment and the head stands in
                    # that container with the segment, and
                    # the separation the paragraph above
                    # reads holds.
                    pass
                else:
                    run.extend(
                        marks[frames[slot][0]][0] for slot in range(top, bottom - 1, -1)
                    )
            # The claim groups keep the count of their
            # claimed frames as the run commits: a group
            # with a claimed frame inside it is a barrier
            # the walks must stop inside of, and is never
            # jumped whole (see the walk). The claim blocks
            # keep the same count, for the same reason.
            # The answers the sweep reads below are the
            # ones the frames hold now: the walk that
            # derived this run rescued openings as it
            # went, and a swept claimant whose answer a
            # rescue in the same walk moved is invalidated
            # under the answer it holds at the commit, not
            # the retired one it was pushed with — so the
            # record is flushed before it is read, as
            # everywhere the record is asked.
            flush_claims()
            swept_claimant = False
            for pos in run:
                if pos not in claimed:
                    if pos in claimant_positions:
                        swept_claimant = True
                        swept_answer = frame_answer.get(index_of_pos[pos])
                        if swept_answer is not None:
                            invalidate_claim(swept_answer)
                    run_gid = group_of.get(index_of_pos[pos])
                    if run_gid is not None:
                        groups[run_gid]["claimed_inside"] += 1
                    run_bkey = block_of.get(index_of_pos[pos])
                    if run_bkey is not None:
                        blocks[run_bkey]["claimed_inside"] += 1
            claimed.update(run)
            if swept_claimant:
                # A standing frame the run swept into
                # claimed held a claim the standing
                # question could read over its skip; the
                # frame still stands, but its claim is
                # spent, and the ground moved exactly as
                # it does when such a frame pops — count
                # the sweep in the claims epoch, so a
                # standing verdict memoized over the skip
                # is revalidated against the new ground.
                claims_epoch += 1
            taken_by.update(run)
            runs.append(run)

    def pop_frame() -> tuple[int, str, str]:
        # Pop the standing top frame, keeping the claim
        # groups' and blocks' records true of the stack
        # that remains. A recorded group whose top frame
        # pops would otherwise keep the popped frame's
        # name as its recorded top: no walk ever stands
        # on that frame again, the group is never jumped,
        # and every later head re-walks its frames. A
        # claimed frame that pops would likewise keep
        # its claimed_inside count in its group and its
        # block, barring their jumps for a barrier that
        # no longer stands. A group's frames stand in one
        # run on the stack, so the frame below the popped
        # one, when it shares the group, is the group's
        # new top; when none does, the group stands empty
        # and its recorded top is cleared. A block's
        # frames stand in one run too, and its top is
        # handed down the same way, in the code below.
        # Each frame is counted once when a run claims it
        # and discounted once when it pops, and a pop
        # pays O(1).
        nonlocal claims_epoch
        f_index, awaited, own = frames.pop()
        popped_slot = len(frames)
        awaiting = frames_by_awaited.get(awaited)
        if awaiting and awaiting[-1] == popped_slot:
            awaiting.pop()
        if live_stack and live_stack[-1] == popped_slot:
            live_stack.pop()
        if blocker_stack and blocker_stack[-1] == popped_slot:
            blocker_stack.pop()
        if open_frame_stack and open_frame_stack[-1] == popped_slot:
            open_frame_stack.pop()
        if nonsingle_stack and nonsingle_stack[-1] == popped_slot:
            nonsingle_stack.pop()
        quote_prefix.pop()
        trailing_apos.pop()
        if own in openingmarks:
            open_forward.pop()
            open_forward_set.discard(f_index)
            open_forward_live.pop()
        # A frame that held a claim answer leaves the
        # standing claims record as it pops, and the
        # pop is counted: a claim that dies with its
        # frame moves the ground the standing
        # question's record stands on (see
        # take_stands_in_every_reading).
        ans = frame_answer.pop(f_index, None)
        if ans is not None:
            claimants = standing_claims.get(ans)
            if claimants is not None:
                claimants.discard(f_index)
            claimant_positions.discard(marks[f_index][0])
            claims_epoch += 1
            invalidate_claim(ans)
        gid = group_of.get(f_index)
        if gid is not None:
            record = groups[gid]
            record["size"] -= 1
            if record["top_recorded"] == f_index:
                if frames and group_of.get(frames[-1][0]) == gid:
                    record["top_recorded"] = frames[-1][0]
                else:
                    record["top_recorded"] = None
            if marks[f_index][0] in claimed and record["claimed_inside"]:
                record["claimed_inside"] -= 1
        bkey = block_of.get(f_index)
        if bkey is not None and bkey in blocks:
            record = blocks[bkey]
            if marks[f_index][0] in claimed and record["claimed_inside"]:
                record["claimed_inside"] -= 1
            if record["top_index"] == f_index:
                # The block's top frame pops: the frame
                # below it, when it shares the block, is
                # the block's new top, and the block's
                # entry in block_top moves with it; when
                # none does, the block stands empty and
                # its record is dissolved. A record left
                # naming the popped frame is met at its
                # top by no walk ever again — the jump
                # reads block_top by the frame the walk
                # stands on — so the block was never
                # jumped again and every later head
                # re-walked its frames one by one, at
                # every head above them.
                if frames and block_of.get(frames[-1][0]) == bkey:
                    record["top_index"] = frames[-1][0]
                    record["top_slot"] = len(frames) - 1
                    del block_top[f_index]
                    block_top[frames[-1][0]] = bkey
                else:
                    del block_top[f_index]
                    del blocks[bkey]
        return f_index, awaited, own

    index = 0
    while index < len(marks):
        pos, char = marks[index]
        if char in pairedclosers:
            # The derivation reads the backwards
            # pair of another family the readings
            # complete, as the decision reading
            # completes it (see
            # _complete_gap_pairs): where a run of
            # ’ frames stands over the frame this
            # opening mark completes, the readings
            # retire the ’ frames and complete the
            # pair below them, on the spot — left
            # to the greedy pass, the opening mark
            # opened a pair written forwards
            # instead, a container no text opened,
            # standing in the forwards record
            # until a later closing mark completed
            # the fake pair at it — and the
            # acquittals read off that record
            # judged heads against a container
            # that never stood: on ”users’ old“
            # the fake pair at “ closed at the
            # stray ” inside ‘très ” bon’, the
            # container around the head read as
            # closed, and its closer was refused,
            # while the decision reading, whose
            # completion the fake pair's taking
            # of “ barred, deleted the possessive
            # the completed pair holds as its
            # content. The run is any
            # run of ’ frames, at any depth, and a
            # ’ of it need not be a candidate: the
            # readings leave every ’ standing
            # between the pair's two marks unpaired
            # inside the completed pair — a
            # candidate is the suspect the
            # derivation exists for, but the !’
            # after punctuation stands in the same
            # configuration over ”...“ and blocks
            # the pair the same way, and two
            # possessives over one pair (the
            # users’ admins’ of ”users’ admins’
            # old“) block it together — so the
            # whole run retires together, each
            # frame popping with its claims
            # discounted, as a crossing retires a
            # frame below. The retirement is asked
            # only where the arriving mark is the
            # backwards pair's own closer: an
            # opening mark arriving over the pair
            # may instead open a pair nested inside
            # it — the « of «file» inside »...«,
            # whose own pair the scan completes
            # before the pair below it closes at a
            # later « — and completing the pair
            # below at such a mark pairs it with a
            # nested pair's opener and leaves the
            # nested pair's own closer to open a
            # second pair after it, a pairing no
            # reading signs. Whether the arriving
            # mark opens such a nested pair is read
            # off the marks ahead, on the terms
            # _backwardsopens reads a buried mark:
            # the nested pair closes inside the
            # backwards pair when its closer
            # arrives before the next mark of the
            # arriving mark's own character, the
            # mark that closes the backwards pair
            # in the nested reading — and where
            # that order does not stand, the
            # arriving mark is the only mark that
            # can close the backwards pair where it
            # stands, and the retirement completes
            # it there. And the retirement is
            # asked only where the backwards pair
            # does not stand inside a pair whose
            # own closer stands in the run: that
            # closer is the enclosing pair's — the
            # autre’ of ‘» autre’, which closes
            # the ‘ pair the » stands inside — and
            # completing the backwards pair over
            # it pairs the two across each other,
            # a pairing no reading signs either.
            # The closer standing in the run is the
            # enclosing pair's only where no closer
            # of its character still arrives after
            # the arriving mark: where one does —
            # the final ’ of ‘»users’ old«’, which
            # closes the ‘ pair the » stands
            # inside — the run's ’ stands inside
            # the enclosing pair as its content,
            # not as its closer, and completing
            # the backwards pair over it crosses
            # nothing: the enclosing pair closes
            # after the backwards pair, around it.
            # The retirement runs in the re-reading
            # of the neutralized text as in the
            # derivation's own, on the same terms as
            # the ASCII pair's retirement below: the
            # re-reading decides from the same
            # derivation's pairs, and a pair it left
            # uncompleted there stacked the fake
            # forwards pair again over the same run
            # and deleted the possessive the
            # derivation's completed pair held.
            # The frame the retirement completes at
            # is the innermost backwards frame of
            # the arriving mark's family under the
            # run — unless a second backwards frame
            # of the same family stands below it,
            # with only ’ frames between the two,
            # and the arriving mark is the last of
            # its character in the text: no later
            # mark of the family can close the
            # outer frame, so the pair the readings
            # complete at this mark is the outer
            # one (the “ of ” users’ ” admins’ “,
            # completed over the outer ”, holds
            # both possessives inside it; completed
            # over the inner ” it leaves the
            # earlier possessive outside every
            # pair), and the whole span between the
            # outer frame and the stack's top —
            # the inner frame and the ’ runs
            # around it — retires together, as one
            # run retires. Where a later mark of
            # the family does stand in the text, the
            # innermost frame completes as it
            # always has, and the outer frame takes
            # its own closer in its turn.
            run = trailing_apos[-1] if trailing_apos else 0
            span = run
            if (
                run
                and len(frames) > run
                and frames[-1 - run][1] == char
                and frames[-1 - run][2] in closingmarks
                and frames[-1 - run][2] != "’"
                and bisect_right(positions.get(char, []), pos)
                == len(positions.get(char, []))
            ):
                while span + 1 < len(frames):
                    below = len(frames) - 2 - span
                    if trailing_apos[below] == 0:
                        break
                    deeper = below - trailing_apos[below]
                    if (
                        deeper < 0
                        or frames[deeper][1] != char
                        or frames[deeper][2] not in closingmarks
                        or frames[deeper][2] == "’"
                    ):
                        break
                    span += trailing_apos[below] + 1
            if (
                run
                and len(frames) > span
                and frames[-1 - span][1] == char
                and frames[-1 - span][2] in closingmarks
                and frames[-1 - span][2] != "’"
                and (
                    len(frames) <= span + 1
                    or frames[-2 - span][1] != "’"
                    or bisect_right(positions.get("’", []), pos)
                    < len(positions.get("’", []))
                )
                and (runs is not None or rereading)
                and _arriving_closes_backwards(positions, marks, index, char)
            ):
                for _ in range(span):
                    open_index, awaited, _own = pop_frame()
                    waiting[awaited] -= 1
                    retire(open_index, awaited)
            # The same question is asked where no ’ run
            # stands over the frame, on the order alone
            # (see _arriving_closes_backwards): an opening
            # mark that opens a pair nested inside a
            # backwards pair of another family does not
            # complete that pair — it opens its own pair,
            # and the backwards frame takes a later mark
            # of its character in its turn. Completing the
            # frame over such a mark pairs it with a
            # nested pair's opener and leaves the nested
            # pair's own closer to open a second pair
            # after it (the « of » users’ » «admins» «,
            # which opens the forwards pair that holds
            # the admins’: completed over it as the »
            # frame's closer, the witness left the
            # admins’ loose outside every pair, where the
            # readings hold it inside the pair the «
            # opens). A ’ frame is not asked: its pair is
            # a candidate's shadow, completed here and
            # judged by the derivation that follows, as it
            # always was.
            if (
                frames
                and frames[-1][1] == char
                and (
                    frames[-1][2] not in closingmarks
                    or frames[-1][2] == "’"
                    or _arriving_closes_backwards(
                        positions, marks, index, char, empty_pair=False
                    )
                )
            ):
                if runs is not None and candidates is not None:
                    open_index, _awaited, own = frames[-1]
                    if own in closingmarks and marks[open_index][0] in candidates:
                        if open_index not in standing:
                            judged_closers.append(index)
                            for link in list(judged_dep_entries.get(index, ())):
                                invalidate_link(link)
                        derive_run(open_index, own, char)
                    elif own in closingmarks:
                        # A backwards pair no derivation
                        # judges — its opener is no
                        # candidate, so no run will ever
                        # neutralize it — still took this
                        # opening mark for its closer, and
                        # the take is registered where it
                        # happens, as a claimed run's take
                        # is: the opening's own closer
                        # stands after it awaiting the
                        # opening it lost, and is no shadow
                        # (the stray ’ after «file», which
                        # pairs backwards over ‘ok and
                        # leaves ok’ standing as ‘ok’s
                        # closer, where the pair ok’ truly
                        # closes was closed early at the
                        # possessive inside the pair before
                        # it).
                        taken_by.add(marks[open_index][0])
                        insort(unjudged_takes.setdefault(own, []), open_index)
                        unjudged_openers.add(open_index)
                if open_forward:
                    # The innermost forwards pair still
                    # open below the thief's frame holds
                    # this opening as its content: its
                    # opener is the opening's container,
                    # recorded by name (see the index
                    # above).
                    container_of[index] = open_forward[-1]
                completed.add((frames[-1][0], index))
                last_completed_opener = frames[-1][0]
                consumed_closers.add(marks[index][0])
                closer_to_opener[index] = frames[-1][0]
                opener_to_closer[frames[-1][0]] = index
                waiting[char] -= 1
                pop_frame()
            elif barred is not None and pos in barred:
                leftovers.add((index, _leftoverrole(char)))
            else:
                push_frame(pairedclosers[char], char)
                waiting[pairedclosers[char]] += 1
            index += 1
        elif char in closingmarks:
            if frames and frames[-1][1] == char:
                if frames[-1][2] in openingmarks:
                    genuine_openers.add(frames[-1][0])
                    retire_opening(frames[-1][2], frames[-1][0])
                completed.add((frames[-1][0], index))
                last_completed_opener = frames[-1][0]
                consumed_closers.add(marks[index][0])
                closer_to_opener[index] = frames[-1][0]
                opener_to_closer[frames[-1][0]] = index
                waiting[char] -= 1
                pop_frame()
                index += 1
            elif waiting[char] == 0 or _backwardsopens(
                positions,
                pos,
                pairedopeners[char],
                frames[-1][1],
                balances,
                len(frames_by_awaited.get('"', ())),
                gate_positions,
            ):
                if barred is not None and pos in barred:
                    leftovers.add((index, _leftoverrole(char)))
                else:
                    push_frame(pairedopeners[char], char)
                    waiting[pairedopeners[char]] += 1
                index += 1
            elif runs is not None and candidates is not None and pos in candidates:
                # The derivation's scan crosses here: an
                # outer pair waits for this candidate while
                # another pair stands innermost, and the
                # innermost pair's closer precedes the
                # opener this candidate's backwards pair
                # would close at. The greedy scan returns
                # None at such a crossing, and the lenient
                # one retires the innermost pair — which
                # pairs the candidate genuinely with the
                # outer opening, the one reading the
                # derivation must not sign, since the
                # candidate is a suspect precisely because
                # it may be no closer at all. In the
                # derivation the candidate opens backwards
                # instead, the hypothesis the suspects are
                # derived from, tested on the scan's own
                # stack: the frames it crosses stay open
                # below it, and the pairs the scan
                # completes stay laminar, as pairs
                # completing at the stack's top always
                # are. The depth of pairs around the
                # candidate changes nothing: the crossing
                # is the same at any nesting.
                if barred is not None and pos in barred:
                    leftovers.add((index, _leftoverrole(char)))
                elif (block := dead_block(char, pos)) > 0:
                    # The frames the candidate crosses are
                    # no pairs' frames at all: unclosed
                    # foreign openers — a ", a «, a “, a
                    # backwards » or ” awaiting its « or
                    # “ — standing over the pair this
                    # candidate closes, marks that opened
                    # and were never answered, which no
                    # reading completes a pair at while
                    # they stand there. Unclosed is read
                    # off the structure: the balance of
                    # the frame's family never returns to
                    # the frame (see frame_dead), so no
                    # reading completes the frame's pair
                    # later either — where the balance
                    # does return, the frame may yet be a
                    # pair, and the candidate's ordinary
                    # move below stands (the « of
                    # ‘«users’ old», answered by its »
                    # with the users’ read over it; the «
                    # before a later balanced «autre» is
                    # dead the other way — every » after
                    # it is spoken for by a pair opened
                    # after it, its own span holding no
                    # closer of its own). The hypothesis
                    # above is not tested against such
                    # frames: the candidate's backwards
                    # pair would stand over leftovers, not
                    # over a pair, and where no run is
                    # derived from that reading the mark
                    # the frames shadowed is judged from
                    # the pass itself, standing loose
                    # outside every pair it completes —
                    # the bon’ of ‘très " bon’, deleted by
                    # a reading that never paired it
                    # anywhere. The whole block retires,
                    # as the plain scan retires a frame at
                    # the same crossing, at whatever depth
                    # the dead frames stand, and the
                    # candidate closes the pair below
                    # them, the reading the exact readings
                    # sign.
                    for _ in range(block):
                        open_index, awaited, _own = pop_frame()
                        waiting[awaited] -= 1
                        retire(open_index, awaited)
                    if frames[-1][2] in openingmarks:
                        genuine_openers.add(frames[-1][0])
                        retire_opening(frames[-1][2], frames[-1][0])
                    completed.add((frames[-1][0], index))
                    last_completed_opener = frames[-1][0]
                    consumed_closers.add(marks[index][0])
                    closer_to_opener[index] = frames[-1][0]
                    opener_to_closer[frames[-1][0]] = index
                    waiting[char] -= 1
                    pop_frame()
                else:
                    push_frame(pairedopeners[char], char)
                    waiting[pairedopeners[char]] += 1
                index += 1
            elif (
                rereading
                and char == "’"
                and len(frames) >= 2
                and frames[-1][2] == '"'
                and crossing_open()
            ):
                # The re-reading's own crossing, at
                # whatever depth the ‘ stands: a ’
                # arrives with ‘ open below a run of
                # opening frames the nesting stacked
                # over it — pairs the text opened
                # inside ‘...’ and has not closed,
                # the " of ‘«"users’ old"» among
                # them — and the " standing on top
                # of them all. The frames stacked over
                # the ‘ may be written backwards too —
                # a » or a ” the scan opened inside
                # ‘...’ stands there on the same terms
                # as a forwards opener, and the
                # crossing is the same crossing (the
                # » of ‘»"users’ old"«). A ’ frame
                # between is another candidate's
                # shadow, not a container, and it does
                # not carry the crossing.
                # The re-reading derives no runs, so
                # the candidate's move above is not
                # open to it, and the plain scan's
                # answers both misread the shape: the
                # strict one aborts, and the lenient
                # one retires the " and pairs the ’
                # with the ‘ below it, leaving the "
                # pair uncompleted and the pair's own
                # closer loose — on ‘"users’ old" et
                # bon’ the witness counted both "
                # loose where the readings complete
                # the ASCII pair over the possessive
                # and the ‘ pair at bon’. The ’ opens
                # backwards here as the derivation's
                # candidate does, so the closing "
                # retires its frame and completes its
                # pair over it (see the ASCII
                # retirement in the " branch, which
                # the re-reading already reads), and
                # bon’ closes the ‘ pair below.
                if barred is not None and pos in barred:
                    leftovers.add((index, _leftoverrole(char)))
                else:
                    push_frame(pairedopeners[char], char)
                    waiting[pairedopeners[char]] += 1
                index += 1
            elif runs is not None:
                # A crossing at a mark that is no
                # candidate is no suspect's evidence: the
                # derivation still needs one complete
                # reading, so the innermost pair retires
                # and the mark is read again, as the
                # lenient scan resolves it.
                open_index, awaited, _own = pop_frame()
                waiting[awaited] -= 1
                retire(open_index, awaited)
            elif not lenient:
                return None
            else:
                open_index, awaited, _own = pop_frame()
                waiting[awaited] -= 1
                retire(open_index, awaited)
        elif char == '"':
            # The derivation and the re-reading
            # of the neutralized text read an
            # ASCII pair the readings complete
            # over a run of ’ frames standing over
            # its opening mark, as the derivation
            # reads a backwards pair of another
            # family over the same run (see the
            # retirement above): left to
            # the greedy pass, the closing "
            # stacked a second " over the run
            # instead, and that second mark paired
            # with a stray " standing later in the
            # text — inside ‘très " bon’, say — as
            # the fake forwards pair at “ paired
            # with the stray ” there, and the
            # possessive the completed pair holds
            # as its content was deleted beside the
            # head the fake pair refused. The run
            # retires together, and the pair
            # completes below it — in the
            # re-reading of the neutralized text
            # as in the derivation's own, for the
            # re-reading decides from the same
            # derivation's pairs, and a pair it
            # left uncompleted stacked the fake
            # forwards pair again over the same
            # run and deleted the possessive the
            # derivation's completed pair held.
            run = trailing_apos[-1] if trailing_apos else 0
            if (
                (runs is not None or rereading)
                and run
                and len(frames) > run
                and frames[-1 - run][1] == '"'
            ):
                for _ in range(run):
                    open_index, awaited, _own = pop_frame()
                    waiting[awaited] -= 1
                    retire(open_index, awaited)
            if (runs is not None or rereading) and arriving_answers_buried(index):
                # A " frame may stand buried under
                # foreign openers — a “, a ‘, a « the
                # text opened inside the pair and has
                # not closed, with a run of ’ frames
                # over the innermost of them at most.
                # Where the arriving " answers that
                # frame (see arriving_answers_buried),
                # the readings pair the " marks in the
                # order they stand: the " that follows
                # answers the buried frame across the
                # frames between, and those frames
                # stand unpaired in the reading that
                # decides over the pair — the “ of
                # ‘ " “ " bon’ " ” " ’, which the
                # reading that removes bon’ leaves
                # standing while the " marks pair off
                # around it, and the ‘ of
                # «q» " ‘ " bon’ "autre" ’, which
                # stands unpaired while the second "
                # answers the first across it and the
                # "autre" pair completes after bon’.
                # Left to the stack, the arriving "
                # stacked a second " frame over the
                # openers instead, and the pair that
                # frame closed at the very next "
                # held the possessive the readings
                # claim over the pair that completes
                # after it, or pair off themselves.
                # Where the arriving " opens a pair of
                # its own inside the innermost opener
                # instead — the nested pair of
                # " « "a" » ", the shelter of
                # " « "users’ old" » " — the question
                # answers no, no frame retires, and
                # the stack reads the nested pair as
                # it reads any other. The frames
                # between retire as the crossings
                # retire them, and the buried frame
                # answers.
                while frames[-1][1] != '"':
                    open_index, awaited, _own = pop_frame()
                    waiting[awaited] -= 1
                    retire(open_index, awaited)
            if frames and frames[-1][1] == '"':
                completed.add((frames[-1][0], index))
                last_completed_opener = frames[-1][0]
                consumed_closers.add(marks[index][0])
                closer_to_opener[index] = frames[-1][0]
                opener_to_closer[frames[-1][0]] = index
                waiting['"'] -= 1
                pop_frame()
            elif barred is not None and pos in barred:
                leftovers.add((index, _leftoverrole(char)))
            else:
                push_frame('"', char)
                waiting['"'] += 1
            index += 1
    if rescued_heads is not None and candidates is not None:
        # A candidate frame still standing when the
        # scan ends was never a walk's head and never
        # stood below one: no ‘ followed its pair, so
        # no completion ever ran a derivation under
        # it. It may still be a stolen pair's real
        # closer — the bon’ of ‘très bon’. at the
        # text's end, whose opening the unjudged !’
        # took and which no later opening ever gave a
        # walk to — and the claim question, asked of
        # the standing frames on the scan's final
        # state, answers for it as it answers inside a
        # walk. The standing frames are asked in stack
        # order, as a walk's claimants are decided:
        # the earliest frame claiming an opening takes
        # it — the taking is registered as a walk
        # registers it — and a later frame pointing at
        # the same opening reads it retired and claims
        # another or none: the possessive trailing a
        # pair whose closer stands below it on the
        # stack (the users’ after ici’, both pointing
        # at ‘très) is no closer of that opening, and
        # only the order of the asking tells them
        # apart. On a candidate frame's answer, under
        # the one acquittal's conditions (see
        # acquittal_recorded) — the frame joins the record, and the
        # decision keeps it as it keeps a head's
        # acquittal, instead of sweeping as a shadow a
        # mark no derivation ever judged.
        for f_index, _awaited, f_own in frames:
            if f_own not in closingmarks:
                continue
            opening = claim_of(f_index, f_own)
            if opening is None:
                continue
            f_pos = marks[f_index][0]
            if f_pos in candidates and acquittal_recorded(
                opening, closer_to_opener.get(opening)
            ):
                rescued_heads.add(f_pos)
            take_rescue(opening)
    for open_index, awaited, _own in frames:
        retire(open_index, awaited)
    return frozenset(completed), frozenset(leftovers)


def _degradable(text: str) -> bool:
    """
    Whether an over-budget side may fall back to the base counts.

    The counts remain the verdict when the readings explode
    from the density of well-formed pairs: many marks, nearly
    all of them paired, and simply too many readings to
    enumerate. Whether an explosion is that, or brokenness
    instead, is read off a witness reading of the marks (see
    _witness_reading): the greedy scan's own, or the lenient
    one where the greedy scan itself crosses. The witness is
    degradable when it completes at least one pair and the
    pairs its leftovers could still form are fewer than half
    the pairs it completed. A leftover can pair with another
    when they stand in the same gap — inside the same completed
    pairs, or the top level — with the opposite role: those are
    the marks a crossed text leaves ready to re-pair across the
    witness's pairs, and the counts would pass the text exactly
    because the conversion makes crossed marks invisible to
    them. A gap's leftovers form at most as many pairs as the
    gap holds marks of its scarcer role — a dozen loose closers
    beside one loose opener are one pair waiting to form, not
    twelve — so the roles are counted separately, never summed.
    When the leftovers could re-form half as many pairs as the
    witness completed, the text is as much crossed as it is
    dense, and it does not degrade. Loose marks whose gap holds
    no opposite-role leftover pair with nothing the witness
    left over: they change no pairing structure the witness
    read, however many of them there are, and the counts see
    them for what they are. A side whose witness completes no
    pair at all is not dense but broken, and never degrades:
    the comparison is judged by the pairing layer, and a side
    the layer cannot read fails it.

    The gap of a leftover is the set of completed pairs around
    it; the pairs of a reading are laminar — each pair has at
    most one smallest pair around it — so a gap is named by
    that innermost pair, or by the top level, and two leftovers
    share a gap exactly when they share that name. A sweep over
    the pairs in opening order finds each leftover's innermost
    pair directly, instead of testing every leftover against
    every pair.
    """
    reading = _witness_reading(text, lenient=False, rereading=True)
    if reading is None:
        reading = _witness_reading(text, lenient=True, rereading=True)
    if reading is None:
        return False
    completed, leftovers = reading
    if not completed:
        return False
    spans = sorted(completed)
    roles_by_gap: dict[tuple[int, int] | None, Counter[str]] = {}
    stack: list[tuple[int, int]] = []
    span_index = 0
    for index, role in sorted(leftovers):
        if role == '"':
            continue
        while span_index < len(spans) and spans[span_index][0] < index:
            stack.append(spans[span_index])
            span_index += 1
        while stack and stack[-1][1] < index:
            stack.pop()
        gap = stack[-1] if stack else None
        roles_by_gap.setdefault(gap, Counter())[role] += 1
    pairable = sum(
        2 * min(roles["opening"], roles["closing"]) for roles in roles_by_gap.values()
    )
    return pairable < len(completed)


def _span_fingerprints(text: str, spans: list[tuple[int, int]]) -> list[int]:
    """
    A 64-bit rolling fingerprint of each span of text.

    The fingerprint of a span is read off a prefix table built
    in one pass over the text, so a span costs O(1) however
    long it is: identifying a pair by the text it wraps does
    not pay the length of every nested span, which is the
    whole span again for each pair around it. Two spans of
    the same length with the same fingerprint are read as the
    same text; a collision needs two inner texts crafted
    against this published recurrence, which is not a shape a
    translation takes.
    """
    base = 131
    mask = (1 << 64) - 1
    prefix = [0]
    total = 0
    for char in text:
        total = (total * base + ord(char)) & mask
        prefix.append(total)
    powers = [1]
    power = 1
    for _char in text:
        power = (power * base) & mask
        powers.append(power)
    return [
        (prefix[end] - prefix[start] * powers[end - start]) & mask
        for start, end in spans
    ]


def _pair_template(
    text: str,
) -> tuple[tuple[tuple[str, str, int, int], ...], tuple[str, ...]] | None:
    r"""
    The completed quotation pairs of a text, in opening order,
    and its loose double marks.

    Each pair is given by its opening and closing characters
    and the span of the text it wraps — the positions between
    its marks, in the text as it stands — read by the witness
    reading (see _witness_reading) of the text with ASCII
    single quotes and backticks read as double quotes, so a
    pair the text keeps in single quotes — or writes in the
    TeX style, with a backtick and an apostrophe — counts as
    a pair like any other rendering of it. The span is not
    copied out: attribution identifies a pair by what it
    wraps wherever that text survives in the other side, and
    it reads the wrapped text through its length, its edges
    and a fingerprint (see _span_fingerprints), never by
    slicing every span — two pairs of the same families in a
    different order are the same template with different
    pairs in them, and a deeply nested text wraps whole
    spans inside each pair around it. A pre-existing pair
    re-rendered in another family and a created pair rendered
    in the pre-existing pair's family, with the clauses
    reordered, differ only in which pair wraps what.
    A pair the witness completes between two adjacent
    relabeled marks whose characters in the text as it
    stands are both single-quote characters is no pair at
    all: it is the doubled apostrophe '', which the
    punctuation conversion itself leaves unpaired, so it
    takes no place in the template, on either side alike.
    A pair of adjacent double quotes as they stand is a
    pair like any other, empty or not: it wraps nothing,
    so it renders nothing, and the attribution must fail
    it in a target whose source has no such pair. Two
    marks are no marks at all in the reading, either: a ’
    inside a word is an elision, the mark
    filtercurlyapostrophes removes before any pairing is
    considered, and an escaped \' is a literal apostrophe,
    which the comparison's own counts govern as \':
    neither may open, close, or shadow a pair here, so the
    elision of C’est cannot take the opening mark of a
    pre-existing ‘’ pair as its backwards pair's closer
    and orphan that pair's own closer. And an apostrophe
    is classified here as the rest of the module classifies
    it, not by a relabeling of this function's own: a
    word-final ’ or ' that the reading does not complete
    as the closer of a pair opened by a mark that is not
    itself such an apostrophe is no quotation mark — it is
    the elision or possessive the module reads it as
    everywhere else (the l' of l'« assistant », the l’ of
    l’« assistant », a users' standing before a pair) — so
    it opens no backwards pair over the quotation after it
    and pairs with no other elision across one. The pairs
    of the ‘’ family enter the template like any other:
    they are pairs of the single-quote family, whose
    conservation is singlequoting's comparison to judge,
    and the division is the caller's to make — the
    attribution in doublequoting reads the source's
    template without them, so no ‘’ pair is conserved
    here, and takes the target's as renderings a created
    pair may take, no more: a ‘’ pair conserved here would
    be charged to the wrong check, its deletion or its
    rendering in ASCII single quotes flagged where the
    base check never saw it. The loose marks
    are the marks the witness leaves unpaired whose
    character in the text as it stands is a double mark —
    «, », “ or ” — or the double quote itself: the marks
    the double-quoting comparison governs, as opposed to
    loose single marks, whose ends are singlequoting's to
    judge. They are read off the text as it stands, not
    off the relabeling the pairs were read from: a mark
    the relabeling read as a double quote for the pairs'
    sake is no loose double mark when it stands loose.
    Returns None
    when not even the lenient witness can read the text,
    which it always can: the guard is for symmetry with
    the other witness readers.
    """
    relabeled = "".join(
        "\ue000"
        if (
            char == "’"
            and pos
            and pos + 1 < len(text)
            and (text[pos - 1].isalnum() or text[pos - 1] == "_")
            and (text[pos + 1].isalnum() or text[pos + 1] == "_")
        )
        or (char == "'" and pos and text[pos - 1] == "\\")
        else '"'
        if char in "'`"
        else char
        for pos, char in enumerate(text)
    )
    candidates = {
        pos
        for pos, char in enumerate(text)
        if char in "’'" and pos and (text[pos - 1].isalnum() or text[pos - 1] == "_")
    }
    # The reading is taken with every candidate barred from
    # opening a pair (see _witness_reading): a word-final ’
    # or ' is an elision or a possessive until the pairs of
    # the text acquit it as a closer, and left to open a
    # pair it opens its shadow over the next quotation's
    # opening mark — the possessive users' before ‘file’
    # takes that opening as its shadow pair's closer, the
    # genuine closer of ‘file’ then stands where a shadow's
    # opener stands, and the pair dissolves in the template
    # as the apostrophe's doing, taking the attribution of
    # every pair after it with it. Barred, the candidate
    # shifts nothing: the genuine pairs complete as they
    # stand, and the candidate is judged below against the
    # reading it could not distort.
    reading = _witness_reading(relabeled, lenient=False, barred=candidates)
    if reading is None:
        reading = _witness_reading(relabeled, lenient=True, barred=candidates)
    if reading is None:
        return None
    marks = [
        (pos, char) for pos, char in enumerate(relabeled) if char in quotationmarks
    ]
    if candidates:
        completed, unpaired = reading
        index_of = {pos: index for index, (pos, _char) in enumerate(marks)}
        # The pairs a candidate opens would be read as
        # dissolved — a closing mark opens a pair only
        # backwards, as an elision's shadow over the opening
        # mark after it, so such a pair is the apostrophe's
        # doing, not a quotation's — but the reading above
        # was taken with the candidates barred from opening,
        # so no pair here has a candidate for its opener:
        # the phantom set is empty by construction, and the
        # marks a shadow pair would have held stand as the
        # barred reading leaves them.
        phantom = {
            (open_, close)
            for open_, close in completed
            if marks[open_][0] in candidates
        }
        genuine = {
            close
            for open_, close in completed - phantom
            if marks[open_][0] not in candidates
        }
        phantom_openers = {open_ for open_, _close in phantom}
        phantom_closers = {close for _open, close in phantom}
        leftover = {index for index, _role in unpaired} | phantom_openers
        unmatched_openings = {
            index for index in leftover if marks[index][1] in openingmarks
        } | {close for _open, close in phantom if marks[close][1] in openingmarks}
        # The first unmatched opening, read once: whether one
        # stands before a candidate is a comparison against
        # the smallest of them, and no candidate's decision
        # ever walks the set looking for it.
        first_unmatched_opening = (
            min(unmatched_openings) if unmatched_openings else None
        )
        extra = set()
        for pos in candidates:
            if pos not in index_of:
                continue
            index = index_of[pos]
            if index in genuine:
                continue
            if index in phantom_openers or index in phantom_closers:
                # The opener of a backwards pair, which a
                # closing mark opens only as an elision's
                # shadow, or the closer of a pair such an
                # apostrophe opened.
                extra.add(pos)
            elif index in leftover:
                if (
                    first_unmatched_opening is not None
                    and first_unmatched_opening < index
                ):
                    # An opening mark stands unmatched before
                    # it: it is that quotation's closer, as the
                    # closer of ‘doc’ in users’ ‘doc’ is.
                    continue
                if index + 1 < len(marks) and marks[index + 1][1] in (
                    openingmarks + '"'
                ):
                    # Left unpaired, standing before an opening
                    # mark: the elision that belongs to the
                    # quotation after it.
                    extra.add(pos)
        if extra:
            relabeled = "".join(
                "\ue000" if pos in extra else char for pos, char in enumerate(relabeled)
            )
            reading = _witness_reading(relabeled, lenient=False, barred=candidates)
            if reading is None:
                reading = _witness_reading(relabeled, lenient=True, barred=candidates)
            if reading is None:
                return None
            marks = [
                (pos, char)
                for pos, char in enumerate(relabeled)
                if char in quotationmarks
            ]
    completed, unpaired = reading
    pairs = tuple(
        (
            marks[open_][1],
            marks[close][1],
            marks[open_][0] + 1,
            marks[close][0],
        )
        for open_, close in sorted(completed)
        if not (
            marks[close][0] - marks[open_][0] == 1
            and text[marks[open_][0]] in "'`"
            and text[marks[close][0]] in "'`"
        )
    )
    # The loose marks are read off the text as it stands,
    # not off the relabeling the pairs were read from: the
    # relabeling reads ' and ` as double quotes so their
    # pairs can be read, but a loose ' or ` is no loose
    # double mark — a trailing users', a lone backtick and
    # an unclosed ' are not double quotation marks, and the
    # comparison that governs them is not this one.
    loose = tuple(
        sorted(
            text[marks[index][0]]
            for index, _role in unpaired
            if text[marks[index][0]] in '«»“”"'
        )
    )
    return pairs, loose


def _loose_dq_witness(text: str) -> int:
    """
    The loose " of a text the greedy scan cannot read,
    certified by the witness reading (see _witness_reading).

    The witness is the reader this module falls back to
    wherever the greedy scan cannot read a side — the
    degradation guard measures a text by it, the pair
    template is read by it — and a side the scan cannot
    read does not make that side's loose " vanish from the
    totals: the " the witness leaves unpaired are loose
    there as they are anywhere. The reading is taken on
    the re-reading's terms (see _witness_reading_pass):
    a backwards pair the re-reading completes over a
    run of ’ frames is completed here too, so a text
    is not measured by pairs its own decision reading
    completes as if they stood open — on "users’ old"
    the flat pass stacked a second " over the
    possessive and counted both marks loose, where
    the re-reading completes the pair and leaves none.
    """
    reading = _witness_reading(text, lenient=False, rereading=True)
    if reading is None:
        reading = _witness_reading(text, lenient=True, rereading=True)
    if reading is None:
        return 0
    return sum(1 for _index, role in reading[1] if role == '"')


def _unpaired_dq(
    source_loose: int,
    str2_naked: str,
    convert: Callable[[str], str],
) -> tuple[int, int]:
    """
    The loose " of each side of the pairing comparison.

    The source's count is certified by the caller — by the
    greedy scan (see quotepairing) when it can read the
    source, and by the witness reading when it cannot (see
    _loose_dq_witness): a side the scan cannot read does not
    zero its loose " out of the totals. The target must be
    read in the same terms as the source side, which is the
    converted text itself, whose own " the punctuation
    conversion has already rewired into the pairs it reads,
    while the target side is the text as it stands, whose
    kept " the scan leaves unpaired whenever an inner mark
    blocks them — the same " the conversion would have
    paired, counted loose on one side only. So the target is
    read through the same conversion before the scan
    certifies it: a " the conversion pairs is paired on both
    sides, and a " it leaves over is loose on both sides.
    Where the converted scan cannot read the target at all —
    a mark the conversion pairs, standing around an inner
    mark of another family, crosses it — the witness reading
    certifies the target on the same converted text, as it
    certifies the source: the scan's failure to read a side
    is no more a reason to zero that side here than there.
    The target's own scan does not stand
    in its place: read as it stands, the kept " count as
    loose exactly where the conversion would have paired
    them, which is the asymmetry this function exists to
    remove. Where the converted scan cannot read the target
    either, the witness reading certifies the target's
    loose " on the same converted text, as it certifies a
    source the scan cannot read (see _loose_dq_witness):
    a side the scan cannot read does not zero its loose "
    out of the totals on either side of the comparison.
    """
    target = quotepairing(convert(str2_naked))
    if target is None:
        return (source_loose, _loose_dq_witness(convert(str2_naked)))
    return (source_loose, target[1].count('"'))


def _degrades_to_counts(
    str1_naked: str,
    str2_naked: str,
    source_signatures: set[tuple[tuple[int, ...], tuple[str, ...]]] | None,
    target_signatures: set[tuple[tuple[int, ...], tuple[str, ...]]] | None,
) -> bool:
    """
    Whether the pairing comparison of the two texts degrades.

    The comparison degrades to the base counts when the
    signature layer can read neither side within the budget
    and both sides are degradable (see _degradable): the
    explosion came from well-formed density on both sides, so
    the counts the base check judged by are what remains —
    the same fallback _pairing_verdict makes for its own
    condition. A side the layer can read is judged by the full
    comparison instead: the totals are that side's own, and
    they judge a target that deletes the readable side's
    marks wholesale, fabricates pairs over them, or renders
    them in another family, where the readable side's density
    is no excuse — density is the only thing degradation
    excuses, and only where it is total.
    """
    if source_signatures is None and target_signatures is None:
        return _degradable(str1_naked) and _degradable(str2_naked)
    return False


def _pairing_verdict(
    source_signatures: set[tuple[tuple[int, ...], tuple[str, ...]]] | None,
    target_signatures: set[tuple[tuple[int, ...], tuple[str, ...]]] | None,
    str1_naked: str,
    str2_naked: str,
) -> bool:
    r"""
    Whether the target's marks admit the source's pairing structure.

    Both sides are read with their whole space of pairing readings
    (see _pairing_signatures); the comparison holds when one
    reading of the target has the signature of one reading of the
    source, the source's readings including the repairs of its own
    mismatched leftovers. The roles of ASCII double quotes the
    greedy scan leaves unpaired take no part in the signatures:
    an unpaired " belongs to the double-quoting structure, not to
    this one, and counting it here would judge single quoting by
    a mark it does not govern — a " that pairs counts through the
    depths, like any other pair. A side too ambiguous to enumerate
    within the budget degrades the comparison to the counts this
    check judged by before the pairing comparison existed — the
    counts of ', '' and \' after punctuation translation, which
    were the base check's whole verdict — applied to both sides
    alike, but only when every side that blew the budget is
    degradable (see _degradable): the explosion must come from
    well-formed density, never from crossed marks. The pairing
    layer is strictness added over that behaviour, so where it
    cannot decide and the text is well-formed, the earlier
    behaviour is what remains; the comparison never falls back to
    a third reading of the marks, such as the greedy scan's own.
    """
    if source_signatures is None or target_signatures is None:
        blown = [
            text
            for text, signatures in (
                (str1_naked, source_signatures),
                (str2_naked, target_signatures),
            )
            if signatures is None
        ]
        if not all(_degradable(text) for text in blown):
            return False
        return helpers.countsmatch(str1_naked, str2_naked, ("'", "''", "\\'"))

    def projected(
        signatures: set[tuple[tuple[int, ...], tuple[str, ...]]],
    ) -> set[tuple[tuple[int, ...], tuple[str, ...]]]:
        return {
            (depths, tuple(role for role in roles if role != '"'))
            for depths, roles in signatures
        }

    return not projected(source_signatures).isdisjoint(projected(target_signatures))


def guillemets_created(before: str, convert: Callable[[str], str]) -> bool:
    """
    Whether converting before creates guillemets from single quotes.

    The conversion is rerun with the double quotes neutralized —
    ", “ and ” replaced by a placeholder that is no quotation
    mark at all — so the only guillemets it can create are the
    ones it creates from ' and `: a « that came from a double
    quote does not announce the single-quote comparison. The
    placeholder cannot change the singles conversion: it is not
    a quote, not whitespace and not '=', the only character the
    conversion's attribute protection reads, and it leaves the
    counts of ' and ` untouched, which are all the singles
    conversion reads.
    """
    neutral = (
        before.replace('"', "\ue000").replace("“", "\ue000").replace("”", "\ue000")
    )
    after = convert(neutral)
    return after.count("«") > before.count("«") or after.count("»") > before.count("»")


# An XML comment, on the terms filterxml itself uses in tags.py:
# a comment ends at the first closing delimiter and cannot
# contain '--', and a span that starts a comment but is not one
# (<!-- 'a' --->) is stripped by the declaration alternative,
# which ends it at the first '>'.
_xmlcomment_re = re.compile(r"<!--(?:[^-]|-(?!-))*-->|<!--[^>]*>")

# The gate's own reading of an attribute assignment, on
# tags.py's terms with a derivation of its own: XML and
# HTML have no backslash escaping, so a quoted value ends
# at the next quote of its kind and a backslash inside it
# is an ordinary character. The escaped-quote reading the
# gate used before erred both ways: it ate the closing
# quote after a literal backslash (title="C:\") as an
# escape, so the value swallowed the assignment after it,
# and it never matched a value delimited in the escaped
# style some producers write outside real XML
# (title=\"...\"), so that value's contents stood in the
# gate text and announced a conversion the text never
# underwent. A value is read by a scan, not a pattern: a
# plain value ends at its next quote; a value the
# backslash delimits on both sides is read with its
# escapes, for there the backslash does delimit; and a
# plain value whose closing quote a backslash precedes
# is re-read with its escapes after all when what
# follows the early close is no continuation of the tag
# — the text the plain reading leaves standing is the
# rest of that one value, not another assignment. Each
# scan moves forward through the span, so the gate
# stays linear in the tag's length.
_gate_head_re = re.compile(r"""\s([^\s/<>=!?"']+)\s*=\s*""")


def _scan_gate_value(
    span: str,
    start: int,
    allow_rescue: bool = True,
    memo: dict[int, bool] | None = None,
) -> tuple[int, str] | None:
    # The quoted value at start in a tag span: the offset
    # just past it and its neutralized form — delimiters
    # kept, contents replaced by a single letter, for the
    # delimiters are what the punctuation conversion
    # reads and nothing a value happens to hold may
    # announce a guillemet the conversion never made
    # from it — or None when no quoted value stands there.
    n = len(span)
    if start + 1 < n and span[start] == "\\" and span[start + 1] in "\"'":
        quote = span[start + 1]
        i = start + 2
        while i < n:
            if span[i] == "\\" and i + 1 < n and span[i + 1] == quote:
                body = span[start + 2 : i]
                return i + 2, "\\" + quote + ("x" if body else "") + "\\" + quote
            i += 2 if span[i] == "\\" else 1
        return None
    if start < n and span[start] in "\"'":
        quote = span[start]
        close = span.find(quote, start + 1)
        if close < 0:
            return None
        backslashes = 0
        i = close - 1
        while i > start and span[i] == "\\":
            backslashes += 1
            i -= 1
        if (
            allow_rescue
            and backslashes % 2 == 1
            and not _gate_remainder_parses(span, close + 1, memo)
        ):
            i = start + 1
            while i < n:
                if span[i] == "\\":
                    i += 2
                elif span[i] == quote:
                    body = span[start + 1 : i]
                    return i + 1, quote + ("x" if body else "") + quote
                else:
                    i += 1
        body = span[start + 1 : close]
        return close + 1, quote + ("x" if body else "") + quote
    return None


_gate_attr_name_re = re.compile(r"""[^\s/<>=!?"']+""")


def _gate_value_ends(span: str, start: int) -> list[int] | None:
    # The offsets at which the value at start in a tag
    # span may end, or None when no value stands there.
    # A value delimited in the escaped style, or a plain
    # quoted value whose closing quote is preceded by an
    # even count of backslashes, ends at one offset. A
    # plain quoted value whose closing quote is preceded
    # by an odd count is ambiguous — the backslash is
    # literal and the value ends at that quote, or it
    # escapes the quote and the value ends at the next
    # unescaped one — and both ends are returned: the
    # question of which reading the tag takes is the
    # remainder's, answered by whether the rest of the
    # tag parses under either (see _gate_remainder_parses).
    n = len(span)
    if start + 1 < n and span[start] == "\\" and span[start + 1] in "\"'":
        quote = span[start + 1]
        i = start + 2
        while i < n:
            if span[i] == "\\" and i + 1 < n and span[i + 1] == quote:
                return [i + 2]
            i += 2 if span[i] == "\\" else 1
        return None
    if start < n and span[start] in "\"'":
        quote = span[start]
        close = span.find(quote, start + 1)
        if close < 0:
            return None
        backslashes = 0
        i = close - 1
        while i > start and span[i] == "\\":
            backslashes += 1
            i -= 1
        if backslashes % 2 == 0:
            return [close + 1]
        ends = [close + 1]
        i = start + 1
        while i < n:
            if span[i] == "\\":
                i += 2
            elif span[i] == quote:
                ends.append(i + 1)
                break
            else:
                i += 1
        return ends
    return None


def _gate_parse_step(span: str, start: int) -> tuple[str, bool | list[int]]:
    # One step of the remainder question (see
    # _gate_remainder_parses): ("value", b) when the
    # answer from start is b outright — the tag's end
    # stands here, or no attribute does — and
    # ("conts", offsets) when the answer is the answer
    # from any of the offsets one attribute read here
    # may end at, each past start, so the question is
    # monotone in the offset. An attribute is a name,
    # with or without a value: a boolean attribute is
    # the name alone, and a value is quoted, delimited
    # in the escaped style, or a bare run of characters
    # up to whitespace, a quote, or the tag's end —
    # the grammar of attributes as tags carry them,
    # not only the quoted assignments the first
    # version read. A backslash begins the escaped
    # style only before a quote; before anything else
    # it is a character of the bare run.
    n = len(span)
    i = start
    while i < n and span[i].isspace():
        i += 1
    if i >= n or span[i] == ">" or span[i : i + 2] == "/>":
        return "value", True
    name = _gate_attr_name_re.match(span, i)
    if name is None:
        return "value", False
    k = name.end()
    while k < n and span[k].isspace():
        k += 1
    if k >= n or span[k] != "=":
        return "conts", [name.end()]
    k += 1
    while k < n and span[k].isspace():
        k += 1
    if k >= n:
        return "value", False
    if (span[k] == "\\" and k + 1 < n and span[k + 1] in "\"'") or span[k] in "\"'":
        # A backslash opens the escaped style of value
        # only where a quote follows it: a value that
        # merely begins with a backslash (dir=\tmp) is
        # the bare run below, and routing it to the
        # quoted reader — which finds no quote after
        # the backslash and answers that no value
        # stands there — breaks the question on an
        # ordinary attribute.
        ends = _gate_value_ends(span, k)
        if ends is None:
            return "value", False
        return "conts", ends
    v = k
    while v < n and not span[v].isspace() and span[v] not in ">\"'<":
        # The bare run ends at a quote as it ends at
        # whitespace and at the tag's end: a quote is
        # no character of an unquoted value, and a run
        # that swallowed one would read a value's
        # closing quote as its own characters and
        # answer for a remainder that never stood.
        v += 1
    if v == k:
        return "value", False
    return "conts", [v]


def _gate_remainder_parses(
    span: str, start: int, memo: dict[int, bool] | None = None
) -> bool:
    # Whether the rest of a tag span from start reads
    # as the tag's continuation: further attributes,
    # then the tag's end. The answer from an offset
    # depends only on the answers from strictly larger
    # offsets — one attribute read, then the same
    # question past it — so the answers are computed
    # once per offset and kept in the memo the whole
    # span shares: a tag of k attributes whose values
    # each ask the question is answered in O(len(span)),
    # where asking it afresh per attribute re-scanned
    # the rest of the tag every time and cost Θ(k²).
    # The computation is an explicit stack over the
    # offsets, not a recursion, for a long tag's chain
    # of questions is as long as the tag.
    if memo is None:
        memo = {}
    if start in memo:
        return memo[start]
    stack = [start]
    while stack:
        offset = stack[-1]
        if offset in memo:
            stack.pop()
            continue
        kind, payload = _gate_parse_step(span, offset)
        if kind == "value":
            memo[offset] = bool(payload)
            stack.pop()
            continue
        conts = payload
        assert isinstance(conts, list)
        if any(memo.get(cont) for cont in conts):
            memo[offset] = True
            stack.pop()
            continue
        pending = [cont for cont in conts if cont not in memo]
        if not pending:
            memo[offset] = False
            stack.pop()
            continue
        stack.extend(pending)
    return memo[start]


def _neutralize_tag_span(span: str) -> str:
    # A tag span with the contents of its quoted
    # attribute values replaced: the assignments are
    # scanned in order, a neutralized value is never
    # rescanned, and a quote that delimits no value is
    # left standing, on tags.py's own terms.
    out: list[str] = []
    i = 0
    n = len(span)
    memo: dict[int, bool] = {}
    while i < n:
        head = _gate_head_re.match(span, i)
        if head is not None:
            scanned = _scan_gate_value(span, head.end(), memo=memo)
            if scanned is not None:
                end, neutral = scanned
                out.extend((span[i : head.end()], neutral))
                i = end
                continue
        out.append(span[i])
        i += 1
    return "".join(out)


def _guillemet_gate_text(source: str) -> str:
    """
    The text the guillemet-branch gate reads the source's
    conversion off: the source with its markup neutralized
    on filterxml's own terms, so a quote that is markup
    cannot announce the comparison.

    Comments are stripped whole, as they always were, and
    so are declarations, CDATA sections and processing
    instructions, which hold no attributes: their quotes
    are text filterxml removes on both sides, and the
    plain count reads them as the base does — converted
    where they pair — either way. A tag stays, but with
    the contents of its quoted attribute values replaced:
    what the comparison can be affected by in a tag is
    the quotes that delimit its values — the spaced
    attribute whose quotes the conversion turns into
    guillemets, defeating its own protection — never the
    quotes a value happens to hold (the 'fine' inside a
    double-quoted title), which filterxml strips with
    the tag on both sides. A quote in a tag's span that
    delimits no value is left standing, on tags.py's own
    terms: it is text that merely looks like markup, and
    the checks are meant to see it.
    """

    def neutralize(match: re.Match[str]) -> str:
        span = match.group(0)
        if span.startswith(("<!", "<?")):
            return ""
        return _neutralize_tag_span(span)

    return tag_re.sub(neutralize, _xmlcomment_re.sub("", source))


class StandardChecker(TranslationChecker):
    """The basic test suite for source -> target translations."""

    @extraction
    def untranslated(self, str1: str, str2: str) -> bool:
        """
        Checks whether a string has been translated at all.

        This check is really only useful if you want to extract untranslated
        strings so that they can be translated independently of the main work.
        """
        str2 = prefilters.removekdecomments(str2)

        return not (len(str1.strip()) > 0 and len(str2) == 0)

    @functional
    def unchanged(self, str1: str, str2: str) -> bool:
        """
        Checks whether a translation is basically identical to the original
        string.

        This checks to see if the translation isn’t just a copy of the English
        original. Sometimes, this is what you want, but other times you will
        detect words that should have been translated.
        """
        str1 = self.filteraccelerators(self.removevariables(str1)).strip()
        str2 = self.filteraccelerators(self.removevariables(str2)).strip()

        if len(str1) < 2:
            return True

        # If the whole string is upperase, or nothing in the string can go
        # towards uppercase, let's assume there is nothing translatable
        # TODO: reconsider
        if (str1.isupper() or str1.upper() == str1) and str1 == str2:
            return True

        if self.config.notranslatewords:
            words1 = str1.split()
            if len(words1) == 1 and [
                word for word in words1 if word in self.config.notranslatewords
            ]:
                # currently equivalent to:
                #   if len(words1) == 1 and words1[0] in self.config.notranslatewords:
                # why do we only test for one notranslate word?
                return True

        # we could also check for things like str1.isnumeric(), but the test
        # above (str1.upper() == str1) makes this unnecessary
        if str1.lower() == str2.lower():
            raise FilterFailure("Consider translating")

        return True

    @functional
    def blank(self, str1: str, str2: str) -> bool:
        """
        Checks whether a translation is totally blank.

        This will check to see if a translation has inadvertently been
        translated as blank i.e. as spaces. This is different from untranslated
        which is completely empty. This test is useful in that if something is
        translated as "  " it will appear to most tools as if it is translated.
        """
        len1 = len(str1.strip())
        len2 = len(str2.strip())

        if len1 > 0 and len(str2) != 0 and len2 == 0:
            raise FilterFailure("Translation is empty")
        return True

    @functional
    def short(self, str1: str, str2: str) -> bool:
        """
        Checks whether a translation is much shorter than the original
        string.

        This is most useful in the special case where the translation is 1
        characters long while the source text is multiple characters long.
        Otherwise, we use a general ratio that will catch very big differences
        but is set conservatively to limit the number of false positives.
        """
        len1 = len(str1.strip())
        len2 = len(str2.strip())

        if ((len1 > 0) and (0 < len2 < (len1 * 0.1))) or ((len1 > 1) and (len2 == 1)):
            raise FilterFailure("The translation is much shorter than the original")
        return True

    @functional
    def long(self, str1: str, str2: str) -> bool:
        """
        Checks whether a translation is much longer than the original
        string.

        This is most useful in the special case where the translation is
        multiple characters long while the source text is only 1 character
        long. Otherwise, we use a general ratio that will catch very big
        differences but is set conservatively to limit the number of false
        positives.
        """
        len1 = len(str1.strip())
        len2 = len(str2.strip())

        if ((len1 > 0) and (0 < len1 < (len2 * 0.1))) or ((len1 == 1) and (len2 > 1)):
            raise FilterFailure("The translation is much longer than the original")
        return True

    @critical
    def escapes(self, str1: str, str2: str) -> bool:
        r"""
        Checks whether escaping is consistent between the two strings.

        Checks escapes such as ``\\n`` ``\u0000`` to ensure that if they exist
        in the original string you also have them in the translation.
        """
        if not helpers.countsmatch(str1, str2, ("\\", "\\\\")):
            escapes1 = ", ".join(f"'{word}'" for word in str1.split() if "\\" in word)
            escapes2 = ", ".join(f"'{word}'" for word in str2.split() if "\\" in word)

            raise SeriousFilterFailure(
                f"Escapes in original ({escapes1}) don't match "
                f"escapes in translation ({escapes2})"
            )
        return True

    @critical
    def newlines(self, str1: str, str2: str) -> bool:
        r"""
        Checks whether newlines are consistent between the two strings.

        Counts the number of ``\\n`` newlines (and variants such as ``\\r\\n``)
        and reports and error if they differ.
        """
        if not helpers.countsmatch(str1, str2, ("\n", "\r")):
            raise FilterFailure("Different line endings")

        if str1.endswith("\n") and not str2.endswith("\n"):
            raise FilterFailure("Newlines different at end")

        if str1.startswith("\n") and not str2.startswith("\n"):
            raise FilterFailure("Newlines different at beginning")

        return True

    @critical
    def tabs(self, str1: str, str2: str) -> bool:
        r"""
        Checks whether tabs are consistent between the two strings.

        Counts the number of ``\\t`` tab markers and reports an error if they
        differ.
        """
        if not helpers.countmatch(str1, str2, "\t"):
            raise SeriousFilterFailure("Different tabs")
        return True

    @cosmetic
    def singlequoting(self, str1: str, str2: str) -> bool:
        """
        Checks whether singlequoting is consistent between the two strings.

        The same as doublequoting but checks for the ``'`` character. Because
        this is used in contractions like it's and in possessive forms like
        user's, this test can output spurious errors if your language doesn't
        use such forms. If a quote appears at the end of a sentence in the
        translation, i.e. ``'.``, this might not be detected properly by the
        check.
        """
        str1 = self.filterwordswithpunctuation(
            self.filteraccelerators(self.filtervariables(str1))
        )
        # Keep the text before punctuation translation: for some
        # languages punctranslate() turns single quotes into guillemets,
        # which erases the difference between single and double quotes.
        source = str1
        str1 = self.config.lang.punctranslate(str1)

        str2 = self.filterwordswithpunctuation(
            self.filteraccelerators(self.filtervariables(str2))
        )

        # Judge the guillemet comparison below on the text with markup
        # stripped, as doublequoting() does: quotes inside tag
        # attributes are not quotation marks and must not be counted
        # on either side. The stripped view of the converted source is
        # made by converting the stripped text, not by stripping the
        # converted text: the conversion can turn attribute quotes
        # into guillemets (e.g. <a href = 'http'>, where the spaces
        # defeat its attribute protection), and a converted value
        # holding '>' would then break the tag match and leak the
        # rest of the value into the text as if it were a quotation
        # mark. The comparison is needed whenever punctuation
        # translation created guillemets from single quotes the
        # comparison can be affected by: in the stripped text, or
        # in the source read with its markup neutralized (see
        # _guillemet_gate_text) — but an attribute quote only
        # makes the plain count below unusable when
        # the translation kept the attribute's quotes as single
        # quotes, since the converted source no longer counts
        # them while the translation still does; when the
        # translation dropped the markup instead, the plain
        # count reads both sides as they stand and stays the
        # verdict, as it was before the comparison existed. A
        # quote inside markup the gate neutralizes — a comment,
        # a CDATA section, an attribute value's contents —
        # does not trigger it either way: that markup is
        # stripped with its quotes, and letting it trigger the
        # comparison would judge the translation
        # by marks the comparison itself never counts. Markup
        # is neutralized for this comparison only: outside
        # it, the plain count below judges the text as it stands,
        # comment quotes included, exactly as it did before the
        # comparison existed. And the guillemets must have been
        # created from single quotes: a « the conversion made from
        # a double quote belongs to doublequoting's comparison,
        # and letting it trigger this one would judge single
        # quoting by marks it does not govern.
        stripped = self.filterxml(source)
        # The gate is settled before the naked texts are made:
        # each of them costs a full reading of the marks, and
        # the comparison below is the only place that reads
        # them, so a text the gate refuses must not pay for
        # them — the default checker among them, where the
        # comparison never runs. The gate's detection does
        # not filter the converted text either:
        # filtercurlyapostrophes() only removes ’ characters,
        # which cannot change the counts of « and » the
        # detection compares, so the conversion alone
        # decides it.
        if (
            guillemets_created(
                _guillemet_gate_text(source), self.config.lang.punctranslate
            )
            and str2.count("'") > self.filterxml(str2).count("'")
        ) or guillemets_created(stripped, self.config.lang.punctranslate):
            source_naked = filtercurlyapostrophes(stripped)
            str1_naked = filtercurlyapostrophes(
                self.config.lang.punctranslate(stripped)
            )
            # The single quotes in the source became guillemets, so a
            # translation using double quotes instead has the same
            # number of single quotes as the converted source (none)
            # and the plain count below cannot spot the change. Compare
            # the whole quoting family instead, in the terms the
            # conversion itself uses: punctranslate() turns paired ',
            # " and “” into «», so a translation may render a
            # converted pair with any of the typographic marks («»,
            # “” or ‘’) or keep the double quotes the source had.
            # What it may not do is change the number of quotation
            # marks or their balance of opening and closing marks,
            # keep single quotes the conversion removed, or
            # introduce ASCII double quotes the source did not have.
            # A double quote the greedy scan leaves unpaired is not
            # part of this structure — doublequoting judges it — so
            # it counts neither in the total of marks nor among the
            # unpaired roles of the pairing comparison.
            # Escaped and doubled apostrophes are left untouched by
            # the conversion, so their counts must match as well, as
            # they do in the plain comparison below.
            # The counts and the balance in the comparison below are
            # not enough on their own: an opening mark of one family
            # and a closing mark of another add up and balance out
            # (‘File»), so the target's marks must also pair up with
            # the same structure as the converted source: the same
            # pairs, nested the same way, and the same roles left
            # unpaired (an unclosed opening in the source may be an
            # unclosed opening of another family in the target). A
            # source whose own marks cross is judged by the counts
            # alone, as before.
            # The pairing comparison also admits the target whose
            # marks only scan differently because a mark was read
            # as a closer where it can open a backwards pair: the
            # two readings are the same quotation structure (see
            # _pairing_verdict), whether the difference is a pair
            # nested in the mirror direction or two half pairs the
            # source left over that the target renders paired.
            str2_naked = filtercurlyapostrophes(self.filterxml(str2))
            # When the pairing layer can read neither side and
            # both sides are degradable, the pairing comparison —
            # the totals and the pairing condition below — falls
            # back to the base counts, the same fallback
            # _pairing_verdict makes for its own condition. The
            # single-quote counts, the opening/closing balance
            # and the double-quote bound are not part of that
            # comparison: the counts are the base's own, the
            # balance is this branch's invariant, and the bound
            # is read off the unconverted source and the target
            # as they stand, never off the pairing layer — so
            # all three stand whether the layer degrades or not,
            # and a side the layer can read is judged by the
            # whole comparison, totals included.
            source_signatures = _pairing_signatures(str1_naked, repair=True)
            target_signatures = _pairing_signatures(str2_naked, repair=False)
            degraded = _degrades_to_counts(
                str1_naked, str2_naked, source_signatures, target_signatures
            )
            source_pairing = quotepairing(str1_naked)
            target_pairing = quotepairing(str2_naked)
            # The unpaired " of a side are that side's own
            # reader's to certify, read in the conversion's own
            # terms on both sides (see _unpaired_dq): the
            # source's by the greedy scan when it can read the
            # source and by the witness reading when it cannot
            # — a scan that cannot read a side does not zero
            # that side's loose " out of the totals — and the
            # target's by the same scan through the conversion,
            # since a target that keeps the source's " must be
            # scanned as the conversion reads them, not as they
            # stand.
            if source_pairing is not None:
                source_loose = source_pairing[1].count('"')
            else:
                source_loose = _loose_dq_witness(str1_naked)
            unpaired_dq = _unpaired_dq(
                source_loose,
                str2_naked,
                self.config.lang.punctranslate,
            )
            if (
                helpers.countmatch(str1_naked, str2_naked, "'")
                and helpers.countsmatch(str1_naked, str2_naked, ("''", "\\'"))
                and sum(str1_naked.count(mark) for mark in openingmarks)
                - sum(str1_naked.count(mark) for mark in closingmarks)
                == sum(str2_naked.count(mark) for mark in openingmarks)
                - sum(str2_naked.count(mark) for mark in closingmarks)
                and str2_naked.count('"') <= source_naked.count('"')
                and (
                    degraded
                    or (
                        sum(str1_naked.count(mark) for mark in quotationmarks)
                        - unpaired_dq[0]
                        == sum(str2_naked.count(mark) for mark in quotationmarks)
                        - unpaired_dq[1]
                        and (
                            source_pairing is None
                            or target_pairing == source_pairing
                            or _pairing_verdict(
                                source_signatures,
                                target_signatures,
                                str1_naked,
                                str2_naked,
                            )
                        )
                    )
                )
            ):
                return True
            raise FilterFailure("Different quotation marks")

        if helpers.countsmatch(str1, str2, ("'", "''", "\\'")):
            return True
        raise FilterFailure("Different quotation marks")

    @cosmetic
    def doublequoting(self, str1: str, str2: str) -> bool:
        """
        Checks whether doublequoting is consistent between the two strings.

        Checks on double quotes ``"`` to ensure that you have the same number
        in both the original and the translated string. This tests takes into
        account that several languages use different quoting characters, and
        will test for them instead.
        """
        str1 = self.filteraccelerators(self.filtervariables(str1))
        str1 = self.filterxml(str1)
        # Keep the text before punctuation translation: for some
        # languages punctranslate() turns single quotes into guillemets,
        # which erases the difference between single and double quotes.
        source = str1
        str1 = self.config.lang.punctranslate(str1)

        str2 = self.filteraccelerators(self.filtervariables(str2))
        str2 = self.filterxml(str2)

        # Judge the bypass on the same apostrophe-filtered text that
        # singlequoting() uses: punctranslate() turns contraction
        # apostrophes (It's, user's) into guillemets, and counting
        # those would let a translation that drops the real guillemets
        # slip past this check.
        guard_source = self.filterwordswithpunctuation(source)
        guard_str1 = self.config.lang.punctranslate(guard_source)
        if (
            '"' not in source
            and "“" not in source
            and "”" not in source
            and (
                guard_str1.count("«") > guard_source.count("«")
                or guard_str1.count("»") > guard_source.count("»")
            )
        ):
            # The source has no double quotes, so the guillemets the
            # conversion created came from single quotes. Those are
            # not double quoting: singlequoting() is the check that
            # judges them, and this check abstains over them — a
            # created pair may be rendered in whatever family, or
            # dropped. But the pairs the source already had, of
            # whatever family and direction, are this check's own,
            # and the created ones may not mask them: read the
            # pairs of both sides (see _pair_template) and
            # attribute them. A pair whose wrapped text survives
            # in the target is that pair, wherever the translation
            # moved it: a pre-existing pair found over its own
            # text in another family is replaced, not rendered,
            # and a created pair found over its own text has taken
            # that rendering, leaving the pre-existing pair whose
            # place it took to find another — it finds none when
            # its own text stands bare. What the wrapped texts do
            # not identify, the families settle: each pre-existing
            # pair takes a pair of its own family, in whatever
            # order the clauses now stand, and a created pair
            # takes a rendering that is left. A fabricated pair
            # is left unattributed, a dropped or replaced
            # pre-existing pair finds no pair to take, and the
            # delegation covers dropping created pairs where
            # the companion comparison judges the drop — or,
            # where it degrades and cannot, where the dropped
            # pair's text still stands in the target as a bare
            # segment of its own: a pair whose text is gone, or
            # stands only inside a larger span, in the zone
            # where no other check sees it, is a deletion, not
            # a delegation.
            # The loose double marks
            # must be the source's own as well: a fabricated loose
            # mark is no rendering of anything, and a dropped one
            # is a mark lost. The counts of pre-existing
            # guillemets are kept as a floor, and the loose double
            # marks must balance as the converted source's do,
            # with double quotes in pairs.
            guard_str2 = self.filterwordswithpunctuation(str2)
            source_reading = _pair_template(guard_source)
            target_reading = _pair_template(guard_str2)
            attributed = source_reading is not None and target_reading is not None
            if attributed:
                source_template, source_loose = source_reading
                target_template, target_loose = target_reading
                # The source's ‘’ pairs take no part in the
                # attribution: they are singlequoting's pairs,
                # and their conservation is its comparison to
                # judge (see _pair_template). The target's ‘’
                # pairs stay in its template, as renderings a
                # created pair may take by its text, in the
                # anchor — a created pair rendered in that
                # family has been rendered — and as spares of
                # last resort in the phase below, and one no
                # created pair takes is singlequoting's to
                # judge as well, so it does not fail the
                # attribution below. But a ‘’ pair of the
                # target that is a source ‘’ pair's own
                # rendering — the same wrapped text, pair for
                # pair — is spoken for by that pair: it is a
                # pre-existing pair standing where it stood,
                # not a rendering of any created pair, and the
                # spare phase below may not spend it on a
                # created pair whose own text is nowhere in
                # it. Their keys are kept for that reservation
                # (source_single_keys, below): identified by
                # their text like every pair here, never by
                # searching one text inside another.
                source_pairs = source_template
                kept = [
                    old
                    for old, pair in enumerate(source_pairs)
                    if not (pair[0] in "‘’" and pair[1] in "‘’")
                ]
                source_template = tuple(source_pairs[old] for old in kept)
                single_renderings = {
                    index
                    for index, pair in enumerate(target_template)
                    if pair[0] in "‘’" and pair[1] in "‘’"
                }
                taken = [False] * len(target_template)

                def span_key(
                    text: str, start: int, end: int
                ) -> tuple[int, str, str, int, int] | None:
                    # The key a pair is looked up by: the length
                    # and the edges of the text it wraps, with
                    # the spaces a rendering puts just inside
                    # its own marks stripped from both ends —
                    # « doc » and «doc» wrap the same text. The
                    # span itself is not copied out: its bounds
                    # travel with the key for the fingerprint. A
                    # pair wrapping nothing (or only spaces) is
                    # identified by no text.
                    while start < end and text[start].isspace():
                        start += 1
                    while end > start and text[end - 1].isspace():
                        end -= 1
                    if start >= end:
                        return None
                    return (
                        end - start,
                        text[start : min(end, start + 32)],
                        text[max(start, end - 32) : end],
                        start,
                        end,
                    )

                all_source_keys = [
                    span_key(guard_source, start, end)
                    for _open, _close, start, end in source_pairs
                ]
                source_keys = [all_source_keys[old] for old in kept]
                target_keys = [
                    span_key(guard_str2, start, end)
                    for _open, _close, start, end in target_template
                ]
                # The fingerprints are built only when some
                # wrapped text of the source's stands in the
                # target at all: they are what tell two texts
                # that share a length and edges apart, and a
                # text wrapped by many pairs at once needs none
                # of them told apart one by one. They are built
                # over every pair of the source, the ‘’ pairs
                # included — a fingerprint is a span's own
                # content, the same however many spans are read
                # with it — and mapped back onto the pairs the
                # attribution reads. The gate that decides
                # whether to build them reads every pair of
                # the source as well: the reservation below
                # reads the ‘’ pairs' keys with their
                # fingerprints in them, so a ‘’ pair whose own
                # text stands nowhere in the target must not
                # leave the fingerprints unbuilt for want of a
                # kept pair sharing its shape — two ‘’ pairs
                # wrapping different texts of one shape would
                # then share one effective key, and a created
                # pair could take the rendering of the one
                # that was translated away.
                target_key_counts = Counter(
                    key[:3] for key in target_keys if key is not None
                )
                all_source_prints: dict[int, int] = {}
                target_prints: dict[int, int] = {}
                if any(
                    key is not None and target_key_counts[key[:3]]
                    for key in all_source_keys
                ):
                    for keys, text, prints in (
                        (all_source_keys, guard_source, all_source_prints),
                        (target_keys, guard_str2, target_prints),
                    ):
                        spans = [
                            (index, key[3], key[4])
                            for index, key in enumerate(keys)
                            if key is not None
                        ]
                        for (index, _start, _end), fingerprint in zip(
                            spans,
                            _span_fingerprints(
                                text, [(start, end) for _index, start, end in spans]
                            ),
                            strict=True,
                        ):
                            prints[index] = fingerprint
                source_prints: dict[int, int] = {
                    new: all_source_prints[old]
                    for new, old in enumerate(kept)
                    if old in all_source_prints
                }

                def effective_key(
                    keys: list[tuple[int, str, str, int, int] | None],
                    prints: dict[int, int],
                    index: int,
                ) -> tuple[int, str, str, int] | None:
                    key = keys[index]
                    if key is None:
                        return None
                    return (key[0], key[1], key[2], prints.get(index, 0))

                # The source's ‘’ pairs by the text they wrap:
                # the reservation the spare phase reads. A
                # target ‘’ pair whose key stands in this count
                # is a pre-existing pair's own rendering, one
                # for one, in template order; a ‘’ pair whose
                # key does not stand in it renders a created
                # pair, as the anchor already holds.
                source_single_keys: Counter[tuple[int, str, str, int] | None] = Counter(
                    effective_key(all_source_keys, all_source_prints, old)
                    for old, pair in enumerate(source_pairs)
                    if pair[0] in "‘’" and pair[1] in "‘’"
                )

                # The attribution's indexes, built once: the
                # target's pairs by the text they wrap and by
                # their family. Every later lookup — a pair's
                # anchor candidates, a family's pairs, the
                # spare renderings — is served from an index,
                # never by walking the template again: a bucket
                # hands out its pairs in template order,
                # skipping the ones already taken, and a count
                # per wrapped text says how many of its pairs
                # stand untaken, so a text wrapped by many
                # pairs costs no scan either.
                target_eff = [
                    effective_key(target_keys, target_prints, index)
                    for index in range(len(target_template))
                ]
                by_inner: dict[tuple[int, str, str, int], deque[int]] = {}
                untaken_with_inner: Counter[tuple[int, str, str, int]] = Counter()
                by_family: dict[tuple[str, str], deque[int]] = {}
                for index, target_pair in enumerate(target_template):
                    by_family.setdefault(target_pair[:2], deque()).append(index)
                    key = target_eff[index]
                    if key is not None:
                        by_inner.setdefault(key, deque()).append(index)
                        untaken_with_inner[key] += 1

                def take(index: int) -> None:
                    taken[index] = True
                    key = target_eff[index]
                    if key is not None:
                        untaken_with_inner[key] -= 1

                created = 0
                rendered_created = 0
                unanchored = []
                # The anchor settles pre-existing pairs before
                # created ones: when both wrap the same text,
                # a created pair may not spend the one rendering
                # the pre-existing pair is identified by and
                # leave it to fail — nor take it and leave a
                # replaced pre-existing pair looking rendered.
                anchor_order = [
                    index
                    for index, pair in enumerate(source_template)
                    if pair[:2] != ('"', '"')
                ] + [
                    index
                    for index, pair in enumerate(source_template)
                    if pair[:2] == ('"', '"')
                ]
                for index in anchor_order:
                    open_, close = source_template[index][:2]
                    match = None
                    key = effective_key(source_keys, source_prints, index)
                    if key is not None and untaken_with_inner[key] == 1:
                        bucket = by_inner[key]
                        while taken[bucket[0]]:
                            bucket.popleft()
                        match = bucket[0]
                    if match is None:
                        unanchored.append((index, open_, close))
                    elif (open_, close) == ('"', '"'):
                        created += 1
                        rendered_created += 1
                        take(match)
                    elif target_template[match][:2] == (open_, close):
                        take(match)
                    else:
                        attributed = False
                        break
                if attributed:
                    # The pairs no text identifies are settled
                    # pre-existing first: each takes a pair of
                    # its own family, in whatever order the
                    # clauses now stand. A created pair settles
                    # after them, out of what is left: dropping
                    # a created pair is the delegation, and a
                    # dropped pair takes nothing — it may not
                    # spend the one rendering a pre-existing
                    # pair needs and leave that pair to fail.
                    for _index, open_, close in unanchored:
                        if (open_, close) == ('"', '"'):
                            continue
                        bucket = by_family.get((open_, close))
                        match = None
                        if bucket is not None:
                            while bucket and taken[bucket[0]]:
                                bucket.popleft()
                            if bucket:
                                match = bucket[0]
                        if match is None:
                            attributed = False
                            break
                        take(match)
                unrendered_created: list[int] = []
                if attributed:
                    # A spare rendering is taken from the
                    # double families first: a ‘’ pair standing
                    # in the target may be a created pair's own
                    # rendering — a created pair rendered in
                    # that family has been rendered, as the
                    # anchor above already holds — but while a
                    # double-family rendering stands untaken
                    # beside it, the created pair takes that
                    # one, never the ‘’ pair: spent on the
                    # single family's pair, the double rendering
                    # would stand untaken and fail the
                    # attribution, though the translation
                    # rendered both. Only when no double-family
                    # spare stands does a created pair take a
                    # ‘’ pair as its spare, and then that pair
                    # is its rendering — unless the ‘’ pair is
                    # a pre-existing pair's own rendering, which
                    # no created pair may take at all (see the
                    # reservation below); a ‘’ pair no created
                    # pair takes is singlequoting's to judge.
                    # Each pass reads the taken marks off one
                    # monotone pointer, so the phase is linear
                    # in the template.
                    spare_from = 0
                    deferred_created: list[int] = []
                    for index, open_, close in unanchored:
                        if (open_, close) != ('"', '"'):
                            continue
                        created += 1
                        while spare_from < len(taken) and (
                            taken[spare_from] or spare_from in single_renderings
                        ):
                            spare_from += 1
                        if spare_from < len(taken):
                            take(spare_from)
                            rendered_created += 1
                        else:
                            deferred_created.append(index)
                    # The ‘’ pairs a deferred created pair may
                    # still take are the ones no pre-existing
                    # ‘’ pair of the source is rendered by:
                    # matched against source_single_keys one
                    # for one, in template order, the target
                    # ‘’ pairs that are a pre-existing pair's
                    # own rendering are reserved, and a created
                    # pair whose rendering is not among the
                    # rest goes unrendered — its drop is the
                    # delegation's to judge below, not a theft
                    # of a pair that was never its rendering.
                    single_reserved: set[int] = set()
                    if source_single_keys:
                        remaining_single = Counter(source_single_keys)
                        for index in sorted(single_renderings):
                            if taken[index]:
                                continue
                            key = target_eff[index]
                            if remaining_single[key] > 0:
                                remaining_single[key] -= 1
                                single_reserved.add(index)
                        # A pre-existing ‘’ pair whose wrapped
                        # text was translated past recognition
                        # is rendered by no target ‘’ pair
                        # verbatim — but its rendering is one
                        # of the standing ‘’ pairs all the
                        # same, by the family's own
                        # conservation: the pairs of a family
                        # are conserved between source and
                        # target, as the double-family pairs
                        # are in the multiset above, and a pair
                        # that was rendered is rendered in its
                        # family. So every pre-existing pair
                        # the verbatim pass above did not
                        # reserve a rendering for reserves one
                        # of the standing ‘’ pairs here — the
                        # earliest untaken and unreserved in
                        # template order: a created pair the
                        # translation deleted may not take a
                        # pre-existing pair's rendering in any
                        # language. A pair's shape — the
                        # length and edges of its text — is
                        # no identity and cancels nothing: for
                        # a text longer than the two edges its
                        # key keeps (32 characters at each
                        # end), the shape is shared by every
                        # text with those edges and that
                        # length, so a pair whose middle was
                        # translated carries the same shape as
                        # the pair that renders it while its
                        # key stands nowhere in the target —
                        # counting the shape as its rendering
                        # left that rendering unreserved for
                        # a deleted created pair to take. Only
                        # at 64 characters or fewer do the
                        # edges cover the whole span, and
                        # there the shape is the text, and the
                        # verbatim pass has already reserved
                        # every pair whose shape survives.
                        unmatched_shapes = sum(source_single_keys.values()) - len(
                            single_reserved
                        )
                        for index in sorted(single_renderings):
                            if unmatched_shapes <= 0:
                                break
                            if taken[index] or index in single_reserved:
                                continue
                            single_reserved.add(index)
                            unmatched_shapes -= 1
                    spare_from = 0
                    for index in deferred_created:
                        while spare_from < len(taken) and (
                            taken[spare_from] or spare_from in single_reserved
                        ):
                            spare_from += 1
                        if spare_from < len(taken):
                            take(spare_from)
                            rendered_created += 1
                        else:
                            unrendered_created.append(index)
                if attributed and unrendered_created:
                    # The delegation needs a judge. Where the
                    # companion comparison still reads a side,
                    # it judges a dropped created pair itself —
                    # its totals and signatures reject the drop
                    # — and the delegation stands at any
                    # fraction. Where the companion comparison
                    # degrades, read as singlequoting reads
                    # them, its verdict is the base counts,
                    # which are blind to a dropped pair, and
                    # the base's doublequoting counts — the
                    # only other sight either check had on the
                    # drop, and what this bypass replaced —
                    # rejected every drop whose marks they
                    # counted. So in that zone the delegation
                    # covers only a created pair whose wrapped
                    # text still stands in the target as a bare
                    # segment of its own — the whole of a span
                    # outside every pair, standing where a
                    # rendering of the pair would have stood as
                    # a segment: the pair's quoting is the
                    # companion's to judge, and its text is
                    # present to be judged. A word that stands
                    # only as part of a larger bare span — ten
                    # dropped words in one tail span, two
                    # sharing one gap — has lost its segment,
                    # as a word standing inside a rendered pair
                    # has, and a pair that wraps nothing but
                    # whitespace has no text to stand as one:
                    # the drop is a deletion no check judges,
                    # at any fraction — one of fifteen as much
                    # as half of twenty — and the attribution
                    # fails it. The segments are read off the
                    # target's bare spans, the parts outside
                    # every pair's marks, keyed as the pairs
                    # themselves are keyed — by the length, the
                    # edges and the fingerprint of the text
                    # they hold, never by searching one text
                    # inside another: the spans partition the
                    # text, so keying them costs the text once,
                    # and each unrendered pair consumes one
                    # segment carrying its key. The fingerprint
                    # is part of that identity whenever this
                    # rule runs, on both sides: a segment whose
                    # middle changed under the same length and
                    # edges is not the pair's text, whether or
                    # not any wrapped text survived to make the
                    # attribution build fingerprints of its own.
                    # And the coverage has a ceiling: a drop
                    # count at or past the rendered count is a
                    # deletion however the drops are interleaved
                    # — the gaps a word stands alone in are the
                    # gaps the drops themselves made, and
                    # standing in them is no evidence the pair
                    # was delegated. One of fifteen still stands
                    # (1 < 14), eight of fifteen rendered still
                    # delegates (7 < 8), and seven of fifteen
                    # rendered (8 ≥ 7), ten of twenty (10 ≥ 10)
                    # and fifty of a hundred (50 ≥ 50) do not.
                    companion_source = filtercurlyapostrophes(
                        self.config.lang.punctranslate(guard_source)
                    )
                    companion_target = filtercurlyapostrophes(guard_str2)
                    if _degrades_to_counts(
                        companion_source,
                        companion_target,
                        _pairing_signatures(companion_source, repair=True),
                        _pairing_signatures(companion_target, repair=False),
                    ):
                        if len(unrendered_created) >= rendered_created:
                            attributed = False
                        else:
                            covered = sorted(
                                (start - 1, end + 1)
                                for _open, _close, start, end in target_template
                            )
                            bare_spans = []
                            covered_until = 0
                            for span_start, span_end in covered:
                                if span_start > covered_until:
                                    bare_spans.append((covered_until, span_start))
                                covered_until = max(covered_until, span_end)
                            bare_spans.append((covered_until, len(guard_str2)))
                            needed = {
                                key[:3]
                                for index in unrendered_created
                                if (key := source_keys[index]) is not None
                            }
                            bare_keys = [
                                span_key(guard_str2, start, end)
                                for start, end in bare_spans
                            ]
                            # The fingerprints of the pairs and
                            # the segments this rule compares,
                            # built for it whether or not the
                            # attribution built its own: the
                            # identity a segment is judged by
                            # does not depend on what some other
                            # pass happened to need.
                            segment_prints = dict(source_prints)
                            unprinted = [
                                (index, (key[3], key[4]))
                                for index in unrendered_created
                                if (key := source_keys[index]) is not None
                                and index not in segment_prints
                            ]
                            for (index, _span), fingerprint in zip(
                                unprinted,
                                _span_fingerprints(
                                    guard_source,
                                    [span for _index, span in unprinted],
                                ),
                                strict=True,
                            ):
                                segment_prints[index] = fingerprint
                            bare_prints: dict[int, int] = {}
                            fingerprinted = [
                                (slot, (key[3], key[4]))
                                for slot, key in enumerate(bare_keys)
                                if key is not None and key[:3] in needed
                            ]
                            for (slot, _span), fingerprint in zip(
                                fingerprinted,
                                _span_fingerprints(
                                    guard_str2,
                                    [span for _slot, span in fingerprinted],
                                ),
                                strict=True,
                            ):
                                bare_prints[slot] = fingerprint
                            segments: Counter[tuple[int, str, str, int]] = Counter()
                            for slot, key in enumerate(bare_keys):
                                if key is None:
                                    continue
                                segments[
                                    key[0], key[1], key[2], bare_prints.get(slot, 0)
                                ] += 1
                            for index in unrendered_created:
                                key = effective_key(source_keys, segment_prints, index)
                                if key is None or not segments[key]:
                                    attributed = False
                                    break
                                segments[key] -= 1
                attributed = (
                    attributed
                    and all(
                        taken[index] or index in single_renderings
                        for index in range(len(taken))
                    )
                    and not (
                        created > 1 and created - rendered_created > rendered_created
                    )
                    and source_loose == target_loose
                )
            if (
                attributed
                and str2.count("«") >= source.count("«")
                and str2.count("»") >= source.count("»")
                and str2.count("«")
                + str2.count("“")
                - str2.count("»")
                - str2.count("”")
                == guard_str1.count("«") - guard_str1.count("»")
                and str2.count('"') % 2 == 0
            ):
                return True
            raise FilterFailure("Different quotation marks")

        if helpers.countsmatch(str1, str2, ('"', '""', '\\"', "«", "»", "“", "”")):
            return True
        raise FilterFailure("Different quotation marks")

    @cosmetic
    def doublespacing(self, str1: str, str2: str) -> bool:
        """
        Checks for bad double-spaces by comparing to original.

        This will identify if you have [space][space] in when you don't have it
        in the original or it appears in the original but not in your
        translation. Some of these are spurious and how you correct them
        depends on the conventions of your language.
        """
        str1 = self.filteraccelerators(str1)
        str2 = self.filteraccelerators(str2)

        if helpers.countmatch(str1, str2, "  "):
            return True
        raise FilterFailure("Different use of double spaces")

    @cosmetic
    def puncspacing(self, str1: str, str2: str) -> bool:
        """
        Checks for bad spacing after punctuation.

        In the case of [full-stop][space] in the original, this test checks
        that your translation does not remove the space. It checks also for
        [comma], [colon], etc.

        Some languages don't use spaces after common punctuation marks,
        especially where full-width punctuation marks are used. This check will
        take that into account.
        """
        # Convert all nbsp to space, and just check spaces. Useful intermediate
        # step to stricter nbsp checking?
        str1 = self.filteraccelerators(self.filtervariables(str1))
        str1 = self.config.lang.punctranslate(str1)
        str1 = str1.replace("\u00a0", " ")

        if str1.find(" ") == -1:
            return True

        str2 = self.filteraccelerators(self.filtervariables(str2))
        # Substitute: nbsp
        str2 = str2.replace("\u00a0", " ")
        # Strip: Bidi markers and ZW* chars
        str2 = str2.translate(
            {
                ord(c): None
                for c in (
                    # Bidi markers
                    "\u200e",  # LRM
                    "\u200f",  # RLM
                    "\u202b",  # RLE
                    "\u202a",  # LRE
                    "\u202e",  # RLO
                    "\u202d",  # LRO
                    "\u202c",  # PDF
                    "\u2069",  # PDI
                    "\u2068",  # FSI
                    "\u2067",  # RLI
                    "\u2066",  # LRI
                    # ZW*
                    "\u200d",  # ZWJ
                    "\u200c",  # ZWNJ
                )
            }
        )

        for puncchar in self.config.punctuation:
            plaincount1 = str1.count(puncchar)

            if not plaincount1:
                continue

            plaincount2 = str2.count(puncchar)

            if plaincount1 != plaincount2:
                continue

            spacecount1 = str1.count(f"{puncchar} ")
            spacecount2 = str2.count(f"{puncchar} ")

            if spacecount1 != spacecount2:
                # Handle extra spaces that are because of transposed punctuation

                if abs(spacecount1 - spacecount2) == 1 and str1.endswith(
                    puncchar
                ) != str2.endswith(puncchar):
                    continue

                raise FilterFailure("Different spacing around punctuation")

        return True

    @critical
    def printf(self, str1: str, str2: str) -> int:
        """
        Checks whether printf format strings match.

        If the printf formatting variables are not identical, then this will
        indicate an error. Printf statements are used by programs to format
        output in a human readable form (they are placeholders for variable
        data). They allow you to specify lengths of string variables, string
        padding, number padding, precision, etc. Generally they will look like
        this: ``%d``, ``%5.2f``, ``%100s``, etc. The test can also manage
        variables-reordering using the ``%1$s`` syntax. The variables' type and
        details following data are tested to ensure that they are strictly
        identical, but they may be reordered.

        .. seealso:: :wp:`printf Format String <Printf_format_string>`
        """
        count1 = count2 = plural = None

        # self.hasplural only set by run_filters, not always available
        if "hasplural" in self.__dict__:
            plural = self.hasplural

        for var_num2, match2 in enumerate(printf_pat.finditer(str2)):
            count2 = var_num2 + 1
            str2ord = (
                match2.group("ord")
                if not match2.group("boost_ord")
                else match2.group("boost_ord")
            )
            str2key = match2.group("key")
            str2fullvar = (
                match2.group("fullvar") if not match2.group("boost_ord") else "%"
            )

            if str2ord:
                str1ord = None
                gotmatch = False

                for var_num1, match1 in enumerate(printf_pat.finditer(str1)):
                    count1 = var_num1 + 1
                    localstr1ord = (
                        match1.group("ord")
                        if not match1.group("boost_ord")
                        else match1.group("boost_ord")
                    )

                    if localstr1ord:
                        if str2ord == localstr1ord:
                            str1ord = str2ord
                            str1fullvar = (
                                match1.group("fullvar")
                                if not match1.group("boost_ord")
                                else "%"
                            )

                            if str2fullvar == str1fullvar:
                                gotmatch = True
                    elif int(str2ord) == var_num1 + 1:
                        str1ord = str2ord
                        str1fullvar = (
                            match1.group("fullvar")
                            if not match1.group("boost_ord")
                            else "%"
                        )

                        if str2fullvar == str1fullvar:
                            gotmatch = True

                if str1ord is None:
                    raise FilterFailure(f"Added printf variable: {match2.group()}")

                if not gotmatch:
                    raise FilterFailure(f"Different printf variable: {match2.group()}")
            elif str2key:
                str1key = None

                for var_num1, match1 in enumerate(printf_pat.finditer(str1)):
                    count1 = var_num1 + 1
                    str1fullvar = (
                        match1.group("fullvar")
                        if not match1.group("boost_ord")
                        else "%"
                    )

                    if match1.group("key") and str2key == match1.group("key"):
                        str1key = match1.group("key")

                        # '%.0s' "placeholder" in plural will match anything
                        if plural and str2fullvar == ".0s":
                            continue

                        if str1fullvar != str2fullvar:
                            raise FilterFailure(
                                f"Different printf variable: {match2.group()}"
                            )

                if str1key is None:
                    raise FilterFailure(f"Added printf variable: {match2.group()}")
            else:
                for var_num1, match1 in enumerate(printf_pat.finditer(str1)):
                    count1 = var_num1 + 1
                    str1fullvar = (
                        match1.group("fullvar")
                        if not match1.group("boost_ord")
                        else "%"
                    )

                    # '%.0s' "placeholder" in plural will match anything
                    if plural and str2fullvar == ".0s":
                        continue

                    if (var_num1 == var_num2) and (str1fullvar != str2fullvar):
                        raise FilterFailure(
                            f"Different printf variable: {match2.group()}"
                        )

        if count2 is None:
            str1_variables = [m.group() for m in printf_pat.finditer(str1)]

            if str1_variables:
                raise FilterFailure(
                    f"Missing printf variable: {', '.join(str1_variables)}"
                )

        if (count1 or count2) and (count1 != count2):
            raise FilterFailure("Different number of printf variables")

        return 1

    @critical
    def pythonbraceformat(self, str1: str, str2: str) -> int:
        """Checks whether python brace format strings match."""
        if (
            type(str1) is str
            and type(str2) is str
            and "{" not in str1
            and "{" not in str2
        ):
            return 1

        # Helper function
        def max_anons(anons: list[str]) -> int:
            """
            Takes a list of anonymous placeholder variables, e.g.
            ['', '1', ...]
            Determines how many anonymous formatting args the string
            they come from requires. Motivation for this function:
              * max_anons(vars_from_original) tells us how many
                anonymous placeholders are supported (at least).
              * max_anons(vars_from_translation) should not
                exceed it.
            """
            # implicit_n: you need at least as many anonymous args as
            # there are anonymous placeholders.
            implicit_n = anons.count("")
            if implicit_n == len(anons):
                return implicit_n
            # explicit_n: you need at least as many anonymous args as
            # the highest '{99}'-style placeholder. (The `+ 1` is to
            # correct for 0-indexing)
            try:
                numbered = filter(None, anons) if implicit_n else anons
                explicit_n = max(map(int, numbered)) + 1
            except ValueError:
                explicit_n = 0

            return max(implicit_n, explicit_n)

        messages = []
        # Possible failure states: 0 = ok, 1 = mild, 2 = serious
        STATE_OK, STATE_MILD, STATE_SERIOUS = 0, 1, 2
        failure_state = STATE_OK
        pythonbraceformat_pat = re.compile(r"{[^}]*}")
        variables = []

        for str_ in (str1, str2):
            # Remove all escaped braces {{ and }}
            strclean = (
                str_
                if type(str_) is str and "{{" not in str_ and "}}" not in str_
                else re.sub(r"{{|}}", "", str_)
            )
            anonvars = []
            namedvars = []
            for var in pythonbraceformat_pat.findall(strclean):
                if var == "{}" or anonvar_re.match(var):
                    anonvars.append(var[1:-1])
                else:
                    namedvars.append(var)
            variables.append((anonvars, namedvars))

        max1 = max_anons(variables[0][0]) if variables[0][0] else 0
        max2 = max_anons(variables[1][0]) if variables[1][0] else 0

        if max1 < max2:
            failure_state = max(failure_state, STATE_SERIOUS)
            messages.append(
                f"Translation requires {max2} anonymous formatting args, original only {max1}"
            )
        elif max1 > max2:
            failure_state = max(failure_state, STATE_MILD)
            messages.append(
                f"Highest anonymous placeholder in original is {max1}, in translation {max2}"
            )

        named1 = set(variables[0][1])
        named2 = set(variables[1][1])
        extra_in_2 = named2.difference(named1)
        if len(extra_in_2) > 0:
            failure_state = max(failure_state, STATE_SERIOUS)
            messages.append(
                f"Unknown named placeholders in translation: {', '.join(extra_in_2)}"
            )

        extra_in_1 = named1.difference(named2)
        if len(extra_in_1) > 0:
            failure_state = max(failure_state, STATE_MILD)
            messages.append(
                f"Named placeholders absent in translation: {', '.join(extra_in_1)}"
            )

        if failure_state == STATE_OK:
            return 1
        if failure_state == STATE_MILD:
            raise FilterFailure(messages)
        if failure_state == STATE_SERIOUS:
            raise SeriousFilterFailure(messages)
        raise ValueError(
            "Something wrong in python brace checks: unreachable state reached"
        )

    @functional
    def accelerators(self, str1: str, str2: str) -> bool:
        """
        Checks whether accelerators are consistent between the two strings.

        This test is capable of checking the different type of accelerators
        that are used in different projects, like Mozilla or KDE. The test will
        pick up accelerators that are missing and ones that shouldn't be there.

        See `accelerators on the localization guide
        <https://docs.translatehouse.org/projects/localization-guide/en/latest/guide/translation/accelerators.html>`_
        for a full description on accelerators.
        """
        str1 = self.filtervariables(str1)
        str2 = self.filtervariables(str2)
        messages = []

        for accelmarker in self.config.accelmarkers:
            counter1 = decoration.countaccelerators(
                accelmarker, self.config.sourcelang.validaccel
            )
            counter2 = decoration.countaccelerators(
                accelmarker, self.config.lang.validaccel
            )
            count1, _countbad1 = counter1(str1)
            count2, countbad2 = counter2(str2)
            getaccel = decoration.getaccelerators(
                accelmarker, self.config.lang.validaccel
            )
            _accel2, bad2 = getaccel(str2)

            if count1 == count2:
                continue

            if count1 == 1 and count2 == 0:
                if countbad2 == 1:
                    messages.append(
                        f"Accelerator '{accelmarker}' appears before an invalid "
                        f"accelerator character '{bad2[0]}'"
                    )
                else:
                    messages.append(f"Missing accelerator '{accelmarker}'")
            elif count1 == 0:
                messages.append(f"Added accelerator '{accelmarker}'")
            elif count1 == 1 and count2 > 1:
                messages.append(
                    f"Accelerator '{accelmarker}' is repeated in translation"
                )
            else:
                messages.append(
                    f"Accelerator '{accelmarker}' occurs {count1} time(s) in original and {count2} time(s) in translation"
                )

        if messages:
            if "accelerators" in self.config.criticaltests:
                raise SeriousFilterFailure(messages)
            raise FilterFailure(messages)

        return True

    #    def acceleratedvariables(self, str1, str2):
    #        """checks that no variables are accelerated"""
    #        messages = []
    #        for accelerator in self.config.accelmarkers:
    #            for variablestart, variableend in self.config.varmatches:
    #                error = accelerator + variablestart
    #                if str1.find(error) >= 0:
    #                    messages.append("original has an accelerated variable")
    #                if str2.find(error) >= 0:
    #                    messages.append("translation has an accelerated variable")
    #        if messages:
    #            raise FilterFailure(messages)
    #        return True

    @critical
    def variables(self, str1: str, str2: str) -> bool:
        """
        Checks whether variables of various forms are consistent between the
        two strings.

        This checks to make sure that variables that appear in the original
        also appear in the translation. It can handle variables from projects
        like KDE or OpenOffice. It does not at the moment cope with variables
        that use the reordering syntax of Gettext PO files.
        """
        messages = []
        mismatch1, mismatch2 = [], []
        varnames1, varnames2 = [], []

        def redecorate(startmaker: str, endmaker: str | int | None, var: str) -> str:
            if startmarker and endmarker:
                if isinstance(endmarker, int):
                    return startmarker + var
                return startmarker + var + endmarker
            if startmarker:
                return startmarker + var
            return var

        for startmarker, endmarker in self.config.varmatches:
            varchecker = decoration.getvariables(startmarker, endmarker)

            vars1 = varchecker(str1)
            vars2 = varchecker(str2)

            if vars1 != vars2:
                # we use counts to compare so we can handle multiple variables
                vars1 = [var for var in vars1 if vars1.count(var) > vars2.count(var)]
                vars2 = [var for var in vars2 if vars1.count(var) < vars2.count(var)]
                # filter variable names we've already seen, so they aren't
                # matched by more than one filter...
                vars1 = [var for var in vars1 if var not in varnames1]
                vars2 = [var for var in vars2 if var not in varnames2]

                varnames1.extend(vars1)
                varnames2.extend(vars2)

                vars1 = [redecorate(startmarker, endmarker, var) for var in vars1]
                vars2 = [redecorate(startmarker, endmarker, var) for var in vars2]

                mismatch1.extend(vars1)
                mismatch2.extend(vars2)

        if mismatch1:
            messages.append(f"Do not translate: {', '.join(mismatch1)}")
        elif mismatch2:
            messages.append(f"Added variables: {', '.join(mismatch2)}")

        if messages and mismatch1:
            raise SeriousFilterFailure(messages)
        if messages:
            raise FilterFailure(messages)

        return True

    @functional
    def functions(self, str1: str, str2: str) -> bool:
        """
        Checks that function names are not translated.

        Checks that function names e.g. ``rgb()`` or ``getEntity.Name()`` are
        not translated.
        """
        # We can't just use helpers.funcmatch() since it doesn't ignore order
        if not set(decoration.getfunctions(str1)).symmetric_difference(
            set(decoration.getfunctions(str2))
        ):
            return True
        raise FilterFailure("Different functions")

    @functional
    def emails(self, str1: str, str2: str) -> bool:
        """
        Checks that emails are not translated.

        Generally you should not be translating email addresses. This check
        will look to see that email addresses e.g. ``info@example.com`` are not
        translated. In some cases of course you should translate the address
        but generally you shouldn't.
        """
        if helpers.funcmatch(str1, str2, decoration.getemails):
            return True
        raise FilterFailure("Different e-mails")

    @functional
    def urls(self, str1: str, str2: str) -> bool:
        """
        Checks that URLs are not translated.

        This checks only basic URLs (http, ftp, mailto etc.) not all URIs (e.g.
        afp, smb, file). Generally, you don't want to translate URLs, unless
        they are example URLs (http://your_server.com/filename.html). If the
        URL is for configuration information, then you need to query the
        developers about placing configuration information in PO files. It
        shouldn't really be there, unless it is very clearly marked: such
        information should go into a configuration file.
        """
        if helpers.funcmatch(str1, str2, decoration.geturls):
            return True
        raise FilterFailure("Different URLs")

    @functional
    def numbers(self, str1: str, str2: str) -> bool:
        """
        Checks whether numbers of various forms are consistent between the
        two strings.

        You will see some errors where you have either written the number in
        full or converted it to the digit in your translation. Also changes in
        order will trigger this error.
        """
        str1 = self.config.lang.numbertranslate(str1)

        if helpers.countsmatch(str1, str2, decoration.getnumbers(str1)):
            return True
        raise FilterFailure("Different numbers")

    @cosmetic
    def startwhitespace(self, str1: str, str2: str) -> bool:
        """
        Checks whether whitespace at the beginning of the strings matches.

        As in endwhitespace but you will see fewer errors.
        """
        if helpers.funcmatch(str1, str2, decoration.spacestart):
            return True
        raise FilterFailure("Different whitespace at the start")

    @cosmetic
    def endwhitespace(self, str1: str, str2: str) -> bool:
        """
        Checks whether whitespace at the end of the strings matches.

        Operates the same as endpunc but is only concerned with whitespace.
        This filter is particularly useful for those strings which will
        evidently be followed by another string in the program, e.g.
        [Password: ] or [Enter your username: ]. The whitespace is an inherent
        part of the string. This filter makes sure you don't miss those
        important but otherwise invisible spaces!

        If your language uses full-width punctuation (like Chinese), the visual
        spacing in the character might be enough without an added extra space.
        """
        str1 = self.config.lang.punctranslate(str1)

        if helpers.funcmatch(str1, str2, decoration.spaceend):
            return True
        raise FilterFailure("Different whitespace at the end")

    @cosmetic
    def startpunc(self, str1: str, str2: str) -> bool:
        """
        Checks whether punctuation at the beginning of the strings match.

        Operates as endpunc but you will probably see fewer errors.
        """
        str1 = self.filterxml(
            self.filterwordswithpunctuation(
                self.filteraccelerators(self.filtervariables(str1))
            )
        )
        str1 = self.config.lang.punctranslate(str1)
        str2 = self.filterxml(
            self.filterwordswithpunctuation(
                self.filteraccelerators(self.filtervariables(str2))
            )
        )

        if helpers.funcmatch(str1, str2, decoration.puncstart, self.config.punctuation):
            return True
        raise FilterFailure("Different punctuation at the start")

    @cosmetic
    def endpunc(self, str1: str, str2: str) -> bool:
        """
        Checks whether punctuation at the end of the strings match.

        This will ensure that the ending of your translation has the same
        punctuation as the original. E.g. if it ends in :[space] then so should
        yours. It is useful for ensuring that you have ellipses [...] in all
        your translations, not simply three separate full-stops. You may pick
        up some errors in the original: feel free to keep your translation and
        notify the programmers. In some languages, characters such as ``?`` or
        ``!`` are always preceded by a space e.g. [space]? — do what your
        language customs dictate. Other false positives you will notice are,
        for example, if through changes in word-order you add "), etc. at the
        end of the sentence. Do not change these: your language word-order
        takes precedence.

        It must be noted that if you are tempted to leave out [full-stop] or
        [colon] or add [full-stop] to a sentence, that often these have been
        done for a reason, e.g. a list where fullstops make it look cluttered.
        So, initially match them with the English, and make changes once the
        program is being used.

        This check is aware of several language conventions for punctuation
        characters, such as the custom question marks for Greek and Arabic,
        Devanagari Danda, full-width punctuation for CJK languages, etc.
        Support for your language can be added easily if it is not there yet.
        """
        str1 = self.filtervariables(str1)
        str1 = self.config.lang.punctranslate(str1)
        str2 = self.filtervariables(str2)
        str1 = str1.rstrip()
        str2 = str2.rstrip()

        if helpers.funcmatch(
            str1, str2, decoration.puncend, f"{self.config.endpunctuation}:"
        ):
            return True
        raise FilterFailure("Different punctuation at the end")

    @functional
    def purepunc(self, str1: str, str2: str) -> bool:
        """
        Checks that strings that are purely punctuation are not changed.

        This extracts strings like ``+`` or ``-`` as these usually should not
        be changed.
        """
        # this test is a subset of startandend
        if decoration.ispurepunctuation(str1):
            success = str1 == str2
        else:
            success = not decoration.ispurepunctuation(str2)

        if success:
            return True
        raise FilterFailure("Consider not translating punctuation")

    @cosmetic
    def brackets(self, str1: str, str2: str) -> bool:
        """
        Checks that the number of brackets in both strings match.

        If ``([{`` or ``}])`` appear in the original this will check that the
        same number appear in the translation.
        """
        str1 = self.filtervariables(str1)
        str2 = self.filtervariables(str2)

        messages = []
        missing = []
        extra = []

        for bracket in ("[", "]", "{", "}", "(", ")"):
            count1 = str1.count(bracket)
            count2 = str2.count(bracket)

            if count2 < count1:
                missing.append(f"'{bracket}'")
            elif count2 > count1:
                extra.append(f"'{bracket}'")

        if missing:
            messages.append(f"Missing {', '.join(missing)}")

        if extra:
            messages.append(f"Added {', '.join(extra)}")

        if messages:
            raise FilterFailure(messages)

        return True

    @functional
    def sentencecount(self, str1: str, str2: str) -> bool:
        """
        Checks that the number of sentences in both strings match.

        Adds the number of sentences to see that the sentence count is the same
        between the original and translated string. You may not always want to
        use this test, if you find you often need to reformat your translation,
        because the original is badly-expressed, or because the structure of
        your language works better that way. Do what works best for your
        language: it's the meaning of the original you want to convey, not the
        exact way it was written in the English.
        """
        str1 = self.filteraccelerators(str1)
        str2 = self.filteraccelerators(str2)

        sentences1 = len(self.config.sourcelang.sentences(str1))
        sentences2 = len(self.config.lang.sentences(str2))

        if not sentences1 == sentences2:
            raise FilterFailure(
                f"Different number of sentences: {sentences1} ≠ {sentences2}"
            )

        return True

    @functional
    def options(self, str1: str, str2: str) -> bool:
        """
        Checks that command line options are not translated.

        In messages that contain command line options, such as ``--help``,
        this test will check that these remain untranslated. These could be
        translated in the future if programs can create a mechanism to allow
        this, but currently they are not translated. If the options has a
        parameter, e.g. ``--file=FILE``, then the test will check that the
        parameter has been translated.
        """
        str1 = self.filtervariables(str1)

        for word1 in str1.split():
            if word1 != "--" and word1.startswith("--") and word1[-1].isalnum():
                parts = word1.split("=")

                if parts[0] not in str2:
                    raise FilterFailure(f"Missing or translated option '{parts[0]}'")

                if len(parts) > 1 and parts[1] in str2:
                    raise FilterFailure(
                        "Consider translating parameter "
                        f"'{parts[1]}' of option '{parts[0]}'"
                    )

        return True

    @cosmetic
    def startcaps(self, str1: str, str2: str) -> bool:
        """
        Checks that the message starts with the correct capitalisation.

        After stripping whitespace and common punctuation characters, it then
        checks to see that the first remaining character is correctly
        capitalised. So, if the sentence starts with an upper-case letter, and
        the translation does not, an error is produced.

        This check is entirely disabled for many languages that don't make a
        distinction between upper and lower case. Contact us if this is not yet
        disabled for your language.
        """
        str1 = self.filteraccelerators(str1)
        str2 = self.filteraccelerators(str2)

        if len(str1) > 1 and len(str2) > 1:
            if self.config.sourcelang.capsstart(str1) == self.config.lang.capsstart(
                str2
            ):
                return True
            if self.config.sourcelang.numstart(str1) or self.config.lang.numstart(str2):
                return True
            raise FilterFailure("Different capitalization at the start")

        if len(str1) == 0 and len(str2) == 0:
            return True

        if len(str1) == 0 or len(str2) == 0:
            raise FilterFailure("Different capitalization at the start")

        return True

    @cosmetic
    def simplecaps(self, str1: str, str2: str) -> bool:
        """
        Checks the capitalisation of two strings isn't wildly different.

        This will pick up many false positives, so don't be a slave to it. It
        is useful for identifying translations that don't start with a capital
        letter (upper-case letter) when they should, or those that do when they
        shouldn't. It will also highlight sentences that have extra capitals;
        depending on the capitalisation convention of your language, you might
        want to change these to Title Case, or change them all to normal
        sentence case.
        """
        str1 = self.removevariables(str1)
        str2 = self.removevariables(str2)
        # TODO: review this. The 'I' is specific to English, so it probably
        # serves no purpose to get sourcelang.sentenceend
        str1 = re.sub(f"[^{self.config.sourcelang.sentenceend}]( I )", " i ", str1)

        capitals1 = helpers.filtercount(str1, str.isupper)
        capitals2 = helpers.filtercount(str2, str.isupper)

        alpha1 = helpers.filtercount(str1, str.isalpha)
        alpha2 = helpers.filtercount(str2, str.isalpha)

        # Capture the all caps case
        if capitals1 == alpha1:
            if capitals2 == alpha2:
                return True
            raise FilterFailure("Different capitalization")

        # some heuristic tests to try and see that the style of capitals is
        # vaguely the same
        if capitals1 in {0, 1}:
            success = capitals2 == capitals1
        elif capitals1 < len(str1) / 10:
            success = capitals2 <= len(str2) / 8
        elif len(str1) < 10:
            success = abs(capitals1 - capitals2) < 3
        elif capitals1 > len(str1) * 6 / 10:
            success = capitals2 > len(str2) * 6 / 10
        else:
            success = abs(capitals1 - capitals2) < (len(str1) + len(str2)) / 6

        if success:
            return True
        raise FilterFailure("Different capitalization")

    @functional
    def acronyms(self, str1: str, str2: str) -> bool:
        """
        Checks that acronyms that appear are unchanged.

        If an acronym appears in the original this test will check that it
        appears in the translation. Translating acronyms is a language decision
        but many languages leave them unchanged. In that case this test is
        useful for tracking down translations of the acronym and correcting
        them.
        """
        allowed = []

        for startmatch, endmatch in self.config.varmatches:
            allowed += decoration.getvariables(startmatch, endmatch)(str1)

        allowed += self.config.musttranslatewords.keys()
        str1 = self.filteraccelerators(self.filtervariables(str1))
        words = self.config.lang.words(str1)
        str2 = self.filteraccelerators(self.filtervariables(str2))

        # TODO: strip XML? - should provide better error messages
        # see mail/chrome/messanger/smime.properties.po
        # TODO: consider limiting the word length for recognising acronyms to
        # something like 5/6 characters
        acronyms = [
            word
            for word in words
            if word.isupper()
            and len(word) > 1
            and word not in allowed
            and str2.find(word) == -1
        ]

        if acronyms:
            raise FilterFailure(
                f"Consider not translating acronyms: {', '.join(acronyms)}"
            )

        return True

    @cosmetic
    def doublewords(self, str1: str, str2: str) -> bool:
        """
        Checks for repeated words in the translation.

        Words that have been repeated in a translation will be highlighted with
        this test e.g. "the the", "a a". These are generally typos that need
        correcting. Some languages may have valid repeated words in their
        structure, in that case either ignore those instances or switch this
        test off.
        """
        lastword = ""
        without_newlines = "\n".join(str2.split("\n"))
        words = (
            self.filteraccelerators(
                self.removevariables(self.filterxml(without_newlines))
            )
            .replace(".", "")
            .lower()
            .split()
        )

        for word in words:
            if word == lastword and word not in self.config.lang.validdoublewords:
                raise FilterFailure(f"The word '{word}' is repeated")
            lastword = word

        return True

    @functional
    def notranslatewords(self, str1: str, str2: str) -> bool:
        """
        Checks that words configured as untranslatable appear in the
        translation too.

        Many brand names should not be translated, this test allows you to
        easily make sure that words like: Word, Excel, Impress, Calc, etc. are
        not translated. You must specify a file containing all of the
        *no translate* words using ``--notranslatefile``.
        """
        if not self.config.notranslatewords:
            return True

        str1 = self.filtervariables(str1)
        str2 = self.filtervariables(str2)

        # The above is full of strange quotes and things in utf-8 encoding.
        # single apostrophe perhaps problematic in words like "doesn't"
        for separator in self.config.punctuation:
            str1 = str1.replace(separator, " ")
            str2 = str2.replace(separator, " ")

        words1 = self.filteraccelerators(str1).split()
        words2 = self.filteraccelerators(str2).split()
        stopwords = [
            word
            for word in words1
            if word in self.config.notranslatewords and word not in words2
        ]

        if stopwords:
            raise FilterFailure(f"Do not translate: {', '.join(stopwords)}")

        return True

    @functional
    def musttranslatewords(self, str1: str, str2: str) -> bool:
        """
        Checks that words configured as definitely translatable don't appear
        in the translation.

        If for instance in your language you decide that you must translate
        'OK' then this test will flag any occurrences of 'OK' in the
        translation if it appeared in the source string. You must specify a
        file containing all of the *must translate* words using
        ``--musttranslatefile``.
        """
        if not self.config.musttranslatewords:
            return True

        str1 = self.removevariables(str1)
        str2 = self.removevariables(str2)

        # The above is full of strange quotes and things in utf-8 encoding.
        # single apostrophe perhaps problematic in words like "doesn't"
        for separator in self.config.punctuation:
            str1 = str1.replace(separator, " ")
            str2 = str2.replace(separator, " ")

        words1 = self.filteraccelerators(str1).split()
        words2 = self.filteraccelerators(str2).split()
        stopwords = [
            word
            for word in words1
            if word.lower() in self.config.musttranslatewords and word in words2
        ]

        if stopwords:
            raise FilterFailure(f"Please translate: {', '.join(stopwords)}")

        return True

    @cosmetic
    def validchars(self, str1: str, str2: str) -> bool:
        """
        Checks that only characters specified as valid appear in the
        translation.

        Often during character conversion to and from UTF-8 you get some
        strange characters appearing in your translation. This test presents a
        simple way to try and identify such errors.

        This test will only run of you specify the ``--validcharsfile`` command
        line option. This file contains all the characters that are valid in
        your language. You must use UTF-8 encoding for the characters in the
        file.

        If the test finds any characters not in your valid characters file then
        the test will print the character together with its Unicode value
        (e.g. 002B).
        """
        if not self.config.validcharsmap:
            return True

        invalid1 = str1.translate(self.config.validcharsmap)
        invalid2 = str2.translate(self.config.validcharsmap)
        invalidchars = [
            f"'{invalidchar}' (\\u{ord(invalidchar):04x})"
            for invalidchar in invalid2
            if invalidchar not in invalid1
        ]

        if invalidchars:
            raise FilterFailure(f"Invalid characters: {', '.join(invalidchars)}")

        return True

    @functional
    def filepaths(self, str1: str, str2: str) -> bool:
        """
        Checks that file paths have not been translated.

        Checks that paths such as ``/home/user1`` have not been translated.
        Generally you do not translate a file path, unless it is being used as
        an example, e.g. ``your_user_name/path/to/filename.conf``.
        """
        for word1 in self.filteraccelerators(self.filterxml(str1)).split():
            if word1.startswith("/") and not helpers.countsmatch(str1, str2, (word1,)):
                raise FilterFailure("Different file paths")

        return True

    @critical
    def xmltags(self, str1: str, str2: str) -> bool:
        """
        Checks that XML/HTML tags have not been translated.

        This check finds the number of tags in the source string and checks
        that the same number are in the translation. If the counts don't match
        then either the tag is missing or it was mistakenly translated by the
        translator, both of which are errors.

        Sibling tags with the same nested tag structure can exchange positions.
        Each tag's non-translatable attributes move with its descendants.

        The check ignores tags or things that look like tags that cover the
        whole string e.g. ``<Error>`` but will produce false positives for
        things like ``An <Error> occurred`` as here ``Error`` should be
        translated. It also will allow translation of the *alt* attribute in
        e.g. ``<img src="bob.png" alt="Image description">`` or similar
        translatable attributes in OpenOffice.org help files.
        """
        tags1 = tag_re.findall(str1)

        if len(tags1) > 0:
            if (len(tags1[0]) == len(str1)) and "=" not in tags1[0]:
                return True

            tags2 = tag_re.findall(str2)

            def normalized_tags(tags: list[str]) -> list[tuple[TagProperty, ...]]:
                return [
                    tuple(
                        intuplelist(prop, self.config.canchangetags)
                        for prop in tagproperties([tag], self.config.ignoretags)
                    )
                    for tag in tags
                ]

            filtered1 = normalized_tags(tags1)
            filtered2 = normalized_tags(tags2)
            if not match_reordered_tags(filtered1, filtered2):
                raise FilterFailure("Different XML tags")
        else:
            # No tags in str1, let's just check that none were added in str2.
            # This might be useful for fuzzy strings wrongly unfuzzied.
            tags2 = tag_re.findall(str2)

            if len(tags2) > 0:
                raise FilterFailure("Added XML tags")

        return True

    @functional
    def kdecomments(self, str1: str, str2: str) -> bool:
        r"""
        Checks to ensure that no KDE style comments appear in the
        translation.

        KDE style translator comments appear in PO files as
        ``"_: comment\\n"``. New translators often translate the comment. This
        test tries to identify instances where the comment has been translated.
        """
        return str2.find("\n_:") == -1 and not str2.startswith("_:")

    @extraction
    def compendiumconflicts(self, str1: str, str2: str) -> bool:
        """
        Checks for Gettext compendium conflicts (#-#-#-#-#).

        When you use msgcat to create a PO compendium it will insert
        ``#-#-#-#-#`` into entries that are not consistent. If the compendium
        is used later in a message merge then these conflicts will appear in
        your translations. This test quickly extracts those for correction.
        """
        return str2.find("#-#-#-#-#") == -1

    @cosmetic
    def simpleplurals(self, str1: str, str2: str) -> bool:
        """
        Checks for English style plural(s) for you to review.

        This test will extract any message that contains words with a final
        "(s)" in the source text. You can then inspect the message, to check
        that the correct plural form has been used for your language. In some
        languages, plurals are made by adding text at the beginning of words,
        making the English style messy. In this case, they often revert to the
        plural form. This test allows an editor to check that the plurals used
        are correct. Be aware that this test may create a number of false
        positives.

        For languages with no plural forms (only one noun form) this test will
        simply test that nothing like "(s)" was used in the translation.
        """

        def numberofpatterns(string: str, patterns: list[str]) -> int:
            number = 0

            for pattern in patterns:
                number += len(re.findall(pattern, string))

            return number

        sourcepatterns = [r"\(s\)"]
        targetpatterns = [r"\(s\)"]
        sourcecount = numberofpatterns(str1, sourcepatterns)
        targetcount = numberofpatterns(str2, targetpatterns)

        if self.config.lang.nplurals == 1:
            if targetcount:
                raise FilterFailure("Plural(s) were kept in translation")
            return True

        if sourcecount == targetcount:
            return True
        raise FilterFailure("The original uses plural(s)")

    @functional
    def spellcheck(self, str1: str, str2: str) -> bool:
        """
        Checks words that don't pass a spell check.

        This test will check for misspelled words in your translation. The test
        first checks for misspelled words in the original (usually English)
        text, and adds those to an exclusion list. The advantage of this
        exclusion is that many words that are specific to the application will
        not raise errors e.g. program names, brand names, function names.

        The checker works with `PyEnchant
        <https://pyenchant.github.io/pyenchant/>`_. You need to have PyEnchant
        installed as well as a dictionary for your language (for example, one
        of the `Hunspell <https://wiki.openoffice.org/wiki/Dictionaries>`_ or
        `aspell <https://ftp.gnu.org/gnu/aspell/dict/>`_ dictionaries). This
        test will only work if you have specified the ``--language`` option.

        The pofilter error that is created, lists the misspelled word, plus
        suggestions returned from the spell checker. That makes it easy for you
        to identify the word and select a replacement.
        """
        if not self.config.targetlanguage:
            return True

        if not spelling.available:
            return True

        # TODO: filterxml?
        str1 = self.filteraccelerators_by_list(
            self.removevariables(str1), self.config.sourcelang.validaccel
        )
        str2 = self.filteraccelerators_by_list(
            self.removevariables(str2), self.config.lang.validaccel
        )
        errors = set()

        # We cache spelling results of source texts:
        ignore1 = set(spelling.simple_check(str1, lang=self.config.sourcelang.code))

        # We cache spelling results of target texts sentence-by-sentence. This
        # way we can reuse most of the results while someone is typing a long
        # segment in Virtaal.
        sentences2 = self.config.lang.sentences(str2)
        for sentence in sentences2:
            sentence_errors = spelling.simple_check(
                sentence, lang=self.config.targetlanguage
            )
            errors.update(sentence_errors)

        errors.difference_update(ignore1, self.config.notranslatewords)

        if errors:
            messages = [f"Check the spelling of: {', '.join(errors)}"]
            raise FilterFailure(messages)

        return True

    @extraction
    def credits(self, str1: str, str2: str) -> bool:
        """
        Checks for messages containing translation credits instead of
        normal translations.

        Some projects have consistent ways of giving credit to translators by
        having a unit or two where translators can fill in their name and
        possibly their contact details. This test allows you to find these
        units easily to check that they are completed correctly and also
        disables other tests that might incorrectly get triggered for these
        units (such as urls, emails, etc.)
        """
        if str1 in self.config.credit_sources:
            raise FilterFailure("Don't translate. Just credit the translators.")
        return True

    # If the precondition filter is run and fails then the other tests listed are ignored
    preconditions = {
        "untranslated": (
            "simplecaps",
            "variables",
            "startcaps",
            "accelerators",
            "brackets",
            "endpunc",
            "acronyms",
            "xmltags",
            "startpunc",
            "endwhitespace",
            "startwhitespace",
            "escapes",
            "doublequoting",
            "singlequoting",
            "filepaths",
            "purepunc",
            "doublespacing",
            "sentencecount",
            "numbers",
            "isfuzzy",
            "isreview",
            "notranslatewords",
            "musttranslatewords",
            "emails",
            "simpleplurals",
            "urls",
            "printf",
            "pythonbraceformat",
            "tabs",
            "newlines",
            "functions",
            "options",
            "blank",
            "nplurals",
            "gconf",
            "dialogsizes",
            "validxml",
        ),
        "blank": (
            "simplecaps",
            "variables",
            "startcaps",
            "accelerators",
            "brackets",
            "endpunc",
            "acronyms",
            "xmltags",
            "startpunc",
            "endwhitespace",
            "startwhitespace",
            "escapes",
            "doublequoting",
            "singlequoting",
            "filepaths",
            "purepunc",
            "doublespacing",
            "sentencecount",
            "numbers",
            "isfuzzy",
            "isreview",
            "notranslatewords",
            "musttranslatewords",
            "emails",
            "simpleplurals",
            "urls",
            "printf",
            "pythonbraceformat",
            "tabs",
            "newlines",
            "functions",
            "options",
            "gconf",
            "dialogsizes",
            "validxml",
        ),
        "credits": (
            "simplecaps",
            "variables",
            "startcaps",
            "accelerators",
            "brackets",
            "endpunc",
            "acronyms",
            "xmltags",
            "startpunc",
            "escapes",
            "doublequoting",
            "singlequoting",
            "filepaths",
            "doublespacing",
            "sentencecount",
            "numbers",
            "emails",
            "simpleplurals",
            "urls",
            "printf",
            "pythonbraceformat",
            "tabs",
            "newlines",
            "functions",
            "options",
            "validxml",
        ),
        "purepunc": ("startcaps", "options"),
        # This is causing some problems since Python 2.6, as
        # startcaps is now seen as an important one to always execute
        # and could now be done before it is blocked by a failing
        # "untranslated" or "blank" test. This is probably happening
        # due to slightly different implementation of the internal
        # dict handling since Python 2.6. We should never have relied
        # on this ordering anyway.
        # "startcaps": ("simplecaps",),
        "endwhitespace": ("endpunc",),
        "startwhitespace": ("startpunc",),
        "unchanged": ("doublewords",),
        "compendiumconflicts": (
            "accelerators",
            "brackets",
            "escapes",
            "numbers",
            "startpunc",
            "long",
            "variables",
            "startcaps",
            "sentencecount",
            "simplecaps",
            "doublespacing",
            "endpunc",
            "xmltags",
            "startwhitespace",
            "endwhitespace",
            "singlequoting",
            "doublequoting",
            "filepaths",
            "purepunc",
            "doublewords",
            "printf",
            "newlines",
            "validxml",
        ),
    }
