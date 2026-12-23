"""SubnetScope command-line interface.

Examples:
    python -m subnetscope analyze data/sample_metagraph.json
    python -m subnetscope analyze data/sample_metagraph.json --format json
    python -m subnetscope health data/sample_metagraph.json
    python -m subnetscope copycheck data/sample_metagraph.json
    python -m subnetscope simulate data/sample_metagraph.json cap:0.10 sybil:20
    python -m subnetscope compare data/sample_metagraph.json data/sample_healthy.json
    python -m subnetscope selftest
    python -m subnetscope analyze live:1@finney        # needs optional SDK
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .analysis import analyse
from .ingest import IngestError, load_source
from .report import render_json, render_markdown
from .simulate import ScenarioError, available_scenarios, run_scenario
from .testing_framework import (
    proportional_mechanism,
    run_mechanism_suite,
    sqrt_mechanism,
    run_synthetic_suite,
    softmax_mechanism,
    topk_mechanism,
)

EXIT_OK, EXIT_ERROR, EXIT_CHECK_FAILED = 0, 2, 1


def _load(spec: str):
    return load_source(spec)


def cmd_analyze(args) -> int:
    analysis = analyse(_load(args.source))
    text = render_json(analysis) if args.format == "json" else render_markdown(analysis)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text, end="" if text.endswith("\n") else "\n")
    return EXIT_OK


def cmd_health(args) -> int:
    meta = _load(args.source)
    analysis = analyse(meta)
    h = analysis.health
    print(f"{meta.name or 'Subnet ' + str(meta.netuid)} (netuid {meta.netuid}) "
          f"@ block {meta.block}")
    print(f"Health: {h.score:.1f}/100  grade {h.grade}")
    for c in h.components:
        print(f"  {c.name:<22} {c.score:5.1f}  (weight {c.weight:.0%})  {c.detail}")
    print("Recommendations:")
    for rec in h.recommendations:
        print(f"  - {rec}")
    return EXIT_OK


def cmd_copycheck(args) -> int:
    analysis = analyse(_load(args.source))
    if not analysis.copy_pairs:
        print("No validator weight vectors in this snapshot.")
        return EXIT_OK
    print(f"{'pair':<14} {'pearson':>8} {'cosine':>8} {'top5':>6}  flagged")
    flagged = 0
    for p in analysis.copy_pairs:
        flagged += int(p.flagged)
        print(f"{p.validator_a} vs {p.validator_b:<8} {p.pearson:8.3f} "
              f"{p.cosine:8.3f} {p.topk_jaccard:6.2f}  "
              f"{'YES' if p.flagged else 'no'}")
    print(f"\n{flagged} flagged pair(s) at threshold 0.95 "
          "(similarity is a prompt to investigate, not proof).")
    return EXIT_CHECK_FAILED if flagged and args.fail_on_flag else EXIT_OK


def cmd_anomalies(args) -> int:
    analysis = analyse(_load(args.source))
    if not analysis.anomalies:
        print("No anomalies detected.")
        return EXIT_OK
    for a in analysis.anomalies:
        uid = f" uid={a.uid}" if a.uid is not None else ""
        print(f"[{a.severity:<6}] {a.code}{uid}: {a.message}")
    return EXIT_OK


def cmd_simulate(args) -> int:
    meta = _load(args.source)
    results = [run_scenario(meta, spec) for spec in args.scenarios]
    if args.format == "json":
        print(json.dumps(
            [{"scenario": r.scenario, "description": r.description,
              "before": r.before, "after": r.after,
              "health_delta": round(r.health_delta, 2)} for r in results],
            indent=2))
        return EXIT_OK
    for r in results:
        print(f"\nScenario {r.scenario} — {r.description}")
        print(f"  {'metric':<22} {'before':>10} {'after':>10}")
        for key in r.before:
            print(f"  {key:<22} {r.before[key]:>10} {r.after[key]:>10}")
        print(f"  health delta: {r.health_delta:+.2f}")
    return EXIT_OK


def cmd_compare(args) -> int:
    rows = []
    for spec in args.sources:
        meta = _load(spec)
        a = analyse(meta)
        rows.append((meta, a))
    print(f"{'subnet':<28} {'health':>7} {'grade':>5} {'gini':>6} "
          f"{'HHI':>7} {'top1':>7} {'anomalies':>9}")
    for meta, a in rows:
        label = f"netuid {meta.netuid} · {meta.name or 'subnet'}"[:28]
        print(f"{label:<28} {a.health.score:7.1f} {a.health.grade:>5} "
              f"{a.concentration.gini_emission:6.3f} "
              f"{a.concentration.hhi_emission_10k:7.0f} "
              f"{a.concentration.top1_emission_share:7.1%} "
              f"{len(a.anomalies):9d}")
    return EXIT_OK


def cmd_validate(args) -> int:
    meta = _load(args.source)
    print(f"OK: netuid {meta.netuid}, {len(meta.neurons)} neurons "
          f"({len(meta.validators)} validators, {len(meta.miners)} miners), "
          f"block {meta.block}, source {meta.source}")
    return EXIT_OK


def cmd_selftest(args) -> int:
    mechanisms = {
        "proportional": proportional_mechanism,
        "softmax(t=0.2)": softmax_mechanism(0.2),
        "topk(k=3)": topk_mechanism(3),
        "sqrt (concave)": sqrt_mechanism,
    }
    all_passed = True
    print("Synthetic metagraph suite:")
    for result in run_synthetic_suite():
        all_passed &= result.passed
        print(f"  [{'PASS' if result.passed else 'FAIL'}] {result.name}: {result.detail}")
    for name, mechanism in mechanisms.items():
        print(f"\nMechanism suite — {name}:")
        for result in run_mechanism_suite(mechanism):
            all_passed &= result.passed
            print(f"  [{'PASS' if result.passed else 'FAIL'}] {result.name}: {result.detail}")
    print("\nNote: a FAIL here is information, not a crash — the concave "
          "sqrt mechanism is *expected* to fail sybil-resistance (splitting "
          "one miner multiplies its weight), which is exactly what this "
          "framework exists to surface before deployment.")
    # Selftest demonstrates the framework; only synthetic-suite failures
    # (analyser regressions) fail the command.
    synthetic_ok = all(r.passed for r in run_synthetic_suite())
    return EXIT_OK if synthetic_ok else EXIT_CHECK_FAILED


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="subnetscope",
        description="Subnet health & emission analytics plus a "
                    "miner/validator testing framework for Bittensor.")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_source(p, help_text="JSON path, or live:<netuid>[@network]"):
        p.add_argument("source", help=help_text)

    p = sub.add_parser("analyze", help="full report (markdown or JSON)")
    add_source(p)
    p.add_argument("--format", choices=["markdown", "json"], default="markdown")
    p.add_argument("--out", help="write report to this file instead of stdout")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("health", help="health score breakdown only")
    add_source(p)
    p.set_defaults(func=cmd_health)

    p = sub.add_parser("copycheck", help="validator weight-copying detection")
    add_source(p)
    p.add_argument("--fail-on-flag", action="store_true",
                   help="exit 1 if any pair is flagged (CI gate)")
    p.set_defaults(func=cmd_copycheck)

    p = sub.add_parser("anomalies", help="list anomaly flags")
    add_source(p)
    p.set_defaults(func=cmd_anomalies)

    p = sub.add_parser(
        "simulate",
        help="incentive scenarios: " + ", ".join(
            f"{k}:<v>" for k in available_scenarios()))
    add_source(p)
    p.add_argument("scenarios", nargs="+", metavar="SCENARIO")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_simulate)

    p = sub.add_parser("compare", help="compare health across snapshots/subnets")
    p.add_argument("sources", nargs="+")
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("validate", help="check a snapshot file loads cleanly")
    add_source(p)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("selftest",
                       help="run synthetic + mechanism testing-framework suites")
    p.set_defaults(func=cmd_selftest)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (IngestError, ScenarioError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
