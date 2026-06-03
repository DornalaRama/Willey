import requests
from bs4 import BeautifulSoup
import csv
import time
from urllib.parse import urljoin, urlencode
import sys


BASE_URL = 'https://faculty.ksu.edu.sa'
PHARMACY_ID = 22
FACULTY_LIST_URL = f'{BASE_URL}/en/faculty'
MAX_PAGES = 19
RATE_LIMIT = 0.3


class KSUPharmacyFacultyWebScraper:
    def __init__(self, output_file='ksu_pharmacy_faculty.csv'):
        self.output_file = output_file
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        self.faculty_data = []
        self.total_errors = 0

    def get_page(self, url):
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            return response.content
        except requests.RequestException as e:
            self.total_errors += 1
            print(f"[ERROR] Failed to fetch: {e}", file=sys.stderr)
            return None

    def extract_profiles_from_page(self, page_num):
        params = {
            'search': '',
            'field_faculty_college_target_id': PHARMACY_ID,
            'field_faculty_degree_value': 'All',
            'sort_by': 'created',
            'sort_order': 'DESC',
            'items_per_page': 15,
            'page': page_num
        }
        url = f'{FACULTY_LIST_URL}?{urlencode(params)}'
        content = self.get_page(url)
        if not content:
            return []

        try:
            soup = BeautifulSoup(content, 'html.parser')
            profiles = []
            headings = soup.find_all('heading')
            for heading in headings:
                link = heading.find('a')
                if link and 'href' in link.attrs:
                    name = link.get_text(strip=True)
                    href = link.get('href')
                    if name and href and '/en/' in href:
                        profile_url = urljoin(BASE_URL, href)
                        profiles.append({'name': name, 'url': profile_url})
            return profiles
        except Exception as e:
            print(f"[ERROR] Failed to parse page {page_num}: {e}", file=sys.stderr)
            self.total_errors += 1
            return []

    def extract_email_from_profile(self, profile_url):
        content = self.get_page(profile_url)
        if not content:
            return 'FETCH_ERROR'

        try:
            soup = BeautifulSoup(content, 'html.parser')
            email_links = soup.find_all('a', href=lambda x: x and 'mailto:' in x)
            if email_links:
                email = email_links[0].get_text(strip=True)
                return email if email else 'PARSE_ERROR'
            return 'NOT_FOUND'
        except Exception as e:
            print(f"[ERROR] Failed to parse profile: {e}", file=sys.stderr)
            self.total_errors += 1
            return 'PARSE_ERROR'

    def scrape_all(self):
        print("=" * 70)
        print("KSU PHARMACY FACULTY DIRECTORY SCRAPER")
        print("=" * 70)
        print(f"Target: Pharmacy Department (282 faculty members)")
        print(f"Pages: {MAX_PAGES} pages (0-{MAX_PAGES - 1}) x 15 per page")
        print(f"Output: {self.output_file}")
        print("=" * 70)
        print()

        total_profiles = 0

        for page_num in range(MAX_PAGES):
            print(
                f"[Page {page_num + 1:2d}/{MAX_PAGES}] Fetching Pharmacy faculty...",
                end=' ',
                flush=True
            )
            profiles = self.extract_profiles_from_page(page_num)

            if not profiles:
                print("No profiles found, stopping.")
                break

            print(f"Found {len(profiles)} profiles")

            for idx, profile in enumerate(profiles, 1):
                name_short = profile['name'][:35].ljust(35)
                print(
                    f" [{idx:2d}/{len(profiles):2d}] {name_short}...",
                    end=' ',
                    flush=True
                )
                email = self.extract_email_from_profile(profile['url'])

                self.faculty_data.append({
                    'name': profile['name'],
                    'email': email,
                    'profile_url': profile['url']
                })

                print(f"OK {email}")
                total_profiles += 1
                time.sleep(RATE_LIMIT)

            time.sleep(1)

        self.save_to_csv()
        print()
        print("=" * 70)
        print("PHARMACY SCRAPING COMPLETE")
        print("=" * 70)
        print(f"Total pharmacy faculty extracted: {total_profiles}")
        print(f"Expected: 282")
        print(f"Total errors: {self.total_errors}")
        print(f"Saved to: {self.output_file}")
        print("=" * 70)

        return self.faculty_data

    def save_to_csv(self):
        try:
            with open(self.output_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=['name', 'email', 'profile_url']
                )
                writer.writeheader()
                writer.writerows(self.faculty_data)
            print(f"\n[SAVE] {len(self.faculty_data)} Pharmacy faculty saved to {self.output_file}")
        except IOError as e:
            print(f"[ERROR] Failed to save CSV: {e}", file=sys.stderr)
            self.total_errors += 1


if __name__ == '__main__':
    print("\nStarting KSU Pharmacy Faculty Directory Scraper...\n")
    scraper = KSUPharmacyFacultyWebScraper('ksu_pharmacy_faculty.csv')
    scraper.scrape_all()
