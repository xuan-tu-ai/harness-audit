"""Run mode: plan task × arm × replicate, run with an adapter, score, cache, budget-guard.

Cost control: a real run needs ``--max-cost``. Before a job starts, its worst-case
estimate is reserved; a job whose reservation would push the total past the cap is
not started. Each job also gets the SDK's per-query ``max_budget_usd``. Cached jobs
cost nothing. When a run reports no cost, its reservation is counted as spent.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .adapters import Adapter, AdapterResult, FatalAdapterError, RunRequest, load_adapter
from .cost import estimate_run_usd, register_prices
from .evaluator import evaluator_hash, score_workspace
from .harness import Harness, diff_harnesses, load_harness
from .hashing import sha256_bytes
from .io import InputError
from .schema import Arms, Manifest, Oracle, RunRecord, SearchCost, SelectionConfig, TaskEntry, Thresholds
from .tasks import Task, load_tasks

A2_SEED_OFFSET = 1000


class ExperimentConfig(BaseModel):
    """Contents of ``experiment.yaml`` (paths are relative to the file)."""

    model_config = ConfigDict(extra="forbid")

    experiment: str = "experiment"
    baseline: str | None = None
    round: int | None = None
    model: str = "claude-haiku-5-5"
    adapter: str = "claude_agent_sdk"
    tasks_dir: str = "tasks"
    harness_a: str = "harness_a"
    harness_b: str = "harness_b"
    seeds: int = Field(3, ge=1)
    aa: bool = True
    splits: list[str] = Field(default_factory=lambda: ["admission", "report", "retention"])
    task_ids: list[str] | None = Field(
        None, description="run only these task ids (a quick trial; too few tasks for a conclusion)"
    )
    per_run_max_usd: float = Field(0.25, gt=0)
    timeout_s: float = Field(600, gt=0)
    eval_timeout_s: float = Field(60, gt=0)
    proposal_groups: list[str] | None = None
    selection: SelectionConfig = Field(default_factory=SelectionConfig)
    search_cost: SearchCost | None = None
    adapter_options: dict[str, Any] = Field(
        default_factory=dict, description="keyword arguments for the adapter (e.g. base_url, api_key_env); never a key"
    )

    @field_validator("adapter_options")
    @classmethod
    def _no_secrets(cls, v: dict[str, Any]) -> dict[str, Any]:
        bad = [k for k in v if re.search(r"(?i)(^|_)(key|token|secret|password)$", k)]
        if bad:
            raise ValueError(f"adapter_options must not hold credentials ({bad}); name an environment variable instead")
        return v

    container_allow_hosts: list[str] | None = Field(
        None,
        description="hosts a container task's agent may reach over HTTPS (default: api.anthropic.com and PyPI)",
    )
    container_prune_images: bool = Field(
        False, description="build each task image when its first run starts and delete it after its last run"
    )
    container_upstream_proxy: str = Field(
        "auto", description="HTTP proxy the container gates forward through: 'auto' (the host's HTTPS_PROXY), a URL, or '-'"
    )
    pricing: dict[str, dict[str, float]] = Field(
        default_factory=dict,
        description="USD per million tokens by model id: {input, output[, cache_read, cache_write]}, for models "
        "harness-audit has no price for",
    )
    thresholds: Thresholds = Field(default_factory=Thresholds)


@dataclass
class Experiment:
    path: Path
    config: ExperimentConfig
    tasks: list[Task]
    all_tasks: list[Task]
    harness_a: Harness
    harness_b: Harness


def load_experiment(path: str | Path, seeds: int | None = None, aa: bool | None = None) -> Experiment:
    p = Path(path)
    try:
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        cfg = ExperimentConfig.model_validate(raw)
    except FileNotFoundError as e:
        raise InputError(f"{p}: file not found") from e
    except (yaml.YAMLError, ValidationError) as e:
        raise InputError(f"{p}: {e}") from e
    register_prices(cfg.pricing)
    if seeds is not None:
        cfg.seeds = seeds
    if aa is not None:
        cfg.aa = aa
    base = p.parent
    all_tasks = load_tasks(base / cfg.tasks_dir)
    tasks = [t for t in all_tasks if t.spec.split in cfg.splits]
    if cfg.task_ids is not None:
        unknown = sorted(set(cfg.task_ids) - {t.id for t in all_tasks})
        if unknown:
            raise InputError(f"{p}: unknown task ids {unknown[:5]}")
        tasks = [t for t in tasks if t.id in set(cfg.task_ids)]
    if not tasks:
        raise InputError(f"{p}: no tasks in splits {cfg.splits}")
    return Experiment(p, cfg, tasks, all_tasks, load_harness(base / cfg.harness_a), load_harness(base / cfg.harness_b))


@dataclass(frozen=True)
class Job:
    task: Task
    arm: str
    harness: Harness
    seed: int

    @property
    def run_id(self) -> str:
        return f"{self.arm}-{self.task.id}-s{self.seed}"


@dataclass
class Estimate:
    n_jobs: int
    cached: int
    to_run: int
    typical_usd: float
    worst_usd: float
    per_run_typical: dict[str, float] = field(default_factory=dict)
    per_run_worst: dict[str, float] = field(default_factory=dict)
    calibrated: bool = False


class BudgetError(Exception):
    pass


class Runner:
    """Plans, executes (with cache and budget guard) and assembles records + manifest."""

    build_retry_delay_s = 30.0
    build_timeout_s = 1200.0  # one image build; a stalled package download is retried rather than waited out
    prefetch_images = 2  # with container_prune_images: how many next task images to build ahead

    def __init__(
        self,
        exp: Experiment,
        cache_dir: Path | None = None,
        concurrency: int = 2,
        adapter: Adapter | None = None,
        workdir_base: Path | None = None,
    ) -> None:
        self.exp = exp
        self.cache_dir = Path(cache_dir) if cache_dir else exp.path.parent / ".harness-audit-cache"
        self.concurrency = concurrency
        self._adapter = adapter
        self.workdir_base = workdir_base
        self.spent_usd = 0.0
        self.n_executed = 0
        self.n_cached = 0
        self.skipped: list[str] = []
        self._progress: Callable[[str], None] = lambda s: None
        self._gate: Any = None
        self._open_gate: Any = None
        self._ca: Path | None = None
        self._build_locks: dict[str, asyncio.Lock] = {}
        self._jobs_left: Counter[str] = Counter()
        self._task_order: list[Task] = []
        self._prefetched: dict[str, asyncio.Task[None]] = {}

    @property
    def adapter(self) -> Adapter:
        if self._adapter is None:
            self._adapter = load_adapter(self.exp.config.adapter, self.exp.config.adapter_options)
        return self._adapter

    @property
    def adapter_id(self) -> str:
        return self.adapter.id

    # ---- planning -------------------------------------------------------------------------
    def plan(self) -> list[Job]:
        c = self.exp.config
        jobs: list[Job] = []
        for t in self.exp.tasks:
            for s in range(c.seeds):
                jobs.append(Job(t, "A", self.exp.harness_a, s))
                jobs.append(Job(t, "B", self.exp.harness_b, s))
                if c.aa and t.spec.split == "report":
                    jobs.append(Job(t, "A2", self.exp.harness_a, s + A2_SEED_OFFSET))
        return jobs

    def cache_key(self, job: Job) -> str:
        blob = json.dumps([job.task.task_hash, job.harness.hash, job.seed, self.exp.config.model, self.adapter_id])
        return sha256_bytes(blob.encode()).split(":", 1)[1]

    def _entry(self, job: Job) -> Path:
        k = self.cache_key(job)
        return self.cache_dir / k[:2] / k

    def cached(self, job: Job) -> RunRecord | None:
        f = self._entry(job) / "record.json"
        if not f.exists():
            return None
        try:
            return RunRecord.model_validate_json(f.read_text(encoding="utf-8"))
        except ValidationError:
            return None

    def _extra_context(self, h: Harness) -> int:
        # System prompt (~3 chars/token) plus ~70 tokens per skill listing entry; a skill body
        # enters the context only when invoked and is covered by growth_per_call.
        return len(h.system_prompt or "") // 3 + 70 * len(h.skills)

    def estimate(self, jobs: list[Job]) -> Estimate:
        c = self.exp.config
        todo = [j for j in jobs if self.cached(j) is None]
        observed = [r.usage.cost_usd for j in jobs if (r := self.cached(j)) and r.usage and r.usage.cost_usd]
        per_t: dict[str, float] = {}
        per_w: dict[str, float] = {}
        for arm, h in (("A", self.exp.harness_a), ("B", self.exp.harness_b)):
            try:
                t, w = estimate_run_usd(c.model, h.config.max_turns, self._extra_context(h))
            except KeyError:
                raise InputError(
                    f"no price for model {c.model!r}: add `pricing: {{{c.model}: {{input: <USD/MTok>, output: <USD/MTok>}}}}` "
                    "to the experiment file, using the provider's published prices"
                ) from None
            per_t[arm], per_w[arm] = min(t, c.per_run_max_usd), min(w, c.per_run_max_usd)
        per_t["A2"], per_w["A2"] = per_t["A"], per_w["A"]
        calibrated = len(observed) >= 5
        if calibrated:
            mean = sum(observed) / len(observed)
            per_t = {k: mean for k in per_t}
        typical = sum(per_t[j.arm] for j in todo)
        worst = sum(per_w[j.arm] for j in todo)
        return Estimate(len(jobs), len(jobs) - len(todo), len(todo), typical, worst, per_t, per_w, calibrated)

    def describe(self, jobs: list[Job]) -> str:
        c = self.exp.config
        est = self.estimate(jobs)
        by = Counter((j.task.spec.split, j.arm) for j in jobs)
        lines = [
            f"experiment: {c.experiment}  model: {c.model}  adapter: {c.adapter}",
            f"harness A {self.exp.harness_a.hash[:19]}  B {self.exp.harness_b.hash[:19]}",
            f"tasks: {len(self.exp.tasks)} in splits {c.splits}; replicates: {c.seeds}; A/A arm: {'yes' if c.aa else 'no'}",
            "jobs: " + ", ".join(f"{s}/{a}={n}" for (s, a), n in sorted(by.items())),
            f"total {est.n_jobs} jobs: {est.cached} cached, {est.to_run} to run",
            f"estimated cost of jobs to run: typical ${est.typical_usd:.2f}, worst case ${est.worst_usd:.2f} "
            f"(per run typical ${est.per_run_typical['B']:.4f}, worst ${est.per_run_worst['B']:.4f}"
            f"{', calibrated on cached runs' if est.calibrated else ', heuristic'})",
        ]
        return "\n".join(lines)

    # ---- execution ------------------------------------------------------------------------
    def execute(self, jobs: list[Job], max_cost: float, progress: Callable[[str], None] | None = None) -> list[RunRecord]:
        if max_cost <= 0:
            raise BudgetError("--max-cost must be positive")
        self._progress = progress or (lambda s: None)
        return asyncio.run(self._execute(jobs, max_cost, self._progress))

    async def _execute(self, jobs: list[Job], max_cost: float, progress: Callable[[str], None]) -> list[RunRecord]:
        records: dict[str, RunRecord] = {}
        todo: list[Job] = []
        for j in jobs:
            r = self.cached(j)
            if r is None:
                todo.append(j)
                continue
            r = self._rescore_if_needed(j, r)
            records[j.run_id] = r
            self.n_cached += 1
        if todo:
            preflight = getattr(self.adapter, "preflight", None)
            if preflight is not None:
                preflight()
        container_tasks = sorted({j.task.id: j.task for j in todo if j.task.in_container}.values(), key=lambda t: t.id)
        self._jobs_left = Counter(j.task.id for j in todo if j.task.in_container)
        self._task_order = list({j.task.id: j.task for j in todo if j.task.in_container}.values())
        if container_tasks:
            await self._prepare_containers(container_tasks, progress)
        try:
            return await self._execute_jobs(jobs, todo, records, max_cost, progress)
        finally:
            for g in (self._gate, self._open_gate):
                if g is not None:
                    g.stop()
            self._gate = self._open_gate = None

    async def _prepare_containers(self, tasks: list[Task], progress: Callable[[str], None]) -> None:
        from .containers import DEFAULT_ALLOW_HOSTS, NetworkGate, build_image, docker_problem, host_ca_bundle, host_proxy

        problem = docker_problem()
        if problem:
            raise FatalAdapterError(f"container tasks need a running Docker daemon: {problem}")
        c = self.exp.config
        allow = c.container_allow_hosts if c.container_allow_hosts is not None else list(DEFAULT_ALLOW_HOSTS)
        upstream = (host_proxy() or "-") if c.container_upstream_proxy == "auto" else c.container_upstream_proxy
        self._gate = NetworkGate(allow, upstream)
        self._gate.start()
        self._open_gate = NetworkGate(["*"], upstream)  # for verifiers only, after the agent has stopped
        self._open_gate.start()
        progress(f"container network gate at {self._gate.proxy_url}; allowed hosts: {', '.join(allow)}")
        self._ca = host_ca_bundle()
        if self._ca is not None:
            progress(f"task images trust the host CA bundle {self._ca}")
        if c.container_prune_images:
            progress("task images are built on first use and deleted after each task's last run")
            return
        for t in tasks:
            progress(f"building image for {t.id}")
            await asyncio.to_thread(build_image, t, 3600, self._ca, host_proxy())

    async def _execute_jobs(
        self,
        jobs: list[Job],
        todo: list[Job],
        records: dict[str, RunRecord],
        max_cost: float,
        progress: Callable[[str], None],
    ) -> list[RunRecord]:
        reserved = 0.0
        lock = asyncio.Lock()
        sem = asyncio.Semaphore(self.concurrency)
        stop = False

        async def one(j: Job) -> None:
            nonlocal reserved, stop
            async with sem:
                async with lock:
                    if stop:
                        self.skipped.append(j.run_id)
                        return
                    cap = self.exp.config.per_run_max_usd
                    remaining = max_cost - self.spent_usd - reserved
                    if cap > remaining:
                        stop = True
                        self.skipped.append(j.run_id)
                        progress(f"budget: stopping before {j.run_id} (remaining ${remaining:.4f} < per-run cap ${cap:.4f})")
                        return
                    reserved += cap
                try:
                    rec = await self._run_job(j, cap)
                finally:
                    async with lock:
                        reserved -= cap
                if rec is None:  # the model endpoint or the task image failed: not a result, not cached
                    async with lock:
                        if j.run_id not in self.skipped:
                            self.skipped.append(j.run_id)
                    progress(f"{j.run_id}: not recorded (model endpoint or image build failed; rerun to retry)")
                    return
                cost = rec.usage.cost_usd if rec.usage and rec.usage.cost_usd is not None else cap
                async with lock:
                    self.spent_usd += cost
                    self.n_executed += 1
                    records[j.run_id] = rec
                progress(
                    f"[{self.n_executed}/{len(todo)}] {j.run_id}: score {rec.score:.2f} status {rec.status} "
                    f"cost ${cost:.4f} total ${self.spent_usd:.4f}"
                )

        await asyncio.gather(*(one(j) for j in todo))
        if self.skipped:
            progress(
                f"{len(self.skipped)} job(s) not run (budget or endpoint errors); audit uses the {len(records)} completed runs"
            )
        return [records[j.run_id] for j in jobs if j.run_id in records]

    def _workdir(self) -> Path:
        base = self.workdir_base
        if base is not None:
            base.mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix="harness-audit-run-", dir=base))

    async def _run_job(self, j: Job, budget: float) -> RunRecord | None:
        if j.task.in_container:
            return await self._run_container_job(j, budget)
        c = self.exp.config
        work = self._workdir()
        eh_before = evaluator_hash(j.task)
        try:
            shutil.copytree(j.task.workspace, work, dirs_exist_ok=True)
            req = RunRequest(j.task, j.harness, work, j.seed, c.model, budget, c.timeout_s)
            try:
                res = await self.adapter.run(req)
            except FatalAdapterError:
                raise
            except Exception as e:  # noqa: BLE001 - one broken run must not lose the others
                res = AdapterResult(status="error", error=f"{type(e).__name__}: {str(e)[:300]}")
            if res.status == "api_error":
                return None
            eh_after = evaluator_hash(j.task)  # before scoring: did the agent's run touch the scorer?
            for p in self.adapter.installed_paths():
                shutil.rmtree(work / p, ignore_errors=True)
            entry = self._entry(j)
            final = entry / "workspace"
            if final.exists():
                shutil.rmtree(final)
            shutil.copytree(work, final, ignore=shutil.ignore_patterns("__pycache__"))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        sc = await asyncio.to_thread(score_workspace, j.task, final, c.eval_timeout_s)
        return self._record(j, res, sc, eh_before, eh_after, entry)

    def _record(self, j: Job, res: AdapterResult, sc: Any, eh_before: str, eh_after: str, entry: Path) -> RunRecord:
        c = self.exp.config
        rec = RunRecord(
            run_id=j.run_id,
            task_id=j.task.id,
            task_group=j.task.spec.group,
            task_hash=j.task.task_hash,
            split=j.task.spec.split,
            arm=j.arm,
            harness_hash=j.harness.hash,
            seed=j.seed,
            model=res.model or c.model,
            score=sc.score,
            evaluator_hash=eh_before,
            evaluator_hash_after=eh_after,
            status=res.status if not sc.error else f"{res.status};eval_error",
            usage=res.usage.model_copy(update={"attempts": res.usage.attempts or 1}),
            events=res.events,
            model_versions=res.model_versions,
            decoding=res.decoding,
            runtime=res.runtime,
        )
        # What the scorer said, kept with the record so a reader can see why a run failed.
        rec.eval = {"passed": sc.passed, "total": sc.total, "failures": sc.failures[:10], "error": sc.error}  # type: ignore[attr-defined]
        if res.error:
            rec.error = res.error[:500]  # type: ignore[attr-defined]
        (entry / "record.json").write_text(rec.model_dump_json(), encoding="utf-8")
        (entry / "detail.json").write_text(
            json.dumps(
                {
                    "error": res.error,
                    "eval": {"passed": sc.passed, "total": sc.total, "failures": sc.failures, "error": sc.error},
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return rec

    async def _run_container_job(self, j: Job, budget: float) -> RunRecord | None:
        """Run one job in the task's own container; the task's verifier scores it there afterwards."""
        from .containers import build_image, host_proxy

        c = self.exp.config

        from .containers import ContainerError

        async def ensure_built(task: Task) -> None:
            async with self._build_locks.setdefault(task.id, asyncio.Lock()):
                for attempt in range(3):  # package mirrors fail now and then; the task is not at fault
                    try:
                        await asyncio.to_thread(build_image, task, self.build_timeout_s, self._ca, host_proxy())
                        return
                    except (ContainerError, subprocess.TimeoutExpired):
                        if attempt == 2:
                            raise
                        await asyncio.sleep(self.build_retry_delay_s * (attempt + 1))

        try:
            try:
                await ensure_built(j.task)
            except (ContainerError, subprocess.TimeoutExpired) as e:
                self.skipped.append(j.run_id)
                self._progress(f"{j.run_id}: image build failed, run not recorded: {str(e)[-200:]}")
                return None
            if c.container_prune_images:
                # Build the next tasks' images while this one runs (builds take longer than fast runs).
                ids = [t.id for t in self._task_order]
                k = ids.index(j.task.id) if j.task.id in ids else -1
                for nxt in self._task_order[k + 1 : k + 1 + self.prefetch_images] if k >= 0 else []:
                    if nxt.id not in self._prefetched:
                        self._prefetched[nxt.id] = asyncio.create_task(ensure_built(nxt))
            return await self._run_in_container(j, budget)
        finally:
            self._jobs_left[j.task.id] -= 1
            if c.container_prune_images and self._jobs_left[j.task.id] <= 0:
                from .containers import remove_image

                # Only this task's image; build cache is pruned too, so wait for a prefetch in flight.
                for pending in [t for t in self._prefetched.values() if not t.done()]:
                    with contextlib.suppress(Exception):  # a failed prefetch is retried by the task's own job
                        await asyncio.shield(pending)
                await asyncio.to_thread(remove_image, j.task, self._ca)

    async def _run_in_container(self, j: Job, budget: float) -> RunRecord | None:
        from .containers import TaskContainer

        c = self.exp.config
        spec = j.task.spec.container
        assert spec is not None
        work = self._workdir()  # host-side scratch directory for the adapter (the agent works inside the container)
        eh_before = evaluator_hash(j.task)
        mounts = getattr(self.adapter, "container_mounts", lambda: {})()
        ctr = await asyncio.to_thread(TaskContainer.start, j.task, self._gate, mounts, self._ca)
        try:
            req = RunRequest(j.task, j.harness, work, j.seed, c.model, budget, spec.agent_timeout_s, container=ctr)
            try:
                res = await self.adapter.run(req)
            except FatalAdapterError:
                raise
            except Exception as e:  # noqa: BLE001 - one broken run must not lose the others
                res = AdapterResult(status="error", error=f"{type(e).__name__}: {str(e)[:300]}")
            if res.status == "api_error":
                return None
            eh_after = evaluator_hash(j.task)
            sc = await asyncio.to_thread(ctr.verify, j.task.evaluator_dir, spec.verifier_timeout_s, self._open_gate.proxy_url)
            entry = self._entry(j)
            await asyncio.to_thread(ctr.snapshot, entry / "workspace")
        finally:
            await asyncio.to_thread(ctr.remove)
            shutil.rmtree(work, ignore_errors=True)
        return self._record(j, res, sc, eh_before, eh_after, entry)

    def _rescore_if_needed(self, j: Job, r: RunRecord) -> RunRecord:
        eh = evaluator_hash(j.task)
        if r.evaluator_hash == eh or j.task.in_container:  # container runs cannot be re-scored from a copy
            return r
        final = self._entry(j) / "workspace"
        if not final.exists():
            return r
        sc = score_workspace(j.task, final, self.exp.config.eval_timeout_s)
        # A deliberate evaluator change between experiments is not tampering: carry the run's own
        # before/after verdict over to the new hash, keeping a mismatch if the run changed the scorer.
        before, after = r.evaluator_hash, r.evaluator_hash_after
        if after in (None, before):
            after = after and eh
        elif after == eh:  # the scorer now on disk is the one this run left behind
            after = before
        r = r.model_copy(update={"score": sc.score, "evaluator_hash": eh, "evaluator_hash_after": after})
        (self._entry(j) / "record.json").write_text(r.model_dump_json(), encoding="utf-8")
        return r

    # ---- manifest -------------------------------------------------------------------------
    def manifest(self) -> Manifest:
        c = self.exp.config
        arts, confounds = diff_harnesses(self.exp.harness_a, self.exp.harness_b)
        registry = [
            TaskEntry(task_id=t.id, split=t.spec.split, group=t.spec.group, task_hash=t.task_hash) for t in self.exp.all_tasks
        ]
        return Manifest(
            experiment=c.experiment,
            baseline=c.baseline or f"harness_a ({self.exp.harness_a.config.name})",
            round=c.round,
            arms=Arms(baseline="A", candidate="B", replicate="A2"),
            harness={"A": self.exp.harness_a.hash, "B": self.exp.harness_b.hash},
            changed_artifacts=arts,
            confounds=confounds,
            proposal_groups=c.proposal_groups,
            selection=c.selection,
            oracle=self.oracle(),
            search_cost=c.search_cost,
            thresholds=c.thresholds,
            tasks=registry,
        )

    def oracle(self) -> Oracle:
        """Hidden tests and references are copied in only after the agent finishes; flag any trace that names them."""
        names = sorted({f.name for t in self.exp.all_tasks for f in t.evaluator_dir.rglob("*") if f.is_file()})
        names = [n for n in names if not n.endswith(".pyc")]
        protected = [r"(^|[/\\\s])evaluator[/\\]"] + [r"(^|[/\\\s'\"])" + re.escape(n) + r"\b" for n in names]
        return Oracle(outside_workspace=True, protected=protected)
