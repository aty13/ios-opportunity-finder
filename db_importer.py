#!/usr/bin/env python3
"""Import checkpoint.json → SQLite for the web API."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from scorer import score_app

DB_PATH = Path("output/opportunities.db")


def init_db(conn: sqlite3.Connection):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS apps (
            app_id                   TEXT PRIMARY KEY,
            name                     TEXT NOT NULL,
            category                 TEXT,
            price                    REAL DEFAULT 0,
            avg_rating               REAL DEFAULT 0,
            ratings_count            INTEGER DEFAULT 0,
            chart_position           INTEGER,
            developer                TEXT,
            bundle_id                TEXT,
            version                  TEXT,
            release_date             TEXT,
            last_update              TEXT,
            description              TEXT,
            store_url                TEXT,
            icon_url                 TEXT,
            opportunity_score        REAL DEFAULT 0,
            demand_score             REAL DEFAULT 0,
            frustration_score        REAL DEFAULT 0,
            abandoned                INTEGER DEFAULT 0,
            months_since_update      REAL DEFAULT 0,
            app_age_months           REAL DEFAULT 0,
            revenue_estimate_monthly REAL DEFAULT 0,
            revenue_bucket           TEXT,
            top_complaints           TEXT DEFAULT '[]',
            opportunity_summary      TEXT DEFAULT '',
            build_difficulty         TEXT DEFAULT '',
            competition              TEXT DEFAULT '',
            frustration_level        TEXT DEFAULT '',
            last_scraped             TEXT DEFAULT (datetime('now'))
        );
    """)


def rebuild_fts(conn: sqlite3.Connection):
    conn.execute("DROP TABLE IF EXISTS apps_fts")
    conn.execute("""
        CREATE VIRTUAL TABLE apps_fts USING fts5(
            app_id UNINDEXED,
            name,
            description,
            developer,
            tokenize='porter unicode61'
        )
    """)
    conn.execute("""
        INSERT INTO apps_fts (app_id, name, description, developer)
        SELECT app_id, name, COALESCE(description,''), COALESCE(developer,'') FROM apps
    """)


def import_from_checkpoint(checkpoint_path: str = "output/checkpoint.json"):
    DB_PATH.parent.mkdir(exist_ok=True)
    cp_path = Path(checkpoint_path)
    if not cp_path.exists():
        print(f"Checkpoint not found: {checkpoint_path}")
        return

    with open(cp_path) as f:
        cp = json.load(f)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    init_db(conn)

    charts   = cp.get("charts", {})
    details  = cp.get("details", {})
    analyses = cp.get("analyses", {})

    inserted = updated = skipped = 0

    for aid, detail in details.items():
        if detail.get("kind") != "software":
            skipped += 1
            continue

        chart_pos = charts.get(aid)
        scores    = score_app(detail, chart_pos)
        analysis  = analyses.get(aid, {})

        row = {
            "app_id":        str(detail.get("trackId", "")),
            "name":          detail.get("trackName", ""),
            "category":      detail.get("primaryGenreName", ""),
            "price":         detail.get("price", 0.0) or 0.0,
            "avg_rating":    detail.get("averageUserRating", 0.0) or 0.0,
            "ratings_count": detail.get("userRatingCount", 0) or 0,
            "chart_position": chart_pos,
            "developer":     detail.get("sellerName", ""),
            "bundle_id":     detail.get("bundleId", ""),
            "version":       detail.get("version", ""),
            "release_date":  (detail.get("releaseDate") or "")[:10],
            "last_update":   (detail.get("currentVersionReleaseDate") or "")[:10],
            "description":   (detail.get("description") or "")[:600].replace("\n", " "),
            "store_url":     detail.get("trackViewUrl", ""),
            "icon_url":      detail.get("artworkUrl100", ""),
            "opportunity_score":        scores["opportunity_score"],
            "demand_score":             scores["demand_score"],
            "frustration_score":        scores["frustration_score"],
            "abandoned":                1 if scores["abandoned"] else 0,
            "months_since_update":      scores["months_since_update"],
            "app_age_months":           scores["app_age_months"],
            "revenue_estimate_monthly": scores["revenue_estimate_monthly"],
            "revenue_bucket":           scores["revenue_bucket"],
            "top_complaints":           json.dumps(analysis.get("top_complaints", [])),
            "opportunity_summary":      analysis.get("opportunity_summary", ""),
            "build_difficulty":         analysis.get("build_difficulty", ""),
            "competition":              analysis.get("competition", ""),
            "frustration_level":        analysis.get("frustration_level", ""),
        }

        exists = conn.execute("SELECT 1 FROM apps WHERE app_id = ?", (row["app_id"],)).fetchone()
        if exists:
            cols = [k for k in row if k != "app_id"]
            set_clause = ", ".join(f"{c} = :{c}" for c in cols)
            conn.execute(
                f"UPDATE apps SET {set_clause}, last_scraped = datetime('now') WHERE app_id = :app_id",
                row,
            )
            updated += 1
        else:
            placeholders = ", ".join(f":{k}" for k in row)
            conn.execute(
                f"INSERT INTO apps ({', '.join(row.keys())}) VALUES ({placeholders})",
                row,
            )
            inserted += 1

    print(f"Apps: {inserted} inserted, {updated} updated, {skipped} skipped")
    print("Rebuilding full-text search index…")
    rebuild_fts(conn)
    conn.commit()
    conn.close()
    print(f"Done → {DB_PATH}")


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "output/checkpoint.json"
    import_from_checkpoint(path)
