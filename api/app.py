from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.database import (
    get_app, get_categories, get_stats, query_opportunities,
)

app = FastAPI(title="iOS Opportunity Finder API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


# ── Free endpoints ────────────────────────────────────────────────────────────

@app.get("/api/stats")
def stats():
    return get_stats()


@app.get("/api/categories")
def categories():
    return get_categories()


@app.get("/api/opportunities", summary="Query app opportunities")
def opportunities(
    search: Optional[str] = None,
    category: Optional[list[str]] = Query(None),
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    min_ratings: Optional[int] = None,
    min_rating: Optional[float] = None,
    max_rating: Optional[float] = None,
    abandoned: Optional[bool] = None,
    min_revenue: Optional[float] = None,
    released_after: Optional[str] = None,
    released_before: Optional[str] = None,
    updated_after: Optional[str] = None,
    updated_before: Optional[str] = None,
    sort_by: str = "opportunity_score",
    sort_dir: str = "desc",
    limit: int = Query(default=50, le=200),
    offset: int = 0,
):
    total, results = query_opportunities(
        search=search, categories=category,
        min_price=min_price, max_price=max_price,
        min_ratings=min_ratings, min_rating=min_rating, max_rating=max_rating,
        abandoned=abandoned, min_revenue=min_revenue,
        released_after=released_after, released_before=released_before,
        updated_after=updated_after, updated_before=updated_before,
        sort_by=sort_by, sort_dir=sort_dir, limit=limit, offset=offset,
    )
    return {"total": total, "offset": offset, "limit": limit, "results": results}


@app.get("/api/apps/{app_id}", summary="Get full app detail")
def app_detail(app_id: str):
    from fastapi import HTTPException
    row = get_app(app_id)
    if not row:
        raise HTTPException(404, "App not found")
    return row


# ── Serve web UI (must be last) ───────────────────────────────────────────────
static_dir = Path(__file__).parent.parent / "static"
app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
