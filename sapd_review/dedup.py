"""Strategy pattern: the rules that decide if two records are the same paper.

Strategy:          DuplicateStrategy.find_duplicates(records) -> list[Duplicate]
Concrete strategy: DoiStrategy, TitleStrategy
Context:           Deduplicator.remove_duplicates(records) -> DedupResult

The Deduplicator applies the strategies in the order of the settings file
(by default DOI first, then title). Each strategy sees only the records that
the previous strategies kept.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher

from .record import Record, normalise_title
from .settings import Settings


@dataclass(frozen=True)
class Duplicate:
    """One removed record and the record that was kept in its place."""

    kept_id: str
    removed_id: str
    criterion: str
    score: float

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Duplicate":
        return cls(**data)


@dataclass
class DedupResult:
    unique: list[Record]
    duplicates: list[Duplicate]


def _preference(record: Record) -> tuple:
    """Which copy to keep: peer-reviewed before preprint, with DOI before
    without, then the one imported first (lowest id)."""
    return (record.is_preprint, record.doi is None, record.id)


class DuplicateStrategy(ABC):
    """Strategy: finds the duplicates in a list of records."""

    name = "abstract"

    @abstractmethod
    def find_duplicates(self, records: list[Record]) -> list[Duplicate]:
        """Return one Duplicate for each record that should be removed."""

    @staticmethod
    def _groups_to_duplicates(groups: list[list[Record]], criterion: str,
                              score_of) -> list[Duplicate]:
        result = []
        for group in groups:
            if len(group) < 2:
                continue
            kept = min(group, key=_preference)
            for record in sorted(group, key=lambda r: r.id):
                if record is not kept:
                    result.append(Duplicate(kept.id, record.id, criterion,
                                            round(score_of(kept, record), 4)))
        return result


class DoiStrategy(DuplicateStrategy):
    """Two records are the same paper if they have the same DOI."""

    name = "doi"

    def find_duplicates(self, records: list[Record]) -> list[Duplicate]:
        by_doi: dict[str, list[Record]] = {}
        for record in records:
            if record.doi:
                by_doi.setdefault(record.doi, []).append(record)
        groups = [by_doi[doi] for doi in sorted(by_doi)]
        return self._groups_to_duplicates(groups, self.name, lambda a, b: 1.0)


class TitleStrategy(DuplicateStrategy):
    """Two records are the same paper if their normalised titles are similar.

    Used only when the DOI cannot decide: when at least one of the two records
    has no DOI, or when one is a preprint (an arXiv DOI differs from the DOI of
    the published version). Two records with two different publisher DOIs are
    never merged.
    """

    name = "title"

    def __init__(self, threshold: float):
        self.threshold = threshold

    def similarity(self, a: Record, b: Record) -> float:
        return SequenceMatcher(None, normalise_title(a.title), normalise_title(b.title),
                               autojunk=False).ratio()

    @staticmethod
    def _doi_can_decide(a: Record, b: Record) -> bool:
        return bool(a.doi and b.doi and a.is_preprint == b.is_preprint)

    def find_duplicates(self, records: list[Record]) -> list[Duplicate]:
        ordered = sorted(records, key=lambda r: r.id)
        titles = [normalise_title(r.title) for r in ordered]
        parent = list(range(len(ordered)))
        # publisher DOIs inside each group, to never join two different papers
        group_dois = [{r.doi} if r.doi and not r.is_preprint else set() for r in ordered]

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        lengths = [len(t) for t in titles]
        for i in range(len(ordered)):
            # the second sequence is cached by SequenceMatcher, so it is set once per i
            matcher = SequenceMatcher(None, b=titles[i], autojunk=False)
            for j in range(i + 1, len(ordered)):
                total = lengths[i] + lengths[j]
                # ratio() can never exceed 2*min/total: skip pairs too different in length
                if total == 0 or 2 * min(lengths[i], lengths[j]) < self.threshold * total:
                    continue
                if self._doi_can_decide(ordered[i], ordered[j]):
                    continue
                matcher.set_seq1(titles[j])
                if matcher.quick_ratio() < self.threshold or matcher.ratio() < self.threshold:
                    continue
                root_i, root_j = find(i), find(j)
                if root_i == root_j:
                    continue
                if len(group_dois[root_i] | group_dois[root_j]) > 1:
                    continue
                parent[root_j] = root_i
                group_dois[root_i] |= group_dois[root_j]

        groups: dict[int, list[Record]] = {}
        for i, record in enumerate(ordered):
            groups.setdefault(find(i), []).append(record)
        return self._groups_to_duplicates(
            [groups[k] for k in sorted(groups)], self.name, self.similarity)


class Deduplicator:
    """Context: applies the strategies in order and keeps one record per paper."""

    def __init__(self, strategies: list[DuplicateStrategy]):
        if not strategies:
            raise ValueError("at least one strategy is needed")
        self.strategies = strategies

    @classmethod
    def from_settings(cls, settings: Settings) -> "Deduplicator":
        available = {"doi": lambda: DoiStrategy(),
                     "title": lambda: TitleStrategy(settings.title_threshold)}
        return cls([available[name]() for name in settings.dedup_strategies])

    def remove_duplicates(self, records: list[Record]) -> DedupResult:
        remaining = sorted(records, key=lambda r: r.id)
        found: list[Duplicate] = []
        for strategy in self.strategies:
            duplicates = strategy.find_duplicates(remaining)
            removed = {d.removed_id for d in duplicates}
            remaining = [r for r in remaining if r.id not in removed]
            found.extend(duplicates)
        return DedupResult(unique=remaining, duplicates=found)
