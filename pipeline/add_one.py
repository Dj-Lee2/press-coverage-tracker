"""기사 1건을 직접 추가: 화면 캡처 + 매체·날짜·제목 추출. 결과 JSON 한 줄을 표준출력으로.

사용: python add_one.py <작업폴더> <URL> <새ID>
"""
import asyncio
import json
import os
import re
import sys

from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
JOB, URL, NID = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3]
os.chdir(JOB)
import shot3  # noqa: E402
from press_map import classify  # noqa: E402

DATE_KW = r"(?:입력|승인|등록|게재|발행|작성일|기사입력|송고|보도\s*시점|배포|업데이트|작성)\s*[:：]?\s*(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})"
os.makedirs("caps2_m", exist_ok=True)
res = asyncio.run(shot3.shoot([{"id": NID, "url": URL}], "caps2_m", concurrency=1))[NID]
if not res.get("ok"):
    print(json.dumps({"ok": False, "error": res.get("err", "캡처 실패")}, ensure_ascii=False)); sys.exit(0)
os.makedirs("caps2_small", exist_ok=True)
im = Image.open(res["file"]).convert("RGB"); im.thumbnail((880, 660))
im.save(os.path.join("caps2_small", f"{NID}.jpg"), "JPEG", quality=68, optimize=True)
text = res.get("text") or ""
m = re.search(DATE_KW, text)
d = ""
if m:
    d = f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
elif re.match(r"\d{4}-\d{2}-\d{2}", res.get("pub") or ""):
    d = res["pub"][:10]
media = (res.get("media") or "").split("|")[-1].strip()
press, cat = classify(media, res.get("final_url") or URL)
if not press:
    press, cat = media or "?", "인터넷신문"
title = re.sub(r"\s*[-|:]\s*[^-|:]{2,20}$", "", (res.get("ogtitle") or res.get("ptitle") or "").strip()) or URL
print(json.dumps({"ok": True, "item": {"id": NID, "date": d, "press": press, "cat": cat, "title": title, "url": URL,
                                       "group": "", "include": True, "thumb": True, "src": "manual"}}, ensure_ascii=False))
