"""Rule-based inquiry checker. No AI, no network: deterministic and testable."""
import json
import re
from pathlib import Path

CONFIG_PATH = Path(__file__).parent / "data" / "checklist.json"

# Keywords too common to count as evidence on their own.
WEAK_KEYWORDS = {"by", "en", "ra"}
# Fields where a bare keyword ("deadline", "load") is only a half answer: we need a number/date.
NUMERIC_FIELDS = {"load", "dimensions", "deadline", "quantity", "temperature_range",
                  "budget", "acceptance_criteria", "tolerances"}
# Semantic fields that must never be locked in as 'found' from a single bare keyword (e.g. 'want', 'enclosure').
SEMANTIC_FIELDS = {"project_goal", "product_scope"}
GENERIC_GOAL_WORDS = {"need", "want", "build", "create", "goal", "problem", "improve", "reduce",
                      "replace", "redesign", "develop", "analyse", "analyze", "test", "design",
                      "make", "help", "something", "project", "product", "system", "work", "custom"}
GENERIC_SCOPE_WORDS = {"machine", "product", "device", "assembly", "component", "part", "system",
                       "conveyor", "robot", "pump", "valve", "housing", "enclosure", "pcb",
                       "circuit", "board", "electronics", "purifier", "bracket", "frame", "cabinet",
                       "design", "custom", "engineering", "metal", "plastic", "unit", "item"}
# Specific material grades/alloys/families that count as specific enough to upgrade 'material' to 'found'.
SPECIFIC_MATERIAL_RE = re.compile(
    r"\b(?:s\d{3}|6061|7075|2024|5083|6082|1\.\d{4}|304|316l?|pa12|abs|pla|petg|titanium|copper|brass|cast iron)\b",
    re.I,
)
STOPWORDS_SHORT = {"a", "an", "the", "to", "for", "of", "in", "on", "with", "and", "or", "is", "are", "be",
                   "i", "we", "our", "my", "need", "want", "would", "like", "can", "you", "me", "us", "it",
                   "this", "that", "something", "very", "some", "any", "made", "from"}
# Material words that name a family but not a grade.
GENERIC_MATERIALS = {"steel", "aluminium", "aluminum", "plastic", "stainless", "composite", "carbon"}
# Tick-box answers that mean "the customer did not really answer".
UNSURE_OPTIONS = {"not sure", "none known"}
# Words that show the text is engineering work (used for the out-of-scope decision).
ENGINEERING_TERMS = {"cad", "fea", "design", "prototype", "steel", "aluminium", "aluminum", "test",
                     "simulation", "stress", "bracket", "housing", "machine", "load", "cnc", "weld",
                     "welded", "engineering", "tolerance", "iso", "din", "frame", "analysis", "part"}
# Used to guess the service when the customer did not tick one.
SERVICE_HINTS = {
    "fea_simulation": ["fea", "simulation", "stress analysis", "modal", "thermal analysis", "finite element"],
    "testing_validation": ["tensile", "fatigue test", "test campaign", "validation", "shock test", "vibration test"],
    "prototyping": ["prototype", "3d print", "cnc", "machined"],
    "documentation_compliance": ["ce marking", "risk assessment", "technical file", "machinery directive", "compliance"],
    "mechanical_design": ["design", "redesign", "cad", "bracket", "housing", "enclosure", "gripper", "sheet metal"],
}
# Priority points per kind of gap (multiplied by the field weight where one exists).
P_MISSING, P_PARTIAL, P_VAGUE, P_RECOMMENDED = 10, 6, 5, 2


