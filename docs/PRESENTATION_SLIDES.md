# Presentation Slides — Socratic Inquiry Web App & Quote Builder

**GIZ AI Innovation Challenge 2027 — Chapter VIII**  
**Developer:** Misti Garg  
**Live Website:** `<RENDER_LIVE_URL>`  
**GitHub Repository:** `<GITHUB_REPO_URL>`

---

## Slide 1 — Title
**AI-Assisted Engineering Inquiry & Draft Quotation System**  
Turning unstructured engineering requests into structured requirements, historical references, and preliminary quotations.  
*Misti Garg · GIZ AI Innovation Challenge 2027 · Engineering · NLP · Backend Systems*

---

## Slide 2 — The Problem
**Engineering inquiries are rarely quotation-ready.**
1. Unstructured descriptions in informal prose.
2. Missing technical specifications (tolerances, materials, quantities).
3. Ambiguous engineering terminology.
4. Manual quotation preparation and historical search.

---

## Slide 3 — The Solution (7-Stage Workflow)
**From raw inquiry to an engineering-ready draft.**
`Customer Inquiry` → `Requirement Extraction` → `Missing Information Detection` → `Historical Retrieval` → `Engineering Analysis` → `Preliminary Cost Estimation` → `Word Quotation + CSV Task List`  
*Human Review Supervisory Band across all stages — final quotation remains human-approved.*

---

## Slide 4 — Five-Agent Architecture
**Five specialised software roles. One coordinated workflow.**
- **01 Intent Recognition** · **02 Requirements & Planning** · **03 Clarification Generation** · **04 Engineering Audit** · **05 Coordinator**
- Orchestrated within a single Flask backend using a single Groq-hosted LLM (`openai/gpt-oss-120b`) with deterministic offline fallback—not five independently trained models.

---

## Slide 5 — NLP & Machine Learning Methodology
**Making engineering language searchable.**
- Preprocessing: tokenisation → stopword removal → lightweight stemming → synonym & engineering vocabulary normalisation.
- $\text{TF-IDF}(t, d) = \text{TF}(t, d) \times \text{IDF}(t)$
- $\cos(\theta) = \frac{A \cdot B}{\|A\| \times \|B\|}$

---

## Slide 6 — Domain-Specific Retrieval & Safeguards
**Similarity alone is not enough.**
- Curated engineering tags (`2×` weighting) & synonym normalisation.
- **Distinctive-term overlap guard:** $\ge 2$ shared distinctive terms.
- **Configurable thresholds:** Strong ($\ge 0.45$), Partial ($0.20\text{–}0.45$), Low ($< 0.20$).

---

## Slide 7 — Pricing & Deterministic Quotation Generation
**Evidence-backed drafts. Deterministic calculations.**
- Historical priors + optional Tavily candidate prices + deterministic Python arithmetic.
- Outputs: Downloadable **Word (`.docx`)** draft quotation and **CSV** task list.
- Every external price candidate is flagged `[RETRIEVED · PENDING]` for human verification.

---

## Slide 8 — Live Website & Deployed Architecture
**Publicly hosted on Render (Free Tier).**
- **WSGI Server:** Gunicorn (`web: gunicorn app:app --bind 0.0.0.0:$PORT`).
- **Routes:** `/` (Inquiry Widget), `/demo` (Company Demo), `/history` (Staff Dashboard), `/api/health`.
- **Groq Mode:** Active when `GROQ_API_KEY` is configured in Render Environment Variables; automatic offline fallback otherwise.

---

## Slide 9 — Testing, Reliability & Limitations
**Designed to recognise uncertainty.**
- **Verified Test Suite:** **139 passed** (`python -m pytest -q`, mocked APIs).
- **Reliability:** SQLite + `quotes.json` fallback, Groq timeout/error fallback, privacy-preserving logging.
- **Limitations:** 12 synthetic historical quotes, synthetic rates, ephemeral SQLite logs on Render free tier.

---

## Slide 10 — Conclusion & Live Demonstration
**From inquiry to informed engineering decisions.**
- **Live App:** `<RENDER_LIVE_URL>`
- **GitHub:** `<GITHUB_REPO_URL>`
- Live walk-through: submit an inquiry end-to-end, observe Socratic questioning, uncertainty flags, and Word/CSV export.
