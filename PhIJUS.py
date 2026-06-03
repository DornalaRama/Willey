import pandas as pd

# Read your data (use encoding that works: try latin1 first)
df = pd.read_csv(
    r'C:\ValidEmails\PhIJdata.csv',  # raw string avoids backslash issues
    header=None,
    encoding='latin1',               # if this fails, try encoding='cp1252'
)

# Create a new list to store restructured data
restructured_data = []

# Iterate through rows in pairs (title row, name/email row)
for i in range(0, len(df), 2):
    if i + 1 < len(df):  # Ensure there's a next row
        title = df.iloc[i, 0]       # Title row (odd)
        author = df.iloc[i + 1, 0]  # Name/email row (even)

        # Append as a new row with title in col 1, author in col 2
        restructured_data.append([title, author])

# Create a new dataframe
new_df = pd.DataFrame(restructured_data,
                      columns=['Title/Topic', 'Author Name & Email'])

# Save to new CSV
new_df.to_csv(r'C:\ValidEmails\PhIJ_restructured.csv', index=False)

print(new_df.head())
