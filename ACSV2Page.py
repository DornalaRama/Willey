import time
import csv
import re
import os
from urllib.parse import urljoin
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options


BASE_URL = "https://pubs.acs.org"
EMAIL_RE = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")


# ------------ SELENIUM LOGIC (single issue, HEADLESS) ------------

def create_driver():
    chrome_opts = Options()
    # headless mode
    chrome_opts.add_argument("--headless=new")
    chrome_opts.add_argument("--window-size=1920,1080")

    chrome_opts.add_argument("--disable-blink-features=AutomationControlled")
    chrome_opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_opts.add_experimental_option("useAutomationExtension", False)
    chrome_opts.add_argument("--disable-extensions")

    driver = webdriver.Chrome(options=chrome_opts)
    driver.execute_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    )
    return driver


def get_article_links(driver, issue_url):
    driver.get(issue_url)
    time.sleep(15)

    WebDriverWait(driver, 20).until(
        EC.presence_of_all_elements_located(
            (By.CSS_SELECTOR, "span.hlFld-Title h3.issue-item_title a")
        )
    )

    links = []
    for a in driver.find_elements(
        By.CSS_SELECTOR, "span.hlFld-Title h3.issue-item_title a"
    ):
        href = (
            a.get_attribute("href")
            or a.get_attribute("data-url")
            or a.get_attribute("data-href")
        )
        if href:
            if href.startswith("/"):
                href = urljoin(BASE_URL, href)
            links.append(href)

    links = list(dict.fromkeys(links))
    return links


def extract_article_data(driver, url):
    driver.get(url)
    time.sleep(20)

    title = ""
    emails = set()

    try:
        title_elem = WebDriverWait(driver, 20).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "h1.article_header-title span.hlFld-Title")
            )
        )
        title = title_elem.text.strip()
    except Exception:
        title = driver.title or "No title"

    try:
        corresp_links = driver.find_elements(
            By.CSS_SELECTOR, "span.conrtib-corresp a[href^='mailto:']"
        )
        for a in corresp_links:
            email = a.get_attribute("href").replace("mailto:", "").strip()
            if "acs_pubs_assist" not in email.lower():
                emails.add(email)

        all_links = driver.find_elements(By.CSS_SELECTOR, "a[href^='mailto:']")
        for a in all_links:
            email = a.get_attribute("href").replace("mailto:", "").strip()
            if "acs_pubs_assist" not in email.lower():
                emails.add(email)
    except Exception:
        pass

    return {
        "article_url": url,
        "article_title": title,
        "emails": "; ".join(sorted(emails)) if emails else "",
    }


# ------------ GUI + THREAD WRAPPER ------------

def set_status(root, label, text):
    root.after(0, lambda: label.config(text=text))


def enable_button(root, button, state=True):
    root.after(0, lambda: button.config(state=tk.NORMAL if state else tk.DISABLED))


def run_scraper_single_issue(issue_url, output_csv, root, status_label, start_button):
    driver = None
    try:
        set_status(root, status_label, "Opening browser (headless)...")
        driver = create_driver()

        set_status(root, status_label, "Loading issue and collecting article links...")
        article_links = get_article_links(driver, issue_url)
        if not article_links:
            raise RuntimeError("No article links found. Check the issue URL.")

        rows = []
        total = len(article_links)
        for i, url in enumerate(article_links, start=1):
            set_status(root, status_label, f"Processing article {i}/{total}...")
            data = extract_article_data(driver, url)
            rows.append(data)
            time.sleep(1)

        if not rows:
            raise RuntimeError("No data scraped from articles.")

        out_path = os.path.join(os.getcwd(), output_csv)
        with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(
                f, fieldnames=["article_url", "article_title", "emails"]
            )
            writer.writeheader()
            writer.writerows(rows)

        set_status(root, status_label, f"Done. Saved {len(rows)} rows.")
        root.after(
            0,
            lambda: messagebox.showinfo(
                "Completed", f"Saved {len(rows)} rows to:\n{out_path}"
            ),
        )

    except Exception as e:
        err_text = str(e)
        set_status(root, status_label, "Error occurred.")
        root.after(
            0,
            lambda err=err_text: messagebox.showerror(
                "Error", f"An error occurred:\n{err}"
            ),
        )
    finally:
        try:
            if driver:
                driver.quit()
        except Exception:
            pass
        enable_button(root, start_button, state=True)


def on_start_click(url_entry, csv_entry, root, status_label, start_button):
    issue_url = url_entry.get().strip()
    output_csv = csv_entry.get().strip()

    if not issue_url:
        messagebox.showwarning("Input required", "Please enter an issue URL.")
        return
    if not output_csv:
        output_csv = "enfuem_39_14_titles_emails.csv"

    enable_button(root, start_button, state=False)
    set_status(root, status_label, "Starting...")

    t = threading.Thread(
        target=run_scraper_single_issue,
        args=(issue_url, output_csv, root, status_label, start_button),
        daemon=True,
    )
    t.start()


def create_gui():
    root = tk.Tk()
    root.title("ACS ENF Single Issue Scraper (Headless)")

    root.geometry("520x200")
    root.resizable(False, False)

    main_frame = ttk.Frame(root, padding=10)
    main_frame.pack(fill="both", expand=True)

    ttk.Label(main_frame, text="Issue URL:").grid(row=0, column=0, sticky="w")
    url_entry = ttk.Entry(main_frame, width=60)
    url_entry.grid(row=0, column=1, padx=5, pady=5)
    url_entry.insert(0, "https://pubs.acs.org/toc/enfuem/39/49")

    ttk.Label(main_frame, text="Output CSV name:").grid(row=1, column=0, sticky="w")
    csv_entry = ttk.Entry(main_frame, width=60)
    csv_entry.grid(row=1, column=1, padx=5, pady=5)
    csv_entry.insert(0, "enfuem_39_14_titles_emails.csv")

    status_label = ttk.Label(main_frame, text="Idle.")
    status_label.grid(row=2, column=0, columnspan=2, sticky="w", pady=(10, 5))

    start_button = ttk.Button(
        main_frame,
        text="Start Scraping",
        command=lambda: on_start_click(
            url_entry, csv_entry, root, status_label, start_button
        ),
    )
    start_button.grid(row=3, column=0, columnspan=2, pady=(5, 0))

    root.mainloop()


if __name__ == "__main__":
    create_gui()
