import { useState } from "react";
import type { CaseSummary } from "../api";
import Connectors from "../components/Connectors";
import { Panel, Pill, STATUS_PLAIN, formatUtc, relative } from "../components/ui";

export default function Cases(props: {
  cases: CaseSummary[];
  busy: boolean;
  onOpen: (id: string) => void;
  onLoadDemo: () => void;
  onCreate: (body: { category: string; subject_profile: string }) => Promise<void>;
}) {
  const [formOpen, setFormOpen] = useState(false);
  const [category, setCategory] = useState("investment fraud");
  const [profile, setProfile] = useState("");
  const [saving, setSaving] = useState(false);

  async function create() {
    setSaving(true);
    try {
      await props.onCreate({ category, subject_profile: profile });
      setFormOpen(false);
      setProfile("");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="content">
      <div className="rows">
        {props.cases.length === 0 ? (
          <div className="banner amber">
            <span className="banner-title">No cases yet</span>
            <span>
              Press "Load demo case" to add one synthetic case with three suspect accounts. Nothing real is used.
            </span>
          </div>
        ) : null}

        <Panel
          title="Cases"
          hint="Pick a case to open it. A case holds one suspect, the approved scope, the chats and the evidence."
          flush
          accent
          actions={
            <div className="btn-row">
              <button className="btn small" onClick={() => setFormOpen((open) => !open)}>
                {formOpen ? "Close" : "New case"}
              </button>
              <button className="btn small" disabled={props.busy} onClick={props.onLoadDemo}>
                Load demo case
              </button>
            </div>
          }
        >
          {formOpen ? (
            <div style={{ padding: "10px 12px", borderBottom: "1px solid var(--line)" }}>
              <div className="form-row">
                <div className="field" style={{ flex: 1 }}>
                  <label htmlFor="nc-cat">Type of crime</label>
                  <input
                    id="nc-cat"
                    className="input"
                    value={category}
                    onChange={(event) => setCategory(event.target.value)}
                  />
                </div>
              </div>
              <div className="field">
                <label htmlFor="nc-prof">What the complaint says</label>
                <textarea
                  id="nc-prof"
                  className="textarea"
                  rows={2}
                  value={profile}
                  onChange={(event) => setProfile(event.target.value)}
                />
              </div>
              <div className="btn-row">
                <button className="btn primary" disabled={saving} onClick={() => void create()}>
                  {saving ? "Saving..." : "Open this case"}
                </button>
                <span className="hint">
                  A case number is made for you. Approve the scope before any reply is allowed. Synthetic data only.
                </span>
              </div>
            </div>
          ) : null}

          {props.cases.length === 0 ? (
            <div className="empty">No cases open. Press "New case" or "Load demo case".</div>
          ) : (
            <div className="scroll-x">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Case number</th>
                    <th>Type of crime</th>
                    <th>Status</th>
                    <th>Chats</th>
                    <th>Last activity</th>
                    <th>Opened (UTC)</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {props.cases.map((item) => (
                    <tr key={item.id} className="clickable" onClick={() => props.onOpen(item.id)}>
                      <td className="mono">{item.reference}</td>
                      <td>{item.category}</td>
                      <td>
                        <Pill tone={item.status === "scope_approved" ? "cyan" : "amber"}>
                          {STATUS_PLAIN[item.status] ?? item.status}
                        </Pill>
                      </td>
                      <td className="mono">{item.conversation_count ?? 0}</td>
                      <td>{relative(item.last_activity_at)}</td>
                      <td className="mono dim">{formatUtc(item.created_at)}</td>
                      <td className="dim nowrap">Open</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        <div className="cols-2">
          <Panel title="How a case works" hint="Four steps, in order">
            <ol className="hint" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7 }}>
              <li>Open the case and record the suspect details.</li>
              <li>Approve the scope. Until then TrapLine never replies.</li>
              <li>Run the decoy chat and watch the evidence tags.</li>
              <li>Link accounts on the map, then export the case file.</li>
            </ol>
          </Panel>
          <Panel title="Safety rules in this build" hint="Fixed in the backend">
            <ul className="hint" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7 }}>
              <li>All data is synthetic. No real phone numbers or accounts.</li>
              <li>No money is ever sent. No suspicious link is ever opened.</li>
              <li>Two accounts are never declared the same person by the machine.</li>
              <li>Every export carries a SHA-256 hash so a changed file is easy to spot.</li>
            </ul>
          </Panel>
        </div>

        <Connectors />
      </div>
    </div>
  );
}
