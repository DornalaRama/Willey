import csv
import time
import logging
import random
import re
import subprocess
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

ISSUE_URL = "https://journals.sagepub.com/toc/crra/13/1"
OUTPUT_FILE = "sage_journals_articles.csv"

USER_DATA_DIR = str(Path.cwd() / "chrome_profile")
PROFILE_DIR = "Default"

driver = None
articles_data = []


def human_sleep(a=1.5, b=3.0):
    time.sleep(random.uniform(a, b))


def get_chrome_version_windows():
    queries = [
        r'reg query "HKEY_CURRENT_USER\Software\Google\Chrome\BLBeacon" /v version',
        r'reg query "HKEY_LOCAL_MACHINE\Software\Google\Chrome\BLBeacon" /v version',
        r'reg query "HKEY_CURRENT_USER\Software\Chromium\BLBeacon" /v version',
        r'reg query "HKEY_LOCAL_MACHINE\Software\Chromium\BLBeacon" /v version',
    ]

    for cmd in queries:
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
            output = (result.stdout or "") + (result.stderr or "")
            match = re.search(r"(\d+\.\d+\.\d+\.\d+)", output)
            if match:
                return match.group(1)
        except Exception:
            pass

    raise RuntimeError("Could not detect Chrome version from registry.")


def get_chrome_major_version():
    full_version = get_chrome_version_windows()
    return full_version, int(full_version.split(".")[0])


def make_driver():
    chrome_version, chrome_major = get_chrome_major_version()
    logger.info(f"Detected Chrome version: {chrome_version}")
    logger.info(f"Using Chrome major version for driver: {chrome_major}")

    real_browser_ua = (
        f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{chrome_version} Safari/537.36"
    )

    options = uc.ChromeOptions()
    options.add_argument(f"--user-data-dir={USER_DATA_DIR}")
    options.add_argument(f"--profile-directory={PROFILE_DIR}")
    options.add_argument("--start-maximized")
    options.add_argument(f"--user-agent={real_browser_ua}")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-popup-blocking")

    d = uc.Chrome(
        options=options,
        version_main=chrome_major,
        headless=False,
        use_subprocess=False
    )
    d.set_page_load_timeout(90)
    return d


def wait_for_cloudflare_solved(timeout_minutes=5):
    start = time.time()

    print("\n" + "=" * 70)
    print("ACTION REQUIRED: Solve Cloudflare manually in the opened Chrome window.")
    print("Do NOT close the browser. The script will continue automatically.")
    print("=" * 70 + "\n")

    while True:
        if time.time() - start > timeout_minutes * 60:
            raise TimeoutError("Cloudflare challenge not solved within timeout.")

        html = driver.page_source.lower()
        cur_url = driver.current_url.lower()

        blocked_markers = [
            "cloudflare",
            "attention required",
            "verify you are human",
            "cf-challenge",
            "/challenge-platform/",
        ]

        if not any(marker in html for marker in blocked_markers) and "challenge" not in cur_url:
            time.sleep(3)
            logger.info("Cloudflare challenge appears to be solved.")
            return

        time.sleep(2)


def check_and_handle_cloudflare():
    html = driver.page_source.lower()
    cur_url = driver.current_url.lower()

    if (
        "cloudflare" in html
        or "attention required" in html
        or "verify you are human" in html
        or "cf-challenge" in html
        or "challenge" in cur_url
    ):
        logger.warning("Cloudflare challenge detected.")
        wait_for_cloudflare_solved(timeout_minutes=5)


def handle_cookie_banner(timeout=5):
    try:
        btn = WebDriverWait(driver, timeout).until(
            EC.element_to_be_clickable((
                By.XPATH,
                "//button[contains(., 'Reject Non-Essential Cookies') "
                "or contains(., 'Accept Non-Essential Cookies') "
                "or contains(., 'Manage Cookies') "
                "or contains(., 'Accept')]"
            ))
        )
        logger.info(f"Cookie banner found, clicking: {btn.text.strip()}")
        btn.click()
        human_sleep(1, 2)
    except TimeoutException:
        logger.info("No cookie banner detected.")


def wait_for_page_ready(timeout=45):
    WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located((By.TAG_NAME, "body"))
    )
    human_sleep(2, 3)


def save_debug_html(name):
    try:
        Path("debug_html").mkdir(exist_ok=True)
        path = Path("debug_html") / name
        path.write_text(driver.page_source, encoding="utf-8")
        logger.info(f"Saved debug HTML: {path}")
    except Exception as e:
        logger.warning(f"Could not save debug HTML: {e}")


def normalize_article_url(href):
    full_url = urljoin("https://journals.sagepub.com", href.strip())

    if "/doi/" not in full_url:
        return None

    full_url = full_url.replace("/doi/full/", "/doi/abs/")
    full_url = full_url.replace("/doi/pdf/", "/doi/abs/")

    return full_url


