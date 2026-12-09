"""RF3 and RF4: decisions with the State pattern, consensus and disagreements."""

import pytest

from sapd_review.errors import InvalidTransitionError, ReviewError
from sapd_review.selection import (Decision, Excluded, Included, Selection, Stage,
                                   ToEvaluate)

TA, FT = Stage.TITLE_ABSTRACT, Stage.FULL_TEXT


@pytest.fixture
def decision(fixed_clock):
    return Decision("R00001", "R1", TA, clock=fixed_clock)


# -- allowed changes (one test per arrow of the state diagram) --------------------

def test_to_evaluate_to_included(decision):
    decision.include()
    assert decision.state == Included()


def test_to_evaluate_to_excluded(decision):
    decision.exclude("TOPIC")
    assert decision.state == Excluded("TOPIC")


def test_included_to_excluded_and_back(decision):
    decision.include()
    decision.exclude("TOPIC")
    decision.include()
    assert decision.state == Included()


def test_reset_from_included_and_from_excluded(decision):
    decision.include()
    decision.reset()
    assert decision.state == ToEvaluate()
    decision.exclude("TOPIC")
    decision.reset()
    assert decision.state == ToEvaluate()


def test_every_change_goes_in_the_history(decision):
    decision.include()
    decision.exclude("TOPIC")
    assert decision.history == [
        {"at": "2026-12-01T10:00:00+00:00", "from": "to_evaluate", "to": "included", "reason": None},
        {"at": "2026-12-01T10:00:00+00:00", "from": "included", "to": "excluded", "reason": "TOPIC"}]


# -- forbidden changes ------------------------------------------------------------

@pytest.mark.parametrize("prepare, call", [
    (lambda d: None, lambda d: d.reset()),                       # reset while to evaluate
    (lambda d: d.include(), lambda d: d.include()),              # include twice
    (lambda d: d.exclude("TOPIC"), lambda d: d.exclude("TOPIC")),  # exclude twice
    (lambda d: None, lambda d: d.exclude("")),                   # exclusion without reason
    (lambda d: None, lambda d: d.exclude("   ")),
])
def test_forbidden_changes_raise_and_leave_the_state(decision, prepare, call):
    prepare(decision)
    before, history = decision.state, list(decision.history)
    with pytest.raises(InvalidTransitionError):
        call(decision)
    assert decision.state == before and decision.history == history


def test_decision_round_trip(decision):
    decision.exclude("TOPIC")
    copy = Decision.from_dict(decision.to_dict())
    assert copy.state == Excluded("TOPIC") and copy.history == decision.history


# -- selection: consensus, disagreements, stages ------------------------------------

@pytest.fixture
def selection(settings, fixed_clock):
    return Selection(settings, ["R00001", "R00002", "R00003"], clock=fixed_clock)


def test_agreement_sets_the_consensus(selection):
    selection.decide("R00001", "R1", TA, "include")
    assert selection.state_of("R00001", "consensus", TA) == ToEvaluate()
    selection.decide("R00001", "R2", TA, "include")
    assert selection.state_of("R00001", "consensus", TA) == Included()
    selection.decide("R00001", "R2", TA, "exclude", "TOPIC")   # R2 changes mind
    assert selection.state_of("R00001", "consensus", TA) == ToEvaluate()


def test_disagreements_and_resolve(selection):
    selection.decide("R00001", "R1", TA, "include")
    selection.decide("R00001", "R2", TA, "exclude", "TOPIC")
    selection.decide("R00002", "R1", TA, "exclude", "TOPIC")
    selection.decide("R00002", "R2", TA, "exclude", "NO_RESULTS")
    found = {d.record_id: d.only_reason for d in selection.disagreements(TA)}
    assert found == {"R00001": False, "R00002": True}
    selection.resolve("R00001", TA, "include", None, "fits RQ1")
    assert selection.state_of("R00001", "consensus", TA) == Included()
    assert [d.record_id for d in selection.disagreements(TA)] == ["R00002"]
    # a resolved decision is not undone by a later reviewer change
    selection.decide("R00001", "R2", TA, "include")
    assert selection.get("R00001", "consensus", TA).note == "fits RQ1"


def test_resolve_needs_a_note(selection):
    with pytest.raises(ReviewError, match="note"):
        selection.resolve("R00001", TA, "include", None, " ")


def test_full_text_only_after_inclusion_on_title_and_abstract(selection):
    with pytest.raises(ReviewError, match="full-text screening"):
        selection.decide("R00001", "R1", FT, "include")
    selection.resolve("R00001", TA, "include", None, "ok")
    selection.decide("R00001", "R1", FT, "include")
    assert selection.in_scope(FT) == ["R00001"]


def test_reason_checks(selection):
    with pytest.raises(ReviewError, match="unknown exclusion reason"):
        selection.decide("R00001", "R1", TA, "exclude", "BORING")
    with pytest.raises(ReviewError, match="only at the full-text stage"):
        selection.decide("R00001", "R1", TA, "exclude", "NOT_RETRIEVED")
    with pytest.raises(ReviewError, match="unknown record"):
        selection.decide("R99999", "R1", TA, "include")
    with pytest.raises(ReviewError, match="unknown reviewer"):
        selection.decide("R00001", "consensus", TA, "include")


def test_same_decision_twice_is_unchanged_not_an_error(selection):
    assert selection.decide("R00001", "R1", TA, "include") is True
    assert selection.decide("R00001", "R1", TA, "include") is False
