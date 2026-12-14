"""네이버 웹문서 탭(뉴스 비제휴 매체) + 다음 뉴스 수집. 출력: pool_web.json"""
import sys, json, re, time
import requests
from bs4 import BeautifulSoup
from daum_news import daum
import pipecfg
sys.stdout.reconfigure(encoding="utf-8")
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36",
     "Accept-Language": "ko-KR,ko;q=0.9"}
NEWSLIKE = re.compile(r"articleView|/news/|/article/|newsView|view\.php|/view/|news\.php|idxno=|/n_news/|/arti/|newsis|yna\.co\.kr|news1\.kr|newspim", re.I)
DENY = re.compile(r"naver\.com|daum\.net|kakao|tistory|blog\.|youtube|coupang|11st|gmarket|smartstore|instagram|facebook|brunch|cafe\.|shopping|sitemap|policyBriefing|thinkpool|reportworld", re.I)
cfg = pipecfg.load(sys.argv[1] if len(sys.argv) > 1 else None)
MONTHS = pipecfg.month_windows(cfg, sep="")
pool = {}


def add(url, title, press, date, src, q):
    key = re.sub(r"^https?://(www\.)?", "", url).split("&utm")[0].split("?utm")[0]
    if key not in pool:
        pool[key] = {"title": title, "press": press, "date": date, "url": url, "src": src, "query": q}
        return 1
    return 0


def naver_web(q, ds, de, pages=4):
    tot = 0
    for p in range(pages):
        try:
            r = requests.get("https://search.naver.com/search.naver",
                             params={"where": "web", "query": q, "sm": "tab_opt",
                                     "nso": f"so:dd,p:from{ds}to{de}", "start": str(p * 10 + 1)},
                             headers=H, timeout=30)
        except Exception as e:
            print("ERR naverweb", q, e, flush=True); break
        s = BeautifulSoup(r.text, "html.parser")
        n = 0
        for a in s.select("a[href^='http']"):
            h = a["href"]; t = a.get_text(" ", strip=True).replace("새 창 열림", "").strip()
            if DENY.search(h) or not NEWSLIKE.search(h) or len(t) < 12:
                continue
            if re.search(r"^\d{4}\.\d{2}\.\d{2}\.", t) or "›" in t:
                continue
            n += add(h, t, "", "", "naverweb", q)
        tot += n
        if n == 0:
            break
        time.sleep(0.4)
    return tot


for q in cfg["queries"]["naver_web"]:
    for ds, de in MONTHS:
        n = naver_web(q, ds, de)
        print(f"naverweb {q!r} {ds[:6]}: +{n} (pool {len(pool)})", flush=True)
json.dump(list(pool.values()), open("pool_web.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for q in cfg["queries"]["daum"]:
    for ds, de in MONTHS:
        try:
            for p in range(1, 8):
                r = requests.get("https://search.daum.net/search",
                                 params={"w": "news", "q": q, "sort": "recency", "sd": ds + "000000",
                                         "ed": de + "235959", "period": "u", "p": str(p), "cluster": "n"},
                                 headers=H, timeout=30)
                s = BeautifulSoup(r.text, "html.parser")
                got = 0
                for a in s.select('a[href*="v.daum.net/v/"]'):
                    t = a.get_text(" ", strip=True)
                    if len(t) < 8:
                        continue
                    m = re.search(r"/v/(\d{8})", a["href"])
                    got += add(a["href"], t, "", (m.group(1)[:4] + "." + m.group(1)[4:6] + "." + m.group(1)[6:8] + ".") if m else "", "daum", q)
                if got == 0:
                    break
                time.sleep(0.4)
            print(f"daum {q!r} {ds[:6]}: pool {len(pool)}", flush=True)
        except Exception as e:
            print("ERR daum", q, e, flush=True)
json.dump(list(pool.values()), open("pool_web.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DONE web", len(pool), flush=True)
