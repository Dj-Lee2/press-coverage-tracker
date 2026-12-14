#!/usr/bin/env python3
"""홍보실적 수집 — 부서 공용 웹 서버 (Caddy 뒤 127.0.0.1에서만 동작).

- 서버가 매일 기사를 모아 하나의 공용 목록(store.json)에 더한다(collector.py).
- 부서원은 기사를 골라 hwpx를 받는다 = 그 기사들을 '홍보 등록'한 것으로 표시(누가·언제·묶음).
  이미 다른 사람이 등록한 기사는 다시 받지 않는다(중복 등록 방지).
- 등록 내역에서 같은 파일을 다시 받거나, 등록자 이름을 확인해 등록을 삭제할 수 있다(삭제한 묶음은 기록·파일 모두 지움).
"""
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

HOST = os.environ.get("HB_HOST", "127.0.0.1")
PORT = int(os.environ.get("HB_PORT", "8050"))
STATE_DIR = os.environ.get("HB_STATE_DIR", "data")
APP_DIR = os.environ.get("HB_APP_DIR", os.path.dirname(os.path.abspath(__file__)))
PIPE_DIR = os.environ.get("HB_PIPE_DIR", os.path.join(os.path.dirname(APP_DIR), "pipeline"))
PIPE_PY = os.environ.get("HB_PIPE_PY", sys.executable)
PUBLIC_URL = os.environ.get("HB_PUBLIC_URL", "https://hongbo.orfa.shop").rstrip("/")
DEV_USER = os.environ.get("HB_DEV_USER", "")
NO_COLLECT = os.environ.get("HB_NO_COLLECT") == "1"
SECURE_COOKIE = PUBLIC_URL.startswith("https://")
SETTINGS = os.path.join(STATE_DIR, "settings.json")
AUDIT = os.path.join(STATE_DIR, "audit.log")
BATCH_DIR = os.path.join(STATE_DIR, "batches")
ADD_DIR = os.path.join(STATE_DIR, "manual")
MAX_BODY = 1024 * 1024
KST = timezone(timedelta(hours=9))
ID_RE = re.compile(r"^A\d{5,6}$")

sys.path.insert(0, APP_DIR)
import collector  # noqa: E402
import hwpx_writer  # noqa: E402
import store as S  # noqa: E402
if not DEV_USER:
    import login  # noqa: E402
SECRET = b""
DEFAULTS = json.load(open(os.path.join(APP_DIR, "defaults.json"), encoding="utf-8"))
ST = None
COL = None


