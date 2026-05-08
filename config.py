CATEGORIES = {
    "Books": 6018,
    "Business": 6000,
    "Education": 6017,
    "Entertainment": 6016,
    "Finance": 6015,
    "Food & Drink": 6023,
    "Games": 6014,
    "Health & Fitness": 6013,
    "Lifestyle": 6012,
    "Medical": 6020,
    "Music": 6011,
    "Navigation": 6010,
    "News": 6009,
    "Photo & Video": 6008,
    "Productivity": 6007,
    "Reference": 6006,
    "Social Networking": 6005,
    "Sports": 6004,
    "Travel": 6003,
    "Utilities": 6002,
    "Weather": 6001,
}

DEFAULT_COUNTRY = "us"
CHART_LIMIT = 200       # Max apps per category chart (Apple allows up to 200)
REVIEW_PAGES = 5        # Pages of reviews per app (50 reviews/page → 250 max)
REQUEST_DELAY = 0.35    # Seconds between Apple API calls (stay well under rate limit)
MIN_RATINGS = 50        # Skip apps with too few ratings (noise)
MIN_PRICE = 0.99        # Skip free apps
MAX_AVG_RATING = 3.8    # Skip well-rated apps (we want frustrated users)
TOP_N_ANALYZE = 100     # Apps to run Claude analysis on
ABANDONMENT_MONTHS = 24 # Months without an update = "abandoned"
