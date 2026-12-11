"""Adapter pattern: one adapter for each export format.

Target:  RecordAdapter.read(path) -> list[Record]
Adapters: BibtexAdapter, RisAdapter, CsvAdapter, ArxivAdapter
Adaptees: BibtexParser, RisParser, ArxivAtomParser (our parsers),
          csv.DictReader (standard library)
Client:  Importer
"""

from __future__ import annotations

import csv
import io
import re
from abc import ABC, abstractmethod
from pathlib import Path

from ..errors import ImportFormatError
from ..record import Record, clean_doi, parse_year
from .parsers import ArxivAtomParser, BibtexParser, RisParser


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ImportFormatError(f"file not found: {path}") from None
    except UnicodeDecodeError as exc:
        raise ImportFormatError(f"{path.name}: not UTF-8 text ({exc.reason})") from None


def _split_authors(value: str, separator: str) -> list[str]:
    return [a.strip() for a in value.split(separator) if a.strip()]


class RecordAdapter(ABC):
    """Target: reads one exported file and returns the records in it.

    The records have no id yet (empty string): the Importer gives the ids.
    """

    def __init__(self, source: str):
        self.source = source
        # number of results of the whole query, when the format says it (arXiv only)
        self.reported_total: int | None = None

    @abstractmethod
    def read(self, path: Path) -> list[Record]:
        """Return one Record for each entry of the file."""

    def _make_record(self, *, title: str, authors: list[str], year, doi,
                     venue: str, abstract: str, preprint_hint: bool,
                     origin: str) -> Record:
        if not title or not title.strip():
            raise ImportFormatError(f"{origin}: entry without a title")
        doi_clean = clean_doi(doi)
        is_preprint = (preprint_hint or self.source.lower() == "arxiv"
                       or (doi_clean or "").startswith("10.48550/arxiv")
                       or "arxiv" in venue.lower())
        return Record(id="", title=" ".join(title.split()), authors=authors,
                      year=parse_year(year), doi=doi_clean, venue=" ".join(venue.split()),
                      abstract=" ".join(abstract.split()), source=self.source,
                      is_preprint=is_preprint, origin=origin)


class BibtexAdapter(RecordAdapter):
    """Adapts BibtexParser entries (keys 'title', 'author', 'doi'...) to Record."""

    def __init__(self, source: str, parser: BibtexParser | None = None):
        super().__init__(source)
        self.parser = parser or BibtexParser()

    def read(self, path: Path) -> list[Record]:
        entries = self.parser.parse(_read_text(path), path.name)
        records = []
        for entry in entries:
            venue = (entry.get("journal") or entry.get("booktitle")
                     or entry.get("publisher") or entry.get("howpublished") or "")
            hint = ("arxiv" in entry.get("archiveprefix", "").lower()
                    or "arxiv" in entry.get("eprinttype", "").lower())
            records.append(self._make_record(
                title=entry.get("title", ""),
                authors=_split_authors(entry.get("author", ""), " and "),
                year=entry.get("year") or entry.get("date"),
                doi=entry.get("doi"),
                venue=venue,
                abstract=entry.get("abstract", ""),
                preprint_hint=hint,
                origin=f"{path.name}#{entry['ID']}",
            ))
        return records


class RisAdapter(RecordAdapter):
    """Adapts RisParser records (tags 'TI', 'AU', 'DO'...) to Record.

    The venue is the first of T2, JO, JF, BT, C3 and PB: conference papers
    exported by ACM or Zotero give the proceedings title only in C3, and the
    publisher (PB) is used only when nothing better is there.
    """

    def __init__(self, source: str, parser: RisParser | None = None):
        super().__init__(source)
        self.parser = parser or RisParser()

    @staticmethod
    def _first(rec: dict, *tags: str) -> str:
        for tag in tags:
            if rec.get(tag) and rec[tag][0]:
                return rec[tag][0]
        return ""

    def read(self, path: Path) -> list[Record]:
        raw_records = self.parser.parse(_read_text(path), path.name)
        records = []
        for index, rec in enumerate(raw_records, start=1):
            authors = rec.get("AU", []) or rec.get("A1", [])
            records.append(self._make_record(
                title=self._first(rec, "TI", "T1"),
                authors=[a.strip() for a in authors if a.strip()],
                year=self._first(rec, "PY", "Y1", "DA"),
                doi=self._first(rec, "DO") or None,
                venue=self._first(rec, "T2", "JO", "JF", "BT", "C3", "PB"),
                abstract=self._first(rec, "AB", "N2"),
                preprint_hint=False,
                origin=f"{path.name}#{index}",
            ))
        return records


