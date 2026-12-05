"""Container tasks: build the task image, start it on a gated network, verify, snapshot, remove.

A container task (``TaskSpec.container`` set, ``workspace/Dockerfile`` present) runs in its own Docker
container, as SkillsBench and Terminal-Bench tasks do (Harbor layout). The lifecycle of one run:

1. ``build``: ``docker build`` of ``workspace/`` (cached by the task's content hash).
2. ``start``: the container runs ``sleep infinity`` on an **internal** Docker network, so it has no route
   out. The only address it can reach is the network's gateway, where :class:`NetworkGate` relays
   ``CONNECT`` requests to an allow-list of hosts (the model endpoint and package indexes). Nothing of the
   host is visible inside except read-only mounts the adapter asks for (the agent CLI).
3. The adapter runs the agent inside the container (``docker exec``).
4. ``verify``: every process the agent left is killed, ``conftest.py`` files outside the verifier are
   removed (Harbor's ``cleanup_conftests`` hardening), the evaluator directory is copied to
   ``/verifier`` (it was never in the container before), and ``/verifier/test.sh`` runs with an open
   gate as its proxy (verifiers install their test tools; the agent is no longer running). Its
   ``/logs/verifier/reward.txt`` is the score; ``ctrf.json``, when present, gives per-test results.
5. ``snapshot`` copies the working directory out for the record; ``remove`` deletes the container.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from .evaluator import CONTAINER_SCORER_VERSION, ScoreResult
from .tasks import Task

INTERNAL_NETWORK = "harness-audit-internal"
__all__ = [
    "CONTAINER_SCORER_VERSION",
    "NetworkGate",
    "TaskContainer",
    "build_image",
    "docker_problem",
    "host_ca_bundle",
    "host_proxy",
    "remove_image",
]
DEFAULT_ALLOW_HOSTS = ["api.anthropic.com", "pypi.org", "files.pythonhosted.org"]


class ContainerError(RuntimeError):
    pass


def docker(
    *args: str, timeout: float | None = None, check: bool = True, input: str | None = None
) -> subprocess.CompletedProcess[str]:
    try:
        proc = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, input=input, check=False)
    except FileNotFoundError as e:
        raise ContainerError("docker is not installed") from e
    if check and proc.returncode != 0:
        raise ContainerError(f"docker {' '.join(args[:3])}: {(proc.stderr or proc.stdout).strip()[-400:]}")
    return proc


def docker_problem() -> str | None:
    """None if the Docker daemon answers, else a short reason."""
    try:
        proc = docker("info", "--format", "{{.ServerVersion}}", check=False, timeout=30)
    except ContainerError as e:
        return str(e)
    except subprocess.TimeoutExpired:
        return "docker info timed out"
    return None if proc.returncode == 0 else (proc.stderr.strip()[-300:] or "docker daemon not reachable")


CA_VARS = ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS")
CA_IN_IMAGE = "/etc/ssl/certs/harness-audit-ca-bundle.crt"


def host_ca_bundle() -> Path | None:
    """The host's CA bundle, when the host sets one (e.g. behind a TLS-inspecting proxy), else None."""
    for v in CA_VARS:
        p = os.environ.get(v)
        if p and Path(p).is_file():
            return Path(p)
    return None


def image_tag(task: Task, ca_bundle: Path | None = None) -> str:
    slug = re.sub(r"[^a-z0-9_.-]+", "-", task.id.lower()).strip("-")
    h = task.task_hash.split(":", 1)[-1]
    if ca_bundle is not None:  # the injected layer (CA, apt settings) is part of the image: version it
        inject = hashlib.sha256(ca_bundle.read_bytes()).hexdigest() + dockerfile_with_ca("FROM x")
        h = hashlib.sha256((h + inject).encode()).hexdigest()
    return f"harness-audit-task/{slug}:{h[:16]}"


def dockerfile_with_ca(dockerfile: str) -> str:
    """Add the host CA bundle after every FROM line, and point the usual variables at it.

    Only certificate trust changes: on a host whose outbound HTTPS is inspected, ``pip install`` in a
    task's own Dockerfile (and in its verifier) would otherwise fail certificate checks.
    """
    env = " ".join(f"{v}={CA_IN_IMAGE}" for v in (*CA_VARS, "PIP_CERT", "CURL_CA_BUNDLE"))
    # apt reads neither variable: give it the bundle, and fetch Debian's mirror over HTTPS (through the
    # host proxy, which resolves names the host's own DNS may not). Retries and timeouts keep a stalled
    # mirror connection from hanging a build for an hour (seen with archive.ubuntu.com).
    apt = (
        "RUN if [ -d /etc/apt ]; then "
        f'echo \'Acquire::https::CaInfo "{CA_IN_IMAGE}"; Acquire::Retries "5"; '
        'Acquire::http::Timeout "60"; Acquire::https::Timeout "60";\' > /etc/apt/apt.conf.d/99harness-audit-ca; '
        "for f in /etc/apt/sources.list.d/debian.sources /etc/apt/sources.list; do "
        '[ -f "$f" ] && sed -i \'s|http://deb.debian.org|https://deb.debian.org|g\' "$f"; done; fi; true'
    )
    out = []
    for line in dockerfile.splitlines():
        out.append(line)
        if re.match(r"\s*FROM\s", line, re.I):
            out += [f"COPY --from=harness-audit-ca ca.crt {CA_IN_IMAGE}", f"ENV {env}", apt]
    return "\n".join(out) + "\n"


