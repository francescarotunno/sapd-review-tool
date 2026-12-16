"""Template Method pattern: every output is written with the same steps.

Abstract class:  Exporter.export(data, path)  -- the template method
Steps:           collect(data) -> rows   (abstract)
                 format(rows)  -> text   (abstract)
                 write(text, path)       (common: atomic write)
Concrete:        ScreeningSheetExporter, ExtractionSheetExporter,
                 BibliographyExporter, PrismaCountsExporter
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from .counts import PrismaCounter
from .errors import ExportError
from .record import Record
from .selection import Included, Selection, Stage
from .settings import CONSENSUS, Settings
from .store import write_text_atomic


@dataclass
class ReviewData:
    """Everything an exporter may need, already loaded from the data files."""

    settings: Settings
    imports: list[dict]
    imported_ids: list[str]
    records: list[Record]
    duplicates: list
    selection: Selection

    def record(self, record_id: str) -> Record:
        return next(r for r in self.records if r.id == record_id)

    def included(self) -> list[Record]:
        ids = [rid for rid in self.selection.in_scope(Stage.FULL_TEXT)
               if isinstance(self.selection.state_of(rid, CONSENSUS, Stage.FULL_TEXT), Included)]
        return [self.record(rid) for rid in ids]


def _csv_text(header: list[str], rows: list[dict], delimiter: str = ",") -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=header, lineterminator="\n",
                            delimiter=delimiter)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _sheet_text(header: list[str], rows: list[dict]) -> str:
    """CSV for a sheet that the reviewers fill in with Excel.

    Excel with Italian (and most European) settings opens a CSV by double-click
    only if the separator is ';', and reads the accents correctly only if the
    file starts with the UTF-8 byte order mark.
    """
    return "\ufeff" + _csv_text(header, rows, delimiter=";")


class Exporter(ABC):
    """Abstract class with the template method."""

    def export(self, data: ReviewData, path: Path) -> int:
        """Template method: do not redefine it in the subclasses."""
        rows = self.collect(data)
        text = self.format(rows)
        self.write(text, Path(path))
        return len(rows)

    @abstractmethod
    def collect(self, data: ReviewData) -> list[dict]:
        """Take from the data the rows of this output."""

    @abstractmethod
    def format(self, rows: list[dict]) -> str:
        """Turn the rows into the text of the file."""

    def write(self, text: str, path: Path) -> None:
        write_text_atomic(path, text)


# --------------------------------------------------------------------------

class ScreeningSheetExporter(Exporter):
    """CSV for one reviewer: the records to screen, with only their own decisions."""

    HEADER = ["record_id", "title", "authors", "year", "venue", "doi", "abstract",
              "decision", "reason"]

    def __init__(self, reviewer: str, stage: Stage):
        self.reviewer = reviewer
        self.stage = stage

    def collect(self, data: ReviewData) -> list[dict]:
        if self.reviewer not in data.settings.reviewers:
            raise ExportError(f"unknown reviewer '{self.reviewer}'")
        rows = []
        for rid in data.selection.in_scope(self.stage):
            if self.reviewer not in data.selection.reviewers_for(rid, self.stage):
                continue  # a divided stage: this record is read by the other reviewer
            record = data.record(rid)
            state = data.selection.state_of(rid, self.reviewer, self.stage)
            decision = {"included": "include", "excluded": "exclude"}.get(state.name, "")
            rows.append({"record_id": rid, "title": record.title,
                         "authors": "; ".join(record.authors),
                         "year": record.year or "", "venue": record.venue,
                         "doi": record.doi or "", "abstract": record.abstract,
                         "decision": decision, "reason": state.reason or ""})
        return rows

    def format(self, rows: list[dict]) -> str:
        return _sheet_text(self.HEADER, rows)


class ExtractionSheetExporter(Exporter):
    """CSV with one row per included study and the fields of the extraction form.

    The bibliographic fields are filled in from the records. The others come
    from the values given (taken from the reviewers' reading sheets) or are
    left empty for the reviewers, who write 'not stated' when the paper does
    not give a value.
    """

    BIBLIOGRAPHIC = ("id", "authors_year", "venue", "doi", "type")

    def __init__(self, fields: list[str], values: dict[str, dict[str, str]] | None = None):
        self.fields = fields
        self.values = values or {}
        self.empty_cells = 0

    def collect(self, data: ReviewData) -> list[dict]:
        rows = []
        for record in data.included():
            first = record.authors[0] if record.authors else "not stated"
            known = {"id": record.id,
                     "authors_year": f"{first}{' et al.' if len(record.authors) > 1 else ''}"
                                     f" ({record.year or 'n.d.'})",
                     "venue": record.venue or "not stated",
                     "doi": record.doi or "not stated",
                     "type": "preprint" if record.is_preprint else "peer-reviewed"}
            filled = self.values.get(record.id, {})
            rows.append({name: known[name] if name in known else filled.get(name, "")
                         for name in self.fields})
        self.empty_cells = sum(1 for row in rows for name in self.fields
                               if name not in self.BIBLIOGRAPHIC and not row[name])
        return rows

    def format(self, rows: list[dict]) -> str:
        return _sheet_text(self.fields, rows)


class BibliographyExporter(Exporter):
    """BibTeX of the included studies. Every entry must have a DOI."""

    _CONFERENCE = re.compile(r"conference|proceedings|workshop|symposium", re.I)

    def collect(self, data: ReviewData) -> list[dict]:
        included = data.included()
        missing = [r.id for r in included if not r.doi]
        if missing:
            raise ExportError(
                "these included studies have no DOI, add it to records.json or "
                f"check the source: {', '.join(missing)}")
        rows, used = [], set()
        for record in included:
            key = base = self._key(record)
            suffix = ord("a")
            while key in used:
                key = f"{base}{chr(suffix)}"
                suffix += 1
            used.add(key)
            rows.append({"key": key, "record": record})
        return rows

    @staticmethod
    def _ascii(text: str) -> str:
        text = unicodedata.normalize("NFKD", text)
        return re.sub(r"[^A-Za-z0-9]", "", text.encode("ascii", "ignore").decode())

    def _key(self, record: Record) -> str:
        surname = "anon"
        if record.authors:
            author = record.authors[0]
            if "," in author:
                surname = author.split(",")[0]
            else:
                tokens = author.split()
                looks_initial = len(tokens) > 1 and (tokens[-1].endswith(".") or len(tokens[-1]) <= 2)
                surname = tokens[0] if looks_initial else tokens[-1]
        words = [w for w in re.findall(r"[A-Za-z0-9]+", record.title)
                 if w.lower() not in {"a", "an", "the", "on", "of", "for", "and", "in", "to"}]
        first_word = words[0] if words else "untitled"
        return f"{self._ascii(surname).lower()}{record.year or 'nd'}{self._ascii(first_word).lower()}"

    @staticmethod
    def _escape(value: str) -> str:
        return re.sub(r"(?<!\\)([&%#])", r"\\\1", value)

    def format(self, rows: list[dict]) -> str:
        entries = []
        for row in rows:
            r: Record = row["record"]
            if r.is_preprint:
                kind, venue_field = "misc", ("howpublished", r.venue or "arXiv preprint")
            elif self._CONFERENCE.search(r.venue):
                kind, venue_field = "inproceedings", ("booktitle", r.venue)
            else:
                kind, venue_field = "article", ("journal", r.venue)
            fields = [("title", r.title), ("author", " and ".join(r.authors)),
                      ("year", str(r.year) if r.year else ""), venue_field, ("doi", r.doi)]
            if r.is_preprint:
                fields.append(("note", "Preprint"))
            body = ",\n".join(f"  {name} = {{{self._escape(value)}}}"
                              for name, value in fields if value)
            entries.append(f"@{kind}{{{row['key']},\n{body}\n}}\n")
        return "\n".join(entries)


class PrismaCountsExporter(Exporter):
    """CSV with the numbers of the PRISMA 2020 flow diagram."""

    def __init__(self, counter: PrismaCounter | None = None):
        self.counter = counter or PrismaCounter()

    def collect(self, data: ReviewData) -> list[dict]:
        c = self.counter.count(data.imports, data.imported_ids, data.duplicates, data.selection)
        if not c.complete:
            raise ExportError(
                f"screening is not finished ({c.pending_title_abstract} records pending on "
                f"title/abstract, {c.pending_full_text} on full text); run 'counts' to see them")
        rows = [{"item": f"identified_{source}", "value": n}
                for source, n in c.identified_by_source.items()]
        rows += [{"item": "identified_total", "value": c.identified},
                 {"item": "duplicates_removed", "value": c.duplicates_removed},
                 {"item": "records_screened", "value": c.screened},
                 {"item": "records_excluded", "value": c.excluded_title_abstract}]
        rows += [{"item": f"records_excluded_{reason}", "value": n}
                 for reason, n in c.excluded_title_abstract_by_reason.items()]
        rows += [{"item": "reports_sought", "value": c.sought_full_text},
                 {"item": "reports_not_retrieved", "value": c.not_retrieved},
                 {"item": "reports_assessed", "value": c.assessed_full_text}]
        rows += [{"item": f"reports_excluded_{reason}", "value": n}
                 for reason, n in c.excluded_full_text_by_reason.items()]
        rows += [{"item": "studies_included", "value": c.included}]
        return rows

    def format(self, rows: list[dict]) -> str:
        return _csv_text(["item", "value"], rows)
