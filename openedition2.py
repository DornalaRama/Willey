import csv
import re
import time
from pathlib import Path
from urllib.parse import urljoin

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException


BASE_URLS = ["https://journals.openedition.org/signata/5397",
"https://journals.openedition.org/signata/4990",
"https://journals.openedition.org/signata/4305",
"https://journals.openedition.org/signata/3438",
"https://journals.openedition.org/signata/2947",
"https://journals.openedition.org/signata/2606",]

OUTPUT_DIR = Path("openedition")
OUTPUT_CSV = OUTPUT_DIR / "openedition_authors_selenium.csv"


def normalize_space(text):
    return re.sub(r"\s+", " ", text or "").strip()


def convert_obfuscated_email(text):
    if not text:
        return None

    t = normalize_space(text)
    t = t.replace("[at]", "@").replace("(at)", "@").replace(" at ", "@")
    t = t.replace("[dot]", ".").replace("(dot)", ".").replace(" dot ", ".")
    t = re.sub(r"\s*@\s*", "@", t)
    t = re.sub(r"\s*\.\s*", ".", t)

    match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", t)
    return match.group(0) if match else None


def ensure_output():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["name", "email", "title", "article_url", "source_issue_url"])


def append_rows(rows):
    with OUTPUT_CSV.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerows(rows)


def build_driver():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
    return webdriver.Chrome(options=options)


def get_journal_slug(issue_url):
    m = re.match(r"^https://journals\.openedition\.org/([^/]+)/\d+$", issue_url)
    return m.group(1) if m else None


def get_article_links(driver, issue_url):
    driver.get(issue_url)
    wait = WebDriverWait(driver, 20)

    wait.until(
        EC.presence_of_all_elements_located((By.CSS_SELECTOR, "div.title a[href]"))
    )

    journal_slug = get_journal_slug(issue_url)
    article_links = []
    seen = set()

    title_links = driver.find_elements(By.CSS_SELECTOR, "div.title a[href]")

    for link in title_links:
        href = (link.get_attribute("href") or "").strip()
        full_url = urljoin(issue_url, href)

        if not full_url:
            continue

        if "/pdf/" in full_url or "/epub/" in full_url:
            continue

        pattern = rf"^https://journals\.openedition\.org/{re.escape(journal_slug)}/\d+$"
        if not re.match(pattern, full_url):
            continue

        if full_url == issue_url:
            continue

        title_text = normalize_space(link.text)
        if not title_text:
            continue

        if full_url not in seen:
            seen.add(full_url)
            article_links.append(full_url)

    return article_links


def extract_title(driver):
    selectors = [
        "meta[name='dc.title']",
        "meta[property='og:title']",
        "span.text",
        "h1",
    ]

    for selector in selectors:
        try:
            el = driver.find_element(By.CSS_SELECTOR, selector)
            if el.tag_name.lower() == "meta":
                value = normalize_space(el.get_attribute("content"))
            else:
                value = normalize_space(el.text)

            if value:
                return value
        except NoSuchElementException:
            pass

    return ""


def extract_authors(driver):
    rows = []
    wait = WebDriverWait(driver, 10)

    try:
        about_link = wait.until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, '#shortcuts a[href="#authors"]'))
        )
        driver.execute_script("arguments[0].click();", about_link)
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#authors")))
        time.sleep(1)
    except TimeoutException:
        return rows

    author_headers = driver.find_elements(By.CSS_SELECTOR, "#authors h3")

    for h3 in author_headers:
        name = normalize_space(h3.text)
        if not name:
            continue

        email = None

        try:
            container = h3.find_element(
                By.XPATH,
                "./ancestor::*[.//*[contains(@class,'description')]][1]"
            )
            descriptions = container.find_elements(By.CSS_SELECTOR, ".description")
        except NoSuchElementException:
            descriptions = []

        for desc in descriptions:
            email = convert_obfuscated_email(desc.text)
            if email:
                break

        if name and email:
            rows.append((name, email))

    unique_rows = []
    seen = set()
    for row in rows:
        if row not in seen:
            seen.add(row)
            unique_rows.append(row)

    return unique_rows


def scrape():
    ensure_output()
    driver = build_driver()
    global_seen_records = set()

    try:
        for issue_idx, issue_url in enumerate(BASE_URLS, start=1):
            try:
                print(f"\n=== [{issue_idx}/{len(BASE_URLS)}] Issue: {issue_url} ===")
                article_links = get_article_links(driver, issue_url)
                print(f"Found {len(article_links)} article links")

                for idx, article_url in enumerate(article_links, start=1):
                    try:
                        print(f"[{idx}/{len(article_links)}] Opening: {article_url}")
                        driver.get(article_url)

                        WebDriverWait(driver, 20).until(
                            EC.presence_of_element_located((By.TAG_NAME, "body"))
                        )

                        title = extract_title(driver)
                        author_rows = extract_authors(driver)

                        rows_to_save = []
                        for name, email in author_rows:
                            record = (name, email, title, article_url, issue_url)
                            if record not in global_seen_records:
                                global_seen_records.add(record)
                                rows_to_save.append(list(record))

                        if rows_to_save:
                            append_rows(rows_to_save)
                            print(f"Saved {len(rows_to_save)} row(s)")
                        else:
                            print("No author emails found")

                        time.sleep(1)

                    except Exception as e:
                        print(f"Error in {article_url}: {e}")

            except Exception as e:
                print(f"Error in issue {issue_url}: {e}")

    finally:
        driver.quit()


if __name__ == "__main__":
    scrape()