import csv
import time
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import re


data = []
# Starting point
base_url_start = "https://www.kjpp.net/journal/list.html?s_v=24&s_n=1&sort=book_Seq&TG=vol&pn=vol&year=2020"
# End point marker
end_url = "https://www.kjpp.net/journal/list.html?s_v=29&s_n=4&sort=book_Seq&TG=vol&pn=vol&year=2025"

base_domain = "https://www.kjpp.net"
journal_base = "https://www.kjpp.net/journal/"

session = requests.Session()
session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
})


def extract_authors_and_emails(article_url):
    """
    Navigate to the FULL article page and extract correspondence author name and email.

    HTML pattern:
    <p><strong>Correspondence to:</strong>Jung Yun Kang<br>
    E-mail: <a href="mailto:hannahkang@yonsei.ac.kr">
    """
    authors_data = []

    try:
        response = session.get(article_url, timeout=10)
        soup = BeautifulSoup(response.content, 'html.parser')

        # Find <p> that contains "Correspondence to:"
        corr_p = None
        for p_tag in soup.find_all('p'):
            if 'Correspondence to:' in p_tag.get_text():
                corr_p = p_tag
                break

        if not corr_p:
            return authors_data

        # Get clean text from the <p>
        corr_text = corr_p.get_text(separator=' ', strip=True)

        # 1) Get email(s) from mailto links
        email_pattern = r'[\w\.-]+@[\w\.-]+\.\w+'
        emails = []
        for a in corr_p.find_all('a', href=True):
            href = a['href']
            if href.startswith('mailto:'):
                # handle multiple emails separated by comma
                for part in href.replace('mailto:', '').split(','):
                    part = part.strip()
                    m = re.search(email_pattern, part)
                    if m:
                        emails.append(m.group(0))

        # Fallback: if no mailto links, search text
        if not emails:
            emails = re.findall(email_pattern, corr_text)

        # 2) Extract author name after "Correspondence to:"
        name = None
        m = re.search(r'Correspondence to:\s*(.+)', corr_text)
        if m:
            name_part = m.group(1)
            # cut off anything after "E-mail" / "Email"
            name_part = re.split(r'E-mail|Email', name_part, flags=re.IGNORECASE)[0]
            name = name_part.strip().strip(':').strip()

        # Build output
        if name and emails:
            for email in emails:
                authors_data.append({
                    'Author': name,
                    'Email': email
                })
        elif emails:
            for email in emails:
                authors_data.append({
                    'Author': '',
                    'Email': email
                })

        return authors_data

    except Exception as e:
        # you can add print(e) for debugging if you want
        return []


def scrape_listing_page(listing_url):
    """
    Scrape the listing page to get article links using class="review_txt"
    """
    try:
        print(f"Fetching listing page...")
        response = session.get(listing_url, timeout=10)
        soup = BeautifulSoup(response.content, 'html.parser')

        # Find all article links with class="review_txt"
        article_links = soup.find_all('a', class_='review_txt')
        print(f"Found {len(article_links)} articles on this page\n")

        for idx, link in enumerate(article_links, 1):
            try:
                title = link.get_text().strip()
                article_href = link.get('href', '')

                if article_href and not article_href.startswith('http'):
                    article_url = urljoin(base_domain, article_href)
                else:
                    article_url = article_href

                print(f"[{idx}] {title[:70]}")

                authors_list = extract_authors_and_emails(article_url)

                for author_info in authors_list:
                    data.append({
                        'Article Title': title,
                        'Author Name': author_info['Author'],
                        'Email': author_info['Email'],
                        'Article URL': article_url
                    })
                    print(f"      → {author_info['Author']} | {author_info['Email']}")

                if not authors_list:
                    print(f"      → No authors found")

                print()
                time.sleep(0.3)

            except Exception as e:
                print(f"Error: {e}\n")
                continue

        # Find the next page link using class="gt_next"
        next_button = soup.find('a', class_='gt_next')

        if next_button:
            next_href = next_button.get('href', '')
            if next_href:
                if next_href.startswith('list.html'):
                    next_url = urljoin(journal_base, next_href)
                elif next_href.startswith('/journal/'):
                    next_url = urljoin(base_domain, next_href)
                else:
                    next_url = urljoin(base_domain, next_href)

                print(f"✓ Next page found")
                return next_url
            else:
                print(f"✗ Next button found but no href")
                return None
        else:
            print(f"✗ No next page button found")
            return None

    except Exception as e:
        print(f"Error scraping listing page: {e}")
        return None


