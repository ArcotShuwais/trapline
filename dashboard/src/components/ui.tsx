import type { CSSProperties, ReactNode } from "react";
import type { Indicator } from "../api";

export function Panel(props: {
  title: string;
  hint?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  flush?: boolean;
  accent?: boolean;
  style?: CSSProperties;
}) {
  return (
    <section className={`panel${props.accent ? " accent-top" : ""}`} style={props.style}>
      <header className="panel-head">
        <h2>{props.title}</h2>
        {props.hint ? <span className="head-hint">{props.hint}</span> : null}
        <span className="spacer" />
        {props.actions}
      </header>
      <div className={`panel-body${props.flush ? " tight" : ""}`}>{props.children}</div>
    </section>
  );
}

export function Pill(props: { tone?: "cyan" | "amber" | "red" | "violet" | "green" | "live"; children: ReactNode }) {
  return (
    <span className={`pill ${props.tone ?? ""}`}>
      {props.tone === "live" || props.tone === "cyan" ? <span className="dot" /> : null}
      {props.children}
    </span>
  );
}

export function Banner(props: { tone: "amber" | "cyan" | "red" | "green"; title: string; children?: ReactNode }) {
  return (
    <div className={`banner ${props.tone}`}>
      <span className="banner-title">{props.title}</span>
      {props.children ? <span>{props.children}</span> : null}
    </div>
  );
}

const TAG_LABEL: Record<string, string> = {
  observed: "Observed",
  unclaimed: "Unverified claim",
  inference: "AI inference",
};

const TAG_HELP: Record<string, string> = {
  observed: "Seen word for word in the suspect message.",
  unclaimed: "The suspect said it with doubt, or said someone else told them.",
  inference: "Guessed by the system. Not seen in any message.",
};

export function TagBadge({ tag }: { tag: string }) {
  return (
    <span className={`tag ${tag}`} title={TAG_HELP[tag] ?? ""}>
      {TAG_LABEL[tag] ?? tag}
    </span>
  );
}

export function IoCChip({ item, onClick }: { item: Indicator; onClick?: () => void }) {
  return (
    <span
      className="chip"
      title={`${item.tag_label}: ${TAG_HELP[item.tag] ?? ""}${item.source_quote ? `\nFrom: "${item.source_quote}"` : ""}`}
      onClick={onClick}
      style={onClick ? { cursor: "pointer" } : undefined}
    >
      <span className="micro" style={{ color: "var(--ink-dim)" }}>
        {item.kind}
      </span>
      <span className="chip-value">{item.value}</span>
      <TagBadge tag={item.tag} />
      {item.kind === "url" && item.blocklist_status.startsWith("listed") ? (
        <span className="tag unclaimed" title={item.blocklist_source}>
          Flagged
        </span>
      ) : null}
    </span>
  );
}

const STAGES: { key: string; name: string; why: string }[] = [
  { key: "hook", name: "Hook", why: "Open the chat. Get the offer described." },
  { key: "stall", name: "Stall", why: "Look busy. Slow it down." },
  { key: "feign_issue", name: "Feign issue", why: "Say the payment is failing." },
  { key: "bait_payment", name: "Bait payment info", why: "Ask for the payment handle." },
  { key: "cooldown", name: "Cool-down", why: "End politely. Go quiet." },
];

export function StateLoop({ state }: { state: string }) {
  const activeIndex = Math.max(0, STAGES.findIndex((stage) => stage.key === state));
  return (
    <div className="loop">
      {STAGES.map((stage, index) => {
        const cls = index === activeIndex ? "loop-cell active" : index < activeIndex ? "loop-cell done" : "loop-cell";
        return (
          <div className={cls} key={stage.key}>
            <div className="idx">0{index + 1}</div>
            <div className="name">{stage.name}</div>
            <div className="why">{stage.why}</div>
          </div>
        );
      })}
    </div>
  );
}

export function formatUtc(value?: string): string {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} ${pad(
    date.getUTCHours(),
  )}:${pad(date.getUTCMinutes())}Z`;
}

export function relative(value?: string): string {
  if (!value) return "no activity";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const minutes = Math.round((Date.now() - date.getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return `${Math.round(hours / 24)} d ago`;
}

export function shortId(value: string | null | undefined): string {
  if (!value) return "-";
  return value.slice(0, 8);
}

export const STATUS_PLAIN: Record<string, string> = {
  draft: "Not approved yet",
  scope_approved: "Scope approved",
  active: "Running",
  paused: "Paused",
  taken_over: "Officer has control",
  stopped: "Stopped",
};
