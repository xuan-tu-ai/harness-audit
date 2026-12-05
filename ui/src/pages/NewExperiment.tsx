import { useEffect, useMemo, useState } from "react";
import { api, Estimate, Info, Presets, TaskSet } from "../api";
import { ErrorBox, Loading, useAsync } from "../components";
import { t, useLocale } from "../i18n";
import { expPath, go } from "../router";
import StartPanel from "./StartPanel";

const STEPS = ["new.step.tasks", "new.step.model", "new.step.size", "new.step.review"] as const;

export default function NewExperimentPage() {
  useLocale();
  const { data: presets, error, loading, reload } = useAsync<Presets>(api.presets, []);
  const { data: info } = useAsync<Info>(api.info, []);
  const [step, setStep] = useState(0);
  const [setId, setSetId] = useState<string | null>(null);
  const [model, setModel] = useState("claude-haiku-5-5");
  const [keyVar, setKeyVar] = useState<string | null>(null);
  const [baseUrl, setBaseUrl] = useState("");
  const [title, setTitle] = useState("");
  const [seeds, setSeeds] = useState(2);
  const [quick, setQuick] = useState(true);
  const [quickN, setQuickN] = useState(3);
  const [cap, setCap] = useState<string>("");
  const [created, setCreated] = useState<{ id: string; estimate: Estimate } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const ts = presets?.task_sets.find((s) => s.id === setId) ?? null;
  const mdl = presets?.models.find((m) => m.id === model) ?? null;
  const key = keyVar ?? presets?.default_key_var ?? "ANTHROPIC_API_KEY";
  const keyOk = !!presets?.key_vars[key];

  // Defaults follow the chosen task set.
  useEffect(() => {
    if (!ts) return;
    setSeeds(Number(ts.defaults.seeds ?? 2));
    setCap(String(ts.defaults.per_run_max_usd ?? 0.5));
  }, [ts?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (ts && mdl) setTitle(`${ts.title} · ${mdl.title}`);
  }, [ts?.id, mdl?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Poll a running download.
  const downloading = presets?.task_sets.some((s) => s.download?.status === "running");
  useEffect(() => {
    if (!downloading) return;
    const h = setInterval(reload, 2500);
    return () => clearInterval(h);
  }, [downloading, reload]);

  const tasksForQuick = useAsync(() => (ts?.available ? api.presetTasks(ts.id) : Promise.resolve([])), [ts?.id, ts?.available]);

  if (loading && !presets) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!presets) return null;

  const canNext = [!!ts?.available, !!mdl, !!title.trim() && seeds >= 1, false][step];

  const create = async () => {
    if (!ts) return;
    setBusy(true);
    setErr(null);
    try {
      const ids = quick ? (tasksForQuick.data || []).slice(0, quickN).map((x) => x.id) : undefined;
      const res = await api.create({
        title: title.trim(),
        task_set: ts.id,
        model,
        api_key_env: key,
        base_url: baseUrl.trim() || undefined,
        seeds,
        per_run_max_usd: parseFloat(cap) || undefined,
        task_ids: ids,
      });
      setCreated(res);
      setStep(3);
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>{t("new.title")}</h1>
          <div className="sub">{t("app.tagline")}</div>
        </div>
      </div>
      <div className="steps">
        {STEPS.map((s, i) => (
          <span key={s} className={`step ${i === step ? "active" : i < step ? "done" : ""}`}>
            <span className="num">{i < step ? "✓" : i + 1}</span>
            {t(s)}
          </span>
        ))}
      </div>

      {step === 0 && (
        <div className="stack">
          <div>
            <h2>{t("new.tasks.title")}</h2>
            <p className="muted">{t("new.tasks.help")}</p>
          </div>
          <div className="choices">
            {presets.task_sets.map((s) => (
              <TaskSetChoice
                key={s.id}
                s={s}
                selected={s.id === setId}
                noIsolation={!!s.defaults.isolate && info?.can_isolate === false}
                onSelect={() => setSetId(s.id)}
                onDownloaded={reload}
              />
            ))}
          </div>
        </div>
      )}

      {step === 1 && (
        <div className="stack">
          <div>
            <h2>{t("new.model.title")}</h2>
            <p className="muted">{t("new.model.help")}</p>
          </div>
          <div className="choices">
            {presets.models.map((m) => (
              <button key={m.id} className={`choice ${m.id === model ? "selected" : ""}`} onClick={() => setModel(m.id)}>
                <span className="title">{m.title}</span>
                <span className="muted small">{m.note}</span>
                {m.price && <span className="small">{t("new.model.price", { input: m.price.input, output: m.price.output })}</span>}
                <span className="faint small mono">{m.id}</span>
              </button>
            ))}
          </div>
          <div className="card">
            <label className="field">
              {t("new.model.key")}
              <select value={key} onChange={(e) => setKeyVar(e.target.value)}>
                {Object.entries(presets.key_vars).map(([k, ok]) => (
                  <option key={k} value={k}>
                    {k} — {ok ? `✓ ${t("new.model.keySet")}` : `✗ ${t("new.model.keyMissing")}`}
                  </option>
                ))}
              </select>
              <span className="help">{t("new.model.keyHelp")}</span>
            </label>
            {!keyOk && <div className="callout warn small" style={{ marginTop: 10 }}>{t("new.model.keyMissingHelp", { name: key })}</div>}
            <details style={{ marginTop: 12 }}>
              <summary>{t("new.model.endpoint")}</summary>
              <label className="field" style={{ marginTop: 8 }}>
                <input type="text" placeholder="https://…" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
                <span className="help">{t("new.model.endpointHelp")}</span>
              </label>
            </details>
          </div>
        </div>
      )}

      {step === 2 && (
        <div className="stack">
          <h2>{t("new.size.title")}</h2>
          <div className="card stack">
            <label className="field">
              {t("new.size.name")}
              <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
            <div className="grid2">
              <label className="field">
                {t("new.size.seeds")}
                <select value={seeds} onChange={(e) => setSeeds(parseInt(e.target.value, 10))}>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n}>{n}</option>
                  ))}
                </select>
                <span className="help">{t("new.size.seedsHelp")}</span>
              </label>
              <label className="field">
                {t("new.size.cap")}
                <input type="number" min={0.01} step={0.05} value={cap} onChange={(e) => setCap(e.target.value)} />
                <span className="help">{t("new.size.capHelp")}</span>
              </label>
            </div>
            <label className="check-line">
              <input type="checkbox" checked={quick} onChange={(e) => setQuick(e.target.checked)} />
              <span>
                {t("new.size.quick")}
                <br />
                <span className="help muted small" style={{ fontWeight: 400 }}>
                  {t("new.size.quickHelp")}
                </span>
              </span>
            </label>
            {quick && (
              <label className="field" style={{ maxWidth: 220 }}>
                {t("new.size.quickN")}
                <input type="number" min={1} max={ts?.n_tasks ?? 50} value={quickN} onChange={(e) => setQuickN(Math.max(1, parseInt(e.target.value, 10) || 1))} />
              </label>
            )}
          </div>
          {err && <ErrorBox error={err} />}
        </div>
      )}

      {step === 3 && created && (
        <div className="stack">
          <h2>{t("new.review.title")}</h2>
          <div className="card small">
            <b>{t("new.review.summary")}</b>
            <div className="grid2" style={{ marginTop: 8, gap: 6 }}>
              <span className="muted">{t("new.step.tasks")}</span>
              <span>{ts?.title} — {t("new.tasks.change", { change: ts?.change || "" })}</span>
              <span className="muted">{t("new.step.model")}</span>
              <span>
                {mdl?.title} · <span className="mono">{key}</span> {keyOk ? "✓" : "✗"}
              </span>
              <span className="muted">{t("new.size.seeds")}</span>
              <span>
                {seeds}
                {quick ? ` · ${t("new.size.quick")} (${quickN})` : ""}
              </span>
            </div>
          </div>
          <div className="card">
            <StartPanel expId={created.id} estimate={created.estimate} onStarted={() => go(expPath(created.id))} />
          </div>
        </div>
      )}

      <div className="row" style={{ marginTop: 20 }}>
        {step > 0 && step < 3 && (
          <button className="btn" onClick={() => setStep(step - 1)}>
            ← {t("common.back")}
          </button>
        )}
        <span className="spacer" />
        {step < 2 && (
          <button className="btn primary" disabled={!canNext} onClick={() => setStep(step + 1)}>
            {t("common.next")} →
          </button>
        )}
        {step === 2 && (
          <button className="btn primary" disabled={!canNext || busy} onClick={create}>
            {busy ? t("new.review.creating") : t("new.review.create")}
          </button>
        )}
      </div>
    </div>
  );
}

