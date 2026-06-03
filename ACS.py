import time
import csv
import re
from urllib.parse import urljoin
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options

BASE_URL = "https://pubs.acs.org"
EMAIL_RE = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")

ISSUE_URLS = ["https://pubs.acs.org/toc/enfuem/40/14",
"https://pubs.acs.org/toc/enfuem/40/15",
"https://pubs.acs.org/toc/enfuem/40/16",
"https://pubs.acs.org/toc/enfuem/40/17",
"https://pubs.acs.org/toc/enfuem/40/18",
"https://pubs.acs.org/toc/enfuem/40/19",
"https://pubs.acs.org/toc/enfuem/40/20",
"https://pubs.acs.org/toc/enfuem/40/21",]

# folder where each run will save its CSV
OUTPUT_FOLDER = "output_enfuem_40_issues"  # create this folder once manually or via code

def create_driver():
    chrome_opts = Options()
    chrome_opts.add_experimental_option("detach", True)
    chrome_opts.add_argument("--start-maximized")
    chrome_opts.add_argument('--disable-blink-features=AutomationControlled')
    chrome_opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_opts.add_experimental_option('useAutomationExtension', False)
    chrome_opts.add_argument("--disable-extensions")
    driver = webdriver.Chrome(options=chrome_opts)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    return driver

def get_article_links(driver, issue_url):
    print(f"\n🔄 Loading issue page: {issue_url}")
    driver.get(issue_url)
    time.sleep(15)

    WebDriverWait(driver, 20).until(
        EC.presence_of_all_elements_located(
            (By.CSS_SELECTOR, "span.hlFld-Title h3.issue-item_title a")
        )
    )

    links = []
    for a in driver.find_elements(By.CSS_SELECTOR, "span.hlFld-Title h3.issue-item_title a"):
        href = a.get_attribute("href") or a.get_attribute("data-url") or a.get_attribute("data-href")
        if href:
            if href.startswith("/"):
                href = urljoin(BASE_URL, href)
            links.append(href)

    links = list(dict.fromkeys(links))
    print(f"✅ Found {len(links)} article links")
    return links

def extract_article_data(driver, url):
    print(f"📄 Processing: {url}")
    driver.get(url)
    time.sleep(10)

    title = ""
    emails = set()
    authors = []

    # Title
    try:
        title_elem = WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "h1.article_header-title span.hlFld-Title"))
        )
        title = title_elem.text.strip()
        print(f"✅ Title: {title[:60]}...")
    except Exception:
        title = driver.title or "No title"

    # Authors (from the byline)
    try:
        # ACS usually has authors in this container
        author_elems = driver.find_elements(By.CSS_SELECTOR, "div.article_header-author a[title='Author Profile'], div.article_header-author span.loa__author-name")
        if not author_elems:
            # fallback: any author name links inside author block
            author_elems = driver.find_elements(By.CSS_SELECTOR, "div.article_header-author a")
        for a in author_elems:
            name = a.text.strip()
            if name:
                authors.append(name)
        authors = list(dict.fromkeys(authors))
    except Exception as e:
        print(f"❌ Author extraction error: {e}")

    # Emails (exclude ACS generic)
    try:
        corresp_links = driver.find_elements(By.CSS_SELECTOR, "span.conrtib-corresp a[href^='mailto:']")
        for a in corresp_links:
            email = a.get_attribute("href").replace("mailto:", "").strip()
            if "acs_pubs_assist" not in email.lower():
                emails.add(email)

        all_links = driver.find_elements(By.CSS_SELECTOR, "a[href^='mailto:']")
        for a in all_links:
            email = a.get_attribute("href").replace("mailto:", "").strip()
            if "acs_pubs_assist" not in email.lower():
                emails.add(email)
    except Exception as e:
        print(f"❌ Email extraction error: {e}")

    print(f"📧 Emails found: {list(emails)}")
    print(f"👤 Authors: {authors}")

    return {
        "article_url": url,
        "article_title": title,
        "authors": "; ".join(authors) if authors else "",
        "emails": "; ".join(sorted(emails)) if emails else "",
    }

def scrape_issue(driver, issue_url):
    # derive issue id (e.g., enfuem_40_8) for filename
    parts = issue_url.rstrip("/").split("/")
    volume = parts[-2]
    issue = parts[-1]
    issue_code = f"enfuem_{volume}_{issue}"  # enfuem_40_8
    output_csv = f"{OUTPUT_FOLDER}/{issue_code}_titles_authors_emails.csv"

    article_links = get_article_links(driver, issue_url)

    rows = []
    for i, url in enumerate(article_links, 1):
        print(f"\n{'='*80}")
        print(f"ISSUE {volume}/{issue} - ARTICLE {i}/{len(article_links)}")
        print('='*80)

        data = extract_article_data(driver, url)
        rows.append(data)
        time.sleep(8)

        # incremental save after each article, so each run is immediately saved
        with open(output_csv, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["article_url", "article_title", "authors", "emails"],
            )
            writer.writeheader()
            writer.writerows(rows)
        print(f"💾 Incremental save: {len(rows)} rows -> {output_csv}")

    print(f"\n🎉 FINISHED ISSUE {volume}/{issue}: {len(rows)} records saved to {output_csv}")

def main():
    import os
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)

    driver = None
    try:
        print("🚀 ACS Scraper - TITLES, AUTHORS & EMAILS")
        driver = create_driver()

        # run one issue per execution if you wish; here: loop all four
        for issue_url in ISSUE_URLS:
            scrape_issue(driver, issue_url)

        print("\n✅ All requested issues processed.")
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
    finally:
        print("\nBrowser stays open for debugging!")
        input("Press Enter to close script...")

if __name__ == "__main__":
    main()
