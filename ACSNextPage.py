import time
import csv
import re
from urllib.parse import urljoin

import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

ISSUE_URL = "https://pubs.acs.org/toc/enfuem/39/50"
BASE_URL = "https://pubs.acs.org"
OUTPUT_CSV = "enfuem_39_14_titles_emails.csv"

EMAIL_RE = re.compile(r"[\\w\\.-]+@[\\w\\.-]+\\.\\w+")


def create_driver():
    options = uc.ChromeOptions()

    # Run like a desktop browser (non-headless is safer vs Cloudflare)
    # If you really want headless, uncomment the next line, but it may get blocked more.
    # options.add_argument("--headless=new")

    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )

    driver = uc.Chrome(options=options)
    return driver


def get_all_issue_article_links(driver):
    driver.get(ISSUE_URL)
    time.sleep(10)

    all_links = []

    while True:
        # Wait for article list to be present
        WebDriverWait(driver, 30).until(
            EC.presence_of_all_elements_located(
                (By.CSS_SELECTOR, "span.hlFld-Title h3.issue-item_title a")
            )
        )

        # Collect article links on this page
        for a in driver.find_elements(
            By.CSS_SELECTOR, "span.hlFld-Title h3.issue-item_title a"
        ):
            href = (
                a.get_attribute("href")
                or a.get_attribute("data-url")
                or a.get_attribute("data-href")
            )
            if href:
                if href.startswith("/"):
                    href = urljoin(BASE_URL, href)
                all_links.append(href)

        # Deduplicate
        all_links = list(dict.fromkeys(all_links))

        # Try to click Next (Cloudflare may intervene here)
        try:
            next_btn = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable(
                    (By.CSS_SELECTOR, "a.niHeader_about-next.icon-angle-right")
                )
            )
            href = next_btn.get_attribute("href")
            if not href:
                break

            next_btn.click()
            time.sleep(10)  # give Cloudflare / page time to settle

            # Optional: detect if we are stuck on a Cloudflare page by title/URL text
            page_title = driver.title.lower()
            if "just a moment" in page_title or "cloudflare" in page_title:
                # At this point you would need proxies / challenge solving to continue
                break

        except Exception:
            # No Next button or not clickable => last page reached
            break

    return all_links


def extract_article_data(driver, url):
    driver.get(url)
    time.sleep(15)

    title = ""
    emails = set()

    # Title
    try:
        title_elem = WebDriverWait(driver, 20).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "h1.article_header-title span.hlFld-Title")
            )
        )
        title = title_elem.text.strip()
    except Exception:
        title = driver.title or "No title"

    # Emails (exclude ACS support)
    try:
        corresp_links = driver.find_elements(
            By.CSS_SELECTOR, "span.conrtib-corresp a[href^='mailto:']"
        )
        for a in corresp_links:
            email = a.get_attribute("href").replace("mailto:", "").strip()
            if "acs_pubs_assist" not in email.lower():
                emails.add(email)

        all_links = driver.find_elements(By.CSS_SELECTOR, "a[href^='mailto:']")
        for a in all_links:
            email = a.get_attribute("href").replace("mailto:", "").strip()
            if "acs_pubs_assist" not in email.lower():
                emails.add(email)
    except Exception:
        pass

    return {
        "article_url": url,
        "article_title": title,
        "emails": "; ".join(sorted(emails)) if emails else "",
    }


def main():
    driver = None
    try:
        driver = create_driver()
        article_links = get_all_issue_article_links(driver)

        rows = []
        for url in article_links:
            data = extract_article_data(driver, url)
            rows.append(data)
            time.sleep(8)

        with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(
                f, fieldnames=["article_url", "article_title", "emails"]
            )
            writer.writeheader()
            writer.writerows(rows)

    finally:
        if driver is not None:
            driver.quit()


if __name__ == "__main__":
    main()
