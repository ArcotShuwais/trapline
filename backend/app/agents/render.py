"""File renderers for the reporting agent: CSV, XLSX and the paper-look PDF."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from xml.sax.saxutils import escape

PAPER = "#F6F1E4"
INK = "#17150F"
MAROON = "#6B1F2A"
RULE = "#C8BFA8"


class ExportError(RuntimeError):
    """The export could not be written."""


# --------------------------------------------------------------------------- CSV


def write_csv(payload: dict, path: Path) -> None:
    fields = [
        "kind",
        "value",
        "normalized",
        "tag",
        "tag_label",
        "source_message_id",
        "source_quote",
        "blocklist_status",
        "blocklist_source",
        "first_seen_utc",
    ]
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["case_reference", payload["case"]["reference"]])
        writer.writerow(["generated_utc", payload["generated_at"]])
        writer.writerow(["notice", payload["notice"]])
        writer.writerow(fields)
        for item in payload["indicators"]:
            writer.writerow(
                [
                    item["kind"],
                    item["value"],
                    item["normalized"],
                    item["tag"],
                    item["tag_label"],
                    item["message_id"],
                    item["source_quote"],
                    item["blocklist_status"],
                    item["blocklist_source"],
                    item["created_at"],
                ]
            )


# -------------------------------------------------------------------------- XLSX


def write_xlsx(payload: dict, sha: str, path: Path) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except Exception as exc:  # pragma: no cover
        raise ExportError(f"XLSX export needs openpyxl: {exc}") from exc

    workbook = Workbook()
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="6B1F2A")

    def sheet(title: str, columns: list[str]):
        worksheet = workbook.create_sheet(title)
        worksheet.append(columns)
        for cell in worksheet[1]:
            cell.font = head
            cell.fill = fill
        return worksheet

    first = workbook.active
    first.title = "Case"
    case = payload["case"]
    rows = [
        ("Case reference", case["reference"]),
        ("Cyber crime category", case["category"]),
        ("Subject profile", case["subject_profile"]),
        ("Phone", case["phone"]),
        ("Username", case["username"]),
        ("URL", case["url"]),
        ("Background", case["background"]),
        ("Prior references", case["prior_references"]),
        ("Status", case["status"]),
        ("Synthetic data", case["is_synthetic"]),
        ("Created (UTC)", case["created_at"]),
        ("Exported (UTC)", payload["generated_at"]),
        ("Notice", payload["notice"]),
    ]
    if payload["scope"]:
        rows += [
            ("Objective", payload["scope"]["objective"]),
            ("Approved", payload["scope"]["approved"]),
            ("Approved by", payload["scope"]["approved_by"]),
            ("Approved at (UTC)", payload["scope"]["approved_at"]),
            ("Prohibited", payload["scope"]["prohibited"]),
        ]
    rows.append(("SHA-256 content hash", sha))
    for row in rows:
        first.append(list(row))

    accounts = sheet("Accounts", ["platform", "handle", "display_name", "role", "outbound_allowed", "connector_status"])
    for account in payload["accounts"]:
        accounts.append(list(account.values()))

    conversations = sheet(
        "Conversations",
        ["id", "platform", "remote_handle", "state", "state_label", "status", "turn_count", "needs_human", "flag_reason", "created_at"],
    )
    for conversation in payload["conversations"]:
        conversations.append(list(conversation.values()))

    raw = sheet("Raw messages", ["conversation_id", "direction", "author_role", "raw_text", "state_at", "delay_seconds", "created_at"])
    for message in payload["raw_messages"]:
        raw.append(list(message.values()))

    summaries = sheet("AI summaries", ["message_id", "summary", "model_name", "created_at"])
    for summary in payload["ai_summaries"]:
        summaries.append(list(summary.values()))

    indicators = sheet(
        "Indicators",
        ["kind", "value", "normalized", "tag", "tag_label", "message_id", "source_quote", "blocklist_status", "blocklist_source", "created_at"],
    )
    for indicator in payload["indicators"]:
        indicators.append(list(indicator.values()))

    links = sheet("Links", ["kind", "kind_label", "left", "right", "indicator_key", "reason", "strength", "identity_claimed", "created_at"])
    for link in payload["links"]:
        links.append(list(link.values()))

    audit = sheet("Audit", ["actor", "action", "detail", "created_at"])
    for event in payload["audit"]:
        audit.append([event["actor"], event["action"], json.dumps(event["detail"], ensure_ascii=False), event["created_at"]])

    workbook.save(path)


# --------------------------------------------------------------------------- PDF


def write_pdf(payload: dict, sha: str, path: Path) -> None:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except Exception as exc:  # pragma: no cover
        raise ExportError(f"PDF export needs reportlab: {exc}") from exc

    paper = colors.HexColor(PAPER)
    ink = colors.HexColor(INK)
    maroon = colors.HexColor(MAROON)
    rule = colors.HexColor(RULE)

    def decorate(canvas, doc):
        canvas.saveState()
        width, height = A4
        canvas.setFillColor(paper)
        canvas.rect(0, 0, width, height, fill=1, stroke=0)
        canvas.setStrokeColor(maroon)
        canvas.setLineWidth(1.2)
        canvas.rect(14 * mm, 14 * mm, width - 28 * mm, height - 28 * mm, fill=0, stroke=1)
        canvas.setFont("Times-Roman", 8)
        canvas.setFillColor(maroon)
        canvas.drawString(18 * mm, height - 22 * mm, "TAMIL NADU POLICE - CYBER CRIME CELL   |   DRAFT CASE FILE   |   SYNTHETIC DEMO DATA")
        canvas.setFillColor(ink)
        canvas.setFont("Times-Roman", 7)
        canvas.drawString(18 * mm, 18 * mm, f"{payload['case']['reference']}  -  page {doc.page}")
        canvas.drawRightString(width - 18 * mm, 18 * mm, f"generated {payload['generated_at']} (UTC)")
        canvas.restoreState()

    styles = {
        "title": ParagraphStyle("title", fontName="Times-Bold", fontSize=20, leading=24, textColor=ink, spaceAfter=4),
        "sub": ParagraphStyle("sub", fontName="Times-Roman", fontSize=9, leading=12, textColor=ink),
        "h2": ParagraphStyle("h2", fontName="Times-Bold", fontSize=12, leading=15, textColor=maroon, spaceBefore=12, spaceAfter=4),
        "body": ParagraphStyle("body", fontName="Times-Roman", fontSize=9.5, leading=13, textColor=ink),
        "small": ParagraphStyle("small", fontName="Times-Roman", fontSize=7.5, leading=9.5, textColor=ink),
        "mono": ParagraphStyle("mono", fontName="Courier", fontSize=7.5, leading=9.5, textColor=ink),
    }

    def para(text: str, style: str = "body") -> Paragraph:
        return Paragraph(escape(str(text)), styles[style])

    def table(headers: list[str], rows: list[list[str]], widths: list[float] | None = None) -> Table:
        data = [[Paragraph(f"<b>{escape(h)}</b>", styles["small"]) for h in headers]]
        for row in rows:
            data.append([Paragraph(escape(str(cell)), styles["small"]) for cell in row])
        built = Table(data, colWidths=widths, repeatRows=1)
        built.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.25, rule),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDE6D6")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 3),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        return built

    story: list = []
    case = payload["case"]
    story.append(para(f"Case file: {case['reference']}", "title"))
    story.append(para(f"Category: {case['category']}    |    Status: {case['status']}", "sub"))
    story.append(para(payload["notice"], "sub"))
    story.append(Spacer(1, 6))

    story.append(para("Subject profile", "h2"))
    story.append(para(f"Profile: {case['subject_profile'] or 'not given'}"))
    story.append(para(f"Phone: {case['phone'] or 'not given'}    Username: {case['username'] or 'not given'}"))
    story.append(para(f"URL: {case['url'] or 'not given'}"))
    story.append(para(f"Background: {case['background'] or 'not given'}"))
    story.append(para(f"Previous references: {case['prior_references'] or 'none recorded'}"))

    story.append(para("Approved scope", "h2"))
    if payload["scope"]:
        scope = payload["scope"]
        story.append(para(f"Objective: {scope['objective']}"))
        story.append(para(f"Permitted topics: {scope['permitted_topics'] or 'not given'}"))
        story.append(para(f"Prohibited: {scope['prohibited']}"))
        story.append(para(f"Approved by: {scope['approved_by'] or 'not approved'} at {scope['approved_at'] or '-'} (UTC)"))
        story.append(para(f"Turn limit: {scope['max_turns']}"))
    else:
        story.append(para("No scope recorded. No AI reply is allowed for this case."))

    story.append(para("Accounts engaged", "h2"))
    story.append(
        table(
            ["Platform", "Handle", "Role", "Outbound", "Connector"],
            [
                [a["platform"], a["handle"], a["role"], "yes" if a["outbound_allowed"] else "no", a["connector_status"]]
                for a in payload["accounts"]
            ],
        )
    )

    story.append(para("Conversations", "h2"))
    story.append(
        table(
            ["Platform", "Remote handle", "Stage", "Status", "Turns", "Needs officer"],
            [
                [
                    c["platform"],
                    c["remote_handle"],
                    c["state_label"],
                    c["status"],
                    str(c["turn_count"]),
                    "yes" if c["needs_human"] else "no",
                ]
                for c in payload["conversations"]
            ],
        )
    )

    story.append(para("Extracted identifiers", "h2"))
    story.append(para("Each item keeps its confidence tag and the message it came from.", "sub"))
    story.append(
        table(
            ["Kind", "Value", "Tag", "Source message", "Notes"],
            [
                [
                    i["kind"],
                    i["value"],
                    i["tag_label"],
                    i["message_id"][:10],
                    i["blocklist_status"] if i["kind"] == "url" else "",
                ]
                for i in payload["indicators"]
            ],
        )
    )

    story.append(para("Correlation links", "h2"))
    story.append(para("A shared indicator is not proof of the same person. Every link needs officer review.", "sub"))
    story.append(
        table(
            ["Kind", "Left", "Right", "Strength", "Reason"],
            [[link["kind_label"], link["left"], link["right"], f"{link['strength']:.2f}", link["reason"]] for link in payload["links"]],
        )
    )

    story.append(para("Raw original messages", "h2"))
    story.append(para("Verbatim text as held in the evidence store. Not edited by any model.", "sub"))
    for message in payload["raw_messages"]:
        story.append(
            para(
                f"[{message['created_at']}] {message['direction']} ({message['author_role']}, stage {message['state_at']}): "
                f"{message['raw_text']}",
                "small",
            )
        )

    story.append(para("AI summaries (separate from raw text)", "h2"))
    for summary in payload["ai_summaries"]:
        story.append(para(f"message {summary['message_id'][:10]} - {summary['summary']} [{summary['model_name']}]", "small"))

    story.append(para("Audit trail", "h2"))
    story.append(
        table(
            ["UTC", "Actor", "Action"],
            [[event["created_at"], event["actor"], event["action"]] for event in payload["audit"]],
        )
    )

    story.append(Spacer(1, 10))
    story.append(para("Hash seal", "h2"))
    story.append(para("SHA-256 over the exported case content. If one byte changes, the hash changes.", "sub"))
    story.append(para(sha, "mono"))

    document = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=26 * mm,
        bottomMargin=22 * mm,
        title=f"TrapLine case file {case['reference']}",
        author="TrapLine",
    )
    document.build(story, onFirstPage=decorate, onLaterPages=decorate)
