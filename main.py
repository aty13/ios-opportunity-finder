#!/usr/bin/env python3
"""
iOS App Opportunity Finder
Finds paid apps with high demand, poor ratings, and abandonment signals.
"""
import argparse
import json
import os
import textwrap
from datetime import datetime, timezone
from pathlib import Path

from tqdm import tqdm

from config import (
    CATEGORIES, CHART_LIMIT, MIN_RATINGS, MIN_PRICE,
    MAX_AVG_RATING, TOP_N_ANALYZE, REVIEW_PAGES,
)
from itunes_client import ItunesClient
from scorer import score_app, _parse_date
from analyzer import AppAnalyzer
from exporter import export_csv


def _build_row(detail: dict, scores: dict, chart_pos, analysis: dict | None) -> dict:
    row = {
        "app_id":        str(detail.get("trackId", "")),
        "app_name":      detail.get("trackName", ""),
        "category":      detail.get("primaryGenreName", ""),
        "price":         detail.get("price", 0.0),
        "avg_rating":    detail.get("averageUserRating", 0.0),
        "ratings_count": detail.get("userRatingCount", 0),
        "chart_position": chart_pos,
        "developer":     detail.get("sellerName", ""),
        "last_update":   (detail.get("currentVersionReleaseDate") or "")[:10],
        "release_date":  (detail.get("releaseDate") or "")[:10],
        "store_url":     detail.get("trackViewUrl", ""),
        "description":   (detail.get("description") or "")[:500].replace("\n", " "),
    }
    row.update(scores)
    if analysis:
        row["build_difficulty"]   = analysis.get("build_difficulty", "")
        row["competition"]        = analysis.get("competition", "")
        row["frustration_level"]  = analysis.get("frustration_level", "")
        row["top_complaints"]     = analysis.get("top_complaints", [])
        row["opportunity_summary"] = analysis.get("opportunity_summary", "")
    return row


