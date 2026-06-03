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


ISSUE_URLS = ["https://read.dukeupress.edu/new-german-critique/issue/52/1%20(154)",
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
"https://read.dukeupress.edu/new-german-critique/issue/47/3%20(141)",]

BASE_OUTPUT = Path("duke_philosophical_review_output")
RUN_FOLDER = BASE_OUTPUT / datetime.now().strftime("run_%Y%m%d_%H%M%S")
RUN_FOLDER.mkdir(parents=True, exist_ok=True)

CSV_FILE = RUN_FOLDER / "article_author_email_data.csv"
LOG_FILE = RUN_FOLDER / "scrape_log.txt"
DONE_FILE = RUN_FOLDER / "completed_articles.txt"
DEBUG_POPUP_FILE = RUN_FOLDER / "popup_debug.html"

ARTICLE_LINK_SELECTOR = "h3.customLink.item-title a"
TITLE_SELECTOR = "h1.wi-article-title.article-title-main"
AUTHOR_TRIGGER_SELECTOR = "a.linked-name.js-linked-name.stats-author-info-trigger"

POPUP_CONTAINER_SELECTORS = [
    "div[role='dialog']",
    "div.ui-dialog-content",
    "div.ui-dialog",
    "div.info-card",
    "div.author-info-card",
    "div[class*='info-card']",
    "div[class*='author']",
    "section[class*='author']",
    "div[class*='popup']",
    "div[class*='modal']"
]

AUTHOR_NAME_CANDIDATE_SELECTORS = [
    "div.info-card-name",
    ".info-card-name",
    "[class*='author-name']",
    "[class*='name']",
    "a.linked-name",
    "span.linked-name"
]

EMAIL_REGEX = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"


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


def normalize_email(email):
    email = clean_text(email)
    email = re.sub(r"^mailto:\s*", "", email, flags=re.I)
    email = re.sub(r"\?.*$", "", email).strip()
    email = email.strip(";, ")
    return email


def extract_emails_from_text(text):
    if not text:
        return []
    found = re.findall(EMAIL_REGEX, text, flags=re.I)
    return unique_keep_order([normalize_email(x) for x in found if normalize_email(x)])


def start_driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    driver.execute_script("""
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined
        })
    """)
    return driver


def wait_for_manual_verification(driver, first_url):
    log("Opening first issue page. Complete any Cloudflare/security check manually.")
    driver.get(first_url)
    input("After the page is fully visible, press ENTER to continue... ")


def get_article_links_from_issue(driver, issue_url):
    log(f"Opening issue: {issue_url}")
    driver.get(issue_url)

    wait = WebDriverWait(driver, 30)
    wait.until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, ARTICLE_LINK_SELECTOR)))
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


def safe_get_text(driver, by, selector, timeout=20):
    try:
        elem = WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((by, selector))
        )
        return clean_text(elem.text)
    except TimeoutException:
        return ""


def get_author_triggers(driver):
    return driver.find_elements(By.CSS_SELECTOR, AUTHOR_TRIGGER_SELECTOR)


def get_visible_popup_container(driver, timeout=15):
    end_time = time.time() + timeout
    while time.time() < end_time:
        for selector in POPUP_CONTAINER_SELECTORS:
            try:
                containers = driver.find_elements(By.CSS_SELECTOR, selector)
                visible = []
                for c in containers:
                    try:
                        if c.is_displayed():
                            visible.append(c)
                    except Exception:
                        continue
                if visible:
                    return visible[-1]
            except Exception:
                pass
        time.sleep(0.4)
    return None


def debug_popup_html(driver):
    popup = get_visible_popup_container(driver, timeout=5)
    if not popup:
        log("No visible popup found for debug.")
        return

    try:
        html = popup.get_attribute("outerHTML")
        with open(DEBUG_POPUP_FILE, "w", encoding="utf-8") as f:
            f.write(html)
        log(f"Saved popup HTML to: {DEBUG_POPUP_FILE}")
    except Exception as e:
        log(f"Could not save popup HTML: {e}")


