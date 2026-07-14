# Founder Submission Triage Agent

A FastAPI service that takes a startup pitch deck (PDF or PPTX) and returns a structured VC triage summary — company, sector, stage, ask amount, traction highlights, and three deck-specific red flags — using the Groq API.

---

## What it does

Upload a pitch deck and the service extracts all selectable text (via pdfplumber for PDFs, python-pptx for PPTX files), then sends that text to Groq's Llama 3.3 70B model in JSON mode, validating (and retrying on failure) against the `TriageResult` schema so the response always matches that structure exactly. The result is returned as JSON and rendered as a readable card in the browser UI.

The service exposes two interfaces: a web UI at `/` where you can upload a file and view the formatted result, and a documented REST API at `/analyze` (with Swagger UI at `/docs`) for programmatic access.

---

## Tech stack

| Component | Library / Service |
|---|---|
| API framework | FastAPI |
| PDF extraction | pdfplumber |
| PPTX extraction | python-pptx |
| LLM | Groq (`llama-3.3-70b-versatile`) via `groq` SDK |
| Structured output | Groq JSON mode + Pydantic validation with retry-on-failure |
| Front end | Vanilla HTML / CSS / JavaScript (no framework, no build step) |

The LLM call is isolated in a single function in `main.py`. Swapping to a different provider (e.g. Anthropic, OpenAI) means replacing that one block and its client initialisation.

---

## Setup & run

1. **Clone the repo**
   ```bash
   git clone <repo-url>
   cd triage-agent
   ```

2. **Create and activate a virtual environment**
   ```bash
   python -m venv venv
   # macOS / Linux
   source venv/bin/activate
   # Windows
   venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Add your API key**

   Create a `.env` file in the project root:
   ```
   GROQ_API_KEY=your-key-here
   ```
   Get a key at [console.groq.com/keys](https://console.groq.com/keys).

5. **Start the server**
   ```bash
   uvicorn main:app --reload
   ```

   - Web UI: [http://localhost:8000](http://localhost:8000)
   - API docs: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## Usage

### Web UI

Open [http://localhost:8000](http://localhost:8000), click **Choose a file**, select a `.pdf` or `.pptx` pitch deck, then click **Analyze**. Results appear as a structured card below the upload form.

### API (curl)

```bash
curl -X POST http://localhost:8000/analyze \
  -F "file=@samples/example.pdf"
```

Place a sample deck in `samples/` to test quickly. The endpoint accepts `.pdf` and `.pptx`; any other format returns `415 Unsupported Media Type`.

---

## Output schema

```python
class TriageResult(BaseModel):
    company:    str        # Company name as stated in the deck
    sector:     str        # Industry / vertical
    stage:      str        # Funding stage (e.g. Pre-seed, Seed, Series A)
    ask_amount: str        # Amount being raised
    traction:   list[str]  # Key traction points extracted from the deck
    red_flags:  list[str]  # Deck-specific gaps, inconsistencies, or weaknesses
```

If a field is not stated in the deck the model returns `"Not specified"` rather than guessing.

**Example response**

```json
{
  "company": "Acme AI",
  "sector": "B2B SaaS",
  "stage": "Seed",
  "ask_amount": "$2.5M",
  "traction": [
    "12,000 monthly active users",
    "$85k MRR, 18% month-over-month growth",
    "3 enterprise pilots signed"
  ],
  "red_flags": [
    "No competitive differentiation explained beyond 'AI-powered'",
    "Burn rate and runway not disclosed",
    "Founding team has no prior enterprise sales experience"
  ]
}
```

---

## Design decisions

**JSON mode + validate-and-retry instead of prompt-parsed JSON.** Groq's Llama models support JSON mode (guaranteed valid JSON) but not schema-constrained decoding, so the exact `TriageResult` shape is spelled out in the system prompt and every response is validated against the Pydantic model; a malformed response is fed back to the model for correction (up to 2 retries) rather than returned as-is.

**"Not specified" over guessing.** The system prompt instructs the model to return `"Not specified"` for any field not explicitly stated in the deck. This makes gaps visible rather than masking them with confident-sounding hallucinations.

**Deck-specific red flags.** The prompt explicitly forbids generic startup risks (e.g. "market is competitive") and asks for gaps, inconsistencies, or weaknesses that are actually visible in the uploaded deck. Quality varies with deck quality — a sparse deck will produce less specific flags.

---

## Limitations — what a human should still verify

- **Traction vs. financials confusion.** On metric-dense decks the model may include unit economics (CAC, LTV, gross margin) in the traction list alongside growth figures. Review the list before forwarding it.
- **Red flag depth.** Red flags are only as good as the text in the deck. A polished deck that omits weaknesses will produce weaker flags than a candid one.
- **Image-based and scanned PDFs.** Text extraction works on PDFs with selectable text. Scanned decks or slides saved as images will return a `422` error. Convert to a text-based PDF first.
- **Always verify figures.** The model reads and repeats numbers from the deck — it does not fact-check them. Verify ask amount, MRR, and user counts directly against the source.
