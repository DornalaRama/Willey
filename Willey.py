import csv
import time
import subprocess
import os                     # <<< added
from datetime import datetime # <<< added
from bs4 import BeautifulSoup
import undetected_chromedriver as uc
from selenium.common.exceptions import TimeoutException


class MyChrome(uc.Chrome):
    def __del__(self):
        try:
            try:
                self.service.process.kill()
            except Exception:
                pass
            try:
                super().__del__()
            except Exception:
                pass
        except Exception:
            pass


def get_chrome_version():
    """Detect Chrome major version"""
    try:
        result = subprocess.run(
            ['reg', 'query', 'HKEY_CURRENT_USER\\Software\\Google\\Chrome\\BLBeacon', '/v', 'version'],
            capture_output=True, text=True, shell=True
        )
        if result.returncode == 0:
            version_str = result.stdout.split()[-1].split('.')[0]
            return int(version_str)
    except:
        pass
    return 144  # Fallback version


# --------- LIST OF TOC PAGES YOU WANT ---------
toc_urls = ["https://onlinelibrary.wiley.com/toc/17582237/2022/32/1",
"https://onlinelibrary.wiley.com/toc/17582237/2021/31/1",
"https://onlinelibrary.wiley.com/toc/17582237/2020/30/1",]
# ----------------------------------------------

options = uc.ChromeOptions()
options.add_argument("--start-maximized")
options.add_argument("--disable-blink-features=AutomationControlled")
options.add_argument("--disable-dev-shm-usage")

chrome_major = get_chrome_version()
driver = MyChrome(version_main=chrome_major, options=options)

# global page-load timeout (seconds)
driver.set_page_load_timeout(60)

# ---------- OUTPUT FOLDER + PER-RUN FILE ----------

# base folder name you want for all runs
BASE_FOLDER = "wiley_outputs"                      # <<< choose your folder name

# create folder if it does not exist
os.makedirs(BASE_FOLDER, exist_ok=True)            # <<< added

# timestamp to make each run separate
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")   # <<< added

# final CSV path: base folder + timestamped filename
csv_filename = os.path.join(                       # <<< added
    BASE_FOLDER,
    f"wiley_articles_extract_{timestamp}.csv"
)

# --------------------------------------------------

fieldnames = ["Title", "Author Name", "Email", "Article URL"]


def wait_for_cloudflare_solve(driver, timeout=120):
    """Manual solve prompt for Cloudflare - check if challenge page, wait for user input."""
    print("\n🔒 CHECK BROWSER: If Cloudflare challenge appears, solve it manually (checkbox/click).")
    print("   Wait for real page content to load, then press ENTER here to continue...")
    print("   (Browser stays open until you solve + ENTER)")

    page_source = driver.page_source.lower()
    if any(indicator in page_source for indicator in ['checking your browser', 'just a moment', 'cf-browser-check', 'turnstile']):
        input("   [SOLVED? Press ENTER after page fully loads...]")
    else:
        print("   No Cloudflare detected, continuing...")
    time.sleep(3)  # Extra buffer


def safe_get(url, max_retries=3, wait_after=5):
    """Robust wrapper around driver.get with retries on TimeoutException."""
    for attempt in range(max_retries):
        try:
            driver.get(url)
            time.sleep(wait_after)
            return True
        except TimeoutException:
            print(f"Timeout while loading: {url} (attempt {attempt + 1}/{max_retries})")
            if attempt == max_retries - 1:
                print(f"Skipping URL after repeated timeouts: {url}")
                return False
            time.sleep(2 ** attempt)  # exponential backoff


csvfile = None
writer = None
total_written = 0

try:
    # open CSV once and write header BEFORE loops
    csvfile = open(csv_filename, "w", newline="", encoding="utf-8")
    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
    writer.writeheader()

    # Loop over each TOC page
    for base_url in toc_urls:
        print(f"\n=== Processing issue URL: {base_url} ===")

        if not safe_get(base_url, max_retries=3, wait_after=5):
            continue  # skip this TOC if it keeps timing out

        # MANUAL CLOUDFLARE SOLVE HERE - once per TOC
        wait_for_cloudflare_solve(driver)

        page_source = driver.page_source
        soup = BeautifulSoup(page_source, "html.parser")

        article_links = soup.find_all("a", {"class": "issue-item__title visitable"})

        print(f"Found {len(article_links)} articles to process on this page...")

        for i, article_link in enumerate(article_links, 1):
            article_url = article_link.get("href")
            if not article_url:
                continue

            title_tag = article_link.find("h2")
            title = title_tag.get_text(strip=True) if title_tag else ""

            full_article_url = f"https://onlinelibrary.wiley.com{article_url}"
            print(f"Processing {i}/{len(article_links)}: {title[:50]}...")

            if not safe_get(full_article_url, max_retries=3, wait_after=6):
                print(f"✗ Skipped article due to repeated timeouts: {full_article_url}")
                continue

            article_page_source = driver.page_source
            article_soup = BeautifulSoup(article_page_source, "html.parser")

            article_title_elem = article_soup.find("h1", {"class": "citation__title"})
            article_title = article_title_elem.get_text(strip=True) if article_title_elem else title

            corresponding_labels = article_soup.find_all("p", class_="author-type mb-1")
            found_author = False

            for label in corresponding_labels:
                if "Corresponding Author" in label.get_text(strip=True):
                    author_name_p = label.find_next_sibling("p", class_="author-name")
                    if not author_name_p:
                        continue

                    author_name = author_name_p.get_text(strip=True)

                    email_link = (
                        author_name_p.find_next_sibling("a", class_="sm-account__link")
                        or label.parent.find("a", class_="sm-account__link")
                        or article_soup.find("a", href=lambda x: x and x.startswith("mailto:"))
                    )

                    email = ""
                    if email_link:
                        if email_link.get("href", "").startswith("mailto:"):
                            email = email_link["href"].replace("mailto:", "").strip()
                        else:
                            email_span = email_link.find("span")
                            email = email_span.get_text(strip=True) if email_span else ""

                    if email and "@" in email:
                        row = {
                            "Title": article_title,
                            "Author Name": author_name,
                            "Email": email,
                            "Article URL": full_article_url,
                        }
                        writer.writerow(row)
                        csvfile.flush()
                        total_written += 1

                        print(f"✓ Saved: {author_name} - {email}")
                        found_author = True
                        break

            if not found_author:
                print(f"✗ No corresponding author email found for: {article_title[:50]}...")

except Exception as e:
    print(f"\n⚠ Script stopped due to error: {e}")
finally:
    try:
        driver.quit()
    except:
        pass
    if csvfile:
        csvfile.close()

print(f"\n✓ Total records written to {csv_filename}: {total_written}")
print("Done!")
