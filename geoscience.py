import csv
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path

from seleniumbase import Driver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


ISSUE_URLS = ["https://pubs.geoscienceworld.org/interpretation/issue/13/1",
"https://pubs.geoscienceworld.org/interpretation/issue/13/2",
"https://pubs.geoscienceworld.org/interpretation/issue/13/3",
"https://pubs.geoscienceworld.org/interpretation/issue/13/4",
"https://pubs.geoscienceworld.org/interpretation/issue/12/1",
"https://pubs.geoscienceworld.org/interpretation/issue/12/2",
"https://pubs.geoscienceworld.org/interpretation/issue/12/3",
"https://pubs.geoscienceworld.org/interpretation/issue/12/4",
"https://pubs.geoscienceworld.org/interpretation/issue/11/1",
"https://pubs.geoscienceworld.org/interpretation/issue/11/2",
"https://pubs.geoscienceworld.org/interpretation/issue/11/3",
"https://pubs.geoscienceworld.org/interpretation/issue/11/4",
"https://pubs.geoscienceworld.org/interpretation/issue/10/1",
"https://pubs.geoscienceworld.org/interpretation/issue/10/2",
"https://pubs.geoscienceworld.org/interpretation/issue/10/3",
"https://pubs.geoscienceworld.org/interpretation/issue/10/4",
"https://pubs.geoscienceworld.org/interpretation/issue/9/1",
"https://pubs.geoscienceworld.org/interpretation/issue/9/2",
"https://pubs.geoscienceworld.org/interpretation/issue/9/3",
"https://pubs.geoscienceworld.org/interpretation/issue/9/4",
"https://pubs.geoscienceworld.org/interpretation/issue/8/1",
"https://pubs.geoscienceworld.org/interpretation/issue/8/2",
"https://pubs.geoscienceworld.org/interpretation/issue/8/3",
"https://pubs.geoscienceworld.org/interpretation/issue/8/4",]

OUTPUT_DIR = Path("geoscience")


# ---------------------------------------------------
# Utility Functions
# ---------------------------------------------------

def clean_text(text):
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def unique_preserve_order(items):
    seen = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def human_pause(a=2, b=5):
    time.sleep(random.uniform(a, b))


# ---------------------------------------------------
# Setup Driver
# ---------------------------------------------------

def setup_driver():
    driver = Driver(
        uc=True,
        headless=False
    )
    driver.maximize_window()
    return driver


# ---------------------------------------------------
# Manual verification helper
# ---------------------------------------------------

def is_governor_page(driver):
    try:
        current_url = (driver.current_url or "").lower()
        page_source = (driver.page_source or "").lower()

        return (
            "/crawlprevention/" in current_url
            or "unusual traffic" in page_source
            or "i'm not a robot" in page_source
            or "take me to my content" in page_source
            or "checking your browser" in page_source
            or "cf-challenge" in page_source
        )
    except Exception:
        return False


def wait_for_manual_verification(driver, timeout=300):
    print("\nManual verification required.")
    print("1. Solve the CAPTCHA / reCAPTCHA")
    print("2. Click 'Take me to my Content'")
    print("3. Wait until the real page loads")
    print("4. Script will continue automatically\n")

    end_time = time.time() + timeout

    while time.time() < end_time:
        try:
            if not is_governor_page(driver):
                return True
        except Exception:
            pass
        time.sleep(2)

    return False


# ---------------------------------------------------
# Wait Helpers
# ---------------------------------------------------

def wait_for_issue_page(driver, timeout=120):
    WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located(
            (By.CSS_SELECTOR, "a[href*='/seg/interpretation/article/']")
        )
    )


