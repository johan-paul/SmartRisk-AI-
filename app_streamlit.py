# app_streamlit.py
import streamlit as st
import pandas as pd
import requests
import plotly.graph_objects as go
import matplotlib.pyplot as plt
import plotly.express as px
from app.services.report_utils import generate_pdf_report

API_BASE = "http://127.0.0.1:8000"
ANALYZE_URL = f"{API_BASE}/analyze"
LIST_URL = f"{API_BASE}/analyses"
DETAIL_URL = f"{API_BASE}/analyses/{{analysis_id}}"

st.set_page_config(page_title="SmartRisk AI Prototype", layout="wide")
st.title("SmartRisk AI")

# session state
if "last_analysis_id" not in st.session_state:
    st.session_state.last_analysis_id = None
if "res" not in st.session_state:
    st.session_state.res = None

def post_analyze(file, form):
    files = {"file": (file.name, file.getvalue(), file.type)}
    resp = requests.post(ANALYZE_URL, files=files, data=form, timeout=120)
    resp.raise_for_status()
    return resp.json()

def get_json(url):
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    return r.json()

analyze_tab, history_tab = st.tabs(["🔎 Analyze", "📜 History"])

# =========================
# 🔎 ANALYZE TAB
# =========================
with analyze_tab:
    st.sidebar.header("Input")
    uploaded = st.sidebar.file_uploader(
        "Upload bank statement (CSV or PDF)",
        type=["csv", "pdf"]
    )

    st.sidebar.download_button(
        "📂 Download Sample CSV",
        """
date,description,amount,type
2025-07-01,Salary Credit,15000,credit
2025-07-02,Grocery Store,4000,debit
2025-07-03,Electricity Bill,1200,debit
2025-07-04,Mobile Recharge,500,debit
2025-07-05,Freelance Income,5000,credit
""".strip(),
        file_name="sample_statement.csv",
        mime="text/csv"
    )

    job = st.sidebar.text_input("Job Title", "Delivery Rider")
    years_experience = st.sidebar.number_input("Years of experience", min_value=0.0, step=0.5, value=0.0)
    location = st.sidebar.text_input("Location (city)", "Coimbatore")
    loan = st.sidebar.number_input("Loan Amount (₹)", min_value=0, value=10000)
    rate = st.sidebar.number_input("Annual Rate %", value=12.0)
    tenure = st.sidebar.number_input("Tenure (months)", min_value=1, value=12)
    email = st.sidebar.text_input("Applicant Email", value="example@gmail.com")

    # ✅ Only process when button is clicked
    if uploaded and st.sidebar.button("🔎 Run Analysis"):
        status_placeholder = st.empty()
        status_placeholder.info("⏳ Processing ...")

        try:
            data = {
                "job_title": job,
                "location": location,
                "loan_amount": loan,
                "annual_rate": rate,
                "tenure_months": tenure,
                "years_experience": years_experience,
                "email": email,
            }
            res = post_analyze(uploaded, data)
            st.session_state.res = res
        except requests.HTTPError as e:
            status_placeholder.empty()
            st.error("Backend returned an error")
            st.code(e.response.text)
            st.stop()
        except Exception as e:
            status_placeholder.empty()
            st.error("Processing failed (backend unreachable).")
            st.exception(e)
            st.stop()

        status_placeholder.empty()

        aid = res.get("analysis_id")
        if aid:
            st.session_state.last_analysis_id = aid

    # ✅ Display last result if available
    if st.session_state.res:
        res = st.session_state.res
        # Build monthly_df if available
        monthly_df = pd.DataFrame(res.get("monthly_summary", []))

        # Ensure numeric
        for col in ["income", "expenses", "savings"]:
            if col in monthly_df.columns:
                monthly_df[col] = pd.to_numeric(monthly_df[col], errors="coerce").fillna(0.0)

        # Format month (optional)
        if "month" in monthly_df.columns:
            monthly_df["month"] = monthly_df["month"].astype(str)

        if st.session_state.last_analysis_id:
            st.markdown("### 📌 Analysis ID")
            st.text_input("Copy this ID", value=str(st.session_state.last_analysis_id), disabled=True)
            st.caption("Use this ID in the History tab or the backend /analyses/{id} endpoint.")

        # Verdict
        verdict = (res.get('verdict') or "").lower()
        if verdict == "approved":
            st.success("🎉 Congratulations! Your loan has been approved.")
        elif verdict == "rejected":
            st.error("❌ Sorry, your loan application has been rejected.")
        else:
            st.warning("⚠ Decision requires further review by a loan officer.")

        # Summary
        st.subheader("Result Summary")
        c1, c2, c3, c4 = st.columns(4)

        final_score_val = res.get('final_score', 0.0)
        c1.metric("Final Score (0–1)", f"{final_score_val:.3f}")

        c2.metric("EMI", f"₹{res.get('emi', 0.0):.2f}")
        c3.metric("Monthly Average Income", f"₹{res.get('monthly_income', 0.0):.2f}")

        savings_amt = res.get('savings', 0.0)
        savings_rate = res.get('savings_rate', 0.0)
        c4.metric("Monthly Average Balance", f"₹{savings_amt:,.0f}", f"{savings_rate:.2%}")

        st.write("---")

        # --- Subscores Radar Chart (with Savings Rate) ---
        st.subheader("📊 Subscore Radar Chart")

        scores = {
            "Financial Discipline": res.get("financial_score", 0),
            "Job Stability": res.get("job_score", 0),
            "Geo Stability": res.get("geo_score", 0),
            "Savings Rate": res.get("savings_rate", 0)
        }

        # Build labels with values inside
        labels = [f"{k} ({v:.2f})" for k, v in scores.items()]
        values = list(scores.values())

        fig_radar = go.Figure()
        fig_radar.add_trace(go.Scatterpolar(
            r=values + [values[0]],  # close loop
            theta=labels + [labels[0]],  # close loop
            fill='toself',
            name="Scores",
            line=dict(color="royalblue"),
            fillcolor="lightblue"
        ))

        fig_radar.update_layout(
            polar=dict(
                radialaxis=dict(visible=True, range=[0, 1])
            ),
            showlegend=False
        )

        st.plotly_chart(fig_radar, use_container_width=True)

        # Sub scores with categories
        st.subheader("Sub Scores")


        def score_label(score, categories):
            if score < 0.4:
                return f"{score:.3f} 🔴 {categories[0]}"
            elif score < 0.7:
                return f"{score:.3f} 🟡 {categories[1]}"
            else:
                return f"{score:.3f} 🟢 {categories[2]}"


        cc1, cc2, cc3 = st.columns(3)
        cc1.write("**Financial Discipline (0–1):**")
        cc1.write(score_label(res.get('financial_score', 0.0), ["Poor", "Fair", "Good"]))

        cc2.write("**Job Stability (0–1):**")
        cc2.write(score_label(res.get('job_score', 0.0), ["Unstable", "Moderate", "Stable"]) +
                  f" (Years exp: {res.get('years_experience', years_experience)})")

        cc3.write("**Geo Stability (0–1):**")
        cc3.write(score_label(res.get('geo_score', 0.0), ["Low", "Medium", "High"]))

        with st.expander("📖 Explanation"):
            st.info(res.get('explanation', ''))

        # --- Savings Rate Donut ---
        savings_rate = res.get("savings_rate", 0.0)

        fig_donut = go.Figure(go.Pie(
            values=[savings_rate, 1 - savings_rate],
            labels=["Savings", "Spent"],
            hole=0.6,
            marker=dict(colors=["#A3E4D7", "#F5B7B1"]),  # light teal & light pink
            textinfo="label+percent",
            insidetextfont=dict(color="black"),
            outsidetextfont=dict(color="black")
        ))

        fig_donut.update_layout(title="Savings Rate (as % of Income)")
        st.plotly_chart(fig_donut, use_container_width=True)


        # =========================
        # 📈 Income vs Expenses (from transactions directly)
        # =========================
        st.subheader("📊 Monthly Income vs Expenses & Savings")

        ms_data = res.get("monthly_summary", [])

        if isinstance(ms_data, list) and len(ms_data) > 0:
            ms = pd.DataFrame(ms_data)

            st.dataframe(ms, use_container_width=True, height=200)

            # --- Prepare Data ---
            months = ms["month"].astype(str)
            income = ms["income"].astype(float)
            expenses = ms["expenses"].astype(float)
            savings = ms["savings"].astype(float)

            x = range(len(months))
            width = 0.25

            # --- Dark Mode Colors ---
            bg_color = "#0e1117"  # Streamlit dark background
            grid_color = "#30333a"  # subtle dark grid
            income_color = "#1f77b4"  # blue
            expense_color = "#d62728"  # red
            savings_color = "#2ca02c"  # green

            # --- Plot ---
            fig, ax = plt.subplots(figsize=(10, 5), facecolor=bg_color)
            ax.set_facecolor(bg_color)

            bars_income = ax.bar([i - width for i in x], income, width, label="Income", color=income_color, alpha=0.9)
            bars_expenses = ax.bar(x, expenses, width, label="Expenses", color=expense_color, alpha=0.9)
            bars_savings = ax.bar([i + width for i in x], savings, width, label="Savings", color=savings_color,
                                  alpha=0.9)

            # --- Labels & Style ---
            ax.set_xlabel("Month", fontsize=12, weight="bold", color="white")
            ax.set_ylabel("Amount (₹)", fontsize=12, weight="bold", color="white")
            ax.set_title("Monthly Income vs Expenses & Savings", fontsize=14, weight="bold", pad=15, color="white")

            ax.set_xticks(x)
            ax.set_xticklabels(months, rotation=30, ha="right", fontsize=10, color="white")

            ax.tick_params(axis="y", colors="white")

            ax.legend(frameon=False, fontsize=11, labelcolor="white")

            # Grid style
            ax.grid(axis="y", linestyle="--", alpha=0.6, color=grid_color)
            ax.set_axisbelow(True)


            # --- Add Labels on Top ---
            def add_labels(bars, color="white"):
                for bar in bars:
                    height = bar.get_height()
                    ax.annotate(f"₹{height:,.0f}",
                                xy=(bar.get_x() + bar.get_width() / 2, height),
                                xytext=(0, 3),  # 3 points vertical offset
                                textcoords="offset points",
                                ha="center", va="bottom",
                                fontsize=9, color=color, weight="bold")


            add_labels(bars_income, "white")
            add_labels(bars_expenses, "white")
            add_labels(bars_savings, "white" if all(savings >= 0) else "red")

            # Tight layout
            plt.tight_layout()

            st.pyplot(fig)

        else:
            st.warning("⚠ Monthly summary not found in results.")

        # =========================
        # 📊 Savings Rate
        # =========================
        st.subheader("📉 Savings Rate Over Time")

        if isinstance(ms_data, list) and len(ms_data) > 0:
            ms = pd.DataFrame(ms_data)
            ms["savings_rate"] = (ms["savings"] / ms["income"]).fillna(0) * 100

            fig, ax = plt.subplots(figsize=(10, 4), facecolor="#0e1117")
            ax.set_facecolor("#0e1117")

            # --- Plot Line ---
            ax.plot(ms["month"], ms["savings_rate"], marker="o", color="#2ca02c", linewidth=2)

            # --- Labels on Points ---
            for i, row in ms.iterrows():
                ax.annotate(f"{row['savings_rate']:.1f}%",
                            xy=(row["month"], row["savings_rate"]),
                            xytext=(0, 8),  # offset above point
                            textcoords="offset points",
                            ha="center",
                            fontsize=9,
                            color="white",
                            weight="bold")

            # --- Style ---
            ax.set_title("Savings Rate Trend", fontsize=14, weight="bold", color="white")
            ax.set_ylabel("Savings Rate (%)", fontsize=12, weight="bold", color="white")
            ax.set_xlabel("Month", fontsize=12, weight="bold", color="white")

            ax.tick_params(axis="x", colors="white", rotation=30)
            ax.tick_params(axis="y", colors="white")
            ax.grid(alpha=0.3, color="#30333a")

            st.pyplot(fig)

        if 'email_status' in res:
            st.subheader("Notification")
            status = res['email_status']
            if status and status.get("status") == "sent":
                st.success(f"📩 Decision email sent to {email}")
            elif status:
                st.warning(f"Email not sent: {status}")

        st.subheader("Download")
        pdf_bytes = generate_pdf_report(res)
        st.download_button(
            "📄 Download Result PDF",
            data=pdf_bytes,
            file_name="smartrisk_result.pdf",
            mime="application/pdf"
        )

