from __future__ import annotations

import base64, csv, difflib, io, itertools, logging, os, re, time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np
from PIL import Image
import pytesseract
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# ───────── LOGGING ──────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("r-square")

# ───────── CONFIG ──────────
@dataclass
class Config:
    rsq_email:    str = "mjonathon989@gmail.com"
    rsq_password: str = "1234509876"

    # FULL path to tesseract.exe
    tesseract:    Path = Path(r"C:\ValidEmails\Tesseract\tesseract.exe")

    # FULL path to CSV file (not just folder)
    out_csv:      Path = Path(r"C:\ValidEmails\researchsquare_authors\abc.csv")

    browse_url:   str = ("https://www.researchsquare.com/browse?offset=0&postedAfter=2023-01-01&postedBefore=2023-12-31&status=all&unified=reservoir")
    login_url:    str = "https://www.researchsquare.com/login"


C = Config()

# ensure Tesseract exists
if not C.tesseract.exists():
    raise FileNotFoundError(f"Tesseract not found → {C.tesseract}")

pytesseract.pytesseract.tesseract_cmd = str(C.tesseract)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

AMBIGUOUS_MAP = {"0": "o", "1": "l", "5": "s", "8": "b", "6": "g", "2": "z"}
COMMON_DOMAINS = {
    "gmail.com", "hotmail.com", "yahoo.com", "outlook.com", "icloud.com",
    "live.com", "qq.com", "163.com", "126.com", "sina.com", "foxmail.com",
}

def _ambig_perms(token: str) -> Iterable[str]:
    pos = [i for i, c in enumerate(token) if c in AMBIGUOUS_MAP]
    for mask in itertools.product((0, 1), repeat=len(pos)):
        chars = list(token)
        for idx, flip in zip(pos, mask):
            if flip:
                chars[idx] = AMBIGUOUS_MAP[chars[idx]]
        yield "".join(chars)

def _domain_fix(local: str, dom: str) -> str | None:
    for good in COMMON_DOMAINS:
        if difflib.SequenceMatcher(None, dom, good).ratio() > 0.83:
            cand = f"{local}@{good}"
            if EMAIL_RE.fullmatch(cand):
                return cand
    return None

def scrub_email(raw: str, min_conf: int) -> str:
    txt = raw.replace(" ", "").lower()
    if EMAIL_RE.fullmatch(txt):
        return txt

    for alt in _ambig_perms(txt):
        if EMAIL_RE.fullmatch(alt):
            return alt

    if "@" in txt:
        local, _, dom = txt.partition("@")
        fixed = _domain_fix(local, dom)
        if fixed:
            return fixed

    if min_conf < 60:
        for alt in difflib.get_close_matches(txt, list(_ambig_perms(txt)), n=6, cutoff=0.7):
            if EMAIL_RE.fullmatch(alt):
                return alt

    return f"Invalid? {raw.strip()}"

def preprocess_image(img: Image.Image, *, min_height: int = 60) -> Image.Image:
    gray   = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2GRAY)
    gray   = cv2.bilateralFilter(gray, d=9, sigmaColor=75, sigmaSpace=75)
    blur   = cv2.GaussianBlur(gray, (0, 0), sigmaX=3)
    sharp  = cv2.addWeighted(gray, 1.8, blur, -0.8, 0)
    bw     = cv2.adaptiveThreshold(
        sharp, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        15, 11
    )
    h, w   = bw.shape
    scale  = max(1, int(np.ceil(min_height / h)))
    bw_big = cv2.resize(bw, (w * scale, h * scale), interpolation=cv2.INTER_CUBIC)
    return Image.fromarray(bw_big)

def extract_email_from_base64(src: str) -> str:
    if src.startswith("data:image"):
        src = src.split(",", 1)[1]
    try:
        img  = Image.open(io.BytesIO(base64.b64decode(src)))
        proc = preprocess_image(img)
        data = pytesseract.image_to_data(
            proc,
            config=(
                "--oem 1 --psm 7 "
                "-c tessedit_char_whitelist="
                "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@._-%+"
            ),
            output_type=pytesseract.Output.DICT,
        )
        text = " ".join(data["text"]).strip()
        conf = [c for c in data["conf"] if c != -1]
        min_conf = min(conf) if conf else 100
        return scrub_email(text, min_conf)
    except Exception as e:
        return f"⚠️ err: {e}"