def wait_for_article_page(driver, timeout=90):
    selectors = [
        "h1.wi-article-title.article-title-main",
        "h1.article-title-main",
        "h1.wi-article-title",
        "h1",
    ]

    end_time = time.time() + timeout
    while time.time() < end_time:
        try:
            if is_governor_page(driver):
                ok = wait_for_manual_verification(driver, timeout=300)
                if not ok:
                    return False
        except Exception:
            pass

        for sel in selectors:
            try:
                els = driver.find_elements(By.CSS_SELECTOR, sel)
                if els:
                    txt = clean_text(els[0].text)
                    if txt and len(txt) > 5:
                        return True
            except Exception:
                pass

        page_source = (driver.page_source or "").lower()
        if "checking your browser" in page_source or "cf-challenge" in page_source:
            human_pause(2, 4)
        else:
            human_pause(1, 2)

    return False


def open_url_with_cf_retry(driver, url, wait_type="issue", retries=3):
    for attempt in range(1, retries + 1):
        try:
            print(f"Opening URL (attempt {attempt}/{retries}): {url}")
            driver.uc_open_with_reconnect(url, reconnect_time=1.5)

            if is_governor_page(driver):
                ok = wait_for_manual_verification(driver, timeout=300)
                if not ok:
                    raise Exception("Manual verification not completed in time")

            if wait_type == "issue":
                wait_for_issue_page(driver, timeout=90)
            else:
                ok = wait_for_article_page(driver, timeout=60)
                if not ok:
                    raise Exception("Article page did not stabilize")

            return driver, True

        except Exception as e:
            print(f"Attempt {attempt}/{retries} failed for {url}: {e}")

            try:
                driver.quit()
            except Exception:
                pass

            human_pause(3, 5)
            driver = setup_driver()

    return driver, False


# ---------------------------------------------------
# Expand Author Metadata
# ---------------------------------------------------

def expand_author_info(driver):
    try:
        buttons = driver.find_elements(
            By.CSS_SELECTOR,
            "a.js-expand-collapse-metadata.author-expand-collapse-metadata"
        )

        for btn in buttons:
            try:
                text = clean_text(btn.text).lower()
                if "author and article information" in text:
                    driver.execute_script("arguments[0].click();", btn)
                    time.sleep(1.5)
                    return
            except Exception:
                pass
    except Exception:
        pass


# ---------------------------------------------------
# Get Article Links
# ---------------------------------------------------

def get_article_links(driver):
    links = []

    elements = driver.find_elements(
        By.CSS_SELECTOR,
        "a[href*='/seg/interpretation/article/']"
    )

    for el in elements:
        try:
            href = el.get_attribute("href")
            text = clean_text(el.text).lower()

            if not href:
                continue

            href = href.split("?")[0]

            if "/seg/interpretation/article/" not in href:
                continue

            if "/article-pdf/" in href:
                continue

            if "/doi/" in href:
                continue

            if text and "view article" in text:
                links.append(href)
            elif re.search(r"/article/\d+/\d+/[A-Z]?\d+/", href):
                links.append(href)

        except Exception:
            pass

    return unique_preserve_order(links)


# ---------------------------------------------------
# Extract Title
# ---------------------------------------------------

def extract_title(driver):
    selectors = [
        "h1.wi-article-title.article-title-main",
        "h1.article-title-main",
        "h1.wi-article-title",
        "h1"
    ]

    for sel in selectors:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, sel)
            if elements:
                title = clean_text(elements[0].text)
                if title:
                    return title
        except Exception:
            pass

    return ""


# ---------------------------------------------------
# Extract Author + Email
# ---------------------------------------------------

def extract_author_email_pairs(driver):
    pairs = []
    seen = set()

    author_blocks = driver.find_elements(By.CSS_SELECTOR, "div.author-info-wrap")

    for block in author_blocks:
        try:
            name = ""
            emails = []

            try:
                name_el = block.find_element(By.CSS_SELECTOR, "span.author-full-name")
                name = clean_text(name_el.text)
            except Exception:
                pass

            try:
                mail_elements = block.find_elements(By.CSS_SELECTOR, "a[href^='mailto:']")
                for mail_el in mail_elements:
                    href = mail_el.get_attribute("href") or ""
                    email = href.replace("mailto:", "").strip()
                    if email:
                        emails.append(email)
            except Exception:
                pass

            if emails:
                for email in emails:
                    key = (name, email)
                    if key not in seen:
                        seen.add(key)
                        pairs.append((name, email))
            else:
                if name:
                    key = (name, "")
                    if key not in seen:
                        seen.add(key)
                        pairs.append((name, ""))

        except Exception:
            pass

    return pairs


