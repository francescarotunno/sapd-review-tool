"""PRISMA 2020 counts, computed only from the data files."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .errors import CountsError
from .selection import Excluded, Included, Selection, Stage
from .settings import CONSENSUS


@dataclass
class PrismaCounts:
    identified_by_source: dict[str, int]
    identified: int
    duplicates_removed: int
    screened: int
    excluded_title_abstract: int
    excluded_title_abstract_by_reason: dict[str, int]
    pending_title_abstract: int
    sought_full_text: int
    not_retrieved: int
    assessed_full_text: int
    excluded_full_text_by_reason: dict[str, int]
    pending_full_text: int
    included: int

    def to_dict(self) -> dict:
        return asdict(self)

    def check(self) -> None:
        """Every box of the diagram must follow from the previous ones."""
        rules = [
            (sum(self.identified_by_source.values()) == self.identified,
             "identified = sum of the sources"),
            (self.identified - self.duplicates_removed == self.screened,
             "identified - duplicates removed = screened"),
            (sum(self.excluded_title_abstract_by_reason.values()) == self.excluded_title_abstract,
             "excluded on title/abstract = sum of the reasons"),
            (self.screened == self.excluded_title_abstract + self.sought_full_text
             + self.pending_title_abstract,
             "screened = excluded + sought + pending"),
            (self.sought_full_text == self.not_retrieved + self.assessed_full_text,
             "sought = not retrieved + assessed"),
            (self.assessed_full_text == sum(self.excluded_full_text_by_reason.values())
             + self.included + self.pending_full_text,
             "assessed = excluded on full text + included + pending"),
        ]
        broken = [text for ok, text in rules if not ok]
        if broken:
            raise CountsError("PRISMA counts do not add up: " + "; ".join(broken))

    @property
    def complete(self) -> bool:
        return self.pending_title_abstract == 0 and self.pending_full_text == 0


def incomplete_queries(imports: list[dict]) -> list[str]:
    """Sources whose files declare a query total (arXiv) but hold fewer records.

    arXiv returns at most 2000 results per page: every page must be imported,
    otherwise the records identified are fewer than the query found.
    """
    imported: dict[tuple[str, int], int] = {}
    for entry in imports:
        if "query_total" in entry:
            key = (entry["source"], entry["query_total"])
            imported[key] = imported.get(key, 0) + entry["records"]
    return [f"{source}: {n} records imported, but the query has {total} results"
            for (source, total), n in sorted(imported.items()) if n != total]


class PrismaCounter:
    def count(self, imports: list[dict], imported_ids: list[str], duplicates: list,
              selection: Selection) -> PrismaCounts:
        by_source: dict[str, int] = {}
        for entry in imports:
            by_source[entry["source"]] = by_source.get(entry["source"], 0) + entry["records"]
        identified = len(imported_ids)

        ta_excluded: dict[str, int] = {}
        ta_pending = 0
        sought = 0
        for rid in selection.in_scope(Stage.TITLE_ABSTRACT):
            state = selection.state_of(rid, CONSENSUS, Stage.TITLE_ABSTRACT)
            if isinstance(state, Included):
                sought += 1
            elif isinstance(state, Excluded):
                ta_excluded[state.reason] = ta_excluded.get(state.reason, 0) + 1
            else:
                ta_pending += 1

        not_retrieved_reason = selection.settings.not_retrieved_reason
        not_retrieved = 0
        ft_excluded: dict[str, int] = {}
        ft_pending = 0
        included = 0
        for rid in selection.in_scope(Stage.FULL_TEXT):
            state = selection.state_of(rid, CONSENSUS, Stage.FULL_TEXT)
            if isinstance(state, Included):
                included += 1
            elif isinstance(state, Excluded) and state.reason == not_retrieved_reason:
                not_retrieved += 1
            elif isinstance(state, Excluded):
                ft_excluded[state.reason] = ft_excluded.get(state.reason, 0) + 1
            else:
                ft_pending += 1

        counts = PrismaCounts(
            identified_by_source=dict(sorted(by_source.items())),
            identified=identified,
            duplicates_removed=len(duplicates),
            screened=len(selection.record_ids),
            excluded_title_abstract=sum(ta_excluded.values()),
            excluded_title_abstract_by_reason=dict(sorted(ta_excluded.items())),
            pending_title_abstract=ta_pending,
            sought_full_text=sought,
            not_retrieved=not_retrieved,
            assessed_full_text=sought - not_retrieved,
            excluded_full_text_by_reason=dict(sorted(ft_excluded.items())),
            pending_full_text=ft_pending,
            included=included,
        )
        counts.check()
        return counts
