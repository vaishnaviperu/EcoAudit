"""score = 0.30 severity + 0.25 likelihood + 0.30 environmental impact + 0.15 urgency (each 1-5)."""
WEIGHTS = (0.30, 0.25, 0.30, 0.15)

def score_risk(severity, likelihood, impact, urgency):
    factors = (severity, likelihood, impact, urgency)
    if not all(1 <= f <= 5 for f in factors):
        raise ValueError("Risk factors must be from 1 to 5")
    score = round(sum(w * f for w, f in zip(WEIGHTS, factors)), 2)
    return score, "high" if score >= 3.7 else "medium" if score >= 2.4 else "low"
