import pandas as pd

# 1) Read the original CSV (already contains garbled text)
input_path = r'C:\ValidEmails\SpecialChar.csv'
output_path = r'C:\ValidEmails\SpecialChar_fixed.csv'

df = pd.read_csv(input_path, encoding='utf-8')

# 2) Function to fix mojibake (UTF‑8 text mis-decoded as Latin-1)
def fix_mojibake(s):
    if isinstance(s, str):
        try:
            # Example: "RincÃƒÂ³n" -> "Rincón"
            return s.encode('latin1').decode('utf-8')
        except (UnicodeEncodeError, UnicodeDecodeError):
            return s
    return s

# 3) Apply to all text columns (so it catches all names)
for col in df.select_dtypes(include='object'):
    df[col] = df[col].apply(fix_mojibake)

# 4) Optional: inspect a few rows in console
print(df.head())

# 5) Save corrected file
df.to_csv(output_path, index=False, encoding='utf-8')
print(f"Saved fixed file to: {output_path}")
