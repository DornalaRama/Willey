from pathlib import Path
import json

src = Path("sage_cookies.json")      # your current file (Netscape format)
dst = Path("sage_cookies_converted.json")

cookies = []

for line in src.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#"):
        continue

    parts = line.split("\t")
    if len(parts) != 7:
        continue

    domain, flag, path, secure, expiry, name, value = parts

    cookie = {
        "domain": domain,
        "path": path,
        "secure": secure.upper() == "TRUE",
        "expiry": int(expiry) if expiry.isdigit() else None,
        "name": name,
        "value": value,
    }
    cookies.append(cookie)

dst.write_text(json.dumps(cookies, indent=2), encoding="utf-8")
print(f"Written {len(cookies)} cookies to {dst}")
