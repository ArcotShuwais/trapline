"""Intelligence Correlation Agent. NetworkX over SQLite.

Two kinds of link, always labelled:
  - exact_identifier: the same exact indicator value appears in both accounts.
  - behavioural_similarity: wording looks alike but no identifier is shared.

A single shared indicator is never proof that two accounts are one person. Every
result is marked for officer review and carries its match reason and strength.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
import re

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import LINK_BEHAVIOURAL, LINK_EXACT, TAG_INFERENCE, TAG_OBSERVED, TAG_UNCLAIMED
from ..models import Account, Conversation, Indicator, IndicatorLink, Message
from ..timeutil import utcnow

REVIEW_NOTE = (
    "Links show possible connections only. One shared indicator does not prove the same person. "
    "An officer must review every link before it goes in a report."
)

STOPWORDS = set(
    """a an the and or but if then so to of in on for with at by from this that is are was were be been
    i you he she it we they me my your our their please ok okay yes no hi hello sir madam""".split()
)

TOKEN_RE = re.compile(r"[a-z]{3,}")


@dataclass
class GraphResult:
    nodes: list[dict] = field(default_factory=list)
    edges: list[dict] = field(default_factory=list)
    indicator_links: list[dict] = field(default_factory=list)
    clusters: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    requires_human_review: bool = True

    def to_dict(self) -> dict:
        return {
            "nodes": self.nodes,
            "edges": self.edges,
            "indicator_links": self.indicator_links,
            "clusters": self.clusters,
            "warnings": self.warnings,
            "requires_human_review": self.requires_human_review,
        }


def account_ref(account: Account) -> str:
    return f"{account.platform}:{account.handle}"


def _tokens(text: str) -> set[str]:
    return {token for token in TOKEN_RE.findall(text.lower()) if token not in STOPWORDS}


def _account_texts(db: Session, case_id: str) -> tuple[dict[str, list[str]], dict[str, Account]]:
    accounts = db.scalars(select(Account).where(Account.case_id == case_id)).all()
    by_id = {account.id: account for account in accounts}
    texts: dict[str, list[str]] = defaultdict(list)
    conversations = db.scalars(select(Conversation).where(Conversation.case_id == case_id)).all()
    for conversation in conversations:
        account = by_id.get(conversation.account_id)
        if account is None:
            continue
        messages = db.scalars(
            select(Message).where(
                Message.conversation_id == conversation.id,
                Message.direction == "inbound",
            )
        ).all()
        for message in messages:
            texts[account_ref(account)].append(message.raw_text)
    return texts, by_id


def build_graph(db: Session, case_id: str, persist: bool = True) -> GraphResult:
    accounts = db.scalars(select(Account).where(Account.case_id == case_id)).all()
    if not accounts:
        return GraphResult(warnings=[REVIEW_NOTE])

    refs = {account.id: account_ref(account) for account in accounts}
    indicators = db.scalars(select(Indicator).where(Indicator.case_id == case_id)).all()

    # Which accounts each indicator value appears in, and in which messages.
    shared: dict[tuple[str, str], dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for indicator in indicators:
        if indicator.tag == TAG_INFERENCE or indicator.conversation_id is None:
            continue
        conversation = db.get(Conversation, indicator.conversation_id)
        if conversation is None:
            continue
        ref = refs.get(conversation.account_id)
        if ref is None:
            continue
        shared[(indicator.kind, indicator.normalized)][ref].append(indicator.message_id or "")

    texts, _ = _account_texts(db, case_id)

    graph = nx.MultiGraph()
    for account in accounts:
        graph.add_node(refs[account.id], kind="account", platform=account.platform)

    edges: list[dict] = []
    per_pair: dict[tuple[str, str], dict] = {}

    for (kind, value), owners in shared.items():
        if len(owners) < 2:
            continue
        owner_refs = sorted(owners)
        for index, left in enumerate(owner_refs):
            for right in owner_refs[index + 1:]:
                pair = (left, right)
                entry = per_pair.setdefault(
                    pair,
                    {"keys": [], "evidence": []},
                )
                entry["keys"].append(f"{kind}:{value}")
                entry["evidence"].append(
                    {
                        "indicator": f"{kind} {value}",
                        "messages": [m for m in owners[left] + owners[right] if m],
                    }
                )

    for (left, right), entry in sorted(per_pair.items()):
        shared_keys = sorted(set(entry["keys"]))
        strength = min(0.9, round(0.5 + 0.12 * (len(shared_keys) - 1), 2))
        reason = (
            f"Same exact {len(shared_keys)} identifier(s) seen in both accounts: "
            + ", ".join(shared_keys)
            + ". This is a shared indicator, not proof of the same person."
        )
        edge = {
            "type": LINK_EXACT,
            "source": left,
            "target": right,
            "strength": strength,
            "reason": reason,
            "indicator_key": ", ".join(shared_keys),
            "identity_claimed": False,
        }
        edges.append(edge)
        graph.add_edge(left, right, key=LINK_EXACT, strength=strength, kind=LINK_EXACT)

    # Behavioural similarity, only where no exact link already exists.
    exact_pairs = {tuple(sorted((edge["source"], edge["target"]))) for edge in edges}
    account_refs = sorted(texts)
    for index, left in enumerate(account_refs):
        for right in account_refs[index + 1:]:
            if tuple(sorted((left, right))) in exact_pairs:
                continue
            if len(texts[left]) < 2 or len(texts[right]) < 2:
                continue
            left_tokens: set[str] = set()
            right_tokens: set[str] = set()
            for text in texts[left]:
                left_tokens |= _tokens(text)
            for text in texts[right]:
                right_tokens |= _tokens(text)
            if not left_tokens or not right_tokens:
                continue
            overlap = left_tokens & right_tokens
            union = left_tokens | right_tokens
            jaccard = len(overlap) / len(union)
            if jaccard < 0.3:
                continue
            strength = min(0.45, round(0.15 + 0.35 * jaccard, 2))
            reason = (
                "Similar wording only (word overlap "
                f"{round(jaccard, 2)}). No shared identifier found. Weak link, needs officer review."
            )
            edges.append(
                {
                    "type": LINK_BEHAVIOURAL,
                    "source": left,
                    "target": right,
                    "strength": strength,
                    "reason": reason,
                    "indicator_key": "",
                    "identity_claimed": False,
                }
            )
            graph.add_edge(left, right, key=LINK_BEHAVIOURAL, strength=strength, kind=LINK_BEHAVIOURAL)

    # Indicator nodes, for the map. They never merge accounts by themselves.
    indicator_links: list[dict] = []
    for (kind, value), owners in sorted(shared.items()):
        if not owners:
            continue
        node_id = f"ioc:{kind}:{value}"
        graph.add_node(node_id, kind="indicator", indicator_kind=kind, label=value)
        for ref in owners:
            graph.add_edge(ref, node_id, key="observed_on", kind="observed_on")
            indicator_links.append({"source": ref, "target": node_id, "kind": kind})

    clusters: list[dict] = []
    account_graph = nx.Graph()
    account_graph.add_nodes_from(account_refs)
    for edge in edges:
        if edge["type"] == LINK_EXACT:
            account_graph.add_edge(edge["source"], edge["target"])
    groups = [
        component
        for component in nx.connected_components(account_graph)
        if len(component) >= 2
    ]
    groups.sort(key=lambda component: sorted(component)[0])
    for number, component in enumerate(groups, start=1):
        component_edges = [
            edge
            for edge in edges
            if edge["source"] in component and edge["target"] in component
        ]
        clusters.append(
            {
                "id": f"cluster-{number}",
                "accounts": sorted(component),
                "max_strength": max((edge["strength"] for edge in component_edges), default=0.0),
                "evidence_count": sum(len(edge["indicator_key"].split(", ")) for edge in component_edges if edge["indicator_key"]),
                "label": f"Possible campaign group {number}",
                "note": REVIEW_NOTE,
            }
        )

    nodes = []
    for node_id, data in graph.nodes(data=True):
        nodes.append(
            {
                "id": node_id,
                "kind": data.get("kind", "account"),
                "label": data.get("label", node_id),
                "platform": data.get("platform", ""),
                "indicator_kind": data.get("indicator_kind", ""),
            }
        )

    if persist:
        for old in db.scalars(select(IndicatorLink).where(IndicatorLink.case_id == case_id)).all():
            db.delete(old)
        for edge in edges:
            db.add(
                IndicatorLink(
                    case_id=case_id,
                    kind=edge["type"],
                    left_ref=edge["source"],
                    right_ref=edge["target"],
                    indicator_key=edge["indicator_key"],
                    reason=edge["reason"],
                    strength=edge["strength"],
                    identity_claimed=False,
                    created_at=utcnow(),
                )
            )
        db.commit()

    warnings = [REVIEW_NOTE]
    if any(edge["type"] == LINK_BEHAVIOURAL for edge in edges):
        warnings.append(
            "Some links use behaviour only. They are weaker than an exact identifier match and must not be used alone."
        )
    return GraphResult(
        nodes=nodes, edges=edges, indicator_links=indicator_links, clusters=clusters, warnings=warnings
    )


def tag_counts(db: Session, case_id: str) -> dict[str, int]:
    counts = {TAG_OBSERVED: 0, TAG_UNCLAIMED: 0, TAG_INFERENCE: 0}
    for indicator in db.scalars(select(Indicator).where(Indicator.case_id == case_id)).all():
        counts[indicator.tag] = counts.get(indicator.tag, 0) + 1
    return counts
