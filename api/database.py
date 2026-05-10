import json
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "output" / "opportunities.db"

VALID_SORT = {
    "opportunity_score", "ratings_count", "revenue_estimate_monthly",
    "avg_rating", "price", "months_since_update", "app_age_months",
}


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _deserialize(row: dict) -> dict:
    try:
        row["top_complaints"] = json.loads(row.get("top_complaints") or "[]")
    except (json.JSONDecodeError, TypeError):
        row["top_complaints"] = []
    row["abandoned"] = bool(row.get("abandoned"))
    return row


def query_opportunities(
    search: str | None = None,
    categories: list[str] | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    min_ratings: int | None = None,
    max_rating: float | None = None,
    min_rating: float | None = None,
    abandoned: bool | None = None,
    min_revenue: float | None = None,
    released_after: str | None = None,
    released_before: str | None = None,
    updated_after: str | None = None,
    updated_before: str | None = None,
    sort_by: str = "opportunity_score",
    sort_dir: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[dict]]:
    if sort_by not in VALID_SORT:
        sort_by = "opportunity_score"
    order = "DESC" if sort_dir.lower() != "asc" else "ASC"

    where, params = [], []

    if categories:
        placeholders = ",".join("?" * len(categories))
        where.append(f"a.category IN ({placeholders})")
        params.extend(categories)
    if min_price is not None:
        where.append("a.price >= ?")
        params.append(min_price)
    if max_price is not None:
        where.append("a.price <= ?")
        params.append(max_price)
    if min_ratings is not None:
        where.append("a.ratings_count >= ?")
        params.append(min_ratings)
    if min_rating is not None:
        where.append("a.avg_rating >= ?")
        params.append(min_rating)
    if max_rating is not None:
        where.append("a.avg_rating <= ?")
        params.append(max_rating)
    if abandoned is not None:
        where.append("a.abandoned = ?")
        params.append(1 if abandoned else 0)
    if min_revenue is not None:
        where.append("a.revenue_estimate_monthly >= ?")
        params.append(min_revenue)
    if released_after:
        where.append("a.release_date >= ?")
        params.append(released_after)
    if released_before:
        where.append("a.release_date <= ?")
        params.append(released_before)
    if updated_after:
        where.append("a.last_update >= ?")
        params.append(updated_after)
    if updated_before:
        where.append("a.last_update <= ?")
        params.append(updated_before)

    conn = get_conn()

    if search:
        fts_join = "JOIN apps_fts f ON a.app_id = f.app_id"
        where.append("f.apps_fts MATCH ?")
        params.append(search + "*")
        join_clause = fts_join
    else:
        join_clause = ""

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    base = f"FROM apps a {join_clause} {where_sql}"

    total = conn.execute(f"SELECT COUNT(*) {base}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT a.* {base} ORDER BY a.{sort_by} {order} LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    conn.close()

    return total, [_deserialize(dict(r)) for r in rows]


def get_app(app_id: str) -> dict | None:
    conn = get_conn()
    row = conn.execute("SELECT * FROM apps WHERE app_id = ?", (app_id,)).fetchone()
    conn.close()
    return _deserialize(dict(row)) if row else None


def get_categories() -> list[dict]:
    conn = get_conn()
    rows = conn.execute("""
        SELECT
            category,
            COUNT(*) as total,
            SUM(CASE WHEN price > 0 THEN 1 ELSE 0 END) as paid_count,
            ROUND(AVG(avg_rating), 2) as avg_rating,
            ROUND(AVG(opportunity_score), 1) as avg_score,
            SUM(abandoned) as abandoned_count
        FROM apps
        WHERE category IS NOT NULL AND category != ''
        GROUP BY category
        ORDER BY total DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_stats() -> dict:
    conn = get_conn()
    row = conn.execute("""
        SELECT
            COUNT(*) as total_apps,
            SUM(CASE WHEN price > 0 THEN 1 ELSE 0 END) as paid_apps,
            SUM(abandoned) as abandoned_apps,
            ROUND(AVG(avg_rating), 2) as avg_rating,
            ROUND(AVG(opportunity_score), 1) as avg_score,
            COUNT(DISTINCT category) as categories
        FROM apps
    """).fetchone()
    conn.close()
    return dict(row) if row else {}
