# job_model.py
from __future__ import annotations

import pandas as pd
from functools import lru_cache
from typing import Tuple, Any, Optional, Dict

from sentence_transformers import SentenceTransformer, util
import numpy as np


@lru_cache(maxsize=1)
def _get_model(model_name: str = "all-MiniLM-L6-v2") -> SentenceTransformer:
    return SentenceTransformer(model_name)

@lru_cache(maxsize=1)
def _load_job_data(csv_path: str = "job_stability.csv") -> Tuple[pd.DataFrame, Any]:
    """
    CSV must have columns: ['job_title', 'stability_score'] in [0,1].
    """
    df = pd.read_csv(csv_path)
    if not {"job_title", "stability_score"}.issubset(df.columns):
        raise ValueError("job_stability.csv must have columns: 'job_title', 'stability_score'")
    df["job_title_clean"] = df["job_title"].astype(str).str.strip().str.lower()
    model = _get_model()
    job_embeddings = model.encode(df["job_title_clean"].tolist(), convert_to_tensor=True)
    return df, job_embeddings


# ----------------------- Experience model ---------------------- #

def _infer_category(title: str) -> str:
    t = (title or "").lower()
    if any(k in t for k in ["software", "engineer", "developer", "sde", "data scientist", "ml engineer", "qa"]):
        return "tech"
    if any(k in t for k in ["delivery", "courier", "driver", "rider", "gig", "partner"]):
        return "delivery_gig"
    if any(k in t for k in ["cashier", "sales", "retail", "associate", "waiter", "barista", "customer service"]):
        return "retail_service"
    if any(k in t for k in ["teacher", "nurse", "accountant", "clerical", "govt", "government", "bank"]):
        return "stable_professional"
    return "generic"

# category → (y_mid, k, f_min, f_max)
# y_mid = years where curve hits midpoint; k = steepness; factor in [f_min, f_max]
_CATEGORY_PARAMS: Dict[str, Tuple[float, float, float, float]] = {
    "tech":              (3.0, 0.9, 0.60, 1.20),
    "delivery_gig":      (2.0, 1.2, 0.50, 1.30),
    "retail_service":    (2.5, 0.9, 0.55, 1.20),
    "stable_professional": (4.0, 0.8, 0.65, 1.15),
    "generic":           (3.0, 1.0, 0.60, 1.20),
}

def _experience_factor(years: Optional[float], category: str) -> float:
    """
    Logistic multiplier based on years of experience and job category.
    Returns factor in [f_min, f_max]. If years is None, return 1.0 (no change).
    """
    if years is None:
        return 1.0
    try:
        yrs = max(0.0, float(years))
    except Exception:
        return 1.0

    y_mid, k, f_min, f_max = _CATEGORY_PARAMS.get(category, _CATEGORY_PARAMS["generic"])
    # logistic in (0,1)
    sig = 1.0 / (1.0 + np.exp(-k * (yrs - y_mid)))
    return float(f_min + (f_max - f_min) * sig)


# ---------------------------- API ----------------------------- #

def compute_job_stability(
    job_title: Optional[str],
    years_experience: Optional[float] = None,
    *,
    csv_path: str = "job_stability.csv",
    similarity_threshold: float = 0.40,
    cap: float = 1.00,
    return_details: bool = False
):
    """
    Returns:
      - if return_details=False: float stability score ∈ [0, cap]
      - if return_details=True: (score, details dict)

    Steps:
      1) Get baseline stability from semantic match to job_stability.csv.
      2) Multiply by an experience factor (category-specific logistic).
      3) Threshold: if semantic match too weak, fallback to mean baseline then apply experience factor.
    """
    df, job_embeddings = _load_job_data(csv_path)
    model = _get_model()

    mean_base = float(df["stability_score"].mean())

    # semantic baseline
    matched_title = None
    best_sim = None
    if isinstance(job_title, str) and job_title.strip():
        query_clean = job_title.strip().lower()
        query_emb = model.encode([query_clean], convert_to_tensor=True)
        sims = util.cos_sim(query_emb, job_embeddings)[0]
        best_idx = int(sims.argmax().item())
        best_sim = float(sims[best_idx].item())
        if best_sim >= similarity_threshold:
            matched_title = df.loc[best_idx, "job_title"]
            base_score = float(df.loc[best_idx, "stability_score"])
        else:
            base_score = mean_base
    else:
        base_score = mean_base

    # experience multiplier
    category = _infer_category(job_title or "")
    mult = _experience_factor(years_experience, category)

    # final
    final_score = float(min(cap, max(0.0, base_score * mult)))

    if not return_details:
        return final_score

    return final_score, {
        "input_title": job_title,
        "matched_title": matched_title,
        "best_similarity": None if best_sim is None else round(best_sim, 3),
        "similarity_threshold": similarity_threshold,
        "baseline_score": round(base_score, 3),
        "category": category,
        "years_experience": None if years_experience is None else float(years_experience),
        "experience_multiplier": round(mult, 3),
        "cap": cap,
    }

