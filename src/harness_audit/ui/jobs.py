"""Background work the UI starts: experiment runs (as ``harness-audit run`` subprocesses), task downloads
and demo data.

A run is an ordinary ``harness-audit run`` process with its own process group, writing ``run.log`` in the
experiment directory; the UI reads progress from that log and stops a run by signalling the group and
removing the run's containers (labelled ``harness-audit.experiment=<id>``).
"""

from __future__ import annotations

import contextlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import yaml

from ..io import write_manifest, write_runs
from .presets import SKILLSBENCH_REPO, TaskSet
from .store import Experiment, Store

# ---- experiment files ------------------------------------------------------------------------


def can_isolate() -> bool:
    """Isolation (mount/PID/network namespaces) needs Linux and permission to create namespaces."""
    if platform.system() != "Linux" or not shutil.which("unshare"):
        return False
    probe = subprocess.run(["unshare", "--mount", "--pid", "--net", "--fork", "true"], capture_output=True, check=False)
    return probe.returncode == 0


def experiment_yaml(exp_id: str, ts: TaskSet, form: dict[str, Any]) -> dict[str, Any]:
    """The experiment file for a task set and the wizard's choices (paths absolute)."""
    d = ts.defaults
    opts: dict[str, Any] = {"api_key_env": form.get("api_key_env") or "ANTHROPIC_API_KEY"}
    if form.get("base_url"):
        opts["base_url"] = form["base_url"]
    if d.get("isolate") and can_isolate():
        opts["isolate"] = True
    cfg: dict[str, Any] = {
        "experiment": exp_id,
        "baseline": "harness_a (the harness before the change)",
        "model": form["model"],
        "adapter": "claude_agent_sdk",
        "adapter_options": opts,
        "tasks_dir": ts.tasks_dir,
        "harness_a": ts.harness_a,
        "harness_b": ts.harness_b,
        "seeds": int(form.get("seeds") or d.get("seeds", 1)),
        "aa": False,
        "splits": ts.splits,
        "per_run_max_usd": float(form.get("per_run_max_usd") or d.get("per_run_max_usd", 0.5)),
        "timeout_s": float(d.get("timeout_s", 900)),
    }
    if form.get("task_ids"):
        cfg["task_ids"] = list(form["task_ids"])
    if d.get("container_prune_images"):
        cfg["container_prune_images"] = True
    if form.get("prices"):
        p = form["prices"]
        cfg["pricing"] = {form["model"]: {"input": float(p["input"]), "output": float(p["output"])}}
    return cfg


def write_experiment(e: Experiment, cfg: dict[str, Any]) -> Path:
    p = e.path / "experiment.yaml"
    p.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return p


def estimate(e: Experiment, cache: Path) -> dict[str, Any]:
    from ..runner import Runner, load_experiment

    exp = load_experiment(e.path / "experiment.yaml")
    r = Runner(exp, cache_dir=cache)
    plan = r.plan()
    est = r.estimate(plan)
    return {
        "n_tasks": len(exp.tasks),
        "n_jobs": est.n_jobs,
        "cached": est.cached,
        "to_run": est.to_run,
        "typical_usd": round(est.typical_usd, 4),
        "worst_usd": round(est.worst_usd, 4),
        "per_run_cap_usd": exp.config.per_run_max_usd,
        "calibrated": est.calibrated,
        "task_ids": [t.id for t in exp.tasks],
    }


# ---- runs ------------------------------------------------------------------------------------


def _read_state(e: Experiment) -> dict[str, Any]:
    try:
        return json.loads((e.path / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_state(e: Experiment, state: dict[str, Any]) -> None:
    (e.path / "run.json").write_text(json.dumps(state, indent=2), encoding="utf-8")


WINDOWS = os.name == "nt"


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    if WINDOWS:  # os.kill(pid, 0) would send CTRL_C_EVENT on Windows
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # a finished child that was not reaped is a zombie: not running
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            return f.read().split(")")[-1].split()[0] != "Z"
    except OSError:
        return True


def _kill_tree(pid: int, force: bool) -> None:
    """Stop the run and everything it started (its process group on POSIX, its process tree on Windows)."""
    with contextlib.suppress(OSError):
        if WINDOWS:
            subprocess.run(["taskkill", "/T", *(["/F"] if force else []), "/PID", str(pid)], capture_output=True, check=False)
        else:
            os.killpg(pid, signal.SIGKILL if force else signal.SIGTERM)


_children: dict[str, subprocess.Popen[bytes]] = {}


def start_run(e: Experiment, cache: Path, max_cost: float, concurrency: int) -> dict[str, Any]:
    state = _read_state(e)
    if state.get("status") == "running" and _alive(state.get("pid")):
        raise RuntimeError("this experiment is already running")
    cmd = [
        sys.executable, "-m", "harness_audit", "run", str(e.path / "experiment.yaml"),
        "--max-cost", f"{max_cost}", "-j", str(concurrency), "-o", str(e.path / "out"),
        "--cache", str(cache), "--yes", "--fail-on", "never",
    ]  # fmt: skip
    env = {**os.environ, "HARNESS_AUDIT_EXPERIMENT_ID": e.id, "PYTHONUNBUFFERED": "1"}
    log = open(e.log_path, "wb")  # noqa: SIM115 - handed to the child process
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}  # type: ignore[attr-defined]
    proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=e.path, env=env, **group)
    log.close()
    _children[e.id] = proc
    state = {
        "status": "running",
        "pid": proc.pid,
        "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "max_cost": max_cost,
        "concurrency": concurrency,
    }
    _write_state(e, state)
    return state


