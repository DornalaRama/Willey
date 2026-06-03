import requests
from bs4 import BeautifulSoup
import csv
import time
from urllib.parse import urljoin
import re

BASE_URL = "https://www.zgxjpg.com"
VOLUME_URL = "https://www.zgxjpg.com/CN/volumn/volumn_249.shtml"

session = requests.Session()
session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept-Language': 'en-US,en;q=0.8,zh-CN;q=0.5'
})

def extract_articles_from_volume():
    """Get all article URLs from the volume page."""
    try:
        resp = session.get(VOLUME_URL, timeout=15)
        resp.encoding = "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")

        articles = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "/CN/10.7657/XJPG" in href and a.get_text(strip=True):
                articles.append({
                    "url": urljoin(BASE_URL, href),
                    "title": a.get_text(strip=True)
                })

        seen = set()
        unique = []
        for art in articles:
            if art["url"] not in seen:
                seen.add(art["url"])
                unique.append(art)
        return unique
    except Exception as e:
        print("Error extracting articles:", e)
        return []

def extract_emails_from_article(article_url):
    """Extract unique email addresses from a single article page."""
    emails = set()
    try:
        resp = session.get(article_url, timeout=15)
        resp.encoding = "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")

        # 1) from mailto: links
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if href.startswith("mailto:"):
                raw = href.split("mailto:", 1)[1]
                raw = raw.split("?", 1)[0]  # remove subject/body
                for part in raw.split(","):
                    email = part.strip()
                    if re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", email):
                        emails.add(email)

        # 2) from plain text (backup, also deduped by the set)
        text = soup.get_text(" ", strip=True)
        for m in re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text):
            emails.add(m.strip())

        return sorted(emails)
    except Exception as e:
        print(f"Error extracting emails from {article_url}: {e}")
        return []

def extract_title_from_article(article_url):
    """Extract title specifically from <h3 class='abs-tit'>."""
    try:
        resp = session.get(article_url, timeout=15)
        resp.encoding = "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")

        # first choice: h3.abs-tit
        tag = soup.find("h3", class_="abs-tit")
        if tag and tag.get_text(strip=True):
            return tag.get_text(strip=True)

        # fallback: first h3
        tag = soup.find("h3")
        if tag and tag.get_text(strip=True):
            return tag.get_text(strip=True)

        return "N/A"
    except Exception as e:
        print(f"Error extracting title from {article_url}: {e}")
        return "N/A"

def scrape_all_articles():
    articles = extract_articles_from_volume()
    if not articles:
        print("No articles found")
        return []

    print(f"Found {len(articles)} articles")

    data = []
    for i, art in enumerate(articles, 1):
        print(f"[{i}/{len(articles)}] {art['title'][:60]}")

        title = extract_title_from_article(art["url"])
        if title == "N/A":
            title = art["title"]

        emails = extract_emails_from_article(art["url"])

        data.append({
            "Article Title": title,
            "Emails": "; ".join(emails) if emails else "N/A"
        })

        time.sleep(1)  # be polite to server

    return data

def save_to_csv(data, filename="articles_emails.csv"):
    if not data:
        print("No data to save")
        return
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["Article Title", "Emails"])
        writer.writeheader()
        writer.writerows(data)
    print(f"Saved {len(data)} rows to {filename}")

if __name__ == "__main__":
    rows = scrape_all_articles()
    if rows:
        save_to_csv(rows)
