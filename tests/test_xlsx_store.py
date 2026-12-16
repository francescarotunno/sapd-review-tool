"""Reading .xlsx files and writing the project files on a busy Windows folder."""

import os

import pytest

from sapd_review import store
from sapd_review.errors import ReviewError
from sapd_review.store import REPLACE_ATTEMPTS, write_text_atomic
from sapd_review.xlsx import read_sheets, sheet_names
from xlsx_helper import write_xlsx


@pytest.mark.parametrize("shared", [True, False])
def test_reads_texts_numbers_and_gaps(tmp_path, shared):
    path = tmp_path / "book.xlsx"
    write_xlsx(path, {"Istruzioni": [["Lettura del testo integrale"]],
                      "Lettura": [["id", "decision", "speed"],
                                  ["R00001", "include", 22],
                                  None,                               # an empty row
                                  ["R00003", None, "à è ì & <ok>"]]}, shared=shared)
    sheets = read_sheets(path)
    assert list(sheets) == ["Istruzioni", "Lettura"] == sheet_names(path)
    assert sheets["Lettura"] == [["id", "decision", "speed"],
                                 ["R00001", "include", "22"],
                                 [],
                                 ["R00003", "", "à è ì & <ok>"]]


def test_a_file_that_is_not_xlsx_is_a_clear_error(tmp_path):
    bad = tmp_path / "sheet.xlsx"
    bad.write_text("record_id;decision\n", encoding="utf-8")
    with pytest.raises(ReviewError, match="not an Excel .xlsx file"):
        read_sheets(bad)
    with pytest.raises(ReviewError, match="file not found"):
        read_sheets(tmp_path / "missing.xlsx")


def test_write_tries_again_when_the_file_is_held(tmp_path, monkeypatch):
    real_replace, calls = os.replace, []

    def held_twice(src, dst):
        calls.append(dst)
        if len(calls) < 3:
            raise PermissionError(13, "Access is denied")
        real_replace(src, dst)

    monkeypatch.setattr(store.os, "replace", held_twice)
    monkeypatch.setattr(store.time, "sleep", lambda seconds: None)
    target = tmp_path / "decisions.json"
    write_text_atomic(target, "[]\n")
    assert target.read_text(encoding="utf-8") == "[]\n" and len(calls) == 3


def test_write_gives_up_with_a_clear_error_and_no_leftovers(tmp_path, monkeypatch):
    def always_held(src, dst):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(store.os, "replace", always_held)
    waits = []
    monkeypatch.setattr(store.time, "sleep", waits.append)
    target = tmp_path / "decisions.json"
    target.write_text("old\n", encoding="utf-8")
    with pytest.raises(ReviewError, match="OneDrive"):
        write_text_atomic(target, "new\n")
    assert target.read_text(encoding="utf-8") == "old\n"
    assert [p.name for p in tmp_path.iterdir()] == ["decisions.json"]  # no .tmp file left
    assert len(waits) == REPLACE_ATTEMPTS - 1
