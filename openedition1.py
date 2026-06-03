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


BASE_URLS = ["https://journals.openedition.org/filigrane/2430",]

OUTPUT_DIR = Path("openedition")
OUTPUT_CSV = OUTPUT_DIR / "openedition_authors_selenium.csv"


def normalize_space(text):
    return re.sub(r"\s+", " ", text or "").strip()


def convert_obfuscated_email(text):
    if not text:
        return None

    t = normalize_space(text)
    t = t.replace("[at]", "@").replace("(at)", "@").replace(" at ", " @ ")
    t = t.replace("[dot]", ".").replace("(dot)", ".").replace(" dot ", " . ")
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
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
    return webdriver.Chrome(options=options)


def get_article_links(driver, issue_url):
    driver.get(issue_url)
    wait = WebDriverWait(driver, 20)

    wait.until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, "div.title a[href]")))

    article_links = []
    seen = set()

    title_links = driver.find_elements(By.CSS_SELECTOR, "div.title a[href]")

    for link in title_links:
        href = (link.get_attribute("href") or "").strip()
        full_url = urljoin(issue_url, href)

        if not re.match(r"^https://journals\.openedition\.org/politics/\d+$", full_url):
            continue

        if full_url == issue_url or full_url in seen:
            continue

        seen.add(full_url)
        article_links.append(full_url)

    return article_links


def extract_title(driver):
    try:
        title_el = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "span.text"))
        )
        return normalize_space(title_el.text)
    except TimeoutException:
        return ""


def format_author_name(author_anchor):
    full_name = normalize_space(author_anchor.text)

    try:
        family_el = author_anchor.find_element(By.CSS_SELECTOR, "span.familyName")
        family_name = normalize_space(family_el.text)
    except NoSuchElementException:
        family_name = ""

    if family_name:
        given_name = normalize_space(full_name.replace(family_name, "", 1))
        final_name = normalize_space(f"{family_name} {given_name}")
        return final_name

    return full_name


def extract_authors(driver):
    rows = []
    wait = WebDriverWait(driver, 10)

    try:
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#authors")))
        time.sleep(1)
    except TimeoutException:
        return rows

    author_headers = driver.find_elements(By.CSS_SELECTOR, "#authors h3")

    for h3 in author_headers:
        name = None
        email = None

        try:
            author_anchor = h3.find_element(By.CSS_SELECTOR, "a")
            name = format_author_name(author_anchor)
        except NoSuchElementException:
            name = normalize_space(h3.text)

        try:
            container = h3.find_element(
                By.XPATH,
                "./following-sibling::*[self::div or self::p or self::ul or self::ol]"
            )
            description_blocks = [container]
        except NoSuchElementException:
            description_blocks = []

        if not description_blocks:
            try:
                parent = h3.find_element(By.XPATH, "./parent::*")
                description_blocks = parent.find_elements(By.CSS_SELECTOR, ".description")
            except Exception:
                description_blocks = []

        for desc in description_blocks:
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