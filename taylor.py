import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import csv
import time
from bs4 import BeautifulSoup
import logging
import os
from datetime import datetime


# --- PATCH: safe Chrome wrapper to avoid WinError 6 ---
class SafeChrome(uc.Chrome):
    def __del__(self):
        try:
            try:
                if hasattr(self, "service") and self.service and self.service.process:
                    self.service.process.kill()
            except Exception:
                pass
            try:
                super().quit()
            except OSError:
                pass
        except Exception:
            pass
# --- END PATCH ---


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class TandFArticleScraper:
    def __init__(self, csv_filename='gacr20_volume32_all_issues.csv', output_dir='output'):
        self.articles_data = []
        self.driver = None

        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        self.csv_filename = os.path.join(self.output_dir, csv_filename)
        self.fieldnames = ['Issue', 'Article Title', 'Article URL', 'Author Name', 'Email']
        self._init_csv()

    def _init_csv(self):
        try:
            if not os.path.exists(self.csv_filename) or os.path.getsize(self.csv_filename) == 0:
                with open(self.csv_filename, 'w', newline='', encoding='utf-8') as csvfile:
                    writer = csv.DictWriter(csvfile, fieldnames=self.fieldnames)
                    writer.writeheader()
                logger.info(f"CSV initialized: {self.csv_filename}")
        except Exception as e:
            logger.error(f"Error initializing CSV: {e}")

    def save_single_record(self, record):
        try:
            with open(self.csv_filename, 'a', newline='', encoding='utf-8') as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=self.fieldnames)
                writer.writerow(record)
            logger.info(f"✅ IMMEDIATELY SAVED: {record['Author Name']} -> {record['Email']}")
            self.articles_data.append(record)
        except Exception as e:
            logger.error(f"❌ FAILED to save record {record['Author Name']}: {e}")

    def _build_options(self):
        options = uc.ChromeOptions()
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-blink-features=AutomationControlled")
        return options

    def setup_driver(self):
        """Setup undetected Chrome using webdriver-manager's matching driver binary."""
        try:
            options = self._build_options()

            driver_path = ChromeDriverManager().install()
            logger.info(f"Using ChromeDriver from webdriver-manager: {driver_path}")

            self.driver = SafeChrome(
                driver_executable_path=driver_path,
                options=options
            )

            try:
                self.driver.execute_script(
                    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
                )
            except Exception:
                pass

            logger.info(
                f"Driver initialized successfully. Chrome: "
                f"{self.driver.capabilities.get('browserVersion', 'unknown')}"
            )

        except Exception as e:
            logger.error(f"Error initializing driver: {e}")
            raise

    def accept_cookies_if_present(self):
        try:
            btn = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((By.XPATH, "//button[normalize-space()='Accept all']"))
            )
            btn.click()
            logger.info("Cookie banner accepted.")
        except Exception:
            pass

    def get_article_list(self, url):
        try:
            logger.info(f"Navigating to: {url}")
            self.driver.get(url)
            self.accept_cookies_if_present()

            WebDriverWait(self.driver, 15).until(
                EC.presence_of_all_elements_located((By.CLASS_NAME, "hlFld-Title"))
            )
            time.sleep(2)

            articles = []
            soup = BeautifulSoup(self.driver.page_source, 'html.parser')
            article_elements = soup.find_all('span', class_='hlFld-Title')

            for article_elem in article_elements:
                link_parent = article_elem.find_parent('a')
                if link_parent and link_parent.get('href'):
                    title = article_elem.get_text(strip=True)
                    art_url = link_parent.get('href')
                    if not art_url.startswith('http'):
                        art_url = 'https://www.tandfonline.com' + art_url
                    articles.append({'title': title, 'url': art_url})
                    logger.info(f"Found article: {title}")

            return articles

        except Exception as e:
            logger.error(f"Error getting article list: {e}")
            return []

    def get_corresponding_author_email(self, article_url):
        try:
            logger.info(f"Fetching: {article_url}")
            self.driver.get(article_url)
            self.accept_cookies_if_present()

            WebDriverWait(self.driver, 15).until(
                EC.presence_of_all_elements_located((By.CLASS_NAME, "NLM_article-title"))
            )
            time.sleep(2)

            soup = BeautifulSoup(self.driver.page_source, 'html.parser')

            title_elem = soup.find('span', class_='NLM_article-title')
            title = title_elem.get_text(strip=True) if title_elem else "N/A"

            corresponding_authors = []
            author_links = soup.find_all('a', class_='author')

            for author_link in author_links:
                envelope_icon = author_link.find('i', class_='fa fa-envelope')
                if not envelope_icon:
                    continue

                author_name = author_link.get_text(strip=True).replace('\n', '').strip()
                author_name = author_name.replace('✉', '').strip()

                email = "N/A"
                parent = author_link.find_parent()
                corr_email_elem = None

                if parent:
                    corr_email_elem = parent.find('span', class_='corr-email')

                if not corr_email_elem:
                    ancestor = author_link.find_parent('div')
                    if ancestor:
                        corr_email_elem = ancestor.find('span', class_='corr-email')

                if corr_email_elem:
                    email_link = corr_email_elem.find('a')
                    if email_link and email_link.get('href', '').startswith('mailto:'):
                        email = email_link.get('href').replace('mailto:', '').strip()
                    elif email_link:
                        email = email_link.get_text(strip=True)

                if email and email != "N/A":
                    corresponding_authors.append({'name': author_name, 'email': email})
                    logger.info(f"Corresponding author: {author_name} -> {email}")

            return title, corresponding_authors

        except Exception as e:
            logger.error(f"Error extracting authors from {article_url}: {e}")
            return "N/A", []

    def scrape_issue(self, url, issue_num):
        logger.info(f"\n{'='*60}")
        logger.info(f"Processing Issue {issue_num}: {url}")
        logger.info(f"{'='*60}")

        try:
            articles = self.get_article_list(url)
            logger.info(f"Issue {issue_num}: Found {len(articles)} articles")
            issue_articles_processed = 0

            for idx, article in enumerate(articles, 1):
                logger.info(f"Issue {issue_num} - Article {idx}/{len(articles)}: {article['title'][:60]}...")

                try:
                    title, authors = self.get_corresponding_author_email(article['url'])

                    if authors:
                        for author in authors:
                            record = {
                                'Issue': issue_num,
                                'Article Title': title,
                                'Article URL': article['url'],
                                'Author Name': author['name'],
                                'Email': author['email']
                            }
                            self.save_single_record(record)

                        issue_articles_processed += 1
                        logger.info(f"✅ SAVED {len(authors)} authors for article")
                    else:
                        logger.info(f"No corresponding authors with email for: {title}")

                except Exception as article_error:
                    logger.warning(f"Issue {issue_num} - Article {idx} error: {article_error}")
                    continue

                time.sleep(1)

            logger.info(f"Issue {issue_num} completed: {issue_articles_processed} articles saved")
            return issue_articles_processed

        except Exception as e:
            logger.error(f"Error scraping issue {issue_num}: {e}")
            return 0

    def scrape_all_issues(self, urls):
        total_processed = 0

        try:
            self.setup_driver()

            if not self.driver:
                logger.error("Driver not initialized. Aborting.")
                return []

            first_url = urls[0]
            logger.info(f"Solving Cloudflare on first issue: {first_url}")
            self.driver.get(first_url)
            input("\nSolve Cloudflare/'I am not a robot' if shown, then press Enter...")
            self.accept_cookies_if_present()
            time.sleep(2)

            for idx, url in enumerate(urls, 1):
                issue_num = str(idx)
                processed = self.scrape_issue(url, issue_num)
                total_processed += processed

                if idx < len(urls):
                    logger.info("Waiting 3s before next issue...")
                    time.sleep(3)

            logger.info(f"All issues done. Total articles saved: {total_processed}")
            return self.articles_data

        except Exception as e:
            logger.error(f"Scraping error: {e}")
            return []

        finally:
            if self.driver:
                try:
                    self.driver.quit()
                    time.sleep(0.5)
                except Exception:
                    pass
                logger.info("Driver closed")

    def save_to_csv(self):
        try:
            logger.info(f"\n{'='*60}")
            logger.info(f"FINAL SUMMARY - {self.csv_filename}")
            logger.info(f"Total records in memory: {len(self.articles_data)}")

            if os.path.exists(self.csv_filename):
                with open(self.csv_filename, 'r', encoding='utf-8') as f:
                    lines = f.readlines()
                    csv_records = len(lines) - 1
                    logger.info(f"Total records in CSV: {csv_records}")

            logger.info(f"CSV file ready: {self.csv_filename}")
            logger.info(f"{'='*60}")
        except Exception as e:
            logger.error(f"Error generating final stats: {e}")


if __name__ == "__main__":
    urls = ["https://www.tandfonline.com/toc/tpal20/49/4?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/49/3?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/49/2?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/49/1?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/48/4?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/48/3?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/48/2?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/48/1?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/47/4?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/47/3?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/47/2?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/47/1?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/46/4?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/46/3?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/46/2?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/46/1?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/45/4?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/45/3?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/45/2?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/45/1?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/44/4?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/44/3?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/44/2?nav=tocList",
"https://www.tandfonline.com/toc/tpal20/44/1?nav=tocList",
]

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"gacr20_volume43_all_issues_{timestamp}.csv"

    scraper = TandFArticleScraper(csv_filename=filename, output_dir="taylor")
    logger.info(f"🚀 Starting scraping - Results saved to: {os.path.join('taylor', filename)}")

    data = scraper.scrape_all_issues(urls)
    scraper.save_to_csv()

    if data:
        logger.info("\n🎉 Scraping COMPLETED SUCCESSFULLY!")
        logger.info(f"📊 Final CSV: {os.path.join('taylor', filename)}")
    else:
        logger.warning("No data scraped")