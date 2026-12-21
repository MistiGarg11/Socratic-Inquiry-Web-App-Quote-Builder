# Technical Report — Socratic Inquiry Web App & Quote Builder

**GIZ AI Innovation Challenge 2027 — Chapter VIII**  
**Author:** Misti Garg  
**System:** AI-Assisted Engineering Inquiry & Draft Quotation System  

---

## 1. Problem Statement
Engineering inquiries from prospective clients frequently arrive as unstructured prose. They often omit critical specifications (materials, tolerances, quantities, operating environments), contain ambiguous engineering terms, and require manual effort to cross-reference against historical quotations.

## 2. Proposed Solution
The **Socratic Inquiry Web App & Quote Builder** is a Flask-based decision-support system that structures incoming requests, detects missing or ambiguous specifications, retrieves comparable historical quotations using custom TF-IDF and cosine similarity, and prepares deterministic preliminary cost estimates under explicit human engineering supervision.

## 3. Five-Agent Architecture
The backend orchestrates **five specialised software-agent roles** within one Python/Flask application—not five independently trained AI models:
1. **Intent Recognition:** Interprets customer descriptions and classifies service scope.
2. **Requirements Planning:** Maps extracted details onto the 25-field technical checklist and triggers historical retrieval.
3. **Clarification Generation:** Produces focused Socratic follow-up questions for missing or ambiguous fields.
4. **Engineering Audit:** Verifies evidence grounding, flags unsupported claims, and detects contradictions.
5. **Coordinator:** Governs execution flow, state transitions, decision verdicts, and deterministic output generation.

## 4. Flask Backend Architecture
`app.py` exposes `/`, `/demo`, `/history`, `/api/health`, `/api/config`, `/api/pricing`, `/api/inquiry`, `/api/history`, `/api/quote.docx`, and `/api/quote.csv`. The server is stateless per request: each `/api/inquiry` call sends the current inquiry state, ensuring high reliability.

## 5. Groq Integration
`llm.py` provides a thin standard-library HTTP client for the Groq OpenAI-compatible chat completions endpoint (`openai/gpt-oss-120b` by default). All network, timeout, HTTP, and JSON errors raise `LLMError`, triggering seamless fallback to deterministic templates.

## 6. Prompt Engineering & Grounding
The LLM is **not** fine-tuned. It is adapted to the engineering domain via agent-specific system prompts, context injection (checklist definitions and retrieved quotes), and strict structured JSON output constraints.

## 7. Engineering Checklist
`data/checklist.json` and `checker.py` enforce **25 requirement fields** across **6 engineering services**, **10 conditional rules**, and **12 ambiguous engineering terms** (e.g., *compact*, *heavy-duty*, *waterproof*).

## 8. NLP Preprocessing
`matcher.py` normalises customer inquiries and historical quotations through tokenisation, stopword removal, lightweight stemming, synonym normalisation, and engineering vocabulary normalisation.

## 9. TF-IDF Equations
$$\text{TF-IDF}(t, d) = \text{TF}(t, d) \times \text{IDF}(t)$$
Term frequency measures importance within a document, while inverse document frequency downweights generic terms and upweights distinctive engineering vocabulary.

## 10. Cosine Similarity Equations
$$\cos(\theta) = \frac{A \cdot B}{\|A\| \times \|B\|}$$
Measures the angle between the normalised inquiry vector $A$ and each historical quotation vector $B$.

## 11. Distinctive-Term Overlap Guard
To prevent false positives from generic vocabulary, a match requires at least **2 shared distinctive terms** (terms appearing in three or fewer historical quotations).

## 12. Similarity Thresholds
Configurable thresholds in `data/checklist.json`:
- **Strong match:** $\ge 0.45$
- **Partial match:** $0.20 \le s < 0.45$
- **Low similarity:** $< 0.20$ (triggers human escalation)

## 13. Historical Quote Retrieval
Retrieves and ranks the **12 synthetic historical engineering quotations** from `data/quotes.json` (seeded into SQLite), applying `2×` weighting to curated engineering `scope_tags`.

## 14. SQLite & JSON Fallback
`db.py` automatically creates tables and seeds the 12 historical quotations on startup. If SQLite is unavailable or `data/app.db` is absent, `app.py` seamlessly falls back to `data/quotes.json`.

## 15. Deterministic Pricing
`pricing.py` computes all labour hours, synthetic component costs, subtotals, and VAT (`GIZ_TAX_RATE`, default `0.19`) deterministically in Python. The LLM never performs pricing arithmetic.

## 16. Human-in-the-Loop Safeguards
All draft quotations and optional Tavily external price candidates are explicitly marked as preliminary/unverified and require human engineer approval.

## 17. Offline Operation
When `GROQ_API_KEY` is absent or `LLM_DISABLED=1`, all five agent roles operate deterministically using rule-based extraction and Socratic question templates.

## 18. Testing & Actual Test Results
Executed `python -m pytest -q` using mocked APIs (zero live Groq credits consumed):
- **139 passed** in 10.49s (0 failed, 0 skipped).
- Covers NLP retrieval, checklist validation, five-agent orchestration, offline fallback, Word/CSV export, API endpoints, and privacy-preserving logging.

## 19. Render Deployment Architecture
```mermaid
flowchart LR
    U[User Browser] --> R[Render Web Service - Gunicorn WSGI]
    R --> F[Flask App - app:app]
    F --> S[(Ephemeral SQLite / quotes.json)]
    F -.-> G[Groq API - Runtime Env Var]
    F -.-> T[Tavily API - Optional Env Var]
```
Deployed via `Procfile` (`web: gunicorn app:app --bind 0.0.0.0:$PORT`) and `render.yaml` on Render's free tier.

## 20. Security & Environment-Variable Management
Secrets (`GROQ_API_KEY`, `TAVILY_API_KEY`) are injected exclusively at runtime via Render Environment Variables or local `.env` (git-ignored). Keys are never hardcoded, logged, or exposed to the frontend.

## 21. Privacy & Limitations
- **Privacy:** `inquiry_log` records only aggregate metadata (verdict, field counts, match band, timing)—never customer text.
- **Limitations:** Small synthetic corpus (12 quotes), synthetic labour/component rates, and ephemeral SQLite inquiry logs on Render's free tier.

## 22. Future Scope
- Larger expert-labelled engineering quotation datasets.
- Hybrid dense/sparse (sentence-transformer + TF-IDF) retrieval.
- Verified supplier catalogue integration.
