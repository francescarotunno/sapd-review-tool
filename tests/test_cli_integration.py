"""Integration: the whole chain through the facade, on hand-checked files."""

import csv
import shutil

import pytest

from sapd_review.cli import Cli, main
from sapd_review.errors import ReviewError
from sapd_review.selection import Stage

TA, FT = Stage.TITLE_ABSTRACT, Stage.FULL_TEXT

R1_SHEET = {"R00001": ("include", ""), "R00002": ("include", ""), "R00005": ("exclude", "TOPIC"),
            "R00006": ("include", ""), "R00008": ("exclude", "NO_RESULTS"),
            "R00009": ("exclude", "TOPIC")}
R2_SHEET = {"R00001": ("include", ""), "R00002": ("exclude", "TOPIC"),
            "R00005": ("exclude", "TOPIC"), "R00006": ("include", ""),
            "R00008": ("include", ""), "R00009": ("exclude", "TOPIC")}


def _fill(sheet, decisions, encoding):
    """Fill in a sheet and save it as Excel with Italian settings does:
    separator ';', and either 'CSV UTF-8' (utf-8-sig) or plain 'CSV' (cp1252)."""
    with open(sheet, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    for row in rows:
        row["decision"], row["reason"] = decisions[row["record_id"]]
    with open(sheet, "w", newline="", encoding=encoding) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def run_review(folder, data_dir):
    cli = Cli(folder / "review")
    cli.init()
    cli.import_files([data_dir / "acm.bib"], "acm")
    cli.import_files([data_dir / "scopus.ris"], "scopus")
    cli.import_files([data_dir / "ieee.csv"], "ieee")
    cli.dedup()
    for reviewer, decisions, encoding in (("R1", R1_SHEET, "utf-8-sig"),
                                          ("R2", R2_SHEET, "cp1252")):
        sheet = folder / f"{reviewer}.csv"
        cli.export("screening", sheet, reviewer, TA)
        _fill(sheet, decisions, encoding)
        cli.screen_from_csv(sheet, reviewer, TA)
    kappa = cli.kappa(TA)
    cli.resolve("R00002", TA, "include", None, "dataset paper, useful for RQ2")
    cli.resolve("R00008", TA, "exclude", "NO_RESULTS", "no numbers on a declared dataset")
    cli.screen("R00001", "R1", FT, "include")
    cli.screen("R00001", "R2", FT, "include")
    cli.resolve("R00002", FT, "exclude", "NOT_RETRIEVED", "full text not available")
    cli.screen("R00006", "R1", FT, "exclude", "NO_RESULTS")
    cli.screen("R00006", "R2", FT, "exclude", "NO_RESULTS")
    for kind, name in (("prisma", "prisma.csv"), ("bibliography", "refs.bib"),
                       ("extraction", "extraction.csv")):
        cli.export(kind, folder / name)
    return cli, kappa


def test_full_review_gives_the_hand_checked_counts(tmp_path, data_dir):
    cli, kappa = run_review(tmp_path, data_dir)
    assert "Cohen's kappa = 0.3333" in kappa         # p_o = 4/6, p_e = 1/2
    assert (tmp_path / "prisma.csv").read_text(encoding="utf-8") == (
        "item,value\n"
        "identified_acm,3\nidentified_ieee,3\nidentified_scopus,3\nidentified_total,9\n"
        "duplicates_removed,3\nrecords_screened,6\nrecords_excluded,3\n"
        "records_excluded_NO_RESULTS,1\nrecords_excluded_TOPIC,2\n"
        "reports_sought,3\nreports_not_retrieved,1\nreports_assessed,2\n"
        "reports_excluded_NO_RESULTS,1\nstudies_included,1\n")
    assert (tmp_path / "refs.bib").read_text(encoding="utf-8").startswith(
        "@inproceedings{rossi2023real,")
    assert "all counts add up" in cli.counts()


def test_counts_are_regenerated_identically_from_the_files(tmp_path, data_dir):
    run_review(tmp_path / "a", data_dir)
    run_review(tmp_path / "b", data_dir)
    for name in ("prisma.csv", "refs.bib", "extraction.csv"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    for name in ("imported.json", "records.json", "duplicates.json"):
        assert (tmp_path / "a" / "review" / name).read_bytes() == \
            (tmp_path / "b" / "review" / name).read_bytes()


def test_pipeline_order_is_enforced(tmp_path, data_dir):
    cli = Cli(tmp_path / "review")
    with pytest.raises(ReviewError, match="run 'init' first"):
        cli.dedup()
    cli.init()
    with pytest.raises(ReviewError, match="nothing imported"):
        cli.dedup()
    cli.import_files([data_dir / "acm.bib"], "acm")
    with pytest.raises(ReviewError, match="already imported"):
        cli.import_files([data_dir / "acm.bib"], "acm")
    cli.dedup()
    with pytest.raises(ReviewError, match="import every file before"):
        cli.import_files([data_dir / "scopus.ris"], "scopus")
    cli.screen("R00001", "R1", TA, "include")
    with pytest.raises(ReviewError, match="screening has started"):
        cli.dedup()


def test_a_bad_file_saves_nothing(tmp_path, data_dir):
    cli = Cli(tmp_path / "review")
    cli.init()
    bad = tmp_path / "bad.ris"
    bad.write_text("TY  - JOUR\nTI  - no end\n", encoding="utf-8")
    with pytest.raises(ReviewError):
        cli.import_files([data_dir / "acm.bib", bad], "acm")
    assert not (tmp_path / "review" / "imported.json").exists()


def test_a_bad_row_in_a_screening_sheet_saves_nothing(tmp_path, data_dir):
    cli = Cli(tmp_path / "review")
    cli.init()
    cli.import_files([data_dir / "acm.bib"], "acm")
    cli.dedup()
    sheet = tmp_path / "s.csv"
    sheet.write_text("record_id,decision,reason\nR00001,include,\nR00002,maybe,\n",
                     encoding="utf-8")
    with pytest.raises(ReviewError, match="line 3"):
        cli.screen_from_csv(sheet, "R1", TA)
    assert not (tmp_path / "review" / "decisions.json").exists()



def test_sheet_saved_by_excel_in_cp1252_with_lowercase_reason_is_read(tmp_path, data_dir):
    cli = Cli(tmp_path / "review")
    cli.init()
    cli.import_files([data_dir / "acm.bib"], "acm")
    cli.dedup()
    sheet = tmp_path / "s.csv"
    sheet.write_bytes("record_id;title;decision;reason\r\n"
                      "R00001;Città accessibile;include;\r\n"
                      "R00002;Perché no;exclude;topic\r\n".encode("cp1252"))
    message = cli.screen_from_csv(sheet, "R1", TA)
    assert message.startswith("R1 ta: 2 decisions changed")

def test_main_prints_errors_and_returns_1(tmp_path, capsys):
    code = main(["--project", str(tmp_path / "none"), "counts"])
    assert code == 1
    assert "error:" in capsys.readouterr().err


def test_main_runs_a_command(tmp_path, capsys, data_dir):
    project = str(tmp_path / "review")
    assert main(["--project", project, "init"]) == 0
    assert main(["--project", project, "import", str(data_dir / "acm.bib"), "--source", "acm"]) == 0
    assert "acm.bib: 3 records" in capsys.readouterr().out


def test_settings_file_can_change_the_threshold(tmp_path, data_dir):
    cli = Cli(tmp_path / "review")
    cli.init()
    settings = cli.store.settings_path
    settings.write_text(settings.read_text().replace('"title_threshold": 0.9',
                                                     '"title_threshold": 1.0'))
    shutil.copy(data_dir / "ieee.csv", tmp_path / "ieee.csv")
    cli.import_files([data_dir / "acm.bib", tmp_path / "ieee.csv"], "ieee")
    # threshold 1.0: titles still equal after normalisation are merged
    assert "duplicates removed: 1" in cli.dedup()


def test_arxiv_feed_joins_the_other_sources(tmp_path, data_dir):
    cli = Cli(tmp_path / "review")
    cli.init()
    cli.import_files([data_dir / "acm.bib"], "acm")
    cli.import_files([data_dir / "scopus.ris"], "scopus")
    cli.import_files([data_dir / "ieee.csv"], "ieee")
    message = cli.import_files([data_dir / "arxiv.xml"], "arxiv")
    assert "the query has 3 results in total" in message
    summary = cli.dedup()
    # 12 imported; by DOI: scopus copy of R00001, arXiv copies of R00003 and R00005;
    # by title: the ieee copy of R00002 and the acm preprint replaced by the published R00006
    assert "imported: 12" in summary
    assert "duplicates removed: 5 (doi: 3, title: 2)" in summary
    assert "unique records: 7" in summary
    unique = {r.id: r for r in cli.store.load_records()}
    assert "R00012" in unique and unique["R00012"].is_preprint      # the new arXiv preprint
    assert "R00010" not in unique and "R00011" not in unique
    assert "warning" not in cli.counts()


def test_counts_warn_when_arxiv_pages_are_missing(tmp_path, data_dir):
    cli = Cli(tmp_path / "review")
    cli.init()
    page = tmp_path / "arxiv_page0.xml"
    text = (data_dir / "arxiv.xml").read_text(encoding="utf-8")
    page.write_text(text.replace(">3</opensearch:totalResults>", ">2500</opensearch:totalResults>"),
                    encoding="utf-8")
    cli.import_files([page], "arxiv")
    cli.dedup()
    assert "warning: arxiv: 3 records imported, but the query has 2500 results" in cli.counts()
