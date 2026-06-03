import csv
import unicodedata
from pathlib import Path

import pdfplumber
import regex as re
from ftfy import fix_text

# ====== SETTINGS ======
PDF_FOLDER = r"C:\APCTPDFs"
OUTPUT_CSV = "extracted_names_emails_starred.csv"

# ====== REGEX PATTERNS ======
email_pattern = re.compile(
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'
)

# Accept both normal ASCII asterisk and Unicode asterisk operator
STAR_CHARS = r'[*∗]'

# Match 2 to 4 name parts, including accented Latin letters, initials, apostrophes, hyphens
starred_name_pattern = re.compile(
    rf'(?<!\S)'
    rf'(?:\p{{Lu}}[\p{{L}}\p{{M}}\'’\-]+|\p{{Lu}}\.)'
    rf'(?:\s+(?:\p{{Lu}}[\p{{L}}\p{{M}}\'’\-]+|\p{{Lu}}\.)){{1,3}}'
    rf'\s*{STAR_CHARS}',
    re.UNICODE
)

def extract_from_pdf(pdf_path):
    full_text = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                full_text.append(text)
    return "\n".join(full_text)

def normalize_text(text: str) -> str:
    # Fix garbled text like JosÃ© -> José
    text = fix_text(text)

    # Normalize accents consistently
    text = unicodedata.normalize("NFC", text)

    # Convert Unicode star variants to normal *
    text = text.replace("∗", "*")

    # Normalize whitespace
    text = re.sub(r'[\r\n\t]+', ' ', text)
    text = re.sub(r'\s+', ' ', text)

    return text.strip()

def clean_starred_name(name: str) -> str:
    name = re.sub(r'\s*[*∗]$', '', name)
    name = re.sub(r'\s+', ' ', name)
    return name.strip()

def main():
    pdf_folder = Path(PDF_FOLDER)

    if not pdf_folder.exists():
        print(f"PDF folder does not exist: {pdf_folder}")
        return

    pdf_files = [f for f in pdf_folder.iterdir() if f.suffix.lower() == ".pdf"]
    if not pdf_files:
        print(f"No PDF files found in {pdf_folder}")
        return

    results = []

    for pdf_file in pdf_files:
        print(f"Processing: {pdf_file.name}")
        try:
            full_text = extract_from_pdf(pdf_file)
            normalized_text = normalize_text(full_text)

            # Emails
            emails = sorted(set(email_pattern.findall(normalized_text)))

            # Starred names
            raw_starred = starred_name_pattern.findall(normalized_text)

            seen = set()
            starred_names = []

            for name in raw_starred:
                cleaned = clean_starred_name(name)
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    starred_names.append(cleaned)

            print(f"  Emails: {emails}")
            print(f"  Starred names: {starred_names[:10]}")
            print()

            results.append({
                "filename": pdf_file.name,
                "emails": "; ".join(emails),
                "starred_names": "; ".join(starred_names),
                "starred_names_bold_text": "; ".join(f"**{n}**" for n in starred_names),
            })

        except Exception as e:
            print(f"Error processing {pdf_file.name}: {e}")

    if results:
        with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
            fieldnames = ["filename", "emails", "starred_names", "starred_names_bold_text"]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(results)

        print(f"\nDone. Results saved to: {OUTPUT_CSV}")
    else:
        print("No data extracted – check folder path and that PDFs have selectable text.")

if __name__ == "__main__":
    main()