def host_proxy() -> str | None:
    """The host's own HTTP(S) proxy, if it uses one."""
    for v in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        if os.environ.get(v):
            return os.environ[v]
    return None


def proxy_args(proxy: str | None) -> list[str]:
    """Build on the host network through the host's proxy (the proxy is often bound to 127.0.0.1)."""
    if not proxy:
        return []
    out = ["--network", "host"]
    for v in ("HTTPS_PROXY", "https_proxy"):  # plain HTTP (apt) goes direct: such proxies often refuse it
        out += ["--build-arg", f"{v}={proxy}"]
    return out


def build_image(task: Task, timeout: float = 3600, ca_bundle: Path | None = None, proxy: str | None = None) -> str:
    tag = image_tag(task, ca_bundle)
    if docker("image", "inspect", tag, check=False).returncode == 0:
        return tag
    if ca_bundle is None:
        docker("build", "-q", "-t", tag, *proxy_args(proxy), str(task.workspace), timeout=timeout)
        return tag
    with tempfile.TemporaryDirectory(prefix="harness-audit-build-") as tmp:
        shutil.copy(ca_bundle, Path(tmp) / "ca.crt")
        df = Path(tmp) / "Dockerfile"
        df.write_text(dockerfile_with_ca((task.workspace / "Dockerfile").read_text(encoding="utf-8")), encoding="utf-8")
        docker(
            "build",
            "-q",
            "-t",
            tag,
            *proxy_args(proxy),
            "-f",
            str(df),
            "--build-context",
            f"harness-audit-ca={tmp}",
            str(task.workspace),
            timeout=timeout,
        )
    return tag


def remove_image(task: Task, ca_bundle: Path | None = None) -> None:
    """Delete a task image and unused build cache (for runs over more tasks than the disk holds images)."""
    docker("rmi", "-f", image_tag(task, ca_bundle), check=False)
    # All build cache, not only dangling entries: the cache of finished builds is what fills the disk
    # (19 GB after ~60 task images). Base images pulled into the image store are kept.
    docker("builder", "prune", "-af", check=False)


