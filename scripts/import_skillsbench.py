"""Import SkillsBench tasks as harness-audit container tasks.

Source: https://github.com/benchflow-ai/skillsbench (Apache License 2.0). SkillsBench (Li et al., NeurIPS
2026) pairs each task with curated Skills and a deterministic verifier, and evaluates every task with and
without those Skills. Usage::

    git clone https://github.com/benchflow-ai/skillsbench /some/dir && git -C /some/dir checkout <commit>
    python scripts/import_skillsbench.py /some/dir examples/skillsbench/tasks --list examples/skillsbench/selection.yaml

For each task ``<name>`` in the list this writes ``<out>/<name>/``:

- ``task.yaml``: id ``skillsbench/<name>``, group = the task's category, the split from the list, the
  instruction body of ``task.md`` as the prompt, and its sandbox limits and timeouts (``container``).
- ``workspace/``: the Docker build context (``environment/`` without its ``skills/`` directory).
- ``skills/``: the task's curated Skills, installed only by a harness with ``task_skills: true``.
- ``evaluator/``: the verifier (``test.sh`` and its files), copied into the container only after the agent
  has finished.
- ``oracle/``: the reference solution, used only by the test suite to check that the verifier is sound.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import yaml

from harness_audit.importers import import_skillsbench_task as import_one


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("skillsbench", type=Path, help="clone of benchflow-ai/skillsbench")
    ap.add_argument("out", type=Path)
    ap.add_argument("--list", type=Path, required=True, help="YAML with `commit` and `tasks: {name: split}`")
    a = ap.parse_args()
    sel = yaml.safe_load(a.list.read_text(encoding="utf-8"))
    head = subprocess.run(["git", "-C", str(a.skillsbench), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if sel.get("commit") and head and not head.startswith(sel["commit"]):
        raise SystemExit(f"{a.skillsbench} is at {head[:12]}, the list expects {sel['commit']}")
    source = f"SkillsBench {sel.get('commit', head)[:12]} (Apache-2.0)"
    for name, split in sel["tasks"].items():
        import_one(a.skillsbench / "tasks" / name, a.out / name, split, source)
    print(f"imported {len(sel['tasks'])} tasks into {a.out}")


if __name__ == "__main__":
    main()
