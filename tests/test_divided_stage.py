"""A stage divided between the reviewers: each record has its reader(s),
and the records read by both are the sample for Cohen's kappa."""

import csv
import json

import pytest

from sapd_review.cli import Cli, main
from sapd_review.errors import ReviewError
from sapd_review.selection import Excluded, Included, Selection, Stage, ToEvaluate
from test_cli_integration import R1_SHEET, R2_SHEET, _fill
from xlsx_helper import write_xlsx

TA, FT = Stage.TITLE_ABSTRACT, Stage.FULL_TEXT
IDS = ["R00001", "R00002", "R00003", "R00004"]


@pytest.fixture
def selection(settings, fixed_clock):
    s = Selection(settings, IDS, clock=fixed_clock)
    for rid in IDS:  # every record passes title and abstract
        s.resolve(rid, TA, "include", None, "in scope")
    s.assign(FT, {"R00001": ["R1"], "R00002": ["R2"], "R00003": ["R1", "R2"],
                  "R00004": ["R2", "R1"]})
    return s


# -- selection rules -----------------------------------------------------------

def test_a_record_read_by_one_reviewer_takes_that_decision(selection):
    selection.decide("R00001", "R1", FT, "exclude", "NO_RESULTS")
    assert selection.state_of("R00001", "consensus", FT) == Excluded("NO_RESULTS")
    selection.decide("R00001", "R1", FT, "include")             # R1 changes mind
    assert selection.state_of("R00001", "consensus", FT) == Included()
    selection.decide("R00001", "R1", FT, "reset")
    assert selection.state_of("R00001", "consensus", FT) == ToEvaluate()


def test_only_the_assigned_reviewer_can_decide(selection):
    with pytest.raises(ReviewError, match="R00001 is assigned to R1 at stage ft"):
        selection.decide("R00001", "R2", FT, "include")
    selection.decide("R00003", "R2", FT, "include")             # shared: both may decide


def test_shared_records_follow_the_usual_rules(selection):
    selection.decide("R00003", "R1", FT, "include")
    assert selection.state_of("R00003", "consensus", FT) == ToEvaluate()
    selection.decide("R00003", "R2", FT, "exclude", "TOPIC")
    assert [d.record_id for d in selection.disagreements(FT)] == ["R00003"]
    selection.resolve("R00003", FT, "include", None, "RQ1: latency on a Jetson")
    assert selection.state_of("R00003", "consensus", FT) == Included()


def test_kappa_uses_only_the_shared_records(selection):
    with pytest.raises(ReviewError, match="every shared record"):
        selection.label_pairs(FT)
    selection.decide("R00001", "R1", FT, "include")             # not shared: not counted
    selection.decide("R00003", "R1", FT, "include")
    selection.decide("R00003", "R2", FT, "include")
    selection.decide("R00004", "R1", FT, "exclude", "TOPIC")
    selection.decide("R00004", "R2", FT, "include")
    assert selection.label_pairs(FT) == [("included", "included"), ("excluded", "included")]


def test_pending_lists_only_the_records_of_each_reviewer(selection):
    assert selection.pending(FT) == {"R1": ["R00001", "R00003", "R00004"],
                                     "R2": ["R00002", "R00003", "R00004"]}


def test_title_and_abstract_stay_shared(selection):
    assert selection.reviewers_for("R00001", TA) == ("R1", "R2")
    assert not selection.is_divided(TA) and selection.is_divided(FT)


@pytest.mark.parametrize("mapping, message", [
    ({"R00001": ["R1"], "R00002": ["R2"], "R00003": ["R1"]}, "have no reviewer"),
    ({rid: ["R1"] for rid in IDS}, "at least one record must be read by both"),
    ({**{rid: ["R1", "R2"] for rid in IDS}, "R00001": ["R3"]}, "one or both of R1, R2"),
    ({**{rid: ["R1", "R2"] for rid in IDS}, "R00001": []}, "one or both of R1, R2"),
    ({**{rid: ["R1", "R2"] for rid in IDS}, "R09999": ["R1"]}, "not in scope"),
])
def test_assignment_checks(settings, mapping, message):
    s = Selection(settings, IDS)
    for rid in IDS:
        s.resolve(rid, TA, "include", None, "in scope")
    with pytest.raises(ReviewError, match=message):
        s.assign(FT, mapping)


def test_the_assignment_is_fixed_once_the_stage_has_started(selection):
    selection.decide("R00001", "R1", FT, "include")
    with pytest.raises(ReviewError, match="has started"):
        selection.assign(FT, {rid: ["R1", "R2"] for rid in IDS})


def test_assignment_round_trip(selection, settings):
    data = selection.assignments_to_dict()
    assert data["ft"]["R00004"] == ["R1", "R2"]              # reviewers in settings order
    copy = Selection(settings, IDS, [d for d in selection.all_decisions()], assignments=data)
    assert copy.reviewers_for("R00002", FT) == ("R2",)


# -- the whole stage through the command line ---------------------------------------

def _title_and_abstract(folder, data_dir):
    """The title-and-abstract part of the hand-checked review: R00001, R00002
    and R00006 reach the full text."""
    cli = Cli(folder / "review")
    cli.init()
    cli.import_files([data_dir / "acm.bib"], "acm")
    cli.import_files([data_dir / "scopus.ris"], "scopus")
    cli.import_files([data_dir / "ieee.csv"], "ieee")
    cli.dedup()
    for reviewer, decisions in (("R1", R1_SHEET), ("R2", R2_SHEET)):
        sheet = folder / f"{reviewer}_ta.csv"
        cli.export("screening", sheet, reviewer, TA)
        _fill(sheet, decisions, "utf-8-sig")
        cli.screen_from_csv(sheet, reviewer, TA)
    cli.resolve("R00002", TA, "include", None, "dataset paper, useful for RQ2")
    cli.resolve("R00008", TA, "exclude", "NO_RESULTS", "no numbers on a declared dataset")
    return cli


