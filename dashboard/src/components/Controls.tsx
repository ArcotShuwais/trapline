import { useState } from "react";
import { api, type Conversation } from "../api";

// Officer controls. Every button calls the backend, so the rules live there too.
export default function Controls(props: {
  conversation: Conversation;
  onChanged: () => void;
  showSimulate?: boolean;
}) {
  const { conversation } = props;
  const [notice, setNotice] = useState<{ tone: "ok" | "bad"; text: string } | null>(null);
  const [officerText, setOfficerText] = useState("");
  const [suspectText, setSuspectText] = useState("");
  const [busy, setBusy] = useState(false);

  const status = conversation.status;
  const stopped = status === "stopped";

  async function act(action: "pause" | "resume" | "takeover" | "release" | "stop") {
    setBusy(true);
    try {
      await api.control(conversation.id, action);
      setNotice({ tone: "ok", text: `Done. Chat is now: ${labelFor(action)}.` });
      props.onChanged();
    } catch (error) {
      setNotice({ tone: "bad", text: (error as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function sendOfficer() {
    if (!officerText.trim()) return;
    setBusy(true);
    try {
      await api.officerMessage(conversation.id, officerText.trim());
      setOfficerText("");
      setNotice({ tone: "ok", text: "Your message is saved in the case file." });
      props.onChanged();
    } catch (error) {
      setNotice({ tone: "bad", text: (error as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function simulateSuspect() {
    if (!suspectText.trim()) return;
    setBusy(true);
    try {
      const result = await api.inbound(conversation.id, suspectText.trim());
      setSuspectText("");
      const parts: string[] = [];
      if (result.reply) parts.push(`AI reply ready. Waiting ${Math.round(result.send_after_seconds)} s before sending.`);
      if (result.notice) parts.push(result.notice);
      if (result.needs_human) parts.push("Flagged for officer review.");
      setNotice({ tone: "ok", text: parts.join(" ") || "Message stored." });
      props.onChanged();
    } catch (error) {
      setNotice({ tone: "bad", text: (error as Error).message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rows">
      <div className="btn-row">
        <button className="btn" disabled={busy || stopped || status === "paused"} onClick={() => act("pause")}>
          Pause
        </button>
        <button className="btn" disabled={busy || stopped || status === "active"} onClick={() => act("resume")}>
          Resume
        </button>
        <button className="btn" disabled={busy || stopped || status === "taken_over"} onClick={() => act("takeover")}>
          Take over
        </button>
        <button className="btn danger" disabled={busy || stopped} onClick={() => act("stop")}>
          Stop for good
        </button>
      </div>
      <p className="hint" style={{ margin: 0 }}>
        Pause stops all AI replies. Take over lets you type as the officer. Stop cannot be undone.
      </p>

      {status === "taken_over" ? (
        <div className="field">
          <label htmlFor="officer-msg">Your message as the officer</label>
          <div className="form-row">
            <input
              id="officer-msg"
              className="input"
              value={officerText}
              placeholder="Type what you want to say"
              onChange={(event) => setOfficerText(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") void sendOfficer();
              }}
            />
            <button className="btn primary" disabled={busy} onClick={() => void sendOfficer()}>
              Send
            </button>
          </div>
        </div>
      ) : null}

      {props.showSimulate && !stopped ? (
        <div className="field">
          <label htmlFor="suspect-msg">Demo only: add a suspect message</label>
          <div className="form-row">
            <input
              id="suspect-msg"
              className="input"
              value={suspectText}
              placeholder="For example: send 5000 to demo.trap1@okaxis"
              onChange={(event) => setSuspectText(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") void simulateSuspect();
              }}
            />
            <button className="btn" disabled={busy} onClick={() => void simulateSuspect()}>
              Add message
            </button>
          </div>
          <span className="hint">Use this in the demo when no real chat account is connected.</span>
        </div>
      ) : null}

      {notice ? (
        <div className={`banner ${notice.tone === "ok" ? "cyan" : "red"}`}>
          <span>{notice.text}</span>
        </div>
      ) : null}
    </div>
  );
}

function labelFor(action: string): string {
  if (action === "pause") return "paused";
  if (action === "resume") return "running again";
  if (action === "takeover") return "under officer control";
  if (action === "stop") return "stopped";
  return action;
}
