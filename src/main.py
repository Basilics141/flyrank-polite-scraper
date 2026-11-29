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


def fetch_page(url: str, cache_name: str) -> tuple[str, bool]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / cache_name

    if cache_path.exists():
        html = cache_path.read_text(encoding="utf-8")
        return html, True

    headers = {"User-Agent": USER_AGENT}
    response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
    if response.status_code != 200:
        raise RuntimeError(f"Failed fetch ({response.status_code}) for {url}")

    response.encoding = "utf-8"
    html = response.text
    cache_path.write_text(html, encoding="utf-8")
    time.sleep(REQUEST_DELAY_SECONDS)
    return html, False


def discover_books(start_url: str, max_pages: int) -> tuple[int, int, list[dict]]:
    current_url = start_url
    pages_visited = 0
    discovered_count = 0
    seen_urls: set[str] = set()
    unique_books: list[dict] = []

    while current_url and pages_visited < max_pages:
        pages_visited += 1
        html, _ = fetch_page(current_url, f"catalogue-page-{pages_visited}.html")
        soup = BeautifulSoup(html, "html.parser")

        for link in soup.select("article.product_pod h3 a[href]"):
            absolute_url = urljoin(current_url, link["href"])
            discovered_count += 1
            if absolute_url not in seen_urls:
                seen_urls.add(absolute_url)
                unique_books.append({
                    "product_url": absolute_url,
                    "source_page": current_url,
                })

        next_link = soup.select_one("li.next a[href]")
        current_url = urljoin(current_url, next_link["href"]) if next_link else None

    return pages_visited, discovered_count, unique_books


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
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _, _, unique_books = discover_books(START_URL, MAX_CATALOGUE_PAGES)
    raw_records = []

    for book in unique_books:
        url = book["product_url"]
        html, _ = fetch_page(url, book_cache_filename(url))
        raw_records.append(extract_book_record(html, url, book["source_page"]))

    valid_books, errors = normalize_and_validate(raw_records)

    books_path = OUTPUT_DIR / "books.json"
    errors_path = OUTPUT_DIR / "errors.json"
    books_path.write_text(json.dumps(valid_books, indent=2, ensure_ascii=False), encoding="utf-8")
    errors_path.write_text(json.dumps(errors, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"valid_books={len(valid_books)}, errors={len(errors)}, saved_to={books_path}")


if __name__ == "__main__":
    main()