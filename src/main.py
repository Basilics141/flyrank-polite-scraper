import time
from pathlib import Path
from urllib.parse import urljoin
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


def main():
    pages, discovered, unique_books = discover_books(START_URL, MAX_CATALOGUE_PAGES)
    print(f"\ncatalogue_pages={pages}, discovered={discovered}, unique_urls={len(unique_books)}")


if __name__ == "__main__":
    main()