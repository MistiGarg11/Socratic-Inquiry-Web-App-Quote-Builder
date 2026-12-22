# Socratic Inquiry Web App & Quote Builder

**GIZ AI Innovation Challenge 2027 — Chapter VIII**  
**Developer:** Misti Garg\
**Live Website:** https://socratic-inquiry-web-app-quote-builder.onrender.com

---

## 1. Project Overview

Engineering inquiries from prospective customers rarely arrive quotation-ready. They are typically written in informal, unstructured prose, omit critical technical specifications (such as tolerances, materials, quantities, or operating environments), and use ambiguous terminology.

The **Socratic Inquiry Web App & Quote Builder** addresses this gap by converting unstructured engineering requests into structured requirements, surfacing comparable historical quotations, asking targeted Socratic follow-up questions when specifications are missing, and generating preliminary cost estimates—all under explicit human engineering supervision.

---

## 2. Key Features

- **Conversational Engineering Inquiry:** Multi-turn web interface for submitting unstructured requests and answering follow-up questions.
- **Five-Agent Orchestration:** Five specialised software-agent roles coordinated within one Flask application (Intent Recognition, Requirements Planning, Clarification Generation, Engineering Audit, and Coordinator)—not five independently trained AI models.
- **Groq API Integration:** Hosted LLM inference (`openai/gpt-oss-120b` by default) adapted via structured prompts, context injection, and output constraints.
- **Socratic Clarification:** Detects missing or ambiguous specifications against a 25-field technical checklist and generates focused follow-up questions.
- **Technical Checklist:** Evaluates 25 requirement fields across 6 engineering services, 10 conditional rules, and 12 ambiguous engineering terms.
- **Historical Quote Retrieval:** Matches incoming inquiries against 12 synthetic historical engineering quotations.
- **TF-IDF & Cosine Similarity:** Custom-built TF-IDF vectoriser and cosine similarity ranker with curated engineering tag weighting (`2×`) and synonym normalisation.
- **Low-Similarity Detection:** Distinctive-term overlap guard (`≥ 2` shared distinctive terms) and configurable similarity thresholds (`≥ 0.45` strong, `0.20–0.45` partial, `< 0.20` low) to prevent unsupported matches.
- **Deterministic Cost Calculations:** All labour, component, and tax arithmetic is executed deterministically in Python—never by the LLM.
- **Word & CSV Export:** Generates downloadable `.docx` draft quotations (`python-docx`) and `.csv` engineering task lists.
- **Offline Fallback:** Full rule-based deterministic fallback when `GROQ_API_KEY` is absent or `LLM_DISABLED=1`, plus automatic JSON fallback if SQLite is unavailable.
- **Human Engineering Supervision:** Every draft quotation and external price candidate is flagged for human engineer review before finalisation.

---

## 3. Architecture

```mermaid
flowchart TD
    C[Customer] --> FE[HTML / CSS / JS Frontend]
    FE --> BE[Flask Backend & Coordinator]
    BE --> A1[1. Intent Recognition]
    BE --> A2[2. Requirements Planning]
    BE --> A3[3. Clarification Generation]
    BE --> A4[4. Engineering Audit]
    BE --> A5[5. Coordinator]
    A1 & A2 & A3 & A4 --> LLM[Groq API / Offline Fallback]
    A2 --> TFIDF[TF-IDF + Cosine Similarity Matcher]
    TFIDF --> DB[(SQLite DB / quotes.json Fallback)]
    A5 --> PR[Deterministic Pricing Engine]
    PR --> OUT[Word .docx Quotation & CSV Task List]
```

> **Note:** The five agents are specialised software roles orchestrated within a single Python/Flask backend, sharing state and calling a single Groq-hosted LLM (or deterministic fallback) where appropriate.

---

## 4. Technology Stack

| Technology | Purpose |
|---|---|
| **Python 3.11+** | Core backend logic, NLP, and deterministic pricing |
| **Flask & Gunicorn** | Web framework, REST API endpoints, and production WSGI server |
| **Groq API** | Hosted LLM inference (`openai/gpt-oss-120b`) with offline fallback |
| **SQLite + JSON** | Primary storage (`data/app.db`) with `data/quotes.json` fallback |
| **Custom TF-IDF** | Historical quotation similarity retrieval and ranking |
| **Tavily (optional)** | External candidate component/supplier price discovery |
| **HTML / CSS / JS** | Multi-turn conversational UI, `/demo` site, and `/history` dashboard |
| **python-docx & CSV** | Downloadable Word quotation and CSV task-list generation |
| **Pytest** | Automated unit and integration test suite |

