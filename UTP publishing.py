import csv
import json
import random
import time
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


BASE_URL = "https://utppublishing.com"
TOC_URL = f"{BASE_URL}/toc/ijfab/18/2"
OUTPUT_DIR = Path("output")
CSV_FILE = OUTPUT_DIR / "articles.csv"
PROGRESS_FILE = OUTPUT_DIR / "progress.json"
USER_DATA_DIR = Path("chrome_profile_utp")
DELAY_MIN = 4.0
DELAY_MAX = 7.5


def human_pause(a=DELAY_MIN, b=DELAY_MAX):
    time.sleep(random.uniform(a, b))


def load_progress() -> dict:
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"done": []}


def save_progress(progress: dict):
    with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
        json.dump(progress, f, indent=2, ensure_ascii=False)


def ensure_csv_header():
    OUTPUT_DIR.mkdir(exist_ok=True)
    if not CSV_FILE.exists():
        with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["title", "author_name", "email", "article_url"]
            )
            writer.writeheader()


def append_rows(rows: list[dict]):
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["title", "author_name", "email", "article_url"]
        )
        writer.writerows(rows)


def detect_verification(html: str) -> bool:
    markers = [
        "Just a moment...",
        "Performing security verification",
        "Verifying you are human",
        "Checking your browser before accessing",
        "challenge-platform",
        "cf-chl",
    ]
    lower = html.lower()
    return any(m.lower() in lower for m in markers)


def wait_until_verified(page, url: str):
    page.goto(url, wait_until="domcontentloaded", timeout=120000)
    page.wait_for_timeout(8000)

    for attempt in range(3):
        html = page.content()
        if not detect_verification(html):
            return

        print("\n⚠ Security verification still visible.")
        print("Please solve it in the open browser window.")
        print("Then wait until the real article/TOC page is fully loaded.")
        input("Press ENTER only after the actual page content appears... ")
        page.wait_for_timeout(5000)

    html = page.content()
    if detect_verification(html):
        raise RuntimeError(
            "Cloudflare/security verification is still looping. "
            "Use a stable non-VPN IP, disable extensions, and reuse this same profile."
        )


def get_soup(page, url: str) -> BeautifulSoup:
    wait_until_verified(page, url)
    html = page.content()
    return BeautifulSoup(html, "html.parser")


def get_article_links(page) -> list[dict]:
    print(f"Fetching TOC: {TOC_URL}")
    soup = get_soup(page, TOC_URL)

    articles = []
    for h in soup.find_all(["h2", "h5"], class_="issue-item__title"):
        a = h.find("a", href=True)
        if a:
            href = a["href"]
            full_url = href if href.startswith("http") else BASE_URL + href
            articles.append({"toc_title": a.get_text(strip=True), "url": full_url})

    seen = set()
    deduped = []
    for x in articles:
        if x["url"] not in seen:
            seen.add(x["url"])
            deduped.append(x)

    print(f"Found {len(deduped)} article links")
    return deduped


def get_article_title(soup: BeautifulSoup) -> str:
    for sel in [
        ("h1", {"property": "name"}),
        ("h1", {"class": "wi-article-title"}),
        ("h1", {}),
    ]:
        tag = soup.find(sel[0], sel[1])
        if tag:
            return tag.get_text(strip=True)
    return ""


def get_authors(soup: BeautifulSoup) -> list[dict]:
    authors = []
    contributors_div = soup.find(id="tab-contributors") or soup.find("div", class_="contributors") or soup
    seen = set()

    for mt in contributors_div.find_all("a", href=True):
        href = mt.get("href", "")
        if not href.lower().startswith("mailto:"):
            continue

        email = href.replace("mailto:", "").strip() or mt.get_text(strip=True)
        container = mt
        given = family = None

        for _ in range(8):
            container = container.parent
            if not container:
                break
            given = container.find("span", property="givenName")
            family = container.find("span", property="familyName")
            if given or family:
                break

        given_name = given.get_text(strip=True) if given else ""
        family_name = family.get_text(strip=True) if family else ""
        full_name = f"{given_name} {family_name}".strip()

        if full_name and (full_name, email) not in seen:
            seen.add((full_name, email))
            authors.append({"author_name": full_name, "email": email})

    for author_tag in contributors_div.find_all(
        lambda t: getattr(t, "find", None) and t.find("span", property="familyName")
    ):
        given = author_tag.find("span", property="givenName")
        family = author_tag.find("span", property="familyName")
        if not given and not family:
            continue

        full_name = f"{given.get_text(strip=True) if given else ''} {family.get_text(strip=True) if family else ''}".strip()
        if full_name and not any(a["author_name"] == full_name for a in authors):
            authors.append({"author_name": full_name, "email": ""})

    return authors


def scrape_article(page, url: str) -> list[dict]:
    print(f"  → {url}")
    soup = get_soup(page, url)
    title = get_article_title(soup)
    print(f"    Title: {title[:80]}")

    authors = get_authors(soup)
    if not authors:
        return [{
            "title": title,
            "author_name": "",
            "email": "",
            "article_url": url
        }]

    return [{
        "title": title,
        "author_name": a["author_name"],
        "email": a["email"],
        "article_url": url
    } for a in authors]


def main():
    ensure_csv_header()
    progress = load_progress()
    done_urls = set(progress.get("done", []))

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(USER_DATA_DIR),
            headless=False,
            viewport={"width": 1366, "height": 900},
            locale="en-US",
            timezone_id="Asia/Kolkata",
            args=[
                "--disable-blink-features=AutomationControlled",
                "--start-maximized",
            ],
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
        )

        page = context.pages[0] if context.pages else context.new_page()

        print("\nFirst, manually open and verify the TOC page once.")
        wait_until_verified(page, TOC_URL)

        articles = get_article_links(page)
        total = len(articles)

        for i, article in enumerate(articles, 1):
            url = article["url"]
            if url in done_urls:
                print(f"[{i}/{total}] Skipping: {url}")
                continue

            print(f"\n[{i}/{total}] Processing...")
            try:
                human_pause()
                rows = scrape_article(page, url)
                append_rows(rows)
                done_urls.add(url)
                progress["done"] = list(done_urls)
                save_progress(progress)
            except KeyboardInterrupt:
                print("\nInterrupted by user. Progress saved.")
                break
            except Exception as e:
                print(f"Error scraping {url}: {e}")

        context.close()

    print(f"\nDone. Results saved to {CSV_FILE}")


if __name__ == "__main__":
    main()