# =========================
# 📜 HISTORY TAB
# =========================
with history_tab:
    st.subheader("Recent Analyses")
    try:
        items = get_json(f"{LIST_URL}?limit=50")
    except Exception:
        items = []

    if isinstance(items, dict):
        items_list = items.get("items", [])
    elif isinstance(items, list):
        items_list = items
    else:
        items_list = []

    if not items_list:
        st.info("No analyses found yet. Run one in the Analyze tab.")
    else:
        list_df = pd.DataFrame(items_list)
        cols = [c for c in ["id", "ts", "verdict", "final_score", "monthly_income", "emi"] if c in list_df.columns]
        if cols:
            list_df = list_df[cols]
        st.dataframe(list_df, use_container_width=True, height=360)

        st.markdown("### View One Analysis")
        ids = list_df["id"].tolist()
        default_idx = 0
        if st.session_state.last_analysis_id in ids:
            default_idx = ids.index(st.session_state.last_analysis_id)

        selected_id = st.selectbox("Select Analysis ID", ids, index=default_idx if ids else 0)
        if selected_id:
            try:
                detail = get_json(DETAIL_URL.format(analysis_id=selected_id))
                st.success(f"📌 Showing saved analysis for ID: {selected_id}")

                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Final Score", f"{detail.get('final_score',0.0):.3f}")
                c2.metric("Verdict", detail.get("verdict", ""))
                c3.metric("EMI", f"₹{detail.get('emi',0.0):.2f}")
                c4.metric("Monthly Income", f"₹{detail.get('monthly_income',0.0):.2f}")

                with st.expander("📖 Explanation", expanded=False):
                    st.write(detail.get("explanation", ""))

                with st.expander("🧾 Raw JSON", expanded=False):
                    st.json(detail)

            except Exception as e:
                st.error("Could not load analysis detail.")
                st.exception(e)
