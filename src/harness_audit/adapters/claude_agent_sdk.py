"""Claude Agent SDK adapter (``pip install harness-audit[claude]``).

API used (checked against claude-agent-sdk 0.2.178 source and docs):

- ``query(prompt=..., options=ClaudeAgentOptions(...))`` yields ``SystemMessage``,
  ``AssistantMessage`` and finally ``ResultMessage`` (``total_cost_usd``, ``usage``,
  ``num_turns``, ``duration_ms``, ``subtype``). ``query()`` streams internally, so hooks work.
- ``hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[cb])]}``; ``cb(input, tool_use_id, ctx)``
  receives ``tool_name`` / ``tool_input`` and returns ``{}`` to allow. ``PostToolUse`` and
  ``PostToolUseFailure`` hooks, and ``ToolResultBlock.is_error`` in ``UserMessage`` content, give each
  call's outcome (recorded as ``ok``; failure from any source wins).
- Skills are ``<cwd>/.claude/skills/<name>/SKILL.md``, discovered through ``setting_sources``;
  ``skills=[...]`` filters what the model may invoke; the ``init`` system message lists loaded
  skills in ``data["skills"]``. We pass ``setting_sources=["project"]`` so the host's user
  settings and personal skills are never loaded into a scored run.
- ``max_budget_usd`` caps one query; ``permission_mode="dontAsk"`` denies anything not in
  ``allowed_tools``.

Credentials and isolation: ``ANTHROPIC_API_KEY`` is read by the SDK's CLI subprocess from the
environment; this module only checks that it is set and never logs or stores it. Every other
inherited ``CLAUDE_*`` / ``ANTHROPIC_*`` variable is blanked for the subprocess (the SDK merges
``options.env`` over ``os.environ``), each run gets an empty ``CLAUDE_CONFIG_DIR``, and a run is
aborted before any model call if the CLI's ``init`` message reports an ``apiKeySource`` other than
``ANTHROPIC_API_KEY`` (so a host login or gateway is never billed by accident). Variables listed in
``HARNESS_AUDIT_PASS_ENV`` (comma-separated) are passed through unchanged.

Gateways: with ``adapter_options.base_url`` (an Anthropic-compatible endpoint such as Token Harbor's
``https://tokenharbor.ai``), the CLI is pointed there with ``ANTHROPIC_BASE_URL``, the key is read
from ``api_key_env`` and handed to the CLI as ``ANTHROPIC_API_KEY``, the CLI's background model is
set to the run's model (``small_model`` overrides it) so no other model is called, and
non-essential traffic is turned off. The SDK prices unknown models with a guessed rate, so on a
gateway the run's cost is recomputed per model from the experiment's ``pricing`` table and the SDK's
figure is kept as ``sdk_cost_estimate_usd``. ``sdk_max_budget_usd`` sets the SDK's own per-query cap
(in its estimated dollars), apart from the runner's reservation.

Isolation: with ``isolate: true`` the CLI is started through ``isolate.sh`` in new mount and PID
namespaces where /home, /root, /tmp and /var/tmp are empty except for the run's working directory and
config directory. Claude Code's Bash can otherwise read any file on the machine, including the hidden
tests (seen in a real run: ``grep -r`` over ``/`` found them). ``claude_bin`` names the CLI to run
inside (default: ``claude`` on PATH; it must live outside the hidden directories). The namespace has
no network except a gate (``netfilter.py``) to ``allow_hosts`` (default: the ``base_url`` host, or
``api.anthropic.com``): seen in a real run, an agent downloaded the benchmark's upstream tests with
``curl``.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..cost import cost_from_usage
from ..harness import TASK_SKILLS, Harness
from ..schema import Event, Usage
from .base import AdapterResult, FatalAdapterError, RunRequest

SUMMARY_MAX = 160
MAX_BUFFER_BYTES = 64 * 1024 * 1024
BASH_SUMMARY_MAX = 4000
"""Shell commands are kept longer: agents often chain several rubric steps (write a file, run its tests)
into one command, and a 160-character cut hid the later steps from the adherence grader."""
SKILLS_DIR = Path(".claude") / "skills"
API_KEY_VAR = "ANTHROPIC_API_KEY"
SCRUB_PREFIXES = ("CLAUDE_", "ANTHROPIC_")
SCRUB_NAMES = {"MAX_THINKING_TOKENS"}
CREDENTIAL_NAME = re.compile(r"(?i)(^|_)(API_?KEY|KEY|TOKEN|SECRET|PASSWORD|CREDENTIALS?)(_|$)")
SYNTHETIC = "<synthetic>"  # model id of messages the CLI writes itself (e.g. an API error), not a model
FATAL_API = re.compile(r"API Error: (401|402|403)\b")
ISOLATE_SCRIPT = Path(__file__).with_name("isolate.sh")
CONTAINER_CLI = "/opt/harness-audit/claude"
CONTAINER_CONFIG_DIR = "/tmp/harness-audit-claude-config"
CONTAINER_SKILLS = CONTAINER_CONFIG_DIR + "/skills"
CONTAINER_WRAPPER = """#!/bin/sh
# Run the Claude CLI inside a task container (written by harness-audit for one run).
# Variables are passed by name, so no value (the API key included) is written to this file.
set -eu
args=""
for v in $(env | sed -n 's/^\\(\\(CLAUDE\\|ANTHROPIC\\|DISABLE\\)_[A-Za-z0-9_]*\\)=.*/\\1/p'); do
  [ "$v" = CLAUDE_CONFIG_DIR ] || args="$args -e $v"
