# app/db.py
from sqlalchemy import create_engine, JSON, Column, Integer, Float, String, Boolean, Text, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker
import datetime

# ✅ SQLite file (local persistence)
DATABASE_URL = "sqlite:///./smartrisk.db"

# Engine & Session
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class Analysis(Base):
    __tablename__ = "analyses"

    id = Column(Integer, primary_key=True, index=True)
    ts = Column(DateTime, default=datetime.datetime.utcnow)

    # ---- Loan + Applicant Info ----
    job_title = Column(String, nullable=True)
    location = Column(String, nullable=True)
    loan_amount = Column(Float, nullable=False)
    annual_rate = Column(Float, nullable=False)      # ✅ required
    tenure_months = Column(Integer, nullable=False)  # ✅ required
    email = Column(String, nullable=True)

    # ---- Financial aggregates ----
    monthly_income = Column(Float, default=0.0)
    monthly_expenses = Column(Float, default=0.0)
    savings = Column(Float, default=0.0)

    # ---- Scores ----
    financial_score = Column(Float, default=0.0)
    job_score = Column(Float, default=0.0)
    geo_score = Column(Float, default=0.0)
    final_score = Column(Float, default=0.0)

    # ---- Decision ----
    emi = Column(Float, default=0.0)
    verdict = Column(String, default="pending")
    human_review_required = Column(Boolean, default=False)
    explanation = Column(Text, nullable=True)

    # ---- JSON blobs (lists/dicts) ----
    transactions = Column(JSON, nullable=True)      # ✅ stores parsed transactions
    monthly_summary = Column(JSON, nullable=True)   # ✅ stores per-month summary


# ✅ Ensure DB schema is created at startup
Base.metadata.create_all(bind=engine)
