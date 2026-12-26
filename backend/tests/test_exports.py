from __future__ import annotations

from openpyxl import load_workbook
from sqlalchemy import select

from app.agents.reporting import build_payload, content_hash, export_case, verify_export
from app.models import Message


def test_three_formats_write_files_with_hashes(db, settings, agent, make_case):
    ctx = make_case()
    agent.handle_inbound(db, ctx.conversation, "Pay to demo.trap1@okaxis and open quick-profit-kyc.top")

    for fmt in ("pdf", "csv", "xlsx"):
        record = export_case(db, settings, ctx.case.id, fmt)
        path = settings.exports_dir / record.filename
        assert path.exists()
        assert record.byte_size == path.stat().st_size
        assert len(record.content_sha256) == 64
        assert len(record.file_sha256) == 64
        assert record.fmt == fmt
        result = verify_export(db, settings, record.id)
        assert result["ok"] is True


def test_pdf_starts_with_pdf_header(db, settings, agent, make_case):
    ctx = make_case()
    agent.handle_inbound(db, ctx.conversation, "Pay to demo.trap1@okaxis.")
    record = export_case(db, settings, ctx.case.id, "pdf")
    assert (settings.exports_dir / record.filename).read_bytes()[:4] == b"%PDF"


def test_tampered_file_fails_verification(db, settings, agent, make_case):
    ctx = make_case()
    agent.handle_inbound(db, ctx.conversation, "Pay to demo.trap1@okaxis.")
    record = export_case(db, settings, ctx.case.id, "csv")
    path = settings.exports_dir / record.filename
    path.write_text("changed after export", encoding="utf-8")
    result = verify_export(db, settings, record.id)
    assert result["ok"] is False
    assert result["expected"] != result["actual"]


def test_content_hash_changes_with_the_data(db, agent, make_case):
    ctx = make_case()
    agent.handle_inbound(db, ctx.conversation, "Pay to demo.trap1@okaxis.")
    payload = build_payload(db, ctx.case.id)
    payload["generated_at"] = "fixed"
    first = content_hash(payload)
    payload["case"]["category"] = "different category"
    second = content_hash(payload)
    assert first != second
    assert len(first) == 64


def test_raw_messages_and_ai_summaries_are_separate_sheets(db, settings, agent, make_case):
    ctx = make_case()
    agent.handle_inbound(db, ctx.conversation, "Pay to demo.trap1@okaxis please.")
    record = export_case(db, settings, ctx.case.id, "xlsx")
    workbook = load_workbook(settings.exports_dir / record.filename)
    assert "Raw messages" in workbook.sheetnames
    assert "AI summaries" in workbook.sheetnames
    assert "Indicators" in workbook.sheetnames

    raw_rows = list(workbook["Raw messages"].values)
    assert any(row[3] == "Pay to demo.trap1@okaxis please." for row in raw_rows[1:])

    message = db.scalars(select(Message).where(Message.direction == "inbound")).all()[0]
    assert message.raw_text == "Pay to demo.trap1@okaxis please."

    summary_rows = list(workbook["AI summaries"].values)
    assert len(summary_rows) == 2  # header plus one summary
