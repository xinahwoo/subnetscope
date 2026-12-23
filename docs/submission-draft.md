# HackQuest submission draft — SubnetScope

> Status: **draft only. Not registered, not submitted, repo not pushed.**
> Fill the `<...>` placeholders at submission time and re-verify every
> field against the live HackQuest form before sending.

## Competition facts (as verified by the team)

- Platform: HackQuest, Bittensor hackathon, $17k total prize pool.
- **Track 2 — Tools: $3k** (1st $1,500 / 2nd $1,000 / 5 × $100).
  Track 3 — Build with Subnets: also $3k, same split.
- Deadline: **conservative deadline 2027-01-12 23:59 (UTC+8)**.
  ⚠️ Discrepancy noted: the official page also shows a Jan 19 roster lock.
  Plan against Jan 12; treat anything later as buffer, and re-check the
  official page before submitting.
- Required: project overview + track, open-source GitHub repo with setup
  instructions, working prototype, demo video, short GTM pitch.
- Prize payout: KYC + USDC (winner completes KYC personally).
- Track 2 judging: relevance 10 · utility 25 · technical 25 ·
  originality 10 · developer experience 15 · interoperability 15.

## Track choice

**Primary: Track 2 (Tools).** SubnetScope is developer tooling for subnet
owners, validators and miners: analytics CLI + testing framework. It also
fits Track 3's spirit (built for/with subnets), but Track 2's rubric maps
directly onto what was built — utility and DX are the product. Submit to
one track unless the rules explicitly allow both; do not assume dual entry.

## Project name

SubnetScope

## One-liner

Explainable subnet health & emission analytics plus a miner/validator
testing framework for Bittensor — zero-dependency Python, runs offline on a
metagraph snapshot, with an optional live Bittensor SDK adapter.

## Overview (paste-ready)

Subnet owners, validators and miners judge subnet health by eyeballing raw
metagraph tables. That misses the expensive problems: emission quietly
concentrating into a whale, a validator copying another validator's weights
instead of evaluating miners, stale or inactive neurons still earning, and
incentive mechanisms that turn out to be sybil-vulnerable only after launch.

SubnetScope turns a metagraph snapshot into decisions:

1. **Explainable health score (0–100, A–F)** — five weighted components
   (decentralisation, participation, consensus & trust, incentive
   alignment, stability), each printed with its raw inputs.
2. **Emission concentration analytics** — Gini, HHI with standard bands,
   effective emitters, top-1/top-5 share, Nakamoto coefficient, entropy.
3. **Validator weight-copying detection** — pairwise Pearson + cosine
   similarity of weight vectors with top-5 overlap; flagged only when both
   ≥ 0.95, reported as evidence to investigate, not proof.
4. **Anomaly flags** — whales, inactive earners, stale neurons, coldkey
   clusters, duplicate hotkeys, self-weighted validators, and more.
5. **Incentive simulation** — cap, sharpen/flatten, dropout, sybil and
   scale scenarios compared before/after on the same snapshot.
6. **Miner/validator testing framework** — deterministic synthetic
   subnets (healthy / concentrated / copying / stale) and mechanism probes
   (monotonicity, sybil-resistance, dropout-robustness) so a subnet team
   can regression-test its incentive mechanism before deploying. The
   bundled concave sqrt mechanism demonstrably fails sybil-resistance.

It is zero-dependency Python 3.10+: clone and run, no installs, full
unittest suite offline. Input is a metagraph-like JSON snapshot (sample
data included); a `MetagraphSource` adapter interface with an optional,
lazily-imported Bittensor SDK implementation covers live mode
(`analyze live:1@finney`). Reports render as Markdown for humans and stable
JSON for dashboards/bots, and the library API embeds into validator/miner
codebases.

Honesty notes: bundled sample data is fictional with planted pathologies;
the live adapter is defensive but was developed/tested offline — verify
against your SDK version. Analytics only, not financial advice.

## How it maps to Track 2 judging

