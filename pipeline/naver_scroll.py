"""Naver news search via Playwright infinite scroll (collects ALL results, not just first page)."""
import sys, json, re, time, urllib.parse
from playwright.sync_api import sync_playwright
from browser import launch_sync
sys.stdout.reconfigure(encoding="utf-8")

EXTRACT = """
() => {
  const out = []; const seen = new Set();
  document.querySelectorAll('a[href]').forEach(a => {
    const h = a.querySelector('[class*="headline"]'); if (!h) return;
    const title = h.innerText.trim(); const href = a.href;
    if (!title || seen.has(href)) return; seen.add(href);
    let c = a;
    for (let i = 0; i < 12 && c; i++) { c = c.parentElement; if (c && c.querySelector('.sds-comps-profile-info-title-text')) break; }
    const press = c ? (c.querySelector('.sds-comps-profile-info-title-text')||{}).innerText || '' : '';
    const date = c ? (c.querySelector('.sds-comps-profile-info-subtext')||{}).innerText || '' : '';
    const desc = c ? (c.querySelector('[class*="body1"]')||{}).innerText || '' : '';
    const nv = c ? c.querySelector('a[href*="n.news.naver.com"]') : null;
    out.push({title, url: href, press: press.replace(/새 창 열림|언론사 선정/g,'').trim(), date: date.trim(), desc: desc.slice(0,200), naver: nv ? nv.href : ''});
  });
  return out;
}
"""

def search_all(page, query, ds, de, max_items=500, stagnant_limit=5):
    nso = f"so:dd,p:from{ds.replace('.','')}to{de.replace('.','')}"
    url = ("https://search.naver.com/search.naver?where=news&sort=1&pd=3&photo=0&field=0&office_type=0&office_section_code=0"
           f"&query={urllib.parse.quote(query)}&ds={ds}&de={de}&nso={urllib.parse.quote(nso)}")
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(1500)
    last, stagnant = -1, 0
    while True:
        page.mouse.wheel(0, 30000)
        page.wait_for_timeout(1000)
        n = page.evaluate("document.querySelectorAll('a [class*=\"headline\"]').length")
        if n == last:
            stagnant += 1
        else:
            stagnant, last = 0, n
        if stagnant >= stagnant_limit or n >= max_items:
            break
    items = page.evaluate(EXTRACT)
    for it in items:
        it["query"] = query
    return items

if __name__ == "__main__":
    spec = json.load(open(sys.argv[1], encoding="utf-8"))  # [{"key":..,"queries":[..],"ds":..,"de":..,"pat":..}]
    out_path = sys.argv[2]
    result = {}
    with sync_playwright() as p:
        browser = launch_sync(p)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR",
              user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36")
        page = ctx.new_page()
        for s in spec:
            pool = {}
            for q in s["queries"]:
                try:
                    items = search_all(page, q, s["ds"], s["de"], s.get("max", 500))
                except Exception as e:
                    print("ERR", s["key"], q, str(e)[:100], flush=True); continue
                for it in items:
                    pool.setdefault(it["url"], it)
                print(f"[{s['key']}] {q!r}: {len(items)} (pool {len(pool)})", flush=True)
            pat = re.compile(s["pat"]) if s.get("pat") else None
            sel = [it for it in pool.values() if not pat or pat.search(it["title"] + " " + it["desc"])]
            result[s["key"]] = sel
            print(f"=== {s['key']}: {len(sel)} matched of {len(pool)}", flush=True)
            json.dump(result, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        browser.close()
