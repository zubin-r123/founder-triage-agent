import io
import os
import pdfplumber
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from groq import Groq
from pydantic import ValidationError
from models import TriageResult
from pptx import Presentation

load_dotenv()

app = FastAPI()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL = "llama-3.3-70b-versatile"
MAX_RETRIES = 2


@app.get("/")
async def root():
    return FileResponse("static/index.html")

SYSTEM_PROMPT = """You are a VC analyst reviewing a pitch deck.
Extract the requested fields from the deck text provided.
If a field is not explicitly stated in the deck, return "Not specified" — do not guess.
For red_flags, identify actual gaps, inconsistencies, or weaknesses present in this specific deck; do not list generic startup risks.

Respond with a single JSON object and nothing else — no markdown fences, no commentary — matching exactly this shape:
{
  "company": string,
  "sector": string,
  "stage": string,
  "ask_amount": string,
  "traction": string[],
  "red_flags": string[]
}"""


def extract_pdf_text(contents: bytes) -> str:
    pages = []
    with pdfplumber.open(io.BytesIO(contents)) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
    return "\n\n".join(pages)


def extract_pptx_text(contents: bytes) -> str:
    prs = Presentation(io.BytesIO(contents))
    slides = []
    for slide in prs.slides:
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                texts.append(shape.text_frame.text)
        slides.append("\n".join(t for t in texts if t.strip()))
    return "\n\n".join(slides)


def call_groq(deck_text: str) -> TriageResult:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": deck_text},
    ]

    for attempt in range(MAX_RETRIES + 1):
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0,
        )
        content = response.choices[0].message.content

        try:
            return TriageResult.model_validate_json(content)
        except ValidationError as e:
            if attempt == MAX_RETRIES:
                raise HTTPException(
                    status_code=502,
                    detail="The model did not return a schema-valid result after retrying.",
                )
            messages.append({"role": "assistant", "content": content})
            messages.append({
                "role": "user",
                "content": f"That response was invalid: {e}. Return corrected JSON only, matching the schema exactly.",
            })


@app.post("/analyze", response_model=TriageResult)
async def analyze(file: UploadFile = File(...)):
    filename = file.filename.lower()
    contents = await file.read()

    if filename.endswith(".pdf"):
        deck_text = extract_pdf_text(contents)
    elif filename.endswith(".pptx"):
        deck_text = extract_pptx_text(contents)
    else:
        raise HTTPException(
            status_code=415,
            detail="Unsupported file type. Upload a .pdf or .pptx file.",
        )

    if len(deck_text.strip()) < 50:
        raise HTTPException(
            status_code=422,
            detail="Extracted text is too short to analyze. The file may be image-based or contain no readable text.",
        )

    return call_groq(deck_text)