---

## 5. Project Structure

```text
├── app.py                  # Flask application, routes, and startup initialisation
├── agents.py               # Five-agent orchestration and workflow control
├── ai_layer.py             # LLM prompt construction and response parsing
├── checker.py              # 25-field checklist, 10 conditional rules, 12 ambiguous terms
├── matcher.py              # Custom TF-IDF, cosine similarity, and overlap guard
├── pricing.py              # Deterministic pricing engine and optional Tavily search
├── engineering_analysis.py # Engineering decision framework and audit logic
├── db.py                   # SQLite initialisation, seeding, and privacy-preserving logging
├── export.py               # Word (.docx) and CSV export generators
├── llm.py                  # Groq API client with timeout and offline fallback
├── data/
│   ├── quotes.json         # 12 synthetic historical engineering quotations
│   └── checklist.json      # Technical checklist, rules, and ambiguous terms
├── static/                 # Frontend HTML, CSS, and JavaScript assets
├── tests/                  # Automated pytest suite
├── docs/                   # Technical report, presentation slides, and demo script
├── Procfile                # Gunicorn production start command
├── render.yaml             # Render Blueprint configuration
├── requirements.txt        # Python dependencies
└── .env.example            # Environment variable template
```

---

## 6. Local Installation (Windows PowerShell)

```powershell
git clone <repository-url>
cd <repository-folder>

python -m venv .venv
.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt

Copy-Item .env.example .env
```

Open `.env` in a text editor and add your Groq API key (`GROQ_API_KEY=...`). **Never commit `.env` or share your API key.**

Start the local development server:

```powershell
python app.py
```

Open `http://127.0.0.1:5000` in your browser.
- `/` — Main Socratic Inquiry & Quote Builder widget
- `/demo` — Fictional company demonstration homepage embedding the widget
- `/history` — Staff analytics dashboard (privacy-preserving; no customer text stored)

---

## 7. Offline Mode

If `GROQ_API_KEY` is omitted or `LLM_DISABLED=1` is set, the application automatically runs in **offline mode**. All requirement extraction, Socratic questioning, TF-IDF historical retrieval, deterministic pricing, and Word/CSV exports continue to function using rule-based templates without external API calls.

---

## 8. Environment Variables

| Variable | Mandatory | Default | Description |
|---|---|---|---|
| `GROQ_API_KEY` | No (optional) | `""` | Groq API key for live LLM mode; omit for offline mode |
| `GROQ_MODEL` | No | `openai/gpt-oss-120b` | Groq-hosted model identifier |
| `LLM_DISABLED` | No | `0` | Set to `1` to force offline rule-based mode |
| `TAVILY_API_KEY` | No | `""` | Optional Tavily key for external candidate price lookup |
| `GIZ_TAX_RATE` | No | `0.19` | Configurable VAT/tax rate for deterministic totals |
| `GIZ_DB` | No | `data/app.db` | Custom SQLite database file path |

---

## 9. Testing

Run the complete automated test suite:

```powershell
python -m pytest -q
```

Verified result: **139 passed** (using mocked APIs; no live Groq credits consumed).

---

## 10. Render Deployment

This repository includes `Procfile`, `render.yaml`, and `requirements.txt` (with `gunicorn`) for zero-configuration deployment on Render's free tier:

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `gunicorn app:app --bind 0.0.0.0:$PORT`
- **Health Check Path:** `/api/health`

Push this repository to GitHub, connect it to Render as a **Web Service**, and add `GROQ_API_KEY` (and optionally `TAVILY_API_KEY`) in Render's **Environment Variables** dashboard. See [Render's official Python deployment documentation](https://render.com/docs/deploy-flask) for details.

---

## 11. Privacy and Limitations

- **Synthetic Data:** The 12 historical quotations and labour rates are synthetic demonstration data, not real company records.
- **Human Supervision:** All generated quotations and external price candidates require human engineering verification before commercial use.
- **Privacy-Preserving Logging:** Customer inquiry text, answers, and tick-box selections are never stored in `inquiry_log`; only aggregate metadata (verdict, field counts, match band, timing) is logged.
- **Render Free Tier Persistence:** Render's free tier uses an ephemeral filesystem. SQLite inquiry logs (`data/app.db`) reset on service restarts or redeploys, while the 12 historical quotations are automatically re-seeded from `data/quotes.json` on startup.

---

## 12. Author

**Misti Garg**  
GIZ AI Innovation Challenge 2027 — Chapter VIII
