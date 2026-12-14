#!/usr/bin/env python3
"""머리 제목('홍보실적 수집')용 아주 작은 글꼴을 만든다 → app/vendor/pretendard/brand-inline.css

왜: Pretendard는 글자 묶음별 파일(동적 subset 92개)로 나뉘어 있어, 제목 여섯 글자가 파일 4개에 흩어져 있다.
새로고침하면 대체 글꼴로 먼저 그렸다가 파일이 하나씩 도착할 때마다 글자 폭이 바뀌어(189→185→179→176→175px)
제목 크기가 계속 바뀌는 것처럼 보였다. 여섯 글자만 굵기 700으로 뽑아 CSS 안에 base64로 넣으면
네트워크 없이 첫 화면부터 같은 글꼴로 그려진다(전체 약 4KB).

사용: fonttools·brotli가 있는 파이썬으로  python tools/make_brand_font.py
제목 글자를 바꾸면 TEXT를 고치고 다시 돌린 뒤 ui/build.py 를 돌린다.
"""
import base64, io, os, re

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

TEXT = "홍보실적 수집"
WEIGHT = 700
HERE = os.path.dirname(os.path.abspath(__file__))
PD = os.path.join(HERE, "..", "app", "vendor", "pretendard")


def faces():
    css = open(os.path.join(PD, "pretendard.css"), encoding="utf-8").read()
    for f in re.findall(r"@font-face\{[^}]*\}", css):
        rng = re.search(r"unicode-range:([^;}]*)", f).group(1)
        src = re.search(r"url\(([^)]*)\)", f).group(1)
        spans = []
        for part in rng.split(","):
            part = part.strip().upper().replace("U+", "")
            a, b = (part.split("-") + [part])[:2]
            spans.append((int(a, 16), int(b, 16)))
        yield src, spans


def main():
    files = {}
    for ch in dict.fromkeys(TEXT):
        cp = ord(ch)
        src = next(s for s, spans in faces() if any(a <= cp <= b for a, b in spans))
        files.setdefault(src, []).append(ch)
    out = []
    for src, chars in files.items():
        f = instancer.instantiateVariableFont(TTFont(os.path.join(PD, src)), {"wght": WEIGHT})
        o = subset.Options(); o.flavor = "woff2"; o.layout_features = ["kern", "ccmp", "locl"]; o.name_IDs = [1, 2]; o.notdef_outline = True  # 빈칸(공백)만 든 파일도 브라우저가 받아들이게
        s = subset.Subsetter(o); s.populate(text="".join(chars)); s.subset(f)
        b = io.BytesIO(); f.flavor = "woff2"; f.recalcTimestamp = False; f.save(b)  # 저장 시각을 안 바꿔 다시 돌려도 같은 파일
        rng = ",".join(f"U+{ord(c):X}" for c in chars)
        out.append(f"@font-face{{font-family:'Pretendard Brand';font-weight:{WEIGHT};font-style:normal;font-display:block;"
                   f"unicode-range:{rng};src:url(data:font/woff2;base64,{base64.b64encode(b.getvalue()).decode()}) format('woff2')}}")
    path = os.path.join(PD, "brand-inline.css")
    open(path, "w", encoding="utf-8", newline="\n").write(f"/* tools/make_brand_font.py 가 만든 파일 — '{TEXT}' {WEIGHT} */\n" + "\n".join(out) + "\n")
    print(path, os.path.getsize(path), "bytes,", len(files), "files")


if __name__ == "__main__":
    main()
