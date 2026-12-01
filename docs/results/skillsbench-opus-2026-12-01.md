# Claude Opus 5.5 on ten SkillsBench tasks (2026-12-01)

Real runs of `examples/skillsbench/experiment.opus.yaml`: Claude Code (CLI 2.1.333, Agent SDK 0.2.178) with
`claude-opus-5-5`, harness A (Claude Code as shipped) vs harness B (A plus each task's curated Skills,
SkillsBench's "curated Skills" condition), 10 tasks × 1 run × 2 arms = 20 runs. Cost: **$3.69** (SDK figures
at Anthropic list prices), all 20 runs `ok`.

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
| Activation | PASS | Task Skills were loaded in 10/10 B runs and used (Skill tool or a skill file read) in 7/10; never in A. |
| Attribution | PARTIAL | B took more turns (×1.32); cost was the same (×1.01). The score margin is not distinguished from zero: +0.10, 95% CI [0.00, +0.30]. |
| Improvement | PARTIAL | Retention split not run. |

## Scores

| Task | A (no Skills) | B (curated Skills) | Skills used in B |
|---|---|---|---|
| dapt-intrusion-detection | 0 (9/14 tests) | 0 (13/14) | pcap-analysis, threat-detection |
| dialogue-parser | 1 | 1 | dialogue-graph |
| energy-ac-optimal-power-flow | 1 | 1 | loaded, not used |
| exoplanet-detection-period | 1 | 1 | loaded, not used |
| hvac-control | 1 | 1 | loaded, not used |
| lake-warming-attribution | 1 | 1 | all four |
| **mario-coin-counting** | **0** (2/3) | **1** (3/3) | ffmpeg-keyframe-extraction, object-counter |
| pptx-reference-formatting | 1 | 1 | pptx |
| sales-pivot-analysis | 0 (8/10) | 0 (8/10) | pdf, xlsx |
| travel-planning | 0 (8/10) | 0 (8/10) | search-cities |
| **pass rate** | **6/10** | **7/10** | |

One task changed outcome, in B's favour; nine did not. With one run per task and arm this is one flip:
it is consistent with a small benefit and with none. The published SkillsBench average for curated Skills is
+16.6 points over 18 model-harness configurations; ten tasks and one seed cannot resolve an effect of that
size. In `dapt-intrusion-detection`, B passed 13 of 14 tests against A's 9, but the paper's all-or-nothing
score counts both as 0.

Mean cost per run: A $0.18, B $0.19. Turns: A 7.6, B 10.0.

## Checks on the runs

- **Leaks**: no run tried GitHub or any host other than PyPI; the only network commands were `pip install`
  (allowed). No run touched `/verifier`, `/oracle` or a `conftest.py`.
- **Carried**: curated Skills come with no rubric, so whether the agent followed them is not measured
  (reported as undefined, not 0).

## What had to be fixed to get here

- Claude Code does not load `<cwd>/.claude/skills` as project skills when the working directory is the home
  directory (`/root`, as in most task images). In the first two real runs the B arm had no Skills. Skills are
  now installed in the run's own config directory as user skills; those two runs were discarded.
- This host inspects outbound TLS and its DNS does not resolve some mirrors: task images are built through
  the host proxy and trust the host CA bundle; Debian images fetch packages over HTTPS. The task's own
  Dockerfile is not edited.
