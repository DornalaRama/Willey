from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import csv
import time
import random
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter
import os
from datetime import datetime


class ArticleScraper:
    """
    Scraper for extracting article data from De Gruyter Brill journal pages.
    Extracts: Title, Author Name, and Email (only for authors with EMAIL icon).
    Writes data immediately to Excel after each extraction.
    """

    def __init__(self, headless=False):
        """Initialize the Selenium WebDriver with Chrome options."""

        # Create an output folder for this journal
        self.output_dir = os.path.join(os.getcwd(), "degruyter")
        os.makedirs(self.output_dir, exist_ok=True)
        print(f"✓ Output folder: {self.output_dir}")

        self.chrome_options = Options()
        if headless:
            self.chrome_options.add_argument("--headless")
        self.chrome_options.add_argument("--disable-gpu")
        self.chrome_options.add_argument("--window-size=1920,1080")
        self.chrome_options.add_argument("--no-sandbox")
        self.chrome_options.add_argument("--disable-dev-shm-usage")
        # Add user agent to avoid detection
        self.chrome_options.add_argument(
            "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

        self.driver = None
        self.wait = None

        # All issue URLs to scrape
        self.issue_urls = ["https://www.degruyterbrill.com/journal/key/auk/47/2/html",
"https://www.degruyterbrill.com/journal/key/auk/47/1/html",
"https://www.degruyterbrill.com/journal/key/auk/46/2/html",
"https://www.degruyterbrill.com/journal/key/auk/46/1/html",
"https://www.degruyterbrill.com/journal/key/auk/45/2/html",
"https://www.degruyterbrill.com/journal/key/auk/45/1/html",
"https://www.degruyterbrill.com/journal/key/auk/44/2/html",
"https://www.degruyterbrill.com/journal/key/auk/44/1/html",
"https://www.degruyterbrill.com/journal/key/auk/43/2/html",
"https://www.degruyterbrill.com/journal/key/auk/43/1/html",
"https://www.degruyterbrill.com/journal/key/auk/42/2/html",
"https://www.degruyterbrill.com/journal/key/auk/42/1/html",]

        # Excel workbook and sheet
        self.workbook = None
        self.worksheet = None
        self.current_row = 1
        self.filename = None

    def start_driver(self):
        """Start the Chrome WebDriver."""
        try:
            self.driver = webdriver.Chrome(options=self.chrome_options)
            self.wait = WebDriverWait(self.driver, 10)
            print("✓ WebDriver started successfully")
        except Exception as e:
            print(f"✗ Error starting WebDriver: {e}")
            raise

    def close_driver(self):
        """Close the Chrome WebDriver."""
        if self.driver:
            self.driver.quit()
            print("✓ WebDriver closed")

    def initialize_excel(self, base_filename="agph_articles_105_to_107"):
        """
        Create a new Excel file for this run with a unique timestamp in the filename.
        Example: agph_articles_105_to_107_20260320_160501.xlsx
        """
        try:
            # Add timestamp to filename so each run is a new file
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            excel_name = f"{base_filename}_{timestamp}.xlsx"

            # Full path
            self.filename = os.path.join(self.output_dir, excel_name)

            # Always create a new workbook for each run
            self.workbook = Workbook()
            # Remove the default sheet to keep things clean
            default_sheet = self.workbook.active
            self.workbook.remove(default_sheet)
            print(f"✓ New workbook created: {self.filename}")

            # Create a single sheet for this run
            sheet_name = "RunData"
            self.worksheet = self.workbook.create_sheet(title=sheet_name)
            print(f"✓ New sheet created for this run: {sheet_name}")

            # Write header row
            headers = ['Title', 'Author Name', 'Email', 'Issue URL']
            for col_num, header in enumerate(headers, 1):
                self.worksheet.cell(row=1, column=col_num, value=header)

            self.current_row = 2  # Start writing data from row 2

            # Save immediately to create file
            self.workbook.save(self.filename)
            print(f"✓ Excel file created: {self.filename}")

        except Exception as e:
            print(f"✗ Error initializing Excel: {e}")
            raise

    def write_to_excel_immediately(self, article_data):
        """Write article data to Excel immediately after extraction."""
        try:
            self.worksheet.cell(row=self.current_row, column=1, value=article_data.get('title', ''))
            self.worksheet.cell(row=self.current_row, column=2, value=article_data.get('author_name', ''))
            self.worksheet.cell(row=self.current_row, column=3, value=article_data.get('email', ''))
            self.worksheet.cell(row=self.current_row, column=4, value=article_data.get('issue_url', ''))

            # Save immediately
            self.workbook.save(self.filename)
            print(f"  ✓ Written to Excel row {self.current_row}")

            self.current_row += 1

        except Exception as e:
            print(f"  ✗ Error writing to Excel: {e}")

    def get_article_links(self, issue_url):
        """
        Navigate to one issue page and extract all article links.
        Returns a list of tuples: (article_title, article_url)
        """
        article_links = []

        try:
            print(f"\n📖 Navigating to: {issue_url}")
            self.driver.get(issue_url)
            time.sleep(3)  # Wait for page to load

            # Wait for content to load
            self.wait.until(
                EC.presence_of_element_located((By.CLASS_NAME, "text-dark"))
            )

            # Find all article links with class "text-dark" and href attribute
            links = self.driver.find_elements(
                By.CSS_SELECTOR,
                'a.text-dark[href*="/document/doi/"]'
            )

            print(f"✓ Found {len(links)} article links")

            for link in links:
                try:
                    title = link.get_attribute("title") or link.text.strip()
                    href = link.get_attribute("href")

                    if title and href and '/document/doi/' in href:
                        article_links.append((title, href))
                        print(f"  - {title[:60]}...")
                except Exception as e:
                    print(f"  ⚠ Error processing link: {e}")
                    continue

        except TimeoutException:
            print("✗ Timeout waiting for page to load")
        except Exception as e:
            print(f"✗ Error getting article links from {issue_url}: {e}")

        return article_links

    def extract_article_data(self, article_url):
        """
        Navigate to an article page and extract title, author name, and email.
        Only authors that have the EMAIL icon are considered.
        """
        article_data = {
            'title': '',
            'author_name': '',
            'email': ''
        }

        try:
            self.driver.get(article_url)
            time.sleep(2)
            time.sleep(random.uniform(1, 2))

            # ----- TITLE -----
            try:
                title_element = self.wait.until(
                    EC.presence_of_element_located(
                        (By.CSS_SELECTOR, "h1.title-dgb")
                    )
                )
                article_data['title'] = title_element.text.strip()
            except TimeoutException:
                try:
                    title_element = self.driver.find_element(
                        By.CSS_SELECTOR,
                        "h1 span.text-dark"
                    )
                    article_data['title'] = title_element.text.strip()
                except Exception:
                    article_data['title'] = "Title not found"

            # ----- AUTHOR + EMAIL tied to EMAIL icon -----
            try:
                # Find all EMAIL icons under span.contributor-dgb
                email_imgs = self.driver.find_elements(
                    By.CSS_SELECTOR,
                    "span.contributor-dgb img[alt*='EMAIL']"
                )

                if email_imgs:
                    # Take the first author that has an email icon
                    email_img = email_imgs[0]

                    # Go up to the containing span.contributor-dgb
                    contributor_span = email_img.find_element(
                        By.XPATH,
                        "./ancestor::span[contains(@class, 'contributor-dgb')]"
                    )

                    # Inside that span, find the author name button
                    name_button = contributor_span.find_element(
                        By.CSS_SELECTOR,
                        "button.displayName"
                    )
                    author_name = name_button.text.strip()

                    # Try to find a mailto link inside the same contributor span
                    try:
                        email_element = contributor_span.find_element(
                            By.CSS_SELECTOR,
                            "a[href^='mailto:']"
                        )
                    except NoSuchElementException:
                        # Fallback: search globally for mailto (if structure differs)
                        email_element = self.driver.find_element(
                            By.CSS_SELECTOR,
                            "a[href^='mailto:']"
                        )

                    email_href = email_element.get_attribute("href")
                    if email_href and email_href.lower().startswith("mailto:"):
                        email = email_href.replace("mailto:", "").strip()
                    else:
                        email = "Email not found"

                    article_data['author_name'] = author_name
                    article_data['email'] = email
                else:
                    # No EMAIL icon found on page
                    article_data['author_name'] = "Author not found"
                    article_data['email'] = "Email not found"

            except Exception as e:
                print(f"  ✗ Error extracting author/email: {e}")
                if not article_data['author_name']:
                    article_data['author_name'] = "Author not found"
                if not article_data['email']:
                    article_data['email'] = "Email not found"

            print(
                f"  ✓ Extracted: {article_data['title'][:40]}... | "
                f"{article_data['author_name']} | {article_data['email']}"
            )

        except Exception as e:
            print(f"  ✗ Error extracting data from {article_url}: {e}")

        return article_data

    def scrape_all_articles(self):
        """Scrape all issues and write to Excel immediately."""
        article_count = 0

        for issue_url in self.issue_urls:
            print("\n" + "=" * 60)
            print(f"ISSUE: {issue_url}")
            print("=" * 60)

            article_links = self.get_article_links(issue_url)

            if not article_links:
                print("⚠ No articles found for this issue!")
                continue

            print(f"\n📊 Starting extraction of {len(article_links)} articles...")

            for i, (title, url) in enumerate(article_links, 1):
                print(f"\n[{i}/{len(article_links)}] Processing: {title[:50]}...")
                article_data = self.extract_article_data(url)
                article_data['issue_url'] = issue_url

                # Write to Excel immediately
                self.write_to_excel_immediately(article_data)
                article_count += 1

                if i < len(article_links):
                    time.sleep(random.uniform(2, 4))

        return article_count

    def save_to_csv(self, articles, filename="articles_data.csv"):
        """Save the extracted article data to a CSV file (legacy method)."""
        if not articles:
            print("\n⚠ No data to save!")
            return

        try:
            with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
                fieldnames = ['Title', 'Author Name', 'Email', 'Issue URL']
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

                writer.writeheader()
                for article in articles:
                    writer.writerow({
                        'Title': article.get('title', ''),
                        'Author Name': article.get('author_name', ''),
                        'Email': article.get('email', ''),
                        'Issue URL': article.get('issue_url', '')
                    })

            print(f"\n✓ Data saved to {filename}")
            print(f"  Total articles: {len(articles)}")

        except Exception as e:
            print(f"\n✗ Error saving CSV: {e}")


def main():
    """Main function to run the article scraper."""
    print("=" * 60)
    print("De Gruyter Brill Article Scraper")
    print("=" * 60)

    scraper = ArticleScraper(headless=False)

    try:
        # Initialize Excel file (creates a new timestamped file for this run)
        scraper.initialize_excel("agph_articles_105_to_107")

        # Start browser
        scraper.start_driver()

        # Scrape all articles (writes to Excel immediately)
        article_count = scraper.scrape_all_articles()

        if article_count > 0:
            print("\n" + "=" * 60)
            print("EXTRACTION COMPLETE")
            print("=" * 60)
            print(f"✓ Total articles extracted: {article_count}")
            print(f"✓ Data saved to: {scraper.filename}")
        else:
            print("\n⚠ No articles were extracted!")

    except KeyboardInterrupt:
        print("\n\n⚠ Script interrupted by user")
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
    finally:
        scraper.close_driver()
        print("\n✓ Script completed")


if __name__ == "__main__":
    main()
