"""Preliminary engineering analysis, task enrichment, and deterministic cost breakdown.

Distinguishes clearly between:
  * Historical labour-hour baseline (matched quote rates)
  * Indicative bill-of-materials allowance (synthetic demo / cached supplier prices)
  * Configurable tax rules
Every output is explicitly marked as a preliminary draft requiring professional validation.
"""
import re

import pricing

# Maps common task name fragments to engineering category & configurable discipline.
TASK_CLASSIFIERS = [
    (r"requirement|workshop|scope", "Requirements", "consultancy"),
    (r"concept|sketch|variant", "Concept Design", "mechanical_engineering"),
    (r"cad|model|drawing|tolerance|kinematic", "CAD & Design", "cad_design"),
    (r"load case|boundary|geometry|mesh|solver|fea|thermal|modal|harmonic", "Simulation (FEA)", "mechanical_engineering"),
    (r"cam|machin|print|setup|post-process", "Fabrication & Prototyping", "fabrication"),
    (r"fixture|specimen", "Test Preparation", "technician"),
    (r"test exec|tensile|vibration|shock|fit check|inspection", "Testing & Inspection", "testing"),
    (r"risk assessment|standards|technical file", "Compliance & Documentation", "consultancy"),
    (r"report|evaluation|review|data analysis", "Review & Reporting", "mechanical_engineering"),
    (r"delivery", "Delivery", "technician"),
]

# Archetype BOM templates for well-known demo/engineering project types.
# Explicitly marked as preliminary, unvalidated suggestions.
ARCHETYPE_BOMS = [
    (r"air\s+purifier", "Air Purifier (preliminary concept BOM)", [
        ("HEPA H13 Filter Cartridge", 1),
        ("Brushless DC Centrifugal Blower (24V)", 1),
        ("PM2.5 Air-Quality Laser Sensor Module", 1),
        ("Microcontroller Control Board", 1),
        ("Regulated 24V DC Power Supply Module", 1),
        ("Aluminium Sheet 6082/5083 (2 mm, per m2)", 1),
        ("Internal Wiring & Connector Harness Kit", 1),
    ]),
    (r"enclosure|housing", "Custom Enclosure / Housing (preliminary BOM)", [
        ("Aluminium Sheet 6082/5083 (2 mm, per m2)", 1),
        ("IP65 Silicone Sealing Gasket Kit", 1),
        ("Stainless Steel Fastener Kit (M4-M8)", 1),
    ]),
    (r"bracket|frame", "Structural Bracket / Frame (preliminary BOM)", [
        ("Structural Steel Plate S235JR (8 mm, per m2)", 1),
        ("Stainless Steel Fastener Kit (M4-M8)", 1),
    ]),
    (r"3d.?print|pump\s+housing|sensor\s+holder", "3D-Printed Prototype (preliminary BOM)", [
        ("PA12 Nylon SLS Powder Allowance (per kg)", 1),
    ]),
    (r"cnc|valve\s+block", "CNC-Machined Prototype (preliminary BOM)", [
        ("Aluminium 6082-T6 Billet Stock (per kg)", 2),
    ]),
]

STANDARD_EXCLUSIONS = [
    "Binding commercial pricing, taxes, duties, and freight unless explicitly configured.",
    "Notified-body certification fees, third-party lab fees, and statutory approvals.",
    "Formal engineering sign-off, safety validation, and production tooling.",
]


def classify_task(task_name):
    low = (task_name or "").lower()
    for pat, category, discipline in TASK_CLASSIFIERS:
        if re.search(pat, low):
            return category, discipline
    return "Engineering Task", "mechanical_engineering"


def enrich_tasks(tasks, source_default="historical"):
    """Add category, discipline, dependencies, and status to draft tasks without altering hours."""
    enriched = []
    for idx, t in enumerate(tasks or []):
        cat, disc = classify_task(t.get("name", ""))
        deps = [f"T{idx:02d}"] if idx > 0 else []
        rate_info = pricing.get_labour_rate(disc)
        enriched.append({
            "task_id": f"T{idx + 1:02d}",
            "name": t.get("name", ""),
            "hours": t.get("hours", 0),
            "source": t.get("source", source_default),
            "category": cat,
            "discipline": disc,
            "discipline_label": rate_info["label"],
            "dependencies": deps,
            "status": "planned",
            "missing_rate": rate_info["missing_rate"],
        })
    return enriched


