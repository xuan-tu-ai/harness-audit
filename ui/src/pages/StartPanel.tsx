import { useState } from "react";
import { api, Estimate } from "../api";
import { usd } from "../components";
import { t, useLocale } from "../i18n";

// Cost estimate plus the spending limit and parallelism, then Start.
export default function StartPanel({
  expId,
  estimate,
  onStarted,
  defaultConcurrency = 2,
}: {
  expId: string;
  estimate: Estimate;
  onStarted: () => void;
  defaultConcurrency?: number;
}) {
  useLocale();
  const suggested = Math.max(0.5, Math.min(estimate.worst_usd || 1, Math.ceil(estimate.typical_usd * 300) / 100));
  const [maxCost, setMaxCost] = useState<string>(suggested.toFixed(2));
  const [conc, setConc] = useState(defaultConcurrency);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const value = parseFloat(maxCost);
  const tooLow = !(value > 0) || value < estimate.per_run_cap_usd * Math.min(conc, Math.max(1, estimate.to_run));

  const start = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api.start(expId, value, conc);
      onStarted();
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="stack">
      <div className="grid2">
        <div className="kpi">
          <div className="label">{t("new.review.estimate")}</div>
          <div className="value">{t("new.review.typical", { usd: usd(estimate.typical_usd) })}</div>
          <div className="small muted">{t("new.review.worst", { usd: usd(estimate.worst_usd) })}</div>
        </div>
        <div className="kpi">
          <div className="label">{t("common.runs")}</div>
          <div className="value">{t("new.review.jobs", { n: estimate.n_jobs, tasks: estimate.n_tasks })}</div>
          {estimate.cached > 0 && <div className="small muted">{t("new.review.cachedNote", { n: estimate.cached })}</div>}
        </div>
      </div>
      <div className="grid2">
        <label className="field">
          {t("new.review.maxCost")}
          <input type="number" min={0.01} step={0.5} value={maxCost} onChange={(e) => setMaxCost(e.target.value)} />
          <span className="help">{t("new.review.maxCostHelp")}</span>
        </label>
        <label className="field">
          {t("new.review.concurrency")}
          <select value={conc} onChange={(e) => setConc(parseInt(e.target.value, 10))}>
            {[1, 2, 3, 4].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
      </div>
      {tooLow && (
        <div className="callout warn small">
          {`$${(estimate.per_run_cap_usd * Math.min(conc, Math.max(1, estimate.to_run))).toFixed(2)}+`} — {t("new.size.capHelp")}
        </div>
      )}
      {err && <div className="callout fail small">{err}</div>}
      <div className="row">
        <button className="btn primary" onClick={start} disabled={busy || !(value > 0)}>
          ▶ {t("new.review.start", { usd: usd(value || 0) })}
        </button>
      </div>
    </div>
  );
}
