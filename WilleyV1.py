import csv
import time
import subprocess
from bs4 import BeautifulSoup
import undetected_chromedriver as uc

class MyChrome(uc.Chrome):
    def __del__(self):
        try:
            try:
                self.service.process.kill()
            except Exception:
                pass
            try:
                super().quit()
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
toc_urls = ["https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2025/36/2",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2025/36/1",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2024/35/2",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2024/35/1",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2023/34/2",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2023/34/1",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2022/33/2",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2022/33/1",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2021/32/2",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2021/32/1",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2020/31/2",
"https://anthrosource.onlinelibrary.wiley.com/toc/15563537/2020/31/1",]
# ----------------------------------------------

options = uc.ChromeOptions()
options.add_argument("--headless=new") # <-- Added this line for headless mode
options.add_argument("--window-size=1920,1080")
options.add_argument("--disable-blink-features=AutomationControlled")



chrome_major = get_chrome_version()
driver = MyChrome(version_main=chrome_major, options=options)

articles_data = []

try:
    # Loop over each TOC page
    for base_url in toc_urls:
        print(f"\n=== Processing issue URL: {base_url} ===")

        driver.get(base_url)
        time.sleep(5)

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

            driver.get(full_article_url)
            time.sleep(6)

            article_page_source = driver.page_source
            article_soup = BeautifulSoup(article_page_source, "html.parser")

            article_title_elem = article_soup.find("h1", {"class": "citation__title"})
            article_title = article_title_elem.get_text(strip=True) if article_title_elem else title

            corresponding_labels = article_soup.find_all("p", class_="author-type mb-1")
            found_author = False

            for label in corresponding_labels:
                if "Corresponding Author" in label.get_text(strip=True):
                    author_name_p = label.find_next_sibling("p", class_="author-name")
                    if author_name_p:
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
                            articles_data.append({
                                "Title": article_title,
                                "Author Name": author_name,
                                "Email": email,
                                "Article URL": full_article_url,
                            })
                            print(f"✓ Found: {author_name} - {email}")
                            found_author = True
                            break

            if not found_author:
                print(f"✗ No corresponding author email found for: {article_title[:50]}...")

finally:
    try:
        driver.quit()
    except:
        pass

csv_filename = "wiley_articles_extract.csv"
if articles_data:
    with open(csv_filename, "w", newline="", encoding="utf-8") as csvfile:
        fieldnames = ["Title", "Author Name", "Email", "Article URL"]
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(articles_data)

    print(f"\n✓ Successfully extracted {len(articles_data)} records!")
    print(f"✓ CSV saved: {csv_filename}")
else:
    print("✗ No corresponding authors with emails found.")

print("Done!")
