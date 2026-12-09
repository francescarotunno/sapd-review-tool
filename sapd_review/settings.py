"""Settings file (JSON): every value that may change is here, not in the code."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .errors import SettingsError

DEFAULT_SETTINGS_FILE = Path(__file__).with_name("default_settings.json")
CONSENSUS = "consensus"


@dataclass(frozen=True)
class Settings:
    title_threshold: float
    dedup_strategies: list[str]
    reviewers: list[str]
    exclusion_reasons: dict[str, str]
    not_retrieved_reason: str
    csv_mappings: dict[str, dict[str, str]]
    csv_author_separator: str
    extraction_fields: list[str]

    @classmethod
    def load(cls, path: Path) -> "Settings":
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise SettingsError(f"settings file not found: {path}") from None
        except json.JSONDecodeError as exc:
            raise SettingsError(f"{path}: invalid JSON at line {exc.lineno}: {exc.msg}") from None
        return cls.from_dict(data, str(path))

    @classmethod
    def from_dict(cls, data: dict, where: str = "settings") -> "Settings":
        expected = set(cls.__dataclass_fields__)
        missing = expected - set(data)
        unknown = set(data) - expected
        if missing:
            raise SettingsError(f"{where}: missing keys {sorted(missing)}")
        if unknown:
            raise SettingsError(f"{where}: unknown keys {sorted(unknown)}")
        settings = cls(**data)
        settings._check(where)
        return settings

    def _check(self, where: str) -> None:
        if not isinstance(self.title_threshold, (int, float)) or not 0 < self.title_threshold <= 1:
            raise SettingsError(f"{where}: title_threshold must be a number in (0, 1]")
        allowed = {"doi", "title"}
        if not self.dedup_strategies or set(self.dedup_strategies) - allowed:
            raise SettingsError(f"{where}: dedup_strategies must use only {sorted(allowed)}")
        if len(self.reviewers) != 2 or len(set(self.reviewers)) != 2 or CONSENSUS in self.reviewers:
            raise SettingsError(f"{where}: reviewers must be two different names, not '{CONSENSUS}'")
        if not self.exclusion_reasons:
            raise SettingsError(f"{where}: exclusion_reasons is empty")
        if self.not_retrieved_reason not in self.exclusion_reasons:
            raise SettingsError(f"{where}: not_retrieved_reason must be one of exclusion_reasons")
        if not self.extraction_fields:
            raise SettingsError(f"{where}: extraction_fields is empty")
