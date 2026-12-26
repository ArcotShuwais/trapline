// Typed access to the TrapLine API. Same origin, so no CORS and no hard-coded host.

export type CaseSummary = {
  id: string;
  reference: string;
  category: string;
  status: string;
  subject_profile: string;
  phone: string;
  username: string;
  url: string;
  background: string;
  prior_references: string;
  is_synthetic: boolean;
  created_at: string;
  last_activity_at?: string;
  conversation_count?: number;
};

export type Scope = {
  objective: string;
  permitted_topics: string;
  prohibited: string;
  max_turns: number;
  approved: boolean;
  approved_by: string;
  approved_at: string;
  notes: string;
};

export type CaseDetail = CaseSummary & { scope: Scope | null };

export type Account = {
  id: string;
  platform: string;
  handle: string;
  display_name: string;
  role: string;
  outbound_allowed: boolean;
  connector_status: string;
  notes: string;
  created_at: string;
};

export type Conversation = {
  id: string;
  case_id: string;
  account_id: string;
  platform: string;
  remote_handle: string;
  state: string;
  state_label: string;
  status: string;
  turn_count: number;
  needs_human: boolean;
  flag_reason: string;
  created_at: string;
  updated_at: string;
  messages?: Message[];
};

export type Message = {
  id: string;
  conversation_id: string;
  direction: string;
  author_role: string;
  raw_text: string;
  state_at: string;
  turn_index: number;
  delay_seconds: number;
  created_at: string;
};

export type Indicator = {
  id: string;
  kind: string;
  value: string;
  normalized: string;
  tag: string;
  tag_label: string;
  message_id: string | null;
  conversation_id: string | null;
  source_quote: string;
  blocklist_status: string;
  blocklist_source: string;
  created_at: string;
};

export type GraphNode = {
  id: string;
  kind: string;
  label: string;
  platform: string;
  indicator_kind: string;
};

export type GraphEdge = {
  type: string;
  source: string;
  target: string;
  strength: number;
  reason: string;
  indicator_key: string;
  identity_claimed: boolean;
};

export type GraphData = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  indicator_links: { source: string; target: string; kind: string }[];
  clusters: { id: string; accounts: string[]; max_strength: number; evidence_count: number; label: string; note: string }[];
  warnings: string[];
  requires_human_review: boolean;
  tag_counts: Record<string, number>;
};

export type ExportRecord = {
  id: string;
  case_id: string;
  fmt: string;
  filename: string;
  content_sha256: string;
  file_sha256: string;
  byte_size: number;
  generated_at: string;
};

export type VerifyResult = {
  ok: boolean;
  filename?: string;
  expected: string;
  actual: string;
  content_sha256?: string;
  reason?: string;
};

export type TurnResult = {
  conversation_id: string;
  state: string;
  next_state: string;
  intent: string;
  reply: string | null;
  send_after_seconds: number;
  indicators: { id: string; kind: string; value: string; tag: string }[];
  needs_human: boolean;
  notice: string;
  conversation: Conversation;
};

export type ConnectorStatus = {
  slug: string;
  label: string;
  state: string;
  state_label: string;
  headline: string;
  detail: string;
  can_receive: boolean;
  can_send: boolean;
  needs: string[];
  connected: boolean;
};

export type ConnectorsResponse = {
  connectors: ConnectorStatus[];
  telegram_polling: boolean;
  notice: string;
};

export type WebAgentStatus = {
  enabled: boolean;
  max_steps: number;
  page_timeout_seconds: number;
  browser_ready: boolean;
  browser_detail: string;
  notice: string;
};

export type WebStep = { number: number; action: string; detail: string; at: string };

export type WebIndicator = {
  id: string;
  kind: string;
  value: string;
  tag: string;
  blocklist_status: string;
};

export type WebRun = {
  id: string;
  case_id: string;
  url: string;
  status: string;
  reason: string;
  steps: WebStep[];
  indicators: WebIndicator[];
  conversation_id: string;
  started_at: string;
  finished_at: string;
  step_count: number;
};

export type Health = {
  status: string;
  version: string;
  llm_mode: string;
  llm_detail: string;
  llm_degraded: boolean;
  database: string;
  blocklist_online: boolean;
  telegram_token_present: boolean;
  connectors?: Record<string, string>;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  const text = await response.text();
  const body = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const detail = body && typeof body.detail === "string" ? body.detail : `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return body as T;
}

export const api = {
  health: () => request<Health>("/health"),
  cases: () => request<CaseSummary[]>("/cases"),
  case: (id: string) => request<CaseDetail>(`/cases/${id}`),
  accounts: (id: string) => request<Account[]>(`/cases/${id}/accounts`),
  conversations: (id: string) => request<Conversation[]>(`/cases/${id}/conversations`),
  conversation: (id: string) => request<Conversation>(`/conversations/${id}`),
  indicators: (id: string) => request<Indicator[]>(`/cases/${id}/indicators`),
  graph: (id: string) => request<GraphData>(`/cases/${id}/graph`),
  seed: () => request<{ seeded: boolean; case_id?: string; reference?: string }>("/admin/seed", { method: "POST" }),
  createCase: (body: { category: string; subject_profile: string }) =>
    request<CaseSummary>("/cases", { method: "POST", body: JSON.stringify(body) }),
  approveScope: (
    caseId: string,
    body: { objective: string; permitted_topics: string; prohibited: string; max_turns: number; approved: boolean; approved_by: string },
  ) => request<Scope>(`/cases/${caseId}/scope`, { method: "PUT", body: JSON.stringify(body) }),
  inbound: (conversationId: string, text: string) =>
    request<TurnResult>(`/conversations/${conversationId}/inbound`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  officerMessage: (conversationId: string, text: string) =>
    request<{ message: Message; conversation: Conversation }>(`/conversations/${conversationId}/officer-message`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  control: (conversationId: string, action: "pause" | "resume" | "takeover" | "release" | "stop") =>
    request<Conversation>(`/conversations/${conversationId}/${action}`, { method: "POST" }),
  exports: (caseId: string) => request<ExportRecord[]>(`/cases/${caseId}/exports`),
  createExport: (caseId: string, fmt: string) =>
    request<ExportRecord>(`/cases/${caseId}/exports?fmt=${fmt}`, { method: "POST" }),
  verify: (exportId: string) => request<VerifyResult>(`/exports/${exportId}/verify`),
  connectors: () => request<ConnectorsResponse>("/connectors"),
  checkTelegram: () => request<ConnectorStatus>("/connectors/telegram/check", { method: "POST" }),
  webAgentStatus: () => request<WebAgentStatus>("/web-agent/status"),
  startWebRun: (caseId: string, url: string, opener: string) =>
    request<{ run: WebRun }>(`/cases/${caseId}/web-agent/run`, {
      method: "POST",
      body: JSON.stringify({ url, opener }),
    }).then((response) => response.run),
  webAgentLatest: (caseId: string) => request<{ run: WebRun | null }>(`/cases/${caseId}/web-agent/latest`),
};
