"""Incentive scenario simulation: "what happens to health if...?"

Scenarios (``name:value``):

- ``cap:0.10``        cap any neuron at 10% of emission, redistribute excess
- ``sharpen:1.5``     emission_i ** 1.5 renormalised (p>1 concentrates,
                      p<1 flattens; try ``sharpen:0.5`` for a flatter curve)
- ``dropout:3``       top-3 emitters leave; their emission is redistributed
- ``sybil:20``        20 new sybil miners each claim the median miner
                      emission, diluting everyone else
- ``scale:2.0``       total emission doubles (concentration unchanged;
                      sanity check that the metrics are scale-invariant)

Each run returns before/after concentration + health so a subnet owner can
compare mechanism tweaks on the same snapshot before shipping them.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import metrics
from .analysis import concentration, health
from .models import Metagraph


class ScenarioError(ValueError):
    pass


@dataclass(frozen=True)
class ScenarioResult:
    scenario: str
    description: str
    before: dict
    after: dict

    @property
    def health_delta(self) -> float:
        return self.after["health_score"] - self.before["health_score"]


def _summary(meta: Metagraph) -> dict:
    conc = concentration(meta)
    return {
        "health_score": round(health(meta).score, 2),
        "gini_emission": round(conc.gini_emission, 4),
        "hhi_emission_10k": round(conc.hhi_emission_10k, 1),
        "top1_share": round(conc.top1_emission_share, 4),
        "top5_share": round(conc.top5_emission_share, 4),
        "effective_emitters": round(conc.effective_emitters, 2),
        "total_emission": round(meta.total_emission, 6),
        "neurons": len(meta.neurons),
    }


def _redistribute(emissions: dict[int, float], total: float) -> dict[int, float]:
    """Scale a distribution back to ``total`` (no-op when already there)."""
    current = sum(emissions.values())
    if current <= 0 or total <= 0:
        return emissions
    factor = total / current
    return {uid: value * factor for uid, value in emissions.items()}


def _cap(meta: Metagraph, cap_share: float) -> Metagraph:
    if not 0 < cap_share <= 1:
        raise ScenarioError("cap must be a share in (0, 1], e.g. cap:0.10")
    total = meta.total_emission
    cap_value = cap_share * total
    emissions = {n.uid: n.emission for n in meta.neurons}
    # Iteratively cap and redistribute: capping one whale can push the
    # next neuron over the cap once it receives a share of the excess.
    for _ in range(len(emissions) + 1):
        excess = sum(max(0.0, e - cap_value) for e in emissions.values())
        if excess <= 1e-12:
            break
        uncapped = {uid: e for uid, e in emissions.items() if e < cap_value}
        uncapped_total = sum(uncapped.values())
        if uncapped_total <= 0:
            break
        emissions = {
            uid: (cap_value if e >= cap_value
                  else e + excess * (e / uncapped_total))
            for uid, e in emissions.items()
        }
    return meta.with_emissions(_redistribute(emissions, total))


def _sharpen(meta: Metagraph, power: float) -> Metagraph:
    if power <= 0:
        raise ScenarioError("sharpen power must be > 0, e.g. sharpen:0.5")
    total = meta.total_emission
    emissions = {n.uid: (n.emission ** power if n.emission > 0 else 0.0)
                 for n in meta.neurons}
    return meta.with_emissions(_redistribute(emissions, total))


def _dropout(meta: Metagraph, count: int) -> Metagraph:
    if count < 1 or count >= len(meta.neurons):
        raise ScenarioError(
            f"dropout count must be 1..{len(meta.neurons) - 1}")
    ranked = sorted(meta.neurons, key=lambda n: -n.emission)
    leaving = {n.uid for n in ranked[:count]}
    total = meta.total_emission
    emissions = {n.uid: (0.0 if n.uid in leaving else n.emission)
                 for n in meta.neurons}
    return meta.with_emissions(_redistribute(emissions, total))


def _sybil(meta: Metagraph, count: int) -> Metagraph:
    if count < 1:
        raise ScenarioError("sybil count must be >= 1, e.g. sybil:20")
    from dataclasses import replace

    miner_emissions = sorted(n.emission for n in meta.miners if n.emission > 0)
    median = (miner_emissions[len(miner_emissions) // 2]
              if miner_emissions else meta.total_emission / max(1, len(meta.neurons)))
    total = meta.total_emission
    next_uid = max(n.uid for n in meta.neurons) + 1
    sybils = tuple(
        replace(meta.miners[0] if meta.miners else meta.neurons[0],
                uid=next_uid + i, hotkey=f"sybil-{i}", coldkey="sybil-operator",
                emission=median, weights={})
        for i in range(count)
    )
    grown = replace(meta, neurons=meta.neurons + sybils)
    emissions = {n.uid: n.emission for n in grown.neurons}
    return grown.with_emissions(_redistribute(emissions, total))


def _scale(meta: Metagraph, factor: float) -> Metagraph:
    if factor <= 0:
        raise ScenarioError("scale factor must be > 0, e.g. scale:2.0")
    return meta.with_emissions(
        {n.uid: n.emission * factor for n in meta.neurons})


_SCENARIOS = {
    "cap": (_cap, float, "cap each neuron's emission share, redistribute excess"),
    "sharpen": (_sharpen, float, "raise emission to a power (p>1 concentrates, p<1 flattens)"),
    "dropout": (_dropout, int, "top-N emitters leave, emission redistributed"),
    "sybil": (_sybil, int, "N sybil miners claim median emission, diluting others"),
    "scale": (_scale, float, "scale total emission (concentration should not move)"),
}


def available_scenarios() -> dict[str, str]:
    return {name: desc for name, (_, _, desc) in _SCENARIOS.items()}


def run_scenario(meta: Metagraph, spec: str) -> ScenarioResult:
    name, sep, raw = spec.partition(":")
    name = name.strip().lower()
    if not sep or name not in _SCENARIOS:
        raise ScenarioError(
            f"unknown scenario {spec!r}; available: "
            + ", ".join(f"{k}:<value>" for k in _SCENARIOS))
    func, caster, description = _SCENARIOS[name]
    try:
        value = caster(raw)
    except ValueError as exc:
        raise ScenarioError(f"scenario {name} needs a numeric value, got {raw!r}") from exc
    after_meta = func(meta, value)
    return ScenarioResult(
        scenario=spec,
        description=description,
        before=_summary(meta),
        after=_summary(after_meta),
    )