SUP_DIGITS = "0123456789\u2070\u00B9\u00B2\u00B3\u2074\u2075\u2076\u2077\u2078\u2079"
def clean_author_name(raw: str) -> str:
    return re.sub(rf"\s*[{re.escape(SUP_DIGITS)},\s]+$", "", raw.strip())

def make_driver() -> webdriver.Chrome:
    opts = Options()
    opts.add_argument("--window-size=1920,1080")
    # Headless Chrome (modern mode for Chrome >= 109)
    opts.add_argument("--headless=new")
    # Optional stability flags for servers/CI:
    # opts.add_argument("--no-sandbox")
    # opts.add_argument("--disable-gpu")
    # opts.add_argument("--disable-dev-shm-usage")
    return webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=opts)

def login(wd: webdriver.Chrome, wait: WebDriverWait) -> None:
    wd.get(C.login_url)
    try:
        wait.until(EC.element_to_be_clickable((By.XPATH, "//button[contains(.,'Accept')]"))).click()
    except Exception:
        pass
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "input[type='email']"))).send_keys(C.rsq_email)
    wd.find_element(By.CSS_SELECTOR, "input[type='password']").send_keys(C.rsq_password)
    wd.find_element(By.XPATH, "//button[@type='submit' and normalize-space()='Sign in']").click()
    wait.until(lambda d: "login" not in d.current_url.lower())
    log.info("Logged in ✔")

def scrape() -> None:
    C.out_csv.parent.mkdir(parents=True, exist_ok=True)
    with make_driver() as driver, open(C.out_csv, "w", newline="", encoding="utf-8") as fp:
        wait = WebDriverWait(driver, 20)
        writer = csv.writer(fp)
        writer.writerow(["Article URL", "Article Title", "Author Name", "Email"])

        login(driver, wait)
        driver.get(C.browse_url)

        while True:
            time.sleep(3)
            cards = driver.find_elements(By.CSS_SELECTOR, "a.article-title.color-text-90")
            urls  = {
                href if href and href.startswith("http")
                else "https://www.researchsquare.com" + href
                for href in (c.get_attribute("href") for c in cards)
                if href
            }
            log.info("Found %d articles", len(urls))

            for url in urls:
                try:
                    driver.execute_script("window.open(arguments[0], '_blank');", url)
                    driver.switch_to.window(driver.window_handles[1])
                    wait.until(EC.presence_of_element_located((By.TAG_NAME, "h1")))
                    title = driver.find_element(By.TAG_NAME, "h1").text.strip()

                    try:
                        driver.find_element(By.CSS_SELECTOR, "button.tw-group.tw-min-w-full").click()
                        time.sleep(0.8)
                    except Exception:
                        pass

                    for blk in driver.find_elements(
                        By.CSS_SELECTOR,
                        "div.tw-flex.tw-pb-2.last\\:tw-pb-0.tw-align-center"
                    ):
                        p_tags = blk.find_elements(By.TAG_NAME, "p")
                        if not p_tags:
                            continue
                        raw_name = p_tags[0].text
                        name = clean_author_name(raw_name)

                        email_btn = blk.find_elements(By.XPATH, ".//span[.='Email']")
                        if not email_btn:
                            continue
                        driver.execute_script("arguments[0].click();", email_btn[0])
                        time.sleep(1.2)

                        try:
                            img = wait.until(
                                EC.presence_of_element_located(
                                    (By.CSS_SELECTOR, "img[alt='Email Image'][src^='data:image']")
                                )
                            )
                            email = extract_email_from_base64(img.get_attribute("src"))
                            log.info("• %-28s → %s", name[:28], email)
                            writer.writerow([url, title, name, email])
                        except Exception as e:
                            log.warning("No badge for %s (%s)", name, e)

                finally:
                    if len(driver.window_handles) > 1:
                        driver.close()
                        driver.switch_to.window(driver.window_handles[0])

            try:
                nxt = driver.find_element(
                    By.CSS_SELECTOR,
                    "a.pagination-link[aria-label='Go to next page']"
                )
                if "disabled" in nxt.get_attribute("class"):
                    log.info("Reached last browse page ✔")
                    break
                nxt.click()
            except Exception:
                log.info("Pagination finished ✔")
                break

    log.info("Done 🎉  → %s", C.out_csv)

if __name__ == "__main__":
    scrape()
