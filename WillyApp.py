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
    return 144

class WileyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Wiley Journal Scraper")
        self.root.geometry("800x600")
        
        # Variables
        self.toc_urls = StringVar(value="\n".join([
            "https://onlinelibrary.wiley.com/toc/15516709/2020/44/12",
            "https://onlinelibrary.wiley.com/toc/15516709/2020/44/11",
            # Add more defaults or load from text
        ]))
        self.csv_path = StringVar(value="wiley_articles_extract.csv")
        self.driver = None
        self.scraping = False
        
        self.setup_ui()
    
    def setup_ui(self):
        # URL input
        Label(self.root, text="TOC URLs (one per line):").pack(pady=5)
        self.url_text = Text(self.root, height=8, width=90)
        self.url_text.pack(pady=5)
        self.url_text.insert(END, self.toc_urls.get())
        
        # CSV output
        Frame(self.root).pack(pady=5)
        Label(self.root, text="Output CSV:").pack(side=LEFT)
        Entry(self.root, textvariable=self.csv_path, width=50).pack(side=LEFT, padx=5)
        Button(self.root, text="Browse", command=self.browse_csv).pack(side=LEFT)
        
        # Controls
        Button(self.root, text="🚀 Start Scraping", command=self.start_scraping, bg="green", fg="white").pack(pady=10)
        Button(self.root, text="🛑 Stop", command=self.stop_scraping, bg="red", fg="white").pack()
        
        # Progress log
        Label(self.root, text="Progress Log:").pack(anchor=W, padx=10)
        self.log_text = scrolledtext.ScrolledText(self.root, height=15, width=90)
        self.log_text.pack(pady=5, padx=10, fill=BOTH, expand=True)
    
    def log(self, msg):
        self.log_text.insert(END, msg + "\n")
        self.log_text.see(END)
        self.root.update()
    
    def browse_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            self.csv_path.set(path)
    
    def start_scraping(self):
        if self.scraping:
            return
        self.scraping = True
        threading.Thread(target=self.run_scraper, daemon=True).start()
    
    def stop_scraping(self):
        self.scraping = False
        if self.driver:
            try:
                self.driver.quit()
            except:
                pass
        self.log("🛑 Scraping stopped.")
    
    def run_scraper(self):
        urls = [url.strip() for url in self.toc_urls.get("1.0", END).strip().split("\n") if url.strip()]
        self.log(f"Starting scrape for {len(urls)} URLs...")
        
        options = uc.ChromeOptions()
        options.add_argument("--start-maximized")
        options.add_argument("--disable-blink-features=AutomationControlled")
        
        chrome_major = get_chrome_version()
        self.driver = MyChrome(version_main=chrome_major, options=options)
        
        articles_data = []
        try:
            for base_url in urls:
                if not self.scraping:
                    break
                self.log(f"Processing: {base_url}")
                self.driver.get(base_url)
                time.sleep(5)
                
                page_source = self.driver.page_source
                soup = BeautifulSoup(page_source, "html.parser")
                article_links = soup.find_all("a", {"class": "issue-item__title visitable"})
                self.log(f"Found {len(article_links)} articles")
                
                for i, article_link in enumerate(article_links, 1):
                    if not self.scraping:
                        break
                    article_url = article_link.get("href")
                    if not article_url:
                        continue
                    title_tag = article_link.find("h2")
                    title = title_tag.get_text(strip=True) if title_tag else ""
                    full_article_url = f"https://onlinelibrary.wiley.com{article_url}"
                    self.log(f"Article {i}: {title[:50]}...")
                    
                    self.driver.get(full_article_url)
                    time.sleep(6)
                    
                    article_page_source = self.driver.page_source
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
                                    self.log(f"✓ {author_name} - {email}")
                                    found_author = True
                                    break
                    
                    if not found_author:
                        self.log(f"✗ No email for: {article_title[:50]}")
            
            if self.scraping and articles_data:
                csv_filename = self.csv_path.get()
                with open(csv_filename, "w", newline="", encoding="utf-8") as csvfile:
                    fieldnames = ["Title", "Author Name", "Email", "Article URL"]
                    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(articles_data)
                self.log(f"✓ Saved {len(articles_data)} records to {csv_filename}")
                messagebox.showinfo("Done!", f"Extracted {len(articles_data)} records to:\n{csv_filename}")
            elif self.scraping:
                self.log("✗ No data found.")
                messagebox.showwarning("Done!", "No corresponding authors found.")
        
        except Exception as e:
            self.log(f"❌ Error: {str(e)}")
            messagebox.showerror("Error", str(e))
        finally:
            if self.driver:
                try:
                    self.driver.quit()
                except:
                    pass
            self.scraping = False
            self.log("Done!")

if __name__ == "__main__":
    root = Tk()
    app = WileyApp(root)
    root.mainloop()
