from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from webdriver_manager.chrome import ChromeDriverManager
import time
import csv

# Initialize WebDriver
driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()))
wait = WebDriverWait(driver, 10)

# Base URL for pagination
base_search_url = "https://orcid.org/orcid-search/search?searchQuery=reservoir&pageSize=200&pageIndex="

start_page = 38      # starting page index
max_pages = 3        # number of pages to extract
all_data = []

for page_index in range(start_page, start_page + max_pages):
    url = base_search_url + str(page_index)
    driver.get(url)

    # Wait for search results to load
    time.sleep(3)

    profile_links = driver.find_elements(By.CSS_SELECTOR, "a[href^='/000']")
    if not profile_links:
        break

    profile_urls = [link.get_attribute('href') for link in profile_links]

    # Loop through each profile
    for profile_url in profile_urls:
        driver.get(profile_url)

        # Let Angular content load
        try:
            # Wait for any <h1> to be present (ORCID name is in h1)
            name_element = wait.until(
                EC.presence_of_element_located((By.TAG_NAME, "h1"))
            )
            name = name_element.text.strip()
            if not name:
                name = "Name empty"
        except (TimeoutException, NoSuchElementException):
            name = "Name not found"

        # Try email (only works if email is public)
        try:
            email_element = driver.find_element(
                By.CSS_SELECTOR, "span.row.orc-font-body-small"
            )
            email = email_element.text.strip()
            if not email:
                email = "Email empty"
        except NoSuchElementException:
            email = "Email not found"

        all_data.append({
            'url': profile_url,
            'name': name,
            'email': email
        })

        # Optional small pause
        time.sleep(1)

# Save to CSV
with open('orcid_profiles_upto_5_pages.csv', 'w', newline='', encoding='utf-8') as csvfile:
    fieldnames = ['url', 'name', 'email']
    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
    writer.writeheader()
    for entry in all_data:
        writer.writerow(entry)

driver.quit()