function TaskSetChoice({
  s,
  selected,
  noIsolation,
  onSelect,
  onDownloaded,
}: {
  s: TaskSet;
  selected: boolean;
  noIsolation: boolean;
  onSelect: () => void;
  onDownloaded: () => void;
}) {
  const [err, setErr] = useState<string | null>(null);
  const dl = s.download || { status: "idle" };
  const n = useMemo(() => s.n_tasks ?? 0, [s.n_tasks]);
  return (
    <div className={`choice ${selected ? "selected" : ""} ${s.available ? "" : "disabled"}`} onClick={() => s.available && onSelect()} role="button" tabIndex={0}>
      <span className="title">{s.title}</span>
      <span className="row" style={{ gap: 6 }}>
        <span className="badge">{t("new.tasks.count", { n })}</span>
        {s.needs_docker && <span className="badge warn">{t("new.tasks.docker")}</span>}
        {s.needs_download && s.available && <span className="badge pass">{t("new.tasks.downloaded")}</span>}
      </span>
      <span className="muted small">{s.description}</span>
      <span className="small">
        <b>{t("new.tasks.change", { change: s.change })}</b>
      </span>
      {noIsolation && <span className="small" style={{ color: "var(--partial)" }}>⚠️ {t("new.tasks.noIsolation")}</span>}
      {!s.available && (
        <span className="row">
          {dl.status === "running" ? (
            <span className="small muted">
              <span className="spinner" style={{ width: 14, height: 14, verticalAlign: "middle" }} /> {t("new.tasks.downloading", { step: dl.step || "" })}
            </span>
          ) : (
            <button
              className="btn small primary"
              onClick={(e) => {
                e.stopPropagation();
                setErr(null);
                api.download(s.id).then(onDownloaded).catch((x) => setErr(String(x.message)));
              }}
            >
              ⬇ {t("new.tasks.download")}
            </button>
          )}
        </span>
      )}
      {(err || dl.status === "error") && <span className="small neg">{err || dl.error}</span>}
    </div>
  );
}
