"""The common record: the one form that every imported paper takes."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field

_DOI_PREFIXES = ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/",
                 "http://dx.doi.org/", "doi.org/", "doi:")


def clean_doi(value: str | None) -> str | None:
    """Return the DOI in lower case without URL or 'doi:' prefix, or None."""
    if value is None:
        return None
    doi = value.strip().lower()
    for prefix in _DOI_PREFIXES:
        if doi.startswith(prefix):
            doi = doi[len(prefix):].strip()
    return doi or None


def normalise_title(title: str) -> str:
    """Lower case, no accents, no punctuation, single spaces."""
    text = unicodedata.normalize("NFKD", title)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^0-9a-z]+", " ", text.lower())
    return " ".join(text.split())


def parse_year(value: str | int | None) -> int | None:
    """Take the first four-digit year in the value, or None."""
    if value is None:
        return None
    match = re.search(r"(19|20)\d{2}", str(value))
    return int(match.group(0)) if match else None


@dataclass
class Record:
    """One paper, in the same form whatever the database it came from."""

    id: str
    title: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    venue: str = ""
    abstract: str = ""
    source: str = ""
    is_preprint: bool = False
    origin: str = ""  # file and position of the entry, for traceability

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Record":
        return cls(**data)
