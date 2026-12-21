"""Similarity matcher and draft-quote builder. Pure Python, no AI, works offline.

Idea: turn every historical quote and the new inquiry into a vector of word weights (TF-IDF),
then measure the angle between vectors (cosine similarity): 1.0 = same words, 0.0 = nothing shared.
"""
import json
import math
import re
from collections import Counter
from pathlib import Path

DATA = Path(__file__).parent / "data"
STOPWORDS = {"a", "an", "the", "and", "or", "of", "for", "to", "in", "on", "with", "we", "our", "us",
             "is", "are", "be", "it", "that", "this", "need", "needs", "want", "please", "would",
             "like", "can", "you", "your", "by", "at", "as", "from", "i", "my", "have", "has", "will"}


def stem(word):
    """Very light stemming so 'welded', 'welding' and 'welds' meet at 'weld'."""
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


SYNONYMS = {"aluminum": "aluminium", "anodized": "anodised", "optimized": "optimised", "specialized": "specialised"}


def tokenize(text):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [stem(SYNONYMS.get(w, w)) for w in words if w not in STOPWORDS and len(w) > 1]


# A match must share at least this many DISTINCTIVE words with the inquiry before it may carry a price.
MIN_DISTINCTIVE_SHARED = 2
# A word is distinctive if it appears in at most this many of the historical quotes.
MAX_DF_DISTINCTIVE = 3


def task_tokens(name):
    return set(tokenize(name))


def is_duplicate_task(name, seen_token_sets):
    """Treat 'Drawing package' and 'Drawing package (DIN ISO 128)' as the same task.

    Duplicate = one name's words are fully contained in the other's, or the two overlap strongly (Jaccard >= 0.75).
    """
    a = task_tokens(name)
    for b in seen_token_sets:
        if not a or not b:
            continue
        inter = len(a & b)
        if inter == min(len(a), len(b)) or inter / len(a | b) >= 0.75:
            return True
    return False


def load_quotes(path=DATA / "quotes.json"):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["quotes"]


class QuoteIndex:
    def __init__(self, quotes):
        self.quotes = {q["id"]: q for q in quotes}
        docs = [(q["id"], self._doc_tokens(q)) for q in quotes]
        n = len(docs)
        df = Counter()
        for _, toks in docs:
            df.update(set(toks))
        # Rare words get higher weight; +1 keeps words found in every quote from reaching zero.
        self.df = dict(df)
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}
        self.vectors = {qid: self._vector(toks) for qid, toks in docs}

    @staticmethod
    def _doc_tokens(q):
        tags = " ".join(q["scope_tags"])
        service = q["service_type"].replace("_", " ")
        # Tags count double: they are curated keywords, more reliable than free text.
        return tokenize(q["description"]) + tokenize(tags) * 2 + tokenize(service)

    def _vector(self, tokens):
        tf = Counter(tokens)
        # Words never seen in any historical quote are ignored: this is why unfamiliar requests score low.
        vec = {t: (1 + math.log(c)) * self.idf[t] for t, c in tf.items() if t in self.idf}
        norm = math.sqrt(sum(v * v for v in vec.values()))
        return vec, norm

    def search(self, text, service_type=None, k=3, evidence_text=None):
        tokens = tokenize(text)
        if service_type:
            tokens += tokenize(service_type.replace("_", " "))
        qvec, qnorm = self._vector(tokens)
        text_tokens = set(tokenize(text if evidence_text is None else evidence_text))   # words the customer WROTE (not ticks or the service nudge)
        results = []
        for qid, (dvec, dnorm) in self.vectors.items():
            shared = {t: qvec[t] * dvec[t] for t in qvec if t in dvec}
            score = sum(shared.values()) / (qnorm * dnorm) if qnorm and dnorm else 0.0
            top_terms = [t for t, _ in sorted(shared.items(), key=lambda x: -x[1])[:5]]
            distinctive = sorted(t for t in shared if t in text_tokens and self.df[t] <= MAX_DF_DISTINCTIVE)
            results.append({"id": qid, "score": round(score, 3), "shared_terms": top_terms,
                            "distinctive_terms": distinctive, "description": self.quotes[qid]["description"]})
        results.sort(key=lambda r: -r["score"])
        return results[:k]