| Criterion | Weight | Evidence in repo |
|---|---:|---|
| Relevance | 10 | Built specifically for Bittensor metagraphs: emission, weights, tempo, validator permits |
| Utility | 25 | Answers owner/validator/miner questions (concentration, copying, sybil, dropout) with recommendations, CI gate exit code |
| Technical | 25 | Pure tested metrics core, iterative cap redistribution, dual-metric copying detection, simulation engine, synthetic-subnet generator |
| Originality | 10 | Explainable health score + mechanism pre-flight probes (sybil/monotonicity/dropout) in one tool |
| Developer experience | 15 | Zero dependencies, one-command demo on bundled data, clear errors, examples/, full README |
| Interoperability | 15 | JSON report schema, library API, flexible weight-vector input formats, optional SDK adapter behind an interface |

## Links (fill at submission)

- GitHub (open source, MIT, setup in README): `<repo-url>`
- Demo video: `<video-url>`
- Team / contact: `<name, contact>`

## Setup instructions (for the form, short version)

```bash
git clone <repo-url> && cd <repo>
python3 -m subnetscope analyze data/sample_metagraph.json   # no installs needed
python3 -m unittest discover -s tests -v                    # test suite
# optional live mode: pip install bittensor && python3 -m subnetscope analyze live:1@finney
```

## GTM pitch (short, paste-ready)

Subnet emission is a budget, and today it leaks silently — to whales,
copiers and sybils — because owners lack basic observability. SubnetScope
is the free open-source CLI that makes subnet health legible in one
command, with a CI gate validators can run every tempo. The paid layer is
hosted per-tempo monitoring, historical diffs and alerts for subnet teams,
plus pre-launch mechanism audits using the testing framework. Distribution
runs through subnet-owner communities, health badges in subnet READMEs,
and integration into validator/subnet templates — every badge and CI gate
is a backlink. The moat compounds: a historical snapshot corpus and
per-archetype anomaly thresholds no newcomer can recreate quickly.

## Demo video script (~2.5 minutes, real terminal, no slides)

Record the actual CLI; narrate over it. Pre-open a terminal in the repo.

| Time | On screen | Narration |
|---|---|---|
| 0:00–0:15 | Title / repo README top | "SubnetScope: subnet health and emission analytics for Bittensor, plus a testing framework for your incentive mechanism. Zero dependencies — watch." |
| 0:15–0:40 | `python3 -m subnetscope compare data/sample_metagraph.json data/sample_healthy.json` | "Two fictional subnets. One scores 75.6, grade C, with six anomalies; the healthy one 90.2, grade A. Here's what's wrong with the first." |
| 0:40–1:05 | `python3 -m subnetscope anomalies data/sample_metagraph.json` then `copycheck` | "A whale taking 26% of emission, an inactive earner, a stale miner, a coldkey cluster — and validators 0 and 1 with weight correlation 1.000. That's weight copying, flagged only when Pearson and cosine both pass 0.95." |
| 1:05–1:30 | `python3 -m subnetscope health data/sample_metagraph.json` | "The health score is explainable: five components, each with its raw inputs. No black box." |
| 1:30–1:55 | `python3 -m subnetscope simulate data/sample_metagraph.json cap:0.10 sybil:20` | "Before changing your mechanism, simulate it. Capping emission at 10% lifts health from 75.6 to 82.3. Twenty sybils diluting the subnet: health drops. Decide with numbers." |
| 1:55–2:20 | `python3 examples/test_your_mechanism.py` | "And test your mechanism before launch: this concave sqrt curve fails sybil-resistance — splitting one miner into five identities nearly doubles its weight. Better to learn that here than on mainnet." |
| 2:20–2:35 | `python3 -m unittest discover -s tests` (fast) + README GTM section | "Full test suite, offline. Free CLI today; hosted monitoring and mechanism audits are the business. SubnetScope — make subnet health legible." |

Checklist before recording: font large enough to read at 720p, commands
pre-typed in shell history, no personal paths/tokens on screen, verify
every number spoken matches the terminal output.

## Pre-submission checklist

- [ ] Re-verify deadline and track rules on the official HackQuest page
      (Jan 12 conservative vs Jan 19 roster-lock discrepancy).
- [ ] Push public GitHub repo (MIT license present, README setup verified
      from a clean clone, no secrets in history).
- [ ] Record demo video from the script above; upload and check playback.
- [ ] Fill overview + Track 2 selection, repo URL, video URL, GTM pitch.
- [ ] Confirm team roster before any roster lock.
- [ ] Winner path ready: KYC documents + USDC wallet (personal step).
- [ ] Final human review of every form field before pressing submit.