def rjson(path, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def audit(uid, action, detail=""):
    with open(AUDIT, "a", encoding="utf-8") as f:
        f.write(f"{S.now()}\t{uid}\t{action}\t{detail}\n")


def settings():
    s = rjson(SETTINGS, {}) or {}
    return {"score_table": s.get("score_table") or DEFAULTS["score_table"],
            "context_words": s.get("context_words") or DEFAULTS["context_words"],
            "neg": s.get("neg") if s.get("neg") is not None else DEFAULTS["neg"]}


def labels(table):
    return {k: DEFAULTS["cat_labels"].get(k, k) for k in table}


def name_of(uid):
    return uid if DEV_USER else login.display_name(uid)


def public_item(it):
    return {k: it.get(k) for k in ("id", "date", "press", "cat", "title", "url", "group", "rel", "thumb", "added_at",
                                    "hidden", "reg", "edited_by", "edited_at")}


# ---------------- 등록(=hwpx 받기) ----------------
TASKS = ("고유과제", "공동과제", "비연계")


def register(ids, uid, who="", task="", task_name=""):
    table = settings()["score_table"]
    lab = labels(table)
    with S.LOCK:
        items = ST.d["items"]
        pick, taken = [], []
        for i in ids:
            it = items.get(i)
            if not it:
                continue
            if it.get("reg"):
                taken.append({"id": i, "title": it["title"], "name": it["reg"]["name"], "at": it["reg"]["at"]})
            elif not it.get("date"):
                raise ValueError(f"날짜가 없는 기사가 있습니다: {it['title'][:30]}")
            else:
                pick.append(it)
        if not pick:
            return {"ok": False, "taken": taken, "error": "고른 기사가 모두 이미 등록되어 있습니다"}
        pick.sort(key=lambda x: (x["date"], x["press"], x["title"]))
        # 묶음 번호: 시각 + 계속 늘어나는 순번(삭제로 묶음 수가 줄어도 번호가 겹치지 않게)
        ST.d["batch_seq"] = int(ST.d.get("batch_seq") or len(ST.d["batches"])) + 1
        bid = "B" + datetime.now(KST).strftime("%Y%m%d%H%M%S") + f"{ST.d['batch_seq'] % 1000:03d}"
        stamp = datetime.now(KST).strftime("%Y%m%d-%H%M")
        who = who or name_of(uid)
        safe = re.sub(r"[^\w가-힣 ]", "", who).strip() or uid
        fname = f"홍보실적_{safe}_{stamp}_{len(pick)}건.hwpx"
        os.makedirs(BATCH_DIR, exist_ok=True)
        path = os.path.join(BATCH_DIR, f"{bid}.hwpx")
        rows = [{"no": n, "date": it["date"], "title": it["title"], "cat_label": lab.get(it["cat"], it["cat"]),
                 "press": it.get("press") or "",
                 "score": table.get(it["cat"], 0), "img": os.path.join(ST.thumbs, f"{it['id']}.jpg") if it.get("thumb") else None}
                for n, it in enumerate(pick, 1)]
        y = pick[0]["date"][:4]
        hwpx_writer.build(rows, path, f"{y}년 보도자료 홍보 실적", cat_order=[lab[k] for k in table])
        at = S.now()
        score = round(sum(r["score"] for r in rows), 1)
        for it in pick:
            it["reg"] = {"by": uid, "name": who, "task": task, "task_name": task_name, "at": at, "batch": bid,
                         "cat": it["cat"], "score": table.get(it["cat"], 0)}
        ST.d["batches"].append({"id": bid, "by": uid, "name": who, "task": task, "task_name": task_name, "at": at, "count": len(pick), "score": score,
                                "file": fname, "ids": [it["id"] for it in pick]})
        ST.save()
    audit(uid, "register", f"{bid} {len(pick)}건 {score}점")
    return {"ok": True, "batch": bid, "file": fname, "count": len(pick), "score": score, "taken": taken}


def _unlink_batch_file(bid):
    """이 사이트에서 만든 묶음 파일만 지운다(이전 자료 P·PDF 파일은 건드리지 않음)."""
    if re.match(r"^B\d{17}$", bid or ""):
        for ext in (".hwpx",):
            try:
                os.remove(os.path.join(BATCH_DIR, bid + ext))
            except FileNotFoundError:
                pass


def delete_batch(bid, uid, who=""):
    """등록 삭제: 기사들을 미등록으로 되돌리고 묶음 기록·파일을 모두 지운다(취소 흔적을 남기지 않음)."""
    with S.LOCK:
        b = next((x for x in ST.d["batches"] if x["id"] == bid), None)
        if not b:
            raise LookupError("등록 내역이 없습니다")
        if b.get("by") != uid:
            raise PermissionError("등록한 계정만 삭제할 수 있습니다")
        if not who:
            raise ValueError("확인을 위해 등록자 이름을 넣으세요")
        if b.get("name") and b["name"] != who:
            raise PermissionError("등록자 이름이 맞지 않습니다")
        n = 0
        for it in ST.d["items"].values():
            r = it.get("reg") or {}
            if r.get("batch") == bid:
                others = r.get("others") or []
                it["reg"] = dict(others[0], others=others[1:]) if others else None
                n += 1
            elif any(o.get("batch") == bid for o in r.get("others") or []):
                r["others"] = [o for o in r["others"] if o.get("batch") != bid]
                n += 1
        ST.d["batches"] = [x for x in ST.d["batches"] if x["id"] != bid]
        ST.save()
    _unlink_batch_file(bid)
    audit(uid, "delete", f"{bid} {n}건")
    return {"ok": True, "id": bid, "count": n}


def purge_cancelled():
    """예전 방식으로 '취소됨' 표시만 남아 있던 묶음을 지운다(서버 시작 때 한 번)."""
    with S.LOCK:
        gone = [b["id"] for b in ST.d["batches"] if b.get("cancelled")]
        if not gone:
            return 0
        ST.d["batches"] = [b for b in ST.d["batches"] if not b.get("cancelled")]
        ST.save()
    for bid in gone:
        _unlink_batch_file(bid)
    return len(gone)


EDITABLE = {"date", "press", "cat", "title", "hidden", "group"}


def edit(changes, uid):
    table = settings()["score_table"]
    n = 0
    with S.LOCK:
        for ch in changes:
            it = ST.d["items"].get(ch.get("id"))
            if not it:
                continue
            for k, v in ch.items():
                if k not in EDITABLE:
                    continue
                if k == "hidden":
                    v = bool(v)
                else:
                    v = str(v).strip()[:300]
                if k == "cat" and v not in table:
                    continue
                if k == "date" and v and not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
                    continue
                it[k] = v
            if "title" in ch or "group" in ch:
                it["rel"] = S.classify_rel(it)
            it["edited_by"], it["edited_at"] = name_of(uid), S.now()
            n += 1
        ST.save()
    return n


def _friendly(err):
    """캡처 오류(브라우저 영어 메시지)를 부서원이 알아듣는 말로."""
    e = str(err or "")
    if "ERR_NAME_NOT_RESOLVED" in e or "ERR_ADDRESS_UNREACHABLE" in e:
        return "그 주소의 사이트를 찾지 못했습니다 — 주소를 확인하세요"
    if any(k in e for k in ("ERR_CONNECTION", "ERR_TIMED_OUT", "Timeout", "timed out")):
        return "사이트가 응답하지 않습니다 — 잠시 뒤 다시 해 보세요"
    if "ERR_" in e or "net::" in e:
        return "기사 화면을 열지 못했습니다 — 주소를 확인하세요"
    return None


def add_url(url, uid):
    with S.LOCK:
        urls, _ = ST.index()
        if S.norm_url(url) in urls:
            return {"ok": False, "error": "이미 목록에 있는 기사입니다", "id": urls[S.norm_url(url)]}
    os.makedirs(ADD_DIR, exist_ok=True)
    tmpid = "M" + datetime.now().strftime("%H%M%S")
    cfg = os.path.join(ADD_DIR, "config.json")
    if not os.path.exists(cfg):
        json.dump({"filter": {"pos": ".", "neg": "", "not_press": "$^"}, "period": {"start": "2000-01-01", "end": "2100-01-01"},
                   "score_table": settings()["score_table"]}, open(cfg, "w", encoding="utf-8"))
    try:
        out = subprocess.run([PIPE_PY, os.path.join(PIPE_DIR, "add_one.py"), ADD_DIR, url, tmpid], capture_output=True, text=True,
                             encoding="utf-8", timeout=120,
                             env=dict(os.environ, PYTHONPATH=PIPE_DIR, PYTHONIOENCODING="utf-8", PIPE_CONFIG=cfg))
        lines = out.stdout.strip().splitlines()
        if not lines:
            print("add_one 출력 없음", out.returncode, (out.stderr or "")[-300:], flush=True)
            return {"ok": False, "error": "기사 화면을 열지 못했습니다 — 주소를 확인하고 다시 해 보세요"}
        res = json.loads(lines[-1])
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "2분 안에 기사 화면이 열리지 않았습니다 — 잠시 뒤 다시 해 보세요"}
    except Exception as e:
        print("add_one 오류", repr(e)[:300], flush=True)
        return {"ok": False, "error": "기사 화면을 열지 못했습니다 — 주소를 확인하고 다시 해 보세요"}
    if not res.get("ok"):
        res["error"] = _friendly(res.get("error")) or f"캡처 실패: {str(res.get('error') or '')[:120]}"
        return res
    it = res["item"]
    rec = {"date": it["date"], "press": it["press"], "cat": it["cat"] if it["cat"] in settings()["score_table"] else "인터넷신문",
           "title": it["title"], "url": url, "group": "", "src": f"직접 추가({name_of(uid)})"}
    with S.LOCK:
        nid = ST.add(rec, os.path.join(ADD_DIR, "caps2_small", f"{tmpid}.jpg"))
        if not nid:
            return {"ok": False, "error": "이미 목록에 있는 기사입니다"}
        ST.d["items"][nid]["edited_by"] = name_of(uid)
        ST.save()
        return {"ok": True, "item": public_item(ST.d["items"][nid])}


