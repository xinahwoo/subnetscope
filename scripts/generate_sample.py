"""Regenerate the bundled sample snapshots deterministically.

Both files are fictional demo data (no real subnet, hotkeys are placeholders).
sample_metagraph.json plants known pathologies so the demo has something to
find: a weight-copying validator pair, an emission whale, a stale miner, an
inactive earner and a same-coldkey cluster. sample_healthy.json is the
contrast case. Run: python3 scripts/generate_sample.py
"""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from subnetscope.models import Metagraph
from subnetscope.testing_framework import synthetic_metagraph

ROOT = Path(__file__).resolve().parent.parent


def to_json(meta: Metagraph, note: str) -> dict:
    return {
        "_note": note,
        "subnet": {
            "netuid": meta.netuid,
            "name": meta.name,
            "tempo": meta.tempo,
            "emission_per_block": meta.emission_per_block,
        },
        "block": meta.block,
        "neurons": [
            {
                "uid": n.uid,
                "hotkey": n.hotkey,
                "coldkey": n.coldkey,
                "stake": round(n.stake, 2),
                "trust": round(n.trust, 4),
                "consensus": round(n.consensus, 4),
                "incentive": round(n.incentive, 6),
                "dividends": round(n.dividends, 6),
                "emission": round(n.emission, 6),
                "active": n.active,
                "validator_permit": n.validator_permit,
                "last_update_block": n.last_update_block,
                "weights": {str(uid): round(w, 6)
                            for uid, w in sorted(n.weights.items())},
            }
            for n in meta.neurons
        ],
    }


def problematic() -> Metagraph:
    meta = synthetic_metagraph("copying", seed=7)
    block_shift = 1_234_567 - meta.block
    neurons = []
    for n in meta.neurons:
        if n.last_update_block is not None:
            n = replace(n, last_update_block=n.last_update_block + block_shift)
        if n.uid == 6:  # emission whale miner
            n = replace(n, emission=0.34, incentive=0.34, trust=0.55)
        elif n.uid == 7:  # inactive but still earning
            n = replace(n, active=False, emission=0.045)
        elif n.uid == 8:  # stale
            n = replace(n, last_update_block=1_234_567 - 5 * meta.tempo)
        elif n.uid in (20, 21, 22):  # same-coldkey cluster
            n = replace(n, coldkey="demo-coldkey-cluster")
        neurons.append(n)
    return replace(meta, netuid=42, name="Demo Subnet (fictional sample)",
                   block=1_234_567, neurons=tuple(neurons),
                   source="sample")


def healthy() -> Metagraph:
    meta = synthetic_metagraph("healthy", seed=21)
    block_shift = 1_234_567 - meta.block
    neurons = tuple(
        replace(n, last_update_block=n.last_update_block + block_shift)
        if n.last_update_block is not None else n
        for n in meta.neurons)
    return replace(meta, netuid=43, name="Healthy Demo Subnet (fictional sample)",
                   block=1_234_567, neurons=neurons, source="sample")


def main() -> None:
    (ROOT / "data" / "sample_metagraph.json").write_text(
        json.dumps(to_json(problematic(),
                           "Fictional demo snapshot with planted pathologies: "
                           "weight-copying validators 0/1, emission whale uid 6, "
                           "inactive earner uid 7, stale uid 8, coldkey cluster "
                           "uids 20-22."),
                   indent=2) + "\n", encoding="utf-8")
    (ROOT / "data" / "sample_healthy.json").write_text(
        json.dumps(to_json(healthy(), "Fictional healthy demo snapshot."),
                   indent=2) + "\n", encoding="utf-8")
    print("wrote data/sample_metagraph.json and data/sample_healthy.json")


if __name__ == "__main__":
    main()