def extract_author_name_from_popup(popup, fallback_name=""):
    author_name = fallback_name
    for selector in AUTHOR_NAME_CANDIDATE_SELECTORS:
        try:
            elems = popup.find_elements(By.CSS_SELECTOR, selector)
            for elem in elems:
                txt = clean_text(elem.text)
                if txt and len(txt) < 200:
                    return txt
        except Exception:
            continue
    return author_name


def extract_emails_from_popup_element(popup):
    emails = []

    try:
        anchors = popup.find_elements(By.CSS_SELECTOR, "a")
        for a in anchors:
            try:
                href = (a.get_attribute("href") or "").strip()
                text = clean_text(a.text)

                if href.lower().startswith("mailto:"):
                    em = normalize_email(href)
                    if em:
                        emails.append(em)

                if text and "@" in text:
                    for em in extract_emails_from_text(text):
                        emails.append(em)
            except Exception:
                continue
    except Exception:
        pass

    try:
        popup_text = clean_text(popup.text)
        if popup_text:
            emails.extend(extract_emails_from_text(popup_text))
    except Exception:
        pass

    try:
        popup_html = popup.get_attribute("innerHTML") or ""
        if popup_html:
            emails.extend(extract_emails_from_text(popup_html))
            mailtos = re.findall(r"mailto:([^\"' >]+)", popup_html, flags=re.I)
            for m in mailtos:
                em = normalize_email(m)
                if em:
                    emails.append(em)
    except Exception:
        pass

    return unique_keep_order([e for e in emails if e])


def extract_emails_from_iframes(driver):
    emails = []
    try:
        iframes = driver.find_elements(By.TAG_NAME, "iframe")
        for idx in range(len(iframes)):
            try:
                driver.switch_to.default_content()
                iframes = driver.find_elements(By.TAG_NAME, "iframe")
                if idx >= len(iframes):
                    continue
                driver.switch_to.frame(iframes[idx])

                page_text = clean_text(driver.find_element(By.TAG_NAME, "body").text)
                emails.extend(extract_emails_from_text(page_text))

                anchors = driver.find_elements(By.CSS_SELECTOR, "a")
                for a in anchors:
                    href = (a.get_attribute("href") or "").strip()
                    text = clean_text(a.text)

                    if href.lower().startswith("mailto:"):
                        em = normalize_email(href)
                        if em:
                            emails.append(em)

                    if "@" in text:
                        emails.extend(extract_emails_from_text(text))

            except Exception:
                continue
            finally:
                try:
                    driver.switch_to.default_content()
                except Exception:
                    pass
    except Exception:
        pass

    try:
        driver.switch_to.default_content()
    except Exception:
        pass

    return unique_keep_order([e for e in emails if e])


def extract_current_author_popup(driver, fallback_name=""):
    """
    Extract author name and email(s) ONLY from the current popup/dialog.
    Includes iframe fallback if popup content is embedded.
    """
    popup = get_visible_popup_container(driver, timeout=15)

    if not popup:
        log("No visible popup container found.")
        iframe_emails = extract_emails_from_iframes(driver)
        if iframe_emails:
            return [(fallback_name, email) for email in iframe_emails]
        return [(fallback_name, "")] if fallback_name else []

    author_name = extract_author_name_from_popup(popup, fallback_name=fallback_name)
    emails = extract_emails_from_popup_element(popup)

    if not emails:
        iframe_emails = extract_emails_from_iframes(driver)
        emails.extend(iframe_emails)

    emails = unique_keep_order([normalize_email(e) for e in emails if normalize_email(e)])

    if emails:
        return [(author_name, email) for email in emails]

    return [(author_name, "")]


def close_popup_if_present(driver):
    selectors = [
        "button.close",
        ".ui-dialog-titlebar-close",
        ".modal-close",
        ".close",
        "button[aria-label='Close']",
        "button[title='Close']",
        "[role='dialog'] button",
        ".ui-dialog button"
    ]

    for sel in selectors:
        try:
            buttons = driver.find_elements(By.CSS_SELECTOR, sel)
            for btn in buttons:
                try:
                    if btn.is_displayed():
                        aria = (btn.get_attribute("aria-label") or "").lower()
                        title = (btn.get_attribute("title") or "").lower()
                        cls = (btn.get_attribute("class") or "").lower()
                        txt = clean_text(btn.text).lower()

                        if (
                            "close" in aria or
                            "close" in title or
                            "close" in cls or
                            txt in {"×", "x", "close"}
                        ):
                            driver.execute_script("arguments[0].click();", btn)
                            time.sleep(1)
                            return
                except Exception:
                    continue
        except Exception:
            continue

    try:
        ActionChains(driver).move_by_offset(20, 20).click().perform()
        time.sleep(1)
    except Exception:
        pass

    try:
        driver.find_element(By.TAG_NAME, "body").send_keys("\uE00C")
        time.sleep(1)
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