def extract_volume_issue_year(url):
    """
    Extract s_v (volume), s_n (issue), and year from URL
    """
    try:
        s_v = int(url.split('s_v=')[1].split('&')[0]) if 's_v=' in url else 0
        s_n = int(url.split('s_n=')[1].split('&')[0]) if 's_n=' in url else 0
        year = int(url.split('year=')[1].split('&')[0]) if 'year=' in url else 0
        return s_v, s_n, year
    except:
        return 0, 0, 0


def has_reached_end(current_url, end_url):
    """
    Check if we've reached the end URL
    """
    try:
        current_v, current_n, current_year = extract_volume_issue_year(current_url)
        end_v, end_n, end_year = extract_volume_issue_year(end_url)

        if current_year > end_year:
            return True
        elif current_year == end_year:
            if current_v > end_v:
                return True
            elif current_v == end_v:
                if current_n >= end_n:
                    return True

        return False
    except:
        return False


def main():
    print(f"{'='*70}")
    print(f"KJPP JOURNAL SCRAPER - EXTRACT ALL AUTHORS")
    print(f"Extracting Author Names and Emails from All Articles")
    print(f"{'='*70}")
    print(f"Start: Volume 24, Issue 1 (2020)")
    print(f"End:   Volume 29, Issue 4 (2025)")
    print(f"{'='*70}\n")

    current_url = base_url_start
    page_count = 1

    while current_url:
        print(f"\n{'='*70}")
        print(f"PAGE {page_count}")

        v, n, y = extract_volume_issue_year(current_url)
        print(f"Volume: {v}, Issue: {n}, Year: {y}")
        print(f"{'='*70}\n")

        next_url = scrape_listing_page(current_url)

        if next_url and has_reached_end(next_url, end_url):
            print(f"\n{'─'*70}")
            v, n, y = extract_volume_issue_year(next_url)
            print(f"✓ Next page is the END PAGE: Vol {v}, Issue {n}, Year {y}")
            print(f"Scraping final page...")
            print(f"{'─'*70}\n")

            scrape_listing_page(next_url)
            break

        current_url = next_url
        page_count += 1

        if current_url:
            print(f"\n{'─'*70}")
            print(f"Moving to page {page_count}...")
            print(f"{'─'*70}")
            time.sleep(0.5)
        else:
            print(f"\n{'─'*70}")
            print(f"No more pages to scrape")
            print(f"{'─'*70}")
            break

    if data:
        csv_filename = "kjpp_all_authors_emails_vol24_to_vol29_2020_2025.csv"
        with open(csv_filename, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['Article Title', 'Author Name', 'Email', 'Article URL']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            writer.writeheader()
            writer.writerows(data)

        print(f"\n{'='*70}")
        print(f"✓ COMPLETED SUCCESSFULLY")
        print(f"✓ Data saved to '{csv_filename}'")
        print(f"✓ Total author records extracted: {len(data)}")
        print(f"✓ Total pages processed: {page_count}")
        print(f"✓ Coverage: Vol 24, Issue 1 (2020) → Vol 29, Issue 4 (2025)")
        print(f"{'='*70}\n")

        print(f"Sample data (first 15 records):")
        print(f"{'─'*70}")
        for i, row in enumerate(data[:15], 1):
            print(f"{i}. Article: {row['Article Title'][:50]}")
            print(f"   Author: {row['Author Name']}")
            print(f"   Email: {row['Email']}")
            print()
    else:
        print("\nNo data extracted!")


if __name__ == "__main__":
    main()
