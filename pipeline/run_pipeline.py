"""작업 하나를 끝까지 실행한다: 수집 → 정리 → 기사 화면 캡처 → 검증 → items.json

사용: python run_pipeline.py <작업폴더>   (작업폴더에 config.json이 있어야 함)
진행 상황은 <작업폴더>/status.json, 자세한 기록은 <작업폴더>/run.log
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
JOB = os.path.abspath(sys.argv[1])
PY = sys.executable
LOG = os.path.join(JOB, "run.log")
STATUS = os.path.join(JOB, "status.json")
children = []


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_status(**kw):
    st = {}
    if os.path.exists(STATUS):
        try:
            st = json.load(open(STATUS, encoding="utf-8"))
        except Exception:
            st = {}
    st.update(kw)
    st["updated_at"] = now()
    tmp = STATUS + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, STATUS)


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")


def spawn(args, logname):
    env = dict(os.environ, PYTHONPATH=HERE, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1",
               PIPE_CONFIG=os.path.join(JOB, "config.json"))
    f = open(os.path.join(JOB, "logs", logname), "w", encoding="utf-8")
    p = subprocess.Popen([PY, os.path.join(HERE, args[0])] + args[1:], cwd=JOB, env=env, stdout=f, stderr=subprocess.STDOUT)
    children.append(p)
    return p


def run(args, logname):
    p = spawn(args, logname)
    rc = p.wait()
    if rc != 0:
        raise RuntimeError(f"{args[0]} 실패(코드 {rc}) — logs/{logname} 확인")


def count_lines(logname, pattern):
    path = os.path.join(JOB, "logs", logname)
    if not os.path.exists(path):
        return 0
    rx = re.compile(pattern)
    with open(path, encoding="utf-8", errors="replace") as f:
        return sum(1 for line in f if rx.search(line))


def stop(*_):
    for p in children:
        if p.poll() is None:
            p.terminate()
    time.sleep(2)
    for p in children:
        if p.poll() is None:
            p.kill()
    write_status(state="cancelled", stage="취소됨", finished_at=now())
    log("취소됨")
    sys.exit(1)


def wait_all(procs, progress):
    while any(p.poll() is None for p in procs):
        progress()
        time.sleep(3)
    progress()
    bad = [p for p in procs if p.returncode != 0]
    return bad


def main():
    signal.signal(signal.SIGTERM, stop)
    os.makedirs(os.path.join(JOB, "logs"), exist_ok=True)
    t0 = time.time()
    write_status(state="running", stage="수집 준비", pct=1, started_at=now(), error="")
    log("시작")

    # 1) 수집 — 4개 소스를 동시에
    run(["make_spec.py"], "make_spec.log")
    spec = json.load(open(os.path.join(JOB, "spec_scroll.json"), encoding="utf-8"))
    halves = [spec[0::2], spec[1::2]]
    scroll = []
    for i, part in enumerate(halves):
        if not part:
            continue
        sp = os.path.join(JOB, f"spec_scroll_{i}.json")
        json.dump(part, open(sp, "w", encoding="utf-8"), ensure_ascii=False)
        scroll.append(spawn(["naver_scroll.py", sp, os.path.join(JOB, f"pool_scroll_{i}.json")], f"naver_scroll_{i}.log"))
    others = [spawn(["collect_web.py"], "collect_web.log")]
    if json.load(open(os.path.join(JOB, "config.json"), encoding="utf-8")).get("topics"):
        others.append(spawn(["collect_topics.py"], "collect_topics.log"))
    g = spawn(["collect_gnews.py"], "collect_gnews.log")
    total_runs = max(1, len(spec))

    def prog_collect():
        done = sum(count_lines(f"naver_scroll_{i}.log", r"^=== ") for i in range(2))
        write_status(stage=f"기사 수집 중 (네이버 {done}/{total_runs} · 구글·다음·웹문서 병행)", pct=2 + int(33 * done / total_runs))

    gnews_step = [g]
    while True:
        prog_collect()
        if gnews_step[-1].poll() is not None and len(gnews_step) == 1:
            if gnews_step[0].returncode == 0:
                gnews_step.append(spawn(["decode_gnews.py"], "decode_gnews.log"))
            else:
                log("구글뉴스 수집 실패 — 건너뜀")
                gnews_step.append(None)
        procs = scroll + others + [x for x in gnews_step if x is not None]
        if len(gnews_step) == 2 and all(p.poll() is not None for p in procs):
            break
        time.sleep(3)
    for p in scroll + others + [x for x in gnews_step if x is not None]:
        if p.returncode != 0:
            log(f"경고: {os.path.basename(p.args[1])} 종료코드 {p.returncode} (다른 소스로 계속)")

    # 2) 정리
    write_status(stage="중복 제거·주제 거르기", pct=36)
    run(["merge_all.py"], "merge_all.log")
    run(["prep_capture.py"], "prep_capture.log")
    shots = json.load(open(os.path.join(JOB, "shot_items.json"), encoding="utf-8"))
    total = max(1, len(shots))
    log(f"캡처 대상 {len(shots)}건")

    # 3) 기사 화면 캡처 — 3개 프로세스(프로세스당 4페이지)
    parts = [shots[i::3] for i in range(3)]
    caps = []
    for i, part in enumerate(parts):
        if not part:
            continue
        sp = os.path.join(JOB, f"shot_part{i}.json")
        json.dump(part, open(sp, "w", encoding="utf-8"), ensure_ascii=False)
        caps.append(spawn(["shot3.py", sp, os.path.join(JOB, f"caps2_r{i}")], f"shot_{i}.log"))

    def prog_cap():
        done = sum(count_lines(f"shot_{i}.log", r": (OK|FAIL)") for i in range(3))
        write_status(stage=f"기사 화면 캡처 중 ({done}/{len(shots)})", pct=40 + int(50 * done / total))

    bad = wait_all(caps, prog_cap)
    if bad:
        log("경고: 캡처 프로세스 일부 비정상 종료 — 저장된 결과로 계속")

    # 4) 검증
    write_status(stage="날짜·매체·관련성 검증", pct=92)
    run(["finalize_caps.py"], "finalize_caps.log")
    run(["verify2.py", "candidates_all.json", "caps2/_results_all.json", "final_items.json"], "verify2.log")
    final = json.load(open(os.path.join(JOB, "final_items.json"), encoding="utf-8"))
    items = []
    for it in final:
        items.append({"id": it["id"], "date": it["date_final"], "press": it["press"], "cat": it["cat"],
                      "title": it["title_clean"], "url": it["url"], "group": it["group"] if not it["group"].startswith("B_") else "",
                      "include": True, "thumb": os.path.exists(os.path.join(JOB, "caps2_small", f"{it['id']}.jpg")),
                      "src": it.get("src", "")})
    json.dump({"version": 1, "items": items}, open(os.path.join(JOB, "items.json"), "w", encoding="utf-8"), ensure_ascii=False)
    mins = int((time.time() - t0) / 60)
    write_status(state="done", stage=f"완료 ({len(items)}건, {mins}분)", pct=100, finished_at=now(), count=len(items))
    log(f"완료 {len(items)}건, {mins}분")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        log(f"오류: {e}")
        write_status(state="error", stage="오류", error=str(e)[:500], finished_at=now())
        for p in children:
            if p.poll() is None:
                p.kill()
        sys.exit(1)
