from __future__ import annotations
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional
import json
from fastapi.responses import StreamingResponse
from app.services.report_utils import generate_city_distribution_chart, generate_job_distribution_chart
from io import BytesIO
from fastapi.responses import StreamingResponse
from app.schemas import AnalyzeResponse
from app.services.pipeline import analyze_file
from app.settings import settings

# ✅ DB imports
from app.db import SessionLocal, Analysis

app = FastAPI(title="SmartRisk AI Backend", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOW_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/analytics/cities")
def loan_city_distribution():
    img_bytes = generate_city_distribution_chart()
    if not img_bytes:
        return {"detail": "No data available"}
    return StreamingResponse(BytesIO(img_bytes), media_type="image/png")


@app.get("/analytics/jobs")
def loan_job_distribution():
    img_bytes = generate_job_distribution_chart()
    if not img_bytes:
        return {"detail": "No data available"}
    return StreamingResponse(BytesIO(img_bytes), media_type="image/png")

@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(
    file: UploadFile = File(...),
    job_title: str = Form(...),
    location: str = Form(...),
    loan_amount: int = Form(...),
    annual_rate: float = Form(12.0),
    tenure_months: int = Form(12),
    years_experience: Optional[float] = Form(None),
    email: Optional[str] = Form(None),
):
    try:
        content = await file.read()
        result = analyze_file(
            file_bytes=content,
            filename=file.filename or "statement",
            job_title=job_title,
            location=location,
            loan_amount=loan_amount,
            annual_rate=annual_rate,
            tenure_months=tenure_months,
            years_experience=years_experience,
            email=email,
        )
        return AnalyzeResponse(**result)

    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Processing failed: {e}") from e


@app.get("/analyses")
def list_analyses(limit: int = 50):
    db = SessionLocal()
    try:
        rows = db.query(Analysis).order_by(Analysis.ts.desc()).limit(limit).all()
        return [
            {
                "id": r.id,
                "ts": r.ts,
                "verdict": r.verdict,
                "final_score": r.final_score,
                "monthly_income": r.monthly_income,
                "emi": r.emi,
            }
            for r in rows
        ]
    finally:
        db.close()


@app.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: int):
    db = SessionLocal()
    try:
        row = db.query(Analysis).filter(Analysis.id == analysis_id).first()
        if not row:
            raise HTTPException(status_code=404, detail="analysis not found")

        # ✅ Parse JSON fields if stored as string
        transactions = []
        if row.transactions:
            try:
                transactions = json.loads(row.transactions)
            except Exception:
                transactions = row.transactions  # fallback raw

        monthly_summary = []
        if row.monthly_summary:
            try:
                monthly_summary = json.loads(row.monthly_summary)
            except Exception:
                monthly_summary = row.monthly_summary  # fallback raw

        return {
            "id": row.id,
            "ts": row.ts,
            "job_title": row.job_title,
            "location": row.location,
            "loan_amount": row.loan_amount,
            "annual_rate": row.annual_rate,
            "tenure_months": row.tenure_months,
            "monthly_income": row.monthly_income,
            "monthly_expenses": row.monthly_expenses,
            "savings": row.savings,
            "financial_score": row.financial_score,
            "job_score": row.job_score,
            "geo_score": row.geo_score,
            "final_score": row.final_score,
            "emi": row.emi,
            "verdict": row.verdict,
            "human_review_required": row.human_review_required,
            "explanation": row.explanation,
            "email": row.email,
            "transactions": transactions,
            "monthly_summary": monthly_summary,
        }
    finally:
        db.close()
