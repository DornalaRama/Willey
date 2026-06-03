from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    StaleElementReferenceException,
    ElementClickInterceptedException
)
from webdriver_manager.chrome import ChromeDriverManager

from pathlib import Path
from datetime import datetime
import csv
import time
import re
import random

ISSUE_URLS = [
    "https://read.dukeupress.edu/new-german-critique/issue/52/1%20(154)",
    "https://read.dukeupress.edu/new-german-critique/issue/52/2%20(155)",
    "https://read.dukeupress.edu/new-german-critique/issue/52/3%20(156)",
    "https://read.dukeupress.edu/new-german-critique/issue/51/1%20(151)",
    "https://read.dukeupress.edu/new-german-critique/issue/51/2%20(152)",
    "https://read.dukeupress.edu/new-german-critique/issue/51/3%20(153)",
    "https://read.dukeupress.edu/new-german-critique/issue/50/1%20(148)",
    "https://read.dukeupress.edu/new-german-critique/issue/50/2%20(149)",
    "https://read.dukeupress.edu/new-german-critique/issue/50/3%20(150)",
    "https://read.dukeupress.edu/new-german-critique/issue/49/1%20(145)",
    "https://read.dukeupress.edu/new-german-critique/issue/49/2%20(146)",
    "https://read.dukeupress.edu/new-german-critique/issue/49/3%20(147)",
    "https://read.dukeupress.edu/new-german-critique/issue/48/1%20(142)",
    "https://read.dukeupress.edu/new-german-critique/issue/48/2%20(143)",
    "https://read.dukeupress.edu/new-german-critique/issue/48/3%20(144)",
    "https://read.dukeupress.edu/new-german-critique/issue/47/1%20(139)",
    "https://read.dukeupress.edu/new-german-critique/issue/47/2%20(140)",
    "https://read.dukeupress.edu/new-german-critique/issue/47/3%20(141)",
]

BASE_OUTPUT = Path("dukeup")
BASE_OUTPUT.mkdir(parents=True, exist_ok=True)

CSV_FILE = BASE_OUTPUT / "article_author_email_data_attached.csv"
LOG_FILE = BASE_OUTPUT / "scrape_log_attached.txt"
DONE_FILE = BASE_OUTPUT / "completed_articles_attached.txt"

DEBUGGER_ADDRESS = "127.0.0.1:9222"

ARTICLE_LINK_SELECTOR = "h3.customLink.item-title a"
TITLE_SELECTOR = "h1.wi-article-title.article-title-main"
AUTHOR_TRIGGER_SELECTOR = "a.linked-name.js-linked-name.stats-author-info-trigger"
AUTHOR_NAME_SELECTOR = "div.info-card-name"
AUTHOR_EMAIL_SELECTOR = "div.info-author-correspondence a[href^='mailto:']"


def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    text = f"[{timestamp}] {message}"
    print(text)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(text + "\n")


def clean_text(text):
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def unique_keep_order(items):
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def human_sleep(a=2.5, b=5.5):
    time.sleep(random.uniform(a, b))


def attach_to_existing_chrome():
    options = webdriver.ChromeOptions()
    options.add_experimental_option("debuggerAddress", DEBUGGER_ADDRESS)

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options
    )
    return driver


def is_cloudflare_challenge(driver):
    try:
        title = (driver.title or "").lower()
    except Exception:
        title = ""

    try:
        source = (driver.page_source or "").lower()
    except Exception:
        source = ""

    indicators = [
        "just a moment",
        "checking your browser",
        "verify you are human",
        "verifying you are human",
        "attention required",
        "cloudflare"
    ]

    return any(x in title or x in source[:12000] for x in indicators)


def wait_until_real_page(driver, expected_selector=None, timeout=40):
    if is_cloudflare_challenge(driver):
        log("Cloudflare page detected. Solve it manually in the already-open Chrome window.")
        input("After the real page is visible, press ENTER to continue... ")
        human_sleep(4, 7)

    if expected_selector:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, expected_selector))
        )


def get_article_links_from_issue(driver, issue_url):
    log(f"Opening issue: {issue_url}")
    driver.get(issue_url)
    human_sleep(4, 7)
    wait_until_real_page(driver, expected_selector=ARTICLE_LINK_SELECTOR, timeout=40)

    elems = driver.find_elements(By.CSS_SELECTOR, ARTICLE_LINK_SELECTOR)
    links = []

    for e in elems:
        try:
            href = e.get_attribute("href")
            if href:
                links.append(href)
        except StaleElementReferenceException:
            continue

    links = unique_keep_order(links)
    log(f"Found {len(links)} article links in issue")
    return links


def safe_get_text(driver, by, selector, timeout=25):
    try:
        elem = WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((by, selector))
        )
        return clean_text(elem.text)
    except TimeoutException:
        return ""


def get_author_triggers(driver):
    return driver.find_elements(By.CSS_SELECTOR, AUTHOR_TRIGGER_SELECTOR)


