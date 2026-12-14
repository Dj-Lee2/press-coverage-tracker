import re
import asyncio, json, re, sys, os
from playwright.async_api import async_playwright
from browser import launch_async
sys.stdout.reconfigure(encoding="utf-8")
HIDE_JS = """
() => {
  const kill = (el) => { try { el.style.setProperty('display','none','important'); } catch(e){} };
  document.querySelectorAll('*').forEach(el => {
    const cs = getComputedStyle(el);
    if (cs.position === 'fixed' || cs.position === 'sticky') {
      const r = el.getBoundingClientRect();
      // keep small fixed elements (e.g. tiny share buttons); kill overlays/popups/banners
      if (r.width * r.height > 40000 || r.top < 5 && r.height > 60 && r.width > 600) {
        if (!el.closest('header') || r.height > 200) kill(el);
      }
    }
  });
  document.querySelectorAll('[class*="popup"],[id*="popup"],[class*="layer-pop"],[class*="modal"],[class*="dimmed"],[class*="cookie"],[id*="cookie"],[class*="floating"],[id*="floating"],[class*="banner-top"],[class*="topBanner"]').forEach(el=>{
    const cs=getComputedStyle(el); if(cs.position==='fixed'||cs.position==='absolute') kill(el);
  });
  document.body.style.overflow='auto';
}
"""
DATE_JS = """
() => {
  const pick = (sel, attr) => { const e=document.querySelector(sel); return e ? (attr? e.getAttribute(attr): e.textContent) : null; };
  return {
    pub: pick('meta[property="article:published_time"]','content') || pick('meta[name="article:published_time"]','content') || pick('meta[property="og:article:published_time"]','content') || pick('meta[name="pubdate"]','content') || pick('meta[name="date"]','content') || pick('meta[itemprop="datePublished"]','content') || pick('time[datetime]','datetime') || pick('meta[name="sailthru.date"]','content'),
    ogtitle: pick('meta[property="og:title"]','content'),
    media: pick('meta[name="article:media_name"]','content') || pick('meta[property="og:site_name"]','content') || pick('meta[name="author"]','content'),
    title: document.title,
    text: (document.body.innerText||'').slice(0,3000)
  };
}
"""
BLOCK = re.compile(r"doubleclick|googlesyndication|googleadservices|googletagmanager|google-analytics|adservice|adnxs|criteo|taboola|outbrain|dable\.io|adsystem|moatads|scorecardresearch|facebook\.net|hotjar|adfit|widerplanet|mobon|realclick|cauly|adpnut|admixer|teads|smartadserver|rubiconproject|pubmatic|openx|casalemedia|indexww|33across|onetag|sharethrough|bidswitch|yieldlab|ad-shield|nasmedia|tpmn|adplex|adsrv|gum\.criteo|adop\.cc|shinhan|\.mp4|\.webm|\.m3u8|youtube|vimeo|tiktok|kakaocdn.*video|(^|[./])ads?\.|adimg\.|adserver|advertis|/ad/|/ads/|popup", re.I)
async def _route(route):
    req = route.request
    if req.resource_type in ("media",) or BLOCK.search(req.url):
        await route.abort()
    else:
        await route.continue_()
async def shoot(items, outdir, width=1024, height=768, concurrency=4):
    os.makedirs(outdir, exist_ok=True)
    results = {}
    async with async_playwright() as p:
        browser = await launch_async(p)
        ctx = await browser.new_context(viewport={"width":width,"height":height}, locale="ko-KR",
              user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36")
        await ctx.route("**/*", _route)
        sem = asyncio.Semaphore(concurrency)
        done = [0]
        async def one(it):
            async with sem:
                page = await ctx.new_page()
                res = {"id": it["id"], "url": it["url"], "ok": False}
                try:
                    await page.goto(it["url"], wait_until="domcontentloaded", timeout=40000)
                    try: await page.wait_for_load_state("networkidle", timeout=4000)
                    except Exception: pass
                    await page.wait_for_timeout(800)
                    try: await page.evaluate(HIDE_JS)
                    except Exception: pass
                    await page.evaluate("window.scrollTo(0,0)")
                    await page.wait_for_timeout(300)
                    fn = os.path.join(outdir, f"{it['id']}.jpg")
                    await page.screenshot(path=fn, full_page=False, type="jpeg", quality=70, timeout=20000, animations="disabled")
                    info = await page.evaluate(DATE_JS)
                    res.update({"ok": True, "file": fn, "pub": info.get("pub"), "media": info.get("media"), "ogtitle": info.get("ogtitle"), "ptitle": info.get("title"), "text": info.get("text"), "final_url": page.url})
                except Exception as e:
                    res["err"] = str(e)[:200]
                finally:
                    await page.close()
                results[it["id"]] = res
                done[0] += 1
                if done[0] % 20 == 0:
                    json.dump(results, open(os.path.join(outdir, "_results.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                print(f"{it['id']}: {'OK' if res['ok'] else 'FAIL '+res.get('err','')} {res.get('pub')}", flush=True)
        await asyncio.gather(*[one(it) for it in items])
        await browser.close()
    return results
if __name__ == "__main__":
    items = json.load(open(sys.argv[1], encoding="utf-8"))
    outdir = sys.argv[2]
    res = asyncio.run(shoot(items, outdir))
    json.dump(res, open(os.path.join(outdir, "_results.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
