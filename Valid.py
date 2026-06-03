import zipfile
import io
from pathlib import Path
import pandas as pd
import re

# ---------- USER SETTINGS ----------
INPUT_FOLDER = r"C:\ValidEmails"    # <- folder with your .zip files
OUTPUT_FOLDER = r"C:\ValidEmails\Result" # <- where combined files will be saved
# Keywords to detect the files inside zip (filename or sheet name)
VALID_KEYWORDS = ["valid"]
CATCH_KEYWORDS = ["catch", "catchall", "catch all"]
# Minimum length for a plausible email local+domain (very simple filter)
MIN_EMAIL_LENGTH = 5
# -----------------------------------

Path(OUTPUT_FOLDER).mkdir(parents=True, exist_ok=True)

def filename_matches(name, keywords):
    name = (name or "").lower()
    return any(k in name for k in keywords)

# Find best email column and title column using "contains" heuristics
def find_columns(cols):
    lc = [c.strip().lower() for c in cols]
    # email candidates
    email_candidates = [c for c in cols if re.search(r"email|e-mail|mail", c, re.IGNORECASE)]
    # title candidates - try to capture 'title', 'job title', 'position', 'designation'
    title_candidates = [c for c in cols if re.search(r"\btitle\b|job|position|designation|role", c, re.IGNORECASE)]
    email_col = email_candidates[0] if email_candidates else (cols[0] if cols else None)
    title_col = title_candidates[0] if title_candidates else (cols[1] if len(cols) > 1 else None)
    return email_col, title_col

# Simple email validator (not exhaustive)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

def is_valid_email(s):
    if not isinstance(s, str): 
        return False
    s = s.strip()
    return len(s) >= MIN_EMAIL_LENGTH and EMAIL_RE.match(s) is not None

collected = []

zip_paths = list(Path(INPUT_FOLDER).glob("*.zip"))
if not zip_paths:
    print("No .zip files found in", INPUT_FOLDER)

