"""Safeguard #1, citation verification: Levenshtein 0.70 + S2 routing decision."""
from ars_port.mechanisms.citation_verification import (
    MatchStatus,
    decide_match,
    levenshtein_similarity,
    normalize_title,
)


def test_normalize_strips_punct_and_case():
    assert normalize_title("Attention Is All You Need!") == "attention is all you need"


def test_identical_after_normalization_is_1():
    assert levenshtein_similarity("Attention Is All You Need",
                                  "attention is all you need!") == 1.0


def test_unrelated_titles_below_threshold():
    sim = levenshtein_similarity("Attention Is All You Need",
                                 "A Completely Different Paper")
    assert sim < 0.70


def test_decide_match_verified():
    r = decide_match("Attention Is All You Need",
                     [{"title": "Attention is all you need", "year": 2017,
                       "paperId": "abc"}],
                     query_year=2017)
    assert r.status is MatchStatus.S2_VERIFIED
    assert r.similarity >= 0.70
    assert r.paper_id == "abc"


def test_decide_match_not_found_is_not_auto_hallucination():
    r = decide_match("Some Real But Unindexed Paper",
                     [{"title": "Totally unrelated work", "year": 2020}])
    assert r.status is MatchStatus.S2_NOT_FOUND  # not auto-flagged as hallucination


def test_doi_mismatch_flagged_serious():
    r = decide_match("Real Title A",
                     [{"title": "Unrelated Title B", "year": 1999}],
                     doi_lookup=True)
    assert r.status is MatchStatus.DOI_MISMATCH


def test_api_unavailable_graceful_degradation():
    r = decide_match("anything", None)  # None = API unavailable
    assert r.status is MatchStatus.API_UNAVAILABLE


def test_year_disambiguates_multiple_passing():
    r = decide_match(
        "Deep Learning",
        [{"title": "Deep Learning", "year": 2015, "paperId": "p15"},
         {"title": "Deep Learning", "year": 2016, "paperId": "p16"}],
        query_year=2016,
    )
    assert r.matched_year == 2016 and r.paper_id == "p16"