# ---------------------------------------------------
# Scrape Single Article
# ---------------------------------------------------

def scrape_article(driver, url, issue_url):
    print(f"\nOpening article: {url}")

    driver, opened = open_url_with_cf_retry(driver, url, wait_type="article", retries=3)
    if not opened:
        print("Could not open article after retries")
        return driver, [{
            "issue_url": issue_url,
            "article_title": "",
            "author_name": "",
            "email": "",
            "article_url": url
        }]

    title = extract_title(driver)
    expand_author_info(driver)
    pairs = extract_author_email_pairs(driver)

    rows = []
    if pairs:
        for name, email in pairs:
            rows.append({
                "issue_url": issue_url,
                "article_title": title,
                "author_name": name,
                "email": email,
                "article_url": url
            })
    else:
        rows.append({
            "issue_url": issue_url,
            "article_title": title,
            "author_name": "",
            "email": "",
            "article_url": url
        })

    return driver, rows


# ---------------------------------------------------
# CSV Helpers
# ---------------------------------------------------

def create_output_file():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return OUTPUT_DIR / f"geoscience_interpretation_13_1_{timestamp}.csv"


def open_csv_writer(file_path):
    is_new = not file_path.exists() or file_path.stat().st_size == 0

    f = open(file_path, "a", newline="", encoding="utf-8-sig")
    writer = csv.DictWriter(
        f,
        fieldnames=[
            "issue_url",
            "article_title",
            "author_name",
            "email",
            "article_url"
        ]
    )

    if is_new:
        writer.writeheader()
        f.flush()
        os.fsync(f.fileno())

    return f, writer


def write_rows_immediately(f, writer, rows):
    for row in rows:
        writer.writerow(row)
        f.flush()
        os.fsync(f.fileno())


# ---------------------------------------------------
# MAIN
# ---------------------------------------------------

def main():
    driver = setup_driver()
    output_file = create_output_file()
    csv_file, writer = open_csv_writer(output_file)

    try:
        print(f"\nSaving incrementally to: {output_file}")

        for issue_index, issue_url in enumerate(ISSUE_URLS, start=1):
            print("\n" + "=" * 80)
            print(f"Issue {issue_index}/{len(ISSUE_URLS)}: {issue_url}")
            print("=" * 80)

            driver, ok = open_url_with_cf_retry(driver, issue_url, wait_type="issue", retries=3)
            if not ok:
                print(f"Skipping issue due to open failure: {issue_url}")
                continue

            article_links = get_article_links(driver)
            print(f"Found {len(article_links)} article links in this issue")

            for idx, link in enumerate(article_links[:5], start=1):
                print(f"Sample link {idx}: {link}")

            if not article_links:
                continue

            for i, link in enumerate(article_links, start=1):
                print(f"\n[{i}/{len(article_links)}] {link}")
                try:
                    driver, rows = scrape_article(driver, link, issue_url)
                    write_rows_immediately(csv_file, writer, rows)
                    print(f"Saved {len(rows)} row(s) immediately.")
                except Exception as e:
                    print(f"Error scraping {link}: {e}")

    finally:
        try:
            csv_file.flush()
            os.fsync(csv_file.fileno())
            csv_file.close()
        except Exception:
            pass

        try:
            driver.quit()
        except Exception:
            pass

    print(f"\nCompleted. CSV saved at: {output_file}")


# ---------------------------------------------------
# RUN
# ---------------------------------------------------

if __name__ == "__main__":
    main()