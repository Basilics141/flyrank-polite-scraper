from pathlib import Path
import requests

USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/Basilics141/flyrank-polite-scraper)"
REQUEST_TIMEOUT = 10
CACHE_DIR = Path("cache")
START_URL = "https://books.toscrape.com/catalogue/page-1.html"


def fetch_page(url: str, cache_name: str) -> str:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / cache_name

    if cache_path.exists():
        html = cache_path.read_text(encoding="utf-8")
        print(f"CACHE HIT | {url} | {len(html)} bytes")
        return html

    headers = {"User-Agent": USER_AGENT}
    response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
    if response.status_code != 200:
        raise RuntimeError(f"Failed fetch ({response.status_code}) for {url}")

    response.encoding = "utf-8"
    html = response.text
    cache_path.write_text(html, encoding="utf-8")
    print(f"FETCH     | {url} | {len(html)} bytes")
    return html


def main():
    fetch_page(START_URL, "catalogue-page-1.html")


if __name__ == "__main__":
    main()