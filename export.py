"""Downloadable draft quote: Word (.docx) and CSV. Built only from rule-based data (no LLM numbers)."""
import io
from datetime import date

from docx import Document
from docx.shared import Pt

import matcher

BAND_TEXT = {"confident": "Close match to a past project",
             "partial": "Partial match: manual review required",
             "custom": "Custom request: manual scoping and pricing required"}


def to_csv(draft):
    if draft["band"] == "custom":
        return "task,hours,source_quote,type,category,discipline,dependencies,status\n\"CUSTOM REQUEST - manual review required\",,,,,,,manual_review\n"
    return matcher.draft_to_csv(draft) + "\n"


def to_docx(draft, summary, service_type, verdict, questions=None):
    """Return the draft quote as .docx bytes."""
    doc = Document()
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading("Draft Quote and Task Breakdown", level=0)
    p = doc.add_paragraph()
    p.add_run("DRAFT - not binding. ").bold = True
    p.add_run(f"Generated {date.today().isoformat()} from historical quotes. Requires human engineering review.")

    doc.add_heading("Inquiry summary", level=1)
    doc.add_paragraph(summary)
    doc.add_paragraph(f"Service type: {(service_type or 'not determined').replace('_', ' ')}")
    doc.add_paragraph(f"Validation status: {verdict.replace('_', ' ').capitalize()} / Draft estimate (synthetic demonstration data)")
    if verdict != "complete":
        doc.add_paragraph("Note: the inquiry is still incomplete, so this draft may change.")

    doc.add_heading("Basis of estimate & historical matches", level=1)
    top = draft["matches"][0] if draft["matches"] else None
    doc.add_paragraph(f"Status: {BAND_TEXT[draft['band']]}.")
    if top:
        doc.add_paragraph(f"Closest historical quote: {top['id']} (similarity {top['score']:.2f}).")
    if draft.get("matches"):
        mt = doc.add_table(rows=1, cols=3)
        mt.style = "Light Grid Accent 1"
        for cell, label in zip(mt.rows[0].cells, ("Quote ID", "Similarity", "Shared terms")):
            cell.text = label
        for m in draft["matches"][:3]:
            row = mt.add_row().cells
            row[0].text = m["id"]
            row[1].text = f"{m['score']:.2f}"
            row[2].text = ", ".join(m.get("shared_words") or m.get("shared_terms") or []) or "-"

    if draft["band"] == "custom":
        doc.add_paragraph("No price is given. No historical quote is similar enough, so an engineer must scope "
                          "this request manually.")
    else:
        doc.add_heading("Included tasks", level=1)
        table = doc.add_table(rows=1, cols=5)
        table.style = "Light Grid Accent 1"
        for cell, label in zip(table.rows[0].cells, ("ID", "Task", "Discipline", "Hours", "Source")):
            cell.text = label
        for t in draft["tasks"]:
            row = table.add_row().cells
            row[0].text = t.get("task_id", "")
            row[1].text = t["name"]
            row[2].text = t.get("discipline_label", t.get("discipline", ""))
            row[3].text = str(t["hours"])
            row[4].text = t["source"]
        doc.add_paragraph()
        doc.add_paragraph(f"Total: {draft['total_hours']} hours x EUR {draft['rate_eur_per_hour']}/h = "
                          f"EUR {draft['price_eur']:,}")
        lo, hi = draft["price_range_eur"]
        if lo == hi:
            doc.add_paragraph("Only one close past project was found, so no price range is given.")
        else:
            doc.add_paragraph(f"Indicative range across close matches: EUR {lo:,} to EUR {hi:,} "
                              f"({draft['hours_range'][0]} to {draft['hours_range'][1]} hours).")

        cb = draft.get("cost_breakdown")
        if cb:
            doc.add_heading("Cost breakdown (EUR)", level=1)
            doc.add_paragraph(f"Engineering labour baseline: EUR {cb['labour_subtotal_eur']:,.2f}")
            if cb.get("material_allowance_eur"):
                doc.add_paragraph(f"Indicative component / material allowance (preliminary): EUR {cb['material_allowance_eur']:,.2f}")
            doc.add_paragraph(f"Subtotal (excl. tax if unconfigured): EUR {cb['subtotal_eur']:,.2f}")
            doc.add_paragraph(cb.get("tax_note", ""))
            if cb.get("total_with_tax_eur") is not None:
                doc.add_paragraph(f"Total incl. configured tax: EUR {cb['total_with_tax_eur']:,.2f}")

        if draft["extra_tasks"]:
            doc.add_heading("Optional tasks (not in the total)", level=1)
            for t in draft["extra_tasks"]:
                doc.add_paragraph(f"{t['name']} - {t['hours']} h (from {t['source']})", style="List Bullet")

    bom = draft.get("bom") or {}
    if bom.get("components"):
        doc.add_heading("Preliminary bill of materials (unvalidated concept)", level=1)
        if bom.get("note"):
            doc.add_paragraph(bom["note"])
        bt = doc.add_table(rows=1, cols=4)
        bt.style = "Light Grid Accent 1"
        for cell, label in zip(bt.rows[0].cells, ("Component", "Qty", "Unit (EUR)", "Status")):
            cell.text = label
        for c in bom["components"]:
            row = bt.add_row().cells
            row[0].text = c["name"]
            row[1].text = str(c["qty"])
            row[2].text = f"{c['unit_price_eur']:.2f}" if isinstance(c.get("unit_price_eur"), (int, float)) else "TBD"
            row[3].text = c.get("verification_status", "pending")

    if draft.get("human_review_flags"):
        doc.add_heading("Human review flags", level=1)
        for flag in draft["human_review_flags"]:
            doc.add_paragraph(flag, style="List Bullet")

    if draft.get("assumptions"):
        doc.add_heading("Assumptions", level=1)
        for a in draft["assumptions"]:
            doc.add_paragraph(a, style="List Bullet")

    if draft.get("exclusions"):
        doc.add_heading("Exclusions", level=1)
        for ex in draft["exclusions"]:
            doc.add_paragraph(ex, style="List Bullet")

    if questions:
        doc.add_heading("Open questions for the customer", level=1)
        for q in questions:
            doc.add_paragraph(q, style="List Number")

    doc.add_heading("Notes", level=1)
    for n in draft["notes"]:
        doc.add_paragraph(n, style="List Bullet")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
