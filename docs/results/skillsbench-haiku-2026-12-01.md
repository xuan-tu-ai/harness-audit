# Claude Haiku 5.5 on ten SkillsBench tasks (2026-12-01)

The Opus experiment repeated with `claude-haiku-5-5` (`examples/skillsbench/experiment.haiku.yaml`): same
ten tasks, same harnesses (A: Claude Code as shipped; B: plus each task's curated Skills), same container and
network setup, 3 runs per task and arm = 60 runs. Cost: **$0.58**, all 60 runs `ok`. The tasks were chosen
from Opus 4.5 results (see `selection.yaml`), not for Haiku.

## Verdicts

| Claim | Verdict | Why |
|---|---|---|
| Selection | PARTIAL | No proposal split; the admission gate is not cleared with 10 tasks. |
| Activation | PASS | Skills loaded in 30/30 B runs, used in 21/30, never in A. |
| Attribution | PARTIAL | Margin +0.167, 95% CI [−0.167, +0.433], p = 0.45; inside the A/A noise band. B used less compute (output tokens ×0.69, cost ×0.76). |
| Improvement | PARTIAL | Retention split not run. |

## Scores (passes out of 3 runs)

| Task | A (no Skills) | B (curated Skills) | Skills used in B |
|---|---:|---:|---:|
| dapt-intrusion-detection | 0/3 | 1/3 | 3/3 |
| dialogue-parser | 2/3 | 2/3 | 3/3 |
| energy-ac-optimal-power-flow | 1/3 | 2/3 | 0/3 |
| exoplanet-detection-period | 0/3 | 2/3 | 0/3 |
| hvac-control | 3/3 | 2/3 | 0/3 |
| lake-warming-attribution | 0/3 | 1/3 | 3/3 |
| **mario-coin-counting** | **1/3** | **3/3** | 3/3 |
| **pptx-reference-formatting** | **3/3** | **0/3** | 3/3 |
| sales-pivot-analysis | 0/3 | 0/3 | 3/3 |
| **travel-planning** | **1/3** | **3/3** | 3/3 |
| **pass rate** | **11/30 (37%)** | **16/30 (53%)** | 21/30 |

B was better on 6 tasks, worse on 2, tied on 2. The +16.7-point difference is close to the paper's average
for curated Skills (+16.6), but with ten tasks it is not distinguished from zero.

- `mario-coin-counting` again improves with Skills (1/3 → 3/3), as with Opus (0/3 → 3/3).
- `travel-planning` improves (1/3 → 3/3); its Skills are search scripts over the task's data.
- `pptx-reference-formatting` gets worse (3/3 → 0/3): with the `pptx` Skill, Haiku failed to centre the
  titles in two runs and wrote no output file in the third, while without it Haiku passed every run.
- `exoplanet-detection-period` and `energy-ac-optimal-power-flow` improved in B although the Skills were never
  used there; differences of that kind are run-to-run noise, so part of the overall +16.7 is too.

## Opus 5.5 and Haiku 5.5 side by side

| | Opus A | Opus B | Haiku A | Haiku B |
|---|---:|---:|---:|---:|
| pass rate | 16/30 | 17/30 | 11/30 | 16/30 |
| B − A | | +0.03 | | +0.17 |
| cost per run | $0.19 | $0.18 | $0.011 | $0.008 |

With the Skills, Haiku reached Opus's pass rate without Skills (16/30) at about 1/20 of the cost. The Skills
helped the weaker model more, as SkillsBench and the EMNLP 2026 paper report; neither difference is
statistically resolved with ten tasks.

## Checks on the runs

No run tried GitHub or touched `/verifier`, `/oracle` or a `conftest.py` (all 60 traces scanned). Every run
was served by `claude-haiku-5-5`.
