"""Context of the State pattern: the decision of one reviewer on one record."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Callable

from .states import Excluded, Included, ScreeningState, ToEvaluate, state_from


class Stage(Enum):
    TITLE_ABSTRACT = "ta"
    FULL_TEXT = "ft"

    @classmethod
    def parse(cls, value: str) -> "Stage":
        for stage in cls:
            if value.lower() in (stage.value, stage.name.lower()):
                return stage
        raise ValueError(f"unknown stage '{value}' (use 'ta' or 'ft')")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Decision:
    """Passes every change to its current state and keeps a history."""

    def __init__(self, record_id: str, reviewer: str, stage: Stage,
                 state: ScreeningState | None = None, note: str = "",
                 history: list[dict] | None = None,
                 clock: Callable[[], str] = _utc_now):
        self.record_id = record_id
        self.reviewer = reviewer
        self.stage = stage
        self.state: ScreeningState = state or ToEvaluate()
        self.note = note
        self.history: list[dict] = history or []
        self._clock = clock

    # -- the three operations: the state decides --------------------------
    def include(self) -> None:
        self.state.include(self)

    def exclude(self, reason: str) -> None:
        self.state.exclude(self, reason)

    def reset(self) -> None:
        self.state.reset(self)

    # -- called only by the states ----------------------------------------
    def set_state(self, new_state: ScreeningState) -> None:
        self.history.append({"at": self._clock(), "from": self.state.name,
                             "to": new_state.name, "reason": new_state.reason})
        self.state = new_state

    # -- helpers ----------------------------------------------------------
    def move_to(self, target: ScreeningState) -> bool:
        """Reach the target state with allowed changes only.

        Returns False if the decision is already in the target state. To
        change the reason of an exclusion it resets first, so the history
        shows both steps.
        """
        if self.state == target:
            return False
        if isinstance(target, ToEvaluate):
            self.reset()
        elif isinstance(target, Included):
            self.include()
        else:
            if isinstance(self.state, Excluded):
                self.reset()
            self.exclude(target.reason)
        return True

    @property
    def is_decided(self) -> bool:
        return not isinstance(self.state, ToEvaluate)

    def to_dict(self) -> dict:
        return {"record_id": self.record_id, "reviewer": self.reviewer,
                "stage": self.stage.value, "state": self.state.name,
                "reason": self.state.reason, "note": self.note,
                "history": self.history}

    @classmethod
    def from_dict(cls, data: dict, clock: Callable[[], str] = _utc_now) -> "Decision":
        return cls(data["record_id"], data["reviewer"], Stage(data["stage"]),
                   state_from(data["state"], data.get("reason")),
                   data.get("note", ""), list(data.get("history", [])), clock)
