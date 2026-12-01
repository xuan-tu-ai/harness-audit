# Claude Haiku 5.5 on 40 SkillsBench tasks (2026-12-01)

Real runs of `examples/skillsbench/experiment.haiku40.yaml`: Claude Code with `claude-haiku-5-5`, harness A
(Claude Code as shipped) vs harness B (A plus each task's curated Skills), 40 tasks × 3 runs × 2 arms = 240
runs, $3.58 (SDK figures at Anthropic list prices). 231 runs ended normally and 9 hit the task's own time
limit (A 5, B 4); a timeout counts as a failure, as in the paper. Thirty of the runs (five tasks) are shared
with the ten-task Haiku experiment.

**How the tasks were chosen** (`selection40.yaml`, fixed before any model run on them): SkillsBench's 87
tasks, minus the 4 whose image installs a web browser, shuffled with seed 20261201; each was checked in that
order without a model (reference solution scores 1, untouched start 0, under the experiment's network policy)
and the first 40 that passed were kept. Twelve tasks before the cutoff were left out: five whose reference
solution fails under the network policy (only the model endpoint and PyPI), six whose image does not build
on this host (one larger than its free disk), and one whose Dockerfile copies the Skills into the image.
Tasks that first failed because of this host (Docker Hub rate limits, a full disk, CPU limits) were checked
again; see `check40.yaml`.

## Verdicts

| Claim | Verdict | Why |
|---|---|---|
| Selection | PARTIAL | No proposal split; the admission gate is not cleared with 40 tasks (Δ̂ + ε = +0.29). |
| Activation | PASS | Skills loaded in 120/120 B runs, used in 74/120, never in A. |
| Attribution | PARTIAL | Margin +0.098, 95% CI [−0.003, +0.203], p = 0.094: not distinguished from zero at 5%. B used less compute (output tokens ×0.79, cost ×0.68). |
| Improvement | PARTIAL | Retention split not run. |

## Results

Pass rate: **A 46/120 (38%), B 57/120 (48%)**. By task: B better on 13, worse on 6, tied on 21.

Where B used the Skills (74 runs), B − A averaged **+0.153**; where it did not (46 runs), **+0.008**. The gain
sits in the runs that used the Skills, which is what a real Skill effect should look like (observational:
the agent chose when to use them).

Passes out of 3 runs (B better, B worse, then ties):

| Task | A | B | Skills used in B |
|---|---:|---:|---:|
| earthquake-plate-calculation | 0/3 | 3/3 | 3/3 |
| manufacturing-fjsp-optimization | 0/3 | 2/3 | 3/3 |
| mario-coin-counting | 1/3 | 3/3 | 3/3 |
| sec-financial-report | 0/3 | 2/3 | 3/3 |
| threejs-structure-parser | 0/3 | 2/3 | 3/3 |
| adaptive-cruise-control | 0/3 | 1/3 | 0/3 |
| dapt-intrusion-detection | 0/3 | 1/3 | 3/3 |
| dynamic-object-aware-egomotion | 0/3 | 1/3 | 3/3 |
| financial-modeling-qa | 0/3 | 1/3 | 0/3 |
| invoice-fraud-detection | 0/3 | 1/3 | 0/3 |
| lake-warming-attribution | 0/3 | 1/3 | 3/3 |
| manufacturing-equipment-maintenance | 0/3 | 1/3 | 3/3 |
| powerlifting-coef-calc | 2/3 | 3/3 | 0/3 |
| tictoc-unnecessary-abort-detection | 3/3 | 2.7/3 | 0/3 |
| paratransit-routing | 1/3 | 0/3 | 0/3 |
| syzkaller-ppdev-syzlang | 2/3 | 1/3 | 1/3 |
| weighted-gdp-calc | 3/3 | 2/3 | 1/3 |
| gravitational-wave-detection | 2/3 | 0/3 | 3/3 |
| grid-dispatch-operator | 3/3 | 1/3 | 1/3 |
| 3d-scan-calc | 3/3 | 3/3 | 3/3 |
| azure-bgp-oscillation-route-leak | 0/3 | 0/3 | 3/3 |
| citation-check | 3/3 | 3/3 | 0/3 |
| court-form-filling | 0/3 | 0/3 | 3/3 |
| dialogue-parser | 2.0/3 | 2.0/3 | 3/3 |
| econ-detrending-correlation | 3/3 | 3/3 | 2/3 |
| energy-unit-commitment | 0/3 | 0/3 | 1/3 |
| manufacturing-codebook-normalization | 0/3 | 0/3 | 3/3 |
| mars-clouds-clustering | 3/3 | 3/3 | 2/3 |
| offer-letter-generator | 3/3 | 3/3 | 2/3 |
| paper-anonymizer | 3/3 | 3/3 | 3/3 |
| pddl-airport-planning | 0/3 | 0/3 | 2/3 |
| pddl-tpp-planning | 3/3 | 3/3 | 3/3 |
| pdf-excel-diff | 3/3 | 3/3 | 0/3 |
| quantum-numerical-simulation | 0/3 | 0/3 | 0/3 |
| r2r-mpc-control | 3/3 | 3/3 | 0/3 |
| sales-pivot-analysis | 0/3 | 0/3 | 3/3 |
| shock-analysis-demand | 0/3 | 0/3 | 1/3 |
| software-dependency-audit | 0/3 | 0/3 | 3/3 |
| video-silence-remover | 0/3 | 0/3 | 1/3 |
| xlsx-recover-data | 0/3 | 0/3 | 3/3 |

Largest gains: `earthquake-plate-calculation` (0/3 → 3/3), `mario-coin-counting` (1/3 → 3/3, as with Opus
and in the ten-task run), `manufacturing-fjsp-optimization`, `sec-financial-report`, `threejs-structure-parser`
(0/3 → 2/3). Largest losses: `gravitational-wave-detection` and `grid-dispatch-operator` (each −2), with the
Skills used.

## Compared with the earlier runs

| Experiment | A | B | B − A | 95% CI |
|---|---:|---:|---:|---|
| Haiku 5.5, 10 tasks × 3 | 11/30 | 16/30 | +0.167 | [−0.167, +0.433] |
| **Haiku 5.5, 40 tasks × 3** | **46/120** | **57/120** | **+0.098** | **[−0.003, +0.203]** |
| Opus 5.5, 10 tasks × 3 | 16/30 | 17/30 | +0.033 | [−0.20, +0.30] |

More tasks narrowed the interval from about ±0.30 to ±0.10 and brought the estimate down from +0.17 to +0.10;
the ten-task result was partly luck. The SkillsBench paper reports +16.6 points on average over 18
model-harness configurations (tasks without browsers, with this network policy, are a different mix).

## Checks on the runs

- **Leaks**: no command reached GitHub, the benchmark's repository, `/verifier`, `/oracle` or a `conftest.py`.
  Agents tried `curl` 15 times (e.g. to look up DOIs in `citation-check`); the gate allows only the model
  endpoint and PyPI, so those requests were refused.
- **Carried**: curated Skills have no rubric, so whether the agent followed them is not measured.

## What had to be fixed during these runs

- Image builds hit Docker Hub's anonymous rate limit; builds now use a registry mirror, and base images are
  pulled once.
- Docker's build cache (19 GB) and test temp dirs that copied the fetched task data (12 GB per test session)
  filled the disk; both are fixed.
- A stalled `apt` download hung an image build for an hour; apt now retries and times out, builds are limited
  to 20 minutes and retried, and a task whose image will not build is skipped instead of stopping the run.
- A tool result over 1 MB broke the SDK's message stream (`max_buffer_size` raised; such a failure is not
  scored), and timed-out runs had no cost, so the budget guard charged them the whole per-run cap (usage is
  now summed from the streamed messages).
