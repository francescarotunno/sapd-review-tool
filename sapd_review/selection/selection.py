"""Selection: the rules that involve more than one decision.

- Reviewer decisions are recorded per record, reviewer and stage.
- The 'consensus' decision is set automatically when the two reviewers
  agree (same state and same reason); otherwise it stays open until
  `resolve` records the final decision with a note.
- The full-text stage is open only for records whose consensus on title and
  abstract is 'included'.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..errors import ReviewError
from ..settings import CONSENSUS, Settings
from .decision import Decision, Stage, _utc_now
from .states import Excluded, Included, ScreeningState, ToEvaluate

ACTIONS = ("include", "exclude", "reset")


@dataclass(frozen=True)
class Disagreement:
    record_id: str
    first: ScreeningState
    second: ScreeningState
    only_reason: bool  # both excluded, with different reasons


class Selection:
    def __init__(self, settings: Settings, record_ids: list[str],
                 decisions: list[Decision] | None = None,
                 clock: Callable[[], str] = _utc_now):
        self.settings = settings
        self.record_ids = list(record_ids)
        self._known = set(record_ids)
        self._clock = clock
        self._decisions: dict[tuple[str, str, Stage], Decision] = {}
        for d in decisions or []:
            self._decisions[(d.record_id, d.reviewer, d.stage)] = d

    # -- access ------------------------------------------------------------
    def get(self, record_id: str, reviewer: str, stage: Stage) -> Decision:
        key = (record_id, reviewer, stage)
        if key not in self._decisions:
            self._decisions[key] = Decision(record_id, reviewer, stage, clock=self._clock)
        return self._decisions[key]

    def state_of(self, record_id: str, reviewer: str, stage: Stage) -> ScreeningState:
        d = self._decisions.get((record_id, reviewer, stage))
        return d.state if d else ToEvaluate()

    def all_decisions(self) -> list[Decision]:
        touched = [d for d in self._decisions.values() if d.history or d.is_decided]
        return sorted(touched, key=lambda d: (d.record_id, d.stage.value, d.reviewer))

    def in_scope(self, stage: Stage) -> list[str]:
        """Records that can be screened at this stage."""
        if stage is Stage.TITLE_ABSTRACT:
            return list(self.record_ids)
        return [r for r in self.record_ids
                if isinstance(self.state_of(r, CONSENSUS, Stage.TITLE_ABSTRACT), Included)]

    # -- checks ------------------------------------------------------------
    def _check(self, record_id: str, stage: Stage, action: str, reason: str | None) -> None:
        if record_id not in self._known:
            raise ReviewError(f"unknown record id '{record_id}'")
        if action not in ACTIONS:
            raise ReviewError(f"unknown action '{action}' (use {', '.join(ACTIONS)})")
        if action == "exclude":
            if reason not in self.settings.exclusion_reasons:
                raise ReviewError(
                    f"unknown exclusion reason '{reason}'; "
                    f"allowed: {', '.join(sorted(self.settings.exclusion_reasons))}")
            if reason == self.settings.not_retrieved_reason and stage is not Stage.FULL_TEXT:
                raise ReviewError(f"reason {reason} is allowed only at the full-text stage")
        elif reason:
            raise ReviewError(f"a reason is allowed only with 'exclude' (got '{reason}')")
        if stage is Stage.FULL_TEXT and record_id not in self.in_scope(Stage.FULL_TEXT):
            raise ReviewError(
                f"{record_id}: full-text screening needs the consensus on title "
                f"and abstract to be 'included'")

    @staticmethod
    def _target(action: str, reason: str | None) -> ScreeningState:
        if action == "include":
            return Included()
        if action == "exclude":
            return Excluded(reason)
        return ToEvaluate()

    # -- operations -------------------------------------------------------
    def decide(self, record_id: str, reviewer: str, stage: Stage,
               action: str, reason: str | None = None) -> bool:
        """Record the decision of one reviewer. Returns False if unchanged."""
        if reviewer not in self.settings.reviewers:
            raise ReviewError(
                f"unknown reviewer '{reviewer}' (reviewers: {', '.join(self.settings.reviewers)}); "
                f"use 'resolve' for the final decision")
        self._check(record_id, stage, action, reason)
        decision = self.get(record_id, reviewer, stage)
        if action == "reset":
            if not decision.is_decided:
                decision.reset()  # raises InvalidTransitionError
            changed = decision.move_to(ToEvaluate())
        else:
            changed = decision.move_to(self._target(action, reason))
        self._update_consensus(record_id, stage)
        return changed

    def resolve(self, record_id: str, stage: Stage, action: str,
                reason: str | None, note: str) -> bool:
        """Record the final decision after a discussion, with a note."""
        if not note or not note.strip():
            raise ReviewError("resolve needs a note that explains the decision")
        if action == "reset":
            raise ReviewError("resolve accepts only 'include' or 'exclude'")
        self._check(record_id, stage, action, reason)
        decision = self.get(record_id, CONSENSUS, stage)
        changed = decision.move_to(self._target(action, reason))
        decision.note = note.strip()
        if decision.history:
            decision.history[-1]["note"] = decision.note
        return changed

    def _update_consensus(self, record_id: str, stage: Stage) -> None:
        consensus = self.get(record_id, CONSENSUS, stage)
        if consensus.note:  # set by resolve: a later reviewer change does not undo it
            return
        first, second = (self.state_of(record_id, r, stage) for r in self.settings.reviewers)
        agreed = first == second and not isinstance(first, ToEvaluate)
        consensus.move_to(first if agreed else ToEvaluate())

    # -- comparisons ------------------------------------------------------
    def pending(self, stage: Stage) -> dict[str, list[str]]:
        """Records in scope that each reviewer has not decided yet."""
        return {r: [rid for rid in self.in_scope(stage)
                    if isinstance(self.state_of(rid, r, stage), ToEvaluate)]
                for r in self.settings.reviewers}

    def disagreements(self, stage: Stage, include_resolved: bool = False) -> list[Disagreement]:
        result = []
        r1, r2 = self.settings.reviewers
        for rid in self.in_scope(stage):
            a, b = self.state_of(rid, r1, stage), self.state_of(rid, r2, stage)
            if isinstance(a, ToEvaluate) or isinstance(b, ToEvaluate) or a == b:
                continue
            resolved = bool(self._decisions.get((rid, CONSENSUS, stage))
                            and self._decisions[(rid, CONSENSUS, stage)].note)
            if resolved and not include_resolved:
                continue
            result.append(Disagreement(rid, a, b, a.name == b.name))
        return result

    def label_pairs(self, stage: Stage) -> list[tuple[str, str]]:
        """(R1, R2) labels 'included'/'excluded' for Cohen's kappa."""
        missing = {r: ids for r, ids in self.pending(stage).items() if ids}
        if missing:
            detail = "; ".join(f"{r}: {len(ids)} records" for r, ids in missing.items())
            raise ReviewError(f"kappa needs every record decided by both reviewers ({detail})")
        r1, r2 = self.settings.reviewers
        return [(self.state_of(rid, r1, stage).name, self.state_of(rid, r2, stage).name)
                for rid in self.in_scope(stage)]
