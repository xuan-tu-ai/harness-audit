import { api } from "../api";
import { CopyButton, ErrorBox, Loading, useAsync } from "../components";
import { Key, t, useLocale } from "../i18n";

const ICON = { ok: "✅", warn: "⚠️", fail: "❌" } as const;

export default function DoctorPage() {
  useLocale();
  const { data, error, loading, reload } = useAsync(api.doctor, []);
  return (
    <div>
      <div className="page-head">
        <div>
          <h1>{t("doctor.title")}</h1>
          <div className="sub">{t("doctor.help")}</div>
        </div>
        <button className="btn" onClick={reload} disabled={loading}>
          ↻ {t("doctor.recheck")}
        </button>
      </div>
      {loading && !data && <Loading />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      <div className="stack">
        {(data || []).map((c) => (
          <div key={c.id} className="card tight">
            <div className="row">
              <span style={{ fontSize: 18 }}>{ICON[c.status]}</span>
              <b>{t(`doctor.${c.id}` as Key)}</b>
              <span className={`badge ${c.status}`}>{t(`check.${c.status === "ok" ? "pass" : c.status}` as Key)}</span>
            </div>
            <p className="muted small" style={{ margin: "6px 0 0 30px" }}>
              {c.message}
            </p>
            {c.fix && c.status !== "ok" && (
              <div className="row" style={{ margin: "8px 0 0 30px" }}>
                <span className="small">{t("doctor.fix")}:</span>
                <code className="small" style={{ background: "var(--panel-2)", padding: "3px 8px", borderRadius: 6 }}>
                  {c.fix}
                </code>
                <CopyButton text={c.fix} />
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
