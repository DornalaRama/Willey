import csv
import os
import re
import time
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from seleniumbase import SB

TOC_URL = "https://www.journals.uchicago.edu/toc/bjps/2023/74/4"
OUT_DIR = os.path.join(os.getcwd(), "chicago")
os.makedirs(OUT_DIR, exist_ok=True)

SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")
EMAIL_RE = re.compile(r"mailto:\s*([^\s\"'>]+)", re.I)


def safe_filename(text, max_len=120):
    text = SAFE_RE.sub("_", text).strip("._")
    return (text[:max_len] or "article") + ".csv"


def open_with_bypass(sb, url):
    try:
        sb.uc_open_with_reconnect(url, 4)
    except Exception:
        sb.open(url)

    time.sleep(3)

    try:
        sb.uc_gui_click_captcha()
        time.sleep(3)
    except Exception:
        pass


def get_issue_article_links(sb):
    open_with_bypass(sb, TOC_URL)
    soup = BeautifulSoup(sb.get_page_source(), "html.parser")

    links = []
    seen = set()

    for a in soup.select("h4.issue-item__title a[href], h4 a[href], a[href]"):
        href = (a.get("href") or "").strip()
        text = a.get_text(" ", strip=True)

        if "/doi/" in href and text and text.lower() != "front matter":
            full_url = urljoin(TOC_URL, href)
            if full_url not in seen:
                seen.add(full_url)
                links.append(full_url)

    return links


def force_open_author_panels(sb):
    script = r'''
    const tabs = document.querySelectorAll('div.accordion__closed.accordion-tabbed__tab');
    let count = 0;

    tabs.forEach(tab => {
        const authorLink = tab.querySelector('a.author-name');
        const info = tab.querySelector('div.author-info');

        if (!authorLink || !info) return;

        try {
            authorLink.click();
        } catch (e) {}

        authorLink.setAttribute('aria-expanded', 'true');
        authorLink.classList.add('js--open');

        info.setAttribute('aria-hidden', 'false');
        info.classList.add('js--open');
        info.style.display = 'block';
        info.style.height = 'auto';
        info.style.visibility = 'visible';
        info.style.opacity = '1';

        count += 1;
    });

    return count;
    '''
    try:
        return sb.execute_script(script)
    except Exception:
        return 0


def extract_rows_from_html(html, article_url):
    soup = BeautifulSoup(html, "html.parser")

    title_el = soup.select_one("h1.citation__title") or soup.find("h1")
    title = title_el.get_text(" ", strip=True) if title_el else "Untitled"

    rows = []
    seen = set()

    author_tabs = soup.select("div.accordion__closed.accordion-tabbed__tab")

    for tab in author_tabs:
        author_anchor = tab.select_one("a.author-name")
        if not author_anchor:
            continue

        name_span = author_anchor.select_one("span")
        name = name_span.get_text(" ", strip=True) if name_span else author_anchor.get_text(" ", strip=True)
        if not name:
            continue

        info_div = (
            tab.select_one("div.author-info.accordion-tabbed__content")
            or tab.select_one("div.author-info")
        )
        if not info_div:
            continue

        email_links = info_div.select('a.link[href^="mailto:"], a[href^="mailto:"]')
        if not email_links:
            continue

        for link in email_links:
            href = (link.get("href") or "").strip()
            match = EMAIL_RE.search(href)
            if not match:
                continue

            email = match.group(1).strip()
            key = (title, name, email)

            if key in seen:
                continue

            seen.add(key)
            rows.append({
                "title": title,
                "name": name,
                "email": email,
                "article_url": article_url,
            })

    return title, rows


def save_per_article_csv(title, rows):
    path = os.path.join(OUT_DIR, safe_filename(title))
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["title", "name", "email", "article_url"]
        )
        writer.writeheader()
        writer.writerows(rows)
    return path


def save_combined_csv(rows):
    path = os.path.join(OUT_DIR, "all_articles_emails.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["title", "name", "email", "article_url"]
        )
        writer.writeheader()
        writer.writerows(rows)
    return path


def main():
    all_rows = []
    saved_files = []

    with SB(uc=True, test=False, headless=False, locale_code="en") as sb:
        article_links = get_issue_article_links(sb)

        for article_url in article_links:
            try:
                open_with_bypass(sb, article_url)
                force_open_author_panels(sb)
                time.sleep(1.5)

                title, rows = extract_rows_from_html(sb.get_page_source(), article_url)

                if rows:
                    file_path = save_per_article_csv(title, rows)
                    saved_files.append(file_path)
                    all_rows.extend(rows)
                    print(f"Saved: {file_path}")
                else:
                    print(f"No emails found: {article_url}")

            except Exception as e:
                print(f"Failed: {article_url} -> {e}")

    if all_rows:
        combined_path = save_combined_csv(all_rows)
        print(f"Saved combined file: {combined_path}")

    print(f"Done. Output folder: {OUT_DIR}")
    print(f"Per-article files: {len(saved_files)}")
    print(f"Total extracted rows: {len(all_rows)}")


if __name__ == "__main__":
    main()