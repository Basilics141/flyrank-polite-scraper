# The Polite Scraper (Books to Scrape)

## Target Classification
- **Target site:** [Books to Scrape](https://books.toscrape.com/) (`toscrape.com`), a public sandbox explicitly built for practising web scraping.
- **Scope:** First 3 catalogue pages only (60 book detail pages total).
- **Data collected:** Public book catalogue fields (title, URL, price, availability, rating, description) plus provenance (`source_page`, `fetched_at`).
- **Robots.txt check:** Requested `https://books.toscrape.com/robots.txt` — returned HTTP 404 (no robots file found; a missing file is not permission, permission comes from the sandbox statement on `toscrape.com`).
- **Why this is appropriate:** The site is an open practice sandbox with synthetic book data, no logins, no personal data, and explicit permission for scraping exercises.
- I will not reuse this code on another site without checking its rules and terms first.