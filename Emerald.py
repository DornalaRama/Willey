from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from cloudscraper import create_scraper
import csv
import time
from bs4 import BeautifulSoup


class EmeraldArticleScraper:
    """
    Scrapes author information from Emerald journal articles.
    Handles Cloudflare via Selenium and extracts names, emails, and titles.
    """

    def __init__(self, issue_url):
        self.issue_url = issue_url
        self.articles_data = []
        self.setup_driver()

    def setup_driver(self):
        """Setup Selenium WebDriver with proper headers to bypass Cloudflare"""
        chrome_options = Options()

        chrome_options.add_argument(
            "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option("useAutomationExtension", False)
        # chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")

        self.driver = webdriver.Chrome(options=chrome_options)

    def accept_cookies_if_present(self):
        """Click 'Accept all cookies' on Emerald if the banner is shown"""
        try:
            wait = WebDriverWait(self.driver, 10)
            accept_button = wait.until(
                EC.element_to_be_clickable(
                    (
                        By.XPATH,
                        "//button[contains(., 'Accept all cookies') or "
                        "contains(., 'Accept All') or contains(., 'Accept all')]",
                    )
                )
            )
            accept_button.click()
            print("Cookies accepted")
            time.sleep(1)
        except Exception:
            # Banner not present or already accepted
            pass

    def get_issue_articles(self):
        """Get all article URLs from the issue page"""
        try:
            print(f"Loading issue page: {self.issue_url}")
            self.driver.get(self.issue_url)

            # Handle cookies banner once after page load
            self.accept_cookies_if_present()

            # Wait for the article title links:
            # h3 has class "customLink item-title" and the clickable link is its child <a>
            wait = WebDriverWait(self.driver, 15)
            article_links = wait.until(
                EC.presence_of_all_elements_located(
                    (By.CSS_SELECTOR, "h3.customLink.item-title a")
                )
            )

            urls = []
            for link in article_links:
                href = link.get_attribute("href")
                if href and "/article/" in href:
                    urls.append(href)

            print(f"Found {len(urls)} articles")
            return urls

        except Exception as e:
            print(f"Error getting issue articles: {e}")
            return []

    def scrape_article(self, article_url):
        """
        Scrape author information from a single article.
        - Gets title
        - Gets all authors
        - Detects corresponding author via <i.icon-corresponding_author>
        - Clicks corresponding author name to reveal email (mailto:) and extracts it.
        """
        try:
            print(f"\nScraping: {article_url}")
            self.driver.get(article_url)

            # In case Emerald shows cookie banner again on article pages
            self.accept_cookies_if_present()

            wait = WebDriverWait(self.driver, 15)

            # Title: article page usually has it in h1
            try:
                title_element = wait.until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "h1"))
                )
                title_text = title_element.text.strip()
            except Exception:
                title_text = "Not found"

            article_data = {"title": title_text, "authors": []}

            # All author name links (including corresponding)
            author_elements = self.driver.find_elements(
                By.CSS_SELECTOR,
                "a.linked-name.js-linked-name.stats-author-info-trigger",
            )

            corresponding_author_elem = None

            # First pass: build authors list and locate corresponding author <a>
            for author_elem in author_elements:
                author_info = {}

                # innerText includes name and hidden text; normalize whitespace
                author_name = author_elem.get_attribute("innerText") or ""
                author_name = " ".join(author_name.split())  # collapse whitespace

                # Remove trailing 'Corresponding Author' label if present
                if "Corresponding Author" in author_name:
                    author_name = author_name.replace(
                        "Corresponding Author", ""
                    ).strip()

                author_info["name"] = author_name

                # Check if this author has the corresponding icon <i class="icon-corresponding_author" ...>
                is_corresponding = False
                try:
                    author_elem.find_element(
                        By.CSS_SELECTOR,
                        "i.icon-corresponding_author[title='Corresponding Author']",
                    )
                    is_corresponding = True
                    corresponding_author_elem = author_elem
                except Exception:
                    is_corresponding = False

                author_info["is_corresponding_author"] = is_corresponding
                author_info["email"] = ""  # will fill later for corresponding author

                article_data["authors"].append(author_info)

            # Second step: if we found the corresponding author link, click it and read email
            if corresponding_author_elem is not None:
                try:
                    # Scroll into view and click the corresponding author name (with icon)
                    self.driver.execute_script(
                        "arguments[0].scrollIntoView({block: 'center'});",
                        corresponding_author_elem,
                    )
                    self.driver.execute_script(
                        "arguments[0].click();", corresponding_author_elem
                    )

                    # After click, Emerald shows an author info area with a mailto link.
                    # Wait for the mailto link to appear.
                    email_link = wait.until(
                        EC.presence_of_element_located(
                            (By.CSS_SELECTOR, "a[href^='mailto:']")
                        )
                    )

                    mailto = email_link.get_attribute("href") or ""
                    email_value = mailto.replace("mailto:", "").strip()

                    # Assign this email to the corresponding author in our list
                    for a in article_data["authors"]:
                        if a.get("is_corresponding_author"):
                            a["email"] = email_value

                except Exception as e:
                    print(f"Could not extract email for corresponding author: {e}")

            return article_data

        except Exception as e:
            print(f"Error scraping article: {e}")
            return None

    def close(self):
        """Close the WebDriver"""
        self.driver.quit()