class CsvAdapter(RecordAdapter):
    """Adapts the rows of csv.DictReader to Record.

    Every database names its columns in its own way, so the adapter receives
    a mapping from our field names to the column names of that database
    (from the settings file). 'title' is required; the other columns may be
    missing from the mapping.
    """

    FIELDS = ("title", "authors", "year", "doi", "venue", "abstract")

    def __init__(self, source: str, mapping: dict[str, str], author_separator: str = ";"):
        super().__init__(source)
        if "title" not in mapping:
            raise ImportFormatError(f"CSV mapping for '{source}' has no 'title' column")
        unknown = set(mapping) - set(self.FIELDS)
        if unknown:
            raise ImportFormatError(
                f"CSV mapping for '{source}' has unknown fields: {sorted(unknown)}")
        self.mapping = mapping
        self.author_separator = author_separator

    def read(self, path: Path) -> list[Record]:
        text = _read_text(path)
        reader = csv.DictReader(io.StringIO(text, newline=""))
        header = reader.fieldnames or []
        missing = [col for col in self.mapping.values() if col not in header]
        if missing:
            raise ImportFormatError(
                f"{path.name}: columns {missing} not found; the file has {header}")
        records = []
        for row in reader:
            index = reader.line_num
            if None in row:
                raise ImportFormatError(f"{path.name}, line {index}: more values than columns")

            def col(name: str) -> str:
                column = self.mapping.get(name)
                return (row.get(column) or "") if column else ""

            records.append(self._make_record(
                title=col("title"),
                authors=_split_authors(col("authors"), self.author_separator),
                year=col("year"),
                doi=col("doi") or None,
                venue=col("venue"),
                abstract=col("abstract"),
                preprint_hint=False,
                origin=f"{path.name}#line{index}",
            ))
        return records


class ArxivAdapter(RecordAdapter):
    """Adapts the entries of the arXiv API feed ('summary', 'journal_ref'...) to Record.

    arXiv has no export of search results in BibTeX, RIS or CSV: the results
    are downloaded from the API as an Atom XML file and read here.

    - If the authors declared the DOI of the published version (<arxiv:doi>),
      the record takes that DOI and the journal reference as venue, and it is
      not marked as a preprint: the paper has been published. The DOI strategy
      then joins it with the same paper found in the other databases.
    - Otherwise the record is a preprint, with the DOI that arXiv gives to
      every paper (10.48550/arXiv.<id>) and venue 'arXiv'.
    """

    _VERSION = re.compile(r"v\d+$")

    def __init__(self, source: str, parser: ArxivAtomParser | None = None):
        super().__init__(source)
        self.parser = parser or ArxivAtomParser()

    def read(self, path: Path) -> list[Record]:
        entries = self.parser.parse(_read_text(path), path.name)
        self.reported_total = self.parser.total_results
        records = []
        for entry in entries:
            arxiv_id = self._VERSION.sub("", entry["id"].split("/abs/")[-1])
            if not arxiv_id:
                raise ImportFormatError(f"{path.name}#{entry['position']}: entry without an arXiv id")
            published = entry["doi"] is not None
            record = self._make_record(
                title=entry["title"],
                authors=[a for a in entry["authors"] if a],
                year=entry["published"],
                doi=entry["doi"] if published else f"10.48550/arXiv.{arxiv_id}",
                venue=entry["journal_ref"] if published else "arXiv",
                abstract=entry["summary"],
                preprint_hint=not published,
                origin=f"{path.name}#arXiv:{arxiv_id}",
            )
            record.is_preprint = not published
            records.append(record)
        return records
