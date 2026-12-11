"""RF6: outputs written with the Template Method pattern."""

import pytest

from sapd_review.errors import ExportError
from sapd_review.exporters import (BibliographyExporter, Exporter, ExtractionSheetExporter,
                                   PrismaCountsExporter, ReviewData, ScreeningSheetExporter)
from sapd_review.selection import Selection, Stage

from conftest import make_record

TA, FT = Stage.TITLE_ABSTRACT, Stage.FULL_TEXT


def _data(settings, with_doi=True):
    records = [make_record("R00001", "Obstacle Detection & Depth", doi="10.1/a" if with_doi else None,
                           authors=["Rossi, Mario", "Bianchi, Anna"], year=2023,
                           venue="Proceedings of the Conference on X"),
               make_record("R00002", "Other Paper", doi="10.1/b")]
    s = Selection(settings, ["R00001", "R00002"])
    s.resolve("R00001", TA, "include", None, "ok")
    s.resolve("R00002", TA, "exclude", "TOPIC", "ok")
    s.resolve("R00001", FT, "include", None, "ok")
    return ReviewData(settings, [{"source": "acm", "records": 2}], ["R00001", "R00002"],
                      records, [], s)


def test_subclasses_do_not_redefine_the_template_method():
    for cls in (ScreeningSheetExporter, ExtractionSheetExporter, BibliographyExporter,
                PrismaCountsExporter):
        assert "export" not in cls.__dict__
        assert cls.export is Exporter.export


def test_bibliography(settings, tmp_path):
    out = tmp_path / "refs.bib"
    assert BibliographyExporter().export(_data(settings), out) == 1
    assert out.read_text(encoding="utf-8") == (
        "@inproceedings{rossi2023obstacle,\n"
        "  title = {Obstacle Detection \\& Depth},\n"
        "  author = {Rossi, Mario and Bianchi, Anna},\n"
        "  year = {2023},\n"
        "  booktitle = {Proceedings of the Conference on X},\n"
        "  doi = {10.1/a}\n"
        "}\n")


def test_bibliography_refuses_included_studies_without_doi(settings, tmp_path):
    out = tmp_path / "refs.bib"
    with pytest.raises(ExportError, match="R00001"):
        BibliographyExporter().export(_data(settings, with_doi=False), out)
    assert not out.exists()  # nothing half written


def test_extraction_sheet(settings, tmp_path, ):
    out = tmp_path / "extraction.csv"
    ExtractionSheetExporter(["id", "authors_year", "type", "device"]).export(_data(settings), out)
    assert out.read_text(encoding="utf-8") == (          # BOM and ';' for Excel
        "\ufeffid;authors_year;type;device\n"
        "R00001;Rossi, Mario et al. (2023);peer-reviewed;\n")


def test_screening_sheet_shows_only_the_reviewers_own_decisions(settings, tmp_path):
    data = _data(settings)
    data.selection.decide("R00002", "R2", TA, "exclude", "TOPIC")
    out = tmp_path / "r1.csv"
    ScreeningSheetExporter("R1", TA).export(data, out)
    assert out.read_bytes().startswith(b"\xef\xbb\xbf")     # UTF-8 BOM: Excel reads the accents
    lines = out.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0] == "record_id;title;authors;year;venue;doi;abstract;decision;reason"
    assert len(lines) == 3 and lines[2].endswith(";;")   # R2's decision is not shown


def test_prisma_export(settings, tmp_path):
    out = tmp_path / "prisma.csv"
    PrismaCountsExporter().export(_data(settings), out)
    text = out.read_text(encoding="utf-8")
    assert "records_excluded_TOPIC,1\n" in text and text.endswith("studies_included,1\n")


def test_prisma_export_refuses_unfinished_screening(settings, tmp_path):
    data = _data(settings)
    data.selection = Selection(settings, ["R00001", "R00002"])
    with pytest.raises(ExportError, match="not finished"):
        PrismaCountsExporter().export(data, tmp_path / "p.csv")
