# harness-audit

**English** · [Tiếng Việt](docs/i18n/README.vi.md)

[![CI](https://github.com/xuan-tu-ai/harness-audit/actions/workflows/ci.yml/badge.svg)](https://github.com/xuan-tu-ai/harness-audit/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

**Did that harness change really make the agent better?** `harness-audit` takes the runs of two
versions of an agent harness (A = before, B = after) and returns a verdict for each of the four claims
that a reported improvement rests on: **Selection, Activation, Attribution, Improvement**. Each verdict
is `PASS`, `PARTIAL`, `FAIL` or `UNKNOWN`, with the reasons and the numbers behind them.

It comes with a local web app: pick a task set and a model, see the cost before you spend anything, watch
the runs, and read the result in plain words, with the statistics one click away.

The four claims are defined in §6 of the technical report *Harness Self-Evolution: Theory, Algorithms, Evaluation, Applications, and Impact*
(Wei et al., 2026, [OpenReview](https://openreview.net/pdf?id=m5jsFGXUM2)), the companion of the preprint *Self-Evolving Agent Harness*
([arXiv:2610.18813](https://arxiv.org/abs/2610.18813)), which gives the admission gate (Eq. 8). The evidence
rubric is from the repository [zgcagi/Harness-RSI](https://github.com/zgcagi/Harness-RSI) (CC BY 4.0). harness-audit is an independent
implementation; see [Attribution](#attribution-and-citation).

![The harness-audit web app: the result of an experiment in plain words, A and B scores, cost, and the four checks](docs/assets/ui-detail.png)

<sub>Screenshot of a **demo experiment built from synthetic data** (the app's "Load demo data" button), not a
real result. Real-run results: see [Dogfood results](#dogfood-results).</sub>

## Why

The paper's audit of 93 reported harness-improvement comparisons found that most give evidence of a
clean evaluation split, but few show that the update actually ran in the scored runs or that the gain
exceeds run-to-run noise and extra compute:

| Claim | Met | Partial | Not met |
|---|---:|---:|---:|
| Selection | 43 | 16 | 34 |
| Activation | 8 | 85 | 0 |
| Attribution | 10 | 82 | 1 |
| Improvement | 53 | 18 | 22 |

<sub>Source: Harness-RSI [`docs/reported-evidence.md`](https://github.com/zgcagi/Harness-RSI/blob/main/docs/reported-evidence.md)
(2026-10-17 snapshot), CC BY 4.0. None of the 93 met all four.</sub>

harness-audit makes those checks routine for your own harness changes, in a terminal or in CI.

## Quick start

You need Python 3.10 or newer. [pipx](https://pipx.pypa.io) or [uv](https://docs.astral.sh/uv/) install
harness-audit in its own environment. It is not on PyPI yet, so install it from GitHub:

```bash
pipx install "harness-audit[claude] @ git+https://github.com/xuan-tu-ai/harness-audit"
```

```bash
harness-audit ui
```

Or run it once without installing:

```bash
uvx --from "harness-audit[claude] @ git+https://github.com/xuan-tu-ai/harness-audit" harness-audit ui
```

`harness-audit ui` opens the app in your browser at `http://127.0.0.1:37800`. The first screen walks you
through three steps:

1. **Setup check**: Python, the Claude Agent SDK and CLI, your API key variable, Docker, git, disk space.
   Each problem comes with the command that fixes it.
2. **Load demo data**: three experiments built from synthetic data, to see what a result looks like. Free.
3. **New experiment**: run harness A and B on a real task set. You see the estimated cost and set a hard
   cap before anything is spent.

Real runs need an Anthropic API key in an environment variable (`export ANTHROPIC_API_KEY=...` in the shell
that starts `harness-audit ui`). The SkillsBench task sets also need Docker.

### Or in a terminal

```bash
harness-audit synth --scenario double_tokens --out demo
```

```bash
harness-audit audit demo/runs.jsonl --manifest demo/manifest.yaml --out demo/report
```

The last command prints the four verdicts and writes `demo/report/report.html`, `report.md` and
`audit.json`. `harness-audit synth --scenario list` shows the other synthetic scenarios, one per planted
defect.

## The web app

| | |
|---|---|
| ![Experiments list](docs/assets/ui-list.png) | **Experiments.** One card per experiment, with the result in one sentence, the 95% range, the cost and the four checks. Running experiments show live progress. |
| ![New experiment, step 1 of 4](docs/assets/ui-new.png) | **New experiment.** Four steps: task set, model, size and budget, review. Start with a *quick trial* (a few tasks) to check the setup for cents, then run the full set. |
| ![Comparing three experiments](docs/assets/ui-compare.png) | **Compare.** Put experiments side by side: the B − A difference with its range for each, and the tasks they share. |

On an experiment's page:

- **Result**: "B is better than A by 12 points", with the range the true difference is likely in, how often
  B actually loaded and used the change, and the cost of B relative to A. When one of the checks is not a
  clear pass, a warning says the gain may not come from the change.
- **The four checks**: each claim in plain words, then every check behind it and why it passed or not.
- **By task** and **Runs**: per-task scores for A and B; click a run to see its trace (the tools it called,
  whether it loaded and used the change) and the scorer's output.
- **Full report**: the same HTML report the terminal command writes.

The app is in English and Vietnamese (Settings → Language) and has a light and a dark theme.

### Cost control

Nothing is spent until you press **Start**. Before that you see how many runs are planned, how many are
already cached (free), a typical and a worst-case cost, and you set a maximum. A run that could cross the
maximum is not started, and each run has its own cap. **Stop** ends the run at once and removes its
containers. Cached runs are reused when you run an experiment again.

### Your data and your keys

- Everything stays on your computer, in `~/.harness-audit/` (change it with `--home` or
  `HARNESS_AUDIT_HOME`): `experiments/` (one folder per experiment, with its runs, report and log),
  `tasks/` (downloaded SkillsBench tasks), `cache/` (finished runs, reused for free).
- The app never asks for, stores or shows an API key. You choose which environment variable a run reads
  (`ANTHROPIC_API_KEY` by default), and the app only shows whether it is set.
- The server listens on `127.0.0.1` only. The address it prints carries a random session token; requests
  without it, or from another site, are refused.
- **Settings → Add a results folder** adds runs made elsewhere (any folder with a `runs.jsonl` and a
  `manifest.yaml`). Started from a checkout of this repository, the app also lists the experiments
  published in [`results/`](results/) as **Published**.

### Troubleshooting

Open **Setup check** in the app; it is the first place to look. Common cases:

| Problem | Fix |
|---|---|
| "No API key variable is set" | `export ANTHROPIC_API_KEY=...` in the same shell, then start `harness-audit ui` again. A key in another variable (e.g. `CLAUDE_API_KEY`) works too: choose it in step 2 of New experiment. |
| SkillsBench needs Docker | Start Docker Desktop, or `sudo systemctl start docker` on Linux. |
| Port 37800 is taken | The app uses the next free port and prints it. Or pass `--port`. |
| The browser does not open | Copy the address `harness-audit ui` prints (with its `?token=`) into a browser. |
| Polyglot runs are not isolated | Isolating runs from the hidden tests and the network needs Linux; on macOS and Windows the app says so on the task set's card. |

## The four claims

The unit of audit is one **primary comparison**: arm B against arm A on the `report` split. A claim
about one comparison cannot borrow evidence from another model, benchmark or experiment.

| Claim | Question | harness-audit checks |
|---|---|---|
| **Selection** | Was the reported number measured, or picked? | Report tasks are disjoint from the tasks that proposed the update and from the admission tasks (by id and content hash); the report split was not used to choose the round or configuration and was not reused; the paper's admission gate `Δ̂ + sqrt(2·ln(K·T/δ)/m) < 0` on fresh tasks, with `m` counted in **tasks**, not seeds; **oracle integrity**: the scorer stayed out of the agent's reach (evaluator unchanged after each run, no traced tool call touching hidden tests). |
| **Activation** | Did the update operate in the scored runs? | Per changed artifact, the report's three rates (Eq. 11) over the scored B runs where the update applies (`applies_to`, declared in advance): **load** and **reach** over those runs, **carry** over the runs that loaded it (guidance) or reached it (code). For a skill or prompt, carried means the trajectory **adhered** to it, read against a rubric of its steps (see [Adherence](#adherence-did-the-agent-follow-the-skill)). A rate with nothing to divide by is shown as undefined with its counts, never as 0. Score difference when the update was activated versus not. |
| **Attribution** | Did the gain come from the update, not noise, compute or the evaluator? | Same evaluator and model, including the **served model version** (a snapshot that differs between A and B fails), decoding settings and runtime; arms differ only in the declared artifacts; inference envelope (output tokens, turns, tool calls, **model calls** including sub-agents and verifiers, **attempts**) within a ratio of A; **search cost** stated apart from the scored runs; paired bootstrap over tasks and a sign-flip permutation test; Δ compared with an A/A noise band. |
| **Improvement** | How far does the gain reach? | Task distance between report tasks and update-forming tasks; gain on task groups that did not form the update; no regression on a retention split beyond your threshold. |

> **Activation** — "*Available*: the artifact entered the run. *Reached*: the changed path executed.
> *Carried*: its effect reached the intended downstream use." — Harness-RSI, `docs/evidence-criteria.md`
>
> **Attribution** — "Full evidence requires three conditions: isolate the update, control inference
> resources, and show a margin beyond measured execution variation." — *ibid.*
>
> "Repeated rollouts reduce execution noise but do not add independent tasks." — Harness-RSI `README.md` §3.2

### Verdicts and rubric grades

Every check has a status: `pass`, `warn` (the rubric's *partial*), `fail` (*not met*), `skip`
(data missing) or `note` (an advisory flag that does not change the verdict). A claim is `FAIL` if any
check fails, `PARTIAL` if any warns or a required check lacks data, `UNKNOWN` if nothing could be
evaluated, else `PASS`. Missing data never yields `PASS`: runs without traces make Activation `UNKNOWN`.

Each claim also reports a **rubric grade** (`C/O/N/U`) computed from the published rubric's own
conditions only. harness-audit is deliberately stricter in four places, and the report shows both:

- Improvement also requires a gain on held-out task groups and non-regression on retention (the rubric
  grades task distance only).
- A changed evaluator or model is `FAIL` for Attribution (the rubric grades it partial).
- The admission gate and oracle integrity (a control from the report's Table 5) are reported under
  Selection; the rubric does not grade them.

### Adherence: did the agent follow the skill?

Loading a skill is not following it: the companion report cites two agents that load skills at almost the
same rate (0.961 and 0.957) while following them at 0.350 and 0.757. harness-audit therefore reads
*carried* for a skill or prompt as adherence to a **rubric drawn from its text**, declared next to the
harness (`rubrics:` in `harness.yaml`, or `rubric:` on a changed artifact in the manifest):

```yaml
rubrics:
  skills/python-bugfix/SKILL.md:
    - {id: fix, text: "3. Fix the function", tool: "Edit|Write", pattern: '\.py$'}
    - {id: public_tests, text: "4. Run python test_public.py", tool: Bash, pattern: 'test_public\.py', after: [fix]}
    - {id: fix_after_failure, text: "5. If a check fails, fix the code", tool: "Edit|Write", on_failure_of: [public_tests]}
    - {id: list_edge_cases, text: "2. List the edge cases", check: judge, required: false}
```

Each item is matched against the trace's tool calls (tool name, command or path, and whether the call
succeeded), in order (`after`) and only from the moment the skill was invoked; `on_failure_of` items apply
only in runs where a listed check failed. A run *followed* the skill when every required item that could be
decided was met. The report shows each item's rate in B and, over whole runs, in A, so a procedure the
agent follows anyway does not count as the update operating (the `adherence` check notes it). Items a
trace cannot show, such as "think about edge cases", are `check: judge`: they are decided only by
`rubric_judgment` events from an external judge (`harness_audit.adherence.Judge`); the audit itself never
calls a model. Declared `signatures` still work as a one-item rubric.

The full mapping from each paper criterion to its check, with the exact status rules, is in
[PLAN.md](PLAN.md#2-mapping-from-paper-criteria-to-checks).

### Tested against planted defects

`tests/test_planted.py` generates one synthetic experiment per defect and asserts that the matching
check fires, that the other checks stay quiet, and that a clean experiment passes all four claims:

| Scenario | Planted defect | Caught by | Verdict |
|---|---|---|---|
| `clean` | none | — | PASS ×4 |
| `split_leak` | a third of the report tasks also proposed the update | `split_disjoint_proposal`, `task_distance` | Selection, Improvement PARTIAL |
| `never_activated` | B loads the skill but never invokes it | `reached_or_carried` (+ note "improvement not via the update path") | Activation PARTIAL |
| `double_tokens` | B wins with ~2× output tokens, turns, tool calls | `envelope` | Attribution PARTIAL |
| `evaluator_changed` | B scored by a different evaluator | `same_evaluator` | Attribution FAIL |
| `same_group_only` | gain only on the group that formed the update | `heldout_gain` | Improvement PARTIAL |
| `retention_regression` | B regresses on earlier tasks | `retention` | Improvement FAIL |
| `no_traces` | no traces collected | `reached_or_carried` | Activation UNKNOWN |
| `oracle_touched` | some B runs read the hidden tests | `oracle_integrity` | Selection PARTIAL |
| `reached_not_followed` | B invokes the skill but rarely follows it | `adherence` (note) | PASS ×4 (reached is enough for the rubric's existence test) |
| `model_version_drift` | the provider served B from another model snapshot | `model_record` | Attribution FAIL |

## Audit your own runs (any framework)

`harness-audit audit` needs only a JSONL file and, optionally, a manifest. No agent framework is
imported. One line per run:

```json
{"run_id": "r1", "task_id": "t-101", "task_group": "strings", "split": "report", "arm": "B",
 "harness_hash": "sha256:bb", "seed": 0, "model": "my-model", "score": 1.0, "evaluator_hash": "sha256:ev",
 "usage": {"output_tokens": 950, "num_turns": 5, "tool_calls": 8, "cost_usd": 0.0045},
 "events": [{"t": 0, "type": "artifact_loaded", "artifact": "skills/my-skill/SKILL.md"},
            {"t": 2, "type": "artifact_reached", "artifact": "skills/my-skill/SKILL.md", "evidence": "skill invoked"},
            {"t": 3, "type": "tool_call", "name": "Bash", "summary": "pytest -q"}]}
```

(Shown on several lines for reading; each record must be on one line.) Required fields: `run_id`,
`task_id`, `split` (`proposal | admission | report | retention`), `arm` (`A`, `B`, optional `A2` for an
independent A/A replicate), `harness_hash`, `model`, `score` in [0, 1], `evaluator_hash`. Everything else
is optional and only lowers what can be concluded when absent. `events: null` means "not traced";
`events: []` means "traced, nothing happened". Optional `evaluator_hash_after` is the evaluator hash re-read
after the agent ran; if it differs from `evaluator_hash`, the run changed its own scorer and
`oracle_integrity` fails. Optional `model_versions` (exact model ids that served the run), `decoding`
(effort, thinking, temperature, turn limit) and `runtime` (e.g. `claude-code/2.1.318`) feed the
`model_record` check, and `usage.model_calls` / `usage.attempts` join the envelope. Records without them
are still audited; the report notes what was not recorded.

`harness-audit init my-experiment/` writes a commented `manifest.yaml` (changed artifacts and their trace
signatures, the task registry that shows the partition, `K`, `T`, `δ`, how the update was admitted, how
many times the report split has been used, thresholds) and a two-line `runs.example.jsonl`.

Exit codes: `0` no claim at the `--fail-on` level (default `fail`), `1` at least one, `2` input error.

### In CI

```yaml
- uses: xuan-tu-ai/harness-audit@main
  with:
    runs: eval/runs.jsonl
    manifest: eval/manifest.yaml
    fail-on: fail        # or: partial | unknown | never
```

The action appends `report.md` to the job summary and fails the step according to `fail-on`.

## Run mode: Claude Agent SDK

`harness-audit run` runs harness A and B on a task set with the
[Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview), records traces, scores each run
with an evaluator outside the harness, caches the results and audits them. The web app runs this same command.

```bash
pip install "harness-audit[claude] @ git+https://github.com/xuan-tu-ai/harness-audit"
export ANTHROPIC_API_KEY=...            # read by the SDK only; never written to logs, records or cache
harness-audit run examples/experiment.yaml --dry-run
harness-audit run examples/experiment.yaml --max-cost 2.00
```

- **A harness is a directory** (`harness.yaml`, `system_prompt.md`, `skills/<name>/SKILL.md`, …). Its hash
  covers every file. The diff between the A and B directories gives the changed artifacts; a change to
  `max_turns`, `effort` or `thinking` is recorded as a confound, not as the update.
- **Traces**: `artifact_loaded` from the session's `init` message (skills the CLI actually loaded) and for
  the system prompt; `artifact_reached` when the `Skill` tool invokes a changed skill or the agent reads its
  files; `tool_call` for every call, via a `PreToolUse` hook, with a short summary (Bash command or file
  path, never file contents). **Usage** comes from the SDK's `ResultMessage` (tokens, turns, and
  `total_cost_usd`, which the SDK documents as a client-side estimate).
- **Isolation**: each run gets a fresh working directory with the task workspace, `setting_sources=["project"]`
  (no user settings or personal skills), an explicit tool allow-list with `permission_mode="dontAsk"`, and
  an empty `CLAUDE_CONFIG_DIR`. Inherited `CLAUDE_*`/`ANTHROPIC_*` variables other than the API key are
  blanked for the CLI subprocess. A run stops before its first model call if the CLI reports any credential
  source other than `ANTHROPIC_API_KEY`.
- **Cost control**: a real run requires `--max-cost` and asks for confirmation (`--yes` to skip).
  `--dry-run` prints the plan and a cost estimate without calling the API. Before each job the runner
  reserves the per-run cap (`per_run_max_usd`, also passed to the SDK as `max_budget_usd`) and does not start
  a job that could cross `--max-cost`. Results are cached by (task content, harness hash, replicate, model,
  adapter); cached runs cost nothing, and a changed evaluator re-scores cached workspaces instead of
  re-running the agent.
- **Replicates and A/A**: `--seeds N` runs N independent replicates per task and arm (the API has no
  sampling seed). `--aa` adds an `A2` arm, a second independent run of harness A on the report split, to
  measure the noise band.

`examples/` holds a small experiment: 20 Python bug-fix tasks with hidden tests
([tasks/README.md](examples/tasks/README.md)), a baseline harness and the same harness plus one skill
(`python-bugfix`). The default model is `claude-haiku-5-5`. With 3 replicates and the A/A arm it plans 126
runs; the dry-run estimate is $0.58 typical and $6.34 worst case (heuristic, before any real run calibrates
it).

## Dogfood results

The run data of the four experiments below was lost with the machine they ran on; their write-ups remain.
From now on, published experiments keep their runs, manifest and audit in [`results/`](results/).

**Claude Haiku 5.5, 40 SkillsBench tasks (2026-12-01)**: 40 tasks drawn by a fixed shuffle, 3 runs per task
and arm, $3.58. Pass rate A 46/120 (38%), B 57/120 (48%); paired difference +0.098, 95% CI [−0.003, +0.203],
p = 0.094. The gain is in the runs that used the Skills (+0.153) and not in those that did not (+0.008).
Verdicts: Activation PASS; Selection, Attribution, Improvement PARTIAL. Details:
[docs/results/skillsbench-haiku40-2026-12-01.md](docs/results/skillsbench-haiku40-2026-12-01.md).

**Claude Haiku 5.5, same ten SkillsBench tasks (2026-12-01)**: pass rate A 11/30, B 16/30 (+0.167, CI
[−0.167, +0.433], not resolved), $0.58. Skills helped on 6 tasks and hurt on 2 (`pptx-reference-formatting`
3/3 → 0/3). Details: [docs/results/skillsbench-haiku-2026-12-01.md](docs/results/skillsbench-haiku-2026-12-01.md).

**Claude Opus 5.5, ten SkillsBench tasks (2026-12-01)**: Claude Code with and without each task's curated
Skills, in the task's own Docker container with network only to the model endpoint and PyPI, 3 runs per
task and arm, $11.17. Pass rate A 16/30, B 17/30 (paired difference +0.033, CI [−0.20, +0.30]); one task,
`mario-coin-counting`, went 0/3 → 3/3 with Skills, the rest were tied or within noise. Verdicts: Selection
PARTIAL, Activation PASS (Skills loaded 30/30, used 21/30), Attribution PARTIAL, Improvement PARTIAL.
Details: [docs/results/skillsbench-opus-2026-12-01.md](docs/results/skillsbench-opus-2026-12-01.md).

**Claude Opus 5.5, polyglot tasks (2026-12-01)**: Claude Code with and without a `spec-to-tests` skill, 12
Exercism exercises × 3 seeds × 2 arms, isolated runs, $5.18. Opus scored 1.00 in 70 of 72 runs (A 0.994,
B 0.987; paired difference −0.006, CI [−0.019, +0.000]), so these tasks cannot show a gain for Opus. Verdicts:
Selection PARTIAL, Activation PASS, Attribution PARTIAL (B used ×1.4 the output tokens), Improvement PARTIAL.
Details, adherence and a known rubric limit: [docs/results/polyglot-opus-2026-12-01.md](docs/results/polyglot-opus-2026-12-01.md).

Earlier, smaller runs: [Token Harbor smoke test](docs/results/tokenharbor-smoke-2026-11-08.md) (harness-audit's
own agent loop; every run solved its task). The Token Harbor run of the polyglot experiment with
`deepseek-v4.1-flash` and `claude-haiku-5.5` stopped when the gateway quota ran out and has no result.

The small bug-fix example in `examples/` (Haiku through the Claude Agent SDK) has not been run with the API.
Expected from its design (not a result): with 5 admission tasks the admission gate cannot pass for any gain
(`ε = 1.095 > 1`), and with 4 held-out-group report tasks the sign-flip test cannot reach p < 0.05.

### Through an OpenAI-compatible gateway

`adapter: openai_compat` runs a minimal tool-using agent loop against any `/chat/completions` endpoint, for
example Token Harbor; see `examples/experiment.tokenharbor.yaml`. The key is read from the variable named
in `adapter_options.api_key_env`. Models without a built-in price need `pricing` in the experiment file
before `--dry-run` can estimate.

## Write an adapter

An adapter runs one task under one harness and returns events and usage; the runner does the rest. See
[docs/adapters.md](docs/adapters.md). You can also skip adapters entirely and export JSONL from your own
harness.

## Known limitations

- **Adherence is read from tool calls only.** The rubric is written by hand from the skill text, and trace
  items see tool names, commands, paths and outcomes, not the model's reasoning. Instructions about
  reasoning need `check: judge` items and an external judge; no judge ships yet, so they are reported as
  unjudged and do not decide *carried*. Lin et al. (cited by the report) score adherence with a rubric
  extracted from the skill text; harness-audit does not reproduce their extraction or scoring.
- **Oracle integrity is detected, not enforced.** The runner keeps hidden tests out of the workspace and
  re-hashes the evaluator after every run, but an agent with Bash can still reach host paths. Reads are
  caught only if a traced tool call names a protected path. Run untrusted agents in a container.
- **Model record limits.** Through the Claude Agent SDK, sampling parameters such as temperature are not
  settable, so they are recorded as the runtime default; HTTP-level retries are not exposed and are not
  counted. Model calls are counted from assistant messages, sub-agents included.
- **Search cost is declared, not measured**: harness-audit does not run the search that produced the
  update, so `search_cost` in the manifest is only as accurate as what you enter.
- **Small task sets have little power.** The admission gate needs more than `2·ln(K·T/δ)` tasks even for a
  perfect gain (6 tasks at `K = T = 1`, `δ = 0.05`), and an exact sign-flip test needs at least 6 tasks to reach p < 0.05. The report says when a check
  could not have passed at the given size.
- **Statistics assume independent tasks** and per-task losses in [0, 1], as the paper's gate does.
  Bootstrap intervals with very few tasks are too narrow; the permutation test is the guard.
- **Cost figures are SDK estimates**, not billing data. Cache prices for Claude Haiku 5.5 in the estimator
  use the usual multipliers (read 0.1×, write 1.25× of input) and are an assumption.
- **The agent runs Bash on your machine**, in a temporary directory with an allow-list of tools. Use a
  container for untrusted tasks.
- **Selection inputs that cannot be read from the data** (how the update was admitted, how often the
  report split was used, whether the configuration was chosen on it) come from the manifest and are only as
  accurate as what you declare.
- Retention is checked for the B-vs-A pair at this point in time, not across later updates. The report's
  longitudinal controls (task-order permutations, a frozen reference kept alongside the loop, re-measuring a
  credited gain several rounds later) are out of scope.
- The rubric's `C/O` boundary is a judgement; harness-audit fixes one reading of it in code. Thresholds are
  configurable in the manifest.
- The reasons the checks give (written by the audit, not the web app) are in English only, also when the app
  is set to Vietnamese.

## Development

```bash
uv sync --all-extras
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

The web app's source is in `ui/` (React, TypeScript, Vite). Its build is committed in
`src/harness_audit/ui/static/`, so installing harness-audit needs no Node. After changing `ui/`, rebuild and
commit the result; CI fails if the committed build does not match the source:

```bash
npm --prefix ui ci && npm --prefix ui run build
```

To work on it with hot reload, start the app on its default port in one terminal and the Vite dev server
in another. Open the address the app prints once (it sets the session cookie), then open
`http://127.0.0.1:5173`, which forwards `/api` to port 37800:

```bash
uv run harness-audit ui --port 37800
```

```bash
npm --prefix ui run dev
```

## Attribution and citation

The evaluation criteria, and the short quotations of them in this repository, are from Harness-RSI by
Chuyang Wei, Haoxiang Guan, Minghang Zhu, Kexin Zhou, Jiyan He, Xiren Zhou, Huanhuan Chen and Yifei Shen,
licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). harness-audit's thresholds, check
definitions and verdict mapping are its own and are not endorsed by the original authors (see
[NOTICE](NOTICE)).

```bibtex
@misc{wei2026selfevolvingagentharness,
  title         = {{Self-Evolving Agent Harness}},
  author        = {Wei, Chuyang and Guan, Haoxiang and Zhu, Minghang and
                   Zhou, Kexin and He, Jiyan and Zhou, Xiren and
                   Chen, Huanhuan and Shen, Yifei},
  year          = {2026},
  eprint        = {2610.18813},
  archivePrefix = {arXiv},
  primaryClass  = {cs.AI},
  url           = {https://arxiv.org/pdf/2610.18813}
}

@misc{wei2026harnessselfevolution,
  title  = {{Harness Self-Evolution: Theory, Algorithms, Evaluation, Applications, and Impact}},
  author = {Wei, Chuyang and Guan, Haoxiang and Zhu, Minghang and
            Zhou, Kexin and He, Jiyan and Zhou, Xiren and
            Chen, Huanhuan and Shen, Yifei},
  year   = {2026},
  note   = {Companion technical report to arXiv:2610.18813},
  url    = {https://openreview.net/pdf?id=m5jsFGXUM2}
}
```

To cite harness-audit itself, see [CITATION.cff](CITATION.cff).

## License

Apache-2.0. Copyright 2026 Nguyễn Xuân Tự.
