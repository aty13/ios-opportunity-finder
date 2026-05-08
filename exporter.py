import csv
from pathlib import Path

COLUMNS = [
    "app_name", "category", "app_id", "price", "avg_rating", "ratings_count",
    "chart_position", "revenue_bucket", "revenue_estimate_monthly",
    "opportunity_score", "demand_score", "frustration_score",
    "abandoned", "months_since_update", "app_age_months",
    "developer", "last_update", "release_date", "store_url",
    "description",
    "build_difficulty", "competition", "frustration_level",
    "top_complaints", "opportunity_summary",
]


def export_csv(rows: list[dict], path: str) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            flat = {**row}
            if isinstance(flat.get("top_complaints"), list):
                flat["top_complaints"] = " | ".join(flat["top_complaints"])
            writer.writerow(flat)
    print(f"Saved {len(rows)} rows → {out}")
