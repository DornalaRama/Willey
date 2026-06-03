import sys
import os
import threading
import queue
import csv
import json
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, TimeoutException

try:
    from webdriver_manager.chrome import ChromeDriverManager
except Exception:
    ChromeDriverManager = None


CONFIG_FILE = "config.json"


# --------------------------------------------------
# DRIVER RESOLUTION (DESKTOP SAFE)
# --------------------------------------------------

def get_chromedriver_path():
    if getattr(sys, "frozen", False):
        return os.path.join(sys._MEIPASS, "chromedriver.exe")
    return None


# --------------------------------------------------
# SCRAPER
# --------------------------------------------------

def run_scraper(config, ui_queue, stop_event):
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")

    driver_path = get_chromedriver_path()

    if driver_path and os.path.exists(driver_path):
        service = Service(driver_path)
    else:
        if ChromeDriverManager is None:
            ui_queue.put(("log", "ChromeDriver not available"))
            return
        service = Service(ChromeDriverManager().install())

    driver = webdriver.Chrome(service=service, options=options)
    wait = WebDriverWait(driver, 10)

    base_url = (
        "https://orcid.org/orcid-search/search?"
        f"searchQuery={config['keyword']}&pageSize=200&pageIndex="
    )

    collected_urls = set()
    pages_scraped = profiles_visited = profiles_collected = 0

    if os.path.exists(config["output"]):
        with open(config["output"], encoding="utf-8") as f:
            for row in csv.DictReader(f):
                collected_urls.add(row["url"])

    try:
        with open(config["output"], "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["url", "name", "email"])
            if f.tell() == 0:
                writer.writeheader()

            for page in range(config["start"], config["start"] + config["pages"]):
                if stop_event.is_set():
                    break

                ui_queue.put(("log", f"Loading page {page}"))
                driver.get(base_url + str(page))

                try:
                    wait.until(EC.presence_of_element_located(
                        (By.CSS_SELECTOR, "a[href^='/000']")))
                except TimeoutException:
                    break

                pages_scraped += 1
                ui_queue.put(("pages", pages_scraped))

                urls = {
                    e.get_attribute("href")
                    for e in driver.find_elements(By.CSS_SELECTOR, "a[href^='/000']")
                    if e.get_attribute("href")
                }

                for url in urls:
                    if stop_event.is_set():
                        break

                    profiles_visited += 1
                    ui_queue.put(("visited", profiles_visited))

                    if url in collected_urls:
                        continue

                    driver.get(url)

                    try:
                        wait.until(EC.presence_of_element_located((By.TAG_NAME, "h1")))
                        name = driver.find_element(By.TAG_NAME, "h1").text.strip()
                    except Exception:
                        continue

                    try:
                        email = driver.find_element(
                            By.CSS_SELECTOR, "span.row.orc-font-body-small"
                        ).text.strip()
                    except NoSuchElementException:
                        continue

                    if "@" not in email:
                        continue

                    row = {"url": url, "name": name, "email": email}
                    writer.writerow(row)
                    collected_urls.add(url)

                    profiles_collected += 1
                    ui_queue.put(("row", row))
                    ui_queue.put(("collected", profiles_collected))

    finally:
        driver.quit()
        ui_queue.put(("log", "Finished"))


# --------------------------------------------------
# UI
# --------------------------------------------------

class App:
    def __init__(self, root):
        self.root = root
        self.root.title("ORCID Desktop Scraper")
        self.root.geometry("1000x620")

        self.queue = queue.Queue()
        self.stop_event = threading.Event()
        self.config = self.load_config()

        self.build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.safe_exit)
        self.process_queue()

    def build_ui(self):
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill="both", expand=True)

        self.keyword = self.entry(main, "Keyword", self.config["keyword"])
        self.start = self.entry(main, "Start Page", self.config["start"])
        self.pages = self.entry(main, "Pages", self.config["pages"])

        ttk.Label(main, text="Output CSV").pack(anchor="w")
        self.output = ttk.Entry(main, width=60)
        self.output.insert(0, self.config["output"])
        self.output.pack(fill="x")

        ttk.Button(main, text="Browse", command=self.browse).pack(anchor="w")
        ttk.Button(main, text="Start", command=self.start_scraping).pack(anchor="w")
        ttk.Button(main, text="Stop", command=self.stop).pack(anchor="w")

        self.stats = ttk.Label(main, text="Pages: 0 | Visited: 0 | Collected: 0")
        self.stats.pack(anchor="w", pady=5)

        self.table = ttk.Treeview(main, columns=("url", "name", "email"), show="headings")
        for c in ("url", "name", "email"):
            self.table.heading(c, text=c.capitalize())
        self.table.pack(fill="both", expand=True)

        self.log = tk.Text(main, height=6)
        self.log.pack(fill="x")

    def entry(self, parent, label, value):
        ttk.Label(parent, text=label).pack(anchor="w")
        e = ttk.Entry(parent)
        e.insert(0, value)
        e.pack(fill="x")
        return e

    def browse(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv")
        if path:
            self.output.delete(0, tk.END)
            self.output.insert(0, path)

    def start_scraping(self):
        self.stop_event.clear()
        self.table.delete(*self.table.get_children())
        self.log.delete("1.0", tk.END)

        cfg = {
            "keyword": self.keyword.get(),
            "start": int(self.start.get()),
            "pages": int(self.pages.get()),
            "output": self.output.get()
        }
        self.save_config(cfg)

        threading.Thread(
            target=run_scraper,
            args=(cfg, self.queue, self.stop_event),
            daemon=True
        ).start()

    def stop(self):
        self.stop_event.set()
        self.log.insert("end", "Stop requested\n")

    def process_queue(self):
        while not self.queue.empty():
            event, data = self.queue.get()
            if event == "row":
                self.table.insert("", "end",
                                  values=(data["url"], data["name"], data["email"]))
            elif event == "log":
                self.log.insert("end", data + "\n")
            elif event in ("pages", "visited", "collected"):
                self.stats.config(text=f"Pages: {data}")
        self.root.after(100, self.process_queue)

    def safe_exit(self):
        self.stop_event.set()
        self.root.destroy()

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE) as f:
                return json.load(f)
        return {"keyword": "reservoir", "start": 0, "pages": 1, "output": "output.csv"}

    def save_config(self, cfg):
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f, indent=2)


# --------------------------------------------------
# ENTRY
# --------------------------------------------------

if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
