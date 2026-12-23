"""Pure statistical metrics. No I/O, no dependencies, fully unit-tested."""
from __future__ import annotations

import math
from collections.abc import Iterable, Sequence


def _clean(values: Iterable[float]) -> list[float]:
    return [float(v) for v in values if v is not None and math.isfinite(float(v))]


def gini(values: Iterable[float]) -> float:
    """Gini coefficient in [0, 1]. 0 = perfectly equal, 1 = one holder.

    Uses the sorted-cumulative formula. Negative values are clamped to 0
    because emission/stake cannot be negative; an all-zero or empty input
    is defined as 0.0 (no concentration to measure).
    """
    xs = sorted(max(0.0, v) for v in _clean(values))
    n = len(xs)
    total = sum(xs)
    if n == 0 or total == 0:
        return 0.0
    cumulative = sum((i + 1) * x for i, x in enumerate(xs))
    return max(0.0, min(1.0, (2.0 * cumulative) / (n * total) - (n + 1.0) / n))


def shares(values: Iterable[float]) -> list[float]:
    xs = [max(0.0, v) for v in _clean(values)]
    total = sum(xs)
    if total == 0:
        return [0.0] * len(xs)
    return [x / total for x in xs]


def hhi(values: Iterable[float]) -> float:
    """Herfindahl-Hirschman Index of shares, in [0, 1].

    Multiply by 10,000 for the antitrust scale (<1500 unconcentrated,
    1500-2500 moderate, >2500 highly concentrated).
    """
    return sum(s * s for s in shares(values))


def effective_number(values: Iterable[float]) -> float:
    """1/HHI: how many equal-sized participants the distribution acts like."""
    h = hhi(values)
    return 0.0 if h == 0 else 1.0 / h


def top_share(values: Iterable[float], k: int = 1) -> float:
    ss = sorted(shares(values), reverse=True)
    return sum(ss[: max(0, k)])


def nakamoto_coefficient(values: Iterable[float], threshold: float = 0.5) -> int:
    """Smallest number of largest holders whose share exceeds ``threshold``."""
    ss = sorted(shares(values), reverse=True)
    running = 0.0
    for i, s in enumerate(ss, start=1):
        running += s
        if running > threshold:
            return i
    return len(ss)


def shannon_entropy(values: Iterable[float]) -> float:
    """Entropy (nats) of the share distribution; max is ln(n)."""
    return -sum(s * math.log(s) for s in shares(values) if s > 0)


def mean(values: Iterable[float]) -> float:
    xs = _clean(values)
    return sum(xs) / len(xs) if xs else 0.0


def stdev(values: Iterable[float]) -> float:
    xs = _clean(values)
    if len(xs) < 2:
        return 0.0
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))


def pearson(xs: Sequence[float], ys: Sequence[float]) -> float:
    """Pearson correlation in [-1, 1]; 0.0 when either side has no variance."""
    if len(xs) != len(ys) or len(xs) < 2:
        return 0.0
    mx, my = mean(xs), mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(
        sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)
    )
    if den == 0:
        return 0.0
    return max(-1.0, min(1.0, num / den))


def cosine(xs: Sequence[float], ys: Sequence[float]) -> float:
    if len(xs) != len(ys) or not xs:
        return 0.0
    num = sum(x * y for x, y in zip(xs, ys))
    den = math.sqrt(sum(x * x for x in xs) * sum(y * y for y in ys))
    if den == 0:
        return 0.0
    return max(-1.0, min(1.0, num / den))


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))
