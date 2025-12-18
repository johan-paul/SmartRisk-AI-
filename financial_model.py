# financial_model.py
# SmartRisk AI — Financial Discipline (logistic-scaled) + Aggregation helpers

from __future__ import annotations
import re
import numpy as np
import pandas as pd

_TRANSFERS_RE = re.compile(
    r"\b(transfer|to\s*savings|own\s*acct|self|wallet|upi\s*to|neft\s*to|imps\s*to|fund\s*move)\b",
    re.IGNORECASE,
)
_INCOME_RE = re.compile(
    r"\b(salary|stipend|payroll|wage|income|credit\s*salary|bonus|interest|cashback)\b",
    re.IGNORECASE,
)
_REFUND_RE = re.compile(r"\b(refund|reversal|chargeback)\b", re.IGNORECASE)

def _to_float(x) -> float:
    try:
        return float(str(x).replace(",", "").replace("₹", "").strip())
    except Exception:
        return np.nan

def _norm_type(series: pd.Series) -> pd.Series:
    t = (
        series.astype(str)
        .str.lower()
        .str.replace(".", "", regex=False)
        .str.strip()
    )
    return t.replace(
        {"debit": "debit", "debits": "debit", "debited": "debit", "dr": "debit", "d": "debit", "db": "debit",
         "credit": "credit", "credits": "credit", "credited": "credit", "cr": "credit", "c": "credit"}
    )

# -------------------- DISCIPLINE SCORE (updated, non-saturating) -------------------- #
def compute_financial_discipline(
    avg_income: float,
    avg_expenses: float,
    *,
    target_sr: float = 0.35,   # savings-rate considered “very good” (35%)
    base: float = 0.10,        # floor score for low savers
    max_score: float = 0.90,   # cap so we don’t hand out 1.0
    k: float = 6.0             # curve steepness (higher = sharper around target)
) -> tuple[float, float, dict]:

    avg_income   = float(avg_income or 0.0)
    avg_expenses = float(abs(avg_expenses or 0.0))

    if avg_income <= 0:
        details = {"savings_rate": 0.0, "free_cash": 0.0, "target_sr": target_sr, "k": k}
        return 0.0, 0.0, details

    savings = max(avg_income - avg_expenses, 0.0)
    sr = savings / avg_income  # savings rate ∈ [0, +)

    # Logistic around target_sr: sr==target_sr -> sig≈0.5
    sig = 1.0 / (1.0 + np.exp(-k * (sr - target_sr)))      # ∈ (0,1)
    score = base + (max_score - base) * sig                 # ∈ (base,max_score)
    score = float(np.clip(score, 0.0, 1.0))

    details = {
        "savings_rate": float(round(sr, 4)),
        "free_cash": float(round(savings, 2)),
        "target_sr": float(target_sr),
        "base": float(base),
        "max_score": float(max_score),
        "k": float(k),
    }
    return score, float(savings), details

# -------------------- OPTIONAL: compute from a transactions DataFrame -------------------- #
def calculate_financial_score(df: pd.DataFrame) -> dict:
    """
    Accepts either schema:
      A) ['date','description','debit','credit']
      B) ['date','description','amount','type'] (type in {Credit/Debit, Cr/Dr})

    Returns dict with:
      - financial_score (logistic-scaled)
      - savings (avg_income - avg_expenses)
      - avg_income, avg_expenses
      - savings_rate (for UI) and months
    """
    if df is None or df.empty:
        return {"financial_score": 0.0, "savings": 0.0, "avg_income": 0.0, "avg_expenses": 0.0,
                "savings_rate": 0.0, "months": 0}

    data = df.copy()
    data.columns = [c.strip().lower() for c in data.columns]

    # Dates & months
    if "date" in data.columns:
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        months = int(data["date"].dt.to_period("M").nunique() or 1)
    else:
        months = 1

    # Ensure debit/credit
    if "debit" in data.columns and "credit" in data.columns:
        data["debit"]  = data["debit"].apply(_to_float).fillna(0.0)
        data["credit"] = data["credit"].apply(_to_float).fillna(0.0)
    elif "amount" in data.columns and "type" in data.columns:
        amt = data["amount"].apply(_to_float).fillna(0.0)
        t   = _norm_type(data["type"])
        is_credit = t.eq("credit") | ((~t.isin(["credit","debit"])) & (amt > 0))
        is_debit  = t.eq("debit")  | ((~t.isin(["credit","debit"])) & (amt < 0))
        data["credit"] = amt.where(is_credit, 0.0)
        data["debit"]  = amt.where(is_debit,  0.0).abs()
    else:
        return {"financial_score": 0.0, "savings": 0.0, "avg_income": 0.0, "avg_expenses": 0.0,
                "savings_rate": 0.0, "months": months}

    if "description" not in data.columns:
        data["description"] = ""

    desc = data["description"].astype(str)

    # Income: credits with income-like keywords, excluding refunds
    income_mask = (data["credit"] > 0)
    income_mask = income_mask & desc.str.contains(_INCOME_RE)
    income_mask = income_mask & (~desc.str.contains(_REFUND_RE))
    total_income = float(data.loc[income_mask, "credit"].sum())

    # Expenses: debits excluding obvious self-transfers
    expense_mask = (data["debit"] > 0) & (~desc.str.contains(_TRANSFERS_RE))
    total_expenses = float(data.loc[expense_mask, "debit"].sum())

    avg_income   = total_income / months if months else 0.0
    avg_expenses = total_expenses / months if months else 0.0

    score, savings, details = compute_financial_discipline(avg_income, avg_expenses)

    return {
        "financial_score": float(score),
        "savings": float(savings),
        "avg_income": float(avg_income),
        "avg_expenses": float(avg_expenses),
        "savings_rate": details["savings_rate"],
        "months": months,
    }
