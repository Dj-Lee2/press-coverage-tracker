"""기사 저장소 — 모든 부서원이 함께 보는 하나의 목록.

store.json = {"version", "next_id", "items": {id: item}, "releases": [{date, title}], "batches": [batch]}
item = {id, date, press, cat, title, url, group(우리 과 보도자료 제목 또는 ""), rel, thumb, added_at, src,
        hidden, reg(None 또는 {by, name, at, batch}), edited_by, edited_at}
"""
import json
import os
import re
import threading
from datetime import datetime, timezone

LOCK = threading.RLock()

RESEARCH = re.compile(r"재생\s*유기농|재생\s*농업|토양\s*건강|토양\s*미생물|미생물\s*활성|생물\s*다양성|탄소\s*(저장|격리|흡수)|토양\s*탄소|"
                      r"유기농업\s*연구소|FiBL|녹비|풋거름|긴꼬리\s*투구새우|균근|토양\s*유기물|생태계\s*서비스|생명역동|국립농업과학원|"
                      r"재생유기농업과|유기농업\s*(연구|학회|기술위원회)|유기농\s*(연구|실증|토양)|생태\s*농업|자연농|토양\s*관리|"
                      r"유기농업\s*전문지도|경축순환|순환농업|농경지\s*생태계|흙의\s*날")
CONSUMER = re.compile(r"제품|출시|신상|우유|분유|화장품|커피|음료|주스|과자|스낵|쿠키|초콜릿|와인|맥주|케이크|빵|디저트|샐러드|도시락|밀키트|간식|"
                      r"건강기능식품|영양제|비타민|생리대|기저귀|세제|샴푸|펫|사료|반려|브랜드|매장|입점|론칭|할인|기부|기탁|후원|나눔|시식|레시피|"
                      r"맛집|카페|레스토랑|호텔|리조트|와이너리|어워드|㈜|\(주\)|주식회사|CEO|퓨레|오일|올가|홀푸드")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def classify_rel(it):
    if it.get("group"):
        return "own"
    t = it.get("title", "")
    if RESEARCH.search(t):
        return "research"
    if CONSUMER.search(t):
        return "consumer"
    return "general"


def norm_url(u):
    u = re.sub(r"^https?://(www\.|m\.)?", "", (u or "").strip())
    u = re.sub(r"[?&](utm_[^&]+|ref=[^&]+|sc=[^&]+|OutUrl=[^&]+|pWise[^&]*|fbclid=[^&]+)", "", u)
    return u.rstrip("?&/").lower()


def title_key(t, press):
    return re.sub(r"[^\w가-힣]", "", t or "")[:40] + "|" + (press or "")


class Store:
    def __init__(self, state_dir):
        self.dir = state_dir
        self.path = os.path.join(state_dir, "store.json")
        self.thumbs = os.path.join(state_dir, "thumbs")
        os.makedirs(self.thumbs, exist_ok=True)
        self.d = self._load()

    def _load(self):
        try:
            d = json.load(open(self.path, encoding="utf-8"))
        except FileNotFoundError:
            d = {}
        d.setdefault("version", 0); d.setdefault("next_id", 1); d.setdefault("items", {})
        d.setdefault("releases", []); d.setdefault("batches", [])
        return d

    def save(self):
        self.d["version"] += 1
        tmp = f"{self.path}.tmp{os.getpid()}.{threading.get_ident()}"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, self.path)

    def new_id(self):
        i = self.d["next_id"]; self.d["next_id"] += 1
        return f"A{i:05d}"

    def index(self):
        urls, keys = {}, {}
        for it in self.d["items"].values():
            urls[norm_url(it["url"])] = it["id"]
            keys[title_key(it["title"], it["press"])] = it["id"]
        return urls, keys

    def add(self, it, thumb_src=None):
        """중복이면 None, 새 기사면 id. LOCK 안에서 부를 것."""
        urls, keys = self.index()
        if norm_url(it["url"]) in urls or title_key(it["title"], it["press"]) in keys:
            return None
        nid = self.new_id()
        it = dict(it, id=nid, added_at=it.get("added_at") or now(), hidden=False, reg=None)
        it["rel"] = classify_rel(it)
        if thumb_src and os.path.exists(thumb_src):
            dst = os.path.join(self.thumbs, f"{nid}.jpg")
            with open(thumb_src, "rb") as a, open(dst, "wb") as b:
                b.write(a.read())
            it["thumb"] = True
        else:
            it["thumb"] = False
        self.d["items"][nid] = it
        return nid
