import json, re, urllib.request
from datetime import datetime, timezone

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

def try_get_price(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ru-RU,ru;q=0.9"})
        with urllib.request.urlopen(req, timeout=20) as r:
            html = r.read(300000).decode("utf-8", "ignore")
        # Пробуем найти цену в JSON-LD разметке
        m = re.search(r'"price"\s*:\s*"?(\d{2,6})"?', html)
        if m:
            return int(m.group(1)), "ok"
        return None, "blocked"
    except Exception:
        return None, "blocked"

def main():
    path = "data/prices.json"
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    for item in data["items"]:
        url = item.get("url", "").strip()
        if not url:
            item["status"] = "manual"
            continue
        price, status = try_get_price(url)
        if price:
            item["price"] = price
            item["status"] = "ok"
        else:
            item["status"] = "blocked"

    data["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("prices.json updated:", data["updated_at"])

if __name__ == "__main__":
    main()
