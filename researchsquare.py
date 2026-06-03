from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException
import time
import csv
import traceback


class ResearchSquareAuthorExtractor:
    def __init__(self):
        chrome_options = Options()
        # while debugging keep the browser visible
        # chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--start-maximized")

        self.driver = webdriver.Chrome(options=chrome_options)

        self.browse_url = (
            "https://www.researchsquare.com/browse"
            "?offset=0&postedAfter=2025-04-10&postedBefore=2026-02-09"
            "&status=all&unified=petroleum"
        )

        self.authors_data = []
        self.login_email = "ouhhyui@kklk.com"
        self.login_password = "1234569870"

    def _find_email_input(self, wait):
        # 1) generic email input
        try:
            return wait.until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, "input[type='email']")
                )
            )
        except TimeoutException:
            pass

        # 2) placeholder-based fallback (adjust text if UI is different)
        try:
            return wait.until(
                EC.presence_of_element_located(
                    (
                        By.XPATH,
                        "//input[contains(@placeholder,'email') or "
                        "contains(@placeholder,'Email') or "
                        "contains(@aria-label,'email') or "
                        "contains(@aria-label,'Email')]",
                    )
                )
            )
        except TimeoutException:
            pass

        # 3) last resort: any text input in the login form
        try:
            return wait.until(
                EC.presence_of_element_located(
                    (
                        By.XPATH,
                        "//form//input[@type='text' or @type='email']",
                    )
                )
            )
        except TimeoutException:
            raise TimeoutException("Could not locate email input field on login page")

    def _find_password_input(self, wait):
        # 1) normal password field
        try:
            return wait.until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, "input[type='password']")
                )
            )
        except TimeoutException:
            pass

        # 2) placeholder-based
        try:
            return wait.until(
                EC.presence_of_element_located(
                    (
                        By.XPATH,
                        "//input[@type='password' or "
                        "contains(@placeholder,'password') or "
                        "contains(@placeholder,'Password')]",
                    )
                )
            )
        except TimeoutException:
            raise TimeoutException("Could not locate password input field on login page")

    def login(self):
        try:
            print("🔐 Opening login page...")
            self.driver.get("https://www.researchsquare.com/login")

            wait = WebDriverWait(self.driver, 20)

            # wait for any input to ensure form is rendered
            wait.until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, "input")
                )
            )

            email_input = self._find_email_input(wait)
            password_input = self._find_password_input(wait)

            # login button
            login_button = wait.until(
                EC.element_to_be_clickable(
                    (
                        By.XPATH,
                        "//button[contains(., 'Sign in') "
                        "or contains(., 'Log in') "
                        "or @type='submit']",
                    )
                )
            )

            email_input.clear()
            email_input.send_keys(self.login_email)
            password_input.clear()
            password_input.send_keys(self.login_password)
            login_button.click()

            # login success: URL no longer contains /login
            wait.until_not(EC.url_contains("/login"))
            print("✅ Login successful")

        except Exception:
            print("❌ Login failed:")
            traceback.print_exc()
            raise

    def accept_cookies(self):
        try:
            btn = WebDriverWait(self.driver, 4).until(
                EC.element_to_be_clickable(
                    (
                        By.XPATH,
                        "//button[contains(text(), 'Accept') "
                        "or contains(text(), 'accept')]",
                    )
                )
            )
            self.driver.execute_script("arguments[0].click();", btn)
            time.sleep(0.5)
            print("   ✅ Cookies accepted")
        except TimeoutException:
            pass
        except Exception:
            pass

    def get_article_links(self):
        try:
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_all_elements_located(
                    (
                        By.CSS_SELECTOR,
                        "a.article-title.color-text-90, a[href*='/article/']",
                    )
                )
            )
            elems = self.driver.find_elements(
                By.CSS_SELECTOR,
                "a.article-title.color-text-90, a[href*='/article/']",
            )
            links = []
            for e in elems:
                href = e.get_attribute("href")
                if href and "/article/" in href:
                    links.append(href)
            links = list(dict.fromkeys(links))
            print(f"   📋 Found {len(links)} article links")
            return links
        except TimeoutException:
            print("   ❌ Timeout waiting for articles")
            return []

    def expand_authors_section(self):
        xpaths = [
            "//button[contains(., 'Author')]",
            "//button[contains(., ',')]",
            "//h1/following-sibling::button[1]",
        ]
        for xp in xpaths:
            try:
                btn = self.driver.find_element(By.XPATH, xp)
                self.driver.execute_script("arguments[0].click();", btn)
                time.sleep(0.5)
                print("   ✅ Authors section expanded")
                return True
            except Exception:
                continue
        return False

    def _find_email_for_author(self, author_el):
        try:
            self.driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center'});",
                author_el,
            )
            time.sleep(0.2)
            parent = author_el.find_element(By.XPATH, ".//ancestor::div[3]")

            email_xpaths = [
                ".//span[contains(text(), 'Email')]",
                ".//button[contains(text(), 'Email')]",
                ".//a[contains(@href, 'mailto:')]",
            ]

            for xp in email_xpaths:
                try:
                    elems = parent.find_elements(By.XPATH, xp)
                    if not elems:
                        continue
                    btn = elems[0]
                    self.driver.execute_script("arguments[0].click();", btn)
                    time.sleep(0.3)
                    text = parent.text
                    for line in text.split("\n"):
                        line = line.strip()
                        if "@" in line and len(line) > 5 and not line.lower().startswith("email"):
                            return line
                except Exception:
                    continue
        except Exception:
            pass
        return None

    def extract_authors_from_article(self, url):
        try:
            print(f"   🔗 {url}")
            self.driver.get(url)
            time.sleep(2)
            self.accept_cookies()

            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "h1"))
            )
            title = "Unknown title"
            try:
                title = self.driver.find_element(By.TAG_NAME, "h1").text.strip()
            except Exception:
                pass
            print(f"   📄 {title[:80]}")

            self.expand_authors_section()

            selectors = [
                "p.tw-antialiased.tw-text-left.tw-text-sm.tw-text-black",
                ".author-name",
                "[class*='author'] p",
                ".authors p",
            ]
            authors = []
            for sel in selectors:
                elems = self.driver.find_elements(By.CSS_SELECTOR, sel)
                if elems:
                    authors = elems
                    break

            if not authors:
                print("   ⚠ No authors found")
                return

            print(f"   👥 Found {len(authors)} author entries")
            for a in authors:
                try:
                    name_text = a.text.strip()
                    if len(name_text) < 2:
                        continue
                    name_clean = name_text.rstrip("⁰¹²³⁴⁵⁶⁷⁸⁹").strip()
                    email = self._find_email_for_author(a)
                    if email:
                        print(f"     👤 {name_clean}")
                        print(f"     📧 {email}")
                        self.authors_data.append(
                            {
                                "article_title": title,
                                "article_url": url,
                                "author_name": name_clean,
                                "email": email,
                            }
                        )
                except Exception:
                    continue
        except Exception as e:
            print(f"   ❌ Article error: {e}")

    def get_total_pages(self):
        try:
            links = self.driver.find_elements(
                By.CSS_SELECTOR, "a.pagination-link"
            )
            nums = []
            for l in links:
                try:
                    n = int(l.text.strip())
                    nums.append(n)
                except ValueError:
                    continue
            if nums:
                return max(nums)
        except Exception:
            pass
        return 1

    def save_to_csv(self, filename="authors_emails.csv"):
        if not self.authors_data:
            print("⚠ No data to save")
            return
        unique = []
        seen = set()
        for r in self.authors_data:
            key = (r["author_name"], r["email"])
            if key not in seen:
                seen.add(key)
                unique.append(r)
        keys = ["article_title", "article_url", "author_name", "email"]
        with open(filename, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(unique)
        print(f"💾 Saved {len(unique)} rows to {filename}")

    def run(self, max_pages=2):
        try:
            print("🚀 RS Author Extractor")
            self.login()

            print("📄 Opening petroleum browse page after login...")
            self.driver.get(self.browse_url)
            time.sleep(3)
            self.accept_cookies()

            total_pages = min(self.get_total_pages(), max_pages)
            print(f"📊 Total pages: {total_pages}")

            page = 1
            total_articles = 0
            while page <= total_pages:
                print(f"\n📖 PAGE {page}/{total_pages}")
                links = self.get_article_links()
                for i, link in enumerate(links, start=1):
                    print(f"[{page}.{i}]")
                    self.extract_authors_from_article(link)
                    total_articles += 1
                    time.sleep(0.5)

                if page < total_pages:
                    next_offset = page * 10
                    next_url = (
                        f"{self.browse_url}&offset={next_offset}"
                        if "offset=" not in self.browse_url
                        else self.browse_url.replace(
                            self.browse_url.split("offset=")[1].split("&")[0],
                            str(next_offset),
                        )
                    )
                    print(f"   ⏭ Next page: {next_url}")
                    self.driver.get(next_url)
                    time.sleep(2)
                    self.accept_cookies()
                page += 1

            self.save_to_csv()
            print(f"\n✅ Done. Articles: {total_articles}, authors with emails: {len(self.authors_data)}")
        finally:
            self.driver.quit()


if __name__ == "__main__":
    extractor = ResearchSquareAuthorExtractor()
    extractor.run(max_pages=2)
