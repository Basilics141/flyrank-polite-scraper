# The Polite Scraper (Books to Scrape)

A deterministic, polite scraping pipeline built in **Python** (`requests`, `BeautifulSoup`, `Pydantic`) that collects 60 books across the first three catalogue pages of **Books to Scrape**, validates every record against a strict schema, survives broken pages gracefully, and writes an honest run report.

## Target Classification
- **Target site:** [Books to Scrape](https://books.toscrape.com/) (`toscrape.com`), a public sandbox explicitly built for practising web scraping.
- **Scope:** First 3 catalogue pages only (60 book detail pages total).
- **Data collected:** Public book catalogue fields (`title`, `product_url`, `price_text`, `price_gbp`, `availability_text`, `rating_text`, `description`) plus provenance (`source_page`, `fetched_at`).
- **Robots.txt check:** Requested `https://books.toscrape.com/robots.txt` — returned HTTP 404 (no robots file found; a missing file is not permission, permission comes from the sandbox statement on `toscrape.com`).
- **Why this is appropriate:** The site is an open practice sandbox with synthetic book data, no logins, no personal data, and explicit permission for scraping exercises.
- I will not reuse this code on another site without checking its rules and terms first.

## Quickstart (Run in Under 5 Minutes)

**Lane:** Python 3.10+ (`requests`, `beautifulsoup4`, `pydantic`)

```bash
git clone https://github.com/Basilics141/flyrank-polite-scraper.git
cd flyrank-polite-scraper
python -m venv venv
# Windows: .\venv\Scripts\activate | macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python src/main.py
```

Running `python src/main.py` generates `output/books.json`, `output/errors.json`, and `output/run-report.json`. To verify failure isolation with a synthetic broken URL:
```bash
python src/main.py --test-broken-url
```

## Record Schema (`BookRecord`)

Every extracted book is normalized (`"£51.77"` → `51.77`) and validated via Pydantic before storage; invalid records are quarantined in `output/errors.json`:

| Field | Type | Required | Notes |
| :--- | :--- | :--- | :--- |
| `title` | `string` | Yes | Non-empty book title |
| `product_url` | `string` | Yes | Canonical `https://` URL (used for deduplication / idempotency) |
| `price_text` | `string` | Yes | Raw price string (e.g. `"£51.77"`) |
| `price_gbp` | `float` | Yes | Normalized numeric price (`> 0`) |
| `availability_text` | `string` | Yes | Raw stock availability string |
| `rating_text` | `string` | Yes | Star rating text (e.g. `"Three"`) |
| `description` | `string \| null` | No | `null` when missing on the product page |
| `source_page` | `string` | Yes | Catalogue page URL where the book was discovered |
| `fetched_at` | `string` | Yes | UTC ISO-8601 timestamp (provenance) |

## Politeness Rules & Architecture
- **User-Agent:** Sends `FlyRankInternship-A9/1.0 (+https://github.com/Basilics141/flyrank-polite-scraper)` on every request.
- **Rate Limiting:** Sleeps `0.5s` after every real network request (`0s` on local cache hits).
- **Timeout & Retries:** Enforces a `10s` request timeout; retries once (`1s` backoff) only on timeouts or `5xx` server errors, never retrying `403` or `404`.
- **Disk Cache (`cache/`):** Saves downloaded HTML pages locally so reruns never hammer the server.
- **Why No Headless Browser Was Needed:** All book fields are already present in the initial server-rendered HTML response, so spinning up Playwright or Selenium would only add unnecessary CPU, memory, and latency cost.
- **Honest Limitation:** The scraper relies on static CSS selectors (`article.product_pod`, `article.product_page`) and only traverses the first 3 catalogue pages; if the site's HTML structure changes or JavaScript rendering is introduced, the selectors would break and land records in `errors.json`.

## Proof: Sample `output/run-report.json`

```json
{
  "started_at": "2026-11-29T09:21:23Z",
  "duration_seconds": 0.913,
  "pages_fetched": 0,
  "cache_hits": 63,
  "valid_records": 60,
  "invalid_records": 0,
  "failed_pages": 0,
  "failures": []
}
```

## Scraping Ethics Note
Always use an official API when one is available instead of scraping HTML. Never bypass authentication, paywalls, CAPTCHAs, or rate limits, and collect only the minimal public data needed for your stated purpose.