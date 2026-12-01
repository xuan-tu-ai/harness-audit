"""Check container tasks without a model: the oracle solution must score 1 and the untouched start 0.

For each task: build the image, start a container on the gated network, run the verifier on the
untouched start state (expected score 0), then in a fresh container copy ``oracle/`` in, run
``solve.sh`` with the gate as its proxy, and run the verifier (expected score 1).

    python scripts/check_container_tasks.py examples/skillsbench/tasks [--only name ...]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from harness_audit.containers import DEFAULT_ALLOW_HOSTS, NetworkGate, TaskContainer, build_image, host_ca_bundle, host_proxy
from harness_audit.tasks import load_tasks


def check_one(t, gate, open_gate, ca, skip_empty):  # type: ignore[no-untyped-def]
    t0 = time.time()
    build_image(t, ca_bundle=ca, proxy=host_proxy())
    spec = t.spec.container
    empty = None
    if not skip_empty:
        c = TaskContainer.start(t, gate, ca_bundle=ca)
        try:
            empty = c.verify(t.evaluator_dir, spec.verifier_timeout_s, open_gate.proxy_url)
        finally:
            c.remove()
    c = TaskContainer.start(t, gate, ca_bundle=ca)
    try:
        for where in ("/solution", "/oracle"):  # reference solutions refer to either path
            c.copy_in(t.root / "oracle", where)
        if t.skill_names:  # some reference solutions call the task's skill scripts from <workdir>/skills
            c.copy_in(t.skills_dir, f"{c.workdir.rstrip('/')}/skills")
        env = {k: gate.proxy_url for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy")}
        run = c.exec("bash", "/oracle/solve.sh", timeout=spec.agent_timeout_s, env=env)
        oracle = c.verify(t.evaluator_dir, spec.verifier_timeout_s, open_gate.proxy_url)
    finally:
        c.remove()
    ok = oracle.score == 1.0 and (empty is None or empty.score == 0.0)
    line = (
        f"{t.id:42s} oracle {oracle.score} ({oracle.passed}/{oracle.total}) start {empty.score if empty else '-'}"
        f" solve rc {run.returncode} {time.time() - t0:.0f}s {oracle.error or ''}"
        + ("" if ok else f" {(run.stdout + run.stderr)[-300:]!r}")
    )
    return ok, line


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tasks_dir", type=Path)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--skip-empty", action="store_true", help="do not score the untouched start state")
    a = ap.parse_args()
    tasks = [t for t in load_tasks(a.tasks_dir) if t.in_container and (not a.only or t.id.split("/")[-1] in a.only)]
    gate = NetworkGate(DEFAULT_ALLOW_HOSTS, host_proxy() or "-")
    gate.start()
    open_gate = NetworkGate(["*"], host_proxy() or "-")
    open_gate.start()
    ca = host_ca_bundle()
    bad = 0
    try:
        for t in tasks:
            try:
                ok, line = check_one(t, gate, open_gate, ca, a.skip_empty)
            except Exception as e:  # noqa: BLE001 - report and go on to the next task
                ok, line = False, f"{t.id}: {type(e).__name__}: {str(e)[-300:]}"
            bad += not ok
            print(("OK  " if ok else "BAD ") + line, flush=True)
    finally:
        gate.stop()
        open_gate.stop()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
