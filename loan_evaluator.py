import math

def emi_from_loan(principal, annual_rate_pct=12.0, months=12):
    """
    Standard EMI formula.
    annual_rate_pct: annual interest in percent (default 12%)
    months: tenure months (default 12)
    """
    if principal <= 0 or months <= 0:
        return 0.0
    r = annual_rate_pct / 100.0 / 12.0
    emi = principal * r * (1 + r) ** months / ((1 + r) ** months - 1)
    return emi


def evaluate_loan(final_score, monthly_income, emi, thresholds=(0.7, 0.5)):
    """
    Decision system based ONLY on final_score:
    - Reject if final_score < 0.5
    - Caution (Human Review) if 0.5 <= final_score <= 0.7
    - Approved if final_score > 0.7

    thresholds: (approve_threshold, caution_threshold)
    Returns: verdict, human_review_flag (bool), reasons [list of explanations]
    """
    approve_t, caution_t = thresholds
    reasons = []

    if final_score > approve_t:
        verdict = "Approved"
        human_review = False
        reasons.append(f"Final score {final_score:.2f} is above {approve_t}.")
    elif final_score >= caution_t:
        verdict = "Caution"
        human_review = True
        reasons.append(f"Final score {final_score:.2f} is between {caution_t} and {approve_t}. Requires manual review.")
    else:
        verdict = "Rejected"
        human_review = False
        reasons.append(f"Final score {final_score:.2f} is below {caution_t}. Too risky.")

    return verdict, human_review, reasons
