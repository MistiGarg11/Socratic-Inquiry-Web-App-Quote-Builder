"""Five-agent pipeline. Every agent is AI-assisted, and every agent has a rule-based fallback.

  A1 IntentAnalyst         reads plain English and fills the checklist (rules first, AI adds evidence)
  A3 Routing/Planning      builds the draft quote, picks the route, chooses at most N questions
  A2 ResponseSynthesizer   words the questions, summary and quote note
  A4 ResponseAuditor       rule checks + an AI second look; reverts anything that breaks a rule
  A5 Coordinator           runs them in order with a time budget, isolates failures, records a trace

Authority rule: the rules own every decision (verdict, missing fields, matched quotes, prices, how many questions).
The AI may add evidence quoted from the customer's own text, suggest an order for questions the rules already
chose, and propose wording. Whenever an AI step is missing, slow, invalid or rejected, the rule result stands.
"""
import re
import time

import ai_layer
import checker
import engineering_analysis
import llm
import matcher

HANDOFF_ROUND = 3          # after two rounds of answers, stop asking and hand over to an engineer
AI_BUDGET_SECONDS = 25.0   # total time all AI calls of one inquiry may use
POOL_SIZE = 6              # how many ranked gaps A3 may reorder (it still asks at most `cap`)
TIER = {"missing": 0, "partial": 0, "vague": 1, "recommended": 2}   # AI may reorder inside a tier, never across


class Budget:
    def __init__(self, seconds):
        self.deadline = time.perf_counter() + seconds

    def ok(self):
        return self.deadline - time.perf_counter() > 2.0     # never start an AI call with under 2 s left

    def left(self):
        return max(0.0, self.deadline - time.perf_counter())


def _record(agent, name, mode, started, detail=""):
    return {"agent": agent, "name": name, "mode": mode, "ms": int((time.perf_counter() - started) * 1000),
            "detail": detail}


def match_text(clean):
    """Text used for quote matching: description, answers and anything ticked."""
    ticked = " ".join(v for vals in clean["tickboxes"].values() for v in vals)
    return f"{clean['description']} {' '.join(clean['answers'].values())} {ticked}".strip()


def add_shared_words(draft, text):
    """Show the customer's own words behind each match (the matcher works on word stems)."""
    words = set(re.findall(r"[a-z0-9]+", text.lower()))
    for m in draft["matches"]:
        stems = set(m["shared_terms"])
        m["shared_words"] = sorted(w for w in words if matcher.stem(w) in stems)


# ------------------------------------------------------------------------------------------------ A1
def intent_analyst(inquiry, cfg, ai_on, budget):
    started = time.perf_counter()
    result = checker.evaluate(inquiry, cfg)
    if not ai_on:
        return result, False, _record("A1", "IntentAnalyst", "rules", started, "keyword rules only")
    if result["verdict"] == "out_of_scope":
        return result, False, _record("A1", "IntentAnalyst", "rules", started, "out of scope, nothing to read")
    inquiry = dict(inquiry)
    notes, attempted, used = [], False, False
    flags = {}
    try:
        if result["service_type"] is None and budget.ok():
            attempted = True
            service, reason = ai_layer.suggest_service(inquiry["description"], inquiry["answers"], cfg)
            if service:
                inquiry["service_type"] = service
                flags = {"service_inferred": True, "service_source": "ai"}
                result = checker.evaluate(inquiry, cfg)
                result.update(flags)
                used = True
                notes.append(f"service read as {service}")
            elif reason:
                notes.append(reason)
        if result["service_type"] and budget.ok():
            # Semantic fields (project_goal, product_scope) use dedicated semantic extraction,
            # while explicit technical fields use verbatim evidence extraction.
            semantic = {}
            if budget.ok():
                attempted = True
                semantic, sem_reason = ai_layer.extract_semantic_fields(
                    inquiry["description"], inquiry["answers"], result["service_type"], cfg
                )
                if semantic:
                    used = True
                    notes.append(f"semantic goal/scope extracted ({', '.join(sorted(semantic))})")
                elif sem_reason:
                    notes.append(sem_reason)
            candidates = [
                f for f in (result["missing"] + [x["field"] for x in result["partial"]])
                if f not in checker.SEMANTIC_FIELDS
            ]
            evidence = {}
            if candidates and budget.ok():
                attempted = True
                evidence, reason = ai_layer.extract_evidence(inquiry["description"], inquiry["answers"],
                                                             candidates, cfg)
                if evidence:
                    used = True
                    notes.append(f"{len(evidence)} detail(s) read from plain English")
                elif reason:
                    notes.append(reason)
            if evidence or semantic:
                result = checker.evaluate(inquiry, cfg, ai_evidence=evidence, ai_semantic=semantic)
                result.update(flags)
    except Exception as err:                       # an AI step must never break a customer's request
        attempted = True
        notes.append(f"AI step failed: {type(err).__name__}")
    mode = "ai" if used else ("fallback" if attempted else "rules")
    return result, used, _record("A1", "IntentAnalyst", mode, started, "; ".join(notes) or "nothing for AI to read")


