# app/settings.py
from __future__ import annotations
import os
from pydantic import BaseModel
from dotenv import load_dotenv  # <-- make sure python-dotenv is installed

# auto-load .env from project root
load_dotenv()

class Settings(BaseModel):
    # CORS
    CORS_ALLOW_ORIGINS: list[str] = ["*"]  # tighten in prod

    # --- Email (SMTP) ---
    EMAIL_SENDER: str | None = os.getenv("EMAIL_SENDER")
    EMAIL_PASSWORD: str | None = os.getenv("EMAIL_PASSWORD")
    SMTP_SERVER: str = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "465"))

    # (optional) SendGrid API — if you switch to API-based email
    SENDGRID_API_KEY: str | None = os.getenv("SENDGRID_API_KEY")

    # Phone default region (kept in case you add SMS later)
    DEFAULT_COUNTRY_CODE: str = os.getenv("DEFAULT_COUNTRY_CODE", "+91")

    # Scoring knobs
    FIN_TARGET_SR: float = float(os.getenv("FIN_TARGET_SR", 0.30))
    FIN_BASE: float = float(os.getenv("FIN_BASE", 0.15))
    FIN_MAX: float = float(os.getenv("FIN_MAX", 0.95))
    FIN_K: float = float(os.getenv("FIN_K", 5.0))
    FIN_AFFORD_BLEND: float = float(os.getenv("FIN_AFFORD_BLEND", 0.30))

    # Final weights
    W_FIN: float = float(os.getenv("W_FIN", 0.50))
    W_JOB: float = float(os.getenv("W_JOB", 0.30))
    W_GEO: float = float(os.getenv("W_GEO", 0.20))

settings = Settings()
