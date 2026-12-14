"""브라우저 실행 공통 — 설치된 Chrome → Playwright Chromium(새 헤드리스) → 기본 헤드리스 순으로 시도.

경향신문 계열 등 일부 사이트는 구형 헤드리스(headless-shell)에 빈 본문을 준다.
"""
ARGS = ["--disable-dev-shm-usage", "--disable-gpu", "--no-first-run", "--mute-audio"]


async def launch_async(p):
    for kw in ({"channel": "chrome"}, {"channel": "chromium"}, {}):
        try:
            return await p.chromium.launch(headless=True, args=ARGS, **kw)
        except Exception:
            continue
    raise RuntimeError("브라우저를 실행할 수 없습니다(playwright install chromium 필요)")


def launch_sync(p):
    for kw in ({"channel": "chrome"}, {"channel": "chromium"}, {}):
        try:
            return p.chromium.launch(headless=True, args=ARGS, **kw)
        except Exception:
            continue
    raise RuntimeError("브라우저를 실행할 수 없습니다(playwright install chromium 필요)")