# ---------------- 작은 썸네일(목록용) ----------------
SMALL_W, SMALL_H = 256, 192  # 목록 칸 128×96의 2배(고해상도 화면)
_small_lock = threading.Lock()


def small_thumb(aid):
    """목록 칸에 맞춘 작은 썸네일을 처음 요청 때 만들어 두고 쓴다(원본이 새로 바뀌면 다시 만든다)."""
    src = os.path.join(ST.thumbs, f"{aid}.jpg")
    if not os.path.isfile(src):
        return None
    d = os.path.join(STATE_DIR, "thumbs_s")
    dst = os.path.join(d, f"{aid}.jpg")
    if os.path.isfile(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
        return dst
    with _small_lock:
        if os.path.isfile(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
            return dst
        try:
            from PIL import Image
            os.makedirs(d, exist_ok=True)
            im = Image.open(src).convert("RGB")
            # 목록은 위쪽(제목·첫 문단)을 보여 주므로 4:3 비율로 위에서부터 자른 뒤 줄인다
            w, h = im.size
            ch = min(h, round(w * 3 / 4))
            im = im.crop((0, 0, w, ch)).resize((SMALL_W, SMALL_H), Image.LANCZOS)
            tmp = dst + ".tmp"
            im.save(tmp, "JPEG", quality=75, optimize=True, progressive=True)
            os.replace(tmp, dst)
        except Exception as e:  # 만들지 못하면 원본을 그대로 준다
            print("small_thumb", aid, repr(e)[:120], flush=True)
            return src
    return dst


# ---------------- HTTP ----------------
class H(BaseHTTPRequestHandler):
    server_version = "hongbo"
    sys_version = ""

    def log_message(self, fmt, *args):
        pass

    def ip(self):
        return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()

    def user(self):
        return DEV_USER or login.read_cookie(self.headers.get("Cookie"), SECRET)

    def send(self, code, body=b"", ctype="application/json; charset=utf-8", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def err(self, code, msg):
        self.send(code, {"error": msg})

    def jbody(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("요청이 너무 큽니다")
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def file(self, path, ctype=None, download_name=None, cache="no-store"):
        if not os.path.isfile(path):
            return self.err(404, "없음")
        data = open(path, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", ctype or mimetypes.guess_type(path)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        if download_name:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(download_name)}")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        if p.startswith("/vendor/"):
            rel = os.path.normpath(unquote(p[len("/vendor/"):]))
            if rel.startswith("..") or os.path.isabs(rel):
                return self.err(404, "없음")
            return self.file(os.path.join(APP_DIR, "vendor", rel), cache="public, max-age=604800")
        if p == "/login":
            if DEV_USER or self.user():
                return self.send(302, b"", headers={"Location": "/"})
            q = parse_qs(u.query)
            return self.send(200, login.page(nxt=login.safe_next((q.get("next") or ["/"])[0])), "text/html; charset=utf-8")
        if p == "/logout":
            return self.send(302, b"", headers={"Location": "/login", "Set-Cookie": "x=; Max-Age=0" if DEV_USER else login.clear_cookie(SECURE_COOKIE)})
        uid = self.user()
        if not uid:
            if p.startswith("/api/"):
                return self.err(401, "로그인이 필요합니다")
            return self.send(302, b"", headers={"Location": "/login?next=" + quote(p)})
        if p in ("/", "/index.html"):
            return self.file(os.path.join(APP_DIR, "index.html"), "text/html; charset=utf-8")
        if p == "/api/state":
            s = settings()
            with S.LOCK:
                items = [public_item(it) for it in ST.d["items"].values()]
                batches = [{k: b.get(k) for k in ("id", "by", "name", "task", "task_name", "at", "count", "score", "file", "note", "past")}
                           for b in ST.d["batches"]]
                releases = list(ST.d["releases"])
                ver = ST.d["version"]
            return self.send(200, {"me": {"id": uid, "name": name_of(uid)}, "version": ver, "items": items, "batches": batches,
                                   "releases": releases, "score_table": s["score_table"], "labels": labels(s["score_table"]),
                                   "groups": {k: DEFAULTS["cat_groups"].get(k, "그 외") for k in s["score_table"]},
                                   "collect": COL.live() if COL else {}, "context_words": s["context_words"], "neg": s["neg"],
                                   "score_meta": {k: (rjson(SETTINGS, {}) or {}).get(k) for k in ("updated_by", "updated_at")}})
        if p == "/api/version":
            return self.send(200, {"version": ST.d["version"], "collect": COL.live() if COL else {}})
        m = re.match(r"^/api/img/s/(A\d{5,6})\.jpg$", p)
        if m:
            small = small_thumb(m.group(1))
            if not small:
                return self.err(404, "없음")
            return self.file(small, "image/jpeg", cache="private, max-age=604800")
        m = re.match(r"^/api/img/(A\d{5,6})\.jpg$", p)
        if m:
            return self.file(os.path.join(ST.thumbs, f"{m.group(1)}.jpg"), "image/jpeg", cache="private, max-age=604800")
        m = re.match(r"^/api/batches/(B\d{17}|P\d{2}|PDF)/file$", p)
        if m:
            b = next((x for x in ST.d["batches"] if x["id"] == m.group(1)), None)
            if not b or not b.get("file"):
                return self.err(404, "파일이 없습니다")
            ext = os.path.splitext(b["file"])[1].lower() or ".hwpx"
            return self.file(os.path.join(BATCH_DIR, f"{b['id']}{ext}"), "application/octet-stream", download_name=b["file"])
        return self.err(404, "없음")

    do_HEAD = do_GET

    def do_POST(self):
        p = urlparse(self.path).path
        if p == "/login" and not DEV_USER:
            n = int(self.headers.get("Content-Length") or 0)
            form = parse_qs(self.rfile.read(min(n, 4096)).decode("utf-8", "replace"))
            ip = self.ip()
            uid = (form.get("id") or [""])[0].strip()
            pw = (form.get("pw") or [""])[0]
            nxt = login.safe_next((form.get("next") or ["/"])[0])
            if login.too_many(ip):
                return self.send(429, login.page("잠시 후 다시 시도하세요(로그인 실패가 많습니다).", nxt, uid), "text/html; charset=utf-8")
            if not login.check_password(uid, pw):
                login.note_fail(ip)
                return self.send(401, login.page("아이디 또는 비밀번호가 맞지 않습니다.", nxt, uid), "text/html; charset=utf-8")
            login.note_ok(ip)
            audit(uid, "login", ip)
            return self.send(302, b"", headers={"Location": nxt, "Set-Cookie": login.make_cookie(uid, SECRET, SECURE_COOKIE)})
        uid = self.user()
        if not uid:
            return self.err(401, "로그인이 필요합니다")
        if self.headers.get("X-HB") != "1":
            return self.err(403, "잘못된 요청")
        try:
            b = self.jbody()
            if p == "/api/register":
                ids = [i for i in (b.get("ids") or []) if isinstance(i, str) and ID_RE.match(i)][:1000]
                if not ids:
                    raise ValueError("기사를 고르세요")
                who = re.sub(r"\s+", " ", str(b.get("name", ""))).strip()[:20]
                if not who:
                    raise ValueError("등록자 이름을 넣으세요")
                task = str(b.get("task", ""))
                if task not in TASKS:
                    raise ValueError("과제 구분(고유과제·공동과제·비연계)을 고르세요")
                task_name = re.sub(r"\s+", " ", str(b.get("task_name", ""))).strip()[:60]
                return self.send(200, register(ids, uid, who, task, task_name))
            if p == "/api/collect":
                if COL.status().get("state") == "running":
                    return self.err(409, "이미 수집 중입니다")
                open(COL.trigger, "w").close()
                audit(uid, "collect-now", "")
                return self.send(200, COL.live())
            m = re.match(r"^/api/batches/(B\d{17})/(?:delete|cancel)$", p)
            if m:
                who = re.sub(r"\s+", " ", str(b.get("name", ""))).strip()[:20]
                return self.send(200, delete_batch(m.group(1), uid, who))
            if p == "/api/items":
                ch = b.get("changes") or []
                if not isinstance(ch, list) or len(ch) > 2000:
                    raise ValueError("변경 목록이 올바르지 않습니다")
                n = edit(ch, uid)
                return self.send(200, {"changed": n, "version": ST.d["version"]})
            if p == "/api/add":
                url = str(b.get("url", "")).strip()
                if not re.match(r"^https?://\S{4,2000}$", url):
                    raise ValueError("기사 주소(http로 시작)를 넣으세요")
                r = add_url(url, uid)
                audit(uid, "add", f"{url[:200]} {r.get('ok')}")
                return self.send(200 if r.get("ok") else 422, r)
            if p == "/api/settings":
                s = rjson(SETTINGS, {}) or {}
                if "score_table" in b:
                    if not isinstance(b["score_table"], dict):
                        raise ValueError("점수표가 올바르지 않습니다")
                    who = re.sub(r"\s+", " ", str(b.get("name", ""))).strip()[:20]
                    if not who:
                        raise ValueError("바꾸는 사람 이름을 넣으세요")
                    t = {}
                    for k, v in b["score_table"].items():
                        k = re.sub(r"\s+", " ", str(k)).strip()[:40]
                        if not k:
                            continue
                        try:
                            v = float(v)
                        except (TypeError, ValueError):
                            raise ValueError(f"'{k}' 가중치가 숫자가 아닙니다")
                        if not 0 <= v <= 100:
                            raise ValueError(f"'{k}' 가중치는 0~100 사이여야 합니다")
                        t[k] = v
                    if not t:
                        raise ValueError("점수표가 비었습니다")
                    old = settings()["score_table"]
                    with S.LOCK:
                        used = {}
                        for it in ST.d["items"].values():
                            used[it.get("cat")] = used.get(it.get("cat"), 0) + 1
                    gone = [f"{k}({used[k]}건)" for k in old if k not in t and used.get(k)]
                    if gone:
                        raise ValueError("기사가 쓰는 구분은 지울 수 없습니다: " + ", ".join(gone[:5]))
                    s["score_table"] = t
                    s["updated_by"], s["updated_at"] = who, S.now()
                tmp = SETTINGS + ".tmp"
                json.dump(s, open(tmp, "w", encoding="utf-8"), ensure_ascii=False); os.replace(tmp, SETTINGS)
                audit(uid, "settings", json.dumps(b, ensure_ascii=False)[:300])
                return self.send(200, settings())
            return self.err(404, "없음")
        except ValueError as e:
            return self.err(400, str(e))
        except PermissionError as e:
            return self.err(403, str(e))
        except LookupError as e:
            return self.err(404, str(e))
        except Exception as e:
            audit(uid, "error", f"{p} {e!r}"[:300])
            return self.err(500, "서버 오류가 났습니다")


def main():
    global SECRET, ST, COL
    os.makedirs(STATE_DIR, exist_ok=True)
    ST = S.Store(STATE_DIR)
    if not DEV_USER:
        SECRET = login.load_secret(STATE_DIR)
    COL = collector.Collector(STATE_DIR, ST, PIPE_DIR, PIPE_PY, DEFAULTS, settings)
    print("regrouped", COL.regroup(), "purged", purge_cancelled(), flush=True)
    st = COL.status()
    if st.get("state") == "running":
        COL.set_status(state="error", error="서버가 다시 시작되어 중단됨", finished_at=S.now())
    if not NO_COLLECT:
        threading.Thread(target=COL.loop, daemon=True).start()
    srv = ThreadingHTTPServer((HOST, PORT), H)
    srv.daemon_threads = True
    print(f"hongbo listening on {HOST}:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
