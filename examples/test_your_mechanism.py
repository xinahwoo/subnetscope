"""Example: test your own incentive mechanism before deploying a subnet.

Run from the repo root:  python3 examples/test_your_mechanism.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from subnetscope.testing_framework import run_mechanism_suite


def my_mechanism(scores: dict[int, float]) -> dict[int, float]:
    """Replace this with your subnet's scoring -> weights logic.

    This example uses a concave sqrt curve, which the suite will flag as
    sybil-vulnerable — try proportional weights to see it pass.
    """
    roots = {uid: math.sqrt(max(0.0, s)) for uid, s in scores.items()}
    total = sum(roots.values())
    return {uid: r / total for uid, r in roots.items()} if total else roots


if __name__ == "__main__":
    for result in run_mechanism_suite(my_mechanism):
        print(f"[{'PASS' if result.passed else 'FAIL'}] "
              f"{result.name}: {result.detail}")
