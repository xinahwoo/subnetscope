"""Ingestion: JSON files today, live Bittensor SDK through an adapter.

Accepted JSON shape (see data/sample_metagraph.json)::

    {
      "subnet": {"netuid": 42, "name": "...", "tempo": 360,
                 "emission_per_block": 0.5},
      "block": 1234567,
      "neurons": [
        {"uid": 0, "hotkey": "5...", "coldkey": "5...", "stake": 1000,
         "trust": 0.9, "consensus": 0.8, "incentive": 0.1,
         "dividends": 0.2, "emission": 0.05, "active": true,
         "validator_permit": true, "last_update_block": 1234500,
         "weights": {"3": 0.6, "4": 0.4}}
      ]
    }

``weights`` may also be a list aligned by uid, or a list of
``{"uid": n, "weight": w}`` objects, so exports from different tools load
without a preprocessing step.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .models import Metagraph, Neuron


class IngestError(ValueError):
    """Raised with a human-readable message when input cannot be parsed."""


@runtime_checkable
class MetagraphSource(Protocol):
    """Anything that can produce a Metagraph snapshot."""

    def load(self) -> Metagraph:  # pragma: no cover - protocol
        ...


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_weights(raw: Any) -> dict[int, float]:
    weights: dict[int, float] = {}
    if raw is None:
        return weights
    if isinstance(raw, dict):
        for key, value in raw.items():
            try:
                weights[int(key)] = _as_float(value)
            except (TypeError, ValueError):
                continue
    elif isinstance(raw, list):
        for i, item in enumerate(raw):
            if isinstance(item, dict):
                uid = item.get("uid", i)
                try:
                    weights[int(uid)] = _as_float(item.get("weight", 0.0))
                except (TypeError, ValueError):
                    continue
            else:
                w = _as_float(item)
                if w != 0.0:
                    weights[i] = w
    return {uid: w for uid, w in weights.items() if w != 0.0}


def parse_metagraph(data: Any, source: str = "dict") -> Metagraph:
    if not isinstance(data, dict):
        raise IngestError("top-level JSON must be an object")
    subnet = data.get("subnet") or {}
    if not isinstance(subnet, dict):
        raise IngestError('"subnet" must be an object')
    raw_neurons = data.get("neurons")
    if not isinstance(raw_neurons, list) or not raw_neurons:
        raise IngestError('"neurons" must be a non-empty list')

    neurons: list[Neuron] = []
    seen_uids: set[int] = set()
    for i, raw in enumerate(raw_neurons):
        if not isinstance(raw, dict):
            raise IngestError(f"neurons[{i}] must be an object")
        if "uid" not in raw:
            raise IngestError(f"neurons[{i}] is missing required field 'uid'")
        try:
            uid = int(raw["uid"])
        except (TypeError, ValueError) as exc:
            raise IngestError(f"neurons[{i}].uid is not an integer") from exc
        if uid in seen_uids:
            raise IngestError(f"duplicate uid {uid}")
        seen_uids.add(uid)
        last_update = raw.get("last_update_block")
        neurons.append(
            Neuron(
                uid=uid,
                hotkey=str(raw.get("hotkey", "")),
                coldkey=str(raw.get("coldkey", "")),
                stake=_as_float(raw.get("stake")),
                rank=_as_float(raw.get("rank")),
                trust=_as_float(raw.get("trust")),
                consensus=_as_float(raw.get("consensus")),
                incentive=_as_float(raw.get("incentive")),
                dividends=_as_float(raw.get("dividends")),
                emission=_as_float(raw.get("emission")),
                active=bool(raw.get("active", True)),
                validator_permit=bool(raw.get("validator_permit", False)),
                last_update_block=(
                    int(last_update) if last_update is not None else None
                ),
                weights=_parse_weights(raw.get("weights")),
            )
        )
    neurons.sort(key=lambda n: n.uid)
    return Metagraph(
        netuid=int(subnet.get("netuid", data.get("netuid", 0))),
        name=str(subnet.get("name", data.get("name", ""))),
        block=int(data.get("block", subnet.get("block", 0)) or 0),
        tempo=int(subnet.get("tempo", 360) or 360),
        emission_per_block=_as_float(subnet.get("emission_per_block")),
        neurons=tuple(neurons),
        source=source,
    )


class JsonFileSource:
    """Load a metagraph snapshot from a JSON file (the offline default)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def load(self) -> Metagraph:
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            raise IngestError(f"cannot read {self.path}: {exc}") from exc
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise IngestError(f"{self.path} is not valid JSON: {exc}") from exc
        return parse_metagraph(data, source=f"json:{self.path.name}")


