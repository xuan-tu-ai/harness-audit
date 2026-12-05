import { useEffect, useState } from "react";
import { api, Info } from "./api";
import { t, useLocale } from "./i18n";
import ComparePage from "./pages/Compare";
import DoctorPage from "./pages/Doctor";
import ExperimentPage from "./pages/Experiment";
import ExperimentsPage from "./pages/Experiments";
import NewExperimentPage from "./pages/NewExperiment";
import SettingsPage from "./pages/Settings";
import { useRoute } from "./router";
import { applyTheme, getTheme } from "./theme";

const Logo = () => (
  <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden>
    <rect width="32" height="32" rx="8" fill="var(--brand)" />
    <path d="M8 17.5l5 5 11-12" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

export default function App() {
  useLocale();
  const { path, params } = useRoute();
  const [info, setInfo] = useState<Info | null>(null);
  useEffect(() => {
    applyTheme(getTheme());
    api.info().then(setInfo).catch(() => setInfo(null));
  }, []);

  let page;
  let active = "experiments";
  if (path === "/new") {
    page = <NewExperimentPage />;
    active = "new";
  } else if (path.startsWith("/e/")) {
    page = <ExperimentPage id={decodeURIComponent(path.slice(3))} />;
  } else if (path === "/compare") {
    page = <ComparePage ids={(params.get("ids") || "").split(",").filter(Boolean)} />;
    active = "compare";
  } else if (path === "/doctor") {
    page = <DoctorPage />;
    active = "doctor";
  } else if (path === "/settings") {
    page = <SettingsPage info={info} />;
    active = "settings";
  } else {
    page = <ExperimentsPage />;
  }

  const link = (key: string, href: string, label: string, icon: string, cls = "") => (
    <a href={`#${href}`} className={`${active === key ? "active" : ""} ${cls}`}>
      <span aria-hidden>{icon}</span> {label}
    </a>
  );

  return (
    <div className="shell">
      <aside className="sidebar">
        <a href="#/" className="brand">
          <Logo />
          <span>
            harness-audit
            <small>{t("app.tagline")}</small>
          </span>
        </a>
        <nav className="nav">
          {link("new", "/new", t("nav.new"), "＋", "new")}
          {link("experiments", "/", t("nav.experiments"), "🧪")}
          {link("compare", "/compare", t("nav.compare"), "⚖️")}
          {link("doctor", "/doctor", t("nav.doctor"), "🩺")}
          {link("settings", "/settings", t("nav.settings"), "⚙️")}
        </nav>
        <div className="foot">{info ? `v${info.version}` : ""}</div>
      </aside>
      <main className="main">{page}</main>
    </div>
  );
}
