import pandas as pd
import numpy as np
import pdfplumber
from datetime import datetime
import re
import os
import camelot

# --------------------------------
# Keyword alias dictionaries
# --------------------------------
ALIASES = {
    "date": ["date", "txn date", "transaction date", "posting date", "value date", "trans date", "dt"],
    "desc": ["description", "narration", "details", "particulars", "txn details", "remarks"],
    "debit": ["debit", "withdrawal", "withdrawals", "dr", "wdl", "withd", "payment", "paid", "charges", "outflow"],
    "credit": ["credit", "deposit", "deposits", "cr", "received", "inflow"],
    "amount": ["amount", "amt", "transaction amount", "txn amount", "value"],
    "balance": ["balance", "closing balance", "avail balance", "available balance", "ledger balance", "bal"],
    "type": ["type", "txn type", "transaction type", "dr/cr", "cr/dr"],
}

# --------------------------------
# Helpers
# --------------------------------
def _normalize_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h).lower().strip())

def _to_numeric_series(s: pd.Series) -> pd.Series:
    s = s.astype(str).str.strip()
    neg_mask = s.str.match(r"^\(.*\)$")
    s = s.str.replace(r"^\(|\)$", "", regex=True)
    s = (s.str.replace(",", "", regex=False)
           .str.replace("₹", "", regex=False)
           .str.replace("INR", "", regex=False)
           .str.replace(" ", "", regex=False))
    s = s.replace({"": np.nan, "-": np.nan, "—": np.nan, "–": np.nan})
    out = pd.to_numeric(s, errors="coerce")
    out = out.where(~neg_mask, -out.abs())
    return out

def _parse_date_flex(val):
    if pd.isna(val):
        return None
    val = str(val).strip()
    fmts = [
        "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d/%b/%Y",
        "%d-%b-%y", "%d/%m/%y", "%d.%m.%Y", "%d.%m.%y"
    ]
    for f in fmts:
        try:
            return datetime.strptime(val, f).date()
        except:
            continue
    try:
        return pd.to_datetime(val, errors="coerce").date()
    except:
        return None

# --------------------------------
# Header splitter (bank-specific)
# --------------------------------
def _split_headers(headers):
    header_line = " ".join(headers).lower()

    # 🔥 Bank of India (with Cheque No column)
    if "cheque" in header_line and "withdrawal" in header_line and "deposit" in header_line:
        return ["Sl No", "Txn Date", "Description", "Cheque No", "Debit", "Credit", "Balance"]

    # Bank of India (without Cheque No)
    if "withdrawal" in header_line and "deposit" in header_line:
        return ["Date", "Value Date", "Description", "Debit", "Credit", "Balance"]

    # SBI
    if "withdrawal amt" in header_line and "deposit amt" in header_line:
        return ["Date", "Description", "Debit", "Credit", "Balance"]

    # HDFC
    if "debit amt" in header_line and "credit amt" in header_line:
        return ["Date", "Description", "Debit", "Credit", "Balance"]

    return headers

def _safe_dataframe(rows, headers):
    """Ensure headers match row length by padding or truncating."""
    if not rows or not headers:
        return pd.DataFrame()

    fixed_headers = headers.copy()
    row_len = len(rows[0])

    if len(fixed_headers) < row_len:
        fixed_headers += [f"extra_{i}" for i in range(len(fixed_headers), row_len)]
    elif len(fixed_headers) > row_len:
        fixed_headers = fixed_headers[:row_len]

    return pd.DataFrame(rows, columns=fixed_headers)

# --------------------------------
# Column detection
# --------------------------------
def _detect_columns(df: pd.DataFrame):
    norm_cols = {_normalize_header(c): c for c in df.columns}
    mapping = {}
    for role, aliases in ALIASES.items():
        for alias in aliases:
            norm_alias = _normalize_header(alias)
            for col_norm, col_orig in norm_cols.items():
                if norm_alias in col_norm:
                    mapping[role] = str(col_orig)
                    break
            if role in mapping:
                break
    return mapping

def _fallback_detection(df: pd.DataFrame, mapping: dict):
    if df.empty or df.shape[1] == 0:
        return mapping
    if "date" not in mapping:
        best_col, max_valid = None, 0
        for c in df.columns:
            valid = df[c].apply(lambda x: _parse_date_flex(x) is not None).sum()
            if valid > max_valid:
                best_col, max_valid = c, valid
        if best_col is not None and max_valid >= int(len(df) * 0.3):
            mapping["date"] = str(best_col)
    if "desc" not in mapping:
        if len(df.columns) > 0:
            textiness = {c: df[c].astype(str).str.len().mean() for c in df.columns}
            mapping["desc"] = str(max(textiness, key=textiness.get)) if textiness else str(df.columns[0])
        else:
            mapping["desc"] = "description"
    if "debit" not in mapping and "credit" not in mapping:
        numeric_cols = []
        for c in df.columns:
            try:
                pd.to_numeric(df[c], errors="raise")
                numeric_cols.append(c)
            except Exception:
                continue
        if len(numeric_cols) > 0:
            mapping["amount"] = str(numeric_cols[0])
    return mapping

