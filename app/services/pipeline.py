# app/services/pipeline.py
from __future__ import annotations
import os
import tempfile
from typing import Optional, Dict, Any
import pandas as pd
from app.services.mail_utils import build_email# <-- new util we add below
from universal_parser import parse_bank_statement   # ✅ single parser
from financial_model import compute_financial_discipline
from job_model import compute_job_stability
from location_model import compute_geo_stability
from loan_evaluator import emi_from_loan, evaluate_loan
from genai_module import generate_explanation

from app.settings import settings
from app.services.emailer import send_email

# ✅ DB
from app.db import SessionLocal, Analysis


def _transactions_for_payload(parsed: Dict[str, Any]) -> list[dict]:
    """Get a JSON-friendly preview of transactions (up to 500 rows)."""
    tx = parsed.get("transactions")
    if not isinstance(tx, pd.DataFrame) or tx.empty:
        return []   # ✅ avoid index errors
    df = tx.copy()
    if "date" in df.columns:
        df["date"] = df["date"].astype(str)
    return df.head(500).to_dict(orient="records")


def analyze_file(
    file_bytes: bytes,
    filename: str,
    job_title: str,
    location: str,
    loan_amount: int,
    annual_rate: float,
    tenure_months: int,
    years_experience: Optional[float],
    email: Optional[str],
) -> Dict[str, Any]:

    suffix = os.path.splitext(filename or "")[1].lower()
    if suffix not in (".csv", ".pdf", ".xls", ".xlsx"):
        raise ValueError("Only CSV, Excel, or PDF supported.")

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(file_bytes)
        temp_path = tmp.name

    try:
        # ---- Parse statement with universal parser
        parsed = parse_bank_statement(temp_path)

        monthly_income   = float(parsed.get("avg_monthly_income", 0.0))
        monthly_expenses = float(parsed.get("avg_monthly_expenses", 0.0))
        savings          = float(parsed.get("avg_monthly_savings", 0.0))

        # ---- EMI
        annual_rate = float(annual_rate or 12.0)
        tenure_months = int(tenure_months or 12)
        emi = float(emi_from_loan(loan_amount, annual_rate, tenure_months))

        # ---- Financial discipline
        fin_score, _, _ = compute_financial_discipline(
            monthly_income, monthly_expenses,
            target_sr=settings.FIN_TARGET_SR,
            base=settings.FIN_BASE,
            max_score=settings.FIN_MAX,
            k=settings.FIN_K
        )
        free_cash = max(monthly_income - monthly_expenses, 0.0)
        afford = 1.0 if emi <= 0 else max(min(free_cash / emi, 1.0), 0.0)
        fin_score = (1.0 - settings.FIN_AFFORD_BLEND) * fin_score + settings.FIN_AFFORD_BLEND * afford
        savings_rate = 0.0 if monthly_income <= 0 else savings / monthly_income

        # ---- Job & Geo
        job_score = float(compute_job_stability(job_title, years_experience=years_experience))
        geo_score, cost_index = compute_geo_stability(location, monthly_income, savings)

        # ---- Final score
        final_score = settings.W_FIN * fin_score + settings.W_JOB * job_score + settings.W_GEO * geo_score

        # ---- Verdict & explanation
        verdict, human_review, reasons = evaluate_loan(final_score, monthly_income, emi)
        subscores = {'financial': fin_score, 'job': job_score, 'geo': geo_score}
        explanation = generate_explanation(
            verdict, reasons, subscores, savings, job_title, location, emi, monthly_income, use_llm=True
        )

        # ---- Email (optional)
        # ---- Email (optional)
        email_status = None
        if email:
            subject = f"SmartRisk AI: Loan {verdict}"

            tx_df = parsed.get("transactions")
            if isinstance(tx_df, pd.DataFrame) and not tx_df.empty:
                email_body, inline_imgs = build_email(subscores, final_score, tx_df)
            else:
                email_body, inline_imgs = (
                    f"""
                    <html><body>
                      <h2>SmartRisk AI Loan Decision</h2>
                      <p>Verdict: {verdict}</p>
                      <p>Final Score: {final_score:.2f}</p>
                      <p>Reason: {reasons[0] if reasons else "See app for full details."}</p>
                    </body></html>
                    """,
                    None,
                )

            email_status = send_email(email, subject, email_body, subtype="html", inline_images=inline_imgs)

        # ---- Transactions (safe preview)
        transactions = _transactions_for_payload(parsed)

        # ---- Monthly summary (safe, enforce numeric cleaning)
        monthly_summary = []
        tx_df = parsed.get("transactions")

        if isinstance(tx_df, pd.DataFrame) and not tx_df.empty:
            df = tx_df.copy()

            # ✅ Force clean dates & numbers
            if "date" in df.columns:
                df["date"] = pd.to_datetime(df["date"], errors="coerce")
            if "credit" in df.columns:
                df["credit"] = pd.to_numeric(df["credit"], errors="coerce").fillna(0.0)
            if "debit" in df.columns:
                df["debit"] = pd.to_numeric(df["debit"], errors="coerce").fillna(0.0)

            df = df.dropna(subset=["date"])
            if not df.empty:
                monthly_summary = (
                    df.groupby(df["date"].dt.to_period("M"))
                    .agg(income=("credit", "sum"), expenses=("debit", "sum"))
                    .reset_index()
                )
                monthly_summary["month"] = monthly_summary["date"].dt.strftime("%b %Y")
                monthly_summary["savings"] = (
                    monthly_summary["income"] - monthly_summary["expenses"]
                ).astype(float)
                monthly_summary = monthly_summary[
                    ["month", "income", "expenses", "savings"]
                ].to_dict(orient="records")

        # ---- Build response
        result = {
            "monthly_income": monthly_income,
            "monthly_expenses": monthly_expenses,
            "savings": savings,
            "financial_score": float(fin_score),
            "job_score": float(job_score),
            "geo_score": float(geo_score),
            "final_score": float(final_score),
            "emi": float(emi),
            "verdict": str(verdict),
            "human_review_required": bool(human_review),
            "explanation": str(explanation),
            "savings_rate": float(savings_rate),
            "affordability": float(afford),
            "years_experience": None if years_experience is None else float(years_experience),
            "annual_rate": annual_rate,
            "tenure_months": tenure_months,
            "cost_index": float(cost_index) if cost_index is not None else None,
            "email_status": email_status,
            "transactions": transactions,
            "monthly_summary": monthly_summary,
        }

        # ---- Persist to DB
        db = SessionLocal()
        try:
            rec = Analysis(
                job_title=job_title,
                location=location,
                loan_amount=float(loan_amount),
                annual_rate=annual_rate,
                tenure_months=tenure_months,
                monthly_income=monthly_income,
                monthly_expenses=monthly_expenses,
                savings=savings,
                financial_score=fin_score,
                job_score=job_score,
                geo_score=geo_score,
                final_score=final_score,
                emi=emi,
                verdict=verdict,
                human_review_required=human_review,
                explanation=explanation,
                email=email,
                transactions=transactions,
                monthly_summary=monthly_summary,
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            result["analysis_id"] = rec.id
        finally:
            db.close()

        return result

    finally:
        try:
            os.remove(temp_path)
        except Exception:
            pass
