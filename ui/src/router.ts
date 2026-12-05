import { useEffect, useState } from "react";

// Hash routes: #/  #/new  #/e/<id>  #/compare?ids=a,b  #/doctor  #/settings
export function useRoute(): { path: string; params: URLSearchParams } {
  const [hash, setHash] = useState(() => window.location.hash || "#/");
  useEffect(() => {
    const f = () => setHash(window.location.hash || "#/");
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  const raw = hash.replace(/^#/, "") || "/";
  const [path, query = ""] = raw.split("?");
  return { path, params: new URLSearchParams(query) };
}

export function go(path: string) {
  window.location.hash = path;
  window.scrollTo(0, 0);
}

export const expPath = (id: string) => `/e/${encodeURIComponent(id)}`;
