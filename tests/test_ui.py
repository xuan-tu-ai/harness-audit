"""The UI server (`harness-audit ui`): access control, experiments, runs, presets and doctor."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from harness_audit.ui import jobs  # noqa: E402
from harness_audit.ui.server import create_app  # noqa: E402

HOST = "127.0.0.1:37800"


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(tmp_path / "home"), base_url=f"http://{HOST}")


def test_token_cookie_and_host_checks(tmp_path: Path) -> None:
    app = create_app(tmp_path / "home", token="s3cret", allowed_hosts={HOST})
    c = TestClient(app, base_url=f"http://{HOST}")
    assert c.get("/api/info").status_code == 401
    assert c.get("/api/info", headers={"X-Harness-Audit-Token": "s3cret"}).status_code == 200
    assert c.get("/?token=wrong").status_code == 401
    r = c.get("/?token=s3cret", follow_redirects=False)
    assert (
        r.status_code == 303
        and "ha_token=s3cret" in r.headers["set-cookie"]
        and "samesite=strict" in r.headers["set-cookie"].lower()
    )
    c.cookies.set("ha_token", "s3cret")
    assert c.get("/api/info").status_code == 200
    # A page on another site cannot drive the API, and another Host name (DNS rebinding) is refused.
    assert c.post("/api/demo", headers={"Origin": "https://evil.example"}).status_code == 403
    other = TestClient(app, base_url="http://evil.example")
    other.cookies.set("ha_token", "s3cret")
    assert other.get("/api/info").status_code == 403


def test_demo_experiments_list_detail_runs_and_compare(client: TestClient) -> None:
    made = client.post("/api/demo").json()["created"]
    assert len(made) == 3 and client.post("/api/demo").json()["created"] == []  # idempotent
    items = client.get("/api/experiments").json()
    by_demo = {i["demo"]: i for i in items}
    clean, tokens, unused = by_demo["clean"], by_demo["double_tokens"], by_demo["never_activated"]
    assert clean["headline"]["delta"]["direction"] == "better" and set(clean["headline"]["verdicts"].values()) == {"PASS"}
    assert tokens["headline"]["verdicts"]["Attribution"] != "PASS"
    assert unused["headline"]["verdicts"]["Activation"] != "PASS"
    d = client.get(f"/api/experiments/{clean['id']}").json()
    assert [c["claim"] for c in d["audit"]["claims"]] == ["Selection", "Activation", "Attribution", "Improvement"]
    assert d["per_task"] and {"A", "B", "diff", "used_B"} <= set(d["per_task"][0])
    runs = client.get(f"/api/experiments/{clean['id']}/runs").json()
    one = client.get(f"/api/experiments/{clean['id']}/runs/{runs[0]['run_id']}").json()
    assert one["run_id"] == runs[0]["run_id"] and one["events"]
    assert client.get(f"/api/experiments/{clean['id']}/runs/nope").status_code == 404
    assert client.get(f"/api/experiments/{clean['id']}/report").status_code == 200
    cmp = client.get("/api/compare", params={"ids": f"{clean['id']},{tokens['id']}"}).json()["experiments"]
    assert [x["id"] for x in cmp] == [clean["id"], tokens["id"]] and cmp[0]["per_task"]
    assert client.delete(f"/api/experiments/{clean['id']}").status_code == 200
    assert client.get(f"/api/experiments/{clean['id']}").status_code == 404


def test_create_experiment_writes_config_and_estimates(client: TestClient) -> None:
    presets = client.get("/api/presets").json()
    assert {"bugfix", "polyglot"} <= {s["id"] for s in presets["task_sets"]}
    assert all(isinstance(v, bool) for v in presets["key_vars"].values())  # names and presence only
    tasks = client.get("/api/presets/bugfix/tasks").json()
    r = client.post(
        "/api/experiments",
        json={
            "title": "Trial",
            "task_set": "bugfix",
            "model": "claude-haiku-5-5",
            "api_key_env": "MY_KEY",
            "seeds": 1,
            "task_ids": [tasks[0]["id"]],
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    est = body["estimate"]
    assert est["n_tasks"] == 1 and est["to_run"] == 2 and 0 < est["typical_usd"] <= est["worst_usd"]
    d = client.get(f"/api/experiments/{body['id']}").json()
    assert d["status"] == "draft" and d["config"]["adapter_options"]["api_key_env"] == "MY_KEY"
    assert "MY_KEY" not in str(d["config"].get("adapter_options", {}).values()).replace("MY_KEY", "", 1)
    assert client.post("/api/experiments", json={"title": "x", "task_set": "nope", "model": "m"}).status_code == 422
    bad = client.post("/api/experiments", json={"title": "x", "task_set": "bugfix", "model": "m", "task_ids": ["nope"]})
    assert bad.status_code == 422
    assert client.post(f"/api/experiments/{body['id']}/start", json={"max_cost": 0}).status_code == 422


def test_skillsbench_needs_a_download_first(client: TestClient) -> None:
    sets = {s["id"]: s for s in client.get("/api/presets").json()["task_sets"]}
    if "skillsbench-10" not in sets:
        pytest.skip("SkillsBench selection not available")
    assert sets["skillsbench-10"]["needs_download"] and not sets["skillsbench-10"]["available"]
    r = client.post("/api/experiments", json={"title": "x", "task_set": "skillsbench-10", "model": "claude-haiku-5-5"})
    assert r.status_code == 409


def test_run_lifecycle_with_a_fake_cli(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Start runs `harness-audit run` in its own process group; progress is read from its log; stop ends it."""
    tasks = client.get("/api/presets/bugfix/tasks").json()
    eid = client.post(
        "/api/experiments",
        json={"title": "Run", "task_set": "bugfix", "model": "claude-haiku-5-5", "seeds": 1, "task_ids": [tasks[0]["id"]]},
    ).json()["id"]
    script = tmp_path / "fake.py"
    script.write_text(
        "import time\n"
        "print('total 2 jobs: 0 cached, 2 to run', flush=True)\n"
        "print('[1/2] A-x-s0: score 1.00 status ok cost $0.0100 total $0.0100', flush=True)\n"
        "time.sleep(30)\n"
    )
    real = jobs.subprocess.Popen

    def fake_popen(cmd, **kw):  # type: ignore[no-untyped-def]
        if cmd[1:4] != ["-m", "harness_audit", "run"]:
            return real(cmd, **kw)  # docker cleanup on Stop
        assert cmd[1:4] == ["-m", "harness_audit", "run"] and "--max-cost" in cmd and "--yes" in cmd
        assert kw["env"]["HARNESS_AUDIT_EXPERIMENT_ID"] == eid and (kw.get("start_new_session") is True or "creationflags" in kw)
        return real([cmd[0], str(script)], **kw)

    monkeypatch.setattr(jobs.subprocess, "Popen", fake_popen)
    assert client.post(f"/api/experiments/{eid}/start", json={"max_cost": 1, "concurrency": 1}).json()["status"] == "running"
    assert client.post(f"/api/experiments/{eid}/start", json={"max_cost": 1}).status_code == 409
    import time

    for _ in range(40):
        p = client.get(f"/api/experiments/{eid}/progress").json()
        if p.get("done"):
            break
        time.sleep(0.1)
    assert p["status"] == "running" and p["to_run"] == 2 and p["done"] == 1 and p["spent_usd"] == pytest.approx(0.01)
    assert client.delete(f"/api/experiments/{eid}").status_code == 409  # stop first
    assert client.post(f"/api/experiments/{eid}/stop").json()["status"] == "stopped"
    assert client.get(f"/api/experiments/{eid}/progress").json()["status"] == "stopped"


