import os
import re
import csv
import time
from datetime import datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


BASE_URL = "https://www.lyellcollection.org"
ISSUE_URL = "https://www.lyellcollection.org/toc/geoenergy/3/1"

ROOT_FOLDER = "geologicalsocietly"
RUN_FOLDER = os.path.join(ROOT_FOLDER, datetime.now().strftime("run_%Y%m%d_%H%M%S"))
os.makedirs(RUN_FOLDER, exist_ok=True)

CSV_FILE = os.path.join(RUN_FOLDER, "lyell_geoenergy_authors_with_email.csv")
FAILED_FILE = os.path.join(RUN_FOLDER, "failed_urls.txt")


def clean_text(text):
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def extract_emails(text):
    if not text:
        return []
    return list(dict.fromkeys(re.findall(r'[\w\.-]+@[\w\.-]+\.\w+', text)))


def start_driver():
    chrome_options = Options()
    chrome_options.add_argument("--start-maximized")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_argument("--disable-infobars")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument(
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )

    driver = webdriver.Chrome(options=chrome_options)
    driver.set_page_load_timeout(60)
    return driver


def get_soup(driver, url, wait_css=None, sleep_time=3):
    driver.get(url)

    if wait_css:
        WebDriverWait(driver, 30).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, wait_css))
        )

    time.sleep(sleep_time)
    html = driver.page_source
    return BeautifulSoup(html, "html.parser")


def extract_article_links(driver, issue_url):
    soup = get_soup(driver, issue_url, wait_css="div.issue-item__title a[href]", sleep_time=4)

    article_links = set()

    for a in soup.select("div.issue-item__title a[href]"):
        href = a.get("href", "").strip()
        if not href:
            continue

        full_url = urljoin(BASE_URL, href)

        if "/doi/" in full_url:
            doi = re.sub(r"^.*?/doi(?:/full|/abs|/reader|/pdf)?/", "", full_url)
            article_links.add(f"{BASE_URL}/doi/full/{doi}")

    if not article_links:
        for a in soup.select('a[href*="/doi/"]'):
            href = a.get("href", "").strip()
            if not href:
                continue
            full_url = urljoin(BASE_URL, href)
            if "/doi/" in full_url:
                doi = re.sub(r"^.*?/doi(?:/full|/abs|/reader|/pdf)?/", "", full_url)
                article_links.add(f"{BASE_URL}/doi/full/{doi}")

    return sorted(article_links)


def extract_article_data(driver, article_url):
    soup = get_soup(driver, article_url, wait_css='h1[property="name"]', sleep_time=3)

    title_tag = soup.select_one('h1[property="name"]')
    article_title = clean_text(title_tag.get_text(" ", strip=True)) if title_tag else ""

    rows = []

    author_spans = soup.select("span.authors")

    for author_span in author_spans:
        given = author_span.select_one('[property="givenName"]')
        family = author_span.select_one('[property="familyName"]')

        if given or family:
            given_name = clean_text(given.get_text(" ", strip=True)) if given else ""
            family_name = clean_text(family.get_text(" ", strip=True)) if family else ""
            author_name = clean_text(f"{given_name} {family_name}")
        else:
            author_name = clean_text(author_span.get_text(" ", strip=True))

        emails = set()

        for a in author_span.select('a[href^="mailto:"]'):
            email = a.get("href", "").replace("mailto:", "").strip()
            if email:
                emails.add(email)

        for email in extract_emails(author_span.get_text(" ", strip=True)):
            emails.add(email)

        parent = author_span.parent
        if parent:
            for a in parent.select('a[href^="mailto:"]'):
                email = a.get("href", "").replace("mailto:", "").strip()
                if email:
                    emails.add(email)

            for email in extract_emails(parent.get_text(" ", strip=True)):
                emails.add(email)

        for email in emails:
            rows.append({
                "article_url": article_url,
                "article_title": article_title,
                "author_name": author_name,
                "email": email
            })

    if not rows:
        full_text = soup.get_text(" ", strip=True)
        page_emails = extract_emails(full_text)

        for email in page_emails:
            rows.append({
                "article_url": article_url,
                "article_title": article_title,
                "author_name": "",
                "email": email
            })

    return rows


def save_csv(rows, csv_file):
    seen = set()
    final_rows = []

    for row in rows:
        key = (
            row["article_url"],
            row["article_title"],
            row["author_name"],
            row["email"]
        )
        if key not in seen:
            seen.add(key)
            final_rows.append(row)

    with open(csv_file, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["article_url", "article_title", "author_name", "email"]
        )
        writer.writeheader()
        writer.writerows(final_rows)

    return len(final_rows)


def main():
    driver = start_driver()
    all_rows = []
    failed_urls = []

    try:
        article_links = extract_article_links(driver, ISSUE_URL)
        print(f"Found {len(article_links)} article links")

        for i, article_url in enumerate(article_links, start=1):
            try:
                print(f"[{i}/{len(article_links)}] Processing: {article_url}")
                rows = extract_article_data(driver, article_url)
                all_rows.extend(rows)
                time.sleep(2)
            except Exception as e:
                print(f"Error on article {article_url}: {e}")
                failed_urls.append(article_url)

        total = save_csv(all_rows, CSV_FILE)

        with open(FAILED_FILE, "w", encoding="utf-8") as f:
            for url in failed_urls:
                f.write(url + "\n")

        print(f"Saved CSV: {CSV_FILE}")
        print(f"Saved failed URLs: {FAILED_FILE}")
        print(f"Total extracted rows: {total}")

    finally:
        driver.quit()


if __name__ == "__main__":
    main()