def suggest_bom(description, answers=None, allow_external=False):
    """Suggest preliminary components from archetypes and resolve pricing via cache/optional search."""
    text = f"{description or ''} {' '.join((answers or {}).values())}".lower()
    matched_title = None
    items = []
    for pat, title, comps in ARCHETYPE_BOMS:
        if re.search(pat, text):
            matched_title = title
            for comp_name, qty in comps:
                rec = pricing.lookup_component_price(comp_name, allow_external=allow_external)
                unit = rec.get("unit_price")
                line_total = round(unit * qty, 2) if isinstance(unit, (int, float)) else None
                items.append({
                    "component_id": rec.get("component_id"),
                    "name": rec.get("name", comp_name),
                    "qty": qty,
                    "unit_price_eur": unit,
                    "line_total_eur": line_total,
                    "verification_status": rec.get("verification_status"),
                    "source_type": rec.get("source_type"),
                    "is_synthetic": rec.get("is_synthetic", True),
                    "requires_verification": rec.get("requires_verification", True),
                    "supplier": rec.get("supplier"),
                    "source_url": rec.get("source_url"),
                    "lookup_note": rec.get("lookup_note"),
                })
            break
    if not items:
        return {"archetype": None, "components": [], "bom_subtotal_eur": 0.0, "requires_validation": True}
    bom_total = round(sum(i["line_total_eur"] for i in items if i["line_total_eur"] is not None), 2)
    return {
        "archetype": matched_title,
        "components": items,
        "bom_subtotal_eur": bom_total,
        "requires_validation": True,
        "note": "Preliminary, unvalidated concept BOM using synthetic/cached reference prices only.",
    }


def enrich_draft(draft, description, answers=None, questions=None, contradictions=None, allow_external=False):
    """Attach enriched tasks, preliminary BOM, deterministic cost breakdown, and review flags to draft."""
    if draft is None:
        return None
    draft["tasks"] = enrich_tasks(draft.get("tasks", []))
    draft["extra_tasks"] = enrich_tasks(draft.get("extra_tasks", []))
    bom = suggest_bom(description, answers=answers, allow_external=allow_external)
    draft["bom"] = bom

    labour_eur = float(draft.get("price_eur") or 0.0) if draft.get("band") != "custom" else 0.0
    bom_eur = float(bom.get("bom_subtotal_eur") or 0.0) if draft.get("band") != "custom" else 0.0
    tax_rate = pricing.get_tax_rate()

    draft["cost_breakdown"] = pricing.calculate_totals(labour_eur, bom_eur, tax_rate=tax_rate)
    draft["exclusions"] = list(STANDARD_EXCLUSIONS)
    draft["unresolved_questions"] = [q["text"] for q in (questions or [])]
    draft["human_review_flags"] = []
    if draft.get("band") == "custom":
        draft["human_review_flags"].append("Low similarity to historical quotes — manual engineering scoping required.")
    elif draft.get("band") == "partial":
        draft["human_review_flags"].append("Partial historical match — confirm task scope and pricing before sending.")
    if draft.get("provisional"):
        draft["human_review_flags"].append("Inquiry is still incomplete — quote is provisional.")
    if contradictions:
        draft["human_review_flags"].append(f"{len(contradictions)} potential contradiction(s) detected in requirements.")
    if bom.get("components"):
        draft["human_review_flags"].append("Preliminary BOM requires professional engineering validation.")
    if any(t.get("missing_rate") for t in draft.get("tasks", [])):
        draft["human_review_flags"].append("One or more task disciplines are missing configured labour rates.")

    draft["disclaimer"] = (
        "DRAFT ESTIMATE — Not a binding commercial quotation. "
        "All historical rates and demonstration component prices are synthetic."
    )
    draft["labour_rates_note"] = "Demonstration labour rates are synthetic assumptions, not real company rates."
    return draft
