"""캡처 결과 검증: 본문 키워드 관련성, 화면 표시 날짜 우선, 기간 밖 제외, 매체 보완, 주제(보도자료) 그룹 부여.
사용: python verify2.py candidates_all.json caps2/_results_all.json final_items.json [config.json]"""
import json, re, sys
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from press_map import classify, CAT_SCORE
import pipecfg
sys.stdout.reconfigure(encoding="utf-8")
cands = json.load(open(sys.argv[1], encoding="utf-8"))
res = json.load(open(sys.argv[2], encoding="utf-8"))
out_path = sys.argv[3]
cfg = pipecfg.load(sys.argv[4] if len(sys.argv) > 4 else None)
pipecfg.apply_score(cfg)
POS_TEXT = re.compile(cfg["filter"].get("pos_text") or cfg["filter"]["pos"])
NOT_PRESS = re.compile(cfg["filter"].get("not_press", "YouTube|유튜브|브런치|블로그|blog"))
TOPICS = {t["key"]: t for t in cfg.get("topics", [])}
LO, HI = pipecfg.period(cfg)
DATE_KW = r"(?:입력|승인|등록|게재|발행|작성일|기사입력|송고|보도\s*시점|배포|업데이트|작성)\s*[:：]?\s*(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})"


def visible_date(text):
    m = re.search(DATE_KW, text or "")
    if not m:
        return None
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except Exception:
        return None


def meta_date(pub):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})", pub or "")
    if not m:
        return None
    dt = datetime(*map(int, m.groups()))
    if pub.endswith("Z") or pub.endswith("+00:00"):
        dt += timedelta(hours=9)
    return dt


def rfc_date(pub):
    try:
        return parsedate_to_datetime(pub).astimezone().replace(tzinfo=None)
    except Exception:
        return None


def given_date(s):
    m = re.match(r"(\d{4})[.\-](\d{1,2})[.\-](\d{1,2})", s or "")
    return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


SUFFIX = r"\s*[-|:]\s*(뉴시스|뉴스1|연합뉴스|노컷뉴스|KBS 뉴스|KBS|Daum|다음|대한민국 정책브리핑|정책브리핑|농촌진흥청|[^\-|:]*?(?:신문|일보|뉴스|경제|매거진|저널|방송|TV|타임즈|투데이|포커스|미디어))\s*$"


def clean(t):
    t = re.sub(r"\s+", " ", t or "").strip()
    return re.sub(r"^\[[^\]]*(?:신문|뉴스|일보|경제|저널|매거진)[^\]]*\]\s*", "", t)


def best_topic(title, dt, pre=""):
    day = str(dt.date()); best = None
    for k, tp in TOPICS.items():
        w0, w1 = tp.get("window", ["", ""])
        if w0 and not (w0 <= day <= w1):
            continue
        if not (k == pre or re.search(tp["pattern"], title)):
            continue
        gap = abs((dt - datetime.fromisoformat(w0)).days - 3) if w0 else 999
        if best is None or gap < best[0]:
            best = (gap, k)
    return best[1] if best else ""


def key_title(t):
    return re.sub(r"[^\w가-힣]", "", t)[:40]


out, flags, seen = [], [], {}
for it in cands:
    r = res.get(it["id"], {})
    if not r.get("ok"):
        flags.append((it["id"], it.get("press_n") or it.get("press"), "CAPTURE FAIL", it["title"][:50])); continue
    text = r.get("text") or ""
    grp = it.get("group") if it.get("group") in TOPICS else ((it.get("group") or "")[:2] if (it.get("group") or "").strip() else (it.get("topic") or ""))
    pn = (it.get("press_n") or it.get("press") or "") + " " + (r.get("media") or "")
    if NOT_PRESS.search(pn):
        flags.append((it["id"], pn.strip(), "NOT PRESS", it["title"][:50])); continue
    pat = TOPICS.get(grp, {}).get("pattern") or POS_TEXT.pattern
    relevant = bool(re.search(pat, text)) if text else False
    if not relevant and grp not in TOPICS and POS_TEXT.search(it.get("title") or ""):
        relevant = True  # 본문 로딩 실패(유료·JS)라도 제목에 키워드가 있으면 인정
    if not relevant and not it.get("keep"):
        flags.append((it["id"], it.get("press_n") or it.get("press"), "NOT RELEVANT", it["title"][:50])); continue
    press, cat = it.get("press_n") or "", it.get("cat_auto") or ""
    if it.get("keep") and it.get("cat"):
        cat = it["cat"]; press = it.get("press") or press
    if not press or cat == "미확인" or press.startswith("("):  # (다음뉴스) 등 포털 재게재 → 실제 매체명
        media = (r.get("media") or "").split("|")[-1].strip()
        press, cat = classify(media, it["url"])
        if not press:
            press, cat = (r.get("media") or "?"), "인터넷신문"
    if cat in ("농촌진흥청대표홈페이지", "정책브리핑"):
        title = clean(it["title"])
    else:
        og = clean(re.sub(SUFFIX, "", (r.get("ogtitle") or "").strip()))
        title = og if 8 < len(og) < 130 else clean(it["title"])
    vd = visible_date(text); md = meta_date(r.get("pub")); gd = rfc_date(it.get("pub", "")) if it.get("pub") else None
    dd = given_date(it.get("date", ""))
    dt = vd or md or gd or dd
    if dt is None:
        flags.append((it["id"], press, "NO DATE", title[:50])); continue
    if dd and abs((dt - dd).days) > 5 and not vd:
        dt = dd
    if not (LO <= dt <= HI):
        flags.append((it["id"], press, f"OUT OF RANGE {dt.date()}", title[:50])); continue
    # 주제(보도자료) 그룹 부여: (제목 패턴 또는 그 보도자료 제목으로 찾은 기사) + 날짜 창.
    # 여럿이면 배포일이 가장 가까운 보도자료. 앞 단계(merge_all)의 묶음은 날짜를 안 봤으므로 여기서 다시 정한다.
    grp = best_topic(title, dt, pre=grp)
    tk = (key_title(title), press)
    if tk in seen:
        continue
    seen[tk] = True
    gname = TOPICS.get(grp, {}).get("name", "")
    out.append({"id": it["id"], "group": grp if grp in TOPICS else f"B_{dt.date()}_{press}",
                "gdate": (TOPICS.get(grp, {}).get("window", [str(dt.date())])[0] if grp in TOPICS else str(dt.date())),
                "date_final": str(dt.date()), "press": press, "cat": cat, "score": CAT_SCORE.get(cat, 0.2),
                "title_clean": title, "url": it["url"], "src": it.get("src", ""), "topic_name": gname})
out.sort(key=lambda x: (x["gdate"], x["group"], x["date_final"]))
for i, o in enumerate(out, 1):
    o["no"] = i
json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
from collections import Counter
print("items:", len(out), "총점:", round(sum(o["score"] for o in out), 1), "| flags:", len(flags))
print("by cat:", Counter(o["cat"] for o in out).most_common())
print("by month:", sorted(Counter(o["date_final"][:7] for o in out).items()))
for f in flags[:60]:
    print("  ", f)
# 웹앱용: 자동 제외 기사 목록(사유 포함) — 사용자가 화면에서 되살릴 수 있게
_cmap = {c["id"]: c for c in cands}
json.dump([{"id": f[0], "press": f[1] or "", "reason": f[2], "title": (_cmap.get(f[0], {}).get("title") or f[3]),
            "url": _cmap.get(f[0], {}).get("url", "")} for f in flags],
          open("verify_flags.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