def band_for(score, thresholds):
    if score >= thresholds["confident"]:
        return "confident"
    if score >= thresholds["partial"]:
        return "partial"
    return "custom"


def build_draft(text, service_type, index, thresholds, evidence_text=None):
    """Return a draft quote dict. For 'custom' there is deliberately no price."""
    matches = index.search(text, service_type, k=3, evidence_text=evidence_text)
    top = matches[0]
    band = band_for(top["score"], thresholds)
    generic_only = band != "custom" and len(top["distinctive_terms"]) < MIN_DISTINCTIVE_SHARED
    if generic_only:
        band = "custom"   # overlap guard: a score built on generic words alone must never produce a price
    draft = {"band": band, "top_score": top["score"], "matches": matches, "needs_review": band != "confident",
             "tasks": [], "extra_tasks": [], "total_hours": None, "hours_range": None,
             "rate_eur_per_hour": None, "price_eur": None, "price_range_eur": None, "assumptions": [],
             "notes": []}
    if band == "custom":
        if generic_only:
            draft["notes"].append(f"Closest quote ({top['id']}, score {top['score']}) only shares generic words "
                                  f"with your request (distinctive overlap: {len(top['distinctive_terms'])}, "
                                  f"need {MIN_DISTINCTIVE_SHARED}).")
        draft["notes"].append("No sufficiently similar historical quote. Flagged as custom request: "
                              "an engineer must scope and price it manually.")
        return draft

    base = index.quotes[top["id"]]
    rate = base["rate_eur_per_hour"]
    draft["tasks"] = [dict(t, source=base["id"]) for t in base["tasks"]]
    draft["total_hours"] = sum(t["hours"] for t in base["tasks"])
    draft["rate_eur_per_hour"] = rate
    draft["price_eur"] = draft["total_hours"] * rate
    draft["assumptions"] = list(base["assumptions"])

    # Suggested optional tasks from other close matches, skipping near-duplicate task names.
    have = [task_tokens(t["name"]) for t in base["tasks"]]
    close = [m for m in matches[1:] if m["score"] >= thresholds["partial"]]
    for m in close:
        for t in index.quotes[m["id"]]["tasks"]:
            if not is_duplicate_task(t["name"], have):
                draft["extra_tasks"].append(dict(t, source=m["id"]))
                have.append(task_tokens(t["name"]))

    totals = [sum(t["hours"] for t in index.quotes[m["id"]]["tasks"]) for m in [top] + close]
    draft["hours_range"] = [min(totals), max(totals)]
    draft["price_range_eur"] = [min(totals) * rate, max(totals) * rate]
    if band == "partial":
        draft["notes"].append("Partial match only: treat tasks and price as a starting point and review manually.")
    draft["notes"].append("Draft estimate based on historical quotes. Not binding.")
    return draft


def draft_to_csv(draft):
    """Plain CSV text of the enriched task list, for download."""
    rows = ["task,hours,source_quote,type,category,discipline,dependencies,status"]
    for t in draft["tasks"]:
        deps = "|".join(t.get("dependencies") or [])
        rows.append(
            f'"{t["name"]}",{t["hours"]},{t["source"]},included,'
            f'"{t.get("category", "")}","{t.get("discipline", "")}","{deps}","{t.get("status", "planned")}"'
        )
    for t in draft["extra_tasks"]:
        deps = "|".join(t.get("dependencies") or [])
        rows.append(
            f'"{t["name"]}",{t["hours"]},{t["source"]},optional,'
            f'"{t.get("category", "")}","{t.get("discipline", "")}","{deps}","optional"'
        )
    if draft["total_hours"] is not None:
        rows.append(f'TOTAL (included),{draft["total_hours"]},,{draft["price_eur"]} EUR,,,,')
    return "\n".join(rows)
