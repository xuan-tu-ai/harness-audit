"""The UI's local web server (FastAPI): a JSON API under ``/api`` and the built web app at ``/``.

It listens on 127.0.0.1 only. Every API call needs the session token (a cookie set when the browser first
opens the URL printed at startup, or an ``X-Harness-Audit-Token`` header); requests whose ``Host`` is not the
local address are refused (DNS rebinding), and so are state-changing requests from another origin.
"""

from __future__ import annotations

import mimetypes
import os
from pathlib import Path
from typing import Any

import yaml
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..io import InputError
from . import doctor as doctor_mod
from . import jobs, presets
from .store import Store, headline, per_task, run_row


def _fix_mimetypes() -> None:
    """On Windows, mimetypes reads the registry, which often maps .js to text/plain; browsers then refuse to run
    the app's module script and show a blank page. Set the types the app serves explicitly."""
    for type_, ext in (
        ("text/javascript", ".js"),
        ("text/css", ".css"),
        ("image/svg+xml", ".svg"),
        ("application/json", ".json"),
    ):
        mimetypes.add_type(type_, ext)


STATIC = Path(__file__).resolve().parent / "static"
COOKIE = "ha_token"


def default_home() -> Path:
    return Path(os.environ.get("HARNESS_AUDIT_HOME") or Path.home() / ".harness-audit").expanduser()


