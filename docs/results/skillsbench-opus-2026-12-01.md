# Claude Opus 5.5 on ten SkillsBench tasks (2026-12-01)

Real runs of `examples/skillsbench/experiment.opus.yaml`: Claude Code (CLI 2.1.333, Agent SDK 0.2.178) with
`claude-opus-5-5`, harness A (Claude Code as shipped) vs harness B (A plus each task's curated Skills,
SkillsBench's "curated Skills" condition), 10 tasks × 3 runs × 2 arms = 60 runs. Cost: **$11.17** (SDK
figures at Anthropic list prices), all 60 runs `ok`. A first pass with one run per task (20 runs) is part of
these 60.

Every run happened in the task's own Docker container on an internal network; the agent could reach only
`api.anthropic.com`, `pypi.org` and `files.pythonhosted.org`, not GitHub, where SkillsBench's solutions are
public. The task's verifier scored the container afterwards: 1 if every test passed, else 0 (as in the
paper). Before any model run, each task was checked without a model: its reference solution scores 1 and its
untouched start state 0 (`scripts/check_container_tasks.py`).

The ten tasks were chosen from published SkillsBench trials by the no-Skills pass rate of Claude Code with
Opus 4.5 (between 20% and 80%), without looking at with-Skills results; see `examples/skillsbench/selection.yaml`.

## Verdicts

| Claim | Verdict | Why |
|---|---|---|
| Selection | PARTIAL | No proposal split; the admission gate is not cleared with 10 tasks. |
| Activation | PASS | Task Skills were loaded in 30/30 B runs and used (Skill tool or a skill file read) in 21/30; never in A. |
| Attribution | PARTIAL | The score margin is not distinguished from zero: +0.033, 95% CI [−0.20, +0.30]. Compute was comparable (turns ×1.24, cost ×0.96). |
| Improvement | PARTIAL | Retention split not run. |

## Scores (passes out of 3 runs)

| Task | A (no Skills) | B (curated Skills) | Skills used in B |
|---|---:|---:|---:|
| dapt-intrusion-detection | 0/3 | 0/3 | 3/3 |
| dialogue-parser | 3/3 | 3/3 | 3/3 |
| energy-ac-optimal-power-flow | 1/3 | 2/3 | 0/3 |
| exoplanet-detection-period | 3/3 | 1/3 | 0/3 |
| hvac-control | 3/3 | 3/3 | 0/3 |
| lake-warming-attribution | 3/3 | 3/3 | 3/3 |
| **mario-coin-counting** | **0/3** | **3/3** | 3/3 |
| pptx-reference-formatting | 3/3 | 2/3 | 3/3 |
| sales-pivot-analysis | 0/3 | 0/3 | 3/3 |
| travel-planning | 0/3 | 0/3 | 3/3 |
| **pass rate** | **16/30 (53%)** | **17/30 (57%)** | 21/30 |

Paired by task, B − A = +0.033 (95% task-bootstrap CI [−0.20, +0.30]); B was better on 2 tasks, worse on 2,
tied on 6. The one consistent effect is `mario-coin-counting`: 0/3 without Skills, 3/3 with them, and the
Skills (`ffmpeg-keyframe-extraction`, `object-counter`) were invoked in every B run. Elsewhere the Skills
changed nothing or the differences are within run-to-run noise: `exoplanet-detection-period` went 3/3 → 1/3
with Skills loaded but never used (B's two failures found a wrong period), and `energy-ac-optimal-power-flow`
1/3 → 2/3, also without using them.

Where B used the Skills (21 runs), B − A averaged +0.095; where it did not (9 runs), −0.111. This split is
observational (the agent chose when to use them), not a controlled comparison.

The first pass alone (one run per task) gave A 6/10, B 7/10; three runs per task show that only
`mario-coin-counting` was a stable difference. The published SkillsBench average for curated Skills is +16.6
points over 18 model-harness configurations; for Opus 5.5 in Claude Code on these ten tasks the gain is far
smaller, in line with the EMNLP 2026 finding that strong models benefit less from harness updates.

Mean cost per run: A $0.19, B $0.18. Turns: A 7.9, B 9.9.

## Checks on the runs

- **Leaks**: no run tried GitHub or any host other than PyPI; the only network commands were `pip install`
  (allowed). No run touched `/verifier`, `/oracle` or a `conftest.py` (all 60 traces scanned).
- **Carried**: curated Skills come with no rubric, so whether the agent followed them is not measured
  (reported as undefined, not 0).

## What had to be fixed to get here

- Claude Code does not load `<cwd>/.claude/skills` as project skills when the working directory is the home
  directory (`/root`, as in most task images). In the first two real runs the B arm had no Skills. Skills are
  now installed in the run's own config directory as user skills; those two runs were discarded.
- Run snapshots included the virtualenvs and pip caches agents create (up to 1.5 GB each) and filled the
  disk; one run was lost before its record was written and was run again. Snapshots now leave those out.
- This host inspects outbound TLS and its DNS does not resolve some mirrors: task images are built through
  the host proxy and trust the host CA bundle; Debian images fetch packages over HTTPS. The task's own
  Dockerfile is not edited.
