"""화면에서 받은 간단한 입력 → 파이프라인 config.json"""
import re
from datetime import date, timedelta

STOP = {"및", "등", "위한", "대한", "통해", "따른", "관련", "확인", "개최", "추진", "실시", "한다", "있는", "위해", "가능한", "농업의", "미래",
        "기술", "현장", "확대", "생산", "대응", "개발", "높인다", "기반", "밝힌다", "본격", "첫발", "증가", "개선", "전국", "정밀"}


COMMON = {"유기농", "유기농업", "친환경", "친환경농업", "농업", "유기", "기후", "농촌진흥청", "농진청", "농업인"}


def _rx_word(w):
    """'재생 유기농업' → 재생\\s*유기농업 (띄어쓰기 차이 허용)"""
    return r"\s*".join(re.escape(ch) for ch in w.replace(" ", ""))


def _words(title):
    toks = re.findall(r"[가-힣A-Za-z0-9]{2,}", title)
    seen, out = set(), []
    for t in toks:
        if t not in STOP and t not in seen:
            seen.add(t); out.append(t)
    # 흔한 분야어는 뒤로, 같은 무리 안에서는 긴 단어 → 제목 순서(실행마다 같게)
    return sorted(out, key=lambda t: (t in COMMON, -len(t)))


def build(form, defaults):
    """form: {title, start, end, keywords:[...], context:[...], neg, releases:[{name, date}]}"""
    kws = [k.strip() for k in form["keywords"] if k.strip()]
    if not kws:
        raise ValueError("키워드를 1개 이상 넣으세요")
    ctx = [c.strip() for c in (form.get("context") or defaults["context_words"]) if c.strip()]
    start, end = form["start"], form["end"]
    date.fromisoformat(start), date.fromisoformat(end)
    if start > end:
        raise ValueError("기간 시작이 끝보다 늦습니다")
    q_scroll, seen = [], set()
    for k in kws:
        base = f'"{k}"' if " " not in k else k
        for q in [base] + [f"{base} {c}" for c in ctx]:
            if q not in seen:
                seen.add(q); q_scroll.append(q)
    q_scroll = q_scroll[:40]
    q_gnews = kws + [f"{kws[0]} {c}" for c in ctx[:4]]
    pos = "|".join(_rx_word(k) for k in kws)
    topics = []
    for i, r in enumerate(form.get("releases") or [], 1):
        name = (r.get("name") or "").strip()
        if not name:
            continue
        d = (r.get("date") or start).strip()
        d0 = date.fromisoformat(d)
        w = _words(name)[:2]
        pattern = "".join(f"(?=.*{_rx_word(x)})" for x in w) if w else _rx_word(name)
        topics.append({"key": f"R{i}", "name": f"{d0.month}.{d0.day} {name}", "queries": [name],
                       "window": [str(d0 - timedelta(days=3)), str(d0 + timedelta(days=30))], "pattern": pattern})
    return {
        "title": form["title"].strip() or "보도자료 홍보 실적",
        "period": {"start": start, "end": end},
        "queries": {"naver_scroll": q_scroll, "gnews": q_gnews, "naver_web": kws, "daum": kws},
        "scroll": {"window_months": 3, "max_per_run": 700},
        "filter": {"pos": pos, "pos_desc_context": "|".join(_rx_word(c) for c in ctx) or "$^",
                   "neg": form.get("neg") if form.get("neg") is not None else defaults["neg"],
                   "not_press": defaults["not_press"]},
        "topics": topics,
        "score_table": dict(form.get("score_table") or defaults["score_table"]),
        "previous_items": "", "previous_results": "",
    }
