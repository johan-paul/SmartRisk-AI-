import matplotlib.pyplot as plt
import pandas as pd
from io import BytesIO
import base64


def get_explanation(sub_scores, final_score):
    explanations = []
    if sub_scores.get("financial", 0) > 0.7:
        explanations.append("✅ Strong financial discipline with good savings habits.")
    elif sub_scores.get("financial", 0) > 0.5:
        explanations.append("⚖️ Average financial discipline, room for improvement in savings.")
    else:
        explanations.append("⚠️ Weak savings behavior, higher spending risk.")

    if sub_scores.get("job", 0) > 0.7:
        explanations.append("✅ Stable job profile contributes positively.")
    else:
        explanations.append("⚠️ Limited job stability, may affect creditworthiness.")

    if sub_scores.get("geo", 0) > 0.7:
        explanations.append("✅ Location shows strong economic stability.")
    else:
        explanations.append("⚠️ Location-based risk may affect financial outlook.")

    return "<br>".join(explanations)


def generate_graph_bytes(df):
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])
    df["year_month"] = df["date"].dt.to_period("M")

    monthly = df.groupby("year_month").agg(
        income=("credit", "sum"),
        expenses=("debit", "sum")
    )
    monthly["savings"] = monthly["income"] - monthly["expenses"]
    monthly = monthly.reset_index()
    monthly["month"] = monthly["year_month"].astype(str)

    fig, ax = plt.subplots(figsize=(6, 4))
    bars_income = ax.bar(monthly["month"], monthly["income"], label="Income")
    bars_expenses = ax.bar(monthly["month"], monthly["expenses"], label="Expenses")
    bars_savings = ax.bar(monthly["month"], monthly["savings"], label="Savings")

    # --- Add labels ---
    def add_labels(bars, color="black"):
        for bar in bars:
            height = bar.get_height()
            ax.annotate(f"₹{height:,.0f}",
                        xy=(bar.get_x() + bar.get_width() / 2, height),
                        xytext=(0, 3),
                        textcoords="offset points",
                        ha="center", va="bottom",
                        fontsize=8, color=color)

    add_labels(bars_income)
    add_labels(bars_expenses)
    add_labels(bars_savings, color="green")

    ax.set_title("Monthly Overview")
    ax.set_ylabel("Amount (₹)")
    ax.legend()

    buf = BytesIO()
    plt.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def build_email(sub_scores, final_score, df):
    explanation = get_explanation(sub_scores, final_score)
    graph_bytes = generate_graph_bytes(df)

    html = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333;">
        <h2 style="color:#2E86C1;">SmartRisk AI - Loan Decision</h2>

        <p><b>Final Score:</b> {final_score:.2f}</p>

        <h3>Sub-Scores</h3>
        <ul>
          {''.join([f"<li><b>{k.capitalize()}:</b> {v:.2f}</li>" for k,v in sub_scores.items()])}
        </ul>

        <h3>Explanation</h3>
        <p>{explanation}</p>

        <h3>Financial Overview</h3>
        <img src="cid:graph1" alt="Income/Expense/Savings Graph" style="max-width:600px;"/>
      </body>
    </html>
    """
    return html, {"graph1": graph_bytes}
