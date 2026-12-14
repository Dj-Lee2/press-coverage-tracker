"""자동 수집: 매일 정해진 시각에 최근 기간을 다시 훑어 새 기사만 저장소에 더한다.

- 기간: (지난 수집 끝 날 - 7일) ~ 오늘  (늦게 색인되는 기사 보완)
- 우리 과 보도자료는 농진청 게시판에서 자동으로 가져와 후속 기사 묶음(group)에 쓴다
- 실행 폴더: <상태>/runs/<시각>/ (최근 3개만 보관)
"""
import json
import os
import shutil
import subprocess
import threading
import time
from datetime import date, datetime, timedelta, timezone

import re

import jobconf
import rda
import store as S

KST = timezone(timedelta(hours=9))
DEFAULT_CFG = {"keywords": ["유기농", "재생유기농업", "재생농업"], "dept": "재생유기농업과", "start": "2026-01-01", "hours": [5, 13],
               "overlap_days": 7}


class Collector:
    def __init__(self, state_dir, st, pipe_dir, pipe_py, defaults, settings_fn):
        self.dir, self.st, self.pipe_dir, self.py = state_dir, st, pipe_dir, pipe_py
        self.defaults, self.settings_fn = defaults, settings_fn
        self.runs = os.path.join(state_dir, "runs")
        os.makedirs(self.runs, exist_ok=True)
        self.status_path = os.path.join(state_dir, "collect_status.json")
        self.trigger = os.path.join(state_dir, "collect.now")
        self.busy = threading.Lock()
        self.proc = None

    def cfg(self):
        c = dict(DEFAULT_CFG)
        c.update(self.st.d.get("collect_cfg") or {})
        return c

    def status(self):
        try:
            return json.load(open(self.status_path, encoding="utf-8"))
        except Exception:
            return {}

    def set_status(self, **kw):
        s = self.status(); s.update(kw)
        tmp = self.status_path + ".tmp"
        json.dump(s, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, self.status_path)

    def live(self):
        """수집 중이면 파이프라인 진행 상황 + 다음 예정."""
        s = self.status()
        s["next_run"] = self.next_run()
        s["hours"] = self.cfg().get("hours")
        s["queued"] = os.path.exists(self.trigger)
        if s.get("state") == "running" and s.get("run_dir"):
            try:
                p = json.load(open(os.path.join(s["run_dir"], "status.json"), encoding="utf-8"))
                s["stage"], s["pct"] = p.get("stage", s.get("stage")), p.get("pct", 0)
            except Exception:
                pass
        return s

    # ---- 일정 ----
    def loop(self):
        while True:
            try:
                due = os.path.exists(self.trigger)
                slot = self.current_slot()
                if not due and slot and self.status().get("finished_slot", "") < slot:
                    due = True
                if due:
                    if os.path.exists(self.trigger):
                        os.remove(self.trigger)
                    self.run_once()
            except Exception as e:
                self.set_status(state="error", error=str(e)[:300], finished_at=S.now())
                time.sleep(1800)
            time.sleep(15)

    def current_slot(self):
        """지금까지 지나간 가장 최근 예정 시각(YYYY-MM-DD HH). 오늘 첫 예정 전이면 어제 마지막."""
        now = datetime.now(KST)
        hours = sorted(self.cfg().get("hours") or [5])
        past = [h for h in hours if h <= now.hour]
        if past:
            return f"{now:%Y-%m-%d} {past[-1]:02d}"
        y = now - timedelta(days=1)
        return f"{y:%Y-%m-%d} {hours[-1]:02d}"

    def next_run(self):
        now = datetime.now(KST)
        for d in range(0, 2):
            day = now + timedelta(days=d)
            for h in sorted(self.cfg().get("hours") or [5]):
                t = day.replace(hour=h, minute=0, second=0, microsecond=0)
                if t > now:
                    return t.isoformat(timespec="minutes")
        return ""

    # ---- 한 번 수집 ----
    def run_once(self):
        if not self.busy.acquire(blocking=False):
            return
        try:
            c = self.cfg()
            today = datetime.now(KST).date()
            last_end = (self.st.d.get("collect") or {}).get("last_end") or c["start"]
            start = max(date.fromisoformat(c["start"]), date.fromisoformat(last_end) - timedelta(days=c["overlap_days"]))
            end = today
            stamp = datetime.now(KST).strftime("%Y%m%d-%H%M")
            rdir = os.path.join(self.runs, stamp)
            os.makedirs(rdir, exist_ok=True)
            self.set_status(state="running", stage="우리 과 보도자료 확인", pct=1, started_at=S.now(), run_dir=rdir,
                            window=[str(start), str(end)], error="", added=0)
            # 우리 과 보도자료(게시판 날짜는 실제 배포보다 며칠 늦을 수 있어 넉넉히)
            try:
                rel = rda.releases(c["dept"], str(date(today.year, 1, 1)), str(end))
                with S.LOCK:
                    have = {r["title"] for r in self.st.d["releases"]}
                    for r in rel:
                        if r["title"] not in have:
                            self.st.d["releases"].append({"date": r["date"], "title": r["title"]})
                    self.st.save()
            except Exception as e:
                self.set_status(rda_error=str(e)[:200])
            recent = [r for r in self.st.d["releases"] if r["date"] >= str(start - timedelta(days=40))]
            s = self.settings_fn()
            form = {"title": f"자동 수집 {start}~{end}", "start": str(start), "end": str(end), "keywords": c["keywords"],
                    "context": s["context_words"], "neg": s["neg"], "score_table": s["score_table"],
                    "releases": [{"name": r["title"], "date": r["date"]} for r in recent]}
            cfg = jobconf.build(form, {**self.defaults, **s})
            json.dump(cfg, open(os.path.join(rdir, "config.json"), "w", encoding="utf-8"), ensure_ascii=False)
            topic_title = {t["key"]: t["queries"][0] for t in cfg.get("topics", [])}
            self.proc = subprocess.Popen([self.py, os.path.join(self.pipe_dir, "run_pipeline.py"), rdir], cwd=rdir,
                                         stdout=open(os.path.join(rdir, "pipeline.out"), "w"), stderr=subprocess.STDOUT,
                                         start_new_session=True, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            rc = self.proc.wait()
            self.proc = None
            ps = {}
            try:
                ps = json.load(open(os.path.join(rdir, "status.json"), encoding="utf-8"))
            except Exception:
                pass
            if rc != 0 or ps.get("state") != "done":
                raise RuntimeError(ps.get("error") or f"수집 실패(코드 {rc})")
            final = json.load(open(os.path.join(rdir, "final_items.json"), encoding="utf-8"))
            added = 0
            with S.LOCK:
                for it in final:
                    g = it.get("group") or ""
                    rec = {"date": it["date_final"], "press": it["press"], "cat": it["cat"], "title": it["title_clean"],
                           "url": it["url"], "group": topic_title.get(g, ""), "src": f"자동 {stamp}"}
                    if self.st.add(rec, os.path.join(rdir, "caps2_small", f"{it['id']}.jpg")):
                        added += 1
                self.st.d["collect"] = {"last_end": str(end), "last_run": S.now()}
                self.st.save()
            self.regroup()
            self.set_status(state="done", stage="완료", pct=100, finished_at=S.now(),
                            finished_day=datetime.now(KST).strftime("%Y-%m-%d"), finished_slot=self.current_slot(), added=added, found=len(final))
            self.cleanup()
        except Exception as e:
            self.set_status(state="error", error=str(e)[:300], finished_at=S.now(),
                            finished_day=datetime.now(KST).strftime("%Y-%m-%d"), finished_slot=self.current_slot())
        finally:
            self.busy.release()

    def regroup(self):
        """저장된 기사 중 보도자료 후속인데 묶이지 않은 것을 묶는다(제목 패턴 + 배포일 −3~+30일)."""
        rels = [{"name": r["title"], "date": r["date"]} for r in self.st.d["releases"]]
        if not rels:
            return 0
        form = {"title": "x", "start": "2000-01-01", "end": "2100-01-01", "keywords": ["x"], "releases": rels}
        topics = jobconf.build(form, self.defaults)["topics"]
        n = 0
        with S.LOCK:
            for it in self.st.d["items"].values():
                if it.get("group") or not it.get("date"):
                    continue
                hits = [tp for tp in topics if tp["window"][0] <= it["date"] <= tp["window"][1] and re.search(tp["pattern"], it["title"])]
                if hits:  # 둘 이상 걸리면 배포일(창 시작 +3일)이 가장 가까운 보도자료
                    d = date.fromisoformat(it["date"])
                    tp = min(hits, key=lambda t: abs((d - date.fromisoformat(t["window"][0])).days - 3))
                    it["group"], it["rel"] = tp["queries"][0], "own"
                    n += 1
            n += self.hide_dupes()
            if n:
                self.st.save()
        return n

    def hide_dupes(self):
        """포털 재게재·게시판 이중 수집(같은 제목)은 원본 하나만 남기고 숨긴다. LOCK 안에서."""
        def key(t):
            t = re.split(r"\s+<\s*보도자료|\s+-\s*보도자료\s*\|", t)[0]
            return re.sub(r"[^\w가-힣]", "", t)[:30]
        def dupish(it):
            return it["press"].startswith("(") or "< 보도자료" in it["title"] or "보도자료 | 브리핑" in it["title"]
        groups = {}
        for it in self.st.d["items"].values():
            if not it.get("hidden"):
                groups.setdefault(key(it["title"]), []).append(it)
        n = 0
        for lst in groups.values():
            if len(lst) < 2:
                continue
            keep = [x for x in lst if not dupish(x)]
            for x in lst:
                if dupish(x) and keep and not x.get("reg"):
                    x["hidden"] = True; x["edited_by"] = "자동(중복)"; n += 1
        return n

    def cleanup(self):
        runs = sorted(os.listdir(self.runs))
        for r in runs[:-3]:
            shutil.rmtree(os.path.join(self.runs, r), ignore_errors=True)
