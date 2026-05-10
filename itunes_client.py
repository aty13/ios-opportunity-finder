import time
import httpx
from tenacity import (
    retry, stop_after_attempt, wait_exponential,
    retry_if_exception_type,
)
from config import DEFAULT_COUNTRY, REQUEST_DELAY


class ItunesClient:
    def __init__(self, country: str = DEFAULT_COUNTRY, delay: float = REQUEST_DELAY):
        self.country = country
        self.delay = delay
        self._last_call = 0.0

    def _throttle(self):
        elapsed = time.monotonic() - self._last_call
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)
        self._last_call = time.monotonic()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=15),
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
    )
    def _get_json(self, url: str) -> dict:
        self._throttle()
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            resp = client.get(url, headers={"User-Agent": "ios-opportunity-finder/1.0"})
            resp.raise_for_status()
        return resp.json()

    def get_top_paid_charts(self, genre_id: int, limit: int = 200) -> list[dict]:
        url = (
            f"https://itunes.apple.com/{self.country}/rss/"
            f"toppaidapplications/limit={limit}/genre={genre_id}/json"
        )
        data = self._get_json(url)
        entries = data.get("feed", {}).get("entry", [])
        if not isinstance(entries, list):
            entries = [entries] if entries else []
        results = []
        for i, e in enumerate(entries):
            if not isinstance(e, dict):
                continue
            app_id = e.get("id", {}).get("attributes", {}).get("im:id")
            if app_id:
                results.append({"id": app_id, "chart_position": i + 1})
        return results

    def search_apps(self, term: str, genre_id: int, limit: int = 200) -> list[str]:
        """Returns app IDs from Search API for a term + category combo."""
        url = (
            f"https://itunes.apple.com/search"
            f"?term={term}&entity=software&genreId={genre_id}"
            f"&limit={limit}&country={self.country}"
        )
        try:
            data = self._get_json(url)
        except Exception:
            return []
        return [
            str(r["trackId"])
            for r in data.get("results", [])
            if r.get("trackId") and r.get("kind") == "software"
        ]

    def lookup_apps(self, app_ids: list[str]) -> list[dict]:
        ids_str = ",".join(app_ids[:100])
        url = (
            f"https://itunes.apple.com/lookup"
            f"?id={ids_str}&country={self.country}&entity=software"
        )
        data = self._get_json(url)
        return data.get("results", [])

    def get_reviews(self, app_id: str, page: int = 1) -> list[dict]:
        url = (
            f"https://itunes.apple.com/{self.country}/rss/customerreviews/"
            f"page={page}/id={app_id}/sortBy=mostRecent/json"
        )
        try:
            data = self._get_json(url)
        except Exception:
            return []
        entries = data.get("feed", {}).get("entry", [])
        if not isinstance(entries, list):
            entries = [entries] if entries else []
        reviews = []
        for e in entries:
            # Feed includes one app-info entry without im:rating — skip it
            if not isinstance(e, dict) or "im:rating" not in e:
                continue
            reviews.append({
                "rating": int(e["im:rating"]["label"]),
                "title": e.get("title", {}).get("label", ""),
                "body": e.get("content", {}).get("label", ""),
            })
        return reviews

    def get_all_reviews(self, app_id: str, max_pages: int = 5) -> list[dict]:
        all_reviews = []
        for page in range(1, max_pages + 1):
            page_reviews = self.get_reviews(app_id, page)
            if not page_reviews:
                break
            all_reviews.extend(page_reviews)
        return all_reviews
