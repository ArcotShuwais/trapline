import { useCallback, useEffect, useState } from "react";
import {
  api,
  type Account,
  type CaseDetail as CaseDetailType,
  type Conversation,
  type Indicator,
  type Message,
} from "../api";
import { Banner, IoCChip, Panel, Pill, STATUS_PLAIN, formatUtc, shortId } from "../components/ui";
import Controls from "../components/Controls";

export default function CaseDetail(props: { caseId: string }) {
  const [detail, setDetail] = useState<CaseDetailType | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [messages, setMessages] = useState<Record<string, Message[]>>({});
  const [indicators, setIndicators] = useState<Indicator[]>([]);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  const [scopeOpen, setScopeOpen] = useState(false);

  const [objective, setObjective] = useState("Find the payment handle, phone and any link used by the suspect.");
  const [permitted, setPermitted] = useState("Payment details, bank account, UPI, links, identity claims, refunds.");
  const [maxTurns, setMaxTurns] = useState(40);
  const [approvedBy, setApprovedBy] = useState("Investigating Officer");

  const load = useCallback(async () => {
    try {
      const [caseInfo, accountList, conversationList, indicatorList] = await Promise.all([
        api.case(props.caseId),
        api.accounts(props.caseId),
        api.conversations(props.caseId),
        api.indicators(props.caseId),
      ]);
      setDetail(caseInfo);
      setAccounts(accountList);
      setConversations(conversationList);
      setIndicators(indicatorList);
      setSelected((current) => current || conversationList[0]?.id || "");
      const full = await Promise.all(conversationList.map((item) => api.conversation(item.id)));
      const map: Record<string, Message[]> = {};
      full.forEach((item) => {
        map[item.id] = item.messages ?? [];
      });
      setMessages(map);
      if (caseInfo.scope) {
        setObjective(caseInfo.scope.objective || objective);
        setPermitted(caseInfo.scope.permitted_topics || permitted);
        setMaxTurns(caseInfo.scope.max_turns || 40);
        setApprovedBy(caseInfo.scope.approved_by || "Investigating Officer");
      }
      setError("");
    } catch (caught) {
      setError((caught as Error).message);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.caseId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function approve() {
    try {
      await api.approveScope(props.caseId, {
        objective,
        permitted_topics: permitted,
        prohibited:
          "No threats. No promises of money. No real payments. No contact outside the approved accounts.",
        max_turns: maxTurns,
        approved: true,
        approved_by: approvedBy,
      });
      setScopeOpen(false);
      await load();
    } catch (caught) {
      setError((caught as Error).message);
    }
  }

  if (!detail) {
    return (
      <div className="content">
        <div className="empty">{error || "Loading case..."}</div>
      </div>
    );
  }

  const approved = Boolean(detail.scope?.approved);
  const conversation = conversations.find((item) => item.id === selected) ?? null;
  const conversationMessages = selected ? messages[selected] ?? [] : [];
  const conversationIndicators = selected ? indicators.filter((item) => item.conversation_id === selected) : [];
  const totalMessages = Object.values(messages).reduce((sum, list) => sum + list.length, 0);

  return (
    <div className="content">
      <div className="rows">
        <div className="stat-row">
          <div className="stat">
            <div className="num">{accounts.length}</div>
            <div className="lbl">Accounts engaged</div>
          </div>
          <div className="stat">
            <div className="num">{conversations.length}</div>
            <div className="lbl">Chats</div>
          </div>
          <div className="stat">
            <div className="num">{totalMessages}</div>
            <div className="lbl">Messages</div>
          </div>
          <div className="stat">
            <div className="num cyan">{indicators.length}</div>
            <div className="lbl">Evidence items</div>
          </div>
        </div>

        {approved ? (
          <Banner tone="cyan" title="Scope approved. TrapLine may reply inside these limits.">
            Approved by {detail.scope?.approved_by || "officer"} at {formatUtc(detail.scope?.approved_at)}.
          </Banner>
        ) : (
          <Banner tone="amber" title="Replies are blocked until you approve the scope.">
            Approve the objective and the limits first. The backend rejects every reply before this step.
          </Banner>
        )}

        <div className="case-layout">
          <div className="rows">
            <Panel title="Suspect profile" hint="What the complaint gave us">
              <dl className="kv">
                <dt>Profile</dt>
                <dd>{detail.subject_profile || "Not given"}</dd>
                <dt>Phone</dt>
                <dd className="mono">{detail.phone || "-"}</dd>
                <dt>Username</dt>
                <dd className="mono">{detail.username || "-"}</dd>
                <dt>Link given</dt>
                <dd className="mono">{detail.url || "-"}</dd>
                <dt>Background</dt>
                <dd>{detail.background || "Not given"}</dd>
                <dt>Old reference</dt>
                <dd>{detail.prior_references || "None"}</dd>
                <dt>Status</dt>
                <dd>
                  <Pill tone={approved ? "cyan" : "amber"}>{STATUS_PLAIN[detail.status] ?? detail.status}</Pill>
                </dd>
                <dt>Case opened</dt>
                <dd className="mono">{formatUtc(detail.created_at)}</dd>
              </dl>
            </Panel>

            <Panel
              title="Approved scope"
              hint={approved ? "Limits" : "Needed first"}
              actions={
                <button className="btn small" onClick={() => setScopeOpen((open) => !open)}>
                  {approved ? "Change" : "Approve"}
                </button>
              }
            >
              {scopeOpen || !approved ? (
                <div>
                  <div className="field">
                    <label htmlFor="obj">What we want to find</label>
                    <textarea
                      id="obj"
                      className="textarea"
                      value={objective}
                      onChange={(event) => setObjective(event.target.value)}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="perm">Allowed topics</label>
                    <textarea
                      id="perm"
                      className="textarea"
                      value={permitted}
                      onChange={(event) => setPermitted(event.target.value)}
                    />
                  </div>
                  <div className="form-row">
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="by">Approved by</label>
                      <input
                        id="by"
                        className="input"
                        value={approvedBy}
                        onChange={(event) => setApprovedBy(event.target.value)}
                      />
                    </div>
                    <div className="field" style={{ width: 110 }}>
                      <label htmlFor="turns">Max turns</label>
                      <input
                        id="turns"
                        className="input"
                        type="number"
                        min={1}
                        max={500}
                        value={maxTurns}
                        onChange={(event) => setMaxTurns(Number(event.target.value))}
                      />
                    </div>
                  </div>
                  <button className="btn primary" onClick={() => void approve()}>
                    Approve this scope
                  </button>
                  <p className="hint" style={{ marginBottom: 0 }}>
                    The AI must stay inside these limits. Blocked topics: no threats, no money promises, no real
                    payments.
                  </p>
                </div>
              ) : (
                <dl className="kv">
                  <dt>Objective</dt>
                  <dd>{detail.scope?.objective}</dd>
                  <dt>Allowed topics</dt>
                  <dd>{detail.scope?.permitted_topics || "-"}</dd>
                  <dt>Blocked</dt>
                  <dd>{detail.scope?.prohibited}</dd>
                  <dt>Max turns</dt>
                  <dd className="mono">{detail.scope?.max_turns}</dd>
                  <dt>Approved by</dt>
                  <dd>{detail.scope?.approved_by}</dd>
                  <dt>Approved at</dt>
                  <dd className="mono">{formatUtc(detail.scope?.approved_at)}</dd>
                </dl>
              )}
            </Panel>

            <Panel title="Accounts engaged" hint="One line per platform account" flush>
              {accounts.length === 0 ? (
                <div className="empty">No accounts in this case.</div>
              ) : (
                <table className="tbl">
                  <thead>
                    <tr>
                      <th>Platform</th>
                      <th>Handle</th>
                      <th>Can send</th>
                      <th>Connection</th>
                    </tr>
                  </thead>
                  <tbody>
                    {accounts.map((account) => (
                      <tr key={account.id}>
                        <td>{account.platform}</td>
                        <td className="mono">{account.handle}</td>
                        <td>{account.outbound_allowed ? "Yes" : "No"}</td>
                        <td className="dim">{account.connector_status.replace(/_/g, " ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Panel>

            <Panel
              title="Officer controls"
              hint={conversation ? `${conversation.platform} - ${conversation.status.replace(/_/g, " ")}` : "No chat yet"}
            >
              {conversation ? (
                <Controls conversation={conversation} onChanged={() => void load()} showSimulate />
              ) : (
                <div className="empty">Start a chat first.</div>
              )}
            </Panel>
          </div>

          <div className="rows">
            <Panel
              title="Conversation"
              hint={
                conversation
                  ? `${conversation.turn_count} turns - stage: ${conversation.state_label}`
                  : "Nothing yet"
              }
              flush
              accent
              actions={
                conversations.length > 1 ? (
                  <div className="btn-row">
                    {conversations.map((item) => (
                      <button
                        key={item.id}
                        className={`btn small${item.id === selected ? " primary" : ""}`}
                        onClick={() => setSelected(item.id)}
                      >
                        {item.platform}
                      </button>
                    ))}
                  </div>
                ) : null
              }
            >
              {!conversation ? (
                <div className="empty">No chat in this case yet.</div>
              ) : (
                <div className="transcript">
                  {conversationMessages.map((message) => (
                    <div key={message.id} className={`msg ${message.author_role === "ai" ? "ai" : message.author_role}`}>
                      <div className="msg-head">
                        <span className="msg-who">
                          {message.author_role === "suspect"
                            ? "Suspect"
                            : message.author_role === "ai"
                              ? "Decoy (AI)"
                              : "Officer"}
                        </span>
                        <span className="msg-who plain">
                          stage {message.state_at || "-"} - {message.direction}
                        </span>
                        <span className="spacer" />
                        {message.delay_seconds > 0 ? (
                          <span className="hint">waited {Math.round(message.delay_seconds)} s</span>
                        ) : null}
                        <span className="mono dim" style={{ fontSize: 10 }}>
                          {formatUtc(message.created_at)}
                        </span>
                      </div>
                      <div className="msg-text">{message.raw_text}</div>
                    </div>
                  ))}
                </div>
              )}
            </Panel>

            <Panel
              title="Evidence from this chat"
              hint={`${conversationIndicators.length} item(s). Each shows how sure we are.`}
            >
              {conversationIndicators.length === 0 ? (
                <div className="hint">
                  No identifiers yet. Phone numbers, UPI handles, account numbers, emails, wallets and links appear
                  here with a confidence tag.
                </div>
              ) : (
                <div className="rows">
                  <div className="btn-row">
                    {conversationIndicators.map((item) => (
                      <IoCChip key={item.id} item={item} />
                    ))}
                  </div>
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th>Type</th>
                        <th>Value</th>
                        <th>Confidence</th>
                        <th>From message</th>
                        <th>Blocklist</th>
                      </tr>
                    </thead>
                    <tbody>
                      {conversationIndicators.map((item) => (
                        <tr key={`row-${item.id}`}>
                          <td className="micro">{item.kind}</td>
                          <td className="mono">{item.value}</td>
                          <td>{item.tag_label}</td>
                          <td className="mono dim">{shortId(item.message_id)}</td>
                          <td className="dim">
                            {item.kind === "url" ? item.blocklist_status.replace(/_/g, " ") : "-"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>
          </div>
        </div>
      </div>
    </div>
  );
}
