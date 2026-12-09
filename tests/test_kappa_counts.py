"""RF4 (kappa) and RF5 (PRISMA counts)."""

import pytest

from sapd_review.counts import PrismaCounter, PrismaCounts
from sapd_review.errors import CountsError, ReviewError
from sapd_review.kappa import KappaCalculator
from sapd_review.selection import Selection, Stage

TA, FT = Stage.TITLE_ABSTRACT, Stage.FULL_TEXT
I, E = "included", "excluded"


def test_kappa_matches_the_hand_computation():
    # 10 records: 4 both included, 3 both excluded, 2 R1 included only, 1 R2 included only
    pairs = [(I, I)] * 4 + [(E, E)] * 3 + [(I, E)] * 2 + [(E, I)]
    result = KappaCalculator().compute(pairs)
    # p_o = 7/10; R1: I=6, E=4; R2: I=5, E=5; p_e = .6*.5 + .4*.5 = .5
    assert result.observed == pytest.approx(0.7)
    assert result.expected == pytest.approx(0.5)
    assert result.kappa == pytest.approx(0.4)
    assert result.table[(I, E)] == 2


def test_kappa_perfect_agreement_is_one():
    assert KappaCalculator().compute([(I, I), (E, E)]).kappa == pytest.approx(1.0)


def test_kappa_is_undefined_when_every_label_is_the_same():
    with pytest.raises(ReviewError, match="undefined"):
        KappaCalculator().compute([(E, E)] * 5)


def test_kappa_needs_data():
    with pytest.raises(ReviewError):
        KappaCalculator().compute([])


def test_label_pairs_need_every_record_decided(settings):
    selection = Selection(settings, ["R00001", "R00002"])
    selection.decide("R00001", "R1", TA, "include")
    with pytest.raises(ReviewError, match="R1: 1 records; R2: 2 records"):
        selection.label_pairs(TA)


def _small_review(settings):
    """6 unique records after 3 duplicates were removed from 9 imported."""
    ids = ["R00001", "R00002", "R00005", "R00006", "R00008", "R00009"]
    s = Selection(settings, ids)
    for rid in ("R00001", "R00002", "R00006"):
        s.resolve(rid, TA, "include", None, "ok")
    s.resolve("R00005", TA, "exclude", "TOPIC", "ok")
    s.resolve("R00009", TA, "exclude", "TOPIC", "ok")
    s.resolve("R00008", TA, "exclude", "NO_RESULTS", "ok")
    s.resolve("R00001", FT, "include", None, "ok")
    s.resolve("R00002", FT, "exclude", "NOT_RETRIEVED", "ok")
    s.resolve("R00006", FT, "exclude", "NO_RESULTS", "ok")
    imports = [{"source": "acm", "records": 3}, {"source": "scopus", "records": 3},
               {"source": "ieee", "records": 3}]
    imported = [f"R{i:05d}" for i in range(1, 10)]
    return imports, imported, ["d1", "d2", "d3"], s


def test_counts_match_the_hand_count(settings):
    c = PrismaCounter().count(*_small_review(settings))
    assert c.identified_by_source == {"acm": 3, "ieee": 3, "scopus": 3}
    assert (c.identified, c.duplicates_removed, c.screened) == (9, 3, 6)
    assert c.excluded_title_abstract_by_reason == {"NO_RESULTS": 1, "TOPIC": 2}
    assert (c.sought_full_text, c.not_retrieved, c.assessed_full_text) == (3, 1, 2)
    assert c.excluded_full_text_by_reason == {"NO_RESULTS": 1}
    assert c.included == 1 and c.complete


def test_counts_show_pending_records(settings):
    s = Selection(settings, ["R00001", "R00002"])
    s.resolve("R00001", TA, "include", None, "ok")
    c = PrismaCounter().count([{"source": "acm", "records": 2}], ["R00001", "R00002"], [], s)
    assert c.pending_title_abstract == 1 and c.pending_full_text == 1 and not c.complete


def test_counts_that_do_not_add_up_raise():
    broken = PrismaCounts({"acm": 3}, 3, 1, 3, 0, {}, 3, 0, 0, 0, {}, 0, 0)
    with pytest.raises(CountsError, match="identified - duplicates removed = screened"):
        broken.check()