def click_trigger(driver, trigger):
    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", trigger)
        time.sleep(1)
    except Exception:
        pass

    try:
        WebDriverWait(driver, 10).until(EC.element_to_be_clickable(trigger))
    except Exception:
        pass

    try:
        trigger.click()
        return
    except Exception:
        pass

    try:
        driver.execute_script("arguments[0].click();", trigger)
        return
    except Exception:
        pass

    try:
        ActionChains(driver).move_to_element(trigger).pause(0.5).click().perform()
        return
    except Exception:
        pass


def process_article(driver, article_url, writer, file_handle):
    log(f"Opening article: {article_url}")
    driver.get(article_url)

    raw_title = safe_get_text(driver, By.CSS_SELECTOR, TITLE_SELECTOR, timeout=25)
    title = clean_title(raw_title)

    if not title:
        log(f"Title not found: {article_url}")
        return

    log(f"Title: {title}")
    time.sleep(2)

    triggers = get_author_triggers(driver)
    log(f"Author triggers found: {len(triggers)}")

    processed = set()
    rows_written = 0

    if not triggers:
        write_row(writer, file_handle, {
            "article_url": article_url,
            "title": title,
            "author_name": "",
            "email": ""
        })
        append_done(article_url)
        return

    for i in range(len(triggers)):
        try:
            triggers = get_author_triggers(driver)
            if i >= len(triggers):
                continue

            trigger = triggers[i]
            visible_name = clean_text(trigger.text)
            log(f"Opening popup for author {i+1}: {visible_name}")

            close_popup_if_present(driver)
            click_trigger(driver, trigger)
            time.sleep(2)

            pairs = extract_current_author_popup(driver, fallback_name=visible_name)
            log(f"Popup extracted pairs: {pairs}")

            if all(not email for _, email in pairs):
                debug_popup_html(driver)

            for author_name, email in pairs:
                key = (article_url, title, clean_text(author_name), clean_text(email))
                if key not in processed:
                    processed.add(key)
                    write_row(writer, file_handle, {
                        "article_url": article_url,
                        "title": title,
                        "author_name": clean_text(author_name),
                        "email": clean_text(email)
                    })
                    rows_written += 1
                    log(f"Saved -> {author_name} | {email}")

            close_popup_if_present(driver)
            time.sleep(1)

        except Exception as e:
            log(f"Author extraction error in {article_url}: {e}")
            try:
                close_popup_if_present(driver)
            except Exception:
                pass
            continue

    if rows_written == 0:
        write_row(writer, file_handle, {
            "article_url": article_url,
            "title": title,
            "author_name": "",
            "email": ""
        })
        log("No emails found for any author, blank row written.")

    append_done(article_url)


def main():
    issue_urls = unique_keep_order(ISSUE_URLS)
    log(f"Unique issue URLs to process: {len(issue_urls)}")

    driver = start_driver()

    try:
        with open(CSV_FILE, "a", newline="", encoding="utf-8-sig") as f:
            fieldnames = ["article_url", "title", "author_name", "email"]
            writer = csv.DictWriter(f, fieldnames=fieldnames)

            if f.tell() == 0:
                writer.writeheader()
                f.flush()

            wait_for_manual_verification(driver, issue_urls[0])

            all_article_links = []
            for issue_url in issue_urls:
                try:
                    links = get_article_links_from_issue(driver, issue_url)
                    all_article_links.extend(links)
                except Exception as e:
                    log(f"Error collecting links from issue {issue_url}: {e}")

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
                except Exception as e:
                    log(f"Error processing article {article_url}: {e}")
                    continue

        log(f"Completed. CSV saved at: {CSV_FILE}")

    finally:
        driver.quit()


if __name__ == "__main__":
    main()