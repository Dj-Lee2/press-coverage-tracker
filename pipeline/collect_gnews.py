"""구글뉴스 RSS 수집(월별×검색어). 출력: pool_gnews_raw.json → 이어서 decode_gnews.py로 원문 URL 복원."""
import sys, json, re, time
import requests
from bs4 import BeautifulSoup
import pipecfg
sys.stdout.reconfigure(encoding="utf-8")
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/128.0 Safari/537.36"}
cfg = pipecfg.load(sys.argv[1] if len(sys.argv) > 1 else None)
MONTHS = pipecfg.month_windows(cfg, sep="-")
pool = {}
for q in cfg["queries"]["gnews"]:
    for a, b in MONTHS:
        try:
            r = requests.get("https://news.google.com/rss/search",
                             params={"q": f"{q} after:{a} before:{b}", "hl": "ko", "gl": "KR", "ceid": "KR:ko"},
                             headers=H, timeout=30)
            items = BeautifulSoup(r.text, "xml").find_all("item")
        except Exception as e:
            print("ERR", q, a, e, flush=True); continue
        n = 0
        for it in items:
            link = it.link.text if it.link else ""
            if not link or link in pool:
                continue
            title = re.sub(r"\s+-\s+[^-]+$", "", it.title.text).strip() if it.title else ""
            pool[link] = {"title": title, "press": it.source.text if it.source else "",
                          "pub": it.pubDate.text if it.pubDate else "", "glink": link, "url": "", "query": q, "src": "gnews"}
            n += 1
        print(f"gnews {q!r} {a[:7]}: {len(items)} items, {n} new (pool {len(pool)})", flush=True)
        time.sleep(0.5)
json.dump(list(pool.values()), open("pool_gnews_raw.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DONE raw", len(pool), "→ 다음: python decode_gnews.py")
