"""State pattern: the selection state of one decision.

State:          ScreeningState
Concrete state: ToEvaluate, Included, Excluded
Context:        Decision (decision.py)

Each concrete state redefines only the changes it allows. Any other call
reaches the base class, which raises InvalidTransitionError.
"""

from __future__ import annotations

from abc import ABC
from typing import TYPE_CHECKING

from ..errors import InvalidTransitionError

if TYPE_CHECKING:
    from .decision import Decision


class ScreeningState(ABC):
    name = "abstract"

    def include(self, decision: "Decision") -> None:
        self._refuse("include", decision)

    def exclude(self, decision: "Decision", reason: str) -> None:
        self._refuse("exclude", decision)

    def reset(self, decision: "Decision") -> None:
        self._refuse("reset", decision)

    @property
    def reason(self) -> str | None:
        return None

    def _refuse(self, action: str, decision: "Decision") -> None:
        raise InvalidTransitionError(
            f"{decision.record_id} ({decision.reviewer}, {decision.stage.value}): "
            f"cannot {action} a record that is '{self.name}'")

    @staticmethod
    def _check_reason(reason: str) -> str:
        if reason is None or not str(reason).strip():
            raise InvalidTransitionError("an exclusion needs a reason")
        return str(reason).strip()

    def __eq__(self, other) -> bool:
        return (isinstance(other, ScreeningState) and self.name == other.name
                and self.reason == other.reason)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.reason!r})" if self.reason else f"{type(self).__name__}()"


class ToEvaluate(ScreeningState):
    name = "to_evaluate"

    def include(self, decision: "Decision") -> None:
        decision.set_state(Included())

    def exclude(self, decision: "Decision", reason: str) -> None:
        decision.set_state(Excluded(self._check_reason(reason)))


class Included(ScreeningState):
    name = "included"

    def exclude(self, decision: "Decision", reason: str) -> None:
        decision.set_state(Excluded(self._check_reason(reason)))

    def reset(self, decision: "Decision") -> None:
        decision.set_state(ToEvaluate())


class Excluded(ScreeningState):
    name = "excluded"

    def __init__(self, reason: str):
        self._reason = self._check_reason(reason)

    @property
    def reason(self) -> str:
        return self._reason

    def include(self, decision: "Decision") -> None:
        decision.set_state(Included())

    def reset(self, decision: "Decision") -> None:
        decision.set_state(ToEvaluate())


def state_from(name: str, reason: str | None) -> ScreeningState:
    if name == ToEvaluate.name:
        return ToEvaluate()
    if name == Included.name:
        return Included()
    if name == Excluded.name:
        return Excluded(reason)
    raise ValueError(f"unknown state '{name}'")
