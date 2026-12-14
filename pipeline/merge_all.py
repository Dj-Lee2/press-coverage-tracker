"""수집 풀 병합·중복 제거·키워드 필터·매체 분류. 출력: candidates_all.json / dropped_noise.json"""
import json, re, sys, os, glob
from collections import Counter
from press_map import classify
import pipecfg
sys.stdout.reconfigure(encoding="utf-8")
cfg = pipecfg.load(sys.argv[1] if len(sys.argv) > 1 else None)
pipecfg.apply_score(cfg)
POS = re.compile(cfg["filter"]["pos"])
DESC_CTX = re.compile(cfg["filter"].get("pos_desc_context", "$^"))
NEG = re.compile(cfg["filter"]["neg"]) if cfg["filter"].get("neg") else None


def norm_url(u):
    u = re.sub(r"^https?://(www\.|m\.)?", "", (u or "").strip())
    u = re.sub(r"[?&](utm_[^&]+|ref=[^&]+|sc=[^&]+|OutUrl=[^&]+|pWise[^&]*|fbclid=[^&]+)", "", u)
    return u.rstrip("?&/").lower()


def key_title(t):
    return re.sub(r"[^\w가-힣]", "", re.sub(r"\s+", " ", t or ""))[:40]


pool = {}


def add(rec):
    url = rec.get("url") or ""
    if not url:
        return
    k = norm_url(url)
    if k in pool:
        old = pool[k]
        for f in ("press", "date", "pub", "desc", "topic"):
            if not old.get(f) and rec.get(f):
                old[f] = rec[f]
        return
    pool[k] = rec


# 이전 확정본(재수집 시 캡처 재사용·그룹 유지)
prev = cfg.get("previous_items") or ""
if prev and os.path.exists(prev):
    for it in json.load(open(prev, encoding="utf-8")):
        add({"title": it.get("title_clean") or it.get("title"), "url": it["url"], "press": it.get("press", ""),
             "date": it.get("date_final", ""), "src": "prev", "group": it.get("group", ""), "cat": it.get("cat", ""), "keep": True})
for pf in sorted(glob.glob("pool_scroll*.json")):
    for lst in json.load(open(pf, encoding="utf-8")).values():
        for it in lst:
            add({"title": it["title"], "url": it["url"], "press": it.get("press", ""), "date": it.get("date", ""),
                 "desc": it.get("desc", ""), "src": "nscroll"})
if os.path.exists("pool_gnews.json"):
    for it in json.load(open("pool_gnews.json", encoding="utf-8")):
        if it.get("url"):
            add({"title": it["title"], "url": it["url"], "press": it.get("press", ""), "date": "", "pub": it.get("pub", ""), "src": "gnews"})
if os.path.exists("pool_web.json"):
    for it in json.load(open("pool_web.json", encoding="utf-8")):
        add({"title": it["title"], "url": it["url"], "press": it.get("press", ""), "date": it.get("date", ""), "src": it["src"]})
if os.path.exists("pool_topics.json"):
    for it in json.load(open("pool_topics.json", encoding="utf-8")):
        add({"title": it["title"], "url": it["url"], "press": it.get("press", ""), "date": "", "src": "topic", "topic": it.get("topic", "")})
print("pool total:", len(pool))
bytitle = {}
for k, it in pool.items():
    kt = key_title(it["title"])
    if not kt:
        continue
    agg = bool(re.search(r"v\.daum\.net|n\.news\.naver\.com|news\.google", it["url"]))
    it["_agg"] = agg
    it["press_n"], it["cat_auto"] = classify(it.get("press", ""), it["url"])
    tk = (kt, it["press_n"] or "?")
    if tk in bytitle:
        old = bytitle[tk]
        if (old["_agg"] and not agg) or (not old.get("press_n") and it.get("press_n")):
            if old.get("keep"):
                it["keep"] = True; it["group"] = old.get("group"); it["cat"] = old.get("cat")
            bytitle[tk] = it
        continue
    bytitle[tk] = it
items = list(bytitle.values())
print("after title dedupe:", len(items))
TOPIC_RX = [(tp["key"], re.compile(tp["pattern"])) for tp in cfg.get("topics", [])]
cands, dropped_neg, dropped_pos = [], [], []
for it in items:
    t = it["title"]
    if it.get("keep"):
        cands.append(it); continue
    d = it.get("desc") or ""
    tp = next((k for k, rx in TOPIC_RX if rx.search(t)), None)
    if tp:  # 우리 과 보도자료 후속 기사는 키워드가 없어도 살린다
        it["group"] = tp; it["keep"] = True
        cands.append(it); continue
    if not (POS.search(t) or (POS.search(d) and DESC_CTX.search(t))):
        dropped_pos.append(it); continue
    if NEG and NEG.search(t):
        dropped_neg.append(it); continue
    cands.append(it)
print("candidates:", len(cands), "| dropped(no keyword):", len(dropped_pos), "| dropped(noise):", len(dropped_neg))
print("by category:", Counter(c["cat_auto"] for c in cands).most_common())
json.dump(cands, open("candidates_all.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(dropped_neg, open("dropped_noise.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
unknown = [c for c in cands if c["cat_auto"] == "미확인" or not c["press_n"]]
print("press unknown:", len(unknown), "(캡처 단계에서 og:site_name으로 보완됨)")
