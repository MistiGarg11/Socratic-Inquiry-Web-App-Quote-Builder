# Demonstration Script (5–7 Minutes) — Deployed Application

**Target Environment:** Live Render URL (`<RENDER_LIVE_URL>`)  
**Presenter:** Misti Garg  

---

## 1. Opening the Live Application (0:00 – 0:45)
- Open `<RENDER_LIVE_URL>` in a clean browser window.
- Briefly show `/api/health` in a second tab to confirm `status: "ok"`, `quotes_indexed: 12`, and whether `mode` is `"ai"` (Groq active) or `"offline"`.
- Mention `/demo` (embedded company homepage) and `/history` (privacy-preserving staff dashboard).

## 2. Explaining the Problem (0:45 – 1:15)
- Explain that engineering inquiries arrive unstructured, missing tolerances, materials, and quantities.

## 3. Aluminium Enclosure Inquiry & Socratic Questioning (1:15 – 2:45)
- **Input:**  
  `We need a custom aluminium enclosure for outdoor electronics, around 300 x 200 x 120 mm, quantity 15.`
- Click **Analyse Inquiry**.
- Point out the extracted requirements, historical quote match, and **Clarify** verdict with targeted Socratic follow-up questions (e.g., IP rating, surface finish, mounting).
- Answer one or two follow-up questions and re-submit to show multi-turn refinement.

## 4. Air Purifier Scenario & Pricing Safeguards (2:45 – 4:00)
- **Input:**  
  `Design and prototype a compact indoor air purifier with HEPA H13 filter, 24V DC blower, PM2.5 sensor, and microcontroller control. Quantity 5.`
- Highlight the deterministic cost breakdown, synthetic component/labour rates, and human-verification flags.

## 5. Low-Similarity / Out-of-Scope Request (4:00 – 4:45)
- **Input:**  
  `Can you cater lunch for 50 people next Tuesday?`
- Show that the system safely rejects out-of-scope requests without fabricating a quotation.

## 6. Word & CSV Export (4:45 – 5:30)
- Return to the aluminium enclosure or air purifier result and click **Download Word (.docx)** and **Download CSV**.
- Open both files briefly to show the structured quotation and task list.

## 7. Groq Integration, Offline Fallback & Human Supervision (5:30 – 6:30)
- Explain that Groq (`openai/gpt-oss-120b`) assists with language understanding, while Python handles all TF-IDF matching, checklist rules, and pricing arithmetic.
- Note that if `GROQ_API_KEY` is absent, the app seamlessly runs in deterministic offline mode.

---

## Screen-Capture Recording Checklist
- [ ] Browser zoom set to 100%–110% for readability.
- [ ] No personal bookmarks, notifications, or API keys visible on screen.
- [ ] Live Render URL warmed up 30 seconds before recording (free tier cold start).
- [ ] Microphone audio tested and clear.
- [ ] Word (`.docx`) and CSV downloads verified in Downloads folder.
