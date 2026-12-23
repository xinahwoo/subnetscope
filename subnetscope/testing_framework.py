"""Miner/validator testing framework.

Two jobs, both aimed at subnet developers *before* they deploy:

1. Synthetic metagraphs with known pathologies (healthy, concentrated,
   weight-copying, stale) so analytics and alerting can be regression-tested
   deterministically, with no chain access.
2. Incentive-mechanism checks: feed a ``scores -> weights`` callable through
   monotonicity, sybil-resistance and dropout-robustness probes, the three
   properties that most often break in production.
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

from . import metrics
from .analysis import analyse
from .models import Metagraph, Neuron

Mechanism = Callable[[dict[int, float]], dict[int, float]]


# --------------------------------------------------------------------------
# Synthetic metagraphs
# --------------------------------------------------------------------------

def synthetic_metagraph(
    scenario: str = "healthy",
    seed: int = 7,
    validators: int = 6,
    miners: int = 18,
) -> Metagraph:
    """Deterministic synthetic snapshot. Scenarios: healthy, concentrated,
    copying, stale."""
    if scenario not in {"healthy", "concentrated", "copying", "stale"}:
        raise ValueError(f"unknown synthetic scenario {scenario!r}")
    rng = random.Random(seed)
    block, tempo = 1_000_000, 360
    neurons: list[Neuron] = []

    miner_uids = list(range(validators, validators + miners))
    # Miner quality drives incentive/emission in the healthy case.
    quality = {uid: rng.uniform(0.3, 1.0) for uid in miner_uids}
    if scenario == "concentrated":
        quality[miner_uids[0]] = 40.0  # one whale miner

    total_quality = sum(quality.values())
    for uid in miner_uids:
        share = quality[uid] / total_quality
        stale = scenario == "stale" and uid % 3 == 0
        neurons.append(Neuron(
            uid=uid, hotkey=f"miner-hotkey-{uid}", coldkey=f"miner-cold-{uid}",
            stake=rng.uniform(10, 500),
            trust=metrics.clamp01(0.45 + 0.55 * min(1.0, quality[uid])),
            consensus=metrics.clamp01(
                0.6 + 0.4 * min(1.0, quality[uid]) * rng.uniform(0.85, 1.0)),
            incentive=share, emission=0.82 * share,
            active=not stale,
            last_update_block=block - (5 * tempo if stale else rng.randint(0, tempo)),
        ))

    # Validator weights: each validator scores miners by quality through its
    # own noisy evaluation (log-normal noise). Honest validators therefore
    # correlate only moderately; a copier stands out at ~1.0.
    validator_weights: dict[int, dict[int, float]] = {}
    for v in range(validators):
        raw = {uid: quality[uid] * math.exp(rng.gauss(0.0, 0.45))
               for uid in miner_uids}
        total = sum(raw.values())
        validator_weights[v] = {uid: w / total for uid, w in raw.items()}
    if scenario == "copying" and validators >= 2:
        # Validator 1 mirrors validator 0 almost exactly.
        validator_weights[1] = {
            uid: w * rng.uniform(0.999, 1.001)
            for uid, w in validator_weights[0].items()
        }

    for v in range(validators):
        stake = rng.uniform(5_000, 20_000)
        neurons.append(Neuron(
            uid=v, hotkey=f"validator-hotkey-{v}", coldkey=f"validator-cold-{v}",
            stake=stake, trust=rng.uniform(0.8, 0.98),
            consensus=rng.uniform(0.8, 0.98), dividends=0.18 / validators,
            emission=0.18 / validators, validator_permit=True,
            last_update_block=block - rng.randint(0, tempo),
            weights=validator_weights[v],
        ))

    neurons.sort(key=lambda n: n.uid)
    return Metagraph(netuid=999, name=f"synthetic-{scenario}", block=block,
                     tempo=tempo, emission_per_block=1.0,
                     neurons=tuple(neurons), source=f"synthetic:{scenario}")


# --------------------------------------------------------------------------
# Reference mechanisms (examples to test your own against)
# --------------------------------------------------------------------------

def proportional_mechanism(scores: dict[int, float]) -> dict[int, float]:
    total = sum(max(0.0, s) for s in scores.values())
    if total == 0:
        return {uid: 0.0 for uid in scores}
    return {uid: max(0.0, s) / total for uid, s in scores.items()}


def softmax_mechanism(temperature: float = 1.0) -> Mechanism:
    def mechanism(scores: dict[int, float]) -> dict[int, float]:
        if not scores:
            return {}
        peak = max(scores.values())
        exps = {uid: math.exp((s - peak) / temperature)
                for uid, s in scores.items()}
        total = sum(exps.values())
        return {uid: e / total for uid, e in exps.items()}
    return mechanism


def sqrt_mechanism(scores: dict[int, float]) -> dict[int, float]:
    """Weights proportional to sqrt(score): a common concave reward curve
    that is *sybil-vulnerable* — splitting one miner into n identities
    multiplies its weight by sqrt(n). Included so the suite demonstrates
    a real failure, not only passes."""
    roots = {uid: math.sqrt(max(0.0, s)) for uid, s in scores.items()}
    total = sum(roots.values())
    if total == 0:
        return {uid: 0.0 for uid in scores}
    return {uid: r / total for uid, r in roots.items()}


def topk_mechanism(k: int = 3) -> Mechanism:
    def mechanism(scores: dict[int, float]) -> dict[int, float]:
        winners = {uid for uid, _ in
                   sorted(scores.items(), key=lambda kv: -kv[1])[:k]}
        return {uid: (1.0 / k if uid in winners else 0.0) for uid in scores}
    return mechanism


# --------------------------------------------------------------------------
# Mechanism probes
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str


def check_monotonicity(mechanism: Mechanism,
                       scores: dict[int, float]) -> CheckResult:
    """A higher score should never earn a lower weight."""
    weights = mechanism(dict(scores))
    ordered = sorted(scores, key=lambda uid: scores[uid])
    violations = [
        (a, b) for a, b in zip(ordered, ordered[1:])
        if weights.get(a, 0.0) > weights.get(b, 0.0) + 1e-9
    ]
    return CheckResult(
        "monotonicity", not violations,
        "weights respect score order" if not violations
        else f"uid {violations[0][0]} out-earns higher-scored uid {violations[0][1]}")


def check_sybil_resistance(mechanism: Mechanism,
                           scores: dict[int, float],
                           split_uid: int | None = None,
                           splits: int = 5,
                           tolerance: float = 0.02) -> CheckResult:
    """Splitting one miner into ``splits`` identities (same total score)
    should not materially increase its combined weight."""
    if split_uid is None:
        split_uid = max(scores, key=lambda uid: scores[uid])
    base_weight = mechanism(dict(scores)).get(split_uid, 0.0)
    split_scores = {uid: s for uid, s in scores.items() if uid != split_uid}
    next_uid = max(scores) + 1
    for i in range(splits):
        split_scores[next_uid + i] = scores[split_uid] / splits
    split_weights = mechanism(split_scores)
    combined = sum(split_weights.get(next_uid + i, 0.0) for i in range(splits))
    gain = combined - base_weight
    return CheckResult(
        "sybil-resistance", gain <= tolerance,
        f"splitting uid {split_uid} into {splits} identities changes its "
        f"weight {base_weight:.3f} -> {combined:.3f} (gain {gain:+.3f}, "
        f"tolerance {tolerance})")


def check_dropout_robustness(mechanism: Mechanism,
                             scores: dict[int, float]) -> CheckResult:
    """Removing the top miner should renormalise weights to ~1, not crash
    or leak emission."""
    if len(scores) < 2:
        return CheckResult("dropout-robustness", False, "need at least 2 miners")
    top = max(scores, key=lambda uid: scores[uid])
    remaining = {uid: s for uid, s in scores.items() if uid != top}
    weights = mechanism(remaining)
    total = sum(weights.values())
    ok = abs(total - 1.0) < 1e-6 and all(w >= 0 for w in weights.values())
    return CheckResult(
        "dropout-robustness", ok,
        f"after top miner (uid {top}) leaves, weights sum to {total:.6f}")


def check_weights_normalised(mechanism: Mechanism,
                             scores: dict[int, float]) -> CheckResult:
    weights = mechanism(dict(scores))
    total = sum(weights.values())
    ok = abs(total - 1.0) < 1e-6 and all(w >= 0 for w in weights.values())
    return CheckResult("weights-normalised", ok,
                       f"weights sum to {total:.6f}, all non-negative: "
                       f"{all(w >= 0 for w in weights.values())}")


def run_mechanism_suite(mechanism: Mechanism,
                        scores: dict[int, float] | None = None) -> list[CheckResult]:
    if scores is None:
        rng = random.Random(11)
        scores = {uid: round(rng.uniform(0.1, 1.0), 3) for uid in range(12)}
    return [
        check_weights_normalised(mechanism, scores),
        check_monotonicity(mechanism, scores),
        check_sybil_resistance(mechanism, scores),
        check_dropout_robustness(mechanism, scores),
    ]


def run_synthetic_suite() -> list[CheckResult]:
    """Self-test: the analyser must rank healthy > pathological snapshots
    and must flag the planted copying pair."""
    results: list[CheckResult] = []
    healthy = analyse(synthetic_metagraph("healthy"))
    concentrated = analyse(synthetic_metagraph("concentrated"))
    copying = analyse(synthetic_metagraph("copying"))
    stale = analyse(synthetic_metagraph("stale"))

    results.append(CheckResult(
        "healthy-outscores-concentrated",
        healthy.health.score > concentrated.health.score,
        f"healthy {healthy.health.score:.1f} vs concentrated "
        f"{concentrated.health.score:.1f}"))
    flagged = [p for p in copying.copy_pairs if p.flagged]
    results.append(CheckResult(
        "copying-detected", len(flagged) >= 1,
        f"{len(flagged)} flagged validator pair(s) in copying scenario"))
    healthy_flagged = [p for p in healthy.copy_pairs if p.flagged]
    results.append(CheckResult(
        "healthy-no-false-copying", not healthy_flagged,
        f"{len(healthy_flagged)} flagged pair(s) in healthy scenario"))
    stale_codes = {a.code for a in stale.anomalies}
    results.append(CheckResult(
        "stale-detected", "stale" in stale_codes,
        f"stale scenario anomaly codes: {sorted(stale_codes)}"))
    return results
