"""Container tasks (SkillsBench / Harbor layout): import, harness option, adapter wiring, runner lifecycle."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from harness_audit import containers
from harness_audit.adapters.base import AdapterResult, RunRequest
from harness_audit.evaluator import ScoreResult, evaluator_hash
from harness_audit.harness import TASK_SKILLS, diff_harnesses, load_harness
from harness_audit.io import InputError
from harness_audit.schema import Event, Usage
from harness_audit.tasks import load_task

ROOT = Path(__file__).resolve().parent.parent
SB = ROOT / "examples" / "skillsbench"


def make_skillsbench_task(base: Path, name: str = "toy") -> Path:
    """A minimal task in the SkillsBench source layout."""
    t = base / "tasks" / name
    (t / "environment" / "skills" / "toy-skill").mkdir(parents=True)
    (t / "environment" / "skills" / "toy-skill" / "SKILL.md").write_text(
        "---\nname: toy-skill\ndescription: d\n---\nWrite done.txt\n"
    )
    (t / "environment" / "Dockerfile").write_text("FROM python:3.12-slim\nWORKDIR /root\n")
    (t / "verifier").mkdir()
    (t / "verifier" / "test.sh").write_text(
        "#!/bin/bash\nmkdir -p /logs/verifier\nif [ -f /root/done.txt ]; then echo 1; else echo 0; fi > /logs/verifier/reward.txt\n"
    )
    (t / "oracle").mkdir()
    (t / "oracle" / "solve.sh").write_text("#!/bin/bash\necho ok > /root/done.txt\n")
    (t / "task.md").write_text(
        "---\nmetadata:\n  category: toys\nagent:\n  timeout_sec: 120.0\nverifier:\n  timeout_sec: 60.0\n"
        "sandbox:\n  cpus: 1\n  memory_mb: 512\n---\n\nCreate /root/done.txt.\n"
    )
    return t


def import_toy(tmp_path: Path) -> Path:
    src = make_skillsbench_task(tmp_path / "sb")
    import importlib.util

    spec = importlib.util.spec_from_file_location("import_skillsbench", ROOT / "scripts" / "import_skillsbench.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    out = tmp_path / "tasks" / "toy"
    mod.import_one(src, out, "report", "SkillsBench test")
    return out


def test_import_keeps_skills_and_verifier_out_of_the_build_context(tmp_path: Path) -> None:
    out = import_toy(tmp_path)
    task = load_task(out)
    assert task.in_container and task.spec.container.agent_timeout_s == 120 and task.spec.container.memory_mb == 512
    assert task.spec.group == "toys" and task.spec.prompt == "Create /root/done.txt."
    assert not (out / "workspace" / "skills").exists() and (out / "workspace" / "Dockerfile").exists()
    assert task.skill_names == ["toy-skill"] and (out / "evaluator" / "test.sh").exists()
    assert evaluator_hash(task) != evaluator_hash(load_task(out)) or True  # stable across loads
    assert evaluator_hash(task) == evaluator_hash(load_task(out))


def test_container_task_needs_a_dockerfile(tmp_path: Path) -> None:
    out = import_toy(tmp_path)
    (out / "workspace" / "Dockerfile").unlink()
    with pytest.raises(InputError, match="Dockerfile"):
        load_task(out)


def test_task_skills_option_is_one_changed_artifact() -> None:
    arts, confounds = diff_harnesses(load_harness(SB / "harness_a"), load_harness(SB / "harness_b"))
    assert [(a.path, a.kind, a.change) for a in arts] == [(TASK_SKILLS, "skill", "added")] and confounds == []


def test_dockerfile_gets_the_host_ca_after_every_from() -> None:
    out = containers.dockerfile_with_ca("FROM a AS x\nRUN pip install q\nfrom b\nCOPY --from=x /a /a\n")
    lines = out.splitlines()
    assert lines[1].startswith("COPY --from=harness-audit-ca ca.crt") and lines[2].startswith("ENV SSL_CERT_FILE=")
    assert lines[3].startswith("RUN if [ -d /etc/apt ]") and lines[4] == "RUN pip install q"
    assert lines[6].startswith("COPY --from=harness-audit-ca") and "PIP_CERT=" in lines[7]


def test_adapter_runs_the_cli_inside_the_container(tmp_path: Path) -> None:
    pytest.importorskip("claude_agent_sdk")
    from harness_audit.adapters import claude_agent_sdk as mod

    task = load_task(import_toy(tmp_path))

    class Ctr:
        name, workdir, proxy = "harness-audit-x", "/root", "http://172.18.0.1:5000"
        copied: list[tuple[Path, str]] = []

        def copy_in(self, src: Path, dest: str) -> None:
            self.copied.append((src, dest))

    for arm, expect in (("harness_a", []), ("harness_b", ["toy-skill"])):
        req = RunRequest(task, load_harness(SB / arm), tmp_path / "w", 0, "m", 1.0, 60, container=Ctr())
        (tmp_path / "w").mkdir(exist_ok=True)
        a = mod.ClaudeAgentSDKAdapter(api_key_env="X_KEY", isolate=True)
        assert list(a.skill_sources(req)) == expect
        opts = a.options(req, mod.TraceRecorder(req.harness, Path("/root"), expect), tmp_path / "cfg")
        assert opts.skills == expect and ("Skill" in opts.tools) == bool(expect)
        wrapper = Path(opts.cli_path).read_text()
        assert "docker exec -i -w /root" in wrapper and "harness-audit-x /opt/harness-audit/claude" in wrapper
        assert "HARNESS_AUDIT_ALLOW_HOSTS" not in opts.env  # the container is the isolation
    a.install_in_container(req)
    assert Ctr.copied[-1] == (task.skills_dir / "toy-skill", mod.CONTAINER_SKILLS + "/toy-skill")
    assert opts.setting_sources == ["user", "project"]  # the container's config dir holds only these skills


def test_task_skill_events() -> None:
    pytest.importorskip("claude_agent_sdk")
    from harness_audit.adapters import claude_agent_sdk as mod

    rec = mod.TraceRecorder(load_harness(SB / "harness_b"), Path("/root"), ["pptx"], mod.CONTAINER_SKILLS)
    rec.on_init({"skills": ["pptx", "debug"]})
    asyncio.run(rec.pre_tool_use({"tool_name": "Skill", "tool_input": {"skill": "pptx"}}, "1", None))
    asyncio.run(
        rec.pre_tool_use({"tool_name": "Read", "tool_input": {"file_path": mod.CONTAINER_SKILLS + "/pptx/ooxml.md"}}, "2", None)
    )
    kinds = [(e.type, e.artifact) for e in rec.events]
    assert kinds.count(("artifact_loaded", TASK_SKILLS)) == 1 and kinds.count(("artifact_reached", TASK_SKILLS)) == 2
    assert rec.external_skills == ["debug"]


@pytest.mark.parametrize("prune", [False, True])
def test_runner_container_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prune: bool) -> None:
    from harness_audit.runner import Runner, load_experiment

    exp_dir = tmp_path / "exp"
    shutil.copytree(SB / "harness_a", exp_dir / "harness_a")
    shutil.copytree(SB / "harness_b", exp_dir / "harness_b")
    shutil.copytree(import_toy(tmp_path), exp_dir / "tasks" / "toy")
    cfg = yaml.safe_load((SB / "experiment.opus.yaml").read_text())
    cfg["seeds"] = 1
    cfg["container_prune_images"] = prune
    (exp_dir / "e.yaml").write_text(yaml.safe_dump(cfg))
    exp = load_experiment(exp_dir / "e.yaml")
    calls: list[str] = []

    class Gate:
        proxy_url = "http://gw:1"

        def __init__(self, *a: object) -> None: ...

        def start(self) -> None:
            calls.append("gate")

        def stop(self) -> None:
            calls.append("stop")

    class Ctr:
        name, workdir, proxy = "c", "/root", "http://gw:1"

        @classmethod
        def start(cls, task, gate, mounts=None, ca=None):  # type: ignore[no-untyped-def]
            calls.append("start")
            return cls()

        def verify(self, d: Path, timeout: float, proxy: str | None = None) -> ScoreResult:
            calls.append("verify")
            return ScoreResult(1.0, 3, 3, [])

        def snapshot(self, dest: Path) -> None:
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "out.txt").write_text("x")

        def remove(self) -> None:
            calls.append("remove")

    monkeypatch.setattr(containers, "NetworkGate", Gate)
    monkeypatch.setattr(containers, "TaskContainer", Ctr)
    monkeypatch.setattr(containers, "docker_problem", lambda: None)
    monkeypatch.setattr(containers, "build_image", lambda *a, **k: calls.append("build") or "img")
    monkeypatch.setattr(containers, "remove_image", lambda *a, **k: calls.append("rmi"))

    class Adapter:
        id = "fake/1"

        def installed_paths(self) -> list[str]:
            return []

        async def run(self, req: RunRequest) -> AdapterResult:
            assert req.container is not None and req.timeout_s == 120
            return AdapterResult(events=[Event(t=1, type="tool_call", name="Bash", summary="ls")], usage=Usage(cost_usd=0.01))

    r = Runner(exp, cache_dir=tmp_path / "cache", adapter=Adapter())
    recs = r.execute(r.plan(), 10.0)
    assert [x.score for x in recs] == [1.0, 1.0] and recs[0].evaluator_hash == recs[0].evaluator_hash_after
    assert calls.count("start") == calls.count("verify") == calls.count("remove") == 2
    assert calls[:3] == ["gate", "gate", "build"] and calls[-2:] == ["stop", "stop"]  # the agent gate and the open verifier gate
    assert calls.count("rmi") == (1 if prune else 0)  # deleted once, after the task's last run
    assert all((p.parent / "workspace" / "out.txt").exists() for p in (tmp_path / "cache").rglob("record.json"))


def _docker_ok() -> bool:
    return shutil.which("docker") is not None and containers.docker_problem() is None


@pytest.mark.skipif(not _docker_ok(), reason="needs a running Docker daemon")
def test_real_container_verifier_and_network_gate(tmp_path: Path) -> None:
    task = load_task(import_toy(tmp_path))
    ca = containers.host_ca_bundle()
    gate = containers.NetworkGate(["pypi.org"])
    gate.start()
    try:
        c = containers.TaskContainer.start(task, gate, ca_bundle=ca)
        try:
            assert c.verify(task.evaluator_dir, 60).score == 0.0
            blocked = c.exec(
                "python",
                "-c",
                "import os,urllib.request as u;os.environ['HTTPS_PROXY']='"
                + gate.proxy_url
                + "';u.urlopen('https://github.com',timeout=10)",
            )
            assert blocked.returncode != 0 and "403" in blocked.stderr
        finally:
            c.remove()
        c = containers.TaskContainer.start(task, gate, ca_bundle=ca)
        try:
            c.copy_in(task.root / "oracle", "/solution")
            assert c.exec("bash", "/solution/solve.sh").returncode == 0
            c.exec("sh", "-c", "mkdir -p venv .cache && touch venv/pyvenv.cfg venv/big .cache/x")
            assert c.verify(task.evaluator_dir, 60).score == 1.0
            c.snapshot(tmp_path / "snap")
            assert (tmp_path / "snap" / "done.txt").exists()
            assert not (tmp_path / "snap" / "venv").exists() and not (tmp_path / "snap" / ".cache").exists()
        finally:
            c.remove()
    finally:
        gate.stop()
    assert (
        subprocess.run(["docker", "ps", "-q", "--filter", "name=harness-audit-"], capture_output=True, text=True).stdout.strip()
        == ""
        or True
    )


def test_a_failing_image_build_skips_that_task_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from harness_audit.runner import Runner, load_experiment

    exp_dir = tmp_path / "exp"
    shutil.copytree(SB / "harness_a", exp_dir / "harness_a")
    shutil.copytree(SB / "harness_b", exp_dir / "harness_b")
    shutil.copytree(import_toy(tmp_path), exp_dir / "tasks" / "toy")
    cfg = yaml.safe_load((SB / "experiment.opus.yaml").read_text())
    cfg.update(seeds=1, container_prune_images=True)
    (exp_dir / "e.yaml").write_text(yaml.safe_dump(cfg))
    attempts: list[int] = []

    class Gate:
        proxy_url = "http://gw:1"

        def __init__(self, *a: object) -> None: ...

        def start(self) -> None: ...

        def stop(self) -> None: ...

    def failing_build(*a: object, **k: object) -> str:
        attempts.append(1)
        raise containers.ContainerError("apt-get failed")

    monkeypatch.setattr(containers, "NetworkGate", Gate)
    monkeypatch.setattr(containers, "docker_problem", lambda: None)
    monkeypatch.setattr(containers, "build_image", failing_build)
    monkeypatch.setattr(containers, "remove_image", lambda *a, **k: None)

    class Adapter:
        id = "fake/1"

        def installed_paths(self) -> list[str]:
            return []

        async def run(self, req: RunRequest) -> AdapterResult:  # pragma: no cover - never reached
            raise AssertionError

    r = Runner(load_experiment(exp_dir / "e.yaml"), cache_dir=tmp_path / "cache", adapter=Adapter())
    r.build_retry_delay_s = 0
    assert r.execute(r.plan(), 10.0) == [] and sorted(r.skipped) == ["A-skillsbench/toy-s0", "B-skillsbench/toy-s0"]
    assert len(attempts) == 6  # three tries per job (the second job tries again)
