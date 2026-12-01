# Claude Opus 5.5 on the polyglot tasks (2026-12-01)

Real runs of `examples/polyglot/experiment.anthropic-opus.yaml`: Claude Code (CLI 2.1.333, Agent SDK
0.2.178) with `claude-opus-5-5` on the Anthropic API, harness A (Claude Code as shipped) vs harness B (A
plus the `spec-to-tests` skill), 12 report tasks × 3 seeds × 2 arms = 72 runs, every run isolated (no
files outside its working directory, network only to `api.anthropic.com`). Cost: **$5.18** (SDK figures at
Anthropic list prices), all 72 runs `ok`.

The 12 tasks were chosen from baseline runs of `deepseek-v4.1-flash` and `claude-haiku-5.5` (mean score
near 0.5; see `examples/polyglot/tasks/README.md`), not from Opus runs.

## Verdicts

| Claim | Verdict | Why |
|---|---|---|
| Selection | PARTIAL | No proposal split is listed, so separation cannot be checked; the admission gate is not cleared (m = 12 tasks, Δ̂ +0.006 + ε 0.707). |
| Activation | PASS | The skill was loaded and invoked in 36/36 B runs and in no A run. |
| Attribution | PARTIAL | B used more compute (output tokens ×1.42, turns ×1.66, tool calls ×1.54, cost ×1.39); the score margin is not distinguished from zero. |
| Improvement | PARTIAL | Retention split not run. |

## Scores

Opus solves almost everything without the skill: 70 of 72 runs scored 1.00.

| | A (no skill) | B (skill) |
|---|---:|---:|
| mean score | 0.994 | 0.987 |
| runs at 1.00 | 35/36 | 34/36 |
| cost per run | $0.060 | $0.084 |

Paired by task, B − A = −0.006 (95% task-bootstrap CI [−0.019, +0.000]); 11 tasks tie at 1.00. The only
task below the ceiling is `tree-building` (A 1.00/0.77/1.00, B 1.00/0.77/0.77): the same three hidden tests
fail each time, on the exact wording of an error message
(`Node parent_id should be smaller than it's record_id.`), the kind of detail the skill tells the agent to
check. With one task off the ceiling, these runs cannot show whether the skill helps Opus; they do show that
these tasks are no longer hard for it.

## Adherence ("did the agent follow the skill?")

From the trace, B counted from the moment the skill was invoked, A over the whole run:

| Rubric item | Required | B | A |
|---|---|---:|---:|
| followed (every required item) | | 18/36 | 0/36 |
| read_spec | no | 36/36 | 36/36 |
| write_tests | yes | 36/36 | 0/36 |
| implement (Write/Edit on the stub) | yes | 18/36 | 26/36 |
| run_tests | yes | 18/36 | 0/36 |
| fix_after_failure, rerun_until_pass | yes | n/a (no own test failed) | n/a |

The 18 B runs marked "not followed" are a limit of the rubric, not of the agent: in all 18, Opus edited the
stub with a shell command (`cat > module.py <<'EOF'` or a `python -` script) instead of the Write/Edit tool,
which the `implement` item does not count, and `run_tests` depends on it. Read directly from the commands,
35 of 36 B runs ran their own test file, against 1 of 36 A runs that ran any assert or test script. The
rubric was left as written before the runs; a version that accepts shell writes would need to be fixed
before the next experiment, not fitted to this one.

## Leak checks

No run read files outside its working directory, searched the filesystem, or tried the network (pattern
scan of every command for `grep -r /`, `find /`, `curl`, `wget`, `pip`, `urllib`, `/home/`, `evaluator`,
`reference.py`). Before isolation existed, calibration runs had done all of these; see
`examples/polyglot/tasks/README.md`.

## What changed before this run

- The agent no longer inherits the host's other credentials (GitHub, cloud, gateway keys) or
  `MAX_THINKING_TOKENS`.
- Shell commands are recorded up to 4000 characters (they were cut at 160), so steps chained in one heredoc
  reach the grader. The two runs made before this change were run again.
