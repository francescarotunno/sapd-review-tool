"""RF2: duplicates by DOI and, without DOI, by normalised title (Strategy pattern)."""

from sapd_review.dedup import Deduplicator, DoiStrategy, TitleStrategy
from sapd_review.record import clean_doi, normalise_title

from conftest import make_record


def test_clean_doi_and_normalise_title():
    assert clean_doi(" https://doi.org/10.1000/ABC ") == "10.1000/abc"
    assert clean_doi("doi:10.1/X") == "10.1/x"
    assert clean_doi("  ") is None
    assert normalise_title("Walkable-Area   Segmentation: A Café Study!") == \
        "walkable area segmentation a cafe study"


def test_doi_strategy_keeps_the_lowest_id():
    records = [make_record("R00002", "B", doi="10.1/x"), make_record("R00001", "A", doi="10.1/x"),
               make_record("R00003", "C", doi="10.1/y")]
    dups = DoiStrategy().find_duplicates(records)
    assert [(d.kept_id, d.removed_id, d.criterion) for d in dups] == [("R00001", "R00002", "doi")]


def test_title_strategy_merges_titles_that_differ_only_in_punctuation():
    records = [make_record("R00001", "A Sidewalk Dataset for Navigation"),
               make_record("R00002", "A sidewalk dataset for navigation.")]
    dups = TitleStrategy(0.9).find_duplicates(records)
    assert [(d.kept_id, d.removed_id) for d in dups] == [("R00001", "R00002")]
    assert dups[0].score == 1.0


def test_title_strategy_threshold_changes_the_result():
    a = make_record("R00001", "Obstacle detection for blind people on embedded boards")
    b = make_record("R00002", "Obstacle detection for blind users on embedded boards")
    score = TitleStrategy(0.9).similarity(a, b)
    assert 0.9 < score < 1.0
    assert len(TitleStrategy(round(score, 4) - 0.0001).find_duplicates([a, b])) == 1
    assert TitleStrategy(round(score, 4) + 0.0001).find_duplicates([a, b]) == []


def test_title_strategy_never_merges_two_different_publisher_dois():
    records = [make_record("R00001", "Same Title", doi="10.1/a"),
               make_record("R00002", "Same Title", doi="10.1/b")]
    assert TitleStrategy(0.9).find_duplicates(records) == []


def test_title_strategy_does_not_chain_two_dois_through_a_record_without_doi():
    records = [make_record("R00001", "Same Title", doi="10.1/a"),
               make_record("R00002", "Same Title"),
               make_record("R00003", "Same Title", doi="10.1/b")]
    dups = TitleStrategy(0.9).find_duplicates(records)
    assert len(dups) == 1  # R00002 joins one of them, the two DOIs stay apart


def test_preprint_is_replaced_by_the_published_version():
    preprint = make_record("R00001", "Light Segmentation on Edge Devices",
                           doi="10.48550/arxiv.1", preprint=True)
    published = make_record("R00005", "Light segmentation on edge devices", doi="10.1/pub")
    dups = TitleStrategy(0.9).find_duplicates([preprint, published])
    assert [(d.kept_id, d.removed_id) for d in dups] == [("R00005", "R00001")]


def test_deduplicator_applies_strategies_in_order(settings):
    records = [make_record("R00001", "Paper One", doi="10.1/x"),
               make_record("R00002", "Paper one", doi="10.1/x"),
               make_record("R00003", "Paper Two"),
               make_record("R00004", "Paper two.")]
    result = Deduplicator.from_settings(settings).remove_duplicates(records)
    assert [r.id for r in result.unique] == ["R00001", "R00003"]
    assert [(d.criterion, d.removed_id) for d in result.duplicates] == \
        [("doi", "R00002"), ("title", "R00004")]


def test_deduplicator_is_deterministic(settings):
    records = [make_record(f"R{i:05d}", f"Title {i % 3}") for i in range(1, 10)]
    a = Deduplicator.from_settings(settings).remove_duplicates(records)
    b = Deduplicator.from_settings(settings).remove_duplicates(list(reversed(records)))
    assert a.duplicates == b.duplicates
    assert [r.id for r in a.unique] == [r.id for r in b.unique]
