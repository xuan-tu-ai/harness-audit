"""Ready-made task sets, harness pairs and models the UI offers.

Task sets and harnesses come from ``examples/`` (a repository checkout) or from the copy bundled in a
package (``harness_audit/_examples``, added at build time; see ``pyproject.toml``). SkillsBench tasks are not
redistributed: the UI fetches them from the pinned commit into ``<home>/sources`` on request.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..cost import PRICES

PACKAGE = Path(__file__).resolve().parent.parent
REPO_EXAMPLES = PACKAGE.parent.parent / "examples"
SKILLSBENCH_REPO = "https://github.com/benchflow-ai/skillsbench"


def examples_root() -> Path | None:
    for p in (PACKAGE / "_examples", REPO_EXAMPLES):
        if (p / "harness_a" / "harness.yaml").exists():
            return p
    return None


@dataclass
class TaskSet:
    id: str
    title: str
    description: str
    n_tasks: int | None
    harness_a: str
    harness_b: str
    change: str  # what B adds to A, in one phrase
    splits: list[str]
    needs_docker: bool = False
    fetch: dict[str, Any] | None = None  # {"selection": path, "commit": sha} for downloaded sets
    tasks_dir: str | None = None  # resolved path once available
    available: bool = True
    defaults: dict[str, Any] = field(default_factory=dict)

    def public(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("fetch", None)
        d["needs_download"] = self.fetch is not None
        return d


def _count(tasks_dir: Path, splits: list[str]) -> int:
    n = 0
    for f in tasks_dir.glob("**/task.yaml"):
        try:
            if (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("split") in splits:
                n += 1
        except yaml.YAMLError:
            continue
    return n


def task_sets(home: Path) -> list[TaskSet]:
    root = examples_root()
    if root is None:
        return []
    out: list[TaskSet] = []
    out.append(
        TaskSet(
            id="bugfix",
            title="Python bug-fix (small)",
            description="Small Python functions with one bug each, scored by hidden tests. Quick and cheap: good for a first run.",
            n_tasks=_count(root / "tasks", ["admission", "report", "retention"]),
            harness_a=str(root / "harness_a"),
            harness_b=str(root / "harness_b"),
            change="a 'python-bugfix' skill",
            splits=["admission", "report", "retention"],
            tasks_dir=str(root / "tasks"),
            defaults={"seeds": 2, "per_run_max_usd": 0.10, "timeout_s": 600},
        )
    )
    poly = root / "polyglot"
    if (poly / "tasks").is_dir():
        out.append(
            TaskSet(
                id="polyglot",
                title="Exercism / Aider Polyglot (12 hard exercises)",
                description="Python exercises from the Aider polyglot benchmark (MIT). The agent sees the instructions only; "
                "hidden unit tests score it. Runs isolated from the tests and the network.",
                n_tasks=_count(poly / "tasks", ["report"]),
                harness_a=str(poly / "harness_a"),
                harness_b=str(poly / "harness_b"),
                change="a 'spec-to-tests' skill",
                splits=["report"],
                tasks_dir=str(poly / "tasks"),
                defaults={"seeds": 2, "per_run_max_usd": 0.50, "timeout_s": 900, "isolate": True},
            )
        )
    sb = root / "skillsbench"
    for sid, sel, title in (
        ("skillsbench-10", "selection.yaml", "SkillsBench (10 tasks)"),
        ("skillsbench-40", "selection40.yaml", "SkillsBench (40 tasks)"),
    ):
        if not (sb / sel).exists():
            continue
        selection = yaml.safe_load((sb / sel).read_text(encoding="utf-8"))
        target = home / "tasks" / sid
        ready = (target / ".imported").exists()
        out.append(
            TaskSet(
                id=sid,
                title=title,
                description="Real-world tasks from SkillsBench (NeurIPS 2026, Apache-2.0), each in its own Docker container, "
                "with the task's curated Skills as the change. Needs Docker; the tasks are downloaded once (about 100 MB).",
                n_tasks=len(selection.get("tasks", {})),
                harness_a=str(sb / "harness_a"),
                harness_b=str(sb / "harness_b"),
                change="each task's curated Skills",
                splits=["report"],
                needs_docker=True,
                fetch={"selection": str(sb / sel), "commit": selection.get("commit")},
                tasks_dir=str(target) if ready else None,
                available=ready,
                defaults={
                    "seeds": 1,
                    "per_run_max_usd": 1.0,
                    "timeout_s": 1800,
                    "container_prune_images": sid == "skillsbench-40",
                },
            )
        )
    return out


def get_task_set(home: Path, set_id: str) -> TaskSet:
    for t in task_sets(home):
        if t.id == set_id:
            return t
    raise KeyError(set_id)


# Models the wizard offers. Prices come from the package's price table (USD per million tokens).
MODELS: list[dict[str, Any]] = [
    {"id": "claude-haiku-5-5", "title": "Claude Haiku 5.5", "provider": "anthropic", "note": "fast and cheap"},
    {"id": "claude-sonnet-5-5", "title": "Claude Sonnet 5.5", "provider": "anthropic", "note": "balanced"},
    {"id": "claude-opus-5-5", "title": "Claude Opus 5.5", "provider": "anthropic", "note": "most capable, most expensive"},
]

KEY_VARS = ["ANTHROPIC_API_KEY", "CLAUDE_API_KEY", "TOKENHARBOR_API_KEY", "OPENAI_API_KEY"]


def models() -> list[dict[str, Any]]:
    out = []
    for m in MODELS:
        p = PRICES.get(m["id"])
        out.append({**m, "price": None if p is None else {"input": p.input, "output": p.output}})
    return out
