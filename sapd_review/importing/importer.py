"""Client of the Adapter pattern: chooses the adapter and gives the ids."""

from __future__ import annotations

from pathlib import Path

from ..errors import ImportFormatError
from ..record import Record
from ..settings import Settings
from .adapters import BibtexAdapter, CsvAdapter, RecordAdapter, RisAdapter


class Importer:
    """Reads an exported file with the adapter of its format."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def adapter_for(self, path: Path, source: str) -> RecordAdapter:
        suffix = path.suffix.lower()
        if suffix == ".bib":
            return BibtexAdapter(source)
        if suffix == ".ris":
            return RisAdapter(source)
        if suffix == ".csv":
            mapping = self.settings.csv_mappings.get(source)
            if mapping is None:
                raise ImportFormatError(
                    f"no CSV mapping for source '{source}' in the settings file; "
                    f"known sources: {sorted(self.settings.csv_mappings)}")
            return CsvAdapter(source, mapping, self.settings.csv_author_separator)
        raise ImportFormatError(
            f"{path.name}: unknown format '{suffix}' (expected .bib, .ris or .csv)")

    def import_file(self, path: Path, source: str, first_number: int) -> list[Record]:
        """Read the file and number its records R00001, R00002... from first_number."""
        records = self.adapter_for(path, source).read(path)
        if not records:
            raise ImportFormatError(f"{path.name}: the file contains no entries")
        for offset, record in enumerate(records):
            record.id = f"R{first_number + offset:05d}"
        return records
