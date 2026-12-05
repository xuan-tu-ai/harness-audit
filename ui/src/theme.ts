export type Theme = "system" | "light" | "dark";

export function getTheme(): Theme {
  try {
    const v = localStorage.getItem("ha.theme");
    if (v === "light" || v === "dark") return v;
  } catch {
    /* storage blocked */
  }
  return "system";
}

export function applyTheme(t: Theme) {
  if (t === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = t;
  try {
    localStorage.setItem("ha.theme", t);
  } catch {
    /* storage blocked */
  }
}
