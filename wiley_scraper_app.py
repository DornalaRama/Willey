import csv
import time
import subprocess
import threading
from tkinter import *
from tkinter import ttk, messagebox, filedialog, scrolledtext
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
    """Detect Chrome major version (Windows registry)."""
    try:
        result = subprocess.run(
            [
                "reg",
                "query",
                "HKEY_CURRENT_USER\\Software\\Google\\Chrome\\BLBeacon",
                "/v",
                "version",
            ],
            capture_output=True,
            text=True,
            shell=True,
        )
        if result.returncode == 0:
            version_str = result.stdout.split()[-1].split(".")[0]
            return int(version_str)
    except Exception:
        pass
    return 144  # Fallback


class WileyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Wiley Journal Scraper")
        self.root.geometry("950x620")

        self.driver = None
        self.scraping = False

        # Default URLs
        default_urls = "\n".join(
            [
                "https://onlinelibrary.wiley.com/toc/15516709/2020/44/12",
                "https://onlinelibrary.wiley.com/toc/15516709/2020/44/11",
            ]
        )

        Label(root, text="TOC URLs (one per line):").pack(pady=5)
        self.url_text = Text(root, height=8, width=110)
        self.url_text.pack(pady=5)
        self.url_text.insert("1.0", default_urls)

        bottom_frame = Frame(root)
        bottom_frame.pack(fill=X, pady=5)

        Label(bottom_frame, text="Output CSV:").pack(side=LEFT, padx=(10, 5))
        self.csv_path = StringVar(value="wiley_articles_extract.csv")
        Entry(bottom_frame, textvariable=self.csv_path, width=55).pack(side=LEFT)
        Button(bottom_frame, text="Browse", command=self.browse_csv).pack(
            side=LEFT, padx=5
        )

        controls = Frame(root)
        controls.pack(pady=10)
        Button(
            controls,
            text="🚀 Start Scraping",
            command=self.start_scraping,
            bg="green",
            fg="white",
        ).pack(side=LEFT, padx=5)
        Button(
            controls,
            text="🛑 Stop",
            command=self.stop_scraping,
            bg="red",
            fg="white",
        ).pack(side=LEFT, padx=5)

        Label(root, text="Progress Log:").pack(anchor=W, padx=10)
        self.log_text = scrolledtext.ScrolledText(root, height=16, width=110)
        self.log_text.pack(padx=10, pady=5, fill=BOTH, expand=True)

    def log(self, msg: str):
        self.log_text.insert(END, msg + "\n")
        self.log_text.see(END)
        self.root.update_idletasks()

    def browse_csv(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if path:
            self.csv_path.set(path)

    def start_scraping(self):
        if self.scraping:
            return
        self.scraping = True
        t = threading.Thread(target=self.run_scraper, daemon=True)
        t.start()

    def stop_scraping(self):
        self.scraping = False
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
        self.log("🛑 Scraping stopped by user.")

    def run_scraper(self):
        import traceback
        import os

        try:
            self.log("DEBUG: run_scraper started")

            raw = self.url_text.get("1.0", END).strip()
            urls = [u.strip() for u in raw.splitlines() if u.strip()]
            self.log(f"DEBUG: URLs to process: {len(urls)}")
            if not urls:
                self.log("No URLs provided.")
                messagebox.showwarning("Warning", "Please enter at least one TOC URL.")
                return

            options = uc.ChromeOptions()
            options.add_argument("--start-maximized")
            options.add_argument("--disable-blink-features=AutomationControlled")

            chrome_major = get_chrome_version()
            self.log(f"DEBUG: Using Chrome major version {chrome_major}")
            self.driver = MyChrome(version_main=chrome_major, options=options)

            articles_data = []

            for base_url in urls:
                if not self.scraping:
                    break

                self.log(f"\n=== Processing issue URL: {base_url} ===")
                self.driver.get(base_url)
                time.sleep(5)

                page_source = self.driver.page_source
                soup = BeautifulSoup(page_source, "html.parser")

                # Save HTML for debugging (only first URL once)
                try:
                    debug_path = os.path.abspath("toc_debug.html")
                    with open(debug_path, "w", encoding="utf-8") as f:
                        f.write(page_source)
                    self.log(f"DEBUG: Saved TOC HTML to {debug_path}")
                except Exception as e:
                    self.log(f"DEBUG: Could not save toc_debug.html: {e}")

                # Check if our original class exists at all
                sample = soup.find("a", class_="issue-item__title visitable")
                if sample:
                    self.log("DEBUG: sample title with class 'issue-item__title visitable' FOUND.")
                else:
                    self.log(
                        "DEBUG: NO 'issue-item__title visitable' link in HTML for this URL."
                    )

                # Main selector (same as your old working code)
                article_links = soup.find_all(
                    "a", {"class": "issue-item__title visitable"}
                )
                self.log(f"DEBUG: Found {len(article_links)} articles (old selector).")

                # Fallback selector if the first one finds nothing
                if not article_links:
                    article_links = soup.select("a.issue-item__title.visitable")
                    self.log(
                        f"DEBUG: Found {len(article_links)} articles with CSS fallback."
                    )

                self.log(
                    f"DEBUG: Total article link elements to process: {len(article_links)}"
                )

                for i, article_link in enumerate(article_links, 1):
                    if not self.scraping:
                        break

                    article_url = article_link.get("href")
                    if not article_url:
                        continue

                    title_tag = article_link.find("h2")
                    title = title_tag.get_text(strip=True) if title_tag else ""

                    full_article_url = f"https://onlinelibrary.wiley.com{article_url}"
                    self.log(
                        f"Processing {i}/{len(article_links)}: {title[:60]}..."
                    )

                    self.driver.get(full_article_url)
                    time.sleep(6)

                    article_page_source = self.driver.page_source
                    article_soup = BeautifulSoup(article_page_source, "html.parser")

                    article_title_elem = article_soup.find(
                        "h1", {"class": "citation__title"}
                    )
                    article_title = (
                        article_title_elem.get_text(strip=True)
                        if article_title_elem
                        else title
                    )

                    corresponding_labels = article_soup.find_all(
                        "p", class_="author-type mb-1"
                    )
                    found_author = False

                    for label in corresponding_labels:
                        if "Corresponding Author" in label.get_text(strip=True):
                            author_name_p = label.find_next_sibling(
                                "p", class_="author-name"
                            )
                            if author_name_p:
                                author_name = author_name_p.get_text(strip=True)

                                email_link = (
                                    author_name_p.find_next_sibling(
                                        "a", class_="sm-account__link"
                                    )
                                    or label.parent.find(
                                        "a", class_="sm-account__link"
                                    )
                                    or article_soup.find(
                                        "a",
                                        href=lambda x: x
                                        and x.startswith("mailto:"),
                                    )
                                )

                                email = ""
                                if email_link:
                                    href = email_link.get("href", "")
                                    if href.startswith("mailto:"):
                                        email = href.replace("mailto:", "").strip()
                                    else:
                                        email_span = email_link.find("span")
                                        if email_span:
                                            email = email_span.get_text(strip=True)

                                if email and "@" in email:
                                    articles_data.append(
                                        {
                                            "Title": article_title,
                                            "Author Name": author_name,
                                            "Email": email,
                                            "Article URL": full_article_url,
                                        }
                                    )
                                    self.log(f"✓ Found: {author_name} - {email}")
                                    found_author = True
                                    break

                    if not found_author:
                        self.log(
                            f"✗ No corresponding author email found for: "
                            f"{article_title[:60]}..."
                        )

            self.log(f"DEBUG: Total records collected: {len(articles_data)}")

            if self.scraping and articles_data:
                csv_filename = self.csv_path.get()
                with open(csv_filename, "w", newline="", encoding="utf-8") as csvfile:
                    fieldnames = ["Title", "Author Name", "Email", "Article URL"]
                    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(articles_data)

                self.log(f"\n✓ Successfully extracted {len(articles_data)} records!")
                self.log(f"✓ CSV saved: {csv_filename}")
                messagebox.showinfo(
                    "Done!",
                    f"Successfully extracted {len(articles_data)} records.\n\n"
                    f"CSV saved at:\n{csv_filename}",
                )
            elif self.scraping:
                self.log("✗ No corresponding authors with emails found.")
                messagebox.showwarning(
                    "Done!", "No corresponding authors with emails found."
                )

        except Exception as e:
            self.log("❌ ERROR in thread:")
            self.log(str(e))
            self.log(traceback.format_exc())
            try:
                messagebox.showerror("Error", str(e))
            except Exception:
                pass
        finally:
            self.scraping = False
            if self.driver:
                try:
                    self.driver.quit()
                except Exception:
                    pass
            self.log("Done (thread finished).")


if __name__ == "__main__":
    root = Tk()
    app = WileyApp(root)
    root.mainloop()
