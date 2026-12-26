"""Web agent API: status, start a run, read a run.

A run always ends as "replied" or "halted" with one plain sentence. The panel polls
the run to show steps while they happen.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..agents.web import RUNS, start_run, web_agent_status
from ..config import Settings, load_settings
from ..db import get_db
from ..models import Case

router = APIRouter(prefix="/api", tags=["web-agent"])

DEFAULT_OPENER = (
    "Hello sir, I saw your listing. Is this plan still open? "
    "Please share the payment details so I can start today."
)


class RunRequest(BaseModel):
    url: str = Field(min_length=4)
    opener: str = ""


def _clean_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        raise HTTPException(
            400,
            "The address must start with http:// or https://. Example: http://localhost:8000/shops/a",
        )
    return url


@router.get("/web-agent/status")
def status(settings: Settings = Depends(load_settings)) -> dict:
    return web_agent_status(settings)


@router.post("/cases/{case_id}/web-agent/run")
def start(
    case_id: str,
    body: RunRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(load_settings),
) -> dict:
    if db.get(Case, case_id) is None:
        raise HTTPException(404, "Case not found.")
    url = _clean_url(body.url)
    run = start_run(settings, case_id, url, body.opener.strip() or DEFAULT_OPENER)
    return {"run": run.to_dict()}


@router.get("/web-agent/runs/{run_id}")
def read_run(run_id: str) -> dict:
    run = RUNS.get(run_id)
    if run is None:
        raise HTTPException(404, "That run is not known. It may have been cleared.")
    return run.to_dict()


@router.get("/cases/{case_id}/web-agent/latest")
def latest_run(case_id: str) -> dict:
    run = RUNS.latest(case_id)
    if run is None:
        return {"run": None}
    return {"run": run.to_dict()}