done
exec docker exec -i -w {workdir} $args \\
  -e CLAUDE_CONFIG_DIR={config_dir} -e HTTPS_PROXY={proxy} -e https_proxy={proxy} \\
  -e HTTP_PROXY={proxy} -e http_proxy={proxy} -e NO_PROXY= -e no_proxy= \\
  {container} {cli} "$@"
"""


def container_wrapper(container: str, workdir: str, proxy: str) -> str:
    """Shell script the SDK starts as its CLI: ``docker exec`` of the mounted CLI inside the container."""
    import shlex

    return CONTAINER_WRAPPER.format(
        container=shlex.quote(container),
        workdir=shlex.quote(workdir),
        proxy=shlex.quote(proxy),
        config_dir=CONTAINER_CONFIG_DIR,
        cli=CONTAINER_CLI,
    )


HIDDEN_DIRS = ("/home", "/root", "/tmp", "/var/tmp")
CA_VARS = ("NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE")


def _hidden(path: str) -> bool:
    return any(path == d or path.startswith(d + "/") for d in HIDDEN_DIRS)


def isolation_env(claude_bin: str, allow_hosts: list[str], environ: dict[str, str] | None = None) -> dict[str, str]:
    """Variables for isolate.sh: the CLI, the hosts the run may reach, and CA bundles to copy back in."""
    environ = dict(os.environ) if environ is None else environ
    keep = sorted({environ[v] for v in CA_VARS if environ.get(v) and _hidden(environ[v])})
    return {
        "HARNESS_AUDIT_CLAUDE_BIN": claude_bin,
        "HARNESS_AUDIT_ALLOW_HOSTS": ",".join(allow_hosts),
        "HARNESS_AUDIT_KEEP_FILES": ":".join(keep),
    }


def gateway_env(base_url: str, key: str, model: str, small_model: str | None = None) -> dict[str, str]:
    """Overrides that send every CLI model call to an Anthropic-compatible gateway."""
    small = small_model or model
    return {
        "ANTHROPIC_BASE_URL": base_url.rstrip("/"),
        API_KEY_VAR: key,
        "ANTHROPIC_SMALL_FAST_MODEL": small,
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": small,
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    }


def gateway_cost(result: Any, fallback_model: str) -> tuple[float | None, list[str]]:
    """Cost from token counts and the registered prices, per model in ``model_usage``; and unpriced models."""
    mu = getattr(result, "model_usage", None) or {}
    total, missing = 0.0, []
    if not mu:
        u = dict(getattr(result, "usage", None) or {})
        mu = {
            fallback_model: {
                "inputTokens": u.get("input_tokens"),
                "outputTokens": u.get("output_tokens"),
                "cacheReadInputTokens": u.get("cache_read_input_tokens"),
                "cacheCreationInputTokens": u.get("cache_creation_input_tokens"),
            }
        }
    for model, m in mu.items():
        name = (m or {}).get("canonicalModel") or model
        usage = Usage(
            input_tokens=m.get("inputTokens"),
            output_tokens=m.get("outputTokens"),
            cache_read_input_tokens=m.get("cacheReadInputTokens"),
            cache_creation_input_tokens=m.get("cacheCreationInputTokens"),
        )
        try:
            total += cost_from_usage(name, usage)
        except KeyError:
            missing.append(name)
    return (None if missing else round(total, 6)), missing


def child_env(config_dir: Path, environ: dict[str, str] | None = None) -> dict[str, str]:
    """Overrides for the CLI subprocess: blank inherited Claude/Anthropic settings except the API key.

    Other credentials of the host (GitHub, cloud, gateway keys) and settings that change how the CLI
    thinks are blanked too: the agent under test runs commands with this environment, and whatever it
    prints is sent to the model.
    """
    environ = dict(os.environ) if environ is None else environ
    keep = {API_KEY_VAR} | {k.strip() for k in environ.get("HARNESS_AUDIT_PASS_ENV", "").split(",") if k.strip()}
    env = {
        k: ""
        for k in environ
        if k not in keep
        and not k.startswith("GIT_CONFIG_")  # GIT_CONFIG_KEY_<n> names git settings, not a credential
        and (k.startswith(SCRUB_PREFIXES) or k in SCRUB_NAMES or CREDENTIAL_NAME.search(k))
    }
    env["CLAUDE_CONFIG_DIR"] = str(config_dir)
    return env


def _args_hash(tool_input: Any) -> str:
    try:
        blob = json.dumps(tool_input, sort_keys=True, default=str).encode()
    except (TypeError, ValueError):
        blob = repr(tool_input).encode()
    return "sha256:" + hashlib.sha256(blob).hexdigest()


def _rel(path: str, workdir: Path) -> str:
    try:
        return Path(path).resolve().relative_to(workdir.resolve()).as_posix()
    except (ValueError, OSError):
        return Path(path).name


def summarize(tool_name: str, tool_input: dict[str, Any], workdir: Path) -> str:
    """Short description of a tool call: the shell command (up to BASH_SUMMARY_MAX, so it can include a
    heredoc's text), or the path or pattern; never file contents written with Write/Edit."""
    if not isinstance(tool_input, dict):
        return ""
    if tool_name == "Bash":
        s = str(tool_input.get("command", ""))
    elif tool_name in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit"):
        s = _rel(str(tool_input.get("file_path") or tool_input.get("notebook_path") or ""), workdir)
    elif tool_name in ("Glob", "Grep"):
        s = str(tool_input.get("pattern", ""))
    elif tool_name == "Skill":
        s = str(_skill_name(tool_input) or "")
    else:
        s = ""
    s = " ".join(s.split())
    return s[: BASH_SUMMARY_MAX if tool_name == "Bash" else SUMMARY_MAX]


def _skill_name(tool_input: dict[str, Any]) -> str | None:
    for key in ("skill", "name", "command"):
        v = tool_input.get(key)
        if isinstance(v, str) and v:
            return v.strip().lstrip("/").split()[0]
    return None


class TraceRecorder:
    """Turns SDK messages and hook calls into harness-audit events."""

    def __init__(
        self, harness: Harness, workdir: Path, task_skills: list[str] | None = None, skills_root: str | None = None
    ) -> None:
        self.harness = harness
        self.workdir = workdir
        self.task_skills = list(task_skills or [])
        self.skills_root = skills_root  # absolute directory the skills were installed in, if not <workdir>/.claude/skills
        self.t0 = time.monotonic()
        self.events: list[Event] = []
        self.tool_calls = 0
        self.loaded_skills: list[str] = []
        self.external_skills: list[str] = []
        self._calls: dict[str, Event] = {}
        self.effort_levels: set[str] = set()
        self.main_models: list[str] = []
        self._message_ids: set[str] = set()
        self._usage_by_message: dict[str, tuple[str, dict[str, Any]]] = {}
        self._anonymous_messages = 0
        self.runtime: str | None = None

    def _t(self) -> float:
        return round(time.monotonic() - self.t0, 3)

    def on_start(self) -> None:
        if self.harness.system_prompt is not None and self.harness.config.system_prompt_file:
            path = self.harness.config.system_prompt_file
            self.events.append(
                Event(
                    t=0.0,
                    type="artifact_loaded",
                    artifact=path,
                    hash=self.harness.files.get(path),
                    evidence="passed as the system prompt",
                )
            )

    def on_init(self, data: dict[str, Any]) -> None:
        """Record which skills the CLI reports as loaded for this session, and the runtime version."""
        if data.get("claude_code_version"):
            self.runtime = f"claude-code/{data['claude_code_version']}"
        for name in data.get("skills") or []:
            name = str(name)
            if name in self.task_skills and name not in self.harness.skills:
                self.loaded_skills.append(name)
                self.events.append(
                    Event(
                        t=self._t(), type="artifact_loaded", artifact=TASK_SKILLS, evidence=f"task skill listed at init: {name}"
                    )
                )
                continue
            if name in self.harness.skills:
                path = self.harness.skill_path(name)
                self.loaded_skills.append(name)
                self.events.append(
                    Event(
                        t=self._t(),
                        type="artifact_loaded",
                        artifact=path,
                        hash=self.harness.files.get(path),
                        evidence="listed in the session init message",
                    )
                )
            else:
                self.external_skills.append(name)

    async def pre_tool_use(self, input_data: dict[str, Any], tool_use_id: str | None, context: Any) -> dict[str, Any]:
        """PreToolUse hook: record the call and any reached artifact; never blocks."""
        try:
            name = str(input_data.get("tool_name", ""))
            tool_input = input_data.get("tool_input") or {}
            effort = input_data.get("effort")
            if isinstance(effort, dict) and effort.get("level"):
                self.effort_levels.add(str(effort["level"]))
            self.tool_calls += 1
            t = self._t()
            ev = Event(
                t=t,
                type="tool_call",
                name=name,
                args_hash=_args_hash(tool_input),
                summary=summarize(name, tool_input, self.workdir),
            )
            self.events.append(ev)
            tid = tool_use_id or input_data.get("tool_use_id")
            if tid:
                self._calls[str(tid)] = ev
            reached = self._reached(name, tool_input)
            if reached:
                path, evidence = reached
                self.events.append(
                    Event(t=t, type="artifact_reached", artifact=path, hash=self.harness.files.get(path), evidence=evidence)
                )
        except Exception:  # noqa: BLE001 - tracing must never break the run
            pass
        return {}

    def set_outcome(self, tool_use_id: str | None, ok: bool) -> None:
        """Record whether a call succeeded; a failure signal from any source wins over success."""
        ev = self._calls.get(str(tool_use_id)) if tool_use_id else None
        if ev is None:
            return
        if not ok:
            ev.ok = False
        elif ev.ok is None:
            ev.ok = True

    async def post_tool_use(self, input_data: dict[str, Any], tool_use_id: str | None, context: Any) -> dict[str, Any]:
        """PostToolUse hook: the call returned (its result may still be an error, see ``on_tool_result``)."""
        with contextlib.suppress(Exception):  # tracing must never break the run
            self.set_outcome(tool_use_id or input_data.get("tool_use_id"), True)
        return {}

    async def post_tool_use_failure(self, input_data: dict[str, Any], tool_use_id: str | None, context: Any) -> dict[str, Any]:
        """PostToolUseFailure hook: the call failed."""
        with contextlib.suppress(Exception):  # tracing must never break the run
            self.set_outcome(tool_use_id or input_data.get("tool_use_id"), False)
        return {}

    def on_assistant(self, model: str | None, message_id: str | None, parent_tool_use_id: str | None, usage: Any = None) -> None:
        """One assistant message: counts model requests (sub-agents included) and the served model id."""
        if message_id:
            self._message_ids.add(message_id)
            if isinstance(usage, dict) and model and model != SYNTHETIC:
                self._usage_by_message[message_id] = (model, usage)  # one API response may span several messages
        else:
            self._anonymous_messages += 1
        if model and model != SYNTHETIC and parent_tool_use_id is None and model not in self.main_models:
            self.main_models.append(model)

    @property
    def model_calls(self) -> int | None:
        n = len(self._message_ids) + self._anonymous_messages
        return n or None

    def on_tool_result(self, tool_use_id: str, is_error: bool | None) -> None:
        """A tool result block in the message stream; ``is_error`` marks a failed call (e.g. non-zero exit)."""
        if is_error is not None:
            self.set_outcome(tool_use_id, not is_error)

    def _reached(self, name: str, tool_input: dict[str, Any]) -> tuple[str, str] | None:
        if name == "Skill":
            skill = _skill_name(tool_input)
            if skill in self.harness.skills:
                return self.harness.skill_path(skill), f"Skill tool invoked: {skill}"
            if skill in self.task_skills:
                return TASK_SKILLS, f"Skill tool invoked: {skill}"
            return None
        if name == "Read":
            path = str(tool_input.get("file_path", ""))
            rel = _rel(path, self.workdir)
            prefix = SKILLS_DIR.as_posix() + "/"
            if self.skills_root and path.startswith(self.skills_root.rstrip("/") + "/"):
                rel, prefix = path, self.skills_root.rstrip("/") + "/"
            if rel.startswith(prefix):
                inner = rel[len(prefix) :]
                skill = inner.split("/", 1)[0]
                if skill in self.harness.skills:
                    return f"{self.harness.config.skills_dir}/{inner}", "skill file read with the Read tool"
                if skill in self.task_skills:
                    return TASK_SKILLS, f"task skill file read with the Read tool: {inner}"
        return None


def partial_usage(rec: TraceRecorder, tool_calls: int, wall_s: float) -> Usage:
    """Usage summed from per-message usage, for a run cut off before its result (timeout, error).

    Without it, such a run has no cost, and the budget guard charges it the full per-run cap.
    """
    keys = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    totals = dict.fromkeys(keys, 0)
    cost: float | None = 0.0
    for model, u in rec._usage_by_message.values():
        part = Usage(**{k: int(u.get(k) or 0) for k in keys})
        for k in keys:
            totals[k] += getattr(part, k) or 0
        try:
            cost = None if cost is None else cost + cost_from_usage(model, part)
        except KeyError:
            cost = None
    seen = bool(rec._usage_by_message)
    return Usage(
        **({k: v for k, v in totals.items()} if seen else {}),
        cost_usd=round(cost, 6) if seen and cost is not None else None,
        tool_calls=tool_calls,
        wall_s=round(wall_s, 3),
        model_calls=rec.model_calls,
        attempts=1,
    )


def result_usage(msg: Any, model: str, tool_calls: int, wall_s: float, model_calls: int | None = None) -> Usage:
    """Build Usage from a ResultMessage (its cost is the SDK's client-side estimate)."""
    u = dict(getattr(msg, "usage", None) or {})
    usage = Usage(
        input_tokens=u.get("input_tokens"),
        output_tokens=u.get("output_tokens"),
        cache_read_input_tokens=u.get("cache_read_input_tokens"),
        cache_creation_input_tokens=u.get("cache_creation_input_tokens"),
        cost_usd=getattr(msg, "total_cost_usd", None),
        wall_s=round(wall_s, 3),
        tool_calls=tool_calls,
        num_turns=getattr(msg, "num_turns", None),
        model_calls=model_calls,
        attempts=1,
    )
    if not usage.cost_usd:
        try:
            usage.cost_usd = round(cost_from_usage(model, usage), 6)
        except KeyError:
            usage.cost_usd = None
    return usage


def served_models(rec: TraceRecorder, result: Any) -> list[str] | None:
    """Exact model ids that served the main loop; falls back to the result's per-model usage keys."""
    if rec.main_models:
        return list(rec.main_models)
    mu = getattr(result, "model_usage", None) or {}
    return sorted(mu) or None


def decoding_of(cfg: Any, rec: TraceRecorder) -> dict[str, Any]:
    """Generation settings in effect. The SDK exposes effort and thinking; sampling stays at the runtime default."""
    return {
        "effort": cfg.effort or "runtime default",
        "effort_in_effect": sorted(rec.effort_levels) or None,
        "thinking": cfg.thinking or "runtime default",
        "temperature": "runtime default (not settable through the SDK)",
        "max_turns": cfg.max_turns,
        "fallback_model": None,
    }


def status_of(msg: Any) -> str:
    sub = getattr(msg, "subtype", "") or ""
    if sub == "error_max_budget_usd":
        return "budget_exceeded"
    if sub == "error_max_turns":
        return "max_turns"
    if getattr(msg, "is_error", False) or sub != "success":
        return "error"
    return "ok"


class ClaudeAgentSDKAdapter:
    """Runs a task with ``claude_agent_sdk.query`` and records activation events via hooks."""

    id = "claude_agent_sdk/3"  # unchanged by max_buffer_size: runs that worked are the same runs

    def __init__(
        self,
        base_url: str | None = None,
        api_key_env: str = API_KEY_VAR,
        small_model: str | None = None,
        sdk_max_budget_usd: float | None = None,
        isolate: bool = False,
        claude_bin: str | None = None,
        allow_hosts: list[str] | None = None,
    ) -> None:
        self.isolate = isolate
        if allow_hosts is None:
            allow_hosts = [urlsplit(base_url).hostname or ""] if base_url else ["api.anthropic.com"]
        self.allow_hosts = [h for h in allow_hosts if h]
        self.claude_bin = claude_bin
        self.base_url = base_url
        self.api_key_env = api_key_env
        self.small_model = small_model
        self.sdk_max_budget_usd = sdk_max_budget_usd

    def installed_paths(self) -> list[str]:
        return [".claude"]

    def preflight(self) -> None:
        """Fail before any run if the SDK or the API key is missing."""
        try:
            import claude_agent_sdk  # noqa: F401
        except ImportError as e:
            raise FatalAdapterError("claude-agent-sdk is not installed: pip install 'harness-audit[claude]'") from e
        if not os.environ.get(self.api_key_env):
            raise FatalAdapterError(f"{self.api_key_env} is not set; harness-audit only runs the Claude API with an API key")
        if self.isolate:
            self._isolation_bin()
            probe = subprocess.run(
                ["unshare", "--mount", "--pid", "--net", "--fork", "true"], capture_output=True, text=True, check=False
            )
            if probe.returncode != 0:
                raise FatalAdapterError(f"isolate: cannot create mount/PID namespaces: {probe.stderr.strip()[:200]}")

    def _isolation_bin(self) -> str:
        found = self.claude_bin or shutil.which("claude")
        if not found:
            raise FatalAdapterError("isolate: no `claude` CLI on PATH; set adapter_options.claude_bin")
        real = os.path.realpath(found)
        if _hidden(real):
            raise FatalAdapterError(f"isolate: the CLI at {real} is under a directory hidden from the agent")
        return found

    def container_mounts(self) -> dict[str, str]:
        """Read-only mounts a container task needs: the Claude CLI (a self-contained binary)."""
        found = self.claude_bin or shutil.which("claude")
        if not found:
            raise FatalAdapterError("container tasks: no `claude` CLI on PATH; set adapter_options.claude_bin")
        return {os.path.realpath(found): CONTAINER_CLI}

    @staticmethod
    def skill_sources(req: RunRequest) -> dict[str, Path]:
        """Skill name -> source directory: the harness's skills, plus the task's own if the harness asks."""
        h = req.harness
        out = {name: h.root / h.config.skills_dir / name for name in h.skills}
        if h.config.task_skills:
            for name in req.task.skill_names:
                out.setdefault(name, req.task.skills_dir / name)
        return out

    def install_in_container(self, req: RunRequest) -> None:
        """Skills go to the run's own config dir as user skills: when the working directory is the home
        directory (/root in most task images), the CLI does not load <cwd>/.claude/skills as project skills."""
        ctr = req.container
        for name, src in self.skill_sources(req).items():
            ctr.copy_in(src, f"{CONTAINER_SKILLS}/{name}")

    def install(self, harness: Harness, workdir: Path) -> None:
        """Copy the harness's skills into the workdir where the CLI discovers project skills."""
        for name in harness.skills:
            src = harness.root / harness.config.skills_dir / name
            dst = workdir / SKILLS_DIR / name
            shutil.copytree(src, dst, dirs_exist_ok=True)

    def options(self, req: RunRequest, recorder: TraceRecorder, config_dir: Path | None = None) -> Any:
        from claude_agent_sdk import ClaudeAgentOptions, HookMatcher

        h = req.harness
        cfg = h.config
        tools = list(cfg.allowed_tools)
        skills = list(self.skill_sources(req)) if req.container is not None else list(h.skills)
        if skills and "Skill" not in tools:
            tools.append("Skill")
        if cfg.use_claude_code_preset:
            system_prompt: Any = {"type": "preset", "preset": "claude_code"}
            if h.system_prompt:
                system_prompt["append"] = h.system_prompt
        else:
            system_prompt = h.system_prompt
        kwargs: dict[str, Any] = dict(
            system_prompt=system_prompt,
            tools=tools,
            allowed_tools=tools,
            permission_mode="dontAsk",
            # In a container the config dir is fresh and holds only the installed skills, so user settings
            # are safe to load; on the host they are the person's own and stay out.
            setting_sources=["user", "project"] if req.container is not None else ["project"],
            skills=skills,
            cwd=str(req.workdir),
            model=req.model,
            max_turns=cfg.max_turns,
            # Tool results (a long file read, a big command output) can exceed the SDK's 1 MB default for one
            # stream message; the run then dies with "JSON message exceeded maximum buffer size".
            max_buffer_size=MAX_BUFFER_BYTES,
            max_budget_usd=self.sdk_max_budget_usd if self.sdk_max_budget_usd is not None else req.max_budget_usd,
            hooks={
                "PreToolUse": [HookMatcher(matcher=None, hooks=[recorder.pre_tool_use])],
                "PostToolUse": [HookMatcher(matcher=None, hooks=[recorder.post_tool_use])],
                "PostToolUseFailure": [HookMatcher(matcher=None, hooks=[recorder.post_tool_use_failure])],
            },
            env=self.env_for(req, config_dir or req.workdir.parent / "claude-config"),
        )
        if req.container is not None:
            wrapper = (config_dir or req.workdir) / "claude-in-container.sh"
            wrapper.parent.mkdir(parents=True, exist_ok=True)
            wrapper.write_text(container_wrapper(req.container.name, req.container.workdir, req.container.proxy))
            wrapper.chmod(0o700)
            kwargs["cli_path"] = str(wrapper)
        elif self.isolate:
            kwargs["cli_path"] = str(ISOLATE_SCRIPT)
        if cfg.effort:
            kwargs["effort"] = cfg.effort
        if cfg.thinking:
            kwargs["thinking"] = {"type": cfg.thinking}
        return ClaudeAgentOptions(**kwargs)

    def env_for(self, req: RunRequest, config_dir: Path) -> dict[str, str]:
        env = child_env(config_dir)
        if self.base_url:
            env.update(gateway_env(self.base_url, os.environ.get(self.api_key_env, ""), req.model, self.small_model))
        elif self.api_key_env != API_KEY_VAR:
            env[API_KEY_VAR] = os.environ.get(self.api_key_env, "")
        if self.isolate and req.container is None:  # a container is isolated by its own network and filesystem
            env.update(isolation_env(self._isolation_bin(), self.allow_hosts))
        return env

    async def run(self, req: RunRequest) -> AdapterResult:
        try:
            from claude_agent_sdk import AssistantMessage, ResultMessage, SystemMessage, ToolResultBlock, UserMessage, query
            from claude_agent_sdk import __version__ as sdk_version
        except ImportError as e:  # pragma: no cover - exercised only without the extra
            raise RuntimeError("claude-agent-sdk is not installed: pip install 'harness-audit[claude]'") from e

        if req.container is not None:
            await asyncio.to_thread(self.install_in_container, req)
            task_skills = req.task.skill_names if req.harness.config.task_skills else []
            rec = TraceRecorder(req.harness, Path(req.container.workdir), task_skills, CONTAINER_SKILLS)
        else:
            self.install(req.harness, req.workdir)
            rec = TraceRecorder(req.harness, req.workdir)
        rec.on_start()
        config_dir = Path(tempfile.mkdtemp(prefix="harness-audit-claude-config-"))
        options = self.options(req, rec, config_dir)
        result: Any = None
        model_seen: str | None = None

        async def consume() -> None:
            nonlocal result, model_seen
            async for msg in query(prompt=req.task.spec.prompt, options=options):
                if isinstance(msg, SystemMessage) and msg.subtype == "init":
                    source = msg.data.get("apiKeySource")
                    if source is not None and source != API_KEY_VAR:
                        raise FatalAdapterError(
                            f"the Claude CLI reports apiKeySource={source!r}, not {API_KEY_VAR}; refusing to run"
                        )
                    rec.on_init(msg.data)
                    model_seen = msg.data.get("model") or model_seen
                elif isinstance(msg, AssistantMessage):
                    rec.on_assistant(msg.model, msg.message_id, msg.parent_tool_use_id, getattr(msg, "usage", None))
                elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                    for block in msg.content:
                        if isinstance(block, ToolResultBlock):
                            rec.on_tool_result(block.tool_use_id, block.is_error)
                elif isinstance(msg, ResultMessage):
                    result = msg

        t0 = time.monotonic()
        status, error = "ok", None
        try:
            await asyncio.wait_for(consume(), timeout=req.timeout_s)
        except asyncio.TimeoutError:
            status, error = "timeout", f"run exceeded {req.timeout_s}s"
        except FatalAdapterError:
            raise
        except Exception as e:  # noqa: BLE001 - recorded as a failed run, never re-raised into the runner
            status, error = "error", f"{type(e).__name__}: {str(e)[:300]}"
            if FATAL_API.search(str(e)):
                raise FatalAdapterError(f"the model endpoint refused the run: {str(e)[:300]}") from e
            if "API Error" in str(e) or "maximum buffer size" in str(e):
                status = "api_error"  # the endpoint or the SDK transport failed, not the agent: not scored
        finally:
            shutil.rmtree(config_dir, ignore_errors=True)
        wall = time.monotonic() - t0
        if result is not None:
            usage = result_usage(result, req.model, rec.tool_calls, wall, rec.model_calls)
            if self.base_url:
                sdk_estimate = usage.cost_usd
                usage.cost_usd, missing = gateway_cost(result, req.model)
                usage.sdk_cost_estimate_usd = sdk_estimate  # type: ignore[attr-defined]
                if missing:
                    usage.unpriced_models = missing  # type: ignore[attr-defined]
            if status == "ok":
                status = status_of(result)
                if status == "error":
                    text = str(getattr(result, "result", None) or "")
                    error = "; ".join(getattr(result, "errors", None) or []) or text[:300] or getattr(result, "subtype", "error")
                    if FATAL_API.search(text):
                        # Credentials or quota: every later run would fail the same way.
                        raise FatalAdapterError(f"the model endpoint refused the run: {text[:300]}")
                    if text.startswith("API Error"):
                        status = "api_error"  # the endpoint failed; the run says nothing about the harness
        else:
            usage = partial_usage(rec, rec.tool_calls, wall)
        if rec.external_skills:
            rec.events.append(
                Event(t=0.0, type="external_skills", evidence="skills not from this harness: " + ", ".join(rec.external_skills))
            )
        runtime = "; ".join(x for x in (rec.runtime, f"claude-agent-sdk/{sdk_version}") if x)
        return AdapterResult(
            events=rec.events,
            usage=usage,
            status=status,
            error=error,
            model=model_seen or req.model,
            model_versions=served_models(rec, result),
            decoding=decoding_of(req.harness.config, rec),
            runtime=runtime,
        )
