from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import csv
import time

ISSUE_URL = "https://journals.publishing.umich.edu/ergo/issue/31/info/"

# Set up driver
options = webdriver.ChromeOptions()
options.add_argument("--headless=new")   # remove if you want to see browser
driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()),
                          options=options)

wait = WebDriverWait(driver, 15)

def get_article_links():
    driver.get(ISSUE_URL)
    # wait until article boxes load
    wait.until(EC.presence_of_all_elements_located(
        (By.CSS_SELECTOR, "div.box.article a")
    ))
    # each article box has an <a> link to the article page [web:1]
    links = driver.find_elements(By.CSS_SELECTOR, "div.box.article a")
    article_urls = []
    for a in links:
        href = a.get_attribute("href")
        if href and "/ergo/article/id/" in href:
            article_urls.append(href)
    # remove duplicates if any
    return list(dict.fromkeys(article_urls))

def extract_article_data(article_url):
    driver.get(article_url)
    # wait for main content
    wait.until(EC.presence_of_element_located(
        (By.CSS_SELECTOR, "article")
    ))
    # title: top <h1> on article page [web:4][web:11][web:14]
    try:
        title_el = driver.find_element(By.CSS_SELECTOR, "h1.c-article-title, h1")
        title = title_el.text.strip()
    except:
        title = ""

    # collect emails: anchors under any element with class "section" [web:4][web:11][web:14]
    emails = set()
    section_anchors = driver.find_elements(
        By.CSS_SELECTOR,
        ".section a[href^='mailto:'], .section a"
    )
    for a in section_anchors:
        href = a.get_attribute("href") or ""
        text = a.text.strip()
        # prefer mailto links
        if href.startswith("mailto:"):
            email = href.replace("mailto:", "").split("?")[0].strip()
            if "@" in email:
                emails.add(email)
        # fallback: plain text that looks like email
        elif "@" in text and "." in text:
            emails.add(text)

    return {
        "title": title,
        "emails": "; ".join(sorted(emails))  # combine multiple emails
    }

def main():
    article_urls = get_article_links()
    print(f"Found {len(article_urls)} article links")

    rows = []
    for url in article_urls:
        print(f"Processing: {url}")
        data = extract_article_data(url)
        rows.append({
            "article_url": url,
            "title": data["title"],
            "emails": data["emails"]
        })
        time.sleep(1)  # polite delay

    # write to CSV
    with open("ergo_issue_375_emails.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["article_url", "title", "emails"])
        writer.writeheader()
        writer.writerows(rows)

    driver.quit()
    print("Saved to ergo_issue_375_emails.csv")

if __name__ == "__main__":
    main()
