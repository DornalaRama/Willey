import os
import re
import time
from datetime import datetime
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

ISSUE_URLS = ["https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/41",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/40",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/39",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/38",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/37",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/36",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/35",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/34",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/33",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/32",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/31",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/30",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/29",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/28",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/27",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/26",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/25",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/24",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/23",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/22",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/21",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/20",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/19",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/18",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/17",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/16",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/15",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/14",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/13",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/12",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/11",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/10",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/9",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/8",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/7",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/6",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/5",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/4",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/3",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/2",
"https://ijsr.internationaljournallabs.com/index.php/ijsr/issue/view/1",]

BASE_URL = "https://ijsr.internationaljournallabs.com"
OUTPUT_DIR = "output"
os.makedirs(OUTPUT_DIR, exist_ok=True)

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
csv_file = os.path.join(OUTPUT_DIR, f"ijsr_issues_64_to_43_{timestamp}.csv")
xlsx_file = os.path.join(OUTPUT_DIR, f"ijsr_issues_64_to_43_{timestamp}.xlsx")
processed_articles_file = os.path.join(OUTPUT_DIR, f"ijsr_issues_64_to_43_{timestamp}_processed_articles.txt")
processed_issues_file = os.path.join(OUTPUT_DIR, f"ijsr_issues_64_to_43_{timestamp}_processed_issues.txt")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

session = requests.Session()
session.headers.update(HEADERS)

all_rows = []

def get_soup(url, retries=3, delay=3):
    for attempt in range(1, retries + 1):
        try:
            r = session.get(url, timeout=30)
            r.raise_for_status()
            return BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            print(f"Error fetching {url} | attempt {attempt}/{retries} | {e}")
            if attempt < retries:
                time.sleep(delay)
            else:
                return None

def clean_text(text):
    return re.sub(r"\s+", " ", text).strip()

def extract_email(text):
    match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', text or "")
    return match.group(0) if match else ""

def save_outputs(rows):
    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(columns=[
            "issue_url", "issue_title", "article_title",
            "author_name", "email", "article_url"
        ])
    df.to_csv(csv_file, index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(xlsx_file, engine="openpyxl", mode="w") as writer:
        df.to_excel(writer, sheet_name="data", index=False)

def append_line(path, value):
    with open(path, "a", encoding="utf-8") as f:
        f.write(value + "\n")

def load_lines(path):
    if not os.path.exists(path):
        return set()
    with open(path, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())

def extract_article_links(issue_soup):
    links = []
    seen = set()

    for a in issue_soup.select(".title a"):
        href = a.get("href")
        if href:
            full_url = urljoin(BASE_URL, href)
            if "/article/view/" in full_url and full_url not in seen:
                seen.add(full_url)
                links.append(full_url)

    if not links:
        for a in issue_soup.select("h3 a, h4 a, .obj_article_summary h3 a"):
            href = a.get("href")
            if href:
                full_url = urljoin(BASE_URL, href)
                if "/article/view/" in full_url and full_url not in seen:
                    seen.add(full_url)
                    links.append(full_url)

    return links

def extract_issue_title(issue_soup):
    h1 = issue_soup.select_one("h1")
    return clean_text(h1.get_text(" ", strip=True)) if h1 else ""

def extract_authors_with_email(article_soup, issue_url, issue_title, article_url):
    rows = []

    title_tag = article_soup.select_one("h1.page_title")
    article_title = clean_text(title_tag.get_text(" ", strip=True)) if title_tag else ""

    authors = article_soup.select(".authors .author, .item.authors .author, .authors > li, .authors > .value > div")
    if authors:
        for author in authors:
            name_tag = author.select_one(".name")
            email_tag = author.select_one(".primary_contact")
            if name_tag and email_tag:
                author_name = clean_text(name_tag.get_text(" ", strip=True))
                email = extract_email(email_tag.get_text(" ", strip=True))
                if email:
                    rows.append({
                        "issue_url": issue_url,
                        "issue_title": issue_title,
                        "article_title": article_title,
                        "author_name": author_name,
                        "email": email,
                        "article_url": article_url
                    })

    if not rows:
        for name_tag in article_soup.select(".name"):
            parent = name_tag.parent
            if not parent:
                continue
            email_tag = parent.select_one(".primary_contact")
            if email_tag:
                author_name = clean_text(name_tag.get_text(" ", strip=True))
                email = extract_email(email_tag.get_text(" ", strip=True))
                if email:
                    rows.append({
                        "issue_url": issue_url,
                        "issue_title": issue_title,
                        "article_title": article_title,
                        "author_name": author_name,
                        "email": email,
                        "article_url": article_url
                    })

    if not rows:
        for block in article_soup.find_all(["div", "li", "section"]):
            name_tag = block.select_one(".name")
            email_tag = block.select_one(".primary_contact")
            if name_tag and email_tag:
                author_name = clean_text(name_tag.get_text(" ", strip=True))
                email = extract_email(email_tag.get_text(" ", strip=True))
                if email:
                    rows.append({
                        "issue_url": issue_url,
                        "issue_title": issue_title,
                        "article_title": article_title,
                        "author_name": author_name,
                        "email": email,
                        "article_url": article_url
                    })

    return rows

def main():
    global all_rows

    processed_articles = load_lines(processed_articles_file)
    processed_issues = load_lines(processed_issues_file)

    save_outputs(all_rows)

    for i, issue_url in enumerate(ISSUE_URLS, start=1):
        if issue_url in processed_issues:
            print(f"[{i}/{len(ISSUE_URLS)}] Skipping issue already processed: {issue_url}")
            continue

        print(f"[{i}/{len(ISSUE_URLS)}] Processing issue: {issue_url}")
        issue_soup = get_soup(issue_url)

        if not issue_soup:
            print(f"Failed to load issue page: {issue_url}")
            continue

        issue_title = extract_issue_title(issue_soup)
        article_links = extract_article_links(issue_soup)
        print(f"Found {len(article_links)} article links in issue")

        for j, article_url in enumerate(article_links, start=1):
            if article_url in processed_articles:
                print(f"  [{j}/{len(article_links)}] Skipping already processed article: {article_url}")
                continue

            print(f"  [{j}/{len(article_links)}] Processing article: {article_url}")
            article_soup = get_soup(article_url)

            if not article_soup:
                print(f"  Failed article: {article_url}")
                continue

            article_rows = extract_authors_with_email(
                article_soup=article_soup,
                issue_url=issue_url,
                issue_title=issue_title,
                article_url=article_url
            )

            if article_rows:
                all_rows.extend(article_rows)
                save_outputs(all_rows)
                print(f"  Saved {len(article_rows)} rows from article")
            else:
                save_outputs(all_rows)
                print("  No author email found in this article")

            append_line(processed_articles_file, article_url)
            time.sleep(1.5)

        append_line(processed_issues_file, issue_url)
        time.sleep(1.5)

    print("Done")
    print("CSV :", csv_file)
    print("XLSX:", xlsx_file)

if __name__ == "__main__":
    main()