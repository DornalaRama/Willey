import pandas as pd
import sys
from pathlib import Path

# Get file path from command line or set default
if len(sys.argv) > 1:
    input_file = sys.argv[1]
else:
    input_file = input("C:\ValidEmails\Titles.xlsx")

# Assume column 'Title' or first column; adjust as needed
df = pd.read_csv(input_file) if input_file.endswith('.csv') else pd.read_excel(input_file)

# Auto-detect column (flexible for your scrapes)
title_col = next((col for col in df.columns if 'title' in col.lower()), df.columns[0])

# Fix mojibake
df['Fixed_Title'] = df[title_col].astype(str).str.encode('latin1').str.decode('utf-8')

# Save output
output_file = Path(input_file).with_stem(Path(input_file).stem + '_fixed')
df.to_csv(output_file.with_suffix('.csv'), index=False)
print(f"Fixed {len(df)} titles. Saved to {output_file}.csv")
