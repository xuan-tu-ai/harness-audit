"""Experiments on disk, and the summaries the UI shows.

An experiment is a directory. Ones the UI creates live in ``<home>/experiments/<id>/`` with ``meta.json``,
``experiment.yaml`` and, after running, ``out/runs.jsonl``, ``out/manifest.yaml`` and ``out/report/``.
Any other directory holding ``runs.jsonl`` (and usually ``manifest.yaml``), directly or under ``out/``, can be
added to the library (``<home>/library.json``): published result bundles, CLI runs, synthetic data.
"""

from __future__ import annotations

import contextlib
import json
import re
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..audit import run_audit
from ..io import InputError, read_manifest, read_runs
from ..report import write_reports
from ..schema import AuditResult, RunRecord

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


@dataclass
class Experiment:
    id: str
    path: Path
    kind: str  # ui | demo | imported | published
    meta: dict[str, Any]

    def _first(self, *names: str) -> Path | None:
        for n in names:
            p = self.path / n
            if p.exists():
                return p
        return None

    @property
    def runs_path(self) -> Path | None:
        return self._first("out/runs.jsonl", "runs.jsonl")

    @property
    def manifest_path(self) -> Path | None:
        return self._first("out/manifest.yaml", "manifest.yaml", "out/manifest.json", "manifest.json")

    @property
    def report_dir(self) -> Path:
        return self.path / ("out/report" if (self.path / "out").exists() or self.kind == "ui" else "report")

    @property
    def log_path(self) -> Path:
        return self.path / "run.log"


REPO_RESULTS = Path(__file__).resolve().parents[3] / "results"


def published_dirs() -> list[Path]:
    """Result bundles committed to the repository (``results/<name>/`` with ``runs.jsonl``), read-only."""
    if not REPO_RESULTS.is_dir():
        return []
    return sorted(d for d in REPO_RESULTS.iterdir() if d.is_dir() and (d / "runs.jsonl").exists())


