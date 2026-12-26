import { useCallback, useEffect, useState } from "react";
import { api, type ConnectorStatus } from "../api";
import { Panel, Pill } from "./ui";

function tone(status: ConnectorStatus): "cyan" | "amber" | undefined {
  if (status.connected) return "cyan";
  if (status.state === "invalid_token" || status.state === "unreachable") return "amber";
  return undefined;
}

export default function Connectors() {
  const [items, setItems] = useState<ConnectorStatus[]>([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api.connectors();
      setItems(data.connectors);
      setNotice(data.notice);
      setError("");
    } catch (caught) {
      setError((caught as Error).message);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function checkTelegram() {
    setBusy(true);
    try {
      await api.checkTelegram();
      await load();
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel
      title="Platform connections"
      hint="Which platforms are live. Saved tokens are never shown."
      flush
      actions={
        <button className="btn small" disabled={busy} onClick={() => void checkTelegram()}>
          {busy ? "Checking..." : "Check Telegram"}
        </button>
      }
    >
      {error ? <div className="banner red">{error}</div> : null}
      <div className="scroll-x">
        <table className="tbl">
          <thead>
            <tr>
              <th>Platform</th>
              <th>State</th>
              <th>What it means</th>
              <th>Needs</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.slug}>
                <td className="nowrap">{item.label}</td>
                <td className="nowrap">
                  <Pill tone={tone(item)}>{item.state_label}</Pill>
                </td>
                <td>
                  <div style={{ fontWeight: 500 }}>{item.headline}</div>
                  <div className="hint" style={{ marginTop: 2 }}>
                    {item.detail}
                  </div>
                </td>
                <td className="mono dim" style={{ fontSize: 11 }}>
                  {item.needs.length > 0 ? item.needs.join(", ") : "-"}
                </td>
              </tr>
            ))}
            {items.length === 0 ? (
              <tr>
                <td colSpan={4} className="dim">
                  No connector information yet.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
      <div className="hint" style={{ padding: "8px 12px 10px", borderTop: "1px solid var(--line)" }}>
        {notice || "With no tokens every screen works as before. Nothing is sent anywhere."}
      </div>
    </Panel>
  );
}
