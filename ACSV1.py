import time
import csv
import re
from urllib.parse import urljoin
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options

ISSUE_URL = "https://pubs.acs.org/toc/enfuem/40/2"
BASE_URL = "https://pubs.acs.org"
OUTPUT_CSV = "enfuem_39_14_titles_emails.csv"

EMAIL_RE = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")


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


def get_article_links(driver):
    driver.get(ISSUE_URL)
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

    # remove duplicates
    links = list(dict.fromkeys(links))
    return links


def extract_article_data(driver, url):
    driver.get(url)
    time.sleep(10)  # Long wait for full load

    title = ""
    emails = set()

    # Title
    try:
        title_elem = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "h1.article_header-title span.hlFld-Title"))
        )
        title = title_elem.text.strip()
    except:
        title = driver.title or "No title"

    # Emails (exclude ACS)
    try:
        # Primary: corr author mailto links
        corresp_links = driver.find_elements(By.CSS_SELECTOR, "span.conrtib-corresp a[href^='mailto:']")
        for a in corresp_links:
            email = a.get_attribute("href").replace("mailto:", "").strip()
            if "acs_pubs_assist" not in email.lower():
                emails.add(email)

        # Backup: all mailto except ACS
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
        "emails": "; ".join(sorted(emails)) if emails else ""
    }


def main():
    driver = None
    try:
        driver = create_driver()
        article_links = get_article_links(driver)

        rows = []
        # Process all articles
        for url in article_links:
            data = extract_article_data(driver, url)
            rows.append(data)
            time.sleep(8)

        # Save results
        with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=["article_url", "article_title", "emails"])
            writer.writeheader()
            writer.writerows(rows)

    except Exception as e:
        # Optional: log or print one final error if you still want some feedback
        print(f"ERROR: {e}")


if __name__ == "__main__":
    main()
