import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import json
import os
import csv
import queue

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from webdriver_manager.chrome import ChromeDriverManager

CONFIG_FILE = "config.json"


# --------------------------------------------------
# SCRAPER LOGIC
# --------------------------------------------------

def run_scraper(config, ui_queue, stop_event):
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options
    )

    wait = WebDriverWait(driver, 10)

    base_url = (
        "https://orcid.org/orcid-search/search?"
        f"searchQuery={config['keyword']}&pageSize=200&pageIndex="
    )

    collected_urls = set()
    pages_scraped = 0
    profiles_visited = 0
    profiles_collected = 0

    if os.path.exists(config["output"]):
        with open(config["output"], encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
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
                    wait.until(
                        EC.presence_of_element_located(
                            (By.CSS_SELECTOR, "a[href^='/000']")
                        )
                    )
                except TimeoutException:
                    break

                pages_scraped += 1
                ui_queue.put(("pages", pages_scraped))

                links = driver.find_elements(By.CSS_SELECTOR, "a[href^='/000']")
                urls = {
                    l.get_attribute("href") for l in links if l.get_attribute("href")
                }

                for url in urls:
                    if stop_event.is_set():
                        break

                    profiles_visited += 1
                    ui_queue.put(("visited", profiles_visited))

                    if url in collected_urls:
                        continue

                    try:
                        driver.get(url)

                        try:
                            wait.until(
                                EC.presence_of_element_located((By.TAG_NAME, "h1"))
                            )
                            name = driver.find_element(By.TAG_NAME, "h1").text.strip()
                        except Exception:
                            name = "Name not found"

                        try:
                            email = driver.find_element(
                                By.CSS_SELECTOR, "span.row.orc-font-body-small"
                            ).text.strip()
                        except NoSuchElementException:
                            continue

                        if not email or "@" not in email:
                            continue

                        row = {"url": url, "name": name, "email": email}
                        writer.writerow(row)
                        collected_urls.add(url)

                        profiles_collected += 1
                        ui_queue.put(("row", row))
                        ui_queue.put(("collected", profiles_collected))

                    except Exception:
                        continue

    finally:
        driver.quit()
        ui_queue.put(("log", "Finished"))


# --------------------------------------------------
# UI APPLICATION
# --------------------------------------------------

class App:
    def __init__(self, root):
        self.root = root
        self.root.title("ORCID Scraper")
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

        controls = ttk.Frame(main)
        controls.pack(fill="x")

        self.keyword = self.add_entry(controls, "Keyword", self.config["keyword"], 0)
        self.start = self.add_entry(controls, "Start Page", self.config["start"], 1)
        self.pages = self.add_entry(controls, "Pages", self.config["pages"], 2)

        ttk.Label(controls, text="Output File").grid(row=0, column=3, sticky="w")
        self.output = ttk.Entry(controls, width=35)
        self.output.insert(0, self.config["output"])
        self.output.grid(row=1, column=3, padx=5)

        ttk.Button(controls, text="Browse", command=self.browse).grid(row=1, column=4)
        ttk.Button(controls, text="Start", command=self.start_scraping).grid(row=1, column=5, padx=10)
        ttk.Button(controls, text="Stop", command=self.stop_scraping).grid(row=1, column=6)

        stats = ttk.Frame(main)
        stats.pack(fill="x", pady=5)

        self.pages_lbl = ttk.Label(stats, text="Pages scraped: 0")
        self.pages_lbl.pack(side="left", padx=10)

        self.visited_lbl = ttk.Label(stats, text="Profiles visited: 0")
        self.visited_lbl.pack(side="left", padx=10)

        self.collected_lbl = ttk.Label(stats, text="Profiles collected: 0")
        self.collected_lbl.pack(side="left", padx=10)

        self.table = ttk.Treeview(
            main,
            columns=("url", "name", "email"),
            show="headings"
        )
        for col in ("url", "name", "email"):
            self.table.heading(col, text=col.capitalize())
        self.table.pack(fill="both", expand=True)

        self.log = tk.Text(main, height=6)
        self.log.pack(fill="x")

    def add_entry(self, parent, label, value, col):
        ttk.Label(parent, text=label).grid(row=0, column=col, sticky="w")
        e = ttk.Entry(parent, width=15)
        e.insert(0, value)
        e.grid(row=1, column=col, padx=5)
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

    def stop_scraping(self):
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
            elif event == "pages":
                self.pages_lbl.config(text=f"Pages scraped: {data}")
            elif event == "visited":
                self.visited_lbl.config(text=f"Profiles visited: {data}")
            elif event == "collected":
                self.collected_lbl.config(text=f"Profiles collected: {data}")

        self.root.after(100, self.process_queue)

    def safe_exit(self):
        self.stop_event.set()
        self.root.destroy()

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE) as f:
                return json.load(f)
        return {"keyword": "reservoir", "start": 38, "pages": 3, "output": "orcid_profiles.csv"}

    def save_config(self, cfg):
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f, indent=2)


# --------------------------------------------------
# ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
