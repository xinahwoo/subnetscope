# SubnetScope

**Subnet health & emission analytics, plus a miner/validator testing
framework for Bittensor — in zero-dependency Python.**

Subnet owners, validators and miners currently eyeball raw metagraph tables
to answer questions like *"is emission concentrating into a whale?"*, *"is
that validator just copying another validator's weights?"* and *"what
happens to my subnet if the top miner leaves or 20 sybils show up?"*
SubnetScope turns a metagraph snapshot into an explainable health score,
concentration metrics, weight-copying detection, anomaly flags and
incentive simulations — and lets you regression-test your incentive
mechanism against synthetic subnets before you deploy it.

## Quickstart (no installs)

Requires Python 3.10+. There are **no dependencies** for offline mode.

```bash
git clone <this-repo> && cd bittensor-hackathon

# Full markdown report on the bundled (fictional) sample subnet
python3 -m subnetscope analyze data/sample_metagraph.json

# Health score breakdown only
python3 -m subnetscope health data/sample_metagraph.json

# Compare a problematic subnet against a healthy one
python3 -m subnetscope compare data/sample_metagraph.json data/sample_healthy.json

# What if we cap any neuron at 10% of emission? What if 20 sybils arrive?
python3 -m subnetscope simulate data/sample_metagraph.json cap:0.10 sybil:20

# Testing-framework self-test (synthetic subnets + mechanism probes)
python3 -m subnetscope selftest

# Run the test suite
python3 -m unittest discover -s tests -v
```

Optional: `pip install .` provides a `subnetscope` console command.

## What the demo shows

`data/sample_metagraph.json` is a fictional subnet with planted pathologies;
`data/sample_healthy.json` is the contrast case. Actual output:

```
$ python3 -m subnetscope compare data/sample_metagraph.json data/sample_healthy.json
subnet                        health grade   gini     HHI    top1 anomalies
netuid 42 · Demo Subnet (fic    75.6     C  0.356     946   26.0%         6
netuid 43 · Healthy Demo Sub    90.2     A  0.187     464    6.7%         0
```

```
$ python3 -m subnetscope anomalies data/sample_metagraph.json
[high  ] emission-whale: top neuron takes 26.0% of emission
[high  ] inactive-earner uid=7: inactive but earns 3.4% of emission
[high  ] weight-copying uid=0: validators 0 and 1 have near-identical weights (pearson 1.000, cosine 1.000)
[medium] coldkey-cluster: coldkey demo-coldk... controls 3 uids [20, 21, 22] taking 10.0% of emission
[medium] emission-outlier uid=6: emission 0.3400 is >3 sigma above mean
[medium] stale uid=8: no update for 1800 blocks (>2 tempos of 360)
```

```
$ python3 -m subnetscope simulate data/sample_metagraph.json cap:0.10
Scenario cap:0.10 — cap each neuron's emission share, redistribute excess
  metric                     before      after
  health_score                75.62      82.27
  gini_emission              0.3565     0.2264
  top1_share                  0.2599        0.1
  effective_emitters          10.57      20.01
  health delta: +6.65
```

## Features

### 1. Explainable health score (0–100, grade A–F)

Five weighted components, each printed with its raw inputs so the score is
auditable, not a black box:

| Component | Weight | Inputs |
|---|---:|---|
| Decentralisation | 25% | emission Gini, effective emitters / neurons |
| Participation | 20% | active ratio, validator count adequacy |
| Consensus & trust | 20% | mean validator trust, mean consensus |
| Incentive alignment | 20% | incentive↔emission correlation, validator independence |
| Stability | 15% | anomaly kinds by severity |

### 2. Emission concentration analytics

Gini (emission and stake), Herfindahl–Hirschman Index with the standard
<1500 / 1500–2500 / >2500 bands, effective number of emitters (1/HHI),
top-1/top-5 share, Nakamoto coefficient and Shannon entropy.

### 3. Validator weight-copying detection

Pairwise Pearson correlation **and** cosine similarity between validator
weight vectors, plus top-5 target overlap (Jaccard). A pair is flagged only
when both similarities are ≥ 0.95. Similarity is a prompt to investigate,
not proof of intent — two honest validators can agree on an obvious winner,
which is why the full pair table is reported. `copycheck --fail-on-flag`
exits non-zero, so it can gate CI or a monitoring cron.

### 4. Anomaly flags

Emission/stake whales, inactive earners, stale neurons (>2 tempos without
update), incentive-without-trust, emission outliers (>3σ), same-coldkey
clusters (possible single-operator sybils), duplicate hotkeys, validators
with empty/unnormalised/self-heavy weights, too few validators, low
activity.

