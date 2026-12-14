import requests, re, json, sys, time
from bs4 import BeautifulSoup
sys.stdout.reconfigure(encoding="utf-8")
H = {"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36","Accept-Language":"ko-KR,ko;q=0.9"}
def search(query, ds, de, max_pages=5):
    items = []
    for p in range(max_pages):
        start = p*10+1
        params = {"where":"news","query":query,"sort":"1","pd":"3","ds":ds,"de":de,
                  "nso":f"so:dd,p:from{ds.replace('.','')}to{de.replace('.','')}","start":str(start)}
        r = requests.get("https://search.naver.com/search.naver", params=params, headers=H, timeout=20)
        s = BeautifulSoup(r.text, "html.parser")
        heads = s.select('a[href] [class*="headline"]')
        if not heads: break
        n_new = 0
        for h in heads:
            a = h.find_parent("a")
            # container: walk up until we find profile info
            c = a
            for _ in range(10):
                c = c.parent
                if c is None: break
                if c.select_one(".sds-comps-profile-info-title-text"): break
            press = c.select_one(".sds-comps-profile-info-title-text") if c else None
            date = c.select_one(".sds-comps-profile-info-subtext") if c else None
            naver = c.select_one('a[href*="n.news.naver.com"]') if c else None
            desc = c.select_one('[class*="body1"]') if c else None
            it = {"title": h.get_text(" ", strip=True), "url": a["href"],
                  "press": re.sub(r"새 창 열림|언론사 선정", "", press.get_text(" ", strip=True)).strip() if press else "",
                  "date": date.get_text(" ", strip=True) if date else "",
                  "naver": naver["href"] if naver else "",
                  "desc": desc.get_text(" ", strip=True)[:200] if desc else "",
                  "query": query}
            if it["url"] not in {x["url"] for x in items}:
                items.append(it); n_new += 1
        if n_new == 0: break
        time.sleep(0.7)
    return items
if __name__ == "__main__":
    q = sys.argv[1]; ds = sys.argv[2]; de = sys.argv[3]; mp = int(sys.argv[4]) if len(sys.argv)>4 else 5
    res = search(q, ds, de, mp)
    out = sys.argv[5] if len(sys.argv)>5 else None
    if out: json.dump(res, open(out,"w",encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[{q}] {ds}~{de}: {len(res)} items")
    for it in res: print(f"  {it['date']:>14} | {it['press']:<12} | {it['title'][:70]}")
