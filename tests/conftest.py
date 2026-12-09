from pathlib import Path

import pytest

from sapd_review.record import Record
from sapd_review.settings import DEFAULT_SETTINGS_FILE, Settings

DATA = Path(__file__).parent / "data"


@pytest.fixture
def data_dir() -> Path:
    return DATA


@pytest.fixture
def settings() -> Settings:
    return Settings.load(DEFAULT_SETTINGS_FILE)


def make_record(rid, title, doi=None, preprint=False, authors=None, year=2024, venue="Venue"):
    return Record(id=rid, title=title, authors=authors or ["Rossi, Mario"], year=year,
                  doi=doi, venue=venue, source="test", is_preprint=preprint)


@pytest.fixture
def fixed_clock():
    return lambda: "2026-12-01T10:00:00+00:00"