# --------------------------------
# Core normalization
# --------------------------------
def _normalize_dataframe(df: pd.DataFrame):
    df.columns = [str(c).strip() for c in df.columns]
    mapping = _detect_columns(df)
    mapping = _fallback_detection(df, mapping)

    if not mapping:
        print("[Parser] Warning: No mapping detected, using defaults.")
        if len(df.columns) >= 2:
            mapping = {"date": df.columns[0], "desc": df.columns[1]}
        elif len(df.columns) == 1:
            mapping = {"date": df.columns[0], "desc": df.columns[0]}
        else:
            mapping = {"date": "date", "desc": "description"}
            df["date"], df["description"] = pd.NaT, ""

    print(f"[Parser] Final mapping: {mapping}")

    if "date" in mapping and mapping["date"] in df.columns:
        df["date"] = df[mapping["date"]].apply(_parse_date_flex)
    else:
        df["date"] = pd.NaT

    if "desc" in mapping and mapping["desc"] in df.columns:
        df["description"] = df[mapping["desc"]].astype(str)
    else:
        df["description"] = ""

    if "debit" in mapping and "credit" in mapping:
        df["debit"] = _to_numeric_series(df[mapping["debit"]]).fillna(0.0)
        df["credit"] = _to_numeric_series(df[mapping["credit"]]).fillna(0.0)
    elif "amount" in mapping and "type" in mapping:
        amt = _to_numeric_series(df[mapping["amount"]]).fillna(0.0)
        t = df[mapping["type"]].astype(str).str.lower()
        df["debit"] = amt.where(t.str.contains("debit|dr"), 0.0).abs()
        df["credit"] = amt.where(t.str.contains("credit|cr"), 0.0)
    elif "amount" in mapping:
        amt = _to_numeric_series(df[mapping["amount"]]).fillna(0.0)
        df["debit"] = amt.clip(upper=0).abs()
        df["credit"] = amt.clip(lower=0)
    else:
        df["debit"] = 0.0
        df["credit"] = 0.0

    if "balance" in mapping and mapping["balance"] in df.columns:
        df["balance"] = _to_numeric_series(df[mapping["balance"]]).astype(float)

    df = df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
    return df

# --------------------------------
# PDF parsing (Camelot → fallback pdfplumber)
# --------------------------------
def _parse_pdf(pdf_path):
    try:
        tables = camelot.read_pdf(pdf_path, pages="all", strip_text="\n")
        if tables and len(tables) > 0:
            dfs = [t.df for t in tables]
            merged_df = pd.concat(dfs, ignore_index=True)
            headers = [h.strip() for h in merged_df.iloc[0].tolist()]
            headers = _split_headers(headers)
            merged_df = merged_df[1:]
            merged_df = _safe_dataframe(merged_df.values.tolist(), headers)
            print(f"[Parser] Extracted {len(merged_df)} rows via Camelot")
            return merged_df.reset_index(drop=True)
    except Exception as e:
        print(f"[Parser] Camelot failed: {e}")

    transactions = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            rows = page.extract_table()
            if rows and len(rows) > 1 and any(rows[0]):
                headers = [h.strip() if h else "" for h in rows[0]]
                headers = _split_headers(headers)
                temp_df = _safe_dataframe(rows[1:], headers)
                if not temp_df.empty:
                    transactions.append(temp_df)
    if transactions:
        return pd.concat(transactions, ignore_index=True)
    return pd.DataFrame()

# --------------------------------
# Universal Parser
# --------------------------------
def parse_bank_statement(path_or_df):
    if isinstance(path_or_df, pd.DataFrame):
        df = _normalize_dataframe(path_or_df)
    else:
        ext = os.path.splitext(str(path_or_df))[-1].lower()
        if ext == ".pdf":
            df = _parse_pdf(path_or_df)
            df = _normalize_dataframe(df)
        elif ext == ".csv":
            df = pd.read_csv(path_or_df, encoding="utf-8", engine="python")
            df = _normalize_dataframe(df)
        elif ext in [".xls", ".xlsx"]:
            df = pd.read_excel(path_or_df)
            df = _normalize_dataframe(df)
        else:
            raise ValueError("Unsupported file type")

    if df.empty:
        avg_inc = avg_exp = avg_sav = 0.0
        months = 0
        monthly_summary = []
    else:
        df["year_month"] = pd.to_datetime(df["date"], errors="coerce").dt.to_period("M")
        agg = df.groupby("year_month").agg(
            income=("credit", "sum"),
            expenses=("debit", "sum"),
        )
        agg["savings"] = agg["income"] - agg["expenses"]
        monthly_summary = agg.reset_index()
        monthly_summary["month"] = monthly_summary["year_month"].astype(str)
        monthly_summary = monthly_summary[["month", "income", "expenses", "savings"]].to_dict(orient="records")
        avg_inc = float(agg["income"].mean()) if not agg.empty else 0.0
        avg_exp = float(agg["expenses"].mean()) if not agg.empty else 0.0
        avg_sav = float(agg["savings"].mean()) if not agg.empty else 0.0
        months = int(agg.shape[0])

    cols = ["date", "description", "debit", "credit"]
    if "balance" in df.columns:
        cols.append("balance")

    return {
        "transactions": df[cols].reset_index(drop=True),
        "avg_monthly_income": avg_inc,
        "avg_monthly_expenses": avg_exp,
        "avg_monthly_savings": avg_sav,
        "months_seen": months,
        "monthly_summary": monthly_summary,
    }