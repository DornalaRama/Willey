import csv
import unicodedata
from pathlib import Path

import pdfplumber
import regex as re
from ftfy import fix_text


# ====== SETTINGS ======
PDF_FOLDER = r"C:\APCTPDFs"
OUTPUT_CSV = "extracted_names_emails_clean.csv"

# How much of first page to inspect (top region only)
TOP_PAGE_PORTION = 0.45   # top 45% of first page


# ====== REGEX ======
EMAIL_REGEX = re.compile(
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
    re.IGNORECASE
)

# name: 2 to 4 parts, uppercase initials supported
NAME_REGEX = re.compile(
    r'(?<!\S)'
    r'(?:\p{Lu}[\p{L}\p{M}\'’\-]+|\p{Lu}\.)'
    r'(?:\s+(?:\p{Lu}[\p{L}\p{M}\'’\-]+|\p{Lu}\.)){1,3}'
    r'(?:\s*[*∗¹²12])?',
    re.UNICODE
)

BAD_NAME_PHRASES = {
    "Recebido em", "Aprovado em", "Publicado em", "Resumo", "Abstract", "Resumen",
    "Palavras-chave", "Keywords", "Endereço para correspondência",
    "Professor Associado", "Professor Pesquisador", "Revista", "Porto Alegre",
    "Universidade", "Programa de Pós-Graduação", "Faculdade", "Open Access"
}

BAD_EMAIL_PARTS = {
    "doi.org", "orcid.org", "issn", "e-issn", "http", "https"
}


def extract_first_page_top(pdf_path):
    with pdfplumber.open(pdf_path) as pdf:
        if not pdf.pages:
            return ""

        page = pdf.pages[0]
        height = page.height
        crop_box = (0, 0, page.width, height * TOP_PAGE_PORTION)
        cropped = page.crop(crop_box)

        text = cropped.extract_text() or ""
        return text


def normalize_text(text: str) -> str:
    text = fix_text(text)
    text = unicodedata.normalize("NFC", text)
    text = text.replace("∗", "*")
    text = re.sub(r'[\r\t]+', ' ', text)
    text = re.sub(r'\n+', '\n', text)
    text = re.sub(r'[ ]{2,}', ' ', text)
    return text.strip()


def repair_common_broken_emails(text: str) -> str:
    # Fix common cases like diogobogeaahotmail.com -> diogobogeaa@hotmail.com
    domains = ["hotmail.com", "gmail.com", "yahoo.com", "outlook.com", "icloud.com"]
    for domain in domains:
        text = re.sub(
            rf'([A-Za-z0-9._%+-]+){re.escape(domain)}\b',
            rf'\1@{domain}',
            text,
            flags=re.IGNORECASE
        )
    return text


def clean_name(name: str) -> str:
    name = re.sub(r'\s*[*∗¹²12]$', '', name)
    name = re.sub(r'\s+', ' ', name)
    return name.strip(" ,.;:-")


def is_valid_name(name: str) -> bool:
    if not name:
        return False

    if any(bad.lower() in name.lower() for bad in BAD_NAME_PHRASES):
        return False

    parts = name.split()
    if len(parts) < 2 or len(parts) > 4:
        return False

    # Reject names with digits inside after cleaning
    if re.search(r'\d', name):
        return False

    # Reject all-uppercase metadata-like text
    if name.isupper():
        return False

    # Require most parts to look like person names
    good_parts = 0
    for p in parts:
        if re.fullmatch(r"(?:\p{Lu}\.|[\p{Lu}][\p{L}\p{M}'’\-]+)", p):
            good_parts += 1

    return good_parts >= 2


def is_valid_email(email: str) -> bool:
    if not email:
        return False

    lower = email.lower()
    if any(bad in lower for bad in BAD_EMAIL_PARTS):
        return False

    # avoid nonsense like too many @
    if email.count("@") != 1:
        return False

    return True


def extract_candidates_from_lines(text: str):
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    names = []
    emails = []

    for line in lines:
        line_fixed = repair_common_broken_emails(line)

        # Skip obvious noise lines
        if any(bad.lower() in line_fixed.lower() for bad in BAD_NAME_PHRASES):
            continue

        found_emails = EMAIL_REGEX.findall(line_fixed)
        for em in found_emails:
            if is_valid_email(em) and em not in emails:
                emails.append(em)

        found_names = NAME_REGEX.findall(line_fixed)
        for nm in found_names:
            cleaned = clean_name(nm)
            if is_valid_name(cleaned) and cleaned not in names:
                names.append(cleaned)

    return names, emails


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
            first_page_top = extract_first_page_top(pdf_file)
            normalized_text = normalize_text(first_page_top)

            names, emails = extract_candidates_from_lines(normalized_text)

            print(f"  Names: {names}")
            print(f"  Emails: {emails}")
            print()

            results.append({
                "filename": pdf_file.name,
                "names": "; ".join(names),
                "emails": "; ".join(emails),
                "names_bold_text": "; ".join(f"**{n}**" for n in names),
            })

        except Exception as e:
            print(f"Error processing {pdf_file.name}: {e}")

    if results:
        with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
            fieldnames = ["filename", "names", "emails", "names_bold_text"]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(results)

        print(f"\nDone. Results saved to: {OUTPUT_CSV}")
    else:
        print("No data extracted – check folder path and that PDFs have selectable text.")


if __name__ == "__main__":
    main()