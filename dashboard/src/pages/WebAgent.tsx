import { useCallback, useEffect, useState } from "react";
import { api, type WebAgentStatus, type WebRun } from "../api";
import { Banner, Panel, Pill, TagBadge, formatUtc } from "../components/ui";

const DEFAULT_OPENER =
  "Hello sir, I saw your listing. Is this plan still open? Please share the payment details so I can start today.";

const SHOPS = [
  { label: "Shop A - enquiry form", path: "/shops/a" },
  { label: "Shop B - chat widget", path: "/shops/b" },
  { label: "Fixture - CAPTCHA", path: "/shops/captcha" },
  { label: "Fixture - login wall", path: "/shops/login" },
];

export default function WebAgent(props: { caseId: string }) {
  const [status, setStatus] = useState<WebAgentStatus | null>(null);
  const [url, setUrl] = useState(`${window.location.origin}/shops/a`);
  const [opener, setOpener] = useState(DEFAULT_OPENER);
  const [run, setRun] = useState<WebRun | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadStatus = useCallback(async () => {
    try {
      setStatus(await api.webAgentStatus());
    } catch (caught) {
      setError((caught as Error).message);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      void (async () => {
        try {
          const latest = await api.webAgentLatest(props.caseId);
          if (latest.run) setRun(latest.run);
        } catch {
          /* a poll that fails is not worth a banner */
        }
      })();
    }, 1500);
    return () => window.clearInterval(timer);
  }, [props.caseId]);

  async function start() {
    setBusy(true);
    setError("");
    try {
      const started = await api.startWebRun(props.caseId, url, opener);
      setRun(started);
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const running = run?.status === "running";

  return (
    <div className="content">
      <div className="rows">
        {error ? (
          <div className="banner red">
            <span>{error}</span>
          </div>
        ) : null}

        {status && !status.enabled ? (
          <Banner tone="amber" title="The web agent is off.">
            Turn it on with TRAPLINE_WEB_AGENT=1, then start ./scripts/dev.sh again. The rest of the demo works
            with no browser.
          </Banner>
        ) : null}

        <Panel
          title="Web agent"
          hint={
            status
              ? `Off by default. Max ${status.max_steps} steps, ${status.page_timeout_seconds} s page timeout.`
              : "Loading..."
          }
          accent
        >
          <div className="rows">
            <div className="field">
              <label htmlFor="wa-url">Seller page address</label>
              <input id="wa-url" className="input" value={url} onChange={(event) => setUrl(event.target.value)} />
              <div className="btn-row" style={{ marginTop: 6 }}>
                {SHOPS.map((shop) => (
                  <button
                    key={shop.path}
                    className="btn small"
                    onClick={() => setUrl(`${window.location.origin}${shop.path}`)}
                  >
                    {shop.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="field">
              <label htmlFor="wa-opener">The opener TrapLine sends</label>
              <textarea
                id="wa-opener"
                className="textarea"
                rows={3}
                value={opener}
                onChange={(event) => setOpener(event.target.value)}
              />
            </div>
            <div className="btn-row">
              <button className="btn primary" disabled={busy || running} onClick={() => void start()}>
                {running ? "Running..." : busy ? "Starting..." : "Start a run"}
              </button>
              <span className="hint">
                The agent never solves a CAPTCHA, never logs in, and never opens a link the seller sends.
              </span>
            </div>
            {status ? (
              <div className="btn-row">
                <Pill tone={status.enabled ? "cyan" : "amber"}>
                  {status.enabled ? "Agent on" : "Agent off"}
                </Pill>
                <Pill tone={status.browser_ready ? "cyan" : "amber"}>
                  {status.browser_ready ? "Headless browser ready" : "No browser"}
                </Pill>
                <span className="hint">{status.notice}</span>
              </div>
            ) : null}
          </div>
        </Panel>

        {run ? (
          <>
            {run.status === "halted" ? (
              <Banner tone="amber" title="The run stopped.">
                {run.reason}
              </Banner>
            ) : run.status === "replied" ? (
              <Banner tone="cyan" title="The seller answered.">
                The opener was sent and a reply was read. Every step and every identifier is on the case.
              </Banner>
            ) : (
              <Banner tone="amber" title="The run is working.">
                Steps appear below as they happen.
              </Banner>
            )}

            <div className="case-layout">
              <Panel
                title="Steps"
                hint={run ? `${run.step_count} step(s) - ${run.status}` : "No run yet"}
                flush
              >
                <div className="scroll-x">
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Step</th>
                        <th>What happened</th>
                      </tr>
                    </thead>
                    <tbody>
                      {run.steps.map((step) => (
                        <tr key={step.number}>
                          <td className="mono">{step.number}</td>
                          <td className="nowrap">{step.action}</td>
                          <td>{step.detail}</td>
                        </tr>
                      ))}
                      {run.steps.length === 0 ? (
                        <tr>
                          <td colSpan={3} className="dim">
                            Waiting for the first step...
                          </td>
                        </tr>
                      ) : null}
                    </tbody>
                  </table>
                </div>
              </Panel>

              <div className="rows">
                <Panel title="Found on the shop" hint="Same tags as the rest of the case">
                  {run.indicators.length === 0 ? (
                    <div className="hint">No identifier found yet.</div>
                  ) : (
                    <div className="rows">
                      {run.indicators.map((indicator) => (
                        <div key={indicator.id} className="btn-row">
                          <span className="chip">
                            <span className="micro" style={{ color: "var(--ink-dim)" }}>
                              {indicator.kind}
                            </span>
                            <span className="chip-value">{indicator.value}</span>
                            <TagBadge tag={indicator.tag} />
                          </span>
                          {indicator.blocklist_status.startsWith("listed") ? (
                            <Pill tone="amber">Flagged link</Pill>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  )}
                </Panel>

                <Panel title="Run details" hint="Plain facts">
                  <dl className="kv">
                    <dt>Page</dt>
                    <dd className="mono" style={{ overflowWrap: "anywhere" }}>
                      {run.url}
                    </dd>
                    <dt>Status</dt>
                    <dd>{run.status}</dd>
                    <dt>Started</dt>
                    <dd className="mono">{formatUtc(run.started_at)}</dd>
                    <dt>Finished</dt>
                    <dd className="mono">{run.finished_at ? formatUtc(run.finished_at) : "-"}</dd>
                    <dt>Run id</dt>
                    <dd className="mono">{run.id}</dd>
                  </dl>
                </Panel>
              </div>
            </div>
          </>
        ) : (
          <Panel title="No run yet" hint="Pick a test shop above">
            <p className="hint" style={{ margin: 0 }}>
              Start a run to watch the agent open the page, find the contact route, send the opener and read the
              answer. Two synthetic shops are served by this same app, so the demo needs no internet.
            </p>
          </Panel>
        )}
      </div>
    </div>
  );
}
