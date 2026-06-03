from pdfminer.high_level import extract_text
import re

# 1) SET THE PDF PATH HERE
pdf_path = r"C:\PDFs\2504p.pdf"  # <--- change to your path

# 2) EXTRACT TEXT
text = extract_text(pdf_path)

# 3) SPLIT INTO LINES
lines = text.splitlines()

# 4) EMAIL REGEX
email_regex = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"

emails = []
for i, line in enumerate(lines):
    for m in re.finditer(email_regex, line):
        emails.append((m.group(), i))

def looks_like_name(line):
    line = line.strip()
    if not line or len(line.split()) > 6 or len(line.split()) < 2:
        return False
    tokens = re.split(r"\s+", line)
    score = 0
    for t in tokens:
        if re.match(r"[A-Z][a-zéèêàç'-]+$", t):
            score += 1
    return score >= 2

results = []
for email, idx in emails:
    candidate = None
    for j in range(max(0, idx-5), idx):
        if looks_like_name(lines[j]):
            candidate = lines[j].strip()
            break
    results.append({"name": candidate, "email": email})

print(results)