def extract_popup_data(driver):
    wait = WebDriverWait(driver, 15)
    name = ""
    email = ""

    try:
        name_elem = wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, AUTHOR_NAME_SELECTOR))
        )
        name = clean_text(name_elem.text)
    except TimeoutException:
        pass

    try:
        email_elem = driver.find_element(By.CSS_SELECTOR, AUTHOR_EMAIL_SELECTOR)
        email = clean_text(email_elem.text)
        if not email:
            href = email_elem.get_attribute("href") or ""
            email = href.replace("mailto:", "").strip()
    except NoSuchElementException:
        pass

    return name, email


def close_popup_if_present(driver):
    selectors = [
        "button.close",
        ".ui-dialog-titlebar-close",
        ".modal-close",
        ".close",
        "button[aria-label='Close']"
    ]

    for sel in selectors:
        try:
            btn = driver.find_element(By.CSS_SELECTOR, sel)
            driver.execute_script("arguments[0].click();", btn)
            human_sleep(0.8, 1.5)
            return
        except Exception:
            continue

    try:
        ActionChains(driver).move_by_offset(15, 15).click().perform()
        human_sleep(0.8, 1.5)
    except Exception:
        pass


def clean_title(raw_title):
    raw_title = clean_text(raw_title)
    raw_title = raw_title.replace("Available to Purchase", "").strip()
    raw_title = re.sub(r"\s+", " ", raw_title).strip()
    return raw_title


def write_row(writer, file_handle, row):
    writer.writerow(row)
    file_handle.flush()


def append_done(article_url):
    with open(DONE_FILE, "a", encoding="utf-8") as f:
        f.write(article_url + "\n")


def load_done():
    if not DONE_FILE.exists():
        return set()
    with open(DONE_FILE, "r", encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}


def process_article(driver, article_url, writer, file_handle):
    log(f"Opening article: {article_url}")
    driver.get(article_url)
    human_sleep(4, 7)
    wait_until_real_page(driver, expected_selector=TITLE_SELECTOR, timeout=45)

    raw_title = safe_get_text(driver, By.CSS_SELECTOR, TITLE_SELECTOR, timeout=25)
    title = clean_title(raw_title)

    if not title:
        log(f"Title not found: {article_url}")
        return

    log(f"Title: {title}")
    human_sleep(2, 4)

    triggers = get_author_triggers(driver)
    log(f"Author triggers found: {len(triggers)}")

    if not triggers:
        write_row(writer, file_handle, {
            "article_url": article_url,
            "title": title,
            "author_name": "",
            "email": ""
        })
        append_done(article_url)
        return

    processed = set()

    for i in range(len(triggers)):
        try:
            triggers = get_author_triggers(driver)
            if i >= len(triggers):
                continue

            trigger = triggers[i]
            visible_name = clean_text(trigger.text)

            driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center'});",
                trigger
            )
            human_sleep(0.8, 1.8)

            try:
                trigger.click()
            except (ElementClickInterceptedException, Exception):
                driver.execute_script("arguments[0].click();", trigger)

            human_sleep(1.5, 3)

            popup_name, popup_email = extract_popup_data(driver)
            final_name = popup_name if popup_name else visible_name

            key = (title, final_name, popup_email)
            if key not in processed:
                processed.add(key)
                write_row(writer, file_handle, {
                    "article_url": article_url,
                    "title": title,
                    "author_name": final_name,
                    "email": popup_email
                })
                log(f"Saved -> {final_name} | {popup_email}")

            close_popup_if_present(driver)
            human_sleep(0.8, 1.6)

        except Exception as e:
            log(f"Author extraction error in {article_url}: {e}")
            continue

    append_done(article_url)


def main():
    issue_urls = unique_keep_order(ISSUE_URLS)
    log(f"Unique issue URLs to process: {len(issue_urls)}")
    log(f"Attaching to Chrome at {DEBUGGER_ADDRESS}")

    driver = attach_to_existing_chrome()

    try:
        input(
            "Before continuing, manually open Chrome with remote debugging, "
            "open a DukeUP issue page, clear Cloudflare, and keep that window open. "
            "Then press ENTER here..."
        )

        with open(CSV_FILE, "a", newline="", encoding="utf-8-sig") as f:
            fieldnames = ["article_url", "title", "author_name", "email"]
            writer = csv.DictWriter(f, fieldnames=fieldnames)

            if f.tell() == 0:
                writer.writeheader()
                f.flush()

            all_article_links = []
            for issue_url in issue_urls:
                try:
                    links = get_article_links_from_issue(driver, issue_url)
                    all_article_links.extend(links)
                    human_sleep(5, 10)
                except Exception as e:
                    log(f"Error collecting links from issue {issue_url}: {e}")
                    human_sleep(8, 15)

            all_article_links = unique_keep_order(all_article_links)
            log(f"Total unique article links collected: {len(all_article_links)}")

            done_urls = load_done()

            for idx, article_url in enumerate(all_article_links, start=1):
                if article_url in done_urls:
                    log(f"Skipping already completed article: {article_url}")
                    continue

                log(f"Processing article {idx}/{len(all_article_links)}")
                try:
                    process_article(driver, article_url, writer, f)
                    human_sleep(4, 9)
                except Exception as e:
                    log(f"Error processing article {article_url}: {e}")
                    human_sleep(6, 12)
                    continue

        log(f"Completed. CSV saved at: {CSV_FILE}")

    finally:
        driver.quit()


if __name__ == "__main__":
    main()