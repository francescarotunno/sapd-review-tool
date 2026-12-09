"""Cohen's kappa between two reviewers (Cohen, 1960)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from .errors import ReviewError


@dataclass(frozen=True)
class KappaResult:
    n: int
    observed: float   # p_o, observed agreement
    expected: float   # p_e, agreement expected by chance
    kappa: float
    table: dict[tuple[str, str], int]  # (label of R1, label of R2) -> count


class KappaCalculator:
    """kappa = (p_o - p_e) / (1 - p_e), computed with exact fractions."""

    def compute(self, pairs: list[tuple[str, str]]) -> KappaResult:
        if not pairs:
            raise ReviewError("kappa needs at least one record decided by both reviewers")
        n = len(pairs)
        table = Counter(pairs)
        first = Counter(a for a, _ in pairs)
        second = Counter(b for _, b in pairs)
        labels = sorted(set(first) | set(second))
        observed = Fraction(sum(table[(label, label)] for label in labels), n)
        expected = sum(Fraction(first[label], n) * Fraction(second[label], n) for label in labels)
        if expected == 1:
            raise ReviewError(
                "kappa is undefined: both reviewers gave the same label to every "
                "record, so the agreement expected by chance is 1")
        kappa = (observed - expected) / (1 - expected)
        full_table = {(a, b): table[(a, b)] for a in labels for b in labels}
        return KappaResult(n, float(observed), float(expected), float(kappa), full_table)