def test_library_folder_and_doctor(client: TestClient, tmp_path: Path) -> None:
    from harness_audit.io import write_manifest, write_runs
    from harness_audit.synth import generate

    records, man = generate("clean")
    folder = tmp_path / "bundle"
    write_runs(folder / "runs.jsonl", records)
    write_manifest(folder / "manifest.yaml", man)
    assert client.post("/api/library", json={"path": str(tmp_path / "empty")}).status_code == 422
    eid = client.post("/api/library", json={"path": str(folder), "title": "From CLI"}).json()["id"]
    item = client.get(f"/api/experiments/{eid}").json()
    assert item["kind"] == "imported" and item["title"] == "From CLI" and item["headline"]["n_runs"] == len(records)
    checks = {c["id"]: c for c in client.get("/api/doctor").json()}
    assert {"python", "sdk", "claude_cli", "api_key", "docker", "git", "disk"} <= set(checks)
    assert checks["python"]["status"] == "ok"


def test_experiment_yaml_is_absolute_and_loads(tmp_path: Path) -> None:
    from harness_audit.runner import load_experiment
    from harness_audit.ui import presets

    ts = presets.get_task_set(tmp_path, "bugfix")
    cfg = jobs.experiment_yaml("e1", ts, {"model": "claude-haiku-5-5", "seeds": 1})
    p = tmp_path / "x" / "experiment.yaml"
    p.parent.mkdir()
    p.write_text(yaml.safe_dump(cfg))
    exp = load_experiment(p)
    assert exp.harness_b.skills and exp.config.adapter_options["api_key_env"] == "ANTHROPIC_API_KEY"


def test_assets_are_served_as_javascript_even_if_the_registry_says_text_plain(tmp_path: Path) -> None:
    import mimetypes

    mimetypes.add_type("text/plain", ".js")  # what a Windows registry often says
    try:
        c = TestClient(create_app(tmp_path / "home"))
        page = c.get("/").text
        js = next(part.split('"')[0] for part in page.split('src="/assets/')[1:] if part.split('"')[0].endswith(".js"))
        r = c.get(f"/assets/{js}")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/javascript")
    finally:
        mimetypes.add_type("text/javascript", ".js")


def test_alive_reports_a_finished_process_as_stopped() -> None:
    import subprocess
    import sys

    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    assert jobs._alive(p.pid) is False
    q = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
    try:
        assert jobs._alive(q.pid) is True
    finally:
        q.kill()
        q.wait()