class EmeraldArticleScraperCloudflare:
    """
    Scrapes author information from Emerald journal articles using cloudscraper.
    This class is kept for per-article scraping; issue page via HTTP is 403.
    """

    def __init__(self, issue_url):
        self.issue_url = issue_url
        self.articles_data = []
        # Create a Cloudflare-capable session
        self.scraper = create_scraper(
            browser={
                "browser": "chrome",
                "platform": "windows",
                "mobile": False,
            }
        )
        self.scraper.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/121.0.0.0 Safari/537.36",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": "https://www.emerald.com/",
            }
        )

    def get_issue_articles(self):
        """
        Disabled for Emerald issue pages (they return 403 to HTTP clients).
        Use Selenium to collect article URLs, then feed them to scrape_article().
        """
        print(
            "Skipping cloudscraper issue fetch: Emerald returns 403 for issue pages via HTTP."
        )
        return []

    def scrape_article(self, article_url):
        """
        Scrape author information from a single article via HTTP.
        Returns dict with title, authors list (with names and emails)
        """
        try:
            print(f"\nScraping (cloudscraper): {article_url}")
            resp = self.scraper.get(article_url, timeout=30)
            resp.raise_for_status()

            soup = BeautifulSoup(resp.text, "html.parser")
            article_data = {}

            # Title
            title_elem = soup.select_one("h1") or soup.select_one(
                "h3.customLink.item-title a"
            )
            article_data["title"] = (
                title_elem.get_text(strip=True) if title_elem else "Not found"
            )

            authors = []

            author_elements = soup.select(
                "a.linked-name.js-linked-name.stats-author-info-trigger"
            )

            for author_elem in author_elements:
                author_info = {}
                author_name = author_elem.get_text(strip=True)

                # Remove 'Corresponding Author' text if present
                if "Corresponding Author" in author_name:
                    author_name = author_name.replace(
                        "Corresponding Author", ""
                    ).strip()

                author_info["name"] = author_name

                # Corresponding author icon
                is_corresponding = False
                parent = author_elem.parent
                if parent and parent.select_one("i.icon-corresponding_author"):
                    is_corresponding = True

                author_info["is_corresponding_author"] = is_corresponding

                email_value = ""
                if is_corresponding:
                    mailto_link = soup.select_one("a[href^='mailto:']")
                    if mailto_link:
                        email_value = (
                            mailto_link.get("href", "")
                            .replace("mailto:", "")
                            .strip()
                        )
                    else:
                        email_value = "Not found"
                author_info["email"] = email_value

                authors.append(author_info)

            article_data["authors"] = authors
            return article_data

        except Exception as e:
            print(f"Error scraping article (cloudscraper): {e}")
            return None

    def scrape_all_articles(self, article_urls):
        """Scrape all articles using cloudscraper, given a list of URLs"""
        if not article_urls:
            print("No article URLs provided to cloudscraper")
            return

        for i, url in enumerate(article_urls, 1):
            print(
                f"\n[{i}/{len(article_urls)}] Processing article (cloudscraper)..."
            )
            article_data = self.scrape_article(url)
            if article_data:
                self.articles_data.append(article_data)
            time.sleep(1)


