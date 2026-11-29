import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/Basilics141/flyrank-polite-scraper)"
REQUEST_TIMEOUT = 10
REQUEST_DELAY_SECONDS = 0.5
CACHE_DIR = Path("cache")
START_URL = "https://books.toscrape.com/catalogue/page-1.html"
MAX_CATALOGUE_PAGES = 3


def fetch_page(url: str, cache_name: str) -> tuple[str, bool]:
    """Returns (html, from_cache). Sleeps politely only after real network requests."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / cache_name

    if cache_path.exists():
        html = cache_path.read_text(encoding="utf-8")
        print(f"CACHE HIT | {url} | {len(html)} bytes")
        return html, True

    headers = {"User-Agent": USER_AGENT}
    response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
    if response.status_code != 200:
        raise RuntimeError(f"Failed fetch ({response.status_code}) for {url}")

    response.encoding = "utf-8"
    html = response.text
    cache_path.write_text(html, encoding="utf-8")
    print(f"FETCH     | {url} | {len(html)} bytes")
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


def main():
    pages, discovered, unique_books = discover_books(START_URL, MAX_CATALOGUE_PAGES)
    raw_records = []

    for book in unique_books:
        url = book["product_url"]
        html, _ = fetch_page(url, book_cache_filename(url))
        record = extract_book_record(html, url, book["source_page"])
        raw_records.append(record)

    print("\nSample raw record:")
    print(json.dumps(raw_records[0], indent=2, ensure_ascii=False))
    print(f"\ncatalogue_pages={pages}, discovered={discovered}, detail_pages={len(raw_records)}")


if __name__ == "__main__":
    main()