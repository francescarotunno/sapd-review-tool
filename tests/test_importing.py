"""RF1: import BibTeX, RIS and CSV into the common Record (Adapter pattern)."""

from pathlib import Path

import pytest

from sapd_review.errors import ImportFormatError
from sapd_review.importing import (BibtexAdapter, BibtexParser, CsvAdapter, Importer,
                                   RisAdapter, RisParser)


# -- parsers (adaptees) ---------------------------------------------------------

def test_bibtex_parser_reads_braces_quotes_numbers_and_macros():
    text = '''@string{conf = "Conference"}
    @comment{ignored @article{x, title={no}} }
    @article{k1, title = {A {GPU} Test}, year = 2021, note = "Best " # conf,
             author = {Rossi, Mario and Bianchi, Anna}}'''
    entries = BibtexParser().parse(text)
    assert len(entries) == 1
    e = entries[0]
    assert e["ID"] == "k1" and e["ENTRYTYPE"] == "article"
    assert e["title"] == "A GPU Test"
    assert e["year"] == "2021"
    assert e["note"] == "Best Conference"


def test_bibtex_parser_reports_the_line_of_an_unclosed_entry():
    with pytest.raises(ImportFormatError, match=r"line 2: entry is not closed"):
        BibtexParser().parse("\n@article{k1, title = {Open", "x.bib")


def test_bibtex_parser_rejects_unknown_macro():
    with pytest.raises(ImportFormatError, match="unknown @string macro"):
        BibtexParser().parse("@article{k, journal = undefinedmacro}")


def test_ris_parser_joins_continuation_lines_and_repeats_tags():
    text = "TY  - JOUR\nTI  - First part\n  second part\nAU  - A\nAU  - B\nER  - \n"
    rec = RisParser().parse(text)[0]
    assert rec["TI"] == ["First part second part"]
    assert rec["AU"] == ["A", "B"]


def test_ris_parser_rejects_record_without_er():
    with pytest.raises(ImportFormatError, match="not closed with ER"):
        RisParser().parse("TY  - JOUR\nTI  - x\n", "a.ris")


# -- adapters -------------------------------------------------------------------

def test_bibtex_adapter(data_dir):
    records = BibtexAdapter("acm").read(data_dir / "acm.bib")
    assert [r.title for r in records] == [
        "Real-Time Obstacle Detection for Blind People on Jetson Nano",
        "A Sidewalk Dataset for Assistive Navigation",
        "Lightweight Walkable Area Segmentation on Edge Devices"]
    first, second, third = records
    assert first.doi == "10.1000/abc1"          # lower case
    assert first.authors == ["Rossi, Mario", "Bianchi, Anna"]
    assert first.year == 2023 and first.source == "acm"
    assert first.origin == "acm.bib#rossi2023"
    assert second.doi is None
    assert third.is_preprint and not first.is_preprint


def test_ris_adapter(data_dir):
    records = RisAdapter("scopus").read(data_dir / "scopus.ris")
    assert len(records) == 3
    assert records[0].doi == "10.1000/abc1"     # URL prefix removed
    assert records[0].abstract == "We run a light detector on a Jetson Nano and measure 25 FPS."
    assert records[1].venue == "IEEE Transactions on Assistive Systems"


def test_csv_adapter_with_mapping(data_dir, settings):
    records = CsvAdapter("ieee", settings.csv_mappings["ieee"]).read(data_dir / "ieee.csv")
    assert len(records) == 3
    assert records[0].authors == ["K. Lee", "J. Park"]
    assert records[0].doi is None and records[0].year == 2022
    assert records[1].abstract == "Open-vocabulary detection on a wearable device."


def test_csv_adapter_reports_missing_columns(tmp_path, settings):
    path = tmp_path / "bad.csv"
    path.write_text("Name,Year\nx,2020\n", encoding="utf-8")
    with pytest.raises(ImportFormatError, match="columns .* not found"):
        CsvAdapter("scopus", settings.csv_mappings["scopus"]).read(path)


def test_entry_without_title_is_an_error_not_skipped(tmp_path):
    path = tmp_path / "x.bib"
    path.write_text("@article{k, year = 2020}", encoding="utf-8")
    with pytest.raises(ImportFormatError, match="without a title"):
        BibtexAdapter("acm").read(path)


# -- importer (client) ------------------------------------------------------------

def test_importer_chooses_adapter_and_numbers_records(data_dir, settings):
    importer = Importer(settings)
    assert isinstance(importer.adapter_for(Path("a.bib"), "acm"), BibtexAdapter)
    assert isinstance(importer.adapter_for(Path("a.RIS"), "x"), RisAdapter)
    records = importer.import_file(data_dir / "scopus.ris", "scopus", first_number=4)
    assert [r.id for r in records] == ["R00004", "R00005", "R00006"]


def test_importer_rejects_unknown_format_and_unknown_csv_source(settings):
    importer = Importer(settings)
    with pytest.raises(ImportFormatError, match="unknown format"):
        importer.adapter_for(Path("a.txt"), "acm")
    with pytest.raises(ImportFormatError, match="no CSV mapping"):
        importer.adapter_for(Path("a.csv"), "acm")
