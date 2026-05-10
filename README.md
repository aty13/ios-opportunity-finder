# iOS Opportunity Finder

Find paid iOS apps with proven demand and poor execution — candidates to clone or replace.

Scrapes Apple's iTunes API, scores each app by `demand × frustration × abandonment`, and surfaces results in a filterable web UI or CSV.

---

## Quick start

```bash
pip3 install -r requirements.txt -r requirements_api.txt

# Full scrape: charts + search sweep, ~45 min, 15-40K apps
python3 main.py --no-claude
# Quick scrape: charts only, ~5 min, ~2K apps
# python3 main.py --no-claude --skip-search

# Import to SQLite and open the web UI
python3 db_importer.py
uvicorn api.app:app --reload
# → http://localhost:8000
```

The web UI has filters, presets (Abandoned Cash Cows, Pre-AI Era, Chart Failures, etc.), full-text search, and a detail modal per app.

Alternatively, `output/opportunities.csv` is written after every run — open it in any spreadsheet tool.

---

## CLI options

```
python3 main.py [options]

  --no-claude              Skip AI analysis
  --skip-search            Charts only (~200/category); omit for broader sweep
  --min-ratings INT        [default: 50]
  --min-price FLOAT        [default: 0.99]
  --max-rating FLOAT       [default: 3.8]
  --max-app-age-months INT
  --max-update-age-months INT
  --top-n-analyze INT      Apps to send to Claude AI  [default: 100]
```

---

## Optional: AI analysis

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python3 main.py --top-n-analyze 50
```

Uses Claude Haiku to read app reviews and extract top complaints, an opportunity summary, build difficulty, and competition level. These appear in the web UI detail modal.

---

## Limitations

- **Paid-upfront apps only.** Free + IAP, subscriptions, and freemium are invisible. Paid-upfront is ~5% of App Store revenue today.
- **Revenue estimates are rough.** Based on a 1.5% ratings-to-downloads conversion rate — varies 5–10× by app and era. Treat as order-of-magnitude.
- **"Abandoned" is a heuristic.** Apps that don't need updates get false-positively flagged. Use it as a signal, not a fact.
- **Dataset size.** Top paid charts cap at ~200/category. Run without `--skip-search` for a broader sweep (slower, ~680 extra API calls).

---

## License

MIT