def _save(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(data, f)
    tmp.replace(path)


def _load(path: Path) -> dict:
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return {"charts": {}, "details": {}, "analyses": {}}


def main():
    ap = argparse.ArgumentParser(description="iOS App Opportunity Finder")
    ap.add_argument("--output",        default="output/opportunities.csv")
    ap.add_argument("--checkpoint",    default="output/checkpoint.json")
    ap.add_argument("--min-ratings",   type=int,   default=MIN_RATINGS)
    ap.add_argument("--min-price",     type=float, default=MIN_PRICE)
    ap.add_argument("--max-rating",    type=float, default=MAX_AVG_RATING)
    ap.add_argument("--top-n-analyze", type=int,   default=TOP_N_ANALYZE,
                    help="How many top apps to run Claude analysis on")
    ap.add_argument("--no-claude", action="store_true",
                    help="Skip LLM analysis (just score + export)")
    ap.add_argument("--max-app-age-months", type=float, default=None,
                    help="Only include apps released within N months (e.g. 12 = last year)")
    ap.add_argument("--max-update-age-months", type=float, default=None,
                    help="Only include apps updated within N months (e.g. 12 = active last year)")
    ap.add_argument("--skip-search", action="store_true",
                    help="Skip Search API sweep, use top charts only")
    ap.add_argument("--reset",   action="store_true",
                    help="Discard checkpoint and start fresh")
    args = ap.parse_args()

    checkpoint_path = Path(args.checkpoint)
    if args.reset and checkpoint_path.exists():
        checkpoint_path.unlink()

    cp = _load(checkpoint_path)
    itunes = ItunesClient()

    # ── Phase 1: Top paid charts ──────────────────────────────────────────────
    if not cp.get("charts_done"):
        print("Phase 1/4  Fetching top paid charts per category…")
        for cat_name, genre_id in tqdm(CATEGORIES.items(), desc="Categories"):
            try:
                entries = itunes.get_top_paid_charts(genre_id, limit=CHART_LIMIT)
                for e in entries:
                    aid = e["id"]
                    if cp["charts"].get(aid) is None or e["chart_position"] < cp["charts"][aid]:
                        cp["charts"][aid] = e["chart_position"]
            except Exception as exc:
                tqdm.write(f"  ⚠  {cat_name}: {exc}")
        cp["charts_done"] = True
        _save(checkpoint_path, cp)

    print(f"  {len(cp['charts'])} unique app IDs in charts")

    # ── Phase 1.5: Search API sweep ───────────────────────────────────────────
    SEARCH_TERMS = list("abcdefghijklmnopqrstuvwxyz") + [
        "pro", "hd", "plus", "lite", "premium", "app", "tracker", "manager",
    ]
    if not args.skip_search and not cp.get("search_done"):
        if "search_ids" not in cp:
            cp["search_ids"] = {}
        if "search_done_cats" not in cp:
            cp["search_done_cats"] = []

        remaining_cats = {k: v for k, v in CATEGORIES.items() if k not in cp["search_done_cats"]}
        print(f"Phase 1.5  Search API sweep ({len(SEARCH_TERMS)} terms × {len(remaining_cats)} categories)…")
        print(f"  Estimated new apps: ~{len(SEARCH_TERMS) * len(remaining_cats) * 200 // 10:,} unique (after dedup)")

        for cat_name, genre_id in tqdm(remaining_cats.items(), desc="Categories"):
            for term in SEARCH_TERMS:
                try:
                    ids = itunes.search_apps(term, genre_id)
                    for aid in ids:
                        if aid not in cp["charts"] and aid not in cp["search_ids"]:
                            cp["search_ids"][aid] = True
                except Exception as exc:
                    tqdm.write(f"  ⚠  {cat_name}/{term}: {exc}")
            cp["search_done_cats"].append(cat_name)
            _save(checkpoint_path, cp)

        cp["search_done"] = True
        _save(checkpoint_path, cp)

    search_count = len(cp.get("search_ids", {}))
    if search_count:
        print(f"  {search_count:,} additional app IDs from search sweep")

    # ── Phase 2: App detail lookup ────────────────────────────────────────────
    all_ids = list(cp["charts"].keys()) + list(cp.get("search_ids", {}).keys())
    missing = [i for i in all_ids if i not in cp["details"]]
    if missing:
        print(f"Phase 2/4  Looking up {len(missing)} app details…")
        batches = [missing[i:i + 100] for i in range(0, len(missing), 100)]
        for batch in tqdm(batches, desc="Batches"):
            try:
                for r in itunes.lookup_apps(batch):
                    aid = str(r.get("trackId", ""))
                    if aid:
                        cp["details"][aid] = r
            except Exception as exc:
                tqdm.write(f"  ⚠  batch failed: {exc}")
        _save(checkpoint_path, cp)

    # ── Phase 3: Score + filter ───────────────────────────────────────────────
    print("Phase 3/4  Scoring and filtering…")
    now = datetime.now(timezone.utc)
    scored: list[dict] = []
    for aid, detail in cp["details"].items():
        if detail.get("kind") != "software":
            continue
        price         = detail.get("price", 0.0) or 0.0
        ratings_count = detail.get("userRatingCount", 0) or 0
        avg_rating    = detail.get("averageUserRating", 5.0) or 5.0

        if price < args.min_price:
            continue
        if ratings_count < args.min_ratings:
            continue
        if avg_rating > args.max_rating:
            continue

        if args.max_app_age_months is not None:
            release = _parse_date(detail.get("releaseDate", ""))
            if not release or (now - release).days / 30 > args.max_app_age_months:
                continue

        if args.max_update_age_months is not None:
            updated = _parse_date(detail.get("currentVersionReleaseDate", ""))
            if not updated or (now - updated).days / 30 > args.max_update_age_months:
                continue

        chart_pos = cp["charts"].get(aid)
        scores = score_app(detail, chart_pos)
        scored.append(_build_row(detail, scores, chart_pos, None))

    scored.sort(key=lambda x: x.get("opportunity_score", 0), reverse=True)
    print(
        f"  {len(scored)} apps pass filters  "
        f"(paid ≥ ${args.min_price}, ≥ {args.min_ratings} ratings, "
        f"avg rating ≤ {args.max_rating}★)"
    )

    # ── Phase 4: Claude analysis ──────────────────────────────────────────────
    if not args.no_claude:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            print("Phase 4/4  Skipped — set ANTHROPIC_API_KEY to enable LLM analysis")
        elif scored:
            analyzer = AppAnalyzer(api_key)
            top = scored[:args.top_n_analyze]
            print(f"Phase 4/4  Claude analysis on top {len(top)} apps…")

            for row in tqdm(top, desc="Analyzing"):
                aid = row["app_id"]
                cached = cp["analyses"].get(aid)
                if cached:
                    row.update({
                        "build_difficulty":   cached.get("build_difficulty", ""),
                        "competition":        cached.get("competition", ""),
                        "frustration_level":  cached.get("frustration_level", ""),
                        "top_complaints":     cached.get("top_complaints", []),
                        "opportunity_summary": cached.get("opportunity_summary", ""),
                    })
                    continue
                try:
                    reviews = itunes.get_all_reviews(aid, max_pages=REVIEW_PAGES)
                    analysis = analyzer.analyze(cp["details"].get(aid, {}), reviews)
                    row.update({
                        "build_difficulty":   analysis.get("build_difficulty", ""),
                        "competition":        analysis.get("competition", ""),
                        "frustration_level":  analysis.get("frustration_level", ""),
                        "top_complaints":     analysis.get("top_complaints", []),
                        "opportunity_summary": analysis.get("opportunity_summary", ""),
                    })
                    cp["analyses"][aid] = analysis
                except Exception as exc:
                    tqdm.write(f"  ⚠  {row.get('app_name')}: {exc}")

            _save(checkpoint_path, cp)

    # ── Export ────────────────────────────────────────────────────────────────
    export_csv(scored, args.output)

    top = scored[:10]
    print(f"\nTop {len(top)} opportunities:")
    print("  " + "─" * 90)
    for i, r in enumerate(top, 1):
        desc = (r.get("description") or "").strip()
        desc_short = (desc[:280] + "…") if len(desc) > 280 else desc
        print(
            f"  {i:>2}.  {r['app_name']}  "
            f"({r['avg_rating']}★ · {r['ratings_count']:,} ratings · "
            f"${r['price']:.2f} · {r['revenue_bucket']}/mo"
            f"{' · ABANDONED' if r['abandoned'] else ''})"
        )
        if desc_short:
            wrapped = textwrap.fill(desc_short, width=90, initial_indent="         ", subsequent_indent="         ")
            print(wrapped)
        print()


if __name__ == "__main__":
    main()
