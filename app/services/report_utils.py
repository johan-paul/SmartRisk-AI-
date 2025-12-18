from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
import matplotlib.pyplot as plt
from io import BytesIO
import matplotlib.pyplot as plt
from io import BytesIO
import base64
import pandas as pd
from app.db import SessionLocal, Analysis


def generate_pdf_report(result: dict) -> bytes:
    """Generate SmartRisk AI PDF and return as bytes (for Streamlit download_button)."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    elements = []
    styles = getSampleStyleSheet()

    # Title
    elements.append(Paragraph("SmartRisk AI - Credit Risk Report", styles['Title']))
    elements.append(Spacer(1, 12))

    # Scores
    scores_table = [
        ["Final Score", f"{result['final_score']:.2f}"],
        ["Financial Score", f"{result['financial_score']:.2f}"],
        ["Job Score", f"{result['job_score']:.2f}"],
        ["Geo Score", f"{result['geo_score']:.2f}"],
        ["EMI", f"₹{result['emi']:.2f}"],
        ["Monthly Income", f"₹{result['monthly_income']:.2f}"],
        ["Savings", f"₹{result['savings']:.2f}"],
    ]
    table = Table(scores_table, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.lightblue),
        ("GRID", (0,0), (-1,-1), 0.5, colors.grey),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold")
    ]))
    elements.append(table)
    elements.append(Spacer(1, 12))

    # Explanation
    elements.append(Paragraph("Explanation", styles['Heading2']))
    elements.append(Paragraph(result.get("explanation", "No explanation available"), styles['Normal']))
    elements.append(Spacer(1, 12))

    # Monthly summary graph
    if result.get("monthly_summary"):
        import pandas as pd
        df = pd.DataFrame(result["monthly_summary"])

        fig, ax = plt.subplots(figsize=(5, 3))
        bars_income = ax.bar(df["month"], df["income"], label="Income", color="steelblue")
        bars_expenses = ax.bar(df["month"], df["expenses"], label="Expenses", color="indianred")
        bars_savings = ax.bar(df["month"], df["savings"], label="Savings", color="seagreen")

        # --- Add labels ---
        def add_labels(bars, color="black"):
            for bar in bars:
                height = bar.get_height()
                ax.annotate(f"₹{height:,.0f}",
                            xy=(bar.get_x() + bar.get_width() / 2, height),
                            xytext=(0, 3),
                            textcoords="offset points",
                            ha="center", va="bottom",
                            fontsize=7, color=color)

        add_labels(bars_income)
        add_labels(bars_expenses)
        add_labels(bars_savings, color="green")

        plt.title("Monthly Income vs Expenses & Savings")
        plt.xticks(rotation=45)
        ax.set_ylabel("Amount (₹)")
        ax.legend()

        buf = BytesIO()
        plt.savefig(buf, format="png", bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)

        elements.append(Paragraph("Financial Overview", styles['Heading2']))
        elements.append(Image(buf, width=400, height=250))

    doc.build(elements)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes

def generate_city_distribution_chart() -> bytes:
    db = SessionLocal()
    try:
        rows = db.query(Analysis.location).all()
        if not rows:
            return None
        df = pd.DataFrame(rows, columns=["city"])
        counts = df["city"].value_counts()

        fig, ax = plt.subplots(figsize=(6,4))
        counts.plot(kind="bar", ax=ax, color="skyblue")
        plt.title("Loan Requests by City")
        plt.ylabel("Number of Requests")
        plt.xticks(rotation=45)

        buf = BytesIO()
        plt.savefig(buf, format="png", bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.read()
    finally:
        db.close()


def generate_job_distribution_chart() -> bytes:
    db = SessionLocal()
    try:
        rows = db.query(Analysis.job_title).all()
        if not rows:
            return None
        df = pd.DataFrame(rows, columns=["job"])
        counts = df["job"].value_counts()

        fig, ax = plt.subplots(figsize=(6,4))
        counts.plot(kind="bar", ax=ax, color="orange")
        plt.title("Loan Requests by Occupation")
        plt.ylabel("Number of Requests")
        plt.xticks(rotation=45)

        buf = BytesIO()
        plt.savefig(buf, format="png", bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.read()
    finally:
        db.close()