def load_config(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def normalize(text):
    """Lowercase and collapse whitespace."""
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def word_match(text, keyword):
    """Whole-word match, so 'ce' does not hit inside 'service'."""
    kw = keyword.strip().lower()
    return re.search(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", text) is not None


NEGATIONS = {"no", "not", "without", "except", "excluding", "never", "nor", "neither"}
# Filler words skipped when looking back for a negation ("not MADE OF steel").
NEGATION_FILLER = {"a", "an", "any", "the", "of", "made", "from", "using", "use", "with", "to", "be", "need"}


def is_negated(text, start):
    """True if the match beginning at `start` is negated, e.g. 'no welding', 'not a steel part'.

    Looks back at the 2 words before the match (skipping filler like 'a', 'any', 'of') and stops at
    punctuation. The window is deliberately small: in 'not strong enough steel' the word 'not'
    belongs to 'strong', so 'steel' must still count.
    """
    prefix = re.split(r"[,.;:!?()]", text[:start])[-1]
    counted = 0
    for w in reversed(re.findall(r"[\w']+", prefix)):
        if w in NEGATION_FILLER:
            continue
        if w in NEGATIONS or w in {"don't", "dont", "doesn't", "won't"}:
            return True
        counted += 1
        if counted >= 2:
            break
    return False


def word_match_positive(text, keyword):
    """Like word_match, but ignores occurrences that are negated ('no welding')."""
    kw = keyword.strip().lower()
    for m in re.finditer(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", text):
        if not is_negated(text, m.start()):
            return True
    return False


def is_out_of_scope(text, cfg):
    hits = [k for k in cfg["out_of_scope_keywords"] if word_match(text, k)]
    has_eng = any(word_match(text, t) for t in ENGINEERING_TERMS)
    return bool(hits) and not has_eng, hits


def infer_service(text):
    """Guess the service type from the text. Two or more different services -> 'mixed'."""
    found = [s for s, hints in SERVICE_HINTS.items() if any(word_match(text, h) for h in hints)]
    if not found:
        return None
    return found[0] if len(found) == 1 else "mixed"


def detect_field(fid, spec, text, tickboxes):
    """Return {'status': found|partial|missing, 'evidence': str|None, 'source': ...} for one field."""
    ticked = [str(x) for x in (tickboxes or {}).get(fid, []) if str(x).strip()]
    if ticked:
        if all(t.lower() in UNSURE_OPTIONS for t in ticked):
            return {"status": "partial", "evidence": ", ".join(ticked), "source": "tickbox"}
        return {"status": "found", "evidence": ", ".join(ticked), "source": "tickbox"}

    for pat in spec["patterns"]:
        m = re.search(pat, text)
        if m:
            return {"status": "found", "evidence": m.group(0), "source": "pattern"}

    for kw in spec["keywords"]:
        if kw.strip() in WEAK_KEYWORDS:
            continue
        if word_match_positive(text, kw):
            generic_only = fid == "material" and kw.strip() in GENERIC_MATERIALS
            if fid in NUMERIC_FIELDS or fid in SEMANTIC_FIELDS or generic_only:
                return {"status": "partial", "evidence": kw.strip(), "source": "keyword"}
            return {"status": "found", "evidence": kw.strip(), "source": "keyword"}
    return {"status": "missing", "evidence": None, "source": None}


def apply_rules(text, required, cfg):
    """Add fields demanded by conditional rules. Returns (new_required, triggered)."""
    required = list(required)
    triggered = []
    for rule in cfg["conditional_rules"]:
        m = re.search(rule["trigger"], text)
        if m and not is_negated(text, m.start()):
            triggered.append({"rule": rule["id"], "field": rule["require"], "why": rule["why"]})
            if rule["require"] not in required:
                required.append(rule["require"])
    return required, triggered


def find_vague(text, cfg):
    return [{"term": t, "question": q} for t, q in cfg["ambiguous_terms"].items() if word_match(text, t)]


def rank_questions(gaps, cfg, limit=None):
    """Highest priority first, optionally capped (default: max_questions_per_round)."""
    gaps.sort(key=lambda g: -g["priority"])
    cap = cfg["max_questions_per_round"] if limit is None else limit
    top = gaps[:cap]
    return [{k: g[k] for k in ("field", "kind", "text", "reason")} for g in top]


def _meaningful_tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in STOPWORDS_SHORT and len(w) > 1]


def is_low_info_evidence(fid, value):
    """True if extracted evidence for a semantic field is empty, trivial, or just a bare keyword."""
    if not isinstance(value, str):
        return True
    cleaned = " ".join(value.split()).strip(" .,:;-")
    if len(cleaned) < 4:
        return True
    words = re.findall(r"[a-z0-9]+", cleaned.lower())
    if not words:
        return True
    meaningful = _meaningful_tokens(cleaned)
    if fid == "project_goal":
        if len(words) < 3 or len(meaningful) < 2:
            return True
        if all(w in GENERIC_GOAL_WORDS for w in meaningful):
            return True
        return False
    if fid == "product_scope":
        if len(words) < 2 or len(meaningful) < 2:
            return True
        if all(w in GENERIC_SCOPE_WORDS for w in meaningful):
            return True
        return False
    return False


def _core_subject_phrase(description):
    """Strip conversational lead-ins and trailing spec lists to isolate the core requested outcome."""
    s = " ".join((description or "").split()).strip()
    if not s:
        return ""
    # Drop trailing sentences beyond the first clause.
    s = re.split(r"[.!?](?:\s|$)", s, maxsplit=1)[0].strip()
    # Strip polite/conversational openings.
    s = re.sub(
        r"^(?:hi|hello|hey)[,!\s]+", "", s, flags=re.I
    )
    s = re.sub(
        r"^(?:i|we)\s+(?:would\s+like|want|need|are\s+looking|am\s+looking|require)\s+(?:you\s+)?(?:to\s+)?",
        "", s, flags=re.I,
    )
    s = re.sub(r"^(?:can|could)\s+you\s+(?:please\s+)?", "", s, flags=re.I)
    s = re.sub(r"^(?:please\s+)?help\s+(?:us|me)\s+(?:to\s+)?", "", s, flags=re.I)
    # Trim trailing numeric/commercial specification tails after a comma.
    tail_split = re.split(
        r",\s*(?:measuring\b|dimensions?\b|with\s+\d|in\s+a\s+quantity\b|quantity\b|qty\b|"
        r"\d+\s*(?:x|×|mm|cm|m|units?|pcs|pieces|parts)\b|ip\s?\d{2}\b|required\s+within\b|"
        r"needed\s+(?:in|by|within)\b|deadline\b|budget\b|six[- ]week\b|\d+[- ]week\b)",
        s, maxsplit=1, flags=re.I,
    )
    core = tail_split[0].strip(" ,;:-")
    return core


def extract_semantic_goal(description, service_type=None):
    """Deterministic semantic fallback for project_goal. Returns a full sentence or None if too vague."""
    core = _core_subject_phrase(description)
    if not core:
        return None
    meaningful = _meaningful_tokens(core)
    # Reject vague requests like "something made from metal" or "something strong built ASAP".
    if len(meaningful) < 3 or re.search(r"^\s*(?:a\s+|an\s+)?something\b", core, flags=re.I):
        return None
    # Detect whether core already starts with an action verb.
    verb_match = re.match(
        r"^(design|develop|build|create|manufacture|fabricate|prototype|test|validate|redesign|analyse|analyze|simulate)\b",
        core, flags=re.I,
    )
    if verb_match:
        goal = core[0].upper() + core[1:]
    else:
        if re.search(r"\b(?:enclosure|housing|bracket|frame|cabinet|part|component)\b", core, flags=re.I):
            lead = "Design and manufacture "
        elif service_type == "fea_simulation":
            lead = "Simulate and analyse "
        elif service_type == "testing_validation":
            lead = "Test and validate "
        elif service_type == "prototyping":
            lead = "Prototype and manufacture "
        elif service_type == "documentation_compliance":
            lead = "Prepare compliance documentation for "
        else:
            lead = "Design and develop "
        # Avoid doubling articles awkwardly: "Design and manufacture a custom..."
        goal = lead + core[0].lower() + core[1:] if len(core) > 1 else lead + core
    # Keep goal crisp and sentence-terminated.
    if len(goal) > 220:
        goal = goal[:220].rsplit(" ", 1)[0].rstrip(" ,;:-")
    if not goal.endswith("."):
        goal += "."
    return None if is_low_info_evidence("project_goal", goal) else goal


def _service_discipline_label(service_type, text_low):
    if service_type == "fea_simulation":
        return "FEA simulation and structural analysis"
    if service_type == "testing_validation":
        return "Engineering testing and validation"
    if service_type == "prototyping":
        return "Prototyping and fabrication"
    if service_type == "documentation_compliance":
        return "Compliance documentation and risk assessment"
    if re.search(r"\b(?:manufactur|fabricat|sheet thickness|sheet metal|units?|pcs|pieces|cnc|machin|weld)\b", text_low):
        return "Mechanical design and fabrication"
    if service_type == "mechanical_design":
        return "Mechanical design and engineering"
    return "Engineering design and development"


def extract_semantic_scope(description, service_type=None):
    """Deterministic semantic fallback for product_scope. Combines discipline, product, and key qualifiers."""
    core = _core_subject_phrase(description)
    if not core:
        return None
    meaningful = _meaningful_tokens(core)
    if len(meaningful) < 3 or re.search(r"^\s*(?:a\s+|an\s+)?something\b", core, flags=re.I):
        return None
    text_low = normalize(description)
    discipline = _service_discipline_label(service_type, text_low)
    # Strip leading action verbs to get the product/component phrase.
    subject = re.sub(
        r"^(?:design\s+and\s+(?:manufacture|develop|build|fabricate)|design|develop|build|create|"
        r"manufacture|fabricate|prototype|test|validate|redesign|analyse|analyze|simulate)\s+",
        "", core, flags=re.I,
    ).strip(" ,;:-")
    if not subject:
        return None
    # Enrich with explicitly stated protection rating if missing from subject.
    ip_m = re.search(r"\bip\s?(\d{2})\b", text_low)
    ip_prefix = f"IP{ip_m.group(1)}-rated " if ip_m and f"ip{ip_m.group(1)}" not in subject.lower().replace(" ", "") else ""
    if ip_prefix:
        subject = re.sub(r"^(?:a|an)\s+", f"an {ip_prefix}", subject, flags=re.I)
        subject = re.sub(r"^the\s+", f"the {ip_prefix}", subject, flags=re.I)
        if not re.match(r"^(?:a|an|the)\s+", subject, flags=re.I):
            subject = f"an {ip_prefix}{subject}"
    # Match article cleanly if none present.
    if not re.match(r"^(?:a|an|the)\s+", subject, flags=re.I):
        article = "an " if subject[0].lower() in "aeiou" else "a "
        scope = f"{discipline} of {article}{subject}"
    else:
        scope = f"{discipline} of {subject}"
    if len(scope) > 220:
        scope = scope[:220].rsplit(" ", 1)[0].rstrip(" ,;:-")
    if not scope.endswith("."):
        scope += "."
    return None if is_low_info_evidence("product_scope", scope) else scope


def _quote_grounded(quote, corpus):
    """Verify an AI-extracted quote genuinely appears in the customer's normalized text."""
    q = normalize(quote)
    if not q or len(q) < 2:
        return False
    return q in corpus


def detect_contradictions(text, tickboxes, answers):
    """Conservative deterministic check for clearly conflicting customer requirements."""
    items = []
    corpus = normalize(text + " " + " ".join((answers or {}).values()))
    flat_ticks = {v.lower() for vals in (tickboxes or {}).values() for v in vals}

    # Material conflicts: negated material alongside positive mention or tickbox
    for mat in ("steel", "aluminium", "aluminum", "plastic", "stainless", "titanium"):
        neg_pat = rf"\b(?:no|not|without|avoid)\s+(?:a\s+|any\s+|using\s+|made\s+of\s+)?{mat}\b"
        if re.search(neg_pat, corpus):
            # Look for a non-negated mention of the same material
            for m in re.finditer(rf"(?<!\w){mat}(?!\w)", corpus):
                if not is_negated(corpus, m.start()):
                    items.append({
                        "fields": ["material"],
                        "description": f"You mentioned both avoiding '{mat}' and using '{mat}'. Please clarify the preferred material.",
                        "severity": "warning",
                    })
                    break

    # Environment conflict: indoor only vs outdoor
    if re.search(r"\bindoor(?:s)?\s+only\b", corpus) and (word_match_positive(corpus, "outdoor") or "outdoor" in flat_ticks):
        items.append({
            "fields": ["application_environment"],
            "description": "Both 'indoor only' and 'outdoor' operating conditions were indicated. Please confirm the environment.",
            "severity": "warning",
        })

    # Quantity conflict: one-off/single prototype vs high/series quantity
    if re.search(r"\b(?:one-off|single\s+unit|just\s+one|only\s+1)\b", corpus) and re.search(
        r"\b(?:series\s+production|mass\s+production|hundreds|\b(?:[5-9]\d|\d{3,})\s?(?:units?|pcs|pieces|parts))\b", corpus
    ):
        items.append({
            "fields": ["quantity"],
            "description": "Both a one-off/single unit and series production quantities appear in your inquiry. Please confirm the target quantity.",
            "severity": "warning",
        })

    # Deadline conflict: urgent/ASAP vs flexible/no rush
    if re.search(r"\b(?:asap|urgent|urgently|rush)\b", corpus) and re.search(
        r"\b(?:no\s+rush|not\s+urgent|flexible\s+deadline|whenever)\b", corpus
    ):
        items.append({
            "fields": ["deadline"],
            "description": "Your inquiry mentions both an urgent deadline and a flexible schedule. Please confirm your target date.",
            "severity": "warning",
        })

    return items


def evaluate(inquiry, cfg=None, ai_evidence=None, ai_semantic=None):
    cfg = cfg or load_config()
    raw_desc = (inquiry or {}).get("description", "")
    raw_answers = (inquiry or {}).get("answers", {}) or {}
    answers_joined = " ".join(str(v) for v in raw_answers.values() if isinstance(v, str) and v.strip())
    text = normalize(f"{raw_desc} {answers_joined}".strip() if answers_joined else raw_desc)
    tickboxes = (inquiry or {}).get("tickboxes", {}) or {}
    service = (inquiry or {}).get("service_type")
    result = {"verdict": None, "score_pct": 0, "service_type": service, "service_inferred": False,
              "found": [], "partial": [], "missing": [], "vague_terms": [],
              "contradictions": [], "inferred_details": [],
              "rules_triggered": [], "questions": [], "all_questions": [], "reasons": []}

    # 1. Out of scope?
    oos, hits = is_out_of_scope(text, cfg)
    if oos:
        result.update(verdict="out_of_scope",
                      reasons=["Request is about non-engineering services: " + ", ".join(hits)])
        return result

    # 2. Which checklist?
    if service not in cfg["services"]:
        service = infer_service(text)
        result["service_inferred"] = service is not None
        result["service_type"] = service
    too_short = len(text.split()) < cfg["description_min_words"]
    if too_short:
        result["reasons"].append("Description is too short to assess.")
    if service is None:
        result.update(verdict="ambiguous")
        result["reasons"].append("Could not tell which service you need.")
        q = [{"field": "service_type", "kind": "missing",
              "text": "Which service do you need: design, simulation, prototyping, testing or compliance?",
              "reason": "No service was selected and none could be recognised in your text."}]
        result["questions"] = q
        result["all_questions"] = list(q)
        return result

    spec = cfg["services"][service]
    required, triggered = apply_rules(text, spec["required"], cfg)
    result["rules_triggered"] = triggered
    rule_for = {t["field"]: t for t in triggered}   # field -> rule that made it required

    # Normalize optional AI evidence (only verbatim-grounded quotes from customer text are accepted).
    grounded_ai = {}
    if isinstance(ai_evidence, dict):
        for fid, item in ai_evidence.items():
            if fid not in cfg["fields"]:
                continue
            if isinstance(item, dict):
                quote = item.get("evidence", "")
                status = item.get("status", "found")
            elif isinstance(item, str):
                quote, status = item, "found"
            else:
                continue
            if status in ("found", "partial") and _quote_grounded(quote, text):
                grounded_ai[fid] = {"status": status, "evidence": quote.strip(), "source": "ai"}

    def why_required(fid):
        r = rule_for.get(fid)
        return f" (required because rule {r['rule']}: {r['why']})" if r and fid not in spec["required"] else ""

    # 3. Detect every required and recommended field.
    gaps, found_n = [], 0.0
    for fid in required:
        field = cfg["fields"][fid]
        d = detect_field(fid, field, text, tickboxes)
        # Semantic fields (project_goal, product_scope): use validated AI semantic understanding first,
        # falling back to deterministic semantic extraction; never accept bare single-word keywords as 'found'.
        if fid in SEMANTIC_FIELDS and d["source"] != "tickbox":
            sem_ai = (ai_semantic or {}).get(fid) if isinstance(ai_semantic, dict) else None
            if isinstance(sem_ai, str) and not is_low_info_evidence(fid, sem_ai):
                d = {"status": "found", "evidence": sem_ai.strip(), "source": "ai"}
            else:
                sem_det = (
                    extract_semantic_goal(raw_desc, service)
                    if fid == "project_goal"
                    else extract_semantic_scope(raw_desc, service)
                )
                if sem_det and not is_low_info_evidence(fid, sem_det):
                    d = {"status": "found", "evidence": sem_det, "source": "semantic"}
        # Allow grounded AI evidence to fill a missing field or upgrade a partial one (never downgrade).
        elif fid in grounded_ai:
            ai_d = grounded_ai[fid]
            if fid == "material" and d["status"] == "partial" and ai_d["status"] == "found":
                # Do not let a generic material phrase (e.g. "custom aluminium enclosure") claim a specific grade.
                if not SPECIFIC_MATERIAL_RE.search(ai_d["evidence"]):
                    ai_d = None
            if ai_d and (d["status"] == "missing" or (d["status"] == "partial" and ai_d["status"] == "found")):
                d = ai_d
        entry = {"field": fid, "evidence": d["evidence"], "source": d["source"]}
        if d["status"] == "found":
            result["found"].append(entry); found_n += 1
        elif d["status"] == "partial":
            result["partial"].append(entry); found_n += 0.5
            gaps.append({"field": fid, "kind": "partial", "text": field["followup"],
                         "priority": P_PARTIAL * field["weight"],
                         "reason": f"Asked because '{d['evidence']}' was found, but it is not specific enough"
                                   + why_required(fid) + "."})
        else:
            result["missing"].append(fid)
            gaps.append({"field": fid, "kind": "missing", "text": field["question"],
                         "priority": P_MISSING * field["weight"],
                         "reason": f"Asked because nothing about {fid.replace('_', ' ')} was found in your inquiry"
                                   + why_required(fid) + "."})
    result["score_pct"] = round(100 * found_n / len(required)) if required else 0

    # 4. Vague words.
    result["vague_terms"] = [v["term"] for v in find_vague(text, cfg)]
    for v in find_vague(text, cfg):
        gaps.append({"field": "vague:" + v["term"], "kind": "vague", "text": v["question"], "priority": P_VAGUE,
                     "reason": f"Asked because '{v['term']}' can mean different things to different engineers."})

    # 5. Contradictions.
    result["contradictions"] = detect_contradictions(raw_desc, tickboxes, raw_answers)

    # 6. Recommended fields: only asked once nothing required is missing.
    if not result["missing"]:
        for fid in spec["recommended"]:
            field = cfg["fields"][fid]
            d = detect_field(fid, field, text, tickboxes)
            if d["status"] == "missing" and fid in grounded_ai:
                d = grounded_ai[fid]
            if d["status"] == "missing":
                gaps.append({"field": fid, "kind": "recommended", "text": field["question"],
                             "priority": P_RECOMMENDED * field["weight"],
                             "reason": "Optional: all required details are present, this would sharpen the quote."})

    # 7. Verdict.
    clean = not (result["missing"] or result["partial"] or result["vague_terms"] or result["contradictions"] or too_short)
    result["verdict"] = "complete" if clean else "ambiguous"
    result["all_questions"] = rank_questions(list(gaps), cfg, limit=len(gaps))
    result["questions"] = result["all_questions"][: cfg["max_questions_per_round"]]
    return result
