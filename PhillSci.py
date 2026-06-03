import os
import re
import csv
import time
from datetime import datetime
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://philsci-archive.pitt.edu"
YEAR_URL = "https://philsci-archive.pitt.edu/view/year/2025.html"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

def create_run_folder():
    root_folder = "PhilSci"
    os.makedirs(root_folder, exist_ok=True)

    run_folder = os.path.join(
        root_folder,
        datetime.now().strftime("run_%Y%m%d_%H%M%S")
    )
    os.makedirs(run_folder, exist_ok=True)

    csv_path = os.path.join(run_folder, "philsci_2025_articles.csv")
    failed_path = os.path.join(run_folder, "failed_urls.csv")
    return run_folder, csv_path, failed_path

def get_soup(session, url, retries=3, delay=2):
    for attempt in range(retries):
        try:
            r = session.get(url, headers=HEADERS, timeout=30)
            r.raise_for_status()
            return BeautifulSoup(r.text, "html.parser")
        except Exception:
            if attempt < retries - 1:
                time.sleep(delay)
            else:
                raise

def normalize_article_url(href):
    href = href.strip()

    if re.fullmatch(r"https?://philsci-archive\.pitt\.edu/\d+/?", href):
        return href

    if re.fullmatch(r"/\d+/?", href):
        return urljoin(BASE_URL, href)

    return None

def extract_article_links(session):
    soup = get_soup(session, YEAR_URL)

    article_list = []
    seen = set()

    for a in soup.select("a[href]"):
        href = a.get("href", "").strip()
        title_text = a.get_text(" ", strip=True)

        article_url = normalize_article_url(href)

        if article_url and article_url not in seen:
            seen.add(article_url)
            article_list.append({
                "article_url": article_url,
                "listing_title": title_text
            })

    return article_list

def extract_creators_from_article_page(soup):
    names = []
    emails = []

    # Primary: direct selectors from item page
    for tag in soup.select("span.person_name"):
        name = tag.get_text(" ", strip=True)
        if name and name not in names:
            names.append(name)

    for a in soup.select('a[href^="mailto:"]'):
        email = a.get("href", "").replace("mailto:", "").strip()
        if email and email not in emails:
            emails.append(email)

    # Fallback: parse Creators row if needed
    if not names:
        for tr in soup.select("tr"):
            row_text = tr.get_text(" ", strip=True)
            if row_text.startswith("Creators:") or "Creators:" in row_text:
                for span in tr.select("span.person_name"):
                    name = span.get_text(" ", strip=True)
                    if name and name not in names:
                        names.append(name)

                for a in tr.select('a[href^="mailto:"]'):
                    email = a.get("href", "").replace("mailto:", "").strip()
                    if email and email not in emails:
                        emails.append(email)

    return names, emails

def extract_article_data(session, article_url, listing_title=""):
    soup = get_soup(session, article_url)

    title_tag = soup.select_one("h1.ep_tm_pagetitle")
    page_title = title_tag.get_text(" ", strip=True) if title_tag else ""

    title = page_title if page_title else listing_title

    names, emails = extract_creators_from_article_page(soup)

    rows = []
    max_len = max(len(names), len(emails), 1)

    for i in range(max_len):
        rows.append({
            "title": title,
            "name": names[i] if i < len(names) else "",
            "email": emails[i] if i < len(emails) else "",
            "article_url": article_url
        })

    return rows

def append_rows(csv_path, rows):
    file_exists = os.path.exists(csv_path)

    with open(csv_path, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["title", "name", "email", "article_url"]
        )
        if not file_exists:
            writer.writeheader()
        writer.writerows(rows)

def append_failed(failed_path, article_url, error_message):
    file_exists = os.path.exists(failed_path)

    with open(failed_path, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["article_url", "error"])
        if not file_exists:
            writer.writeheader()
        writer.writerow({
            "article_url": article_url,
            "error": error_message
        })

def main():
    run_folder, csv_path, failed_path = create_run_folder()
    print("Run folder:", run_folder)

    session = requests.Session()

    articles = extract_article_links(session)
    print("Article links found:", len(articles))

    for i, item in enumerate(articles, start=1):
        article_url = item["article_url"]
        listing_title = item["listing_title"]

        try:
            rows = extract_article_data(session, article_url, listing_title)
            append_rows(csv_path, rows)
            print(f"[{i}/{len(articles)}] Success -> {article_url}")
            time.sleep(1)
        except Exception as e:
            append_failed(failed_path, article_url, str(e))
            print(f"[{i}/{len(articles)}] Failed -> {article_url} | {e}")

    print("Done")
    print("CSV:", csv_path)
    print("Failed log:", failed_path)

if __name__ == "__main__":
    main()