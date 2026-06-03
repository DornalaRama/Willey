import requests
from bs4 import BeautifulSoup

url = "https://onlinelibrary.wiley.com/doi/10.1111/fcp.70057"  # put your article URL here

# 1. Get HTML
response = requests.get(url)
response.raise_for_status()
html = response.text

# 2. Parse HTML
article_soup = BeautifulSoup(html, "html.parser")

# 3. Find authors container: <div class="comma__list">
author_container = article_soup.find("div", class_="comma__list")

# 4. Collect author blocks from this container
if not author_container:
    author_blocks = []
else:
    # If each author has class="author" inside this div
    # (tag could be li/span/a, class is what matters)
    author_blocks = author_container.find_all(class_="author")

# 5. Loop over authors, filter by email icon, get name
authors_with_email = []

for block in author_blocks:
    # Check for email icon inside the same author block
    icon_span = block.find("i", class_="icon-mail_outline")
    if not icon_span:
        continue  # skip authors without email icon

    # Get author name
    name_elem = block.find(class_="author-name") or block
    author_name = name_elem.get_text(strip=True)

    authors_with_email.append(author_name)

# 6. Use the final list
for name in authors_with_email:
    print(name)