class Store:
    def __init__(self, home: Path) -> None:
        self.home = home
        self.exp_dir = home / "experiments"
        self.exp_dir.mkdir(parents=True, exist_ok=True)
        self.library_file = home / "library.json"
        self._audit_cache: dict[str, tuple[float, AuditResult]] = {}

    # ---- discovery -------------------------------------------------------------------------
    def _library(self) -> list[dict[str, str]]:
        try:
            return json.loads(self.library_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def all(self) -> list[Experiment]:
        out: list[Experiment] = []
        for d in sorted(self.exp_dir.iterdir()) if self.exp_dir.exists() else []:
            if d.is_dir() and (d / "meta.json").exists():
                try:
                    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
                except ValueError:
                    continue
                out.append(Experiment(d.name, d, meta.get("kind", "ui"), meta))
        for d in published_dirs():
            title = d.name
            meta_file = d / "meta.json"
            meta = {}
            if meta_file.exists():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                except ValueError:
                    meta = {}
            out.append(Experiment(f"published-{d.name}", d, "published", {"title": meta.get("title", title), **meta}))
        for item in self._library():
            p = Path(item["path"])
            if p.is_dir():
                out.append(
                    Experiment(item["id"], p, "imported", {"title": item.get("title") or p.name, "created": item.get("added")})
                )
        return out

    def get(self, exp_id: str) -> Experiment:
        for e in self.all():
            if e.id == exp_id:
                return e
        raise KeyError(exp_id)

    def new_id(self, title: str) -> str:
        base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "experiment"
        taken = {e.id for e in self.all()}
        i, cand = 1, base
        while cand in taken or (self.exp_dir / cand).exists():
            i += 1
            cand = f"{base}-{i}"
        return cand

    def create(self, title: str, kind: str = "ui", extra: dict[str, Any] | None = None) -> Experiment:
        eid = self.new_id(title)
        d = self.exp_dir / eid
        d.mkdir(parents=True)
        meta = {"title": title, "kind": kind, "created": time.strftime("%Y-%m-%dT%H:%M:%S"), **(extra or {})}
        (d / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return Experiment(eid, d, kind, meta)

    def add_to_library(self, path: Path, title: str | None = None) -> Experiment:
        path = path.expanduser().resolve()
        probe = Experiment("probe", path, "imported", {})
        if probe.runs_path is None:
            raise InputError(f"{path}: no runs.jsonl here or in out/")
        lib = [x for x in self._library() if Path(x["path"]) != path]
        eid = self.new_id(title or path.name)
        lib.append({"id": eid, "path": str(path), "title": title or path.name, "added": time.strftime("%Y-%m-%dT%H:%M:%S")})
        self.library_file.write_text(json.dumps(lib, indent=2), encoding="utf-8")
        return self.get(eid)

    def remove(self, exp_id: str) -> None:
        e = self.get(exp_id)
        if e.kind == "published":
            raise InputError("published results are part of the repository and cannot be deleted here")
        if e.kind == "imported":
            lib = [x for x in self._library() if x["id"] != exp_id]
            self.library_file.write_text(json.dumps(lib, indent=2), encoding="utf-8")
            return
        import shutil

        shutil.rmtree(e.path)

    # ---- data ------------------------------------------------------------------------------
    def records(self, e: Experiment) -> list[RunRecord]:
        return read_runs(e.runs_path) if e.runs_path else []

    def audit(self, e: Experiment) -> AuditResult | None:
        """The audit for the experiment's runs, recomputed when the runs change (and written as a report)."""
        if e.runs_path is None:
            return None
        mtime = e.runs_path.stat().st_mtime
        hit = self._audit_cache.get(str(e.path))
        if hit and hit[0] == mtime:
            return hit[1]
        saved = e.report_dir / "audit.json"
        res: AuditResult | None = None
        if saved.exists() and saved.stat().st_mtime >= mtime:
            try:
                res = AuditResult.model_validate_json(saved.read_text(encoding="utf-8"))
            except ValueError:
                res = None
        if res is None:
            res = run_audit(self.records(e), read_manifest(e.manifest_path))
            with contextlib.suppress(OSError):  # a read-only library folder: show the audit without saving it
                write_reports(res, e.report_dir)
        self._audit_cache[str(e.path)] = (mtime, res)
        return res


def _check(res: AuditResult, cid: str) -> dict[str, Any]:
    try:
        return res.check(cid).metrics
    except KeyError:
        return {}


def headline(res: AuditResult | None, records: list[RunRecord]) -> dict[str, Any]:
    """The numbers a reader needs first: did B beat A, by how much, how sure, at what cost."""
    by_arm: dict[str, list[RunRecord]] = defaultdict(list)
    for r in records:
        by_arm[r.arm].append(r)

    def rate(arm: str) -> dict[str, Any]:
        rs = [r for r in by_arm.get(arm, []) if r.split == "report"] or by_arm.get(arm, [])
        n = len(rs)
        return {
            "n": n,
            "score_sum": round(sum(r.score for r in rs), 4),
            "mean": round(sum(r.score for r in rs) / n, 4) if n else None,
            "cost_usd": round(sum((r.usage.cost_usd or 0) for r in rs if r.usage), 4),
        }

    out: dict[str, Any] = {"A": rate("A"), "B": rate("B")}
    out["cost_usd"] = round(sum((r.usage.cost_usd or 0) for r in records if r.usage), 4)
    out["n_runs"] = len(records)
    out["n_tasks"] = len({r.task_id for r in records})
    models = sorted({r.model for r in records})
    out["models"] = models
    if res is not None:
        m = _check(res, "margin")
        if m:
            out["delta"] = {k: m.get(k) for k in ("mean", "ci_low", "ci_high", "p_value", "m_tasks", "ci_level")}
            lo, hi = m.get("ci_low"), m.get("ci_high")
            out["delta"]["direction"] = (
                "better" if lo is not None and lo > 0 else "worse" if hi is not None and hi < 0 else "unclear"
            )
        act = _check(res, "reached_or_carried")
        per = act.get("per_artifact") or {}
        if per:
            name, a = next(iter(per.items()))
            out["activation"] = {"artifact": name, "loaded": a.get("available"), "reached": a.get("reached")}
        ce = _check(res, "conditional_effect")
        if ce:
            out["conditional"] = ce
        env = (_check(res, "envelope").get("per_task_means") or {}).get("cost_usd")
        if env:
            out["cost_ratio"] = env.get("ratio_B_over_A")
        out["verdicts"] = {c.claim: c.verdict.value for c in res.claims}
    return out


def per_task(records: list[RunRecord]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for r in records:
        row = rows.setdefault(
            r.task_id, {"task_id": r.task_id, "group": r.task_group, "split": r.split, "A": [], "B": [], "used_B": 0}
        )
        if r.arm in ("A", "B"):
            row[r.arm].append(round(r.score, 4))
        if r.arm == "B" and any(e.type == "artifact_reached" for e in r.events or []):
            row["used_B"] += 1
    out = []
    for row in rows.values():
        a, b = row["A"], row["B"]
        row["mean_A"] = round(sum(a) / len(a), 4) if a else None
        row["mean_B"] = round(sum(b) / len(b), 4) if b else None
        row["diff"] = None if not a or not b else round(row["mean_B"] - row["mean_A"], 4)
        out.append(row)
    return sorted(out, key=lambda r: (-(r["diff"] or 0), r["task_id"]))


def run_row(r: RunRecord) -> dict[str, Any]:
    u = r.usage
    return {
        "run_id": r.run_id,
        "task_id": r.task_id,
        "arm": r.arm,
        "seed": r.seed,
        "split": r.split,
        "score": r.score,
        "status": r.status,
        "cost_usd": u.cost_usd if u else None,
        "turns": u.num_turns if u else None,
        "tool_calls": u.tool_calls if u else None,
        "wall_s": u.wall_s if u else None,
        "used_update": any(e.type == "artifact_reached" for e in r.events or []),
    }