### 5. Incentive simulation

Compare mechanism tweaks on the same snapshot before shipping them:

| Scenario | Meaning |
|---|---|
| `cap:0.10` | cap any neuron at 10% of emission, redistribute excess (iteratively) |
| `sharpen:0.5` / `sharpen:2` | emission^p renormalised — flatter / sharper incentive curve |
| `dropout:3` | top-3 emitters leave, emission redistributed |
| `sybil:20` | 20 sybil miners claim median emission, diluting everyone |
| `scale:2.0` | total emission doubles (concentration must not move — sanity check) |

### 6. Miner/validator testing framework

- **Synthetic metagraphs** with known pathologies (`healthy`,
  `concentrated`, `copying`, `stale`), deterministic by seed, for
  regression-testing analytics and alerting with no chain access.
- **Mechanism probes**: feed any `scores -> weights` callable through
  weights-normalised, monotonicity, **sybil-resistance** (splitting one
  miner into 5 identities must not increase its weight) and
  dropout-robustness checks. The bundled concave `sqrt` mechanism
  demonstrably *fails* sybil-resistance — exactly the class of bug this
  catches pre-deployment. See `examples/test_your_mechanism.py`.

### 7. Reports & interop

`analyze --format markdown|json [--out file]`. JSON is stable and
machine-readable for dashboards, bots and other Bittensor tooling; the
library API (`from subnetscope import analyse, load_source, ...`) embeds in
validator/miner codebases. Weight vectors are accepted as a uid→weight
object, an aligned list, or a list of `{uid, weight}` objects, so exports
from different tools load without preprocessing.

## Input format & live mode

Offline input is a metagraph-like JSON snapshot (schema documented in
`subnetscope/ingest.py`, example in `data/`). For live data, an adapter
interface (`MetagraphSource`) is implemented by `BittensorSdkSource`, which
lazily imports the official `bittensor` SDK — it is **not** a dependency,
so the CLI, tests and demo run anywhere:

```bash
pip install bittensor            # optional, only for live mode
python3 -m subnetscope analyze live:1@finney
```

> Honesty note: the live adapter is written defensively against the SDK's
> metagraph attributes but was developed and tested offline against
> snapshots; verify it against your SDK version before relying on it in
> production. All bundled data is fictional.

## Architecture

```
subnetscope/
  models.py             Neuron / Metagraph dataclasses (SDK-shaped, SDK-free)
  ingest.py             JSON loader + MetagraphSource protocol + live SDK adapter
  metrics.py            Gini, HHI, Nakamoto, Pearson, cosine, entropy (pure)
  analysis.py           health score, concentration, copying, anomalies
  simulate.py           cap / sharpen / dropout / sybil / scale scenarios
  testing_framework.py  synthetic subnets + mechanism probes
  report.py             markdown / JSON rendering
  cli.py                analyze · health · copycheck · anomalies ·
                        simulate · compare · validate · selftest
data/                   fictional sample snapshots (regenerate:
                        python3 scripts/generate_sample.py)
tests/                  unittest suite, no network, no fixtures to download
examples/               test_your_mechanism.py
docs/submission-draft.md  hackathon submission fields + demo script
```

## Go-to-market (short version)

- **Who pays:** subnet owners (emission is their budget; concentration and
  copying silently waste it), validators (prove independent evaluation),
  and prospective miners choosing where to register.
- **Wedge:** free open-source CLI + CI gate (`copycheck --fail-on-flag`);
  hosted per-tempo monitoring, historical diffs and alerts as the paid
  layer; mechanism-audit reports for new subnets pre-launch.
- **Distribution:** Bittensor Discord/GitHub, subnet-owner communities,
  "health badge" READMEs that link back, integration into validator
  templates.
- **Moat:** historical snapshot corpus + tuned anomaly thresholds per
  subnet archetype; the testing framework becomes the default pre-flight
  check in subnet templates.

## Limitations

- Snapshot analytics: one block in time. Trend/diff analysis needs a
  snapshot history (roadmap: scheduled capture + report diffing).
- Health weights are opinionated defaults, documented above; they are a
  starting point for discussion, not ground truth.
- Copying detection flags similarity, not intent.
- Analytics only — not financial advice.

## Roadmap

Historical diffing and alerting (Telegram/Discord) · per-subnet threshold
profiles · axon-reachability probing for miners · web dashboard over the
JSON report · mechanism-audit mode combining simulation + probes into a
single pre-launch report.

## License

MIT — see [LICENSE](LICENSE).
