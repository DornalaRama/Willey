import threading
import time
import csv
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import pandas as pd

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext


# ================== SCRAPER CLASS (HEADLESS SELENIUM) ==================

class FrontiersSociologyExtractor:
    def __init__(self, use_selenium=True, headless=True,
                 csv_filename='frontiers_articles_selenium_live.csv',
                 log_callback=None):
        self.base_url = "https://www.frontiersin.org"
        self.articles_url = "https://www.frontiersin.org/journals/sociology/articles"
        self.date_filter = "?publication-date=01%2F01%2F2020-12%2F12%2F2025"
        self.data = []

        self.csv_filename = csv_filename
        self._csv_initialized = False

        self.use_selenium = use_selenium
        self.driver = None

        # optional callback to send log messages to GUI
        self.log_callback = log_callback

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

    def log(self, msg):
        print(msg)
        if self.log_callback:
            self.log_callback(msg)

    def close(self):
        if self.driver:
            self.driver.quit()

    def _get_page_html(self, url, wait_time=3):
        if not self.use_selenium:
            raise RuntimeError("use_selenium=False, but _get_page_html called.")
        self.driver.get(url)
        time.sleep(wait_time)
        return self.driver.page_source

    # ---------- LIVE CSV HELPERS ----------
    def _init_csv_if_needed(self):
        if self._csv_initialized:
            return
        fieldnames = ['title', 'corresponding_author', 'email', 'url']
        with open(self.csv_filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
        self._csv_initialized = True
        self.log(f"[INFO] Initialized live CSV: {self.csv_filename}")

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
            self.driver.get(url)
            time.sleep(3)

            article_links = []
            article_elements = self.driver.find_elements(
                By.CSS_SELECTOR,
                "article.CardArticle.CardArticle--hasMetrics"
            )

            for art in article_elements:
                try:
                    link_el = art.find_element(By.CSS_SELECTOR, "a[href]")
                    href = link_el.get_attribute("href")
                    if href:
                        full_url = urljoin(self.base_url, href)
                        article_links.append(full_url)
                except Exception:
                    continue

            self.log(f"[DEBUG] Page {page_num}: found {len(article_links)} article links")
            return article_links

        except Exception as e:
            self.log(f"Error fetching article links from page {page_num}: {e}")
            return []

    def extract_article_data(self, article_url):
        """Extract title, corresponding author (with *), and email from individual article."""
        try:
            html = self._get_page_html(article_url, wait_time=4)
            soup = BeautifulSoup(html, 'html.parser')

            # Title: card title or main H1
            title_elem = soup.find('h2', class_='CardArticle__title')
            if not title_elem:
                title_elem = soup.find('h1')
            title = title_elem.get_text(strip=True) if title_elem else "N/A"

            corresponding_author = "N/A"
            corresponding_email = "N/A"

            # corresponding author: <p class="PeopleListItem__name notranslate"> with <sup>*</sup>
            people_items = soup.find_all('p', class_='PeopleListItem__name notranslate')
            for item in people_items:
                has_star = False
                for sup in item.find_all('sup'):
                    if '*' in sup.get_text(strip=True):
                        has_star = True
                        break
                if has_star:
                    # remove all sup tags to leave only clean name text
                    for sup in item.find_all('sup'):
                        sup.decompose()
                    corresponding_author = item.get_text(strip=True)
                    break

            # optional fallback: PeopleLink with *
            if corresponding_author == "N/A":
                author_links = soup.find_all('a', class_='PeopleLink')
                for author_link in author_links:
                    sup_elem = author_link.find('sup')
                    if sup_elem and '*' in sup_elem.get_text():
                        name_elem = author_link.find('span', class_='notranslate')
                        if name_elem:
                            corresponding_author = name_elem.get_text(strip=True)
                            break

            # email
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
            self.log(f"Error extracting data from {article_url}: {e}")
            return None

    def get_total_pages(self):
        """Determine total number of pages from the first listing page."""
        try:
            url = f"{self.articles_url}{self.date_filter}"
            html = self._get_page_html(url, wait_time=3)
            soup = BeautifulSoup(html, 'html.parser')

            max_page = 1
            page_buttons = soup.find_all('button')
            for btn in page_buttons:
                try:
                    page_num = int(btn.get_text(strip=True))
                    max_page = max(max_page, page_num)
                except ValueError:
                    continue

            self.log(f"[DEBUG] Detected max_page = {max_page}")
            return max_page
        except Exception as e:
            self.log(f"Error detecting total pages: {e}")
            return 1

    def scrape_all_articles(self, max_pages=None):
        self.log("Starting scraping process...")

        if max_pages is None:
            max_pages = self.get_total_pages()
            self.log(f"Total pages detected: {max_pages}")

        for page in range(1, max_pages + 1):
            self.log(f"\nProcessing page {page}...")
            article_links = self.get_article_links(page)
            self.log(f"Found {len(article_links)} articles on page {page}")

            for idx, link in enumerate(article_links, 1):
                self.log(f"  Extracting article {idx}/{len(article_links)}...")
                article_data = self.extract_article_data(link)

                if article_data:
                    self.data.append(article_data)
                    self.write_row_live(article_data)
                    self.log("   ✓ written")
                else:
                    self.log("   ✗")

                time.sleep(1.5)

            time.sleep(2)

        self.log(f"\nTotal articles extracted: {len(self.data)}")
        return self.data


# ================== TKINTER GUI (HEADLESS) ==================

class FrontiersGUI:
    def __init__(self, master):
        self.master = master
        master.title("Frontiers Sociology Scraper")
        master.geometry("700x500")

        # Max pages
        tk.Label(master, text="Max pages to scrape:").grid(row=0, column=0, sticky="w", padx=10, pady=5)
        self.max_pages_var = tk.StringVar(value="2")
        tk.Entry(master, textvariable=self.max_pages_var, width=10).grid(row=0, column=1, sticky="w", pady=5)

        # Output CSV
        tk.Label(master, text="Output CSV file:").grid(row=1, column=0, sticky="w", padx=10, pady=5)
        self.csv_path_var = tk.StringVar(value="frontiers_articles_selenium_live.csv")
        tk.Entry(master, textvariable=self.csv_path_var, width=40).grid(row=1, column=1, sticky="w", pady=5)
        tk.Button(master, text="Browse", command=self.browse_csv).grid(row=1, column=2, padx=5, pady=5)

        # Start button
        self.start_button = tk.Button(master, text="Start scraping", command=self.start_scraping_thread)
        self.start_button.grid(row=2, column=0, columnspan=3, pady=10)

        # Log box
        tk.Label(master, text="Log:").grid(row=3, column=0, sticky="nw", padx=10)
        self.log_box = scrolledtext.ScrolledText(master, width=80, height=20, state="normal")
        self.log_box.grid(row=4, column=0, columnspan=3, padx=10, pady=5, sticky="nsew")

        master.grid_rowconfigure(4, weight=1)
        master.grid_columnconfigure(1, weight=1)

        self.scraper_thread = None

    def browse_csv(self):
        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if filename:
            self.csv_path_var.set(filename)

    def log(self, msg):
        self.log_box.insert(tk.END, msg + "\n")
        self.log_box.see(tk.END)
        self.master.update_idletasks()

    def start_scraping_thread(self):
        if self.scraper_thread and self.scraper_thread.is_alive():
            messagebox.showinfo("Info", "Scraping is already running.")
            return

        try:
            max_pages = int(self.max_pages_var.get().strip())
        except ValueError:
            messagebox.showerror("Error", "Max pages must be an integer.")
            return

        csv_path = self.csv_path_var.get().strip()
        if not csv_path:
            messagebox.showerror("Error", "Please specify an output CSV file.")
            return

        self.log_box.delete(1.0, tk.END)
        self.log(f"Starting scraping with max_pages={max_pages}, CSV={csv_path}")

        self.start_button.config(state="disabled")
        self.scraper_thread = threading.Thread(
            target=self.run_scraper,
            args=(max_pages, csv_path),
            daemon=True
        )
        self.scraper_thread.start()

    def run_scraper(self, max_pages, csv_path):
        scraper = FrontiersSociologyExtractor(
            use_selenium=True,
            headless=True,          # headless mode
            csv_filename=csv_path,
            log_callback=self.log
        )
        try:
            scraper.scrape_all_articles(max_pages=max_pages)
            self.log("Scraping finished.")
            messagebox.showinfo("Done", "Scraping completed successfully.")
        except Exception as e:
            self.log(f"ERROR: {e}")
            messagebox.showerror("Error", str(e))
        finally:
            scraper.close()
            self.start_button.config(state="normal")


if __name__ == "__main__":
    root = tk.Tk()
    app = FrontiersGUI(root)
    root.mainloop()
