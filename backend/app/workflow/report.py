from datetime import datetime, timezone
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
from sqlalchemy import select
from app.db.models import Organisation, ComplianceFinding, Event, Item, RiskAssessment

def build(db, audit):
    styles = getSampleStyleSheet()
    story = []
    def text(value, style="BodyText"):
        value = str(value)
        return Paragraph(escape(value[:600] + ("…" if len(value) > 600 else "")), styles[style])
    def section(title, header, rows):
        story.append(text(title, "Heading2"))
        if not rows:
            story.append(text("None recorded."))
            return
        table = Table([[text(c) for c in r] for r in [header, *rows]], repeatRows=1,
                      colWidths=[480 / len(header)] * len(header))
        table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .5, colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8ece7"))]))
        story.append(table)

    findings = list(db.scalars(select(ComplianceFinding).where(ComplianceFinding.audit_id == audit.id, ComplianceFinding.organisation_id == audit.organisation_id)
                               .order_by(ComplianceFinding.id)))
    ids = [f.id for f in findings]
    items = list(db.scalars(select(Item).where(Item.finding_id.in_(ids), Item.organisation_id == audit.organisation_id).order_by(Item.id)))
    risks = {r.finding_id: r for r in db.scalars(
        select(RiskAssessment).where(RiskAssessment.finding_id.in_(ids), RiskAssessment.organisation_id == audit.organisation_id).order_by(RiskAssessment.id))}
    targets = {("audit", audit.id)} | {("finding", str(i)) for i in ids} | {(i.kind, str(i.id)) for i in items}
    events = [e for e in db.scalars(select(Event).where(Event.organisation_id == audit.organisation_id).order_by(Event.id)) if (e.kind, e.target_id) in targets]
    review = {e.target_id: e.new for e in events if e.kind == "finding"}
    counts = {s: sum(f.status == s for f in findings) for s in sorted({f.status for f in findings})}
    ref = lambda s: f"{s.get('document_name')} p.{s.get('page') or '-'} {s.get('section') or ''}"

    story += [text("EcoAudit AI: Environmental Audit Report", "Title"),
              text(f"Audit {audit.id}. Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC.")]
    section("1. Executive summary", ["Findings", "By classification", "Human-approved findings"],
            [[len(findings), ", ".join(f"{k}: {v}" for k, v in counts.items()) or "none",
              sum(v == "approved" for v in review.values())]])
    section("2. Organisation details", ["Organisation"], [[getattr(db.get(Organisation, audit.organisation_id), "name", "Not recorded")]])
    section("3. Audit scope", ["Objective", "Jurisdiction"], [[audit.objective, audit.jurisdiction or "Not specified"]])
    section("4. Regulatory references", ["Finding", "Source", "Version / effective date"],
            [[f.id, ref(f.source), f"{f.source.get('version') or '-'} / {f.source.get('effective_date') or '-'}"]
             for f in findings])
    section("5. Evidence reviewed", ["Finding", "Source", "Excerpt"],
            [[f.id, ref(e), e.get("text", "")] for f in findings for e in f.evidence] +
            [[f"{e.kind} {e.target_id}", e.evidence["filename"], "Submitted during workflow"]
             for e in events if e.evidence.get("filename")])
    section("6. Compliance findings (AI assessment)", ["Finding", "Requirement", "Classification", "Explanation", "Human review"],
            [[f.id, f.requirement, f.status, f.explanation, review.get(str(f.id), "pending_review")] for f in findings])
    section("7. Risk assessments (latest)", ["Finding", "Level", "Score", "Assessed by"],
            [[i, r.level, r.score if r.score is not None else "-", r.origin] for i, r in risks.items()])
    section("8. Corrective action plans", ["Finding", "Action", "Priority / role", "Due", "Origin", "Status"],
            [[i.finding_id, i.data["description"], f"{i.data['priority']} / {i.data['role']}",
              i.data.get("due_date") or "-", "AI recommendation" if i.origin == "ai" else "Human", i.status]
             for i in items if i.kind == "action"])
    section("9. Missing evidence and requests", ["Finding", "Missing or requested", "Status"],
            [[f.id, m, "identified"] for f in findings for m in f.missing] +
            [[i.finding_id, i.data["description"], i.status] for i in items if i.kind == "request"])
    story += [text("10. Audit limitations", "Heading2"), text(
        "AI assessments use only retrieved passages, are not a legal determination and may be incomplete. "
        "Long text is shortened with an ellipsis.")]
    section("11. Review and approval status", ["When (UTC)", "Item", "Reviewer (role)", "Decision", "Comment"],
            [[f"{e.created_at:%Y-%m-%d %H:%M}", f"{e.kind} {e.target_id[:8]}", f"{e.username} ({e.role})",
              f"{e.decision}: {e.new}", e.comment or "-"] for e in events])
    story.append(text(f"Overall audit status: {audit.status}"))
    out = BytesIO()
    number = lambda canvas, doc: canvas.drawRightString(540, 30, f"Page {doc.page}")
    SimpleDocTemplate(out, leftMargin=55, rightMargin=55).build(story, onFirstPage=number, onLaterPages=number)
    return out.getvalue()
