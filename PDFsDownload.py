import os
import re
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://metafizikajurnali.az/"
ARCHIVE_URL = "https://metafizikajurnali.az/en/arxiv/119"

# Use your target folder
DOWNLOAD_DIR = r"C:\APCTPDFs"   # <-- updated path

os.makedirs(DOWNLOAD_DIR, exist_ok=True)

session = requests.Session()
resp = session.get(ARCHIVE_URL, timeout=30)
resp.raise_for_status()

soup = BeautifulSoup(resp.text, "html.parser")

pdf_links = set()
for a in soup.find_all("a", href=True):
    href = a["href"].strip()
    if ".pdf" in href.lower():
        if href.startswith("http"):
            pdf_url = href
        else:
            pdf_url = BASE_URL + href if href.startswith("/") else BASE_URL + "/" + href
        pdf_links.add(pdf_url)

print(f"Found {len(pdf_links)} PDF links")

for url in pdf_links:
    filename = url.split("/")[-1]
    filename = re.sub(r"[^\w\.-]", "_", filename)
    filepath = os.path.join(DOWNLOAD_DIR, filename)
    if os.path.exists(filepath):
        print(f"Skip (exists): {filename}")
        continue
    try:
        print(f"Downloading: {filename}")
        r = session.get(url, timeout=60)
        r.raise_for_status()
        with open(filepath, "wb") as f:
            f.write(r.content)
    except Exception as e:
        print(f"Error downloading {url}: {e}")
