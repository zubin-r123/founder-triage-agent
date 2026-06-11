from pydantic import BaseModel
from typing import List


class TriageResult(BaseModel):
    company: str
    sector: str
    stage: str
    ask_amount: str
    traction: List[str]
    red_flags: List[str]


class ExtractedText(BaseModel):
    filename: str
    page_count: int
    text: str
