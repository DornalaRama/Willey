import pandas as pd
import requests
from bs4 import BeautifulSoup
import time

df = pd.read_csv("C:\ValidEmails\BMJ.csv", header=None)  # URLs in first column[file:1]
urls = df.iloc[:, 0].dropna().unique()

results = []

for url in urls:
    try:
        r = requests.get(
            url,
            timeout=15,
            headers={"User-Agent": "Mozilla/5.0"}
        )
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")

        # 1) Article title: div.highwire-cite-title
        title_tag = soup.select_one("div.highwire-cite-title")
        title = title_tag.get_text(strip=True) if title_tag else ""

        # 2) Corresponding author name and email
        corr_name = ""
        corr_email = ""

        # Find the span that contains 'Correspondence to'
        corr_label = soup.find("span", class_="corresp-label")
        if corr_label:
            # The name is usually in the following text node or sibling
            # e.g. 'Correspondence to Dr Arianne Shahvisi;'
            corr_text = corr_label.parent.get_text(" ", strip=True)
            # Remove 'Correspondence to' label text
            corr_text = corr_text.replace("Correspondence to", "").strip()
            # Stop at first semicolon if present
            if ";" in corr_text:
                corr_text = corr_text.split(";", 1)[0].strip()
            corr_name = corr_text

        # Email inside span.em-addr a[href^="mailto:"]
        email_tag = soup.select_one("span.em-addr a[href^='mailto:']")
        if email_tag and email_tag.has_attr("href"):
            corr_email = email_tag["href"].replace("mailto:", "").split("?", 1)[0]

        results.append({
            "url": url,
            "title": title,
            "corresponding_name": corr_name,
            "corresponding_email": corr_email,
        })

        time.sleep(1)  # be polite to the server

    except Exception as e:
        results.append({
            "url": url,
            "title": "",
            "corresponding_name": "",
            "corresponding_email": "",
        })
        print("Error on", url, e)

out = pd.DataFrame(results)
out.to_csv("BMJ_extracted_correspondence.csv", index=False)