def create_app(home: Path | None = None, token: str | None = None, allowed_hosts: set[str] | None = None) -> FastAPI:
    _fix_mimetypes()
    home = (home or default_home()).expanduser()
    home.mkdir(parents=True, exist_ok=True)
    store = Store(home)
    cache = home / "cache"
    app = FastAPI(title="harness-audit", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        host = request.headers.get("host", "")
        if allowed_hosts is not None and host not in allowed_hosts:
            return JSONResponse({"detail": "host not allowed"}, status_code=403)
        if token is not None and request.url.path.startswith("/api"):
            given = request.cookies.get(COOKIE) or request.headers.get("x-harness-audit-token")
            if given != token:
                return JSONResponse(
                    {"detail": "missing or wrong session token; open the URL printed by `harness-audit ui`"}, status_code=401
                )
            origin = request.headers.get("origin")
            if request.method not in ("GET", "HEAD") and origin and origin.split("://", 1)[-1] != host:
                return JSONResponse({"detail": "cross-origin request refused"}, status_code=403)
        return await call_next(request)

    def exp_or_404(exp_id: str):  # type: ignore[no-untyped-def]
        try:
            return store.get(exp_id)
        except KeyError:
            raise HTTPException(404, f"no experiment {exp_id!r}") from None

    def config_of(e) -> dict[str, Any]:  # type: ignore[no-untyped-def]
        p = e.path / "experiment.yaml"
        try:
            return yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
        except yaml.YAMLError:
            return {}

    def summary(e) -> dict[str, Any]:  # type: ignore[no-untyped-def]
        prog = jobs.progress(e) if e.kind == "ui" else {"status": "finished" if e.runs_path else "draft"}
        cfg = config_of(e)
        out: dict[str, Any] = {
            "id": e.id,
            "title": e.meta.get("title", e.id),
            "description": e.meta.get("description"),
            "demo": e.meta.get("demo"),
            "kind": e.kind,
            "created": e.meta.get("created"),
            "task_set": e.meta.get("task_set"),
            "change": e.meta.get("change"),
            "model": cfg.get("model"),
            "status": prog.get("status"),
            "progress": {k: prog.get(k) for k in ("done", "to_run", "cached", "spent_usd")}
            if prog.get("status") == "running"
            else None,
        }
        if e.runs_path is not None:
            try:
                res = store.audit(e)
                out["headline"] = headline(res, store.records(e))
            except (InputError, ValueError) as ex:
                out["error"] = str(ex)[:300]
        return out

    # ---- info, doctor, presets ---------------------------------------------------------------
    @app.get("/api/info")
    def info() -> dict[str, Any]:
        return {
            "version": __version__,
            "home": str(home),
            "examples": str(presets.examples_root()) if presets.examples_root() else None,
            "can_isolate": jobs.can_isolate(),
        }

    @app.get("/api/doctor")
    def doctor() -> list[dict[str, Any]]:
        return doctor_mod.run_checks(home)

    @app.get("/api/presets")
    def get_presets() -> dict[str, Any]:
        keys = {k: bool(os.environ.get(k)) for k in presets.KEY_VARS}
        return {
            "task_sets": [{**t.public(), "download": jobs.download_status(t.id)} for t in presets.task_sets(home)],
            "models": presets.models(),
            "key_vars": keys,
            "default_key_var": next((k for k, ok in keys.items() if ok), presets.KEY_VARS[0]),
        }

    @app.get("/api/presets/{set_id}/tasks")
    def preset_tasks(set_id: str) -> list[dict[str, Any]]:
        from ..tasks import load_tasks

        try:
            ts = presets.get_task_set(home, set_id)
        except KeyError:
            raise HTTPException(404, f"no task set {set_id!r}") from None
        if not ts.tasks_dir:
            return []
        return [
            {"id": t.id, "group": t.spec.group, "split": t.spec.split}
            for t in load_tasks(ts.tasks_dir)
            if t.spec.split in ts.splits
        ]

    @app.post("/api/presets/{set_id}/download")
    def download(set_id: str) -> dict[str, Any]:
        try:
            ts = presets.get_task_set(home, set_id)
            return jobs.start_download(home, ts)
        except (KeyError, ValueError) as ex:
            raise HTTPException(400, str(ex)) from None

    @app.get("/api/presets/{set_id}/download")
    def download_status(set_id: str) -> dict[str, Any]:
        return jobs.download_status(set_id)

    # ---- experiments -------------------------------------------------------------------------
    @app.get("/api/experiments")
    def list_experiments() -> list[dict[str, Any]]:
        items = [summary(e) for e in store.all()]
        return sorted(items, key=lambda x: x.get("created") or "", reverse=True)

    @app.post("/api/experiments")
    def create_experiment(form: dict[str, Any] = Body(...)) -> dict[str, Any]:
        for k in ("title", "task_set", "model"):
            if not form.get(k):
                raise HTTPException(422, f"{k} is required")
        try:
            ts = presets.get_task_set(home, form["task_set"])
        except KeyError:
            raise HTTPException(422, f"unknown task set {form['task_set']!r}") from None
        if not ts.available or not ts.tasks_dir:
            raise HTTPException(409, f"{ts.title}: download the tasks first")
        e = store.create(form["title"], extra={"task_set": ts.id, "change": ts.change})
        jobs.write_experiment(e, jobs.experiment_yaml(e.id, ts, form))
        try:
            est = jobs.estimate(e, cache)
        except InputError as ex:
            store.remove(e.id)
            raise HTTPException(422, str(ex)) from None
        return {"id": e.id, "estimate": est}

    @app.get("/api/experiments/{exp_id}")
    def get_experiment(exp_id: str) -> dict[str, Any]:
        e = exp_or_404(exp_id)
        out = summary(e)
        out["config"] = config_of(e)
        out["run"] = jobs.progress(e) if e.kind == "ui" else None
        if e.runs_path is not None:
            res = store.audit(e)
            recs = store.records(e)
            out["audit"] = res.model_dump(mode="json") if res else None
            out["per_task"] = per_task(recs)
        return out

    @app.post("/api/experiments/{exp_id}/estimate")
    def get_estimate(exp_id: str) -> dict[str, Any]:
        e = exp_or_404(exp_id)
        try:
            return jobs.estimate(e, cache)
        except InputError as ex:
            raise HTTPException(422, str(ex)) from None

    @app.post("/api/experiments/{exp_id}/start")
    def start(exp_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
        e = exp_or_404(exp_id)
        if e.kind != "ui":
            raise HTTPException(400, "only experiments created here can be run")
        try:
            max_cost = float(body["max_cost"])
            concurrency = int(body.get("concurrency") or 2)
        except (KeyError, TypeError, ValueError):
            raise HTTPException(422, "max_cost (USD) is required") from None
        if max_cost <= 0 or not 1 <= concurrency <= 8:
            raise HTTPException(422, "max_cost must be positive and concurrency 1-8")
        try:
            return jobs.start_run(e, cache, max_cost, concurrency)
        except RuntimeError as ex:
            raise HTTPException(409, str(ex)) from None

    @app.post("/api/experiments/{exp_id}/stop")
    def stop(exp_id: str) -> dict[str, Any]:
        return jobs.stop_run(exp_or_404(exp_id))

    @app.get("/api/experiments/{exp_id}/progress")
    def get_progress(exp_id: str) -> dict[str, Any]:
        e = exp_or_404(exp_id)
        return jobs.progress(e) if e.kind == "ui" else {"status": "finished"}

    @app.get("/api/experiments/{exp_id}/runs")
    def runs(exp_id: str) -> list[dict[str, Any]]:
        e = exp_or_404(exp_id)
        return [run_row(r) for r in store.records(e)]

    @app.get("/api/experiments/{exp_id}/runs/{run_id:path}")
    def run_detail(exp_id: str, run_id: str) -> dict[str, Any]:
        e = exp_or_404(exp_id)
        for r in store.records(e):
            if r.run_id == run_id:
                return r.model_dump(mode="json")
        raise HTTPException(404, f"no run {run_id!r}")

    @app.get("/api/experiments/{exp_id}/report", response_class=HTMLResponse)
    def report(exp_id: str):  # type: ignore[no-untyped-def]
        e = exp_or_404(exp_id)
        store.audit(e)
        p = e.report_dir / "report.html"
        if not p.exists():
            raise HTTPException(404, "no report yet")
        return FileResponse(p, media_type="text/html")

    @app.get("/api/experiments/{exp_id}/log")
    def log(exp_id: str) -> dict[str, Any]:
        e = exp_or_404(exp_id)
        text = e.log_path.read_text(encoding="utf-8", errors="replace") if e.log_path.exists() else ""
        return {"text": "\n".join(ln for ln in text.splitlines() if not ln.startswith("[claude-code"))[-200_000:]}

    @app.delete("/api/experiments/{exp_id}")
    def delete(exp_id: str) -> dict[str, Any]:
        e = exp_or_404(exp_id)
        if e.kind == "ui" and jobs.progress(e).get("status") == "running":
            raise HTTPException(409, "stop the run first")
        try:
            store.remove(exp_id)
        except InputError as ex:
            raise HTTPException(400, str(ex)) from None
        return {"deleted": exp_id}

    @app.post("/api/library")
    def add_library(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
        try:
            e = store.add_to_library(Path(str(body.get("path", ""))), body.get("title") or None)
        except InputError as ex:
            raise HTTPException(422, str(ex)) from None
        return {"id": e.id}

    @app.post("/api/demo")
    def demo() -> dict[str, Any]:
        return {"created": jobs.create_demos(store)}

    @app.get("/api/compare")
    def compare(ids: str) -> dict[str, Any]:
        items = []
        for exp_id in [i for i in ids.split(",") if i][:6]:
            e = exp_or_404(exp_id)
            s = summary(e)
            s["per_task"] = per_task(store.records(e)) if e.runs_path else []
            items.append(s)
        return {"experiments": items}

    # ---- the web app -------------------------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):  # type: ignore[no-untyped-def]
        given = request.query_params.get("token")
        if token is not None and given:
            if given != token:
                return HTMLResponse("<p>Wrong token. Open the URL printed by <code>harness-audit ui</code>.</p>", status_code=401)
            resp = RedirectResponse("/", status_code=303)
            resp.set_cookie(COOKIE, token, httponly=True, samesite="strict")
            return resp
        page = STATIC / "index.html"
        if not page.exists():
            return HTMLResponse("<p>The web app is not built. Run <code>npm --prefix ui run build</code>.</p>", status_code=503)
        return FileResponse(page, media_type="text/html")

    if (STATIC / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")
    for name in ("favicon.svg",):
        if (STATIC / name).exists():
            app.add_api_route(f"/{name}", lambda n=name: FileResponse(STATIC / n), methods=["GET"], include_in_schema=False)
    return app
