"""URL reputation. Online check when reachable, safe offline fallback always.

TrapLine never opens a suspicious link. It only sends the URL text to a public
blocklist and records the answer. With the online check off (the default) it uses a
local heuristic so the demo works with no internet at all.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from .config import Settings

SHORTENERS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "cutt.ly",
    "shorturl.at",
    "rb.gy",
    "is.gd",
    "tiny.cc",
    "bit.do",
    "shorte.st",
    "rebrand.ly",
}

SUSPICIOUS_TLDS = {"xyz", "top", "icu", "club", "vip", "live", "shop", "online", "site", "link", "click", "buzz"}

SUSPICIOUS_WORDS = (
    "kyc",
    "verify",
    "refund",
    "login",
    "secure",
    "wallet",
    "prize",
    "claim",
    "lottery",
    "helpdesk",
    "support",
    "update",
)

IP_HOST_RE = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?/")


@dataclass(frozen=True)
class BlocklistResult:
    status: str
    source: str = ""

    @property
    def listed(self) -> bool:
        return self.status in {"listed_urlhaus", "listed_offline_heuristic"}


def _host(url: str) -> str:
    return url.split("/", 1)[0].lower()


def offline_check(url: str) -> BlocklistResult:
    """Local heuristic. No network. Says 'suspicious' or 'unknown', never 'clean'."""
    host = _host(url)
    tld = host.rsplit(".", 1)[-1] if "." in host else ""
    lowered = url.lower()
    if host in SHORTENERS:
        return BlocklistResult("listed_offline_heuristic", "offline_shortener_list")
    if IP_HOST_RE.match(url):
        return BlocklistResult("listed_offline_heuristic", "offline_ip_host_rule")
    if any(word in lowered for word in SUSPICIOUS_WORDS):
        return BlocklistResult("listed_offline_heuristic", "offline_keyword_rule")
    if tld in SUSPICIOUS_TLDS:
        return BlocklistResult("listed_offline_heuristic", "offline_tld_rule")
    return BlocklistResult("unknown_offline", "offline_no_signal")


def online_check(url: str, timeout: float) -> BlocklistResult | None:
    """Ask URLhaus. Return None when the service is not reachable."""
    try:
        import httpx

        response = httpx.post(
            "https://urlhaus-api.abuse.ch/v1/url/",
            data={"url": url if url.startswith("http") else f"http://{url}"},
            timeout=timeout,
        )
        if response.status_code != 200:
            return None
        payload = response.json()
    except Exception:
        return None
    if payload.get("query_status") == "ok" and payload.get("url_status") in {"online", "offline"}:
        return BlocklistResult("listed_urlhaus", "urlhaus")
    if payload.get("query_status") == "no_results":
        return BlocklistResult("clean_urlhaus", "urlhaus")
    return None


def check_url(url: str, settings: Settings) -> BlocklistResult:
    if settings.blocklist_online:
        result = online_check(url, settings.blocklist_timeout)
        if result is not None:
            return result
        # Reached nowhere: fall back and say so.
        offline = offline_check(url)
        return BlocklistResult(offline.status, f"{offline.source} (online check failed)")
    return offline_check(url)
