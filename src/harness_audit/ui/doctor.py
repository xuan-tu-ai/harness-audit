"""Checks that this machine is ready to run experiments, each with a short fix.

Results carry an ``id`` the UI translates, plus an English ``message`` and ``fix`` as fallback. Secrets are
never read: an API key check reports only whether the variable is set.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .. import __version__
from .presets import KEY_VARS


def _check(id: str, status: str, message: str, fix: str = "", **params: Any) -> dict[str, Any]:
    return {"id": id, "status": status, "message": message, "fix": fix, "params": params}


def _run(cmd: list[str], timeout: float = 10) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return p.returncode, (p.stdout or p.stderr).strip()


def run_checks(home: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    v = sys.version_info
    out.append(
        _check(
            "python",
            "ok" if v >= (3, 10) else "fail",
            f"Python {v.major}.{v.minor}.{v.micro}, harness-audit {__version__}",
            "Install Python 3.10 or newer.",
            version=f"{v.major}.{v.minor}.{v.micro}",
        )
    )
    try:
        import claude_agent_sdk

        out.append(_check("sdk", "ok", f"claude-agent-sdk {claude_agent_sdk.__version__}", version=claude_agent_sdk.__version__))
    except ImportError:
        out.append(
            _check(
                "sdk",
                "fail",
                "claude-agent-sdk is not installed, so Claude Code runs are unavailable.",
                "pipx install 'harness-audit[claude]'   (or: pip install claude-agent-sdk)",
            )
        )
    cli = shutil.which("claude")
    if cli:
        rc, text = _run([cli, "--version"])
        out.append(_check("claude_cli", "ok" if rc == 0 else "warn", f"Claude Code CLI: {text or cli}", version=text))
    else:
        out.append(
            _check(
                "claude_cli",
                "warn",
                "No `claude` command on PATH. The SDK uses its bundled CLI; container tasks need `claude` on the host.",
                "npm install -g @anthropic-ai/claude-code",
            )
        )
    keys = {k: bool(os.environ.get(k)) for k in KEY_VARS}
    if any(keys.values()):
        out.append(_check("api_key", "ok", "API key variables set: " + ", ".join(k for k, ok in keys.items() if ok), keys=keys))
    else:
        out.append(
            _check(
                "api_key",
                "fail",
                "No API key variable is set (checked " + ", ".join(KEY_VARS) + ").",
                "export ANTHROPIC_API_KEY=...   in the shell that starts `harness-audit ui`, then restart it.",
                keys=keys,
            )
        )
    if shutil.which("docker"):
        rc, text = _run(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=20)
        out.append(
            _check(
                "docker",
                "ok" if rc == 0 else "warn",
                f"Docker {text}" if rc == 0 else "Docker is installed but its daemon is not running.",
                "" if rc == 0 else "Start Docker Desktop, or run `sudo systemctl start docker`.",
            )
        )
    else:
        out.append(
            _check(
                "docker",
                "warn",
                "Docker is not installed: SkillsBench tasks need it; the other task sets do not.",
                "Install Docker: https://docs.docker.com/get-docker/",
            )
        )
    out.append(
        _check(
            "git",
            "ok" if shutil.which("git") else "warn",
            "git found" if shutil.which("git") else "git is not installed (needed to download SkillsBench).",
            "" if shutil.which("git") else "Install git.",
        )
    )
    home.mkdir(parents=True, exist_ok=True)
    free_gb = shutil.disk_usage(home).free / 1e9
    out.append(
        _check(
            "disk",
            "ok" if free_gb >= 20 else "warn" if free_gb >= 5 else "fail",
            f"{free_gb:.0f} GB free at {home}",
            "" if free_gb >= 20 else "SkillsBench images need 5-20 GB; free some space or use a smaller task set.",
            free_gb=round(free_gb, 1),
            path=str(home),
        )
    )
    return out
