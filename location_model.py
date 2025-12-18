# location_model.py
import pandas as pd
import difflib
from sentence_transformers import SentenceTransformer, util

# Load model (used only if city not found directly)
model = SentenceTransformer('all-MiniLM-L6-v2')

# Load location data
loc_df = pd.read_csv('location_stability.csv')
cities = loc_df['city'].tolist()
costs = loc_df['cost_index'].tolist()
stabilities = loc_df['stability_score'].tolist()
city_embeddings = model.encode(cities, convert_to_tensor=True)


def compute_geo_stability(location: str, income: float = 0.0, savings: float = 0.0):
    """
    Compute geo stability by blending:
    - Base city stability score (from CSV or embeddings)
    - Affordability adjustment: (income + savings) vs cost index

    Args:
        location (str): City name input by user
        income (float): Average monthly income
        savings (float): Average monthly savings (can be negative)

    Returns:
        (geo_score, cost_index)
    """
    if not isinstance(location, str) or not location.strip():
        base_stab = float(loc_df['stability_score'].mean())
        cost_idx = float(loc_df['cost_index'].mean())
    else:
        # Try exact match
        match = loc_df[loc_df['city'].str.lower() == location.strip().lower()]
        if not match.empty:
            base_stab = float(match['stability_score'].iloc[0])
            cost_idx = float(match['cost_index'].iloc[0])
        else:
            # Try fuzzy match
            close = difflib.get_close_matches(location, cities, n=1, cutoff=0.8)
            if close:
                match = loc_df[loc_df['city'] == close[0]]
                base_stab = float(match['stability_score'].iloc[0])
                cost_idx = float(match['cost_index'].iloc[0])
            else:
                # Fall back to embeddings
                query_emb = model.encode([location], convert_to_tensor=True)
                scores = util.cos_sim(query_emb, city_embeddings)[0]
                best_idx = scores.argmax().item()
                base_stab = float(stabilities[best_idx])
                cost_idx = float(costs[best_idx])

    # ✅ Affordability adjustment
    affordability = 0.0
    if cost_idx > 0:
        affordability = min(1.0, (income + max(savings, 0)) / (cost_idx * 1000))

    # Blend: 60% base city stability + 40% affordability
    geo_score = base_stab * (0.6 + 0.4 * affordability)

    return geo_score, cost_idx