class BittensorSdkSource:
    """Optional live adapter over the official ``bittensor`` Python SDK.

    The SDK is *not* a dependency of SubnetScope. It is imported lazily so
    the CLI, tests and demo run anywhere with zero installs. When the SDK
    is present, ``load()`` reads the metagraph for ``netuid`` and converts
    its array-like attributes defensively (``tolist()`` when available).

    Example (requires ``pip install bittensor``)::

        meta = BittensorSdkSource(netuid=1, network="finney").load()
    """

    def __init__(self, netuid: int, network: str = "finney"):
        self.netuid = int(netuid)
        self.network = network

    def load(self) -> Metagraph:
        try:
            import bittensor as bt  # type: ignore[import-not-found]
        except ImportError as exc:
            raise IngestError(
                "live mode needs the optional Bittensor SDK: "
                "pip install bittensor  (offline JSON mode needs nothing)"
            ) from exc

        subtensor = bt.Subtensor(network=self.network)
        mg = subtensor.metagraph(self.netuid)

        def arr(name: str) -> list:
            value = getattr(mg, name, [])
            if hasattr(value, "tolist"):
                return list(value.tolist())
            return list(value)

        def at(values: list, i: int, default=0.0):
            return values[i] if i < len(values) else default

        uids = arr("uids")
        weights_rows = arr("W")  # validator weight matrix, may be sparse-ish
        neurons = []
        for i, uid in enumerate(uids):
            row = weights_rows[i] if i < len(weights_rows) else []
            if hasattr(row, "tolist"):
                row = row.tolist()
            neurons.append(
                Neuron(
                    uid=int(uid),
                    hotkey=str(at(arr("hotkeys"), i, "")),
                    coldkey=str(at(arr("coldkeys"), i, "")),
                    stake=_as_float(at(arr("S"), i)),
                    rank=_as_float(at(arr("R"), i)),
                    trust=_as_float(at(arr("T"), i)),
                    consensus=_as_float(at(arr("C"), i)),
                    incentive=_as_float(at(arr("I"), i)),
                    dividends=_as_float(at(arr("D"), i)),
                    emission=_as_float(at(arr("E"), i)),
                    active=bool(at(arr("active"), i, True)),
                    validator_permit=bool(at(arr("validator_permit"), i, False)),
                    last_update_block=(
                        int(at(arr("last_update"), i))
                        if at(arr("last_update"), i, None) is not None
                        else None
                    ),
                    weights=_parse_weights(list(row)),
                )
            )
        return Metagraph(
            netuid=self.netuid,
            name=str(getattr(mg, "name", "") or ""),
            block=int(getattr(mg, "block", 0) or 0),
            neurons=tuple(sorted(neurons, key=lambda n: n.uid)),
            source=f"bittensor-sdk:{self.network}",
        )


def load_source(spec: str) -> Metagraph:
    """Resolve a CLI source spec: a JSON path, or ``live:<netuid>[@network]``."""
    if spec.startswith("live:"):
        rest = spec[len("live:"):]
        netuid_str, _, network = rest.partition("@")
        try:
            netuid = int(netuid_str)
        except ValueError as exc:
            raise IngestError(
                f"invalid live spec {spec!r}; expected live:<netuid>[@network]"
            ) from exc
        return BittensorSdkSource(netuid, network or "finney").load()
    return JsonFileSource(spec).load()