def stop_run(e: Experiment) -> dict[str, Any]:
    state = _read_state(e)
    pid = state.get("pid")
    if pid and _alive(pid):
        _kill_tree(pid, force=False)
        for _ in range(20):
            if not _alive(pid):
                break
            time.sleep(0.25)
        if _alive(pid):
            _kill_tree(pid, force=True)
    if shutil.which("docker"):
        ids = subprocess.run(
            ["docker", "ps", "-aq", "--filter", f"label=harness-audit.experiment={e.id}"],
            capture_output=True, text=True, check=False,
        ).stdout.split()  # fmt: skip
        if ids:
            subprocess.run(["docker", "rm", "-f", *ids], capture_output=True, check=False)
    state.update(status="stopped", ended=time.strftime("%Y-%m-%dT%H:%M:%S"))
    _write_state(e, state)
    return state


PROGRESS = re.compile(r"^\[(\d+)/(\d+)\] (\S+): score ([\d.]+) status (\S+) cost \$([\d.]+) total \$([\d.]+)")


def progress(e: Experiment) -> dict[str, Any]:
    """Status and progress of the experiment's run, read from ``run.json`` and ``run.log``."""
    state = _read_state(e)
    if not state:
        return {"status": "finished" if e.runs_path else "draft"}
    text = e.log_path.read_text(encoding="utf-8", errors="replace") if e.log_path.exists() else ""
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("[claude-code")]
    done: list[dict[str, Any]] = []
    to_run = cached = None
    spent = 0.0
    for ln in lines:
        m = PROGRESS.match(ln)
        if m:
            done.append({"run_id": m.group(3), "score": float(m.group(4)), "status": m.group(5), "cost_usd": float(m.group(6))})
            spent = float(m.group(7))
        t = re.search(r"total (\d+) jobs: (\d+) cached, (\d+) to run", ln)
        if t:
            cached, to_run = int(t.group(2)), int(t.group(3))
    status = state.get("status", "running")
    child = _children.get(e.id)
    if child is not None and child.poll() is not None:
        _children.pop(e.id, None)
    if status == "running" and not _alive(state.get("pid")):
        status = "finished" if any(ln.startswith("report:") for ln in lines) else "failed"
        state.update(status=status, ended=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _write_state(e, state)
    errors = [ln for ln in lines if ln.startswith("error:") or "Traceback" in ln]
    notes = [ln for ln in lines if ln.startswith(("budget:", "building image")) or "not recorded" in ln]
    return {
        **state,
        "status": status,
        "to_run": to_run,
        "cached": cached,
        "done": len(done),
        "spent_usd": round(spent, 4),
        "recent": done[-12:],
        "errors": errors[-5:],
        "notes": notes[-5:],
        "log_tail": lines[-30:],
    }


# ---- task downloads --------------------------------------------------------------------------

_downloads: dict[str, dict[str, Any]] = {}


def download_status(set_id: str) -> dict[str, Any]:
    return _downloads.get(set_id, {"status": "idle"})


def start_download(home: Path, ts: TaskSet) -> dict[str, Any]:
    if ts.fetch is None:
        raise ValueError(f"{ts.id} needs no download")
    if _downloads.get(ts.id, {}).get("status") == "running":
        return _downloads[ts.id]
    state: dict[str, Any] = {"status": "running", "step": "clone", "started": time.time()}
    _downloads[ts.id] = state

    def work() -> None:
        from ..importers import import_skillsbench_list

        try:
            selection = yaml.safe_load(Path(ts.fetch["selection"]).read_text(encoding="utf-8"))  # type: ignore[index]
            clone = home / "sources" / "skillsbench"
            if not (clone / ".git").exists():
                clone.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    ["git", "clone", "--filter=blob:none", "--no-checkout", SKILLSBENCH_REPO, str(clone)],
                    check=True, capture_output=True, timeout=1800,
                )  # fmt: skip
            state["step"] = "checkout"
            subprocess.run(
                ["git", "-C", str(clone), "checkout", "-q", str(selection["commit"])],
                check=True, capture_output=True, timeout=1800,
            )  # fmt: skip
            state["step"] = "import"
            target = home / "tasks" / ts.id
            names = import_skillsbench_list(clone, target, selection)
            (target / ".imported").write_text(json.dumps({"commit": selection["commit"], "tasks": names}), encoding="utf-8")
            state.update(status="done", step="done", n_tasks=len(names))
        except Exception as ex:  # noqa: BLE001 - reported to the UI
            msg = (
                ex.stderr.decode(errors="replace")[-300:]
                if isinstance(ex, subprocess.CalledProcessError) and ex.stderr
                else str(ex)
            )
            state.update(status="error", error=f"{type(ex).__name__}: {msg}")

    threading.Thread(target=work, daemon=True).start()
    return state


# ---- demo data -------------------------------------------------------------------------------

DEMOS = [
    (
        "clean",
        "Demo: a skill that helps",
        "Synthetic data. B adds a skill that is used and raises scores: every claim should pass.",
    ),
    (
        "double_tokens",
        "Demo: a gain bought with compute",
        "Synthetic data. B scores higher but uses about twice the tokens and turns: Attribution flags it.",
    ),
    (
        "never_activated",
        "Demo: a skill that is never used",
        "Synthetic data. B loads the skill but never uses it, yet scores higher: Activation flags it.",
    ),
]


def create_demos(store: Store) -> list[str]:
    from ..synth import generate

    made = []
    existing = {e.meta.get("demo") for e in store.all() if e.kind == "demo"}
    for scenario, title, desc in DEMOS:
        if scenario in existing:
            continue
        records, man = generate(scenario)
        e = store.create(title, kind="demo", extra={"demo": scenario, "description": desc, "task_set": "synthetic"})
        write_runs(e.path / "runs.jsonl", records)
        write_manifest(e.path / "manifest.yaml", man)
        made.append(e.id)
    return made
