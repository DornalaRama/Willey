import os
import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

ISSUE_URLS = [
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/827",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/826",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/825",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/821",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/807",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/788",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/798",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/782",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/781",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/817",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/768",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/764",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/763",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/759",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/757",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/754",
    "https://revistas.marilia.unesp.br/index.php/transformacao/issue/view/745",
]

BASE_OUTPUT_DIR = r"C:\APCTPDFs"

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
})

os.makedirs(BASE_OUTPUT_DIR, exist_ok=True)

def safe_filename(name):
    name = re.sub(r'[\\/*?:"<>|]', "", name)
    name = re.sub(r"\s+", " ", name).strip().strip(".")
    return name[:180] if name else "untitled"

def get_issue_id(issue_url):
    return issue_url.rstrip("/").split("/")[-1]

def get_issue_title(soup, issue_url):
    title_tag = soup.select_one("h1")
    if title_tag:
        return safe_filename(title_tag.get_text(" ", strip=True))
    return f"issue_{get_issue_id(issue_url)}"

def get_pdf_links(issue_url):
    r = session.get(issue_url, timeout=60)
    r.raise_for_status()

    soup = BeautifulSoup(r.text, "html.parser")
    issue_title = get_issue_title(soup, issue_url)
    pdf_items = []

    for a in soup.select("a.obj_galley_link.pdf"):
        href = a.get("href")
        if not href:
            continue

        galley_url = urljoin(issue_url, href)

        title = None
        article_block = a.find_parent(["article", "li", "div"])

        if article_block:
            title_link = (
                article_block.select_one("h3 a")
                or article_block.select_one(".title a")
                or article_block.select_one("a.title")
            )
            if title_link:
                title = title_link.get_text(" ", strip=True)

        if not title:
            labelled_id = a.get("aria-labelledby")
            if labelled_id:
                first_id = labelled_id.split()[-1]
                labelled_el = soup.find(id=first_id)
                if labelled_el:
                    title = labelled_el.get_text(" ", strip=True)

        if not title:
            title = a.get("id") or os.path.basename(urlparse(galley_url).path)

        lang_text = a.get_text(" ", strip=True)
        if lang_text:
            title = f"{title} - {lang_text}"

        pdf_items.append({
            "title": safe_filename(title),
            "galley_url": galley_url,
            "issue_title": issue_title,
            "issue_id": get_issue_id(issue_url),
        })

    return pdf_items

def extract_real_pdf_url(galley_url):
    r = session.get(galley_url, timeout=120)
    r.raise_for_status()

    content_type = r.headers.get("Content-Type", "").lower()
    if "pdf" in content_type or r.content[:4] == b"%PDF":
        return galley_url

    soup = BeautifulSoup(r.text, "html.parser")

    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(" ", strip=True)

        if "/article/download/" in href:
            return urljoin(galley_url, href)

        if text and ("baixar" in text.lower() or "download" in text.lower()):
            return urljoin(galley_url, href)

    m = re.search(
        r'https://revistas\.marilia\.unesp\.br/index\.php/transformacao/article/download/\d+/\d+/\d+',
        r.text
    )
    if m:
        return m.group(0)

    return None

def download_pdf(pdf_url, filepath):
    with session.get(pdf_url, timeout=120, stream=True, allow_redirects=True) as r:
        r.raise_for_status()

        first_chunk = b""
        chunks = r.iter_content(8192)
        try:
            first_chunk = next(chunks)
        except StopIteration:
            return False

        content_type = r.headers.get("Content-Type", "").lower()
        if "pdf" not in content_type and not first_chunk.startswith(b"%PDF"):
            return False

        with open(filepath, "wb") as f:
            f.write(first_chunk)
            for chunk in chunks:
                if chunk:
                    f.write(chunk)

    return True

total_found = 0
total_downloaded = 0
total_skipped = 0

for issue_url in ISSUE_URLS:
    try:
        pdf_links = get_pdf_links(issue_url)
        total_found += len(pdf_links)

        if not pdf_links:
            print(f"No PDF links found in issue: {issue_url}")
            continue

        issue_folder_name = f"{pdf_links[0]['issue_id']}_{pdf_links[0]['issue_title']}"
        issue_folder = os.path.join(BASE_OUTPUT_DIR, safe_filename(issue_folder_name))
        os.makedirs(issue_folder, exist_ok=True)

        print(f"\nProcessing issue: {issue_url}")
        print(f"Found {len(pdf_links)} PDF galley links")

        for i, item in enumerate(pdf_links, start=1):
            try:
                real_pdf_url = extract_real_pdf_url(item["galley_url"])
                if not real_pdf_url:
                    print(f"Skipped (download link not found): {item['galley_url']}")
                    total_skipped += 1
                    continue

                filename = f"{i:02d}. {item['title']}.pdf"
                filepath = os.path.join(issue_folder, safe_filename(filename))

                if os.path.exists(filepath):
                    print(f"Already exists: {filepath}")
                    continue

                ok = download_pdf(real_pdf_url, filepath)
                if ok:
                    print(f"Downloaded: {filepath}")
                    total_downloaded += 1
                else:
                    print(f"Skipped (not a valid PDF): {real_pdf_url}")
                    total_skipped += 1

            except Exception as e:
                print(f"Error: {item['galley_url']} -> {e}")
                total_skipped += 1

    except Exception as e:
        print(f"Issue error: {issue_url} -> {e}")

print("\nFinished")
print(f"Total galley links found: {total_found}")
print(f"Total PDFs downloaded: {total_downloaded}")
print(f"Total skipped/errors: {total_skipped}")