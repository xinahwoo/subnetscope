"""Render an Analysis as Markdown (humans / GitHub / Notion) or JSON (tools)."""
from __future__ import annotations

import json
from dataclasses import asdict

from .analysis import Analysis


def analysis_to_dict(analysis: Analysis) -> dict:
    meta = analysis.meta
    conc = analysis.concentration
    return {
        "subnet": {
            "netuid": meta.netuid,
            "name": meta.name,
            "block": meta.block,
            "tempo": meta.tempo,
            "source": meta.source,
            "neurons": len(meta.neurons),
            "validators": len(meta.validators),
            "miners": len(meta.miners),
            "active": len(meta.active_neurons),
            "total_emission": round(meta.total_emission, 6),
            "total_stake": round(meta.total_stake, 2),
        },
        "health": {
            "score": round(analysis.health.score, 2),
            "grade": analysis.health.grade,
            "components": [
                {"name": c.name, "score": round(c.score, 2),
                 "weight": c.weight, "detail": c.detail}
                for c in analysis.health.components
            ],
            "recommendations": list(analysis.health.recommendations),
        },
        "concentration": {
            **{k: (round(v, 4) if isinstance(v, float) else v)
               for k, v in asdict(conc).items()},
            "hhi_emission_10k": round(conc.hhi_emission_10k, 1),
            "label": conc.concentration_label,
        },
        "weight_copying": [
            {"validator_a": p.validator_a, "validator_b": p.validator_b,
             "pearson": round(p.pearson, 4), "cosine": round(p.cosine, 4),
             "topk_jaccard": round(p.topk_jaccard, 4),
             "shared_targets": p.shared_targets, "flagged": p.flagged}
            for p in analysis.copy_pairs
        ],
        "anomalies": [
            {"severity": a.severity, "code": a.code, "uid": a.uid,
             "message": a.message}
            for a in analysis.anomalies
        ],
        "top_emitters": [
            {"uid": n.uid, "role": n.role, "emission": round(n.emission, 6),
             "share": round(n.emission / meta.total_emission, 4)
             if meta.total_emission else 0.0,
             "stake": round(n.stake, 2), "trust": round(n.trust, 3),
             "incentive": round(n.incentive, 4), "active": n.active}
            for n in sorted(meta.neurons, key=lambda x: -x.emission)[:10]
        ],
    }


def render_json(analysis: Analysis) -> str:
    return json.dumps(analysis_to_dict(analysis), indent=2) + "\n"


def render_markdown(analysis: Analysis) -> str:
    meta, conc, health = analysis.meta, analysis.concentration, analysis.health
    title = meta.name or f"Subnet {meta.netuid}"
    lines = [
        f"# SubnetScope report — {title} (netuid {meta.netuid})",
        "",
        f"- Block: {meta.block} · Tempo: {meta.tempo} · Source: `{meta.source}`",
        f"- Neurons: {len(meta.neurons)} "
        f"({len(meta.validators)} validators, {len(meta.miners)} miners, "
        f"{len(meta.active_neurons)} active)",
        f"- Total emission in snapshot: {meta.total_emission:.4f} · "
        f"Total stake: {meta.total_stake:,.0f}",
        "",
        f"## Health score: {health.score:.1f} / 100 (grade {health.grade})",
        "",
        "| Component | Score | Weight | Detail |",
        "|---|---:|---:|---|",
    ]
    for c in health.components:
        lines.append(f"| {c.name} | {c.score:.1f} | {c.weight:.0%} | {c.detail} |")

    lines += [
        "",
        "## Emission concentration",
        "",
        f"- Gini (emission / stake): {conc.gini_emission:.3f} / {conc.gini_stake:.3f}",
        f"- HHI (emission): {conc.hhi_emission_10k:,.0f} / 10,000 "
        f"— {conc.concentration_label}",
        f"- Effective emitters: {conc.effective_emitters:.1f} of {len(meta.neurons)}",
        f"- Top-1 / top-5 emission share: {conc.top1_emission_share:.1%} / "
        f"{conc.top5_emission_share:.1%}",
        f"- Nakamoto coefficient (emission / stake): "
        f"{conc.nakamoto_emission} / {conc.nakamoto_stake}",
        "",
        "## Validator weight-copying check",
        "",
    ]
    if analysis.copy_pairs:
        lines += ["| Validators | Pearson | Cosine | Top-5 overlap | Flagged |",
                  "|---|---:|---:|---:|---|"]
        for p in analysis.copy_pairs[:10]:
            lines.append(
                f"| {p.validator_a} vs {p.validator_b} | {p.pearson:.3f} | "
                f"{p.cosine:.3f} | {p.topk_jaccard:.2f} | "
                f"{'**YES**' if p.flagged else 'no'} |")
        lines += ["",
                  "_Flagged = Pearson and cosine both ≥ 0.95. Similarity is a "
                  "prompt to investigate, not proof of copying._"]
    else:
        lines.append("No validator weight vectors in this snapshot.")

    lines += ["", "## Anomalies", ""]
    if analysis.anomalies:
        for a in analysis.anomalies:
            uid = f" uid {a.uid}:" if a.uid is not None else ":"
            lines.append(f"- **[{a.severity}] {a.code}**{uid} {a.message}")
    else:
        lines.append("None detected.")

    lines += ["", "## Top emitters", "",
              "| UID | Role | Emission | Share | Stake | Trust | Incentive | Active |",
              "|---:|---|---:|---:|---:|---:|---:|---|"]
    for n in sorted(meta.neurons, key=lambda x: -x.emission)[:10]:
        share = n.emission / meta.total_emission if meta.total_emission else 0.0
        lines.append(
            f"| {n.uid} | {n.role} | {n.emission:.4f} | {share:.1%} | "
            f"{n.stake:,.0f} | {n.trust:.2f} | {n.incentive:.3f} | "
            f"{'yes' if n.active else 'no'} |")

    lines += ["", "## Recommendations", ""]
    lines += [f"- {r}" for r in health.recommendations]
    lines += ["", "_Generated by SubnetScope. Analytics only — not financial advice._", ""]
    return "\n".join(lines)