class NetworkGate:
    """An internal Docker network plus a gate on its gateway that allows CONNECT to listed hosts only."""

    def __init__(self, allow_hosts: list[str], upstream: str = "-") -> None:
        self.allow_hosts = allow_hosts
        self.upstream = upstream
        self.proc: subprocess.Popen[str] | None = None
        self.gateway: str | None = None
        self.port: int | None = None

    @property
    def proxy_url(self) -> str:
        if self.gateway is None or self.port is None:
            raise ContainerError("network gate not started")
        return f"http://{self.gateway}:{self.port}"

    def start(self) -> None:
        if self.proc is not None:
            return
        if docker("network", "inspect", INTERNAL_NETWORK, check=False).returncode != 0:
            docker("network", "create", "--internal", INTERNAL_NETWORK)
        self.gateway = docker("network", "inspect", INTERNAL_NETWORK, "-f", "{{(index .IPAM.Config 0).Gateway}}").stdout.strip()
        script = Path(__file__).with_name("adapters") / "netfilter.py"
        self.proc = subprocess.Popen(
            [sys.executable, "-I", str(script), "serve-tcp", self.gateway, "0", ",".join(self.allow_hosts), self.upstream],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        line = self.proc.stdout.readline() if self.proc.stdout else ""
        m = re.match(r"listening \S+:(\d+)", line)
        if not m:
            self.stop()
            raise ContainerError(f"network gate did not start: {line!r}")
        self.port = int(m.group(1))

    def stop(self) -> None:
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait()
            self.proc = None


@dataclass
class TaskContainer:
    name: str
    image: str
    workdir: str
    proxy: str

    @classmethod
    def start(
        cls, task: Task, gate: NetworkGate, mounts: dict[str, str] | None = None, ca_bundle: Path | None = None
    ) -> TaskContainer:
        spec = task.spec.container
        if spec is None:
            raise ContainerError(f"{task.id} is not a container task")
        image = build_image(task, ca_bundle=ca_bundle, proxy=host_proxy())
        name = f"harness-audit-{uuid.uuid4().hex[:12]}"
        args = ["run", "-d", "--name", name, "--network", INTERNAL_NETWORK, "--label", "harness-audit=1"]
        if os.environ.get("HARNESS_AUDIT_EXPERIMENT_ID"):  # lets the UI's Stop button remove this run's containers
            args += ["--label", f"harness-audit.experiment={os.environ['HARNESS_AUDIT_EXPERIMENT_ID']}"]
        cpus = min(spec.cpus, float(os.cpu_count() or 1))  # a task may ask for more CPUs than the host has
        args += ["--cpus", str(cpus), "--memory", f"{spec.memory_mb}m", "--entrypoint", "sleep"]
        for host, inside in (mounts or {}).items():
            args += ["-v", f"{host}:{inside}:ro"]
        docker(*args, image, "infinity")
        workdir = docker("image", "inspect", image, "-f", "{{.Config.WorkingDir}}").stdout.strip() or "/root"
        return cls(name=name, image=image, workdir=workdir, proxy=gate.proxy_url)

    def exec(
        self, *cmd: str, timeout: float | None = None, workdir: str | None = None, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        flags = [x for k, v in (env or {}).items() for x in ("-e", f"{k}={v}")]
        return docker("exec", "-w", workdir or self.workdir, *flags, self.name, *cmd, timeout=timeout, check=False)

    def copy_in(self, src: Path, dest: str) -> None:
        """Copy the contents of directory ``src`` to ``dest`` inside the container."""
        self.exec("mkdir", "-p", dest, workdir="/")
        docker("cp", f"{src}/.", f"{self.name}:{dest}")

    def verify(self, evaluator_dir: Path, timeout: float, proxy: str | None = None) -> ScoreResult:
        """Score the container with the task's verifier; ``proxy`` (an open gate) lets it install test tools."""
        self.exec("sh", "-c", "kill -9 -1 2>/dev/null; true", workdir="/")
        self.exec(
            "sh",
            "-c",
            "find / -xdev -name conftest.py -not -path '/verifier/*' -not -path '/proc/*' -delete 2>/dev/null; true",
            workdir="/",
        )
        self.exec("rm", "-rf", "/verifier", "/logs/verifier", workdir="/")
        self.copy_in(evaluator_dir, "/verifier")
        self.exec("mkdir", "-p", "/logs/verifier", workdir="/")
        env = {k: proxy for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy")} if proxy else {}
        try:
            run = self.exec("bash", "/verifier/test.sh", timeout=timeout, env=env)
        except subprocess.TimeoutExpired:
            return ScoreResult(0.0, 0, 0, [], error=f"verifier timed out after {timeout}s")
        reward = self.exec("cat", "/logs/verifier/reward.txt", workdir="/")
        ctrf = self.exec("cat", "/logs/verifier/ctrf.json", workdir="/")
        passed = total = 0
        failures: list[dict[str, str]] = []
        if ctrf.returncode == 0:
            try:
                tests = json.loads(ctrf.stdout)["results"]["tests"]
                total = len(tests)
                passed = sum(t.get("status") == "passed" for t in tests)
                failures = [
                    {"test": str(t.get("name")), "error": str(t.get("message") or t.get("trace") or t.get("status"))[:200]}
                    for t in tests
                    if t.get("status") != "passed"
                ][:20]
            except (ValueError, KeyError, TypeError):
                pass
        if reward.returncode != 0:
            tail = (run.stdout + run.stderr).strip()[-300:]
            return ScoreResult(0.0, passed, total, failures, error=f"verifier wrote no reward: {tail}")
        try:
            score = float(reward.stdout.strip().split()[0])
        except (ValueError, IndexError):
            return ScoreResult(0.0, passed, total, failures, error=f"unreadable reward {reward.stdout[:50]!r}")
        return ScoreResult(score, passed, total, failures)

    def snapshot(self, dest: Path, exclude: tuple[str, ...] = (".claude", ".cache", ".local", "node_modules")) -> None:
        """Copy the working directory out for the record, without caches and virtual environments
        (agents create them with pip; a single run's copy reached 1.5 GB before they were left out)."""
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        args = ["tar", "-C", self.workdir, "-cf", "-", "--exclude-tag-all=pyvenv.cfg"]
        args += [f"--exclude=./{name}" for name in exclude] + [f"--exclude=*/{name}" for name in exclude] + ["."]
        src = subprocess.Popen(["docker", "exec", self.name, *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        subprocess.run(["tar", "-C", str(dest), "-xf", "-"], stdin=src.stdout, capture_output=True, check=False)
        if src.stdout:
            src.stdout.close()
        src.wait()

    def remove(self) -> None:
        docker("rm", "-f", self.name, check=False)
