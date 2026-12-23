"""Health scoring, concentration, weight-copying detection and anomalies.

Every score is explainable: the report shows each component, its weight and
the raw inputs, so a subnet owner can see *why* a number moved instead of
trusting a black box.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

from . import metrics
from .models import Metagraph

COPY_THRESHOLD = 0.95


@dataclass(frozen=True)
class Concentration:
    gini_emission: float
    gini_stake: float
    hhi_emission: float  # 0..1
    hhi_stake: float
    effective_emitters: float
    top1_emission_share: float
    top5_emission_share: float
    top1_stake_share: float
    nakamoto_emission: int
    nakamoto_stake: int
    entropy_emission: float

    @property
    def hhi_emission_10k(self) -> float:
        return self.hhi_emission * 10_000

    @property
    def concentration_label(self) -> str:
        if self.hhi_emission_10k < 1500:
            return "unconcentrated"
        if self.hhi_emission_10k <= 2500:
            return "moderately concentrated"
        return "highly concentrated"


def concentration(meta: Metagraph) -> Concentration:
    emissions = [n.emission for n in meta.neurons]
    stakes = [n.stake for n in meta.neurons]
    return Concentration(
        gini_emission=metrics.gini(emissions),
        gini_stake=metrics.gini(stakes),
        hhi_emission=metrics.hhi(emissions),
        hhi_stake=metrics.hhi(stakes),
        effective_emitters=metrics.effective_number(emissions),
        top1_emission_share=metrics.top_share(emissions, 1),
        top5_emission_share=metrics.top_share(emissions, 5),
        top1_stake_share=metrics.top_share(stakes, 1),
        nakamoto_emission=metrics.nakamoto_coefficient(emissions),
        nakamoto_stake=metrics.nakamoto_coefficient(stakes),
        entropy_emission=metrics.shannon_entropy(emissions),
    )


@dataclass(frozen=True)
class CopyPair:
    validator_a: int
    validator_b: int
    pearson: float
    cosine: float
    topk_jaccard: float
    shared_targets: int

    @property
    def flagged(self) -> bool:
        return self.pearson >= COPY_THRESHOLD and self.cosine >= COPY_THRESHOLD


def weight_copying(meta: Metagraph, top_k: int = 5) -> list[CopyPair]:
    """Pairwise similarity of validator weight vectors.

    Weight copying (a validator mirroring another validator's weights
    instead of evaluating miners itself) shows up as near-identical weight
    vectors. We require *both* Pearson correlation and cosine similarity
    >= 0.95 to flag a pair, and also report top-k target overlap so a human
    can judge borderline cases. Similarity is evidence to investigate, not
    proof of intent: two honest validators can agree on an obvious winner.
    """
    validators = [v for v in meta.validators if v.weights]
    all_uids = [n.uid for n in meta.neurons]
    pairs: list[CopyPair] = []
    for a, b in combinations(validators, 2):
        va = [a.weights.get(uid, 0.0) for uid in all_uids]
        vb = [b.weights.get(uid, 0.0) for uid in all_uids]
        top_a = {uid for uid, _ in sorted(a.weights.items(), key=lambda kv: -kv[1])[:top_k]}
        top_b = {uid for uid, _ in sorted(b.weights.items(), key=lambda kv: -kv[1])[:top_k]}
        pairs.append(
            CopyPair(
                validator_a=a.uid,
                validator_b=b.uid,
                pearson=metrics.pearson(va, vb),
                cosine=metrics.cosine(va, vb),
                topk_jaccard=metrics.jaccard(top_a, top_b),
                shared_targets=len(set(a.weights) & set(b.weights)),
            )
        )
    pairs.sort(key=lambda p: (p.pearson + p.cosine), reverse=True)
    return pairs


@dataclass(frozen=True)
class Anomaly:
    severity: str  # "high" | "medium" | "low"
    code: str
    message: str
    uid: int | None = None


def anomalies(meta: Metagraph) -> list[Anomaly]:
    found: list[Anomaly] = []
    conc = concentration(meta)
    total_emission = meta.total_emission or 1.0
    emissions = [n.emission for n in meta.neurons]
    mean_e, sd_e = metrics.mean(emissions), metrics.stdev(emissions)

    if len(meta.validators) < 3:
        found.append(Anomaly("high", "few-validators",
                             f"only {len(meta.validators)} validator(s) with permit; "
                             "consensus is fragile"))
    active_ratio = len(meta.active_neurons) / max(1, len(meta.neurons))
    if active_ratio < 0.5:
        found.append(Anomaly("medium", "low-activity",
                             f"only {active_ratio:.0%} of neurons are active"))
    if conc.top1_emission_share > 0.25:
        found.append(Anomaly("high", "emission-whale",
                             f"top neuron takes {conc.top1_emission_share:.1%} of emission"))
    if conc.top1_stake_share > 0.5:
        found.append(Anomaly("high", "stake-whale",
                             f"top neuron holds {conc.top1_stake_share:.1%} of stake"))

    # Same coldkey behind many uids: possible sybil / single-operator cluster.
    by_coldkey: dict[str, list[int]] = {}
    for n in meta.neurons:
        if n.coldkey:
            by_coldkey.setdefault(n.coldkey, []).append(n.uid)
    for coldkey, uids in by_coldkey.items():
        if len(uids) >= 3:
            share = sum(
                (meta.by_uid(u).emission if meta.by_uid(u) else 0.0) for u in uids
            ) / total_emission
            found.append(Anomaly(
                "medium", "coldkey-cluster",
                f"coldkey {coldkey[:10]}... controls {len(uids)} uids "
                f"{uids} taking {share:.1%} of emission"))

    seen_hotkeys: dict[str, int] = {}
    for n in meta.neurons:
        share = n.emission / total_emission
        if n.hotkey:
            if n.hotkey in seen_hotkeys:
                found.append(Anomaly("high", "duplicate-hotkey",
                                     f"hotkey also used by uid {seen_hotkeys[n.hotkey]}",
                                     n.uid))
            seen_hotkeys[n.hotkey] = n.uid
        if not n.active and share > 0.02:
            found.append(Anomaly("high", "inactive-earner",
                                 f"inactive but earns {share:.1%} of emission", n.uid))
        if (meta.block and n.last_update_block is not None
                and meta.block - n.last_update_block > 2 * meta.tempo):
            found.append(Anomaly(
                "medium", "stale",
                f"no update for {meta.block - n.last_update_block} blocks "
                f"(>2 tempos of {meta.tempo})", n.uid))
        if n.incentive > 0.1 and n.trust == 0:
            found.append(Anomaly("medium", "incentive-without-trust",
                                 f"incentive {n.incentive:.2f} with zero trust", n.uid))
        if sd_e > 0 and n.emission > mean_e + 3 * sd_e:
            found.append(Anomaly("medium", "emission-outlier",
                                 f"emission {n.emission:.4f} is >3 sigma above mean",
                                 n.uid))
        if n.validator_permit:
            if not n.weights:
                found.append(Anomaly("medium", "validator-no-weights",
                                     "validator permit but empty weight vector", n.uid))
            else:
                weight_sum = sum(n.weights.values())
                if abs(weight_sum - 1.0) > 0.05:
                    found.append(Anomaly(
                        "low", "weights-not-normalised",
                        f"weights sum to {weight_sum:.3f}, expected ~1.0", n.uid))
                self_weight = n.weights.get(n.uid, 0.0)
                if self_weight > 0.2:
                    found.append(Anomaly(
                        "medium", "validator-self-weight",
                        f"validator gives {self_weight:.0%} of its weight to itself",
                        n.uid))

    for pair in weight_copying(meta):
        if pair.flagged:
            found.append(Anomaly(
                "high", "weight-copying",
                f"validators {pair.validator_a} and {pair.validator_b} have "
                f"near-identical weights (pearson {pair.pearson:.3f}, "
                f"cosine {pair.cosine:.3f})",
                pair.validator_a))

    order = {"high": 0, "medium": 1, "low": 2}
    found.sort(key=lambda a: (order[a.severity], a.code, a.uid or -1))
    return found


@dataclass(frozen=True)
class HealthComponent:
    name: str
    score: float  # 0..100
    weight: float  # fraction of total
    detail: str


@dataclass(frozen=True)
class HealthReport:
    score: float  # 0..100
    grade: str
    components: tuple[HealthComponent, ...]
    recommendations: tuple[str, ...] = field(default_factory=tuple)


def _grade(score: float) -> str:
    for cutoff, grade in [(90, "A"), (80, "B"), (70, "C"), (55, "D")]:
        if score >= cutoff:
            return grade
    return "F"


def health(meta: Metagraph) -> HealthReport:
    """Explainable 0-100 subnet health score.

    Components (weights): decentralisation 25, participation 20,
    consensus & trust 20, incentive alignment 20, stability 15.
    """
    conc = concentration(meta)
    pairs = weight_copying(meta)
    flagged = [p for p in pairs if p.flagged]
    found = anomalies(meta)
    n = max(1, len(meta.neurons))

    # Decentralisation: equality of emission + breadth of effective emitters.
    breadth = metrics.clamp01(conc.effective_emitters / n)
    decentral = 100 * (0.6 * (1 - conc.gini_emission) + 0.4 * breadth)

    active_ratio = len(meta.active_neurons) / n
    validator_adequacy = metrics.clamp01(len(meta.validators) / 8)
    participation = 100 * (0.7 * active_ratio + 0.3 * validator_adequacy)

    trust_mean = metrics.mean([v.trust for v in meta.validators]) if meta.validators else 0.0
    consensus_mean = metrics.mean([x.consensus for x in meta.neurons])
    consensus = 100 * metrics.clamp01(0.5 * trust_mean + 0.5 * consensus_mean)

    # Alignment: emission should track incentive; validators should be
    # independent (few copying pairs relative to all pairs).
    alignment_corr = metrics.pearson(
        [x.incentive for x in meta.neurons], [x.emission for x in meta.neurons]
    )
    independence = 1.0 - (len(flagged) / len(pairs) if pairs else 0.0)
    alignment = 100 * metrics.clamp01(
        0.6 * max(0.0, alignment_corr) + 0.4 * independence
    )

    high = sum(1 for a in found if a.severity == "high")
    medium = sum(1 for a in found if a.severity == "medium")
    # Penalise per anomaly *kind*, not per instance, so one systemic issue
    # (e.g. many stale neurons) cannot zero the component on its own.
    high_kinds = len({a.code for a in found if a.severity == "high"})
    medium_kinds = len({a.code for a in found if a.severity == "medium"})
    stability = max(0.0, 100 - 12 * high_kinds - 5 * medium_kinds)

    components = (
        HealthComponent("decentralisation", decentral, 0.25,
                        f"emission Gini {conc.gini_emission:.3f}, "
                        f"{conc.effective_emitters:.1f} effective emitters of {n}"),
        HealthComponent("participation", participation, 0.20,
                        f"{active_ratio:.0%} active, {len(meta.validators)} validators"),
        HealthComponent("consensus & trust", consensus, 0.20,
                        f"mean validator trust {trust_mean:.2f}, "
                        f"mean consensus {consensus_mean:.2f}"),
        HealthComponent("incentive alignment", alignment, 0.20,
                        f"incentive/emission correlation {alignment_corr:.2f}, "
                        f"{len(flagged)} copying pair(s)"),
        HealthComponent("stability", stability, 0.15,
                        f"{high} high / {medium} medium anomalies"),
    )
    score = sum(c.score * c.weight for c in components)

    recs: list[str] = []
    if conc.gini_emission > 0.6:
        recs.append("Emission is highly concentrated; consider a per-neuron "
                    "cap or flatter incentive curve (try: simulate cap:0.10).")
    if flagged:
        recs.append("Investigate flagged validator pairs for weight copying "
                    "before the next tempo; check whether they run independent "
                    "evaluation.")
    if active_ratio < 0.7:
        recs.append("Many neurons are inactive; check axon reachability and "
                    "whether registration cost is deterring miners.")
    if len(meta.validators) < 8:
        recs.append("Fewer than 8 validators: recruit validators or lower the "
                    "permit threshold to harden consensus.")
    if trust_mean < 0.5 and meta.validators:
        recs.append("Mean validator trust is low; review how trust is earned "
                    "in the incentive mechanism.")
    if not recs:
        recs.append("No structural red flags; keep monitoring per tempo and "
                    "diff reports over time.")

    return HealthReport(score=score, grade=_grade(score),
                        components=components, recommendations=tuple(recs))


@dataclass(frozen=True)
class Analysis:
    meta: Metagraph
    concentration: Concentration
    health: HealthReport
    copy_pairs: tuple[CopyPair, ...]
    anomalies: tuple[Anomaly, ...]


def analyse(meta: Metagraph) -> Analysis:
    return Analysis(
        meta=meta,
        concentration=concentration(meta),
        health=health(meta),
        copy_pairs=tuple(weight_copying(meta)),
        anomalies=tuple(anomalies(meta)),
    )
