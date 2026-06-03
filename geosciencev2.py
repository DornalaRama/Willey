import csv
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

from seleniumbase import Driver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


ISSUE_URLS = ["https://pubs.geoscienceworld.org/eeg/issue/31/1",]

OUTPUT_DIR = Path("geoscience")
BASE_URL = "https://pubs.geoscienceworld.org"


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


def make_absolute_url(href):
    if not href:
        return ""
    return urljoin(BASE_URL, href.strip())


def is_article_url(url):
    if not url:
        return False

    url = url.split("?")[0].strip().lower()

    if "/article-pdf/" in url:
        return False

    if "/article/" not in url:
        return False

    return True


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
    selectors = [
        "div.al-article-items h3.item-title a",
        "h3.customLink.item-title a",
        "a[href*='/article/']",
        "a[href*='View article']",
    ]

    WebDriverWait(driver, timeout).until(
        lambda d: any(d.find_elements(By.CSS_SELECTOR, sel) for sel in selectors)
    )


def wait_for_article_page(driver, timeout=90):
    selectors = [
        "h1.wi-article-title.article-title-main",
        "h1.article-title-main",
        "h1.wi-article-title",
        "div.wi-article-title",
        "div.article-title-main",
        "main h1",
        "h1",
        "a.js-expand-collapse-metadata.author-expand-collapse-metadata",
        "div.author-info-wrap",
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

        current_url = (driver.current_url or "").lower()
        if "/article/" in current_url:
            for sel in selectors:
                try:
                    els = driver.find_elements(By.CSS_SELECTOR, sel)
                    if els:
                        txt = clean_text(els[0].text)
                        if txt or sel in [
                            "a.js-expand-collapse-metadata.author-expand-collapse-metadata",
                            "div.author-info-wrap",
                        ]:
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
                ok = wait_for_article_page(driver, timeout=90)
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
            "a.js-expand-collapse-metadata.author-expand-collapse-metadata, a.js-expand-collapse-metadata"
        )

        for btn in buttons:
            try:
                text = clean_text(btn.text).lower()
                if "author and article information" in text:
                    driver.execute_script("arguments[0].click();", btn)
                    time.sleep(2.5)
                    return True
            except Exception:
                pass
    except Exception:
        pass

    return False


# ---------------------------------------------------
# Get Article Links
# ---------------------------------------------------

def get_article_links(driver):
    links = []

    selectors = [
        "div.al-article-items h3.item-title a",
        "h3.customLink.item-title a",
        "a[href*='/article/']",
    ]

    for selector in selectors:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, selector)
            for el in elements:
                try:
                    href = el.get_attribute("href") or ""
                    text = clean_text(el.text)

                    if not href:
                        continue

                    href = make_absolute_url(href).split("?")[0]

                    if not is_article_url(href):
                        continue

                    if text:
                        links.append(href)
                except Exception:
                    pass
        except Exception:
            pass

    # Fallback: specifically capture "View article" links
    try:
        view_links = driver.find_elements(By.XPATH, "//a[contains(., 'View article')]")
        for el in view_links:
            try:
                href = el.get_attribute("href") or ""
                href = make_absolute_url(href).split("?")[0]
                if is_article_url(href):
                    links.append(href)
            except Exception:
                pass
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
        "div.wi-article-title h1",
        "main h1",
        "h1"
    ]

    for sel in selectors:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, sel)
            if elements:
                title = clean_text(elements[0].text)
                if title and len(title) > 3:
                    return title
        except Exception:
            pass

    return ""


# ---------------------------------------------------
# Extract Corresponding Author + Email
# ---------------------------------------------------

def extract_author_email_pairs(driver):
    pairs = []
    seen = set()

    author_blocks = driver.find_elements(By.CSS_SELECTOR, "div.author-info-wrap")

    for block in author_blocks:
        try:
            try:
                name_el = block.find_element(By.CSS_SELECTOR, "span.author-full-name")
                raw_name = clean_text(name_el.text)
                name = re.sub(r"\s*\*\s*$", "", raw_name).strip()
            except Exception:
                continue

            if not name:
                continue

            has_corresponding_star = False
            try:
                star_elems = block.find_elements(
                    By.CSS_SELECTOR,
                    "span.author-full-name a.link.link-ref.link-reveal.xref-corresp, "
                    "span.author-full-name a.link-ref.link-reveal.xref-corresp"
                )
                for star in star_elems:
                    star_text = clean_text(star.text)
                    if "*" in star_text:
                        has_corresponding_star = True
                        break
            except Exception:
                pass

            if not has_corresponding_star:
                continue

            emails = []
            try:
                mail_elements = block.find_elements(By.CSS_SELECTOR, "a[href^='mailto:']")
                for mail_el in mail_elements:
                    href = (mail_el.get_attribute("href") or "").strip()
                    email = re.sub(r"^mailto:", "", href, flags=re.I).strip()
                    if email:
                        emails.append(email)
            except Exception:
                pass

            emails = unique_preserve_order(emails)

            if has_corresponding_star and emails:
                for email in emails:
                    key = (name, email)
                    if key not in seen:
                        seen.add(key)
                        pairs.append((name, email))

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
        return driver, []

    title = extract_title(driver)
    expand_author_info(driver)
    pairs = extract_author_email_pairs(driver)

    rows = []
    for name, email in pairs:
        rows.append({
            "issue_url": issue_url,
            "article_title": title,
            "author_name": name,
            "email": email,
            "article_url": url
        })

    return driver, rows


# ---------------------------------------------------
# CSV Helpers
# ---------------------------------------------------

def create_output_file():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return OUTPUT_DIR / f"geoscience_interpretation_corresponding_authors_{timestamp}.csv"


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

                    if rows:
                        write_rows_immediately(csv_file, writer, rows)
                        print(f"Saved {len(rows)} row(s) immediately.")
                    else:
                        print("No corresponding author with email found.")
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