import { useState } from "react";
import { api, Info } from "../api";
import { LOCALES, Locale, setLocale, t, useLocale } from "../i18n";
import { expPath, go } from "../router";
import { applyTheme, getTheme, Theme } from "../theme";

export default function SettingsPage({ info }: { info: Info | null }) {
  const locale = useLocale();
  const [theme, setTheme] = useState<Theme>(getTheme());
  const [path, setPath] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const add = async () => {
    setErr(null);
    try {
      const r = await api.addLibrary(path.trim());
      go(expPath(r.id));
    } catch (e) {
      setErr(String((e as Error).message));
    }
  };
  const demo = async () => {
    const r = await api.demo();
    setMsg(r.created.length ? `+${r.created.length}` : "✓");
  };

  return (
    <div>
      <div className="page-head">
        <h1>{t("settings.title")}</h1>
      </div>
      <div className="stack" style={{ maxWidth: 720 }}>
        <div className="card grid2">
          <label className="field">
            {t("settings.language")}
            <select value={locale} onChange={(e) => setLocale(e.target.value as Locale)}>
              {Object.entries(LOCALES).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            {t("settings.theme")}
            <select
              value={theme}
              onChange={(e) => {
                const v = e.target.value as Theme;
                setTheme(v);
                applyTheme(v);
              }}
            >
              {(["system", "light", "dark"] as Theme[]).map((v) => (
                <option key={v} value={v}>
                  {t(`settings.theme.${v}`)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="card stack" style={{ gap: 10 }}>
          <label className="field">
            {t("settings.addFolder")}
            <span className="row">
              <input type="text" placeholder="/path/to/results" value={path} onChange={(e) => setPath(e.target.value)} style={{ flex: 1 }} />
              <button className="btn" onClick={add} disabled={!path.trim()}>
                {t("settings.add")}
              </button>
            </span>
            <span className="help">{t("settings.addFolderHelp")}</span>
          </label>
          {err && <div className="callout fail small">{err}</div>}
        </div>
        <div className="card row">
          <div>
            <b>{t("settings.demo")}</b>
            <div className="muted small">{t("settings.demoHelp")}</div>
          </div>
          <span className="spacer" />
          {msg && <span className="muted">{msg}</span>}
          <button className="btn" onClick={demo}>
            {t("list.loadDemo")}
          </button>
        </div>
        <div className="card small">
          <div className="row">
            <span className="muted">{t("settings.data")}</span>
            <span className="spacer" />
            <code>{info?.home ?? "—"}</code>
          </div>
          <div className="row" style={{ marginTop: 6 }}>
            <span className="muted">{t("settings.version")}</span>
            <span className="spacer" />
            <code>{info?.version ?? "—"}</code>
          </div>
        </div>
      </div>
    </div>
  );
}