# ------------------------------------------------------------------------------------------------ A3
def plan_route(result, draft, handoff):
    if result["verdict"] == "out_of_scope":
        return "reject_out_of_scope"
    if handoff:
        return "handoff_to_engineer"
    if result["verdict"] == "complete":
        return "quote_ready" if draft and draft["band"] == "confident" else "manual_review"
    if draft and draft["band"] in ("confident", "partial"):
        return "provisional_quote_and_ask"
    return "ask_questions"


def _select(pool, order):
    """Rules order by default. AI advice may reorder questions of the SAME tier only."""
    if not order:
        return list(pool)
    pos = {fid: i for i, fid in enumerate(order)}
    keyed = sorted(enumerate(pool), key=lambda p: (TIER[p[1]["kind"]], pos.get(p[1]["field"], 999), p[0]))
    return [q for _, q in keyed]


def router(clean, result, cfg, index, thresholds, ai_on, budget):
    started = time.perf_counter()
    draft = None
    if result["verdict"] != "out_of_scope":
        text = match_text(clean)
        evidence_text = f"{clean['description']} {' '.join(clean['answers'].values())}".strip()
        draft = matcher.build_draft(text, result["service_type"], index, thresholds, evidence_text=evidence_text)
        add_shared_words(draft, text)
        if result["verdict"] != "complete":                  # incomplete inquiry: the price is only provisional
            draft["provisional"] = True
            draft["needs_review"] = True
            draft["notes"].append("Provisional: this draft will change once the open questions are answered.")

    cap = cfg["max_questions_per_round"]
    pool = result["all_questions"][:POOL_SIZE]
    order, notes, attempted = [], [], False
    if ai_on and len(pool) > 1 and budget.ok():
        attempted = True
        try:
            order, reason = ai_layer.order_questions(clean["description"], pool, cfg)
        except Exception as err:
            order, reason = [], f"ordering failed: {type(err).__name__}"
        if reason:
            notes.append(reason)
    chosen = _select(pool, order)[:cap]

    handoff = clean["round"] >= HANDOFF_ROUND and bool(result["all_questions"])
    result["open_items"] = [q["field"] for q in result["all_questions"]]
    result["handoff"] = handoff
    if handoff:
        chosen = []
        result["handoff_message"] = ("Thank you. We have enough to pass this to an engineer, who will follow up "
                                     "personally on the remaining details.")
    result["questions"] = chosen
    route = plan_route(result, draft, handoff)
    result["route"] = route
    mode = "ai" if order else ("fallback" if attempted else "rules")
    detail = f"route {route}; {len(chosen)} question(s), cap {cap}"
    if order:
        detail += "; AI ordered the questions"
    return draft, bool(order), _record("A3", "Routing/Planning", mode, started, "; ".join([detail] + notes))


# ------------------------------------------------------------------------------------------------ A2
def synthesizer(clean, result, draft, ai_on, budget):
    started = time.perf_counter()
    use = ai_on and budget.ok()
    # Pass the user's checkbox preference when offline so ai_layer reports the true reason (missing key vs user toggle).
    enhanced = ai_layer.enhance(clean["description"], result, draft, use_ai=(clean["use_ai"] and budget.ok()) if not ai_on else use)
    if ai_on and not use:
        enhanced["ai"]["reason"] = "time budget used up"
    mode = "ai" if enhanced["ai"]["mode"] == "ai" else ("fallback" if use else "rules")
    detail = ", ".join(k for k, v in enhanced["ai"]["used"].items() if v) or (enhanced["ai"]["reason"] or "templates")
    return enhanced, _record("A2", "ResponseSynthesizer", mode, started, detail)