def write_article_to_csv(writer, article):
    """
    Write one article (only authors that have an email) to an already-open CSV writer.
    """
    title = article.get("title", "Not found")
    authors = article.get("authors") or []

    # Keep only authors with a real email
    valid_authors = [
        a for a in authors
        if a.get("email") and a.get("email") != "Not found"
    ]

    # If no authors with email, skip writing anything for this article
    if not valid_authors:
        return

    for author in valid_authors:
        writer.writerow(
            {
                "Article Title": title,
                "Author Name": author.get("name", "Not found"),
                "Email": author.get("email", ""),
                "Corresponding Author": "Yes"
                if author.get("is_corresponding_author")
                else "No",
            }
        )


if __name__ == "__main__":
    # ALL issue URLs you want to scrape
    issue_urls = ["https://www.emerald.com/jd/issue/77/1",
"https://www.emerald.com/jd/issue/77/2",
"https://www.emerald.com/jd/issue/77/3",
"https://www.emerald.com/jd/issue/77/4",
"https://www.emerald.com/jd/issue/77/5",
"https://www.emerald.com/jd/issue/77/6",
"https://www.emerald.com/jd/issue/76/1",
"https://www.emerald.com/jd/issue/76/2",
"https://www.emerald.com/jd/issue/76/3",
"https://www.emerald.com/jd/issue/76/4",
"https://www.emerald.com/jd/issue/76/5",
"https://www.emerald.com/jd/issue/76/6",]

    print("=" * 60)
    print("METHOD 1: Selenium WebDriver (Cloudflare Protection Handling)")
    print("=" * 60)

    # Start scraper with the first issue URL (it will be updated in the loop)
    scraper = EmeraldArticleScraper(issue_urls[0])

    try:
        # Open CSV once and append as we go (UTF-8)
        with open(
            "emerald_articles_selenium.csv", "w", newline="", encoding="utf-8"
        ) as csvfile:
            fieldnames = [
                "Article Title",
                "Author Name",
                "Email",
                "Corresponding Author",
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            # Loop over each issue URL and reuse the same driver
            total_articles = 0
            for issue_index, issue_url in enumerate(issue_urls, 1):
                print(f"\n=== Issue {issue_index}/{len(issue_urls)}: {issue_url} ===")

                # Update the issue_url on the same scraper instance
                scraper.issue_url = issue_url
                article_urls = scraper.get_issue_articles()
                print(f"Total articles to process in this issue: {len(article_urls)}")
                total_articles += len(article_urls)

                for i, url in enumerate(article_urls, 1):
                    print(f"\n[{i}/{len(article_urls)}] Processing article...")
                    article_data = scraper.scrape_article(url)
                    if article_data:
                        scraper.articles_data.append(article_data)
                        write_article_to_csv(writer, article_data)

                        # Force data to disk after each article
                        csvfile.flush()

                    time.sleep(2)

        print(f"\nTotal articles scraped (selenium across all issues): {len(scraper.articles_data)}")
        print(f"Total article URLs encountered: {total_articles}")

        # Optionally, reuse URLs for cloudscraper if you still want METHOD 2
        selenium_article_urls = [a for a in []]  # placeholder; you can remove cloudscraper entirely

    finally:
        scraper.close()

    # If you no longer want cloudscraper, you can delete everything below this line.
    print("\n" + "=" * 60)
    print("METHOD 2: Cloudscraper (Optional, using Selenium URLs)")
    print("=" * 60)

    scraper2 = EmeraldArticleScraperCloudflare(issue_urls[0])

    try:
        # If you want to keep cloudscraper, you should populate selenium_article_urls above.
        scraper2.scrape_all_articles(selenium_article_urls)
        # No CSV writing here since you said you only need emerald_articles_selenium.csv

        print(
            f"\nTotal articles scraped (cloudscraper): {len(scraper2.articles_data)}"
        )

    except Exception as e:
        print(f"Error in cloudscraper method: {e}")
