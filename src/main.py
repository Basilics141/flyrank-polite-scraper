import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, ValidationError, field_validator

USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/Basilics141/flyrank-polite-scraper)"
REQUEST_TIMEOUT = 10
REQUEST_DELAY_SECONDS = 0.5
CACHE_DIR = Path("cache")
OUTPUT_DIR = Path("output")
START_URL = "https://books.toscrape.com/catalogue/page-1.html"
MAX_CATALOGUE_PAGES = 3
FAKE_BROKEN_URL = "https://books.toscrape.com/catalogue/non-existent-book-999999/index.html"


class BookRecord(BaseModel):
    title: str = Field(min_length=1)
    product_url: str
    price_text: str
    price_gbp: float = Field(gt=0)
    availability_text: str = Field(min_length=1)
    rating_text: str = Field(min_length=1)
    description: str | None = None
    source_page: str
    fetched_at: str

    @field_validator("product_url", "source_page")
    @classmethod
    def must_be_https(cls, v: str) -> str:
        if not v.startswith("https://"):
            raise ValueError("URL must start with https://")
        return v


def fetch_page(url: str, cache_name: str, stats: dict) -> str:
    """Fetches HTML with polite delay, caching, and 1 retry ONLY on timeout or 5xx."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / cache_name

    if cache_path.exists():
        stats["cache_hits"] += 1
        return cache_path.read_text(encoding="utf-8")

    headers = {"User-Agent": USER_AGENT}
    last_error: Exception | None = None

    for attempt in range(2):
        try:
            response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
            if response.status_code == 200:
                response.encoding = "utf-8"
                html = response.text
                cache_path.write_text(html, encoding="utf-8")
                stats["pages_fetched"] += 1
                time.sleep(REQUEST_DELAY_SECONDS)
                return html

            if response.status_code in (403, 404):
                raise RuntimeError(f"HTTP {response.status_code} (no retry) for {url}")

            if 500 <= response.status_code < 600:
                last_error = RuntimeError(f"HTTP {response.status_code} server error for {url}")
                if attempt == 0:
                    time.sleep(1.0)
                    continue
                raise last_error

            raise RuntimeError(f"Unexpected HTTP {response.status_code} for {url}")

        except requests.Timeout as exc:
            last_error = exc
            if attempt == 0:
                time.sleep(1.0)
                continue
            raise RuntimeError(f"Timeout after retry for {url}") from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"Network error for {url}: {exc}") from exc

    raise RuntimeError(f"Failed to fetch {url}: {last_error}")


def discover_books(start_url: str, max_pages: int, stats: dict) -> list[dict]:
    current_url = start_url
    pages_visited = 0
    seen_urls: set[str] = set()
    unique_books: list[dict] = []

    while current_url and pages_visited < max_pages:
        pages_visited += 1
        html = fetch_page(current_url, f"catalogue-page-{pages_visited}.html", stats)
        soup = BeautifulSoup(html, "html.parser")

        for link in soup.select("article.product_pod h3 a[href]"):
            absolute_url = urljoin(current_url, link["href"])
            if absolute_url not in seen_urls:
                seen_urls.add(absolute_url)
                unique_books.append({
                    "product_url": absolute_url,
                    "source_page": current_url,
                })

        next_link = soup.select_one("li.next a[href]")
        current_url = urljoin(current_url, next_link["href"]) if next_link else None

    return unique_books


def book_cache_filename(product_url: str) -> str:
    parts = [p for p in urlparse(product_url).path.split("/") if p]
    slug = parts[-2] if len(parts) >= 2 else parts[-1]
    return f"detail-{slug}.html"


def extract_book_record(html: str, product_url: str, source_page: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    product_area = soup.select_one("article.product_page")
    if product_area is None:
        raise ValueError(f"Product area not found on {product_url}")

    title_el = product_area.select_one("div.product_main h1")
    price_el = product_area.select_one("div.product_main p.price_color")
    avail_el = product_area.select_one("div.product_main p.instock.availability")
    rating_el = product_area.select_one("div.product_main p.star-rating")

    rating_text = None
    if rating_el:
        classes = [c for c in rating_el.get("class", []) if c != "star-rating"]
        rating_text = classes[0] if classes else None

    desc_header = product_area.select_one("#product_description")
    desc_p = desc_header.find_next_sibling("p") if desc_header else None
    description = desc_p.get_text(strip=True) if desc_p else None

    return {
        "title": title_el.get_text(strip=True) if title_el else None,
        "product_url": product_url,
        "price_text": price_el.get_text(strip=True) if price_el else None,
        "availability_text": " ".join(avail_el.get_text().split()) if avail_el else None,
        "rating_text": rating_text,
        "description": description,
        "source_page": source_page,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def parse_price_gbp(price_text: str | None) -> float | None:
    if not price_text:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)", price_text)
    return float(match.group(1)) if match else None


def normalize_and_validate(raw_records: list[dict]) -> tuple[list[dict], list[dict]]:
    valid_by_url: dict[str, dict] = {}
    errors: list[dict] = []

    for raw in raw_records:
        candidate = {
            **raw,
            "price_gbp": parse_price_gbp(raw.get("price_text")),
        }
        try:
            book = BookRecord(**candidate)
            valid_by_url[book.product_url] = book.model_dump()
        except ValidationError as exc:
            errors.append({
                "product_url": raw.get("product_url"),
                "reason": exc.errors(),
                "raw": raw,
            })

    return list(valid_by_url.values()), errors


def main():
    parser = argparse.ArgumentParser(description="Polite scraper for Books to Scrape")
    parser.add_argument(
        "--test-broken-url",
        action="store_true",
        help="Inject one synthetic broken URL to verify graceful failure handling",
    )
    args = parser.parse_args()

    started_at = datetime.now(timezone.utc)
    start_perf = time.perf_counter()
    stats = {
        "pages_fetched": 0,
        "cache_hits": 0,
        "failed_pages": 0,
    }
    failed_details: list[dict] = []

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    unique_books = discover_books(START_URL, MAX_CATALOGUE_PAGES, stats)

    if args.test_broken_url:
        unique_books.append({
            "product_url": FAKE_BROKEN_URL,
            "source_page": START_URL,
        })

    raw_records = []
    for book in unique_books:
        url = book["product_url"]
        try:
            html = fetch_page(url, book_cache_filename(url), stats)
            raw_records.append(extract_book_record(html, url, book["source_page"]))
        except Exception as exc:
            stats["failed_pages"] += 1
            failed_details.append({"url": url, "error": str(exc)})
            print(f"WARN | Skipping failed page: {exc}")

    valid_books, errors = normalize_and_validate(raw_records)
    duration_seconds = round(time.perf_counter() - start_perf, 3)

    report = {
        "started_at": started_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_seconds": duration_seconds,
        "pages_fetched": stats["pages_fetched"],
        "cache_hits": stats["cache_hits"],
        "valid_records": len(valid_books),
        "invalid_records": len(errors),
        "failed_pages": stats["failed_pages"],
        "failures": failed_details,
    }

    (OUTPUT_DIR / "books.json").write_text(
        json.dumps(valid_books, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUTPUT_DIR / "errors.json").write_text(
        json.dumps(errors, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUTPUT_DIR / "run-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()