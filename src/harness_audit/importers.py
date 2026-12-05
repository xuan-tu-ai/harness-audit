"""Convert benchmark tasks into harness-audit tasks.

SkillsBench (https://github.com/benchflow-ai/skillsbench, Apache License 2.0; Li et al., NeurIPS 2026) pairs
each task with curated Skills and a deterministic verifier. ``import_skillsbench_task`` writes:

- ``task.yaml``: id ``skillsbench/<name>``, group = the task's category, the split given, the instruction body
  of ``task.md`` as the prompt, and its sandbox limits and timeouts (``container``).
- ``workspace/``: the Docker build context (``environment/`` without its ``skills/`` directory).
- ``skills/``: the task's curated Skills, installed only by a harness with ``task_skills: true``.
- ``evaluator/``: the verifier, copied into the container only after the agent has finished.
- ``oracle/``: the reference solution, used only to check that the verifier is sound.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml


def split_task_md(text: str) -> tuple[dict, str]:
    """Front matter (YAML) and body of a SkillsBench ``task.md``."""
    if not text.startswith("---"):
        return {}, text.strip()
    _, front, body = text.split("---", 2)
    return yaml.safe_load(front) or {}, body.strip()


def import_skillsbench_task(src: Path, out: Path, split: str, source: str) -> None:
    meta, body = split_task_md((src / "task.md").read_text(encoding="utf-8"))
    sandbox, agent, verifier = meta.get("sandbox") or {}, meta.get("agent") or {}, meta.get("verifier") or {}
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    env = src / "environment"
    shutil.copytree(env, out / "workspace", ignore=lambda d, names: ["skills"] if Path(d) == env else [])
    if (env / "skills").is_dir():
        shutil.copytree(env / "skills", out / "skills")
    shutil.copytree(src / "verifier", out / "evaluator")
    if (src / "oracle").is_dir():
        shutil.copytree(src / "oracle", out / "oracle")
    spec = {
        "id": f"skillsbench/{src.name}",
        "group": (meta.get("metadata") or {}).get("category") or "skillsbench",
        "split": split,
        "prompt": body,
        "source": source,
        "container": {
            "cpus": float(sandbox.get("cpus", 1)),
            "memory_mb": int(sandbox.get("memory_mb", 4096)),
            "agent_timeout_s": float(agent.get("timeout_sec", 900)),
            "verifier_timeout_s": float(verifier.get("timeout_sec", 900)),
        },
    }
    (out / "task.yaml").write_text(yaml.safe_dump(spec, sort_keys=False, width=10_000, allow_unicode=True), encoding="utf-8")


def import_skillsbench_list(clone: Path, out: Path, selection: dict) -> list[str]:
    """Import every task in a selection (``{commit, tasks: {name: split}}``); returns the task names."""
    source = f"SkillsBench {str(selection.get('commit', ''))[:12]} (Apache-2.0)"
    names = list(selection["tasks"])
    for name in names:
        import_skillsbench_task(clone / "tasks" / name, out / name, selection["tasks"][name], source)
    return names