def get_article_links_from_issue(issue_url):
    logger.info("=" * 80)
    logger.info("STEP 1: EXTRACTING ARTICLE LINKS FROM ISSUE PAGE")
    logger.info("=" * 80)
    logger.info(f"Issue URL: {issue_url}")

    driver.get(issue_url)
    wait_for_page_ready()
    check_and_handle_cloudflare()
    wait_for_page_ready()
    handle_cookie_banner()

    logger.info(f"Loaded page title: {driver.title}")
    logger.info(f"Current URL: {driver.current_url}")

    soup = BeautifulSoup(driver.page_source, "html.parser")

    article_links = []
    seen_urls = set()

    title_links = soup.select("div.issue-item__title a[href]")
    logger.info(f"Found {len(title_links)} article title links using 'div.issue-item__title a[href]'")

    for idx, a in enumerate(title_links, 1):
        href = a.get("href", "").strip()
        text = a.get_text(" ", strip=True)

        if not href:
            continue

        full_url = normalize_article_url(href)
        if not full_url:
            continue

        if full_url not in seen_urls:
            seen_urls.add(full_url)
            article_links.append(full_url)
            logger.info(f"{idx}. {text[:100]} -> {full_url}")

    article_links = [
        u for u in article_links
        if "/doi/abs/" in u or "/doi/full/" in u or "/doi/pdf/" in u
    ]

    logger.info(f"Total article links extracted: {len(article_links)}")

    if not article_links:
        logger.warning("No article links found with issue-item__title selector.")
        save_debug_html("issue_page_no_links.html")

    logger.info("=" * 80 + "\n")
    return article_links


def extract_article_info(article_url):
    try:
        logger.info(f"Processing article URL: {article_url}")

        driver.get(article_url)
        wait_for_page_ready()
        check_and_handle_cloudflare()
        wait_for_page_ready()
        handle_cookie_banner(timeout=3)

        logger.info(f"After open - title: {driver.title}")
        logger.info(f"After open - current URL: {driver.current_url}")

        soup = BeautifulSoup(driver.page_source, "html.parser")

        title_selectors = [
            "h1[property='name']",
            "h1.publicationContentTitle",
            "h1.article-title",
            "h1",
        ]

        title = "N/A"
        for selector in title_selectors:
            elem = soup.select_one(selector)
            if elem and elem.get_text(strip=True):
                title = elem.get_text(strip=True)
                break

        logger.info(f"Title: {title[:80]}")

        authors_list = []
        seen_people = set()

        author_selectors = [
            "span[property='author'][typeof='Person'][role='listitem']",
            "[property='author']",
            ".author",
            ".hlFld-ContribAuthor",
        ]

        author_nodes = []
        for selector in author_selectors:
            author_nodes = soup.select(selector)
            if author_nodes:
                logger.info(f"Using author selector: {selector} -> {len(author_nodes)} found")
                break

        for node in author_nodes:
            given = node.select_one("[property='givenName']")
            family = node.select_one("[property='familyName']")

            if given or family:
                full_name = f"{given.get_text(strip=True) if given else ''} {family.get_text(strip=True) if family else ''}".strip()
            else:
                full_name = node.get_text(" ", strip=True)

            full_name = re.sub(r"\s+", " ", full_name).strip()

            if not full_name or full_name in seen_people:
                continue

            seen_people.add(full_name)

            email = "N/A"
            parent = node
            for _ in range(6):
                if not parent:
                    break

                email_link = parent.find("a", attrs={"property": "email"})
                if not email_link:
                    email_link = parent.find("a", href=lambda x: x and x.startswith("mailto:"))

                if email_link:
                    href = email_link.get("href", "").strip()
                    if href.startswith("mailto:"):
                        email = href.replace("mailto:", "").strip().split("?")[0]
                    break

                parent = parent.parent

            authors_list.append({
                "name": full_name,
                "email": email
            })
            logger.info(f"  - {full_name} | {email}")

        if title == "N/A":
            save_debug_html("article_missing_title.html")

        return {
            "title": title,
            "authors": authors_list,
            "url": article_url,
        }

    except Exception as e:
        logger.error(f"Error extracting article info from {article_url}: {e}")
        save_debug_html("article_error.html")
        return None


def process_articles(article_links):
    logger.info("=" * 80)
    logger.info("STEP 2: EXTRACTING ARTICLE DETAILS")
    logger.info("=" * 80 + "\n")

    for idx, article_url in enumerate(article_links, 1):
        logger.info(f"[{idx}/{len(article_links)}]")
        article_info = extract_article_info(article_url)

        if article_info:
            title = article_info["title"]
            authors = article_info["authors"]

            if authors:
                for author in authors:
                    articles_data.append({
                        "Title": title,
                        "Author Name": author["name"],
                        "Email": author["email"],
                    })
                logger.info(f"Added {len(authors)} author record(s)\n")
            else:
                articles_data.append({
                    "Title": title,
                    "Author Name": "N/A",
                    "Email": "N/A",
                })
                logger.warning("No authors found\n")

        if idx < len(article_links):
            human_sleep(3, 7)


def save_to_csv(output_file):
    try:
        with open(output_file, "w", newline="", encoding="utf-8") as csvfile:
            fieldnames = ["Title", "Author Name", "Email"]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(articles_data)

        logger.info(f"CSV file saved: {output_file}")
        logger.info(f"Total records: {len(articles_data)}")
        logger.info(f"Unique articles: {len(set(item['Title'] for item in articles_data))}")
        return True

    except Exception as e:
        logger.error(f"Error saving to CSV: {e}")
        return False


def main():
    global driver

    print("\n" + "=" * 80)
    print("SAGE JOURNALS SCRAPER WITH AUTO CHROME VERSION DETECTION")
    print("=" * 80)
    print("Using div.issue-item__title a[href] as the article link source.\n")

    driver = make_driver()

    try:
        article_links = get_article_links_from_issue(ISSUE_URL)

        if not article_links:
            logger.error("No article links found. Exiting.")
            return

        process_articles(article_links)
        save_to_csv(OUTPUT_FILE)

        print(f"\nDone. Output file: {OUTPUT_FILE}\n")

    finally:
        if driver is not None:
            driver.quit()


if __name__ == "__main__":
    main()