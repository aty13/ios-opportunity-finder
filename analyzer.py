import json
import anthropic


_SYSTEM = """\
You are an expert iOS app market analyst. Given an app's details and its worst user reviews, \
respond with a JSON object — no markdown, no explanation, just the object:
{
  "top_complaints": ["up to 5 specific, actionable complaint strings"],
  "opportunity_summary": "2-3 sentence pitch for an indie developer: what to build, why it wins, why now",
  "build_difficulty": "low|medium|high",
  "competition": "none|weak|moderate|strong",
  "frustration_level": "mild|frustrated|severe"
}"""


class AppAnalyzer:
    def __init__(self, api_key: str, model: str = "claude-haiku-4-5-20251001"):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def analyze(self, app: dict, reviews: list[dict]) -> dict:
        negative = [r for r in reviews if r["rating"] <= 2][:40]
        review_block = "\n".join(
            f"[{r['rating']}★] {r['title']}: {r['body'][:250]}"
            for r in negative
        ) or "No low-rated reviews available."

        prompt = (
            f"App: {app.get('trackName', 'Unknown')}\n"
            f"Category: {app.get('primaryGenreName', '')}\n"
            f"Price: ${app.get('price', 0):.2f}\n"
            f"Average rating: {app.get('averageUserRating', 0):.1f}★ "
            f"({app.get('userRatingCount', 0):,} ratings)\n"
            f"Description: {(app.get('description') or '')[:600]}\n\n"
            f"Low-rated reviews:\n{review_block}"
        )

        msg = self.client.messages.create(
            model=self.model,
            max_tokens=600,
            # Cache the large system prompt — reused across every app analysis call
            system=[{"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
        )
        try:
            return json.loads(msg.content[0].text)
        except (json.JSONDecodeError, IndexError, KeyError):
            return {
                "top_complaints": [],
                "opportunity_summary": "",
                "build_difficulty": "medium",
                "competition": "unknown",
                "frustration_level": "frustrated",
            }
