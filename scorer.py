import math
from datetime import datetime, timezone
from typing import Optional

from config import ABANDONMENT_MONTHS


def _parse_date(s: str) -> Optional[datetime]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _revenue_bucket(monthly_usd: float) -> str:
    for cap, label in [
        (500,    "< $500"),
        (1_000,  "$500–$1K"),
        (2_500,  "$1K–$2.5K"),
        (5_000,  "$2.5K–$5K"),
        (10_000, "$5K–$10K"),
    ]:
        if monthly_usd < cap:
            return label
    return "> $10K"


def score_app(app: dict, chart_position: Optional[int] = None) -> dict:
    now = datetime.now(timezone.utc)

    ratings_count = app.get("userRatingCount", 0) or 0
    avg_rating    = app.get("averageUserRating", 5.0) or 5.0
    price         = app.get("price", 0.0) or 0.0

    last_update  = _parse_date(app.get("currentVersionReleaseDate", ""))
    release_date = _parse_date(app.get("releaseDate", ""))

    months_since_update = (now - last_update).days / 30  if last_update  else 0
    app_age_months      = max((now - release_date).days / 30, 1) if release_date else 12

    # Demand: log-normalised against 50K ratings as "very high demand" ceiling
    demand_score = (
        min(math.log10(ratings_count + 1) / math.log10(50_000) * 100, 100)
        if ratings_count > 0 else 0.0
    )

    # Frustration: how far below 5 stars (1★ app = 100, 5★ = 0)
    frustration_score = max(0.0, (5.0 - avg_rating) / 4.0 * 100)

    opportunity_score = demand_score * frustration_score / 100

    # Abandoned apps are worth more — developer won't fight back
    abandoned = months_since_update >= ABANDONMENT_MONTHS
    if abandoned:
        opportunity_score *= 1.5

    # Chart-position multiplier (proven current demand)
    if chart_position:
        if chart_position <= 10:
            opportunity_score *= 1.30
        elif chart_position <= 50:
            opportunity_score *= 1.15

    # Revenue estimate (industry assumption: ~1.5% of installs rate the app)
    total_downloads_est   = ratings_count / 0.015
    monthly_downloads_est = total_downloads_est / app_age_months
    monthly_revenue_est   = monthly_downloads_est * price * 0.70  # Apple's 70% cut

    return {
        "opportunity_score":      round(opportunity_score, 1),
        "demand_score":           round(demand_score, 1),
        "frustration_score":      round(frustration_score, 1),
        "abandoned":              abandoned,
        "months_since_update":    round(months_since_update, 1),
        "app_age_months":         round(app_age_months, 1),
        "revenue_estimate_monthly": round(monthly_revenue_est),
        "revenue_bucket":         _revenue_bucket(monthly_revenue_est),
    }
