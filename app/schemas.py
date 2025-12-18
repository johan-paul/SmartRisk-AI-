from __future__ import annotations
from typing import Optional, List
from pydantic import BaseModel, conint, confloat, Field

class AnalyzeQuery(BaseModel):
    job_title: str
    location: str
    loan_amount: conint(ge=0)
    annual_rate: confloat(ge=0) = 12.0
    tenure_months: conint(ge=1) = 12
    years_experience: Optional[confloat(ge=0)] = None
    email: Optional[str] = None


class Transaction(BaseModel):
    date: str
    description: str
    debit: float
    credit: float
    balance: Optional[float] = None
    category: Optional[str] = None


class MonthlySummary(BaseModel):   # ✅ NEW
    month: str
    income: float
    expenses: float
    savings: float


class AnalyzeResponse(BaseModel):
    analysis_id: Optional[int] = None

    monthly_income: float
    monthly_expenses: float
    savings: float

    financial_score: float
    job_score: float
    geo_score: float
    final_score: float

    emi: float
    verdict: str
    human_review_required: bool
    explanation: str

    savings_rate: Optional[float] = None
    affordability: Optional[float] = None
    years_experience: Optional[float] = None
    cost_index: Optional[float] = None

    email_status: Optional[dict] = None
    transactions: Optional[List[Transaction]] = Field(default_factory=list)
    monthly_summary: List[MonthlySummary] = Field(default_factory=list)  # ✅ Always list
