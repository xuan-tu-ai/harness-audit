// Typed calls to the local server (`harness-audit ui`). The session cookie set at startup authenticates them.

export type Verdict = "PASS" | "PARTIAL" | "FAIL" | "UNKNOWN";
export type CheckStatus = "pass" | "warn" | "fail" | "skip" | "note";
export type RunStatus = "draft" | "running" | "finished" | "failed" | "stopped";

export interface Delta {
  mean: number;
  ci_low: number;
  ci_high: number;
  p_value: number;
  m_tasks: number;
  ci_level: number;
  direction: "better" | "worse" | "unclear";
}

export interface ArmStats {
  n: number;
  score_sum: number;
  mean: number | null;
  cost_usd: number;
}

export interface Headline {
  A: ArmStats;
  B: ArmStats;
  cost_usd: number;
  n_runs: number;
  n_tasks: number;
  models: string[];
  delta?: Delta;
  activation?: { artifact: string; loaded: string; reached: string };
  conditional?: {
    delta_when_activated: number | null;
    n_activated: number;
    delta_when_not_activated: number | null;
    n_not_activated: number;
  };
  cost_ratio?: number;
  verdicts?: Record<string, Verdict>;
}

export interface Summary {
  id: string;
  title: string;
  description?: string | null;
  kind: "ui" | "demo" | "imported" | "published";
  demo?: string | null;
  created?: string | null;
  task_set?: string | null;
  change?: string | null;
  model?: string | null;
  status: RunStatus;
  progress?: { done: number; to_run: number | null; cached: number | null; spent_usd: number } | null;
  headline?: Headline;
  error?: string;
}

export interface Check {
  id: string;
  title: string;
  status: CheckStatus;
  reason: string;
  required: boolean;
  rubric: boolean;
  criterion?: string | null;
  metrics: Record<string, unknown>;
}

export interface Claim {
  claim: "Selection" | "Activation" | "Attribution" | "Improvement";
  verdict: Verdict;
  rubric_grade: string;
  summary: string;
  checks: Check[];
}

export interface Audit {
  experiment: string;
  primary_comparison: string;
  n_records: number;
  warnings: string[];
  claims: Claim[];
}

export interface TaskRow {
  task_id: string;
  group: string | null;
  split: string;
  A: number[];
  B: number[];
  used_B: number;
  mean_A: number | null;
  mean_B: number | null;
  diff: number | null;
}

export interface Progress {
  status: RunStatus;
  to_run?: number | null;
  cached?: number | null;
  done?: number;
  spent_usd?: number;
  max_cost?: number;
  started?: string;
  ended?: string;
  recent?: { run_id: string; score: number; status: string; cost_usd: number }[];
  errors?: string[];
  notes?: string[];
  log_tail?: string[];
}

export interface Detail extends Summary {
  config: Record<string, unknown>;
  run: Progress | null;
  audit?: Audit | null;
  per_task?: TaskRow[];
}

export interface RunRow {
  run_id: string;
  task_id: string;
  arm: string;
  seed: number;
  split: string;
  score: number;
  status: string;
  cost_usd: number | null;
  turns: number | null;
  tool_calls: number | null;
  wall_s: number | null;
  used_update: boolean;
}

export interface TraceEvent {
  t: number;
  type: string;
  name?: string | null;
  summary?: string | null;
  artifact?: string | null;
  evidence?: string | null;
  ok?: boolean | null;
}

export interface RunDetail {
  run_id: string;
  task_id: string;
  arm: string;
  seed: number;
  score: number;
  status: string;
  model: string;
  usage?: Record<string, number | null> | null;
  events?: TraceEvent[] | null;
  model_versions?: string[] | null;
  runtime?: string | null;
  eval?: { passed: number; total: number; failures: { test: string; error: string }[]; error: string | null };
  error?: string;
}

export interface TaskSet {
  id: string;
  title: string;
  description: string;
  n_tasks: number | null;
  change: string;
  splits: string[];
  needs_docker: boolean;
  needs_download: boolean;
  available: boolean;
  defaults: Record<string, unknown>;
  download: { status: string; step?: string; error?: string; n_tasks?: number };
}

export interface Model {
  id: string;
  title: string;
  provider: string;
  note: string;
  price: { input: number; output: number } | null;
}

export interface Presets {
  task_sets: TaskSet[];
  models: Model[];
  key_vars: Record<string, boolean>;
  default_key_var: string;
}

export interface Estimate {
  n_tasks: number;
  n_jobs: number;
  cached: number;
  to_run: number;
  typical_usd: number;
  worst_usd: number;
  per_run_cap_usd: number;
  calibrated: boolean;
  task_ids: string[];
}

export interface DoctorCheck {
  id: string;
  status: "ok" | "warn" | "fail";
  message: string;
  fix: string;
  params: Record<string, unknown>;
}

export interface Info {
  version: string;
  home: string;
  examples: string | null;
  can_isolate: boolean;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, {
    credentials: "same-origin",
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
  });
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const body = await r.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not JSON */
    }
    throw new ApiError(r.status, msg);
  }
  return r.json() as Promise<T>;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const post = <T>(path: string, body?: unknown) => req<T>(path, { method: "POST", body: JSON.stringify(body ?? {}) });

export const api = {
  info: () => req<Info>("/api/info"),
  doctor: () => req<DoctorCheck[]>("/api/doctor"),
  presets: () => req<Presets>("/api/presets"),
  presetTasks: (id: string) => req<{ id: string; group: string; split: string }[]>(`/api/presets/${id}/tasks`),
  download: (id: string) => post<TaskSet["download"]>(`/api/presets/${id}/download`),
  experiments: () => req<Summary[]>("/api/experiments"),
  experiment: (id: string) => req<Detail>(`/api/experiments/${encodeURIComponent(id)}`),
  create: (form: Record<string, unknown>) => post<{ id: string; estimate: Estimate }>("/api/experiments", form),
  estimate: (id: string) => post<Estimate>(`/api/experiments/${encodeURIComponent(id)}/estimate`),
  start: (id: string, max_cost: number, concurrency: number) =>
    post<Progress>(`/api/experiments/${encodeURIComponent(id)}/start`, { max_cost, concurrency }),
  stop: (id: string) => post<Progress>(`/api/experiments/${encodeURIComponent(id)}/stop`),
  progress: (id: string) => req<Progress>(`/api/experiments/${encodeURIComponent(id)}/progress`),
  runs: (id: string) => req<RunRow[]>(`/api/experiments/${encodeURIComponent(id)}/runs`),
  run: (id: string, runId: string) =>
    req<RunDetail>(`/api/experiments/${encodeURIComponent(id)}/runs/${runId.split("/").map(encodeURIComponent).join("/")}`),
  log: (id: string) => req<{ text: string }>(`/api/experiments/${encodeURIComponent(id)}/log`),
  remove: (id: string) => req<{ deleted: string }>(`/api/experiments/${encodeURIComponent(id)}`, { method: "DELETE" }),
  addLibrary: (path: string, title?: string) => post<{ id: string }>("/api/library", { path, title }),
  demo: () => post<{ created: string[] }>("/api/demo"),
  compare: (ids: string[]) => req<{ experiments: (Summary & { per_task: TaskRow[] })[] }>(`/api/compare?ids=${ids.map(encodeURIComponent).join(",")}`),
  reportUrl: (id: string) => `/api/experiments/${encodeURIComponent(id)}/report`,
};
