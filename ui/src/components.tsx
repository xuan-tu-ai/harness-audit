import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, Audit, Claim, Delta, Headline, RunDetail, RunRow, TaskRow } from "./api";
import { Key, t, useLocale } from "./i18n";

// ---- small helpers ---------------------------------------------------------------------------

export const pts = (x: number | null | undefined, signed = true) =>
  x == null ? "—" : `${signed && x > 0 ? "+" : ""}${(x * 100).toFixed(1)}`;
export const usd = (x: number | null | undefined) =>
  x == null ? "—" : x >= 10 ? `$${x.toFixed(2)}` : x >= 0.1 ? `$${x.toFixed(2)}` : `$${x.toFixed(4)}`;
export const pct = (x: number | null | undefined) => (x == null ? "—" : `${(x * 100).toFixed(0)}%`);
export const pval = (p: number | null | undefined) => (p == null ? "—" : p < 0.001 ? "< 0.1%" : `${(p * 100).toFixed(1)}%`);

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  const reload = useCallback(() => {
    const n = ++seq.current;
    setLoading(true);
    fn()
      .then((d) => n === seq.current && (setData(d), setError(null)))
      .catch((e) => n === seq.current && setError(String(e.message || e)))
      .finally(() => n === seq.current && setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(reload, [reload]);
  return { data, error, loading, reload, setData };
}

export function Loading() {
  useLocale();
  return (
    <div className="row muted" style={{ padding: 24 }}>
      <span className="spinner" /> {t("common.loading")}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: string; onRetry?: () => void }) {
  useLocale();
  return (
    <div className="callout fail">
      <b>{t("common.error")}:</b> {error}{" "}
      {onRetry && (
        <button className="btn small" onClick={onRetry} style={{ marginLeft: 8 }}>
          {t("common.retry")}
        </button>
      )}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  useLocale();
  return (
    <span className={`badge ${status}`}>
      {status === "running" && <span className="dot" />}
      {t(`status.${status}` as Key)}
    </span>
  );
}

export function VerdictBadge({ verdict }: { verdict: string }) {
  useLocale();
  return <span className={`badge ${verdict}`}>{t(`verdict.${verdict}` as Key)}</span>;
}

export function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  useLocale();
  return (
    <button
      className="btn small"
      onClick={() => {
        navigator.clipboard?.writeText(text).then(() => {
          setDone(true);
          setTimeout(() => setDone(false), 1500);
        });
      }}
    >
      {done ? t("common.copied") : t("common.copy")}
    </button>
  );
}

// ---- headline --------------------------------------------------------------------------------

export function headlineSentence(d: Delta | undefined): { cls: string; text: string } {
  if (!d) return { cls: "", text: t("headline.noData") };
  const mag = pts(Math.abs(d.mean), false);
  if (d.direction === "better") return { cls: "better", text: t("headline.better", { delta: mag }) };
  if (d.direction === "worse") return { cls: "worse", text: t("headline.worse", { delta: mag }) };
  return { cls: "unclear", text: t("headline.unclear", { delta: pts(d.mean) }) };
}

// When B scores higher but a claim other than Selection is not a pass, say so next to the number.
export function caveat(h: Headline): string | null {
  if (!h.delta || h.delta.direction === "unclear" || !h.verdicts) return null;
  const weak = (["Activation", "Attribution", "Improvement"] as const).filter((c) => h.verdicts![c] && h.verdicts![c] !== "PASS");
  if (!weak.length) return null;
  return t("headline.caveat", { claims: weak.map((c) => `“${t(`claim.${c}` as Key)}”`).join(", ") });
}

export function HeadlineCard({ h }: { h: Headline }) {
  useLocale();
  const s = headlineSentence(h.delta);
  const warn = caveat(h);
  const a = h.A.mean ?? 0;
  const b = h.B.mean ?? 0;
  return (
    <div className="card">
      <div className="headline">
        <div>
          <div className={`big ${s.cls}`}>{s.text}</div>
          {warn && (
            <div className="callout warn small" style={{ margin: "6px 0 10px" }}>
              ⚠️ {warn}
            </div>
          )}
          {h.delta && (
            <>
              <p>{t("headline.range", { lo: pts(h.delta.ci_low), hi: pts(h.delta.ci_high) })}</p>
              <p className="muted small">{t("headline.p", { p: pval(h.delta.p_value) })}</p>
            </>
          )}
          {h.activation && (
            <p className="small">{t("headline.activation", { loaded: h.activation.loaded, reached: h.activation.reached })}</p>
          )}
          {h.conditional && h.conditional.delta_when_activated != null && (
            <p className="small muted">
              {t("headline.conditional", {
                on: pts(h.conditional.delta_when_activated),
                off: pts(h.conditional.delta_when_not_activated),
              })}
            </p>
          )}
          <details className="small" style={{ marginTop: 8 }}>
            <summary>{t("headline.howToRead")}</summary>
            <p className="muted" style={{ marginTop: 6 }}>
              {t("headline.howToRead.body")}
            </p>
          </details>
        </div>
        <div className="stack" style={{ gap: 12 }}>
          <div className="bars">
            <ScoreBar label={t("headline.passA")} value={a} color="var(--a)" />
            <ScoreBar label={t("headline.passB")} value={b} color="var(--b)" />
            <div className="faint small" style={{ marginLeft: 80 }}>
              {t("headline.meanScore")} · {h.n_tasks} {t("common.tasks")} · {h.n_runs} {t("common.runs")}
            </div>
          </div>
          <div className="grid2" style={{ gap: 10 }}>
            <div className="kpi">
              <div className="label">{t("headline.totalCost")}</div>
              <div className="value">{usd(h.cost_usd)}</div>
            </div>
            <div className="kpi">
              <div className="label">{t("headline.costRatio")}</div>
              <div className="value">{h.cost_ratio != null ? `×${h.cost_ratio.toFixed(2)}` : "—"}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function ScoreBar({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="bar-row">
      <span className="muted">{label}</span>
      <div className="bar-track">
        <div className="bar-fill" style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%`, background: color }} />
      </div>
      <b className="num">{pct(value)}</b>
    </div>
  );
}

// ---- claims ----------------------------------------------------------------------------------

export function Claims({ audit }: { audit: Audit }) {
  useLocale();
  const [sel, setSel] = useState<Claim["claim"]>(
    () => (audit.claims.find((c) => c.verdict !== "PASS") ?? audit.claims[0]).claim,
  );
  const claim = audit.claims.find((c) => c.claim === sel) ?? audit.claims[0];
  return (
    <div className="stack">
      <div className="claims">
        {audit.claims.map((c) => (
          <button key={c.claim} className={`card tight claim ${c.verdict} ${c.claim === sel ? "selected" : ""}`} onClick={() => setSel(c.claim)}>
            <VerdictBadge verdict={c.verdict} />
            <div className="name">{t(`claim.${c.claim}` as Key)}</div>
            <div className="sum">{c.summary}</div>
          </button>
        ))}
      </div>
      <div className="card">
        <div className="row" style={{ marginBottom: 6 }}>
          <h2 style={{ margin: 0 }}>{t(`claim.${claim.claim}` as Key)}</h2>
          <VerdictBadge verdict={claim.verdict} />
        </div>
        <p className="muted">{t(`claim.${claim.claim}.help` as Key)}</p>
        <div className="checks">
          {claim.checks.map((ch) => (
            <div key={ch.id} className="check">
              <div>
                <span className={`badge ${ch.status}`}>{t(`check.${ch.status}` as Key)}</span>
              </div>
              <div>
                <div className="title">{ch.title}</div>
                <div className="reason">{ch.reason}</div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ---- per-task table --------------------------------------------------------------------------

function Pips({ scores }: { scores: number[] }) {
  return (
    <span className="pips" title={scores.map((s) => s.toFixed(2)).join(", ")}>
      {scores.map((s, i) => (
        <span key={i} className={`pip ${s >= 0.999 ? "full" : s <= 0.001 ? "zero" : "part"}`} />
      ))}
    </span>
  );
}

export function TaskTable({ rows, onTask }: { rows: TaskRow[]; onTask?: (task: string) => void }) {
  useLocale();
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "better" | "worse" | "same">("all");
  const shown = useMemo(
    () =>
      rows.filter((r) => {
        if (q && !r.task_id.toLowerCase().includes(q.toLowerCase())) return false;
        const d = r.diff ?? 0;
        if (filter === "better") return d > 1e-9;
        if (filter === "worse") return d < -1e-9;
        if (filter === "same") return Math.abs(d) <= 1e-9;
        return true;
      }),
    [rows, q, filter],
  );
  const count = (f: (d: number) => boolean) => rows.filter((r) => f(r.diff ?? 0)).length;
  return (
    <div className="card">
      <div className="row" style={{ marginBottom: 12 }}>
        <input type="text" placeholder={t("tasks.filter")} value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 260 }} />
        {(
          [
            ["all", t("runs.all"), rows.length],
            ["better", t("tasks.better"), count((d) => d > 1e-9)],
            ["worse", t("tasks.worse"), count((d) => d < -1e-9)],
            ["same", t("tasks.same"), count((d) => Math.abs(d) <= 1e-9)],
          ] as const
        ).map(([k, label, n]) => (
          <button key={k} className={`btn small ${filter === k ? "primary" : ""}`} onClick={() => setFilter(k)}>
            {label} · {n}
          </button>
        ))}
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{t("tasks.task")}</th>
              <th>A</th>
              <th>B</th>
              <th className="num">{t("tasks.diff")}</th>
              <th className="num">{t("tasks.used")}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.task_id} className={onTask ? "clickable" : ""} onClick={() => onTask?.(r.task_id)}>
                <td className="mono small">{r.task_id}</td>
                <td>
                  <Pips scores={r.A} />
                </td>
                <td>
                  <Pips scores={r.B} />
                </td>
                <td className={`num ${(r.diff ?? 0) > 1e-9 ? "pos" : (r.diff ?? 0) < -1e-9 ? "neg" : ""}`}>{pts(r.diff)}</td>
                <td className="num">
                  {r.B.length ? `${r.used_B}/${r.B.length}` : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ---- runs ------------------------------------------------------------------------------------

export function RunsTable({ runs, task, onOpen }: { runs: RunRow[]; task?: string | null; onOpen: (r: RunRow) => void }) {
  useLocale();
  const [arm, setArm] = useState<string>("all");
  const shown = runs.filter((r) => (arm === "all" || r.arm === arm) && (!task || r.task_id === task));
  const arms = Array.from(new Set(runs.map((r) => r.arm))).sort();
  return (
    <div className="card">
      <div className="row" style={{ marginBottom: 12 }}>
        {["all", ...arms].map((a) => (
          <button key={a} className={`btn small ${arm === a ? "primary" : ""}`} onClick={() => setArm(a)}>
            {a === "all" ? t("runs.all") : a}
          </button>
        ))}
        {task && <span className="badge brand mono">{task}</span>}
        <span className="spacer" />
        <span className="muted small">
          {shown.length} {t("common.runs")}
        </span>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{t("tasks.task")}</th>
              <th>{t("runs.arm")}</th>
              <th className="num">{t("runs.score")}</th>
              <th>{t("runs.status")}</th>
              <th className="num">{t("runs.turns")}</th>
              <th className="num">{t("runs.cost")}</th>
              <th>{t("runs.used")}</th>
            </tr>
          </thead>
          <tbody>
            {shown.slice(0, 400).map((r) => (
              <tr key={r.run_id} className="clickable" onClick={() => onOpen(r)}>
                <td className="mono small">
                  {r.task_id} <span className="faint">#{r.seed}</span>
                </td>
                <td>
                  <b style={{ color: r.arm === "B" ? "var(--b)" : "var(--a)" }}>{r.arm}</b>
                </td>
                <td className={`num ${r.score >= 0.999 ? "pos" : r.score <= 0.001 ? "neg" : ""}`}>{r.score.toFixed(2)}</td>
                <td className="small">{r.status}</td>
                <td className="num">{r.turns ?? "—"}</td>
                <td className="num">{usd(r.cost_usd)}</td>
                <td>{r.used_update ? "✓" : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

const TOOL_ICON: Record<string, string> = { Read: "📄", Edit: "✏️", Write: "📝", MultiEdit: "✏️", Bash: "⌨️", Glob: "🔎", Grep: "🔎", Skill: "🧩", TodoWrite: "☑️" };

export function RunDrawer({ expId, run, onClose }: { expId: string; run: RunRow; onClose: () => void }) {
  useLocale();
  const { data, error, loading } = useAsync<RunDetail>(() => api.run(expId, run.run_id), [expId, run.run_id]);
  useEffect(() => {
    const f = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [onClose]);
  return (
    <>
      <div className="drawer-back" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-label={run.run_id}>
        <div className="row" style={{ marginBottom: 12 }}>
          <h2 style={{ margin: 0 }} className="mono">
            {run.task_id}
          </h2>
          <span className="spacer" />
          <button className="btn small" onClick={onClose}>
            {t("common.close")}
          </button>
        </div>
        <div className="row" style={{ marginBottom: 14 }}>
          <span className="badge" style={{ color: run.arm === "B" ? "var(--b)" : "var(--a)" }}>
            {run.arm} · #{run.seed}
          </span>
          <span className={`badge ${run.score >= 0.999 ? "pass" : run.score <= 0.001 ? "fail" : "warn"}`}>
            {t("runs.score")} {run.score.toFixed(2)}
          </span>
          <span className="badge">{run.status}</span>
          <span className="badge">{usd(run.cost_usd)}</span>
        </div>
        {loading && <Loading />}
        {error && <ErrorBox error={error} />}
        {data && (
          <div className="stack">
            {data.eval && (
              <div className="card tight">
                <h3>{t("runs.scorer")}</h3>
                <p>{t("runs.testsPassed", { passed: data.eval.passed, total: data.eval.total })}</p>
                {data.eval.error && <p className="neg small">{data.eval.error}</p>}
                {data.eval.failures.slice(0, 8).map((f, i) => (
                  <div key={i} className="small" style={{ marginTop: 4 }}>
                    <span className="mono">{f.test}</span> <span className="muted">— {f.error}</span>
                  </div>
                ))}
              </div>
            )}
            {data.error && <div className="callout warn small">{data.error}</div>}
            <div className="card tight">
              <h3>{t("runs.trace")}</h3>
              {!data.events?.length ? (
                <p className="muted">{t("runs.noTrace")}</p>
              ) : (
                <div className="timeline">
                  {data.events.map((e, i) => {
                    const art = e.type.startsWith("artifact");
                    return (
                      <div key={i} className={`event ${art ? "artifact" : ""} ${e.ok === false ? "bad" : ""}`}>
                        <span className="tm">{e.t.toFixed(0)}s</span>
                        <span className="ico">{art ? "🧩" : e.type === "tool_call" ? TOOL_ICON[e.name || ""] ?? "🔧" : "•"}</span>
                        <div className="body">
                          {e.type === "tool_call" ? (
                            <>
                              <span className="tool">{e.name}</span>
                              <span className="mono small">{(e.summary || "").slice(0, 400)}</span>
                              {e.ok === false && <span className="neg small"> ✗</span>}
                            </>
                          ) : (
                            <>
                              <span className="tool">{e.type.replace("_", " ")}</span>
                              <span className="small">{e.evidence || e.artifact || e.summary}</span>
                            </>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
            {data.usage && (
              <div className="card tight">
                <h3>{t("runs.usage")}</h3>
                <div className="grid2 small">
                  {Object.entries(data.usage)
                    .filter(([, v]) => v != null && typeof v !== "object")
                    .map(([k, v]) => (
                      <div key={k} className="row">
                        <span className="muted">{k}</span>
                        <span className="spacer" />
                        <span className="mono">{String(v)}</span>
                      </div>
                    ))}
                </div>
                {data.model_versions && <p className="faint small" style={{ marginTop: 8 }}>{data.model_versions.join(", ")} · {data.runtime}</p>}
              </div>
            )}
          </div>
        )}
      </aside>
    </>
  );
}

// ---- forest plot (compare) -------------------------------------------------------------------

export function Forest({ items }: { items: { label: string; d?: Delta }[] }) {
  const vals = items.flatMap((i) => (i.d ? [i.d.ci_low, i.d.ci_high, 0] : [0]));
  const lo = Math.min(-0.05, ...vals);
  const hi = Math.max(0.05, ...vals);
  const W = 640;
  const L = 200;
  const R = 70;
  const rowH = 34;
  const H = items.length * rowH + 30;
  const x = (v: number) => L + ((v - lo) / (hi - lo)) * (W - L - R);
  return (
    <svg className="forest" viewBox={`0 0 ${W} ${H}`} role="img">
      <line x1={x(0)} x2={x(0)} y1={4} y2={H - 22} stroke="var(--faint)" strokeDasharray="4 4" />
      {items.map((it, i) => {
        const y = 18 + i * rowH;
        const d = it.d;
        const color = !d ? "var(--faint)" : d.direction === "better" ? "var(--pass)" : d.direction === "worse" ? "var(--fail)" : "var(--partial)";
        return (
          <g key={i}>
            <text x={8} y={y + 4} style={{ fill: "var(--text)", fontWeight: 600 }}>
              {it.label.length > 28 ? it.label.slice(0, 27) + "…" : it.label}
            </text>
            {d && (
              <>
                <line x1={x(d.ci_low)} x2={x(d.ci_high)} y1={y} y2={y} stroke={color} strokeWidth={3} strokeLinecap="round" />
                <circle cx={x(d.mean)} cy={y} r={6} fill={color} />
                <text x={x(d.ci_high) + 8} y={y + 4}>
                  {pts(d.mean)}
                </text>
              </>
            )}
          </g>
        );
      })}
      {[lo, 0, hi].filter((v, i) => i === 1 || Math.abs(v) > (hi - lo) * 0.12).map((v, i) => (
        <text key={i} x={x(v)} y={H - 6} textAnchor="middle">
          {pts(v)}
        </text>
      ))}
    </svg>
  );
}
