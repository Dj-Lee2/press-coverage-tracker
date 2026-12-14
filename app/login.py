"""부서원 로그인(쿠키 세션).

- 계정 파일 HB_LOGIN_USERS(기본 private/users): "<ID> <bcrypt 해시>" 한 줄씩.
- 표시 이름 HB_NAMES(기본 private/names.json): {"id": "이름"}
- 세션 쿠키: "<ID(base64)>.<만료시각>.<HMAC-SHA256>", 비밀 키는 상태 폴더 session.key(0600).
  계정 파일에서 지운 ID는 쿠키가 있어도 바로 막힌다.
- 로그인 실패는 IP마다 10분에 10번까지.
"""
import base64
import hashlib
import hmac
import html
import json
import os
import secrets
import threading
import time

import bcrypt

USERS_FILE = os.environ.get("HB_LOGIN_USERS", os.path.join("private", "users"))
NAMES_FILE = os.environ.get("HB_NAMES", os.path.join("private", "names.json"))
COOKIE = "hb_session"
MAX_AGE = 30 * 24 * 3600
FAIL_WINDOW, FAIL_MAX = 600, 10
_DUMMY = bcrypt.hashpw(b"x", bcrypt.gensalt(12))
_fails, _flock = {}, threading.Lock()
try:  # 제목 '홍보실적 수집' 전용 작은 글꼴(tools/make_brand_font.py) — 새로고침 때 제목 폭이 바뀌지 않게
    BRAND_CSS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "pretendard", "brand-inline.css"), encoding="utf-8").read()
except OSError:
    BRAND_CSS = ""


def load_secret(state_dir):
    path = os.path.join(state_dir, "session.key")
    if not os.path.exists(path):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(secrets.token_bytes(32))
    return open(path, "rb").read()


def _users():
    out = {}
    try:
        for line in open(USERS_FILE, encoding="utf-8"):
            parts = line.split()
            if len(parts) == 2 and parts[1].startswith("$2"):
                out[parts[0]] = parts[1]
    except FileNotFoundError:
        pass
    return out


def display_name(uid):
    try:
        return json.load(open(NAMES_FILE, encoding="utf-8")).get(uid) or uid
    except Exception:
        return uid


def check_password(uid, pw):
    h = _users().get(uid)
    if not h:
        bcrypt.checkpw(b"y", _DUMMY)
        return False
    try:
        return bcrypt.checkpw(pw.encode("utf-8"), h.encode())
    except ValueError:
        return False


def _sig(secret, payload):
    return hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()


def make_cookie(uid, secret, secure=True):
    exp = int(time.time()) + MAX_AGE
    payload = f"{base64.urlsafe_b64encode(uid.encode()).decode().rstrip('=')}.{exp}"
    val = f"{payload}.{_sig(secret, payload)}"
    return f"{COOKIE}={val}; Path=/; Max-Age={MAX_AGE}; HttpOnly; SameSite=Lax" + ("; Secure" if secure else "")


def clear_cookie(secure=True):
    return f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax" + ("; Secure" if secure else "")


def read_cookie(header, secret):
    for part in (header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k != COOKIE or v.count(".") != 2:
            continue
        b, exp, sig = v.split(".")
        if not hmac.compare_digest(sig, _sig(secret, f"{b}.{exp}")):
            return None
        if not exp.isdigit() or int(exp) < time.time():
            return None
        try:
            uid = base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode()
        except Exception:
            return None
        return uid if uid in _users() else None
    return None


def too_many(ip):
    now = time.time()
    with _flock:
        lst = [t for t in _fails.get(ip, []) if now - t < FAIL_WINDOW]
        _fails[ip] = lst
        return len(lst) >= FAIL_MAX


def note_fail(ip):
    with _flock:
        _fails.setdefault(ip, []).append(time.time())


def note_ok(ip):
    with _flock:
        _fails.pop(ip, None)


def safe_next(n):
    n = n or "/"
    return n if n.startswith("/") and not n.startswith("//") and "\\" not in n and not n.startswith("/login") else "/"


def page(error="", nxt="/", uid=""):
    e = f'<p class="err" role="alert">{html.escape(error)}</p>' if error else ""
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>로그인 · 홍보실적 수집</title>
<link rel="stylesheet" href="/vendor/pretendard/pretendard.css">
<style>
{BRAND_CSS}
*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#f8fafc;color:#1e293b;
font-family:"Pretendard Variable",Pretendard,-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;letter-spacing:-.2px}}
main{{width:min(400px,100% - 40px);padding:32px 0}}h1{{font-size:1.6rem;letter-spacing:-.8px;color:#0f172a;margin:0 0 6px;font-weight:700;font-family:"Pretendard Brand","Pretendard Variable",Pretendard,-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif}}
p.sub{{color:#4f5d6e;margin:0 0 26px;font-size:.95rem}}label{{display:block;font-weight:700;color:#0f172a;font-size:.95rem;margin:0 0 6px}}
input{{width:100%;min-height:52px;padding:0 18px;border:0;border-radius:999px;background:#e6ebf1;font:inherit;font-size:1rem;color:#0f172a;margin:0 0 16px}}
input:focus{{outline:2px solid #0f172a;outline-offset:2px}}
button{{width:100%;min-height:56px;border:0;border-radius:18px;background:#34d3b4;color:#042f2a;font:inherit;font-size:1.06rem;font-weight:800;cursor:pointer;margin-top:6px}}
button:hover{{background:#22c3a4}}button:focus-visible{{outline:2px solid #0f172a;outline-offset:2px}}
.err{{background:#fdeeee;color:#b3261e;border-radius:16px;padding:12px 16px;font-weight:600;margin:0 0 18px}}
.foot{{color:#4f5d6e;font-size:.8rem;margin-top:22px}}
</style></head><body><main>
<h1>홍보실적 수집</h1><p class="sub">언론 보도 수집 · 캡처 · 실적표 · 부서원용</p>{e}
<form method="post" action="/login">
<input type="hidden" name="next" value="{html.escape(nxt)}">
<label for="id">아이디</label><input id="id" name="id" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false" value="{html.escape(uid)}" required>
<label for="pw">비밀번호</label><input id="pw" name="pw" type="password" autocomplete="current-password" required>
<button type="submit">로그인</button></form>
<p class="foot">한 번 로그인하면 이 기기에서 30일 동안 유지됩니다.</p>
</main></body></html>""".encode()
