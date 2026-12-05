import { useEffect, useState } from "react";
import { api, Detail, Estimate, Progress, RunRow } from "../api";
import { Claims, ErrorBox, HeadlineCard, Loading, RunDrawer, RunsTable, StatusBadge, TaskTable, usd, useAsync } from "../components";
import { Key, t, useLocale } from "../i18n";
import { go } from "../router";
import { demoDescription, demoTitle } from "./Experiments";
import StartPanel from "./StartPanel";

type Tab = "overview" | "claims" | "tasks" | "runs" | "settings";

export default function ExperimentPage({ id }: { id: string }) {
  useLocale();
  const { data, error, loading, reload } = useAsync<Detail>(() => api.experiment(id), [id]);
  const [tab, setTab] = useState<Tab>("overview");
  const [prog, setProg] = useState<Progress | null>(null);

  const status = prog?.status ?? data?.status;
  useEffect(() => {
    if (status !== "running") return;
    const tick = () =>
      api.progress(id).then((p) => {
        setProg(p);
        if (p.status !== "running") reload();
      });
    tick();
    const h = setInterval(tick, 2500);
    return () => clearInterval(h);
  }, [id, status, reload]);

  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return null;

  const run = prog ?? data.run;
  const hasResults = !!data.headline?.n_runs;

  const remove = async () => {
    if (!confirm(t("detail.deleteConfirm"))) return;
    await api.remove(id);
    go("/");
  };
  const stop = async () => {
    setProg(await api.stop(id));
    reload();
  };

  const tabs: [Tab, string][] = [
    ["overview", t("detail.overview")],
    ...(hasResults
      ? ([
          ["claims", t("detail.claims")],
          ["tasks", t("detail.tasks")],
          ["runs", t("detail.runs")],
        ] as [Tab, string][])
      : []),
    ["settings", t("detail.settings")],
  ];

  return (
    <div>
      <div className="page-head">
        <div>
          <div className="row" style={{ marginBottom: 6 }}>
            <StatusBadge status={status || "draft"} />
            {data.kind !== "ui" && <span className={`badge ${data.kind}`}>{t(`kind.${data.kind}` as Key)}</span>}
          </div>
          <h1>{demoTitle(data) ?? data.title}</h1>
          <div className="sub">
            {[data.model || data.headline?.models?.join(", "), data.task_set, data.change && `${t("detail.whatChanged")}: ${data.change}`]
              .filter(Boolean)
              .join(" · ")}
          </div>
          {(demoDescription(data) ?? data.description) && (
            <p className="muted small" style={{ marginTop: 6 }}>
              {demoDescription(data) ?? data.description}
            </p>
          )}
        </div>
        <div className="row">
          {status === "running" && (
            <button className="btn danger" onClick={stop}>
              ■ {t("detail.stop")}
            </button>
          )}
          {hasResults && (
            <a className="btn" href={api.reportUrl(id)} target="_blank" rel="noreferrer">
              {t("detail.openReport")} ↗
            </a>
          )}
          {status !== "running" && data.kind !== "published" && (
            <button className="btn ghost danger" onClick={remove}>
              {t("common.delete")}
            </button>
          )}
        </div>
      </div>

      <div className="row" style={{ marginBottom: 16, borderBottom: "1px solid var(--border)", gap: 2 }}>
        {tabs.map(([k, label]) => (
          <button
            key={k}
            className="btn ghost"
            style={{ borderRadius: 0, borderBottom: tab === k ? "2px solid var(--brand)" : "2px solid transparent", color: tab === k ? "var(--text)" : undefined }}
            onClick={() => setTab(k)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "overview" && <Overview data={data} run={run} onStarted={reload} />}
      {tab === "claims" && data.audit && <Claims audit={data.audit} />}
      {tab === "tasks" && data.per_task && <TasksAndRuns id={id} perTask={data.per_task} />}
      {tab === "runs" && <RunsSection id={id} />}
      {tab === "settings" && (
        <div className="card">
          <pre className="mono small">{JSON.stringify(data.config, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}

function Overview({ data, run, onStarted }: { data: Detail; run: Progress | null; onStarted: () => void }) {
  const status = run?.status ?? data.status;
  return (
    <div className="stack">
      {status === "running" && run && <ProgressCard run={run} />}
      {(status === "failed" || status === "stopped") && run && <EndedCard run={run} />}
      {data.headline?.n_runs ? (
        <>
          {Array.isArray(data.config?.task_ids) && <div className="callout warn small">⚠️ {t("detail.quickTrial")}</div>}
          <HeadlineCard h={data.headline} />
          {data.audit && (
            <div>
              <h2 className="section-title">{t("detail.claims")}</h2>
              <Claims audit={data.audit} />
            </div>
          )}
          {data.audit?.warnings?.length ? (
            <div className="callout warn small">
              <b>{t("detail.warnings")}:</b>
              <ul style={{ margin: "4px 0 0 18px", padding: 0 }}>
                {data.audit.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      ) : (
        status !== "running" && data.kind === "ui" && <DraftCard id={data.id} again={status !== "draft"} onStarted={onStarted} />
      )}
      {data.headline?.n_runs && data.kind === "ui" && status !== "running" ? (
        <details className="card">
          <summary>{t("detail.rerun")}</summary>
          <div style={{ marginTop: 12 }}>
            <DraftCard id={data.id} again onStarted={onStarted} bare />
          </div>
        </details>
      ) : null}
    </div>
  );
}

function DraftCard({ id, again, onStarted, bare }: { id: string; again: boolean; onStarted: () => void; bare?: boolean }) {
  const [est, setEst] = useState<Estimate | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api.estimate(id).then(setEst).catch((e) => setErr(String(e.message)));
  }, [id]);
  const body = (
    <>
      {!again && <p className="muted">{t("detail.notRunYet")}</p>}
      {err && <ErrorBox error={err} />}
      {!est && !err && <Loading />}
      {est && <StartPanel expId={id} estimate={est} onStarted={onStarted} />}
    </>
  );
  return bare ? body : <div className="card">{body}</div>;
}

function ProgressCard({ run }: { run: Progress }) {
  const [showLog, setShowLog] = useState(false);
  const total = run.to_run ?? 0;
  const done = run.done ?? 0;
  const pctDone = total ? (100 * done) / total : 3;
  return (
    <div className="card">
      <div className="row" style={{ marginBottom: 10 }}>
        <h2 style={{ margin: 0 }}>{t("detail.progress")}</h2>
        <span className="spinner" />
        <span className="spacer" />
        <span className="muted small">{t("detail.spent", { spent: usd(run.spent_usd ?? 0), cap: usd(run.max_cost ?? 0) })}</span>
      </div>
      <div className="progress">
        <div style={{ width: `${pctDone}%` }} />
      </div>
      <div className="row small muted" style={{ marginTop: 6 }}>
        <span>{total ? t("detail.runsDone", { done, total }) : t("common.loading")}</span>
        {!!run.cached && <span>· {t("detail.cached", { n: run.cached })}</span>}
      </div>
      {!!run.notes?.length && <p className="small faint" style={{ marginTop: 8 }}>{run.notes[run.notes.length - 1]}</p>}
      {!!run.recent?.length && (
        <div style={{ marginTop: 12 }}>
          <h3>{t("detail.recent")}</h3>
          <div className="table-wrap">
            <table>
              <tbody>
                {[...run.recent].reverse().map((r) => (
                  <tr key={r.run_id}>
                    <td className="mono small">{r.run_id}</td>
                    <td className={`num ${r.score >= 0.999 ? "pos" : r.score <= 0.001 ? "neg" : ""}`}>{r.score.toFixed(2)}</td>
                    <td className="small">{r.status}</td>
                    <td className="num small">{usd(r.cost_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <button className="btn small ghost" style={{ marginTop: 10 }} onClick={() => setShowLog(!showLog)}>
        {showLog ? t("detail.hideLog") : t("detail.showLog")}
      </button>
      {showLog && <pre className="log" style={{ marginTop: 8 }}>{(run.log_tail || []).join("\n")}</pre>}
    </div>
  );
}

function EndedCard({ run }: { run: Progress }) {
  return (
    <div className={`callout ${run.status === "failed" ? "fail" : "warn"}`}>
      <b>{t(`status.${run.status}` as Key)}</b>
      {run.errors?.map((e, i) => (
        <pre key={i} className="small" style={{ marginTop: 6 }}>
          {e}
        </pre>
      ))}
      {!run.errors?.length && !!run.log_tail?.length && (
        <pre className="small" style={{ marginTop: 6 }}>
          {run.log_tail.slice(-6).join("\n")}
        </pre>
      )}
    </div>
  );
}

function TasksAndRuns({ id, perTask }: { id: string; perTask: Detail["per_task"] }) {
  const [task, setTask] = useState<string | null>(null);
  return (
    <div className="stack">
      <TaskTable rows={perTask || []} onTask={setTask} />
      {task && <RunsSection id={id} task={task} />}
    </div>
  );
}

function RunsSection({ id, task }: { id: string; task?: string | null }) {
  const { data, error, loading } = useAsync<RunRow[]>(() => api.runs(id), [id]);
  const [open, setOpen] = useState<RunRow | null>(null);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  return (
    <>
      <RunsTable runs={data || []} task={task} onOpen={setOpen} />
      {open && <RunDrawer expId={id} run={open} onClose={() => setOpen(null)} />}
    </>
  );
}
