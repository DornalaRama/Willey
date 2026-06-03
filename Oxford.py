from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import csv
import json
import time

# Configuration
BASE_URL = "https://www.theology.ox.ac.uk"
STAFF_PAGE_URL = "https://www.theology.ox.ac.uk/other-associated-staff"
TOTAL_PAGES = 5

def extract_staff_data_selenium():
    """
    Extract staff names and emails using Selenium (handles JavaScript rendering)
    """
    all_staff = []
    
    # Setup Chrome options
    chrome_options = Options()
    # chrome_options.add_argument("--headless")  # Uncomment to run silently
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    
    driver = webdriver.Chrome(options=chrome_options)
    
    try:
        for page_num in range(TOTAL_PAGES):
            page_url = f"{STAFF_PAGE_URL}?page-5243186={page_num}"
            print(f"\nScraping page {page_num + 1}...")
            print(f"URL: {page_url}")
            
            driver.get(page_url)
            
            # Wait for the React component to render
            wait = WebDriverWait(driver, 15)
            
            try:
                # Wait for listing items to appear
                wait.until(
                    EC.presence_of_all_elements_located(
                        (By.CSS_SELECTOR, "a.listing-item-link")
                    )
                )
                
                time.sleep(2)  # Give extra time for full rendering
                
                # Find all profile links
                profile_links = driver.find_elements(By.CSS_SELECTOR, "a.listing-item-link")
                print(f"Found {len(profile_links)} profiles on this page")
                
                # Get all href values before navigating
                profile_urls = []
                for link in profile_links:
                    href = link.get_attribute('href')
                    if href:
                        # FIX: Check if href already has the full URL
                        if href.startswith('http'):
                            profile_urls.append(href)
                        else:
                            # Remove leading slash and construct properly
                            href = href.lstrip('/')
                            profile_urls.append(f"{BASE_URL}/{href}")
                
                # Process each profile
                for idx, profile_url in enumerate(profile_urls, 1):
                    print(f"  [{idx}/{len(profile_urls)}] Processing: {profile_url}")
                    
                    try:
                        driver.get(profile_url)
                        time.sleep(1)
                        
                        # Extract name from h1.page-header
                        try:
                            header = driver.find_element(By.CSS_SELECTOR, "h1.page-header")
                            staff_name = header.text.strip()
                        except:
                            staff_name = "N/A"
                        
                        # Extract email from mailto link
                        email = "N/A"
                        try:
                            email_element = driver.find_element(
                                By.XPATH, 
                                "//a[starts-with(@href, 'mailto:')]"
                            )
                            email = email_element.text.strip()
                        except:
                            pass
                        
                        all_staff.append({
                            'Name': staff_name,
                            'Email': email,
                            'Profile URL': profile_url
                        })
                        
                        print(f"      ✓ {staff_name} - {email}")
                    
                    except Exception as e:
                        print(f"      ✗ Error: {str(e)[:80]}")
            
            except Exception as e:
                print(f"Error on page {page_num + 1}: {e}")
    
    finally:
        driver.quit()
    
    return all_staff

def save_to_csv(staff_data, filename='theology_staff.csv'):
    """Save to CSV file"""
    if not staff_data:
        print("No staff data to save.")
        return
    
    try:
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['Name', 'Email', 'Profile URL']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(staff_data)
        print(f"\n✓ Data saved to {filename}")
    except IOError as e:
        print(f"Error saving CSV: {e}")

def save_to_json(staff_data, filename='theology_staff.json'):
    """Save to JSON file"""
    if not staff_data:
        print("No staff data to save.")
        return
    
    try:
        with open(filename, 'w', encoding='utf-8') as jsonfile:
            json.dump(staff_data, jsonfile, indent=2, ensure_ascii=False)
        print(f"✓ Data saved to {filename}")
    except IOError as e:
        print(f"Error saving JSON: {e}")

if __name__ == "__main__":
    print("=" * 60)
    print("Oxford Theology Staff Extraction (Selenium)")
    print("=" * 60)
    
    staff_data = extract_staff_data_selenium()
    
    print("\n" + "=" * 60)
    print(f"Total staff members extracted: {len(staff_data)}")
    print("=" * 60)
    
    save_to_csv(staff_data)
    save_to_json(staff_data)
    
    print("\n✓ Extraction complete!")