# ------------------------------------------------------------------------------------------------ A4
def auditor(clean, result, enhanced, ai_on, budget, cap):
    started = time.perf_counter()
    corpus = clean["description"] + " " + " ".join(clean["answers"].values())
    findings = ai_layer.rule_audit(result, enhanced, corpus, cap)
    used, mode, notes = enhanced["ai"]["used"], "rules", []
    reworded = any(q.get("ai_reworded") for q in result["questions"])
    if ai_on and budget.ok() and (reworded or used["summary"]):
        try:
            flagged, summary_ok, reason = ai_layer.audit_with_llm(clean["description"], result, enhanced)
        except Exception as err:
            flagged, summary_ok, reason = None, True, f"audit failed: {type(err).__name__}"
        if flagged is None:
            mode = "fallback"
            notes.append(reason)
        else:
            mode = "ai"
            for q in result["questions"]:
                if q["field"] in flagged:
                    q["text"], q["ai_reworded"] = q["template_text"], False
                    findings.append({"field": q["field"], "problem": "flagged by AI audit"})
            if not summary_ok and used["summary"]:
                enhanced["summary"], used["summary"] = enhanced["template_summary"], False
                findings.append({"field": "summary", "problem": "flagged by AI audit"})
    used["questions"] = any(q.get("ai_reworded") for q in result["questions"])
    detail = f"{len(findings)} issue(s) fixed" + ("; " + "; ".join(notes) if notes else "")
    return findings, mode == "ai", _record("A4", "ResponseAuditor", mode, started, detail)


# ------------------------------------------------------------------------------------------------ A5
def run(clean, cfg, index, thresholds):
    """Coordinator: runs A1 -> A3 -> A2 -> A4 and assembles the answer plus a trace of what each agent did."""
    started = time.perf_counter()
    ai_on = clean["use_ai"] and llm.is_configured()
    budget = Budget(AI_BUDGET_SECONDS)
    inquiry = {"description": clean["description"], "service_type": clean["service_type"],
               "tickboxes": clean["tickboxes"], "answers": clean["answers"]}

    result, extracted, a1 = intent_analyst(inquiry, cfg, ai_on, budget)
    draft, ordered, a3 = router(clean, result, cfg, index, thresholds, ai_on, budget)
    enhanced, a2 = synthesizer(clean, result, draft, ai_on, budget)
    findings, audited, a4 = auditor(clean, result, enhanced, ai_on, budget, cfg["max_questions_per_round"])

    ai = enhanced["ai"]
    ai["used"].update(extraction=extracted, ordering=ordered, audit=audited)
    ai["audit_findings"] = findings
    if any(ai["used"].values()):
        ai.update(mode="ai", model=llm.model_name())
    else:
        ai.update(mode="offline", model=None)
        if not ai["reason"]:
            notes = [a["detail"] for a in (a1, a3, a2, a4) if a["mode"] == "fallback"]
            ai["reason"] = "; ".join(notes) or ("AI switched off by the user" if not clean["use_ai"]
                                                else "no API key configured or offline mode forced")

    draft = engineering_analysis.enrich_draft(
        draft,
        clean["description"],
        answers=clean.get("answers"),
        questions=result.get("questions"),
        contradictions=result.get("contradictions"),
        allow_external=clean.get("allow_external_pricing", False),
    )

    result["required_total"] = len(result["found"]) + len(result["partial"]) + len(result["missing"])
    result["summary"] = enhanced["summary"]
    result["quote_note"] = enhanced["quote_note"]
    result["ai"] = ai
    result["draft"] = draft
    result.pop("all_questions", None)
    result["conversation_state"] = {
        "round": clean.get("round", 1),
        "service_type": result.get("service_type"),
        "route": result.get("route"),
        "ready_for_estimation": result["verdict"] == "complete" and bool(draft and draft["band"] != "custom"),
        "requires_human_review": bool(draft and draft.get("needs_review")) or bool(result.get("contradictions")) or bool(result.get("handoff")),
        "missing_information": list(result.get("missing", [])),
        "contradictions": list(result.get("contradictions", [])),
        "answered_fields": sorted(clean.get("answers", {}).keys()),
    }
    a5 = _record("A5", "Coordinator", "rules", started,
                 f"AI {'on' if ai_on else 'off'}; AI time budget left {budget.left():.0f}s")
    result["agents"] = [a1, a3, a2, a4, a5]
    return result
