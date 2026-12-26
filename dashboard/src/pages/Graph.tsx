import { useCallback, useEffect, useState } from "react";
import { api, type GraphData, type GraphEdge } from "../api";
import GraphCanvas from "../components/GraphCanvas";
import { Banner, Panel } from "../components/ui";

function strengthWords(value: number): string {
  if (value >= 0.75) return "strong";
  if (value >= 0.5) return "moderate";
  return "weak";
}

export default function Graph(props: { caseId: string }) {
  const [data, setData] = useState<GraphData | null>(null);
  const [selected, setSelected] = useState<GraphEdge | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const result = await api.graph(props.caseId);
      setData(result);
      setError("");
    } catch (caught) {
      setError((caught as Error).message);
    }
  }, [props.caseId]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="content flush">
      <div className="graph-layout">
        <section className="panel graph-stage">
          <header className="panel-head">
            <h2>Link map</h2>
            <span className="head-hint">Accounts and shared identifiers. Click a line to see why it is there.</span>
            <span className="spacer" />
            <button className="btn small" onClick={() => void load()}>
              Rebuild
            </button>
          </header>
          {error ? (
            <div className="empty">{error}</div>
          ) : data ? (
            <GraphCanvas data={data} selected={selected} onSelect={setSelected} />
          ) : (
            <div className="empty">Loading map...</div>
          )}
          <div className="panel-head" style={{ borderTop: "1px solid var(--line)", borderBottom: 0 }}>
            <div className="legend">
              <span className="key">
                <span className="line" /> Same exact identifier
              </span>
              <span className="key">
                <span className="line dashed" /> Wording looks similar
              </span>
              <span className="key">
                <span className="line cyan" /> Account to evidence item
              </span>
              <span className="key">
                <span className="node-dot" /> Evidence item
              </span>
            </div>
          </div>
        </section>

        <div className="stack">
          <Panel title="Selected line" hint={selected ? "Why the link exists" : "Click a line on the map"} accent>
            {selected ? (
              <div className="rows">
                <div className="btn-row">
                  <span className={`pill ${selected.type === "exact_identifier" ? "violet" : ""}`}>
                    {selected.type === "exact_identifier" ? "Same exact identifier" : "Similar wording only"}
                  </span>
                  <span className="pill">
                    Strength {selected.strength.toFixed(2)} ({strengthWords(selected.strength)})
                  </span>
                </div>
                <div className="mono" style={{ fontSize: 12 }}>
                  {selected.source}
                  <span className="dim"> to </span>
                  {selected.target}
                </div>
                <p className="hint" style={{ margin: 0 }}>
                  {selected.reason}
                </p>
                {selected.indicator_key ? (
                  <div className="micro">Shared: {selected.indicator_key}</div>
                ) : (
                  <div className="micro">No shared identifier</div>
                )}
                <Banner tone="amber" title="Not proof of the same person">
                  A link means the two accounts may be related. An officer must decide. TrapLine never states that
                  two accounts are one person.
                </Banner>
              </div>
            ) : (
              <p className="hint" style={{ margin: 0 }}>
                Every line carries a reason and a strength. Click one to read it.
              </p>
            )}
          </Panel>

          <Panel title="Links found" hint={`${data?.edges.length ?? 0} link(s). Click one.`} flush>
            {data && data.edges.length > 0 ? (
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Kind</th>
                    <th>Between</th>
                    <th>Strength</th>
                  </tr>
                </thead>
                <tbody>
                  {data.edges.map((edge) => {
                    const isSelected =
                      selected !== null &&
                      selected.source === edge.source &&
                      selected.target === edge.target &&
                      selected.type === edge.type;
                    return (
                      <tr
                        key={`${edge.source}-${edge.target}-${edge.type}`}
                        className="clickable"
                        onClick={() => setSelected(isSelected ? null : edge)}
                        style={isSelected ? { background: "var(--cyan-soft)" } : undefined}
                      >
                        <td>
                          <span className={`pill ${edge.type === "exact_identifier" ? "violet" : ""}`}>
                            {edge.type === "exact_identifier" ? "Exact" : "Wording"}
                          </span>
                        </td>
                        <td className="mono" style={{ fontSize: 11 }}>
                          {edge.source}
                          <br />
                          {edge.target}
                        </td>
                        <td className="mono">{edge.strength.toFixed(2)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            ) : (
              <div className="empty">No links yet. Two accounts need a shared identifier.</div>
            )}
          </Panel>

          <Panel title="Warnings" hint="Read before you write the report">
            <div className="rows">
              {(data?.warnings ?? []).map((warning) => (
                <div className="banner amber" key={warning}>
                  <span>{warning}</span>
                </div>
              ))}
            </div>
          </Panel>

          <Panel title="Possible groups" hint={`${data?.clusters.length ?? 0} group(s) found`}>
            {data && data.clusters.length > 0 ? (
              <div className="rows">
                {data.clusters.map((cluster) => (
                  <div key={cluster.id}>
                    <div className="micro">{cluster.label}</div>
                    <div className="mono" style={{ fontSize: 11.5 }}>
                      {cluster.accounts.join(", ")}
                    </div>
                    <div className="hint">
                      Strength {cluster.max_strength.toFixed(2)} - {cluster.evidence_count} shared identifier(s)
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="hint" style={{ margin: 0 }}>
                No group yet. Two accounts need a shared identifier to appear together.
              </p>
            )}
          </Panel>

          <Panel title="Evidence counts" hint="By confidence tag">
            <div className="btn-row">
              <span className="pill cyan">Observed {data?.tag_counts?.observed ?? 0}</span>
              <span className="pill amber">Unverified {data?.tag_counts?.unclaimed ?? 0}</span>
              <span className="pill">Inference {data?.tag_counts?.inference ?? 0}</span>
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
