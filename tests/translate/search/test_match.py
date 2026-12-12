from translate.search import match
from translate.storage import csvl10n
from translate.storage.placeables import terminology


class TestMatch:
    """Test the matching class."""

    @staticmethod
    def candidatestrings(units):
        """Returns only the candidate strings out of the list with (score, string) tuples."""
        return [unit.source for unit in units]

    @staticmethod
    def buildcsv(sources, targets=None):
        """Build a csvfile store with the given source and target strings."""
        if targets is None:
            targets = sources
        else:
            assert len(sources) == len(targets)
        csvfile = csvl10n.csvfile()
        for source, target in zip(sources, targets, strict=True):
            unit = csvfile.addsourceunit(source)
            unit.target = target
        return csvfile

    def test_matching(self) -> None:
        """Test basic matching."""
        csvfile = self.buildcsv(["hand", "asdf", "fdas", "haas", "pond"])
        matcher = match.matcher(csvfile)
        candidates = self.candidatestrings(matcher.matches("hond"))
        candidates.sort()
        assert candidates == ["hand", "pond"]
        message = "Ek skop die bal"
        csvfile = self.buildcsv(
            [
                "Hy skop die bal",
                message,
                "Jannie skop die bal",
                "Ek skop die balle",
                "Niemand skop die bal nie",
            ]
        )
        matcher = match.matcher(csvfile)
        candidates = self.candidatestrings(matcher.matches(message))
        assert len(candidates) == 3
        # test that the 100% match is indeed first:
        assert candidates[0] == message
        candidates.sort()
        assert candidates[1:] == ["Ek skop die balle", "Hy skop die bal"]

    def test_multiple_store(self) -> None:
        """Test using multiple datastores."""
        csvfile1 = self.buildcsv(["hand", "asdf", "fdas"])
        csvfile2 = self.buildcsv(["haas", "pond"])
        matcher = match.matcher([csvfile1, csvfile2])
        candidates = self.candidatestrings(matcher.matches("hond"))
        candidates.sort()
        assert candidates == ["hand", "pond"]
        message = "Ek skop die bal"
        csvfile1 = self.buildcsv(["Hy skop die bal", message, "Jannie skop die bal"])
        csvfile2 = self.buildcsv(["Ek skop die balle", "Niemand skop die bal nie"])
        matcher = match.matcher([csvfile1, csvfile2])
        candidates = self.candidatestrings(matcher.matches(message))
        assert len(candidates) == 3
        # test that the 100% match is indeed first:
        assert candidates[0] == message
        candidates.sort()
        assert candidates[1:] == ["Ek skop die balle", "Hy skop die bal"]

    def test_extendtm(self) -> None:
        """Test that we can extend the TM after creation."""
        message = "Open file..."
        csvfile1 = self.buildcsv(["Close application", "Do something"])
        matcher = match.matcher([csvfile1])
        candidates = self.candidatestrings(matcher.matches(message))
        assert len(candidates) == 0
        csvfile2 = self.buildcsv(["Open file"])
        matcher.extendtm(csvfile2.units, store=csvfile2)
        candidates = self.candidatestrings(matcher.matches(message))
        assert len(candidates) == 1
        assert candidates[0] == "Open file"

    def test_terminology(self) -> None:
        csvfile = self.buildcsv(["file", "computer", "directory"])
        matcher = match.terminologymatcher(csvfile)
        candidates = self.candidatestrings(
            matcher.matches("Copy the files from your computer")
        )
        candidates.sort()
        assert candidates == ["computer", "file"]

    def test_brackets(self) -> None:
        """Tests that brackets at the end of a term are ignored."""
        csvfile = self.buildcsv(["file (noun)", "ISP (Internet Service Provider)"])
        matcher = match.terminologymatcher(csvfile)
        candidates = self.candidatestrings(matcher.matches("Open File"))
        assert candidates == ["file"]
        candidates = self.candidatestrings(matcher.matches("Contact your ISP"))
        # we lowercase everything - that is why we get it back differently.
        # we don't change the target text, though
        assert candidates == ["isp"]

    def test_past_tences(self) -> None:
        """Tests matching of some past tenses."""
        csvfile = self.buildcsv(["submit", "certify"])
        matcher = match.terminologymatcher(csvfile)
        candidates = self.candidatestrings(matcher.matches("The bug was submitted"))
        assert candidates == ["submit"]
        candidates = self.candidatestrings(matcher.matches("The site is certified"))
        assert candidates == ["certifie"]

    def test_space_mismatch(self) -> None:
        """Tests that we can match with some spacing mismatch."""
        csvfile = self.buildcsv(["down time"])
        matcher = match.terminologymatcher(csvfile)
        candidates = self.candidatestrings(matcher.matches("%d minutes downtime"))
        assert candidates == ["downtime"]

    def test_hyphen_mismatch(self) -> None:
        """Tests that we can match with some spacing mismatch."""
        csvfile = self.buildcsv(["pre-order"])
        matcher = match.terminologymatcher(csvfile)
        candidates = self.candidatestrings(matcher.matches("You can preorder"))
        assert candidates == ["preorder"]
        candidates = self.candidatestrings(matcher.matches("You can pre order"))
        assert candidates == ["pre order"]

        csvfile = self.buildcsv(["pre order"])
        matcher = match.terminologymatcher(csvfile)
        candidates = self.candidatestrings(matcher.matches("You can preorder"))
        assert candidates == ["preorder"]
        candidates = self.candidatestrings(matcher.matches("You can pre order"))
        assert candidates == ["pre order"]

    def test_lowercase_expansion_keeps_the_length_cutoff_correct(self) -> None:
        """
        Lowercasing can add code points ("İ" lowercases to two), so the cutoff the
        binary search uses must be the lowercased length (#6810).
        """
        csvfile = self.buildcsv(["İş Bankası", "tab", "web", "app"])
        matcher = match.terminologymatcher(csvfile)
        matches = matcher.matches("İşbankası")
        assert [unit.target for unit in matches] == ["İş Bankası"]

    def test_an_expanded_match_does_not_hide_the_next_term(self) -> None:
        """A match whose original span is shorter must not cover the term after it."""
        csvfile = self.buildcsv(["İŞİN", "ABC"], ["İŞİN-t", "ABC-t"])
        matcher = match.terminologymatcher(csvfile)
        matched = {
            m.source: matcher.match_info[m.source] for m in matcher.matches("İŞİN ABC")
        }
        assert matched == {
            "i̇şi̇n": {"pos": 0, "newtermlen": 4},
            "abc": {"pos": 5, "newtermlen": 3},
        }

    def test_each_term_in_a_mixed_string_stays_placeable(self) -> None:
        """The term after an expanded match must still be offered for translation."""
        csvfile = self.buildcsv(["İŞİN", "ABC"], ["İŞİN-t", "ABC-t"])
        matcher = match.terminologymatcher(csvfile)
        previous = terminology.TerminologyPlaceable.matchers
        try:
            terminology.TerminologyPlaceable.matchers = [matcher]
            parts = terminology.TerminologyPlaceable.parse("İŞİN ABC")
        finally:
            terminology.TerminologyPlaceable.matchers = previous
        assert isinstance(parts, list)
        assert [(type(part).__name__, str(part)) for part in parts] == [
            ("TerminologyPlaceable", "İŞİN"),
            ("StringElem", " "),
            ("TerminologyPlaceable", "ABC"),
        ]

    def test_short_query_that_expands_on_lowercasing_is_still_matched(self) -> None:
        """
        The minimum-length guard must run on the lowercased query: "İŞ" is two
        code points, three once lowercased, and the guard is three.
        """
        csvfile = self.buildcsv(["i̇ş"], ["target"])
        matcher = match.terminologymatcher(csvfile)
        assert self.candidatestrings(matcher.matches("İŞ")) == ["i̇ş"]

    def test_expanded_lowercase_match_maps_back_to_the_original_span(self) -> None:
        """
        A match admitted by the lowercased cutoff must cover the original span,
        not swallow following punctuation.
        """
        csvfile = self.buildcsv(["İŞİN"], ["İŞİN-t"])
        matcher = match.terminologymatcher(csvfile)
        previous = terminology.TerminologyPlaceable.matchers
        try:
            terminology.TerminologyPlaceable.matchers = [matcher]
            parts = terminology.TerminologyPlaceable.parse("İŞİN!")
        finally:
            terminology.TerminologyPlaceable.matchers = previous
        assert isinstance(parts, list)
        assert [(type(part).__name__, str(part)) for part in parts] == [
            ("TerminologyPlaceable", "İŞİN"),
            ("StringElem", "!"),
        ]

    def test_context_sensitive_lowercase_still_matches(self) -> None:
        """
        Whole-string lowercasing keeps the Greek final sigma, so ΚΟΣΜΟΣ must
        still match the κοσμος stored by inittm().
        """
        csvfile = self.buildcsv(["ΚΟΣΜΟΣ"], ["world"])
        matcher = match.terminologymatcher(csvfile)
        assert self.candidatestrings(matcher.matches("ΚΟΣΜΟΣ")) == ["κοσμος"]

    def test_match_ending_inside_an_expansion_covers_the_whole_character(self) -> None:
        """
        A match on "api" inside "APİ" ends in the middle of İ's lowercase
        expansion; the placeable must still cover the whole İ.
        """
        csvfile = self.buildcsv(["api"], ["API"])
        matcher = match.terminologymatcher(csvfile)
        previous = terminology.TerminologyPlaceable.matchers
        try:
            terminology.TerminologyPlaceable.matchers = [matcher]
            parts = terminology.TerminologyPlaceable.parse("APİ")
        finally:
            terminology.TerminologyPlaceable.matchers = previous
        assert isinstance(parts, list)
        assert [(type(part).__name__, str(part)) for part in parts] == [
            ("TerminologyPlaceable", "APİ")
        ]

    def test_offset_map_is_bounded_by_the_searchable_prefix(self) -> None:
        """A long unit must not build an offset for every character."""
        lowered, offsets = match._lowercase_with_offsets("a" * 100_000, 500)
        assert len(lowered) == 500
        assert len(offsets) == 501

    def test_terminology_search_stays_inside_the_comparer_window(self) -> None:
        """Terms after the comparer's 500-code-point window are not matches."""
        csvfile = self.buildcsv(["needle"], ["found"])
        matcher = match.terminologymatcher(csvfile)
        assert self.candidatestrings(matcher.matches("x" * 400 + " needle")) == [
            "needle"
        ]
        assert self.candidatestrings(matcher.matches("x" * 500 + " needle")) == []

    def test_subclass_that_widens_the_search_is_not_truncated(self) -> None:
        """MAX_LEN is a search window only for the base similarity() implementation."""

        class FullTextComparer(match.terminology.TerminologyComparer):
            def __init__(self) -> None:
                super().__init__(max_len=5)

            def similarity(self, text, term, stoppercentage=40) -> int:
                pos = text.find(term)
                if pos < 0:
                    return 0
                self.match_info[term] = {"pos": pos}
                return 100

        csvfile = self.buildcsv(["needle"], ["found"])
        matcher = match.terminologymatcher(csvfile, comparer=FullTextComparer())
        assert self.candidatestrings(matcher.matches("x" * 20 + " needle")) == [
            "needle"
        ]

    def test_comparer_with_only_an_instance_similarity_is_not_rejected(self) -> None:
        """A duck-typed comparer can define similarity on the instance, not the class."""

        class Holder:
            match_info: dict[str, dict[str, int]]
            MAX_LEN: int
            similarity: object

        comparer = Holder()
        comparer.match_info = {}
        comparer.MAX_LEN = 5

        def similarity(text, term, stoppercentage=40) -> int:
            pos = text.find(term)
            if pos < 0:
                return 0
            comparer.match_info[term] = {"pos": pos}
            return 100

        comparer.similarity = similarity
        csvfile = self.buildcsv(["needle"], ["found"])
        matcher = match.terminologymatcher(csvfile, comparer=comparer)
        assert self.candidatestrings(matcher.matches("x" * 20 + " needle")) == [
            "needle"
        ]

    def test_base_comparer_with_instance_similarity_searches_full_text(self) -> None:
        """A full-text function set on a base comparer must see the whole query."""
        comparer = match.terminology.TerminologyComparer(max_len=5)

        def similarity(text, term, stoppercentage=40) -> int:
            pos = text.find(term)
            if pos < 0:
                return 0
            comparer.match_info[term] = {"pos": pos}
            return 100

        comparer.similarity = similarity
        csvfile = self.buildcsv(["needle"], ["found"])
        matcher = match.terminologymatcher(csvfile, comparer=comparer)
        assert self.candidatestrings(matcher.matches("x" * 20 + " needle")) == [
            "needle"
        ]

    def test_altered_forms_keep_candidates_sorted(self) -> None:
        """
        Altered forms of long terms must not hide short terms (#3017).

        The matcher binary-searches the candidates by source length, so the
        altered forms added in inittm() must be sorted in with the rest.
        """
        terms = [
            "tab",
            "bookmark",
            "add-on",
            "pop-up",
            "e-mail address",
            "wi-fi network",
        ]
        csvfile = self.buildcsv(terms)
        matcher = match.terminologymatcher(csvfile)
        lengths = [len(unit.source) for unit in matcher.candidates.units]
        assert lengths == sorted(lengths, reverse=True)
        assert self.candidatestrings(matcher.matches("New tab")) == ["tab"]
        assert self.candidatestrings(matcher.matches("Open a bookmark")) == ["bookmark"]
        assert self.candidatestrings(matcher.matches("Install an add-on")) == ["add-on"]
