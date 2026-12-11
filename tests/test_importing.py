"""RF1: import BibTeX, RIS and CSV into the common Record (Adapter pattern)."""

from pathlib import Path

import pytest

from sapd_review.errors import ImportFormatError
from sapd_review.importing import (ArxivAdapter, ArxivAtomParser, BibtexAdapter, BibtexParser,
                                   CsvAdapter, Importer, RisAdapter, RisParser)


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



def test_ris_adapter_takes_proceedings_title_from_c3_before_publisher(tmp_path):
    path = tmp_path / "acm.ris"
    path.write_text(
        "TY  - CONF\nTI  - Smart Cane\nAU  - Rossi, Mario\nT3  - ASSETS '25\n"
        "C3  - Proceedings of ASSETS 2025\nPY  - 2025\nDO  - 10.1145/1\n"
        "PB  - Association for Computing Machinery\nER  - \n\n"
        "TY  - CONF\nTI  - No Proceedings Title\nPY  - 2024\n"
        "PB  - Association for Computing Machinery\nER  - \n", encoding="utf-8")
    first, second = RisAdapter("acm").read(path)
    assert first.venue == "Proceedings of ASSETS 2025"
    assert second.venue == "Association for Computing Machinery"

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


# -- arXiv API feed ---------------------------------------------------------------

def test_arxiv_parser_reads_entries_and_total(data_dir):
    parser = ArxivAtomParser()
    entries = parser.parse((data_dir / "arxiv.xml").read_text(encoding="utf-8"))
    assert parser.total_results == 3
    assert [e["id"] for e in entries] == ["http://arxiv.org/abs/2401.00001v2",
                                          "http://arxiv.org/abs/2103.01234v1",
                                          "http://arxiv.org/abs/2312.05555v1"]
    assert entries[1]["doi"] == "10.1000/DEF2"
    assert entries[0]["doi"] is None


def test_arxiv_adapter_preprints_and_published_papers(data_dir):
    adapter = ArxivAdapter("arxiv")
    first, second, third = adapter.read(data_dir / "arxiv.xml")
    assert adapter.reported_total == 3
    # no DOI from the authors: a preprint with the arXiv DOI
    assert first.title == "Lightweight Walkable Area Segmentation on Edge Devices"
    assert first.doi == "10.48550/arxiv.2401.00001" and first.is_preprint
    assert first.venue == "arXiv" and first.year == 2024
    assert first.abstract == "We segment the walkable area on a Jetson board."
    assert first.origin == "arxiv.xml#arXiv:2401.00001"
    # DOI of the published version declared: not a preprint
    assert second.doi == "10.1000/def2" and not second.is_preprint
    assert second.venue == "IEEE Transactions on Assistive Systems 5 (2021) 1-10"
    assert third.authors == ["Sara Neri", "Paolo Gialli"]


def test_arxiv_api_error_is_reported(tmp_path):
    path = tmp_path / "err.xml"
    path.write_text(
        '<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
        '<id>http://arxiv.org/api/errors#incorrect_id_format</id>'
        '<title>Error</title><summary>incorrect id format</summary></entry></feed>',
        encoding="utf-8")
    with pytest.raises(ImportFormatError, match="arXiv API returned an error: incorrect id format"):
        ArxivAdapter("arxiv").read(path)


def test_xml_that_is_not_an_atom_feed_is_rejected(tmp_path):
    path = tmp_path / "x.xml"
    path.write_text("<html><body>Rate exceeded</body></html>", encoding="utf-8")
    with pytest.raises(ImportFormatError, match="not an Atom feed"):
        ArxivAdapter("arxiv").read(path)
    path.write_text("<feed><broken>", encoding="utf-8")
    with pytest.raises(ImportFormatError, match="not valid XML"):
        ArxivAdapter("arxiv").read(path)


def test_importer_uses_the_arxiv_adapter_for_xml(settings, data_dir):
    importer = Importer(settings)
    assert isinstance(importer.adapter_for(Path("page0.xml"), "arxiv"), ArxivAdapter)
    importer.import_file(data_dir / "arxiv.xml", "arxiv", 1)
    assert importer.last_reported_total == 3
