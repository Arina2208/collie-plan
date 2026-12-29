#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
update_data.py — опрашивает сайты питомников и обновляет data/kennels.json.
Запускается GitHub Actions раз в день (или вручную: python scripts/update_data.py).
Извлекает: даты рождения помётов, ценовые упоминания, выдержки о щенках.
"""
import json, hashlib, re, html, os, sys, urllib.request
from datetime import datetime, timezone

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

SITES = [
    {"id": "iceguard",  "name": "Ice Guard",    "pages": ["https://xn--90agdmjgatdqc.xn--p1ai/puppies", "https://xn--90agdmjgatdqc.xn--p1ai"], "display_url": "бордерколли.рф"},
    {"id": "ptw",       "name": "Play To Win",  "pages": ["https://bordercollie-ptw.ru/puppies/"],        "display_url": "bordercollie-ptw.ru"},
    {"id": "nelli",     "name": "Нелли Лайм",   "pages": ["https://nelli-laim.ru/puppies/", "https://nelli-laim.ru"], "display_url": "nelli-laim.ru"},
    {"id": "atapaski",  "name": "Атапаски",     "pages": ["https://atapaski.ru/schenki"],                 "display_url": "atapaski.ru"},
    {"id": "djehan",    "name": "Джехан Гир",   "pages": ["https://djehan-gir.ru"],                       "display_url": "djehan-gir.ru"},
    {"id": "elit",      "name": "Элит Шик",     "pages": ["https://bordercolli.ru"],                      "display_url": "bordercolli.ru"},
    {"id": "imlegend",  "name": "I'M A LEGEND", "pages": ["https://vk.ru/bordercollie_kennel"],           "display_url": "vk.ru/bordercollie_kennel"},
    {"id": "vysshaya",  "name": "Высшая проба", "pages": ["https://vk.ru/alparomeo"],                     "display_url": "vk.ru/alparomeo"},
]

KW_GEN = ["щенк", "свободн", "помёт", "помет", "родились", "вязка", "бронь", "резерв", "доступен", "в наличии"]
KW_PRICE = ["₽", "руб", "тыс", "стоимость", "цена"]

def get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ru"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(600000).decode("utf-8", "ignore"), r.status

def clean(t):
    t = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", t, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t))

def frags_around(text, keywords, maxfrags=10, maxchars=280):
    out, seen = [], set()
    for kw in keywords:
        for m in re.finditer(re.escape(kw), text, re.I):
            s, e = max(0, m.start() - 120), min(len(text), m.end() + 160)
            frag = text[s:e].strip()
            key = frag[:60].lower()
            if key not in seen and len(frag) > 30:
                seen.add(key)
                out.append(frag[:maxchars])
            if len(out) >= maxfrags:
                return out
    return out

MONTHS = r"(?:январ|феврал|марта?|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)а?"

def extract_dates(text):
    found = []
    # формат «родились 08.09.2026»
    for m in re.finditer(r"родили[сш]?\s+(\d{1,2}\s+" + MONTHS + r"\s+\d{4}|\d{1,2}\.\d{1,2}\.\d{4})", text, re.I):
        if m.group(1) not in found:
            found.append(m.group(1))
    # формат «18 октября 2026» рядом со словами щенк/помёт/вязка
    for m in re.finditer(r"(\d{1,2}\s+" + MONTHS + r"\s+\d{4}|\d{1,2}\.\d{1,2}\.\d{4})", text, re.I):
        ctx = text[max(0, m.start()-90):m.end()+90]
        if re.search(r"(щенк|помёт|помет|вязка|родили|родились)", ctx, re.I) and m.group(1) not in found:
            found.append(m.group(1))
    return found[:8]

def extract_prices(text):
    out = []
    for m in re.finditer(r"((?:от\s?)?[\d\s\u00a0]{3,9}\s?(?:тыс\.?|₽|руб))", text):
        frag = text[max(0, m.start()-100):m.end()+100].strip()
        if frag not in out:
            out.append(frag[:240])
        if len(out) >= 6:
            break
    return out

def main():
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out_path = os.path.join("data", "kennels.json")
    prev = {}
    if os.path.exists(out_path):
        try:
            with open(out_path, encoding="utf-8") as f:
                prev = {it["id"]: it for it in json.load(f).get("items", [])}
        except Exception:
            prev = {}

    items = []
    for s in SITES:
        item = {"id": s["id"], "name": s["name"], "display_url": s["display_url"],
                "urls": s["pages"], "checked_at": now, "status": "error",
                "litters": [], "prices": [], "fragments": [], "changed": False}
        all_text, ok_count, err = "", 0, []
        for u in s["pages"]:
            try:
                raw, code = get(u)
                if code == 200:
                    ok_count += 1
                    all_text += " " + clean(raw)
                if "vk." in u and re.search(r"captcha|Подтвердите, что запросы отправляли вы", raw, re.I):
                    err.append("vk_captcha")
            except Exception as e:
                err.append(f"{type(e).__name__}")
        if ok_count:
            item["status"] = "ok" if not err else err[0]
        elif err:
            item["status"] = err[0]
        if all_text:
            item["litters"] = extract_dates(all_text)
            item["prices"] = extract_prices(all_text)
            item["fragments"] = frags_around(all_text, KW_GEN, maxfrags=10)
        blob = "\n".join(item["litters"] + item["prices"] + item["fragments"])
        item["content_hash"] = hashlib.sha256(blob.encode()).hexdigest()[:12]
        old = prev.get(s["id"])
        if old and old.get("content_hash"):
            item["changed"] = old["content_hash"] != item["content_hash"]
        items.append(item)

    data = {
        "generated_at": now,
        "generated_by": "GitHub Actions / scripts/update_data.py",
        "note": "Автоматическая выборка с публичных страниц питомников: даты помётов, ценовые упоминания и выдержки. Это не официальный прайс — детали сверяй у заводчика.",
        "items": items,
    }
    os.makedirs("data", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    ok = sum(1 for i in items if i["status"] == "ok")
    changed = [i["name"] for i in items if i["changed"]]
    print(f"kennels.json updated: {now}; ok {ok}/{len(items)}; changed: {', '.join(changed) or 'none'}")

if __name__ == "__main__":
    sys.exit(main())