def test_divided_full_text_from_assignment_to_extraction(tmp_path, data_dir):
    cli = _title_and_abstract(tmp_path, data_dir)
    plan = tmp_path / "assegnazione_ft.csv"
    plan.write_text("﻿record_id;reviewers\nR00001;R1\nR00002;R1+R2\nR00006;R1+R2\n",
                    encoding="utf-8")
    assert cli.assign(plan, FT) == "stage ft: 3 records assigned (R1 only: 1, R2 only: 0, both: 2)"
    saved = json.loads((tmp_path / "review" / "assignments.json").read_text(encoding="utf-8"))
    assert saved == {"ft": {"R00001": ["R1"], "R00002": ["R1", "R2"], "R00006": ["R1", "R2"]}}

    # each reviewer's sheet lists only her records
    for reviewer, expected in (("R1", ["R00001", "R00002", "R00006"]), ("R2", ["R00002", "R00006"])):
        cli.export("screening", tmp_path / f"{reviewer}_ft.csv", reviewer, FT)
        with open(tmp_path / f"{reviewer}_ft.csv", encoding="utf-8-sig") as handle:
            assert [r["record_id"] for r in csv.DictReader(handle, delimiter=";")] == expected

    # R1 works in Excel: the reading sheet has a column 'id' and a sheet of instructions first
    header = ["id", "campione", "decision", "reason", "task", "network", "note"]
    r1 = tmp_path / "Lettura_R1.xlsx"
    write_xlsx(r1, {"Istruzioni": [["Lettura del testo integrale"]],
                    "Lettura": [header,
                                ["R00001", "no", "include", "", "rilevamento", "YOLOv8n", ""],
                                ["R00002", "sì", "include", "", "segmentazione", "SegFormer-B0", ""],
                                ["R00006", "sì", "exclude", "NO_RESULTS", "", "", "solo proposta"]]})
    assert "3 decisions changed" in cli.screen_from_csv(r1, "R1", FT)
    # R2 saves her sheet as CSV from Excel
    r2 = tmp_path / "Lettura_R2.csv"
    r2.write_text("﻿id;decision;reason;task;network\n"
                  "R00002;include;;segmentazione;SegFormer-B2\n"
                  "R00006;include;;rilevamento;YOLOv5s\n", encoding="utf-8")
    cli.screen_from_csv(r2, "R2", FT)

    with pytest.raises(ReviewError, match="R00001 is assigned to R1"):
        cli.screen("R00001", "R2", FT, "include")
    assert "records: 2 (read by both reviewers)" in cli.kappa(FT)
    assert cli.disagreements(FT).startswith("R00006: R1=excluded (NO_RESULTS)  R2=included")
    cli.resolve("R00006", FT, "exclude", "NO_RESULTS", "no experiments on a dataset")

    counts = cli.counts()
    assert "studies included: 2" in counts and "excluded NO_RESULTS: 1" in counts
    assert "all counts add up" in counts and "not finished" not in counts

    out = tmp_path / "extraction.csv"
    message = cli.export("extraction", out, sheets=[("R1", r1), ("R2", r2)])
    with open(out, encoding="utf-8-sig") as handle:
        rows = {r["id"]: r for r in csv.DictReader(handle, delimiter=";")}
    assert list(rows) == ["R00001", "R00002"]
    assert rows["R00001"]["network"] == "YOLOv8n"
    assert rows["R00002"]["network"] == "SegFormer-B0"   # read by both: the first reviewer's values
    assert rows["R00002"]["type"] in ("peer-reviewed", "preprint")
    assert message.endswith("(2 rows, 28 empty cells)")  # 16 form fields, 2 filled: 2 x 14

    with pytest.raises(ReviewError, match="has started"):
        cli.assign(plan, FT)


def test_assign_from_the_command_line_reports_errors(tmp_path, data_dir, capsys):
    _title_and_abstract(tmp_path, data_dir)
    plan = tmp_path / "plan.csv"
    plan.write_text("record_id,reviewers\nR00001,R1\nR00001,R2\n", encoding="utf-8")
    code = main(["--project", str(tmp_path / "review"), "assign", "--stage", "ft",
                 "--from-file", str(plan)])
    assert code == 1 and "plan.csv, line 3: R00001 appears twice" in capsys.readouterr().err
    plan.write_text("record_id,reviewers\nR00001,R1\n", encoding="utf-8")
    assert main(["--project", str(tmp_path / "review"), "assign", "--stage", "ft",
                 "--from-csv", str(plan)]) == 1
    assert "2 records in scope have no reviewer" in capsys.readouterr().err


def test_a_workbook_without_the_needed_columns_is_refused(tmp_path, data_dir):
    cli = _title_and_abstract(tmp_path, data_dir)
    book = tmp_path / "wrong.xlsx"
    write_xlsx(book, {"Foglio1": [["titolo", "decisione"], ["x", "include"]]})
    with pytest.raises(ReviewError, match="no sheet has the columns"):
        cli.screen_from_csv(book, "R1", TA)
