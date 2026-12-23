"""Core data model for a metagraph-like snapshot.

The model deliberately mirrors the fields a developer sees on a Bittensor
metagraph (uid, hotkey, stake, trust, consensus, incentive, dividends,
emission, validator_permit, weights) without depending on the Bittensor SDK.
That keeps analysis, simulation and tests runnable offline with the standard
library only, while ``ingest.BittensorSdkSource`` can adapt a live metagraph
into exactly this shape when the SDK is installed.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Neuron:
    uid: int
    hotkey: str = ""
    coldkey: str = ""
    stake: float = 0.0
    rank: float = 0.0
    trust: float = 0.0
    consensus: float = 0.0
    incentive: float = 0.0
    dividends: float = 0.0
    emission: float = 0.0
    active: bool = True
    validator_permit: bool = False
    last_update_block: int | None = None
    # Normalised weight vector: target uid -> weight. May be empty for miners.
    weights: dict[int, float] = field(default_factory=dict)

    @property
    def role(self) -> str:
        return "validator" if self.validator_permit else "miner"


@dataclass(frozen=True)
class Metagraph:
    netuid: int
    name: str = ""
    block: int = 0
    tempo: int = 360
    emission_per_block: float = 0.0
    neurons: tuple[Neuron, ...] = ()
    # Provenance label, e.g. "json:data/sample.json" or "bittensor-sdk:finney".
    source: str = "unknown"

    @property
    def validators(self) -> tuple[Neuron, ...]:
        return tuple(n for n in self.neurons if n.validator_permit)

    @property
    def miners(self) -> tuple[Neuron, ...]:
        return tuple(n for n in self.neurons if not n.validator_permit)

    @property
    def active_neurons(self) -> tuple[Neuron, ...]:
        return tuple(n for n in self.neurons if n.active)

    @property
    def total_emission(self) -> float:
        return sum(n.emission for n in self.neurons)

    @property
    def total_stake(self) -> float:
        return sum(n.stake for n in self.neurons)

    def by_uid(self, uid: int) -> Neuron | None:
        for n in self.neurons:
            if n.uid == uid:
                return n
        return None

    def with_emissions(self, emissions: dict[int, float]) -> "Metagraph":
        """Return a copy with emissions replaced (used by the simulator)."""
        from dataclasses import replace

        neurons = tuple(
            replace(n, emission=float(emissions.get(n.uid, 0.0)))
            for n in self.neurons
        )
        return replace(self, neurons=neurons)
