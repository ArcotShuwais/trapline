import { useCallback, useEffect, useState } from "react";
import { api, type CaseSummary, type Health } from "./api";
import { navigate, useRoute } from "./router";
import { Pill, formatUtc } from "./components/ui";
import Cases from "./pages/Cases";
import CaseDetail from "./pages/CaseDetail";
import Monitor from "./pages/Monitor";
import Graph from "./pages/Graph";
import Exports from "./pages/Exports";
import WebAgent from "./pages/WebAgent";

const NAV = [
  { key: "case", label: "CASE" },
  { key: "monitor", label: "LIVE" },
  { key: "graph", label: "MAP" },
  { key: "exports", label: "FILES" },
  { key: "web", label: "WEB" },
] as const;

export default function App() {
  const route = useRoute();
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [caseList, healthInfo] = await Promise.all([api.cases(), api.health()]);
      setCases(caseList);
      setHealth(healthInfo);
      setError("");
    } catch (caught) {
      setError((caught as Error).message);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const activeId = route.page === "cases" ? cases[0]?.id : route.caseId;
  const activeCase = cases.find((item) => item.id === activeId) ?? null;
  const navKey = route.page === "cases" ? "case" : route.page;

  async function loadDemo() {
    setBusy(true);
    try {
      const result = await api.seed();
      await load();
      if (result.case_id) navigate(`/case/${result.case_id}/graph`);
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app">
      <nav className="rail" aria-label="Cases and screens">
        <div className="rail-logo" title="TrapLine">
          TL
        </div>
        <div className="rail-sep" />
        <div className="rail-group">
          {cases.map((item) => {
            const tail = item.reference.split("-").pop() ?? item.reference;
            const isActive = item.id === activeId;
            return (
              <button
                key={item.id}
                className={`rail-case${isActive ? " active" : ""}`}
                title={`${item.reference} - ${item.category}`}
                onClick={() => navigate(`/case/${item.id}`)}
              >
                {tail}
              </button>
            );
          })}
        </div>
        {activeId ? (
          <>
            <div className="rail-sep" />
            <div className="rail-group">
              {NAV.map((item) => (
                <button
                  key={item.key}
                  className={`rail-nav${navKey === item.key ? " active" : ""}`}
                  onClick={() => navigate(`/case/${activeId}${item.key === "case" ? "" : `/${item.key}`}`)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </>
        ) : null}
      </nav>

      <div className="main">
        <header className="topbar">
          <span className="brand">TrapLine</span>
          <span className="sep" />
          <span className="micro">Cyber crime case console</span>
          {activeCase ? (
            <>
              <span className="sep" />
              <span className="mono" style={{ fontSize: 12 }}>
                {activeCase.reference}
              </span>
              <span className="hint">{activeCase.category}</span>
            </>
          ) : null}
          <span className="spacer" />
          {health ? (
            <Pill tone={health.llm_mode === "mock" ? "cyan" : "green"}>
              Reply model: {health.llm_mode === "mock" ? "offline mock (no key)" : health.llm_mode}
            </Pill>
          ) : null}
          <span className="hint nowrap">All times UTC</span>
          <button className="btn small" disabled={busy} onClick={() => void load()}>
            Refresh
          </button>
          <button className="btn small primary" disabled={busy} onClick={() => void loadDemo()}>
            Load demo case
          </button>
        </header>

        {error ? (
          <div style={{ padding: "8px 14px 0" }}>
            <div className="banner red">
              <span className="banner-title">The API did not answer</span>
              <span>{error}. Check that ./scripts/dev.sh is running.</span>
            </div>
          </div>
        ) : null}

        {route.page === "cases" || !activeId ? (
          <Cases
            cases={cases}
            busy={busy}
            onOpen={(id) => navigate(`/case/${id}`)}
            onLoadDemo={() => void loadDemo()}
            onCreate={async (body) => {
              const created = await api.createCase(body);
              await load();
              navigate(`/case/${created.id}`);
            }}
          />
        ) : route.page === "monitor" ? (
          <Monitor caseId={route.caseId} />
        ) : route.page === "graph" ? (
          <Graph caseId={route.caseId} />
        ) : route.page === "web" ? (
          <WebAgent caseId={route.caseId} />
        ) : route.page === "exports" ? (
          <Exports caseId={route.caseId} />
        ) : (
          <CaseDetail caseId={route.caseId} />
        )}

        {activeCase && route.page !== "cases" ? (
          <div className="hint" style={{ padding: "0 14px 10px" }}>
            Opened {formatUtc(activeCase.created_at)}. Synthetic demo data only.
          </div>
        ) : null}
      </div>
    </div>
  );
}
