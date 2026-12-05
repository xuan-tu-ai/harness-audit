"""Check container tasks without a model: the oracle solution must score 1 and the untouched start 0.

For each task: build the image, start a container on the gated network (the same network policy as an
agent run), run the verifier on the untouched start state (expected score 0), then in a fresh container
copy ``oracle/`` in (at ``/oracle`` and ``/solution``; some reference solutions also need the task's
skills at ``<workdir>/skills``), run ``solve.sh`` with the gate as its proxy, and run the verifier
(expected score 1).

    python scripts/check_container_tasks.py examples/skillsbench/tasks [--only name ...]
    python scripts/check_container_tasks.py DIR --order names.txt --want 40 -j 3 --remove-images --report r.yaml

With ``--order``, tasks are checked in that order and checking stops once ``--want`` tasks have passed
(tasks already started finish and are reported). ``--remove-images`` deletes each image after its check.
"""

from __future__ import annotations

import argparse
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from harness_audit.containers import (
    DEFAULT_ALLOW_HOSTS,
    NetworkGate,
    TaskContainer,
    build_image,
    host_ca_bundle,
    host_proxy,
    remove_image,
)
from harness_audit.tasks import Task, load_task, load_tasks


def check_one(t: Task, gate: NetworkGate, open_gate: NetworkGate, ca: Path | None, skip_empty: bool) -> tuple[bool, dict]:
    t0 = time.time()
    build_image(t, ca_bundle=ca, proxy=host_proxy())
    spec = t.spec.container
    assert spec is not None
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
    info = {
        "ok": ok,
        "oracle": oracle.score,
        "oracle_tests": f"{oracle.passed}/{oracle.total}",
        "start": None if empty is None else empty.score,
        "solve_rc": run.returncode,
        "seconds": round(time.time() - t0),
    }
    if oracle.error:
        info["error"] = oracle.error
    if not ok:
        info["tail"] = (run.stdout + run.stderr)[-300:]
    return ok, info


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tasks_dir", type=Path)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--order", type=Path, help="file with one task directory name per line")
    ap.add_argument("--want", type=int, help="stop once this many tasks have passed")
    ap.add_argument("-j", "--jobs", type=int, default=1)
    ap.add_argument("--remove-images", action="store_true")
    ap.add_argument("--report", type=Path)
    ap.add_argument("--skip-empty", action="store_true", help="do not score the untouched start state")
    ap.add_argument(
        "--resume",
        action="store_true",
        help="keep results in --report, except failures of the host (rate limits, CPUs, disk, image builds)",
    )
    a = ap.parse_args()
    if a.order:
        names = [n.strip() for n in a.order.read_text().splitlines() if n.strip()]
        tasks = [load_task(a.tasks_dir / n) for n in names]
    else:
        tasks = [t for t in load_tasks(a.tasks_dir) if t.in_container and (not a.only or t.id.split("/")[-1] in a.only)]
    order = [t.root.name for t in tasks]
    upstream = host_proxy() or "-"
    gate, open_gate = NetworkGate(DEFAULT_ALLOW_HOSTS, upstream), NetworkGate(["*"], upstream)
    gate.start()
    open_gate.start()
    ca = host_ca_bundle()
    lock = threading.Lock()
    passed: list[str] = []
    report: dict[str, dict] = {}
    if a.resume and a.report and a.report.exists():
        old = (yaml.safe_load(a.report.read_text()) or {}).get("checked", {})
        # Failures of the host, not the task: rate limits, CPUs, a full disk. Any failed image build is checked
        # again too, since a full disk also shows up as apt or pip failing mid-build.
        host = re.compile(
            r"429 Too Many Requests|range of CPUs|Cannot connect to the Docker daemon|no space left|failed to build"
        )
        report = {n: i for n, i in old.items() if not host.search(str(i.get("error", "")))}
        passed = [t.root.name for t in tasks if report.get(t.root.name, {}).get("ok")]
        tasks = [t for t in tasks if t.root.name not in report]
        print(f"resuming: {len(report)} kept ({len(passed)} passed), {len(tasks)} to check", flush=True)

    def work(t: Task) -> None:
        with lock:
            if a.want and len(passed) >= a.want:
                return
        try:
            ok, info = check_one(t, gate, open_gate, ca, a.skip_empty)
        except Exception as e:  # noqa: BLE001 - report and go on to the next task
            ok, info = False, {"ok": False, "error": f"{type(e).__name__}: {str(e)[-300:]}"}
        finally:
            if a.remove_images:
                remove_image(t, ca)
        name = t.root.name
        with lock:
            report[name] = info
            if ok:
                passed.append(name)
            print(f"{'OK ' if ok else 'BAD'} {t.id:44s} {info}", flush=True)
            if a.report:
                ordered = {n: report[n] for n in order if n in report}
                a.report.write_text(yaml.safe_dump({"passed": passed, "checked": ordered}, sort_keys=False, width=200))

    try:
        with ThreadPoolExecutor(max_workers=a.jobs) as pool:
            list(pool.map(work, tasks))
    finally:
        gate.stop()
        open_gate.stop()
    print(f"{len(passed)} passed of {len(report)} checked")
    return 0 if a.want is None or len(passed) >= a.want else 1


if __name__ == "__main__":
    sys.exit(main())
