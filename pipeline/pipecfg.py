"""공용 설정 로더 — 작업 폴더의 config.json(없으면 PIPE_CONFIG 환경변수 경로)을 읽는다."""
import json, os, calendar


def load(path=None):
    p = path or os.environ.get("PIPE_CONFIG", "config.json")
    if not os.path.exists(p):
        raise SystemExit(f"config.json이 없습니다({p}). 스킬의 config.example.json을 복사해 주제·기간·검색어를 채우세요.")
    return json.load(open(p, encoding="utf-8"))


def period(cfg):
    """(datetime, datetime)"""
    from datetime import datetime
    s = cfg["period"]["start"]; e = cfg["period"]["end"]
    return datetime.fromisoformat(s), datetime.fromisoformat(e).replace(hour=23, minute=59)


def month_windows(cfg, sep=""):
    """기간을 월 단위 (시작, 끝) 문자열 목록으로. sep=""→YYYYMMDD, "-"→YYYY-MM-DD, "."→YYYY.MM.DD"""
    from datetime import datetime
    s, e = period(cfg)
    out = []
    y, m = s.year, s.month
    while (y, m) <= (e.year, e.month):
        last = calendar.monthrange(y, m)[1]
        d1 = max(s, datetime(y, m, 1)); d2 = min(e, datetime(y, m, last))
        out.append((d1.strftime(f"%Y{sep}%m{sep}%d"), d2.strftime(f"%Y{sep}%m{sep}%d")))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def window_chunks(cfg, months_per=3, sep="."):
    """기간을 N개월 구간으로 (naver_scroll spec용)."""
    wins = month_windows(cfg, sep=sep)
    return [(wins[i][0], wins[min(i + months_per - 1, len(wins) - 1)][1]) for i in range(0, len(wins), months_per)]


def apply_score(cfg):
    """config의 score_table로 매체구분별 점수를 덮어쓴다."""
    import press_map
    press_map.CAT_SCORE.update(cfg.get("score_table", {}))
    return press_map.CAT_SCORE
