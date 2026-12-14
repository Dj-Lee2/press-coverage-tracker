"""농촌진흥청 보도자료 게시판에서 부서(예: 재생유기농업과) 보도자료 목록을 가져온다."""
import re
import time

import requests
from bs4 import BeautifulSoup

URL = "https://www.rda.go.kr/board/board.do"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"}


def releases(dept, start, end, max_pages=10):
    out, seen = [], set()
    for page in range(1, max_pages + 1):
        r = requests.get(URL, params={"prgId": "day_farmprmninfoEntry", "mode": "list", "boardId": "farmprmninfo",
                                      "searchSDate": start, "searchEDate": end, "searchOrgDeptKey": "dept",
                                      "searchOrgDeptVal": dept, "pageIndex": str(page)}, headers=H, timeout=30)
        s = BeautifulSoup(r.text, "html.parser")
        n = 0
        for li in s.select("li.structured-item"):
            a = li.select_one("a[href*='dataNo=']")
            t = li.select_one(".c-tit")
            d = li.select_one(".c-date")
            if not (a and t and d):
                continue
            m = re.search(r"dataNo=(\d+)", a["href"])
            if not m or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            out.append({"date": d.get_text(strip=True)[:10], "title": t.get_text(" ", strip=True), "dataNo": m.group(1)})
            n += 1
        if n == 0:
            break
        time.sleep(0.5)
    return out
