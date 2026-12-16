"""Facade pattern: Cli is the only entry point of the tool.

Each command of the command line is one method of Cli. Cli loads the data
files, calls the modules in the right order, saves the result and returns a
short summary. It contains no logic of its own: the work is done by the
modules (Importer, Deduplicator, Selection, KappaCalculator, PrismaCounter,
exporters).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import re
import shutil
import sys
from pathlib import Path

from .counts import PrismaCounter, incomplete_queries
from .dedup import Deduplicator
from .errors import ReviewError
from .exporters import (BibliographyExporter, ExtractionSheetExporter, PrismaCountsExporter,
                        ReviewData, ScreeningSheetExporter)
from .importing import Importer
from .kappa import KappaCalculator
from .selection import Included, Selection, Stage
from .settings import DEFAULT_SETTINGS_FILE, Settings
from .store import ProjectStore
from .xlsx import read_sheets

EXPORT_KINDS = ("screening", "extraction", "bibliography", "prisma")
ID_COLUMNS = ("record_id", "id")



def _read_sheet(path: Path) -> str:
    """Text of a screening sheet as saved by Excel or by a text editor.

    Excel saves either 'CSV UTF-8' (with a byte order mark) or 'CSV' in the
    Windows code page (cp1252), and with Italian settings it separates the
    columns with ';'. The separator is read from the header line.
    """
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise ReviewError(f"file not found: {path}") from None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _read_table(path: Path, required: set[str]) -> list[tuple[int, dict]]:
    """Rows of a sheet filled in by a reviewer, as (line number, row).

    The file is a CSV saved by Excel or by a text editor, or an Excel workbook
    (.xlsx), of which the first sheet that has the required columns is read.
    The record id may be in a column 'record_id' or 'id'; in the rows it is
    always under 'record_id'. Rows with no values are left out.
    """
    path = Path(path)
    needed = sorted(required | {"record_id"})

    def fits(header: list[str]) -> bool:
        return bool(set(header) & set(ID_COLUMNS)) and required <= set(header)

    if path.suffix.lower() == ".xlsx":
        sheets = read_sheets(path)
        for rows in sheets.values():
            header = [cell.strip() for cell in rows[0]] if rows else []
            if fits(header):
                table = [(line, dict(zip(header, row + [""] * (len(header) - len(row)))))
                         for line, row in enumerate(rows[1:], start=2)]
                break
        else:
            raise ReviewError(f"{path.name}: no sheet has the columns {needed} "
                              f"(sheets: {', '.join(sheets) or 'none'})")
    else:
        text = _read_sheet(path)
        first_line = text.split("\n", 1)[0]
        delimiter = max((",", ";", "\t"), key=first_line.count)
        reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
        header = [name.strip() for name in reader.fieldnames or []]
        if not fits(header):
            raise ReviewError(f"{path.name}: columns {needed} are required")
        reader.fieldnames = header
        table = [(reader.line_num, row) for row in reader]
    id_column = next(name for name in ID_COLUMNS if name in header)
    result = []
    for line, row in table:
        row = {key: (value or "").strip() for key, value in row.items() if key is not None}
        if not any(row.values()):
            continue
        row["record_id"] = row.get(id_column, "")
        result.append((line, row))
    return result


class Cli:
    def __init__(self, project: Path | str):
        self.store = ProjectStore(Path(project))

    # -- helpers ------------------------------------------------------------
    def _settings(self) -> Settings:
        self.store.require_project()
        return Settings.load(self.store.settings_path)

    def _selection(self, settings: Settings) -> Selection:
        records = self.store.load_records()
        return Selection(settings, [r.id for r in records], self.store.load_decisions(),
                         assignments=self.store.load_assignments())

    def _data(self, settings: Settings) -> ReviewData:
        return ReviewData(settings, self.store.load_imports(),
                          [r.id for r in self.store.load_imported()], self.store.load_records(),
                          self.store.load_duplicates(), self._selection(settings))

    # -- commands -----------------------------------------------------------
    def init(self) -> str:
        if self.store.settings_path.exists():
            raise ReviewError(f"'{self.store.folder}' is already a review project")
        self.store.folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DEFAULT_SETTINGS_FILE, self.store.settings_path)
        return f"created project '{self.store.folder}' with settings.json"

    def import_files(self, paths: list[Path], source: str) -> str:
        settings = self._settings()
        if self.store.exists("records"):
            raise ReviewError("deduplication was already run: import every file before 'dedup'")
        importer = Importer(settings)
        imports = self.store.load_imports()
        imported = self.store.load_imported()
        known_hashes = {entry["sha256"]: entry["file"] for entry in imports}
        lines = []
        for path in map(Path, paths):
            if not path.exists():
                raise ReviewError(f"file not found: {path}")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest in known_hashes:
                raise ReviewError(f"{path.name} was already imported (same content as "
                                  f"{known_hashes[digest]})")
            records = importer.import_file(path, source, len(imported) + 1)
            imported.extend(records)
            entry = {"file": path.name, "source": source,
                     "records": len(records), "sha256": digest}
            if importer.last_reported_total is not None:
                entry["query_total"] = importer.last_reported_total
            imports.append(entry)
            known_hashes[digest] = path.name
            lines.append(f"{path.name}: {len(records)} records from {source} "
                         f"({records[0].id}-{records[-1].id})")
            if importer.last_reported_total is not None:
                lines.append(f"  the query has {importer.last_reported_total} results in total: "
                             f"import every page of it")
        # saved only after every file was read: an error leaves nothing half done
        self.store.save_imported(imported)
        self.store.save_imports(imports)
        lines.append(f"total imported: {len(imported)}")
        return "\n".join(lines)

    def dedup(self) -> str:
        settings = self._settings()
        if self.store.load_decisions():
            raise ReviewError("screening has started: running 'dedup' again would change "
                              "the screened records")
        imported = self.store.load_imported()
        if not imported:
            raise ReviewError("nothing imported yet: run 'import' first")
        result = Deduplicator.from_settings(settings).remove_duplicates(imported)
        self.store.save_records(result.unique)
        self.store.save_duplicates(result.duplicates)
        by_criterion: dict[str, int] = {}
        for d in result.duplicates:
            by_criterion[d.criterion] = by_criterion.get(d.criterion, 0) + 1
        detail = ", ".join(f"{k}: {v}" for k, v in sorted(by_criterion.items())) or "none"
        return (f"imported: {len(imported)}\nduplicates removed: {len(result.duplicates)} "
                f"({detail})\nunique records: {len(result.unique)}\n"
                f"details in {self.store.path('duplicates')}")

    def screen(self, record_id: str, reviewer: str, stage: Stage,
               action: str, reason: str | None = None) -> str:
        settings = self._settings()
        selection = self._selection(settings)
        changed = selection.decide(record_id, reviewer, stage, action, reason)
        self.store.save_decisions(selection.all_decisions())
        state = selection.state_of(record_id, reviewer, stage)
        what = state.name + (f" ({state.reason})" if state.reason else "")
        return f"{record_id} {reviewer} {stage.value}: {what}" + ("" if changed else " (unchanged)")

    def screen_from_csv(self, path: Path, reviewer: str, stage: Stage) -> str:
        """Apply a screening sheet filled in by one reviewer (CSV or .xlsx, with
        columns record_id or id, decision, reason). All rows are checked before saving."""
        settings = self._settings()
        selection = self._selection(settings)
        name = Path(path).name
        changed = skipped = 0
        for line, row in _read_table(Path(path), {"decision", "reason"}):
            decision = row["decision"].lower()
            if not decision:
                skipped += 1
                continue
            if decision not in ("include", "exclude"):
                raise ReviewError(f"{name}, line {line}: decision must be "
                                  f"'include', 'exclude' or empty, not '{row['decision']}'")
            reason = row["reason"].upper() or None
            try:
                changed += selection.decide(row["record_id"], reviewer, stage,
                                            decision, reason if decision == "exclude" else None)
            except ReviewError as exc:
                raise ReviewError(f"{name}, line {line}: {exc}") from None
        self.store.save_decisions(selection.all_decisions())
        pending = len(selection.pending(stage)[reviewer])
        return (f"{reviewer} {stage.value}: {changed} decisions changed, {skipped} empty rows, "
                f"{pending} records still to evaluate")

    def assign(self, path: Path, stage: Stage) -> str:
        """Divide a stage between the reviewers, from a file with columns
        record_id (or id) and reviewers ('R1', 'R2' or 'R1+R2')."""
        settings = self._settings()
        selection = self._selection(settings)
        name = Path(path).name
        mapping: dict[str, list[str]] = {}
        for line, row in _read_table(Path(path), {"reviewers"}):
            rid = row["record_id"]
            if rid in mapping:
                raise ReviewError(f"{name}, line {line}: {rid} appears twice")
            mapping[rid] = [r.strip() for r in re.split(r"[+,]", row["reviewers"]) if r.strip()]
        selection.assign(stage, mapping)
        self.store.save_assignments(selection.assignments_to_dict())
        r1, r2 = settings.reviewers
        only = {r: sum(1 for readers in mapping.values() if readers == [r]) for r in (r1, r2)}
        both = len(mapping) - only[r1] - only[r2]
        return (f"stage {stage.value}: {len(mapping)} records assigned "
                f"({r1} only: {only[r1]}, {r2} only: {only[r2]}, both: {both})")

    def disagreements(self, stage: Stage) -> str:
        settings = self._settings()
        selection = self._selection(settings)
        r1, r2 = settings.reviewers
        items = selection.disagreements(stage)
        if not items:
            return f"no open disagreements at stage {stage.value}"

        def show(state):
            return state.name + (f" ({state.reason})" if state.reason else "")
        lines = [f"{d.record_id}: {r1}={show(d.first)}  {r2}={show(d.second)}"
                 + ("  [reason only]" if d.only_reason else "") for d in items]
        lines.append(f"{len(items)} open disagreements: use 'resolve' for each one")
        return "\n".join(lines)

    def kappa(self, stage: Stage) -> str:
        settings = self._settings()
        selection = self._selection(settings)
        result = KappaCalculator().compute(selection.label_pairs(stage))
        r1, r2 = settings.reviewers
        shared = " (read by both reviewers)" if selection.is_divided(stage) else ""
        lines = [f"records: {result.n}{shared}",
                 f"observed agreement p_o = {result.observed:.4f}",
                 f"expected agreement p_e = {result.expected:.4f}",
                 f"Cohen's kappa = {result.kappa:.4f}",
                 f"table ({r1} rows, {r2} columns):"]
        for (a, b), n in sorted(result.table.items()):
            lines.append(f"  {a:>9} / {b:<9} {n}")
        if result.kappa < 0.6:
            lines.append("kappa is below 0.6: document and discuss the disagreements")
        return "\n".join(lines)

    def resolve(self, record_id: str, stage: Stage, action: str,
                reason: str | None, note: str) -> str:
        settings = self._settings()
        selection = self._selection(settings)
        selection.resolve(record_id, stage, action, reason, note)
        self.store.save_decisions(selection.all_decisions())
        return f"{record_id} consensus {stage.value}: {action}" + (f" ({reason})" if reason else "")

    def counts(self) -> str:
        settings = self._settings()
        data = self._data(settings)
        c = PrismaCounter().count(data.imports, data.imported_ids, data.duplicates, data.selection)
        lines = [f"warning: {text}" for text in incomplete_queries(data.imports)]
        lines += ["Identification"]
        lines += [f"  records from {s}: {n}" for s, n in c.identified_by_source.items()]
        lines += [f"  duplicates removed: {c.duplicates_removed}",
                  "Screening (title and abstract)",
                  f"  records screened: {c.screened}",
                  f"  records excluded: {c.excluded_title_abstract}"]
        lines += [f"    {reason}: {n}" for reason, n in c.excluded_title_abstract_by_reason.items()]
        lines += [f"  still to decide: {c.pending_title_abstract}",
                  "Full text",
                  f"  reports sought: {c.sought_full_text}",
                  f"  reports not retrieved: {c.not_retrieved}",
                  f"  reports assessed: {c.assessed_full_text}"]
        lines += [f"    excluded {reason}: {n}" for reason, n in c.excluded_full_text_by_reason.items()]
        lines += [f"  still to decide: {c.pending_full_text}",
                  "Included",
                  f"  studies included: {c.included}",
                  "all counts add up" + ("" if c.complete else " (screening not finished)")]
        return "\n".join(lines)

    def export(self, kind: str, path: Path, reviewer: str | None = None,
               stage: Stage | None = None,
               sheets: list[tuple[str, Path]] | None = None) -> str:
        settings = self._settings()
        data = self._data(settings)
        if sheets and kind != "extraction":
            raise ReviewError("--sheet is used only with 'export extraction'")
        if kind == "screening":
            if not reviewer or not stage:
                raise ReviewError("export screening needs --reviewer and --stage")
            exporter = ScreeningSheetExporter(reviewer, stage)
        elif kind == "extraction":
            exporter = ExtractionSheetExporter(settings.extraction_fields,
                                               self._extraction_values(settings, data, sheets or []))
        elif kind == "bibliography":
            exporter = BibliographyExporter()
        elif kind == "prisma":
            exporter = PrismaCountsExporter()
        else:
            raise ReviewError(f"unknown export '{kind}' (use {', '.join(EXPORT_KINDS)})")
        rows = exporter.export(data, Path(path))
        if kind == "extraction" and sheets:
            return f"wrote {path} ({rows} rows, {exporter.empty_cells} empty cells)"
        return f"wrote {path} ({rows} rows)"

    @staticmethod
    def _extraction_values(settings: Settings, data: ReviewData,
                           sheets: list[tuple[str, Path]]) -> dict[str, dict[str, str]]:
        """Values of the extraction form for each included study, taken from the
        sheets filled in by the reviewers. A study read by both reviewers takes
        the values of the first reviewer who included it."""
        by_reviewer: dict[str, dict[str, dict]] = {}
        for reviewer, path in sheets:
            if reviewer not in settings.reviewers:
                raise ReviewError(f"unknown reviewer '{reviewer}' "
                                  f"(reviewers: {', '.join(settings.reviewers)})")
            if reviewer in by_reviewer:
                raise ReviewError(f"two sheets given for {reviewer}")
            by_reviewer[reviewer] = {row["record_id"]: row
                                     for _, row in _read_table(Path(path), set())}
        values = {}
        for record in data.included():
            readers = [r for r in data.selection.reviewers_for(record.id, Stage.FULL_TEXT)
                       if record.id in by_reviewer.get(r, {})]
            agreeing = [r for r in readers if isinstance(
                data.selection.state_of(record.id, r, Stage.FULL_TEXT), Included)]
            source = (agreeing or readers or [None])[0]
            if source:
                values[record.id] = by_reviewer[source][record.id]
        return values


# ------------------------------------------------------------------------------

def _stage(value: str) -> Stage:
    try:
        return Stage.parse(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sapd-review", description="Support tool for a PRISMA 2020 systematic review.")
    parser.add_argument("--project", default="review",
                        help="folder of the review project (default: ./review)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="create the project folder with the default settings")

    p = sub.add_parser("import", help="import files exported from a database")
    p.add_argument("files", nargs="+", type=Path)
    p.add_argument("--source", required=True, help="database name, e.g. scopus, ieee, acm, arxiv")

    sub.add_parser("dedup", help="remove duplicates (DOI, then title)")

    p = sub.add_parser("screen", help="record the decision of one reviewer")
    p.add_argument("record_id", nargs="?")
    p.add_argument("--reviewer", required=True)
    p.add_argument("--stage", type=_stage, required=True, help="ta or ft")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--include", action="store_true")
    group.add_argument("--exclude", metavar="REASON")
    group.add_argument("--reset", action="store_true")
    group.add_argument("--from-csv", "--from-file", dest="from_csv", type=Path, metavar="FILE",
                       help="apply a filled-in screening sheet (CSV or .xlsx)")

    p = sub.add_parser("assign", help="divide a stage between the reviewers")
    p.add_argument("--stage", type=_stage, required=True)
    p.add_argument("--from-csv", "--from-file", dest="from_csv", type=Path, metavar="FILE",
                   required=True, help="CSV or .xlsx with columns record_id and reviewers")

    p = sub.add_parser("disagreements", help="list the open disagreements")
    p.add_argument("--stage", type=_stage, required=True)

    p = sub.add_parser("kappa", help="Cohen's kappa between the two reviewers")
    p.add_argument("--stage", type=_stage, required=True)

    p = sub.add_parser("resolve", help="record the final decision after a discussion")
    p.add_argument("record_id")
    p.add_argument("--stage", type=_stage, required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--include", action="store_true")
    group.add_argument("--exclude", metavar="REASON")
    p.add_argument("--note", required=True)

    sub.add_parser("counts", help="show the PRISMA counts")

    p = sub.add_parser("export", help="write an output file")
    p.add_argument("kind", choices=EXPORT_KINDS)
    p.add_argument("path", type=Path)
    p.add_argument("--reviewer")
    p.add_argument("--stage", type=_stage)
    p.add_argument("--sheet", nargs=2, action="append", metavar=("REVIEWER", "FILE"),
                   help="extraction only: a reading sheet filled in by a reviewer (CSV or .xlsx)")
    return parser


def run(argv: list[str]) -> str:
    args = build_parser().parse_args(argv)
    cli = Cli(args.project)
    if args.command == "init":
        return cli.init()
    if args.command == "import":
        return cli.import_files(args.files, args.source)
    if args.command == "dedup":
        return cli.dedup()
    if args.command == "screen":
        if args.from_csv:
            if args.record_id:
                raise ReviewError("give either a record id or --from-csv, not both")
            return cli.screen_from_csv(args.from_csv, args.reviewer, args.stage)
        if not args.record_id:
            raise ReviewError("screen needs a record id (or --from-csv)")
        action = "include" if args.include else "reset" if args.reset else "exclude"
        return cli.screen(args.record_id, args.reviewer, args.stage, action, args.exclude)
    if args.command == "assign":
        return cli.assign(args.from_csv, args.stage)
    if args.command == "disagreements":
        return cli.disagreements(args.stage)
    if args.command == "kappa":
        return cli.kappa(args.stage)
    if args.command == "resolve":
        action = "include" if args.include else "exclude"
        return cli.resolve(args.record_id, args.stage, action, args.exclude, args.note)
    if args.command == "counts":
        return cli.counts()
    if args.command == "export":
        sheets = [(reviewer, Path(file)) for reviewer, file in args.sheet or []]
        return cli.export(args.kind, args.path, args.reviewer, args.stage, sheets)
    raise ReviewError(f"unknown command {args.command}")  # not reachable with argparse


def main(argv: list[str] | None = None) -> int:
    try:
        print(run(sys.argv[1:] if argv is None else argv))
        return 0
    except ReviewError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
