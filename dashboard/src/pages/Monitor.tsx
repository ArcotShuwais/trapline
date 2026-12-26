import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Conversation, type Message } from "../api";
import { Panel, Pill, StateLoop, formatUtc } from "../components/ui";
import Controls from "../components/Controls";

export default function Monitor(props: { caseId: string }) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState("");
  const [current, setCurrent] = useState<Conversation | null>(null);
  const [error, setError] = useState("");
  const scroller = useRef<HTMLDivElement | null>(null);

  const loadList = useCallback(async () => {
    try {
      const list = await api.conversations(props.caseId);
      setConversations(list);
      setActiveId((value) => value || list[0]?.id || "");
      setError("");
    } catch (caught) {
      setError((caught as Error).message);
    }
  }, [props.caseId]);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  const refresh = useCallback(async () => {
    if (!activeId) return;
    try {
      const detail = await api.conversation(activeId);
      setCurrent(detail);
      setError("");
    } catch (caught) {
      setError((caught as Error).message);
    }
  }, [activeId]);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 3000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const messages: Message[] = current?.messages ?? [];

  useEffect(() => {
    const node = scroller.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [messages.length]);

  return (
    <div className="content">
      <div className="rows">
        {error ? (
          <div className="banner red">
            <span>{error}</span>
          </div>
        ) : null}

        <Panel
          title="Decoy stages"
          hint="The chat moves through five stages. The bright cell is where it is now."
          actions={
            conversations.length > 1 ? (
              <div className="btn-row">
                {conversations.map((item) => (
                  <button
                    key={item.id}
                    className={`btn small${item.id === activeId ? " primary" : ""}`}
                    onClick={() => setActiveId(item.id)}
                  >
                    {item.platform}
                  </button>
                ))}
              </div>
            ) : null
          }
          accent
        >
          <StateLoop state={current?.state ?? "hook"} />
          <div className="btn-row" style={{ marginTop: 10 }}>
            <Pill tone={current?.status === "active" ? "cyan" : current?.status === "paused" ? "amber" : "violet"}>
              {current ? current.status.replace(/_/g, " ") : "no chat"}
            </Pill>
            <Pill>{current ? current.state_label : "waiting"}</Pill>
            <Pill>{current ? `${current.turn_count} turns` : "0 turns"}</Pill>
            {current?.needs_human ? <Pill tone="amber">Officer review asked</Pill> : null}
            {current?.flag_reason ? <span className="hint">{current.flag_reason}</span> : null}
          </div>
        </Panel>

        <div className="case-layout">
          <div className="rows">
            <Panel title="Officer controls" hint="You can stop the decoy at any moment">
              {current ? (
                <Controls conversation={current} onChanged={() => void refresh()} showSimulate />
              ) : (
                <div className="empty">No chat selected.</div>
              )}
            </Panel>
            <Panel title="What the officer sees" hint="Plain words">
              <p className="hint" style={{ marginTop: 0 }}>
                The suspect writes. TrapLine waits like a person, then answers in one or two short sentences. Each
                answer follows the current stage. Phone numbers, UPI handles and links are pulled out as evidence
                with a confidence tag.
              </p>
              <p className="hint" style={{ marginBottom: 0 }}>
                Pause is instant. Take over lets you type yourself. Stop ends the chat and cannot be undone.
              </p>
            </Panel>
          </div>

          <Panel title="Live chat" hint="Updates every 3 seconds" flush style={{ minHeight: 320 }} accent>
            <div className="transcript" ref={scroller} style={{ maxHeight: 460, overflow: "auto" }}>
              {messages.length === 0 ? (
                <div className="empty">No messages yet. Add a suspect message below to start the demo.</div>
              ) : (
                messages.map((message) => (
                  <div key={message.id} className={`msg ${message.author_role === "ai" ? "ai" : message.author_role}`}>
                    <div className="msg-head">
                      <span className="msg-who">
                        {message.author_role === "suspect"
                          ? "Suspect"
                          : message.author_role === "ai"
                            ? "Decoy (AI)"
                            : "Officer"}
                      </span>
                      <span className="msg-who plain">stage {message.state_at}</span>
                      <span className="spacer" />
                      <span className="mono dim" style={{ fontSize: 10 }}>
                        {formatUtc(message.created_at)}
                      </span>
                    </div>
                    <div className="msg-text">{message.raw_text}</div>
                  </div>
                ))
              )}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
