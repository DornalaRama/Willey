import time
import os
import pandas as pd
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import csv

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager


class FrontiersSociologyExtractor:
    def __init__(self, use_selenium=True, headless=True,
                 csv_filename='frontiers_articles_selenium_live.csv'):
        self.base_url = "https://www.frontiersin.org"
        self.articles_url = "https://www.frontiersin.org/journals/sociology/articles"
        # EXACTLY as in your example link:
        # https://www.frontiersin.org/journals/sociology/articles?publication-date=01%2F01%2F2025-31%2F12%2F2025&page=2
        self.date_filter = "?publication-date=01%2F01%2F2020-31%2F12%2F2020"
        self.data = []

        # --- OUTPUT FOLDER SETTINGS ---
        self.output_folder = os.path.join("output", "frontier")
        os.makedirs(self.output_folder, exist_ok=True)

        # live CSV writing
        self.csv_filename = os.path.join(
            self.output_folder,
            csv_filename
        )
        self._csv_initialized = False

        self.use_selenium = use_selenium
        self.driver = None

        if self.use_selenium:
            options = Options()
            if headless:
                options.add_argument("--headless=new")
            options.add_argument("--disable-gpu")
            options.add_argument("--no-sandbox")
            options.add_argument("--window-size=1920,1080")
            options.add_argument(
                "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
            self.driver = webdriver.Chrome(
                service=Service(ChromeDriverManager().install()),
                options=options
            )

    def close(self):
        if self.driver:
            self.driver.quit()

    # ---------- GENERIC PAGE LOAD WITH RETRIES ----------
    def _load_url_with_retries(self, url, wait_time=4, max_retries=3):
        """
        Use Selenium to GET a URL, retrying if the page shows a generic
        'Internal Server Error' or similar server-side message.
        """
        for attempt in range(1, max_retries + 1):
            try:
                print(f"[INFO] Loading URL (attempt {attempt}/{max_retries}): {url}")
                self.driver.get(url)
                time.sleep(wait_time)

                html = self.driver.page_source
                # crude check for server error text in HTML
                if "Internal Server Error" in html or "Server Error" in html:
                    print("[WARN] Page content indicates a server error. Retrying...")
                    time.sleep(3 * attempt)
                    continue

                return html
            except Exception as e:
                print(f"[ERROR] Exception loading URL (attempt {attempt}): {e}")
                time.sleep(3 * attempt)

        print("[ERROR] Failed to load URL after retries, returning last page source.")
        return self.driver.page_source

    def _get_page_html(self, url, wait_time=3):
        if not self.use_selenium:
            raise RuntimeError("use_selenium=False, but _get_page_html called.")
        return self._load_url_with_retries(url, wait_time=wait_time, max_retries=3)

    # ---------- LIVE CSV HELPERS ----------
    def _init_csv_if_needed(self):
        if self._csv_initialized:
            return
        fieldnames = ['title', 'corresponding_author', 'email', 'url']
        with open(self.csv_filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
        self._csv_initialized = True
        print(f"[INFO] Initialized live CSV: {self.csv_filename}")

    def write_row_live(self, row_dict):
        self._init_csv_if_needed()
        fieldnames = ['title', 'corresponding_author', 'email', 'url']
        with open(self.csv_filename, 'a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writerow(row_dict)

    # ---------- SCRAPING METHODS ----------
    def get_article_links(self, page_num=1):
        """
        Extract article links from the articles list page.
        Uses <article class="CardArticle CardArticle--hasMetrics"><a href="...">
        """
        url = f"{self.articles_url}{self.date_filter}&page={page_num}"
        try:
            html = self._get_page_html(url, wait_time=5)

            article_links = []
            # Use BeautifulSoup on listing page as well
            soup = BeautifulSoup(html, 'html.parser')
            article_elements = soup.select("article.CardArticle.CardArticle--hasMetrics a[href]")

            for link_el in article_elements:
                href = link_el.get("href")
                if href:
                    full_url = urljoin(self.base_url, href)
                    article_links.append(full_url)

            print(f"[DEBUG] Page {page_num}: found {len(article_links)} article links")
            return article_links

        except Exception as e:
            print(f"[ERROR] Error fetching article links from page {page_num}: {e}")
            return []

    def extract_article_data(self, article_url):
        """Extract title, corresponding author (with *), and email from individual article."""
        try:
            html = self._get_page_html(article_url, wait_time=5)
            soup = BeautifulSoup(html, 'html.parser')

            # Title: card title or main H1
            title_elem = soup.find('h2', class_='CardArticle__title')
            if not title_elem:
                title_elem = soup.find('h1')
            title = title_elem.get_text(strip=True) if title_elem else "N/A"

            corresponding_author = "N/A"
            corresponding_email = "N/A"

            # --- CORRESPONDING AUTHOR ---
            people_items = soup.find_all('p', class_='PeopleListItem__name notranslate')
            for item in people_items:
                has_star = False
                for sup in item.find_all('sup'):
                    if '*' in sup.get_text(strip=True):
                        has_star = True
                        break
                if has_star:
                    for sup in item.find_all('sup'):
                        sup.decompose()
                    corresponding_author = item.get_text(strip=True)
                    break

            # Optional fallback
            if corresponding_author == "N/A":
                author_links = soup.find_all('a', class_='PeopleLink')
                for author_link in author_links:
                    sup_elem = author_link.find('sup')
                    if sup_elem and '*' in sup_elem.get_text():
                        name_elem = author_link.find('span', class_='notranslate')
                        if name_elem:
                            corresponding_author = name_elem.get_text(strip=True)
                            break

            # --- EMAIL ---
            email_link = soup.find('a', class_='email-link')
            if email_link:
                href = email_link.get('href', '')
                if href.startswith('mailto:'):
                    corresponding_email = href.replace('mailto:', '')
                else:
                    corresponding_email = email_link.get_text(strip=True)

            if corresponding_email == "N/A":
                all_links = soup.find_all('a')
                for link in all_links:
                    href = link.get('href', '')
                    if href and 'mailto:' in href:
                        corresponding_email = href.replace('mailto:', '')
                        break

            return {
                'title': title,
                'corresponding_author': corresponding_author,
                'email': corresponding_email,
                'url': article_url
            }

        except Exception as e:
            print(f"[ERROR] Error extracting data from {article_url}: {e}")
            return None

    def get_total_pages(self):
        """Determine total number of pages from the first listing page."""
        try:
            url = f"{self.articles_url}{self.date_filter}"
            html = self._get_page_html(url, wait_time=5)
            soup = BeautifulSoup(html, 'html.parser')

            max_page = 1
            page_buttons = soup.find_all('button')
            for btn in page_buttons:
                try:
                    page_num = int(btn.get_text(strip=True))
                    max_page = max(max_page, page_num)
                except ValueError:
                    continue

            print(f"[DEBUG] Detected max_page = {max_page}")
            return max_page
        except Exception as e:
            print(f"[ERROR] Error detecting total pages: {e}")
            return 1

    def scrape_all_articles(self, start_page=2, max_pages=None):
        """
        Scrape starting from start_page (default 2) up to max_pages.
        If max_pages is None, uses get_total_pages() as an upper bound.
        Stops early if a page returns zero article links.
        """
        print("Starting scraping process...")

        if max_pages is None:
            max_pages = self.get_total_pages()
            print(f"Total pages detected: {max_pages}")

        current_page = start_page

        while current_page <= max_pages:
            print(f"\nProcessing page {current_page}...")
            article_links = self.get_article_links(current_page)
            print(f"Found {len(article_links)} articles on page {current_page}")

            # Stop when no articles found on this page
            if not article_links:
                print(f"No articles found on page {current_page}. Stopping.")
                break

            for idx, link in enumerate(article_links, 1):
                print(f"  Extracting article {idx}/{len(article_links)}...", end=' ')
                article_data = self.extract_article_data(link)

                if article_data:
                    self.data.append(article_data)
                    self.write_row_live(article_data)
                    print("✓ (written)")
                else:
                    print("✗")

                # slow down between article pages
                time.sleep(2.5)

            current_page += 1
            # slow down between listing pages
            time.sleep(4)

        print(f"\n\nTotal articles extracted: {len(self.data)}")
        return self.data

    # Optional batch save
    def save_to_csv(self, filename=None):
        if not self.data:
            print("No data to save (in-memory)")
            return
        if filename is None:
            filename = self.csv_filename
        df = pd.DataFrame(self.data)
        df.to_csv(filename, index=False, encoding='utf-8')
        print(f"Data saved to {filename}")

    def save_to_excel(self, filename=None):
        if not self.data:
            print("No data to save")
            return

        if filename is None:
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = os.path.join(
                self.output_folder,
                f"frontiers_articles_{timestamp}.xlsx"
            )

        df = pd.DataFrame(self.data)
        df.to_excel(filename, index=False)
        print(f"Data saved to {filename}")


if __name__ == "__main__":
    extractor = FrontiersSociologyExtractor(
        use_selenium=True,
        headless=False,
        csv_filename='frontiers_articles_selenium_live.csv'
    )
    try:
        # Option A: start at page 2 and go until there are no more pages (bounded by detected total pages)
        # articles = extractor.scrape_all_articles(start_page=2, max_pages=None)

        # Option B: explicitly limit to pages 2–16
        articles = extractor.scrape_all_articles(start_page=2, max_pages=16)

        extractor.save_to_excel()
    finally:
        extractor.close()