for zp in zip_paths:
    print(f"Processing {zp} ...")
    with zipfile.ZipFile(zp, "r") as zf:
        for member in zf.namelist():
            lower = member.lower()
            # check if member filename contains valid/catch keywords
            # we'll accept either filename match or (for Excel) sheet name later
            if any(filename_matches(lower, [k]) for k in VALID_KEYWORDS + CATCH_KEYWORDS):
                print("  Found candidate file:", member)
                try:
                    with zf.open(member) as f:
                        data = f.read()
                    bio = io.BytesIO(data)
                    # choose reading method by extension
                    if lower.endswith((".csv", ".txt")):
                        try:
                            df = pd.read_csv(bio, encoding='utf-8', dtype=str)
                        except Exception:
                            bio.seek(0)
                            df = pd.read_csv(bio, encoding='latin1', dtype=str)
                        # find email/title columns
                        email_col, title_col = find_columns(df.columns.tolist())
                        if email_col is None:
                            print(f"    WARNING: no columns found in {member}")
                            continue
                        # ensure columns exist, fallback to None if missing
                        email_col = email_col if email_col in df.columns else df.columns[0]
                        title_col = title_col if (title_col and title_col in df.columns) else None
                        out = df[[email_col]].copy()
                        out.columns = ["email"]
                        if title_col:
                            out["title"] = df[title_col].astype(str)
                        else:
                            out["title"] = ""
                        out["__source_zip"] = zp.name
                        out["__source_file"] = member
                        collected.append(out)
                    elif lower.endswith((".xls", ".xlsx", ".xlsm")):
                        # For Excel: read each sheet and choose sheets whose sheet name matches keywords too
                        xls = pd.ExcelFile(bio, engine="openpyxl" if lower.endswith((".xlsx", ".xlsm")) else None)
                        for sheet_name in xls.sheet_names:
                            if filename_matches(sheet_name, VALID_KEYWORDS + CATCH_KEYWORDS) or filename_matches(member, VALID_KEYWORDS + CATCH_KEYWORDS):
                                try:
                                    df = pd.read_excel(xls, sheet_name=sheet_name, dtype=str)
                                except Exception as e:
                                    print(f"    Warning reading sheet {sheet_name} in {member}: {e}")
                                    continue
                                if df.empty:
                                    continue
                                email_col, title_col = find_columns(df.columns.tolist())
                                if email_col is None:
                                    print(f"    WARNING: no columns found in sheet {sheet_name} of {member}")
                                    continue
                                email_col = email_col if email_col in df.columns else df.columns[0]
                                title_col = title_col if (title_col and title_col in df.columns) else None
                                out = df[[email_col]].copy()
                                out.columns = ["email"]
                                out["title"] = df[title_col].astype(str) if title_col else ""
                                out["__source_zip"] = zp.name
                                out["__source_file"] = member
                                out["__sheet_name"] = sheet_name
                                collected.append(out)
                    else:
                        # skip other file types
                        print("    Skipping non-csv/xls file:", member)
                except Exception as e:
                    print("   Error processing", member, ":", e)
            else:
                # not a matching filename; we still could have excel files with sheet names 'valid'/'catch'
                lower_ext = member.lower()
                if lower_ext.endswith((".xls", ".xlsx", ".xlsm")):
                    # open and check sheet names too
                    try:
                        with zf.open(member) as f:
                            file_bytes = f.read()
                        bio = io.BytesIO(file_bytes)
                        xls = pd.ExcelFile(bio, engine="openpyxl" if lower_ext.endswith((".xlsx", ".xlsm")) else None)
                        for sheet_name in xls.sheet_names:
                            if filename_matches(sheet_name, VALID_KEYWORDS + CATCH_KEYWORDS):
                                print("  Found matching sheet", sheet_name, "in", member)
                                try:
                                    df = pd.read_excel(xls, sheet_name=sheet_name, dtype=str)
                                except Exception as e:
                                    print(f"    Warning reading sheet {sheet_name} in {member}: {e}")
                                    continue
                                if df.empty:
                                    continue
                                email_col, title_col = find_columns(df.columns.tolist())
                                if email_col is None:
                                    continue
                                email_col = email_col if email_col in df.columns else df.columns[0]
                                title_col = title_col if (title_col and title_col in df.columns) else None
                                out = df[[email_col]].copy()
                                out.columns = ["email"]
                                out["title"] = df[title_col].astype(str) if title_col else ""
                                out["__source_zip"] = zp.name
                                out["__source_file"] = member
                                out["__sheet_name"] = sheet_name
                                collected.append(out)
                    except Exception:
                        pass

# combine everything
if not collected:
    print("No matching valid/catch files found in the .zip files.")
else:
    combined = pd.concat(collected, ignore_index=True, sort=False)
    # cleanup: strip spaces
    combined['email'] = combined['email'].astype(str).str.strip()
    combined['title'] = combined.get('title', pd.Series([""]*len(combined))).astype(str).str.strip()

    # filter valid-looking emails
    combined = combined[combined['email'].apply(is_valid_email)].copy()

    # drop duplicates by email (keep first)
    before = len(combined)
    combined = combined.drop_duplicates(subset=['email'])
    after = len(combined)
    print(f"Kept {after} unique valid emails (dropped {before-after} duplicate rows).")

    # reorder columns
    columns_to_save = ['email', 'title', '__source_zip', '__source_file']
    # include sheet name if present
    if '__sheet_name' in combined.columns:
        columns_to_save.append('__sheet_name')

    combined = combined[[c for c in columns_to_save if c in combined.columns]]

    csv_out = Path(OUTPUT_FOLDER) / "combined_valid_and_catch.csv"
    xlsx_out = Path(OUTPUT_FOLDER) / "combined_valid_and_catch.xlsx"
    combined.to_csv(csv_out, index=False)
    combined.to_excel(xlsx_out, index=False)
    print("Saved:", csv_out, xlsx_out)
