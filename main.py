from universal_parser import parse_bank_statement
from financial_model import compute_financial_discipline   # returns (score, savings, details)
from job_model import compute_job_stability               # now supports years_experience
from location_model import compute_geo_stability          # ✅ updated version
from loan_evaluator import emi_from_loan, evaluate_loan
from genai_module import generate_explanation
import pandas as pd


def run_for_user(statement_path, job_title, location, loan_amount,
                 annual_rate=12.0, tenure_months=12, years_experience=None):
    # ✅ Directly use the universal parser (works for PDF, CSV, Excel)
    parsed = parse_bank_statement(statement_path)

    monthly_income   = parsed['avg_monthly_income']
    monthly_expenses = parsed['avg_monthly_expenses']
    savings          = parsed['avg_monthly_savings']

    # ✅ transactions DataFrame
    df = parsed["transactions"].copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    # --- Monthly summary for chart ---
    monthly_summary_df = (
        df.groupby(df["date"].dt.to_period("M"))
          .agg(income=("credit", "sum"), expenses=("debit", "sum"))
          .reset_index()
    )
    monthly_summary_df["month"] = monthly_summary_df["date"].astype(str)
    monthly_summary_df["savings"] = (
        monthly_summary_df["income"] - monthly_summary_df["expenses"]
    )

    # Convert to list of dicts for JSON output
    monthly_summary = monthly_summary_df[["month", "income", "expenses", "savings"]] \
                        .to_dict(orient="records")

    # ✅ compute EMI
    emi = emi_from_loan(loan_amount, annual_rate, tenure_months)

    # ✅ financial discipline
    financial_score, _, fin_details = compute_financial_discipline(
        monthly_income, monthly_expenses,
        target_sr=0.30, base=0.15, max_score=0.95, k=5.0
    )

    free_cash = max(monthly_income - monthly_expenses, 0.0)
    afford = 1.0 if emi <= 0 else max(min(free_cash / emi, 1.0), 0.0)
    financial_score = 0.70 * financial_score + 0.30 * afford

    # ✅ Job stability
    job_score = compute_job_stability(job_title, years_experience=years_experience)

    # ✅ Geo stability
    geo_score, cost_index = compute_geo_stability(location, monthly_income, savings)

    # ✅ Final Score Weights
    w_fin, w_job, w_geo = 0.50, 0.30, 0.20
    final_score = w_fin * financial_score + w_job * job_score + w_geo * geo_score

    # ✅ Verdict
    verdict, human_review, reasons = evaluate_loan(final_score, monthly_income, emi)

    subscores = {'financial': financial_score, 'job': job_score, 'geo': geo_score}
    explanation = generate_explanation(
        verdict, reasons, subscores, savings, job_title, location, emi, monthly_income, use_llm=True
    )

    savings_rate = 0.0 if monthly_income <= 0 else savings / monthly_income

    return {
        "monthly_income": monthly_income,
        "monthly_expenses": monthly_expenses,
        "savings": savings,
        "financial_score": financial_score,
        "job_score": job_score,
        "geo_score": geo_score,
        "final_score": final_score,
        "emi": emi,
        "verdict": verdict,
        "human_review_required": human_review,
        "explanation": explanation,
        "savings_rate": savings_rate,
        "affordability": afford,
        "years_experience": years_experience,
        "cost_index": cost_index,
        "transactions": df.to_dict(orient="records"),     # ✅ keep transactions
        "monthly_summary": monthly_summary                # ✅ now included
    }


# optional: local quick test
if __name__ == "__main__":
    # quick test with your sample PDF/CSV/Excel
    res = run_for_user(
        "C:/Users/djoha/OneDrive/Desktop/iith/bank statements/bank_good_statement.pdf",
        job_title="Delivery Rider",
        location="Coimbatore",
        loan_amount=10000
    )
    print("Monthly summary:", res.get("monthly_summary"))
