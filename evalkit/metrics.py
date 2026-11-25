"""Ground-truth comparison metrics. Every rate is reported as numerator / denominator."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass, field


@dataclass
class Ratio:
    n: int
    d: int

    @property
    def value(self) -> float | None:
        return None if self.d == 0 else self.n / self.d

    def __str__(self) -> str:
        return f"{self.n}/{self.d}" + ("" if self.d == 0 else f" ({self.n / self.d:.1%})")

    def to_json(self) -> dict:
        return {"n": self.n, "d": self.d, "rate": None if self.d == 0 else round(self.n / self.d, 4)}


@dataclass
class PR:
    tp: int
    fp: int
    fn: int
    missed: list = field(default_factory=list)
    spurious: list = field(default_factory=list)

    @property
    def precision(self) -> Ratio:
        return Ratio(self.tp, self.tp + self.fp)

    @property
    def recall(self) -> Ratio:
        return Ratio(self.tp, self.tp + self.fn)

    def to_json(self) -> dict:
        return {
            "tp": self.tp,
            "fp": self.fp,
            "fn": self.fn,
            "precision": self.precision.to_json(),
            "recall": self.recall.to_json(),
        }


def precision_recall(expected: Iterable[Hashable], predicted: Iterable[Hashable]) -> PR:
    e, p = set(expected), set(predicted)
    return PR(len(e & p), len(p - e), len(e - p), sorted(e - p, key=str), sorted(p - e, key=str))


@dataclass
class FieldResult:
    key: str  # record key, e.g. a document id plus sub-keys
    field: str  # field name template
    expected: object
    predicted: object
    correct: bool
    groups: tuple[str, ...] = ()  # e.g. tags, used for breakdowns


Comparator = Callable[[object, object], bool]


def exact(a: object, b: object) -> bool:
    return a == b


def compare_records(
    expected: dict[str, dict],
    predicted: dict[str, dict],
    fields: dict[str, Comparator],
    groups: dict[str, tuple[str, ...]] | None = None,
) -> list[FieldResult]:
    """Compare keyed flat records field by field. A predicted record that is absent scores every field wrong."""
    groups = groups or {}
    out: list[FieldResult] = []
    for key, exp in expected.items():
        pred = predicted.get(key)
        for f, cmp in fields.items():
            if f not in exp:
                continue
            ev = exp[f]
            pv = None if pred is None else pred.get(f)
            ok = pred is not None and (ev is None and pv is None or ev is not None and pv is not None and cmp(ev, pv))
            out.append(FieldResult(key, f, ev, pv, ok, groups.get(key, ())))
    return out


def accuracy_by(results: list[FieldResult], by: Callable[[FieldResult], Iterable[str]]) -> dict[str, Ratio]:
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in results:
        for g in by(r):
            acc[g][1] += 1
            acc[g][0] += int(r.correct)
    return {k: Ratio(v[0], v[1]) for k, v in sorted(acc.items())}
