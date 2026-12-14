"""보도자료(주제)별 집중 수집 — 네이버웹·DuckDuckGo·구글뉴스에서 제목 구문으로 검색. 출력: pool_topics.json"""
import sys, json, re, time, urllib.parse
import requests
from bs4 import BeautifulSoup
import pipecfg
sys.stdout.reconfigure(encoding="utf-8")
try:
    from googlenewsdecoder import gnewsdecoder
except ImportError:
    gnewsdecoder = None
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36",
     "Accept-Language": "ko-KR,ko;q=0.9"}
NEWSLIKE = re.compile(r"articleView|/news/|/article/|newsView|view\.php|/view/|news\.php|idxno=|/n_news/|/arti/|newsis|yna\.co\.kr|news1\.kr|newspim|kbs\.co\.kr|korea\.kr/briefing/pressRelease|rda\.go\.kr", re.I)
DENY = re.compile(r"naver\.com|daum\.net|kakao|tistory|blog\.|youtube|coupang|instagram|facebook|brunch|cafe\.|sitemap|policyBriefing|thinkpool|reportworld", re.I)
cfg = pipecfg.load(sys.argv[1] if len(sys.argv) > 1 else None)
pool = {}


def add(url, title, press, src, key):
    k = re.sub(r"^https?://(www\.|m\.)?", "", url).split("?utm")[0].split("&utm")[0].rstrip("/")
    if k not in pool:
        pool[k] = {"title": title, "url": url, "press": press, "src": src, "topic": key}


def naver_web(q, ds, de, key, pages=4):
    for p in range(pages):
        r = requests.get("https://search.naver.com/search.naver",
                         params={"where": "web", "query": q, "sm": "tab_opt",
                                 "nso": f"so:dd,p:from{ds}to{de}", "start": str(p * 10 + 1)}, headers=H, timeout=30)
        s = BeautifulSoup(r.text, "html.parser"); n = 0
        for a in s.select("a[href^='http']"):
            h = a["href"]; t = a.get_text(" ", strip=True).replace("새 창 열림", "").strip()
            if DENY.search(h) or not NEWSLIKE.search(h) or len(t) < 12 or "›" in t or re.match(r"\d{4}\.\d{2}\.\d{2}\.", t):
                continue
            add(h, t, "", "naverweb", key); n += 1
        if n == 0:
            break
        time.sleep(0.4)


def ddg(q, key):
    for off in (0, 30):
        r = requests.post("https://html.duckduckgo.com/html/", data={"q": q, "kl": "kr-kr", "s": str(off)}, headers=H, timeout=30)
        s = BeautifulSoup(r.text, "html.parser"); n = 0
        for a in s.select("a.result__a"):
            h = a.get("href", ""); t = a.get_text(" ", strip=True)
            if h.startswith("//duckduckgo.com/l/?uddg="):
                h = urllib.parse.unquote(h.split("uddg=")[1].split("&")[0])
            if not h.startswith("http") or DENY.search(h) or not NEWSLIKE.search(h):
                continue
            add(h, t, "", "ddg", key); n += 1
        if n == 0:
            break
        time.sleep(1.0)


def gnews(q, a, b, key):
    r = requests.get("https://news.google.com/rss/search",
                     params={"q": f"{q} after:{a} before:{b}", "hl": "ko", "gl": "KR", "ceid": "KR:ko"}, headers=H, timeout=30)
    for it in BeautifulSoup(r.text, "xml").find_all("item"):
        u = ""
        if gnewsdecoder:
            try:
                d = gnewsdecoder(it.link.text, interval=0.5)
                u = d.get("decoded_url", "") if d.get("status") else ""
            except Exception:
                u = ""
        if u:
            add(u, re.sub(r"\s+-\s+[^-]+$", "", it.title.text).strip(), it.source.text if it.source else "", "gnews", key)


for t in cfg.get("topics", []):
    key = t["key"]; ds, de = t["window"][0].replace("-", ""), t["window"][1].replace("-", "")
    for q in t["queries"]:
        for fn in (lambda: naver_web(q, ds, de, key), lambda: ddg(q, key), lambda: gnews(q, t["window"][0], t["window"][1], key)):
            try:
                fn()
            except Exception as e:
                print("ERR", key, q, str(e)[:80], flush=True)
    sel = [v for v in pool.values() if v["topic"] == key and re.search(t["pattern"], v["title"])]
    print(f"=== {key} {t['name']}: {len(sel)} matched", flush=True)
json.dump(list(pool.values()), open("pool_topics.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DONE topics", len(pool), flush=True)
