import io
import os
import pdfplumber
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from google import genai
from google.genai import types
from models import TriageResult
from pptx import Presentation

load_dotenv()

app = FastAPI()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


@app.get("/")
async def root():
    return FileResponse("static/index.html")

SYSTEM_PROMPT = """You are a VC analyst reviewing a pitch deck.
Extract the requested fields from the deck text provided.
If a field is not explicitly stated in the deck, return "Not specified" — do not guess.
For red_flags, identify actual gaps, inconsistencies, or weaknesses present in this specific deck; do not list generic startup risks."""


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

    response = client.models.generate_content(
        model="gemini-2.5-flash-lite",
        contents=deck_text,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=TriageResult,
        ),
    )

    return TriageResult.model_validate_json(response.text)
