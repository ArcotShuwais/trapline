// Tiny hash router. No dependency, works from any static host and the phone preview.

import { useEffect, useState } from "react";

export type Route =
  | { page: "cases" }
  | { page: "case" | "monitor" | "graph" | "exports" | "web"; caseId: string };

export function parseHash(hash: string): Route {
  const clean = hash.replace(/^#\/?/, "");
  const parts = clean.split("/").filter(Boolean);
  if (parts.length === 0) return { page: "cases" };
  if (parts[0] === "case" && parts[1]) {
    const page = (parts[2] as "monitor" | "graph" | "exports" | "web" | undefined) ?? "case";
    return {
      page: ["monitor", "graph", "exports", "web"].includes(page) ? page : "case",
      caseId: parts[1],
    };
  }
  return { page: "cases" };
}

export function navigate(path: string): void {
  window.location.hash = path;
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));
  useEffect(() => {
    const onChange = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}
