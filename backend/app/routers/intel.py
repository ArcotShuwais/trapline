"""Correlation graph and exports."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.correlation import build_graph, tag_counts
from ..agents.reporting import ExportError, export_case, verify_export
from ..config import Settings, load_settings
from ..db import get_db
from ..models import Case, ExportRecord, Indicator
from ..schemas import export_dict, indicator_dict

router = APIRouter(prefix="/api", tags=["intelligence"])


@router.get("/cases/{case_id}/graph")
def graph(case_id: str, db: Session = Depends(get_db)) -> dict:
    if db.get(Case, case_id) is None:
        raise HTTPException(404, "Case not found.")
    result = build_graph(db, case_id)
    payload = result.to_dict()
    payload["tag_counts"] = tag_counts(db, case_id)
    return payload


@router.get("/cases/{case_id}/indicators")
def indicators(case_id: str, db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(
        select(Indicator).where(Indicator.case_id == case_id).order_by(Indicator.created_at)
    ).all()
    return [indicator_dict(row) for row in rows]


@router.post("/cases/{case_id}/exports", status_code=201)
def create_export(case_id: str, fmt: str = "pdf", db: Session = Depends(get_db), settings: Settings = Depends(load_settings)) -> dict:
    if db.get(Case, case_id) is None:
        raise HTTPException(404, "Case not found.")
    try:
        record = export_case(db, settings, case_id, fmt)
    except ExportError as exc:
        raise HTTPException(400, str(exc)) from exc
    return export_dict(record)


@router.get("/cases/{case_id}/exports")
def list_exports(case_id: str, db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(
        select(ExportRecord).where(ExportRecord.case_id == case_id).order_by(ExportRecord.generated_at.desc())
    ).all()
    return [export_dict(row) for row in rows]


@router.get("/exports/{export_id}/verify")
def verify(export_id: str, db: Session = Depends(get_db), settings: Settings = Depends(load_settings)) -> dict:
    try:
        return verify_export(db, settings, export_id)
    except ExportError as exc:
        raise HTTPException(404, str(exc)) from exc
