import { useEffect, useState } from "react";
import { api, Summary } from "../api";
import { caveat, ErrorBox, headlineSentence, Loading, pts, StatusBadge, usd, useAsync, VerdictBadge } from "../components";
import { Key, t, useLocale } from "../i18n";
import { expPath, go } from "../router";

const CLAIMS = ["Selection", "Activation", "Attribution", "Improvement"] as const;

export function demoTitle(e: Summary): string | null {
  return e.kind === "demo" && e.demo ? t(`demo.${e.demo}.title` as Key) : null;
}
export function demoDescription(e: Summary): string | null {
  return e.kind === "demo" && e.demo ? t(`demo.${e.demo}.desc` as Key) : null;
}

export default function ExperimentsPage() {
  useLocale();
  const { data, error, loading, reload } = useAsync(api.experiments, []);
  const [busy, setBusy] = useState(false);
  const running = data?.some((e) => e.status === "running");
  useEffect(() => {
    if (!running) return;
    const id = setInterval(reload, 4000);
    return () => clearInterval(id);
  }, [running, reload]);

  const loadDemo = async () => {
    setBusy(true);
    try {
      await api.demo();
      reload();
    } finally {
      setBusy(false);
    }
  };

  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const items = data ?? [];

  if (!items.length)
    return (
      <div className="card empty">
        <h1>{t("list.empty.title")}</h1>
        <p className="muted" style={{ maxWidth: 560, margin: "0 auto" }}>
          {t("list.empty.body")}
        </p>
        <div className="steps-list">
          <a href="#/doctor">
            <span className="num-circle">1</span> {t("list.empty.step1")}
          </a>
          <button className="btn ghost" style={{ padding: 0, color: "var(--brand)" }} onClick={loadDemo} disabled={busy}>
            <span className="num-circle">2</span> {t("list.empty.step2")}
          </button>
          <a href="#/new">
            <span className="num-circle">3</span> {t("list.empty.step3")}
          </a>
        </div>
        <div className="row" style={{ justifyContent: "center" }}>
          <button className="btn primary" onClick={() => go("/new")}>
            ＋ {t("nav.new")}
          </button>
          <button className="btn" onClick={loadDemo} disabled={busy}>
            {t("list.loadDemo")}
          </button>
        </div>
      </div>
    );

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>{t("list.title")}</h1>
          <div className="sub">{t("app.tagline")}</div>
        </div>
        <div className="row">
          <button className="btn" onClick={() => go("/compare")}>
            ⚖️ {t("nav.compare")}
          </button>
          {!items.some((e) => e.kind === "demo") && (
            <button className="btn" onClick={loadDemo} disabled={busy}>
              {t("list.loadDemo")}
            </button>
          )}
          <button className="btn primary" onClick={() => go("/new")}>
            ＋ {t("nav.new")}
          </button>
        </div>
      </div>
      <div className="grid2">
        {items.map((e) => (
          <ExperimentCard key={e.id} e={e} />
        ))}
      </div>
    </div>
  );
}

function ExperimentCard({ e }: { e: Summary }) {
  const h = e.headline;
  const s = headlineSentence(h?.delta);
  return (
    <a className="card card-link" href={`#${expPath(e.id)}`}>
      <div className="row" style={{ marginBottom: 6 }}>
        <StatusBadge status={e.status} />
        {e.kind !== "ui" && <span className={`badge ${e.kind}`}>{t(`kind.${e.kind}` as Key)}</span>}
        <span className="spacer" />
        {h?.cost_usd != null && <span className="muted small">{usd(h.cost_usd)}</span>}
      </div>
      <h2 style={{ marginBottom: 4 }}>{demoTitle(e) ?? e.title}</h2>
      <div className="muted small" style={{ marginBottom: 10 }}>
        {[e.model || h?.models?.join(", "), e.task_set, e.created?.replace("T", " ").slice(0, 16)].filter(Boolean).join(" · ")}
      </div>
      {e.status === "running" && e.progress && (
        <div style={{ marginBottom: 10 }}>
          <div className="progress">
            <div style={{ width: `${e.progress.to_run ? (100 * e.progress.done) / e.progress.to_run : 5}%` }} />
          </div>
          <div className="small muted" style={{ marginTop: 4 }}>
            {t("detail.runsDone", { done: e.progress.done, total: e.progress.to_run ?? "?" })} · {usd(e.progress.spent_usd)}
          </div>
        </div>
      )}
      {h?.delta ? (
        <>
          <div className={`big ${s.cls}`} style={{ fontWeight: 700, color: `var(--${s.cls === "better" ? "pass" : s.cls === "worse" ? "fail" : "partial"})` }}>
            {s.text}
          </div>
          <div className="small muted" style={{ marginBottom: 10 }}>
            95%: {pts(h.delta.ci_low)} … {pts(h.delta.ci_high)} · {h.n_tasks} {t("common.tasks")} · {h.n_runs} {t("common.runs")}
          </div>
          {caveat(h) && <div className="small" style={{ color: "var(--partial)", marginBottom: 10 }}>⚠️ {t("list.caveat")}</div>}
        </>
      ) : (
        e.status !== "running" && <p className="muted small">{e.error || t("detail.notRunYet")}</p>
      )}
      {h?.verdicts && (
        <div className="row" style={{ gap: 6 }}>
          {CLAIMS.map((c) => (
            <span key={c} title={t(`claim.${c}` as Key)} className="row" style={{ gap: 4 }}>
              <span className="small muted">{t(`claim.${c}` as Key)}</span>
              <VerdictBadge verdict={h.verdicts![c]} />
            </span>
          ))}
        </div>
      )}
    </a>
  );
}
