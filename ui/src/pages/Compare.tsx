import { useMemo, useState } from "react";
import { api } from "../api";
import { ErrorBox, Forest, Loading, pct, pts, usd, useAsync, VerdictBadge } from "../components";
import { Key, t, useLocale } from "../i18n";
import { go } from "../router";

const CLAIMS = ["Selection", "Activation", "Attribution", "Improvement"] as const;

export default function ComparePage({ ids }: { ids: string[] }) {
  useLocale();
  const all = useAsync(api.experiments, []);
  const picked = useAsync(() => (ids.length >= 2 ? api.compare(ids) : Promise.resolve(null)), [ids.join(",")]);
  const withResults = (all.data || []).filter((e) => e.headline?.n_runs);

  const toggle = (id: string) => {
    const next = ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id];
    go(`/compare?ids=${next.map(encodeURIComponent).join(",")}`);
  };

  const exps = picked.data?.experiments || [];
  const [showAll, setShowAll] = useState(false);
  const shared = useMemo(() => {
    const maps = exps.map((e) => new Map(e.per_task.map((r) => [r.task_id, r.diff])));
    const tasks = new Set<string>();
    exps.forEach((e) => e.per_task.forEach((r) => tasks.add(r.task_id)));
    return [...tasks]
      .filter((tk) => maps.filter((m) => m.has(tk)).length >= 2)
      .map((tk) => ({ task: tk, diffs: maps.map((m) => m.get(tk)) }))
      .map((r) => {
        const v = r.diffs.filter((d): d is number => d != null);
        return { ...r, spread: v.length ? Math.max(...v) - Math.min(...v) : 0 };
      })
      .sort((a, b) => b.spread - a.spread || a.task.localeCompare(b.task));
  }, [exps]);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>{t("compare.title")}</h1>
          <div className="sub">{t("compare.pick")}</div>
        </div>
      </div>
      {all.loading && !all.data && <Loading />}
      {all.error && <ErrorBox error={all.error} />}
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="choices" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))" }}>
          {withResults.map((e) => (
            <label key={e.id} className={`choice ${ids.includes(e.id) ? "selected" : ""}`} style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
              <input type="checkbox" checked={ids.includes(e.id)} onChange={() => toggle(e.id)} />
              <span>
                <span className="title">{e.title}</span>
                <br />
                <span className="small muted">{e.model || e.headline?.models.join(", ")}</span>
              </span>
            </label>
          ))}
        </div>
      </div>
      {picked.loading && ids.length >= 2 && <Loading />}
      {picked.error && <ErrorBox error={picked.error} />}
      {exps.length >= 2 && (
        <div className="stack">
          <div className="card">
            <h2>{t("compare.delta")}</h2>
            <Forest items={exps.map((e) => ({ label: e.title, d: e.headline?.delta }))} />
          </div>
          <div className="card table-wrap">
            <table>
              <thead>
                <tr>
                  <th></th>
                  {exps.map((e) => (
                    <th key={e.id}>{e.title}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <Row label={t("compare.model")} cells={exps.map((e) => e.model || e.headline?.models.join(", ") || "—")} />
                <Row label={t("compare.tasks")} cells={exps.map((e) => String(e.headline?.n_tasks ?? "—"))} />
                <Row label={t("compare.runs")} cells={exps.map((e) => String(e.headline?.n_runs ?? "—"))} />
                <Row label={t("compare.passA")} cells={exps.map((e) => pct(e.headline?.A.mean))} />
                <Row label={t("compare.passB")} cells={exps.map((e) => pct(e.headline?.B.mean))} />
                <Row
                  label={t("compare.delta")}
                  cells={exps.map((e) => (e.headline?.delta ? `${pts(e.headline.delta.mean)} [${pts(e.headline.delta.ci_low)}, ${pts(e.headline.delta.ci_high)}]` : "—"))}
                />
                <Row label={t("compare.cost")} cells={exps.map((e) => usd(e.headline?.cost_usd))} />
                {CLAIMS.map((c) => (
                  <tr key={c}>
                    <td className="muted">{t(`claim.${c}` as Key)}</td>
                    {exps.map((e) => (
                      <td key={e.id}>{e.headline?.verdicts ? <VerdictBadge verdict={e.headline.verdicts[c]} /> : "—"}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {shared.length > 0 && (
            <div className="card table-wrap">
              <h2>{t("compare.shared")}</h2>
              <p className="muted small">{t("compare.sharedHelp")}</p>
              <table>
                <thead>
                  <tr>
                    <th>{t("tasks.task")}</th>
                    {exps.map((e) => (
                      <th key={e.id} className="num">
                        {e.title}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(showAll ? shared : shared.slice(0, 15)).map((r) => (
                    <tr key={r.task}>
                      <td className="mono small">{r.task}</td>
                      {r.diffs.map((d, i) => (
                        <td key={i} className={`num ${(d ?? 0) > 1e-9 ? "pos" : (d ?? 0) < -1e-9 ? "neg" : ""}`}>
                          {d == null ? "—" : pts(d)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              {shared.length > 15 && (
                <button className="btn small ghost" style={{ marginTop: 8 }} onClick={() => setShowAll(!showAll)}>
                  {showAll ? "−" : `+ ${shared.length - 15}`}
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function Row({ label, cells }: { label: string; cells: string[] }) {
  return (
    <tr>
      <td className="muted">{label}</td>
      {cells.map((c, i) => (
        <td key={i}>{c}</td>
      ))}
    </tr>
  );
}
