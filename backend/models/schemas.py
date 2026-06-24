import re
from datetime import datetime
from pydantic import BaseModel, field_validator


# ── Memo Mode ─────────────────────────────────────────────────────────────────

class MemoRequest(BaseModel):
    ticker: str
    compare_ticker: str | None = None

    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, v: str) -> str:
        v = v.strip().upper()
        if not v:
            raise ValueError("Ticker cannot be empty")
        if not re.match(r"^[A-Z0-9.\-]{1,10}$", v):
            raise ValueError("Ticker must be 1–10 alphanumeric characters")
        return v

    @field_validator("compare_ticker")
    @classmethod
    def validate_compare_ticker(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().upper()
        if not v:
            return None
        if not re.match(r"^[A-Z0-9.\-]{1,10}$", v):
            raise ValueError("Compare ticker must be 1–10 alphanumeric characters")
        return v


class MemoResponse(BaseModel):
    ticker: str
    company_name: str | None
    sector: str | None
    industry: str | None
    description: str | None
    market_cap: int | None
    current_price: float | None
    trailing_pe: float | None
    eps: float | None
    revenue: int | None
    gross_margin: float | None
    debt_to_equity: float | None
    week_52_high: float | None
    week_52_low: float | None
    generated_at: datetime
    memo: str | None = None


class MemoOutput(BaseModel):
    """Slim response returned to the client."""
    ticker: str
    generated_at: datetime
    memo: str


# ── Research Agent Mode ───────────────────────────────────────────────────────

class ResearchAgentRequest(BaseModel):
    question: str

    @field_validator("question")
    @classmethod
    def validate_question(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Research question cannot be empty")
        if len(v) > 1000:
            raise ValueError("Research question must be 1000 characters or fewer")
        return v


class ResearchAgentResponse(BaseModel):
    question: str
    generated_at: datetime
    report: str
    research_trace: dict


# ── History Models ────────────────────────────────────────────────────────────

class MemoHistoryItem(BaseModel):
    id: int
    ticker: str
    generated_at: datetime
    preview: str


class MemoHistoryDetail(BaseModel):
    id: int
    ticker: str
    generated_at: datetime
    memo: str


class ResearchHistoryItem(BaseModel):
    id: int
    question: str
    generated_at: datetime
    final_confidence_score: int | None


class ResearchHistoryDetail(BaseModel):
    id: int
    question: str
    generated_at: datetime
    report: str
    research_trace: dict
