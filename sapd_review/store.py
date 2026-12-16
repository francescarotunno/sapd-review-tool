"""Data files of a review project (JSON, readable and versionable).

project/
  settings.json     settings of the review (copied from the defaults by `init`)
  imports.json      one line per imported file: name, source, records, SHA-256
  imported.json     every imported record, with its id (before deduplication)
  records.json      the unique records after deduplication
  duplicates.json   every removed record, with the kept record and the criterion
  decisions.json    every screening decision, with its history
  assignments.json  for a stage divided between the reviewers, who reads each record
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from .errors import ReviewError
from .record import Record
from .dedup import Duplicate
from .selection import Decision


REPLACE_ATTEMPTS = 6


def _replace(tmp: str, path: Path) -> None:
    """os.replace, tried again for a few seconds when Windows refuses it.

    In a folder synchronised by OneDrive (or scanned by an antivirus) the
    target file can be held open for a moment, and the rename then fails with
    PermissionError (WinError 5). Waiting a little is usually enough.
    """
    for attempt in range(1, REPLACE_ATTEMPTS + 1):
        try:
            os.replace(tmp, path)
            return
        except PermissionError as exc:
            if attempt == REPLACE_ATTEMPTS:
                raise ReviewError(
                    f"cannot write {path}: the file is in use by another program. "
                    f"If the folder is synchronised by OneDrive, pause the "
                    f"synchronisation and run the command again") from exc
            time.sleep(0.2 * attempt)


def write_text_atomic(path: Path, text: str) -> None:
    """Write to a temporary file and rename it, so no half-written file remains."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        _replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


class ProjectStore:
    FILES = ("imports", "imported", "records", "duplicates", "decisions", "assignments")

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def path(self, name: str) -> Path:
        return self.folder / f"{name}.json"

    @property
    def settings_path(self) -> Path:
        return self.folder / "settings.json"

    def exists(self, name: str) -> bool:
        return self.path(name).exists()

    def require_project(self) -> None:
        if not self.settings_path.exists():
            raise ReviewError(
                f"'{self.folder}' is not a review project: run 'init' first")

    # -- generic JSON -------------------------------------------------------
    def _load(self, name: str, default):
        path = self.path(name)
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ReviewError(f"{path}: invalid JSON at line {exc.lineno}: {exc.msg}") from None

    def _save(self, name: str, data) -> None:
        text = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        write_text_atomic(self.path(name), text)

    # -- typed access -------------------------------------------------------
    def load_imports(self) -> list[dict]:
        return self._load("imports", [])

    def save_imports(self, imports: list[dict]) -> None:
        self._save("imports", imports)

    def load_imported(self) -> list[Record]:
        return [Record.from_dict(d) for d in self._load("imported", [])]

    def save_imported(self, records: list[Record]) -> None:
        self._save("imported", [r.to_dict() for r in records])

    def load_records(self) -> list[Record]:
        if not self.exists("records"):
            raise ReviewError("no deduplicated records yet: run 'dedup' first")
        return [Record.from_dict(d) for d in self._load("records", [])]

    def save_records(self, records: list[Record]) -> None:
        self._save("records", [r.to_dict() for r in records])

    def load_duplicates(self) -> list[Duplicate]:
        return [Duplicate.from_dict(d) for d in self._load("duplicates", [])]

    def save_duplicates(self, duplicates: list[Duplicate]) -> None:
        self._save("duplicates", [d.to_dict() for d in duplicates])

    def load_decisions(self) -> list[Decision]:
        return [Decision.from_dict(d) for d in self._load("decisions", [])]

    def save_decisions(self, decisions: list[Decision]) -> None:
        self._save("decisions", [d.to_dict() for d in decisions])

    def load_assignments(self) -> dict[str, dict[str, list[str]]]:
        return self._load("assignments", {})

    def save_assignments(self, assignments: dict[str, dict[str, list[str]]]) -> None:
        self._save("assignments", assignments)
