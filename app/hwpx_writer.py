"""홍보실적 hwpx 생성기 — 한컴오피스 없이 표준 라이브러리만으로.

템플릿(hwpx_tpl/parts.json + static/)은 한컴에서 만든 정상 문서를 해부해 만든 것이다(tools/make_hwpx_template.py).
표 6열: No. | 날짜 | 제목 | 매체 | 점수 | 내용(기사 화면 그림)
맨 끝에 '매체별 현황' 표(구분 | 기사 수 | 매체 수 | 매체 이름(기사 수) | 점수)를 붙인다.
"""
import json
import os
import random
import struct
import time
import zipfile
from xml.sax.saxutils import escape

TPL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hwpx_tpl")
_PARTS = None


def _parts():
    global _PARTS
    if _PARTS is None:
        _PARTS = json.load(open(os.path.join(TPL_DIR, "parts.json"), encoding="utf-8"))
    return _PARTS


def _jpeg_size(path):
    with open(path, "rb") as f:
        data = f.read()
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        seg = struct.unpack(">H", data[i + 2:i + 4])[0]
        i += 2 + seg
    return 880, 660


def _fill(s, **kw):
    for k, v in kw.items():
        s = s.replace("{{" + k + "}}", str(v))
    return s


def kdate(iso):
    y, m, d = iso[:10].split("-")
    return f"{y}. {int(m)}. {int(d)}."


def fmt_score(s):
    s = float(s)
    return str(int(s)) if s.is_integer() else f"{s:g}"


# ---- 매체별 현황 표 ----
# 셀 모양은 본 표와 같게(테두리 borderFill 3, 가운데 문단 21, 본문 글자 0, 머리 글자 9 굵게).
# 매체 이름 칸만 왼쪽 정렬 문단 11. 폭 합계 = 본 표 폭 48186.
SUM_COLS = (("구분", 10204), ("기사 수", 5103), ("매체 수", 5103), ("매체 이름(기사 수)", 22673), ("점수", 5103))
SUM_W = sum(c[1] for c in SUM_COLS)
ROW_H = 1282


def _cell(col, row, width, text, head=False, left=False):
    para = 11 if left else 21
    char = 9 if head else 0
    return (f'<hp:tc name="" header="{1 if head else 0}" hasMargin="0" protect="0" editable="0" dirty="0" borderFillIDRef="3">'
            f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" '
            f'linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">'
            f'<hp:p id="0" paraPrIDRef="{para}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
            f'<hp:run charPrIDRef="{char}"><hp:t>{escape(str(text))}</hp:t></hp:run></hp:p></hp:subList>'
            f'<hp:cellAddr colAddr="{col}" rowAddr="{row}"/><hp:cellSpan colSpan="1" rowSpan="1"/>'
            f'<hp:cellSz width="{width}" height="{ROW_H}"/><hp:cellMargin left="510" right="510" top="141" bottom="141"/></hp:tc>')


def media_summary(rows, order=None):
    """구분별로 묶는다 → [(구분, 기사 수, 매체 수, '매체A(3), 매체B', 점수)], 합계(기사 수, 매체 수, 점수).

    구분 순서: order(점수표 순서의 구분 이름 목록)에 있으면 그 순서, 없으면 뒤에 이름순.
    매체 이름: 기사 많은 순 → 이름순, 2건 이상만 (n) 표시. 매체 이름이 비면 '(매체 미상)'.
    """
    groups = {}
    for r in rows:
        g = groups.setdefault(r["cat_label"], {"n": 0, "score": 0.0, "press": {}})
        g["n"] += 1
        g["score"] += float(r["score"])
        p = (r.get("press") or "").strip() or "(매체 미상)"
        g["press"][p] = g["press"].get(p, 0) + 1
    rank = {k: i for i, k in enumerate(order or [])}
    keys = sorted(groups, key=lambda k: (rank.get(k, len(rank)), k))
    out = []
    for k in keys:
        g = groups[k]
        names = sorted(g["press"].items(), key=lambda x: (-x[1], x[0]))
        txt = ", ".join(f"{p}({c})" if c > 1 else p for p, c in names)
        out.append((k, g["n"], len(names), txt, round(g["score"], 1)))
    all_press = {(r.get("press") or "").strip() or "(매체 미상)" for r in rows}
    total = (len(rows), len(all_press), round(sum(float(r["score"]) for r in rows), 1))
    return out, total


def _summary_table(rows, order, rnd):
    lines, total = media_summary(rows, order)
    trs = ["<hp:tr>" + "".join(_cell(c, 0, w, name, head=True) for c, (name, w) in enumerate(SUM_COLS)) + "</hp:tr>"]
    body = [(k, f"{n}건", f"{m}곳", names, fmt_score(sc)) for k, n, m, names, sc in lines]
    body.append(("합계", f"{total[0]}건", f"{total[1]}곳", "", fmt_score(total[2])))
    for r_i, vals in enumerate(body, 1):
        last = r_i == len(body)
        trs.append("<hp:tr>" + "".join(
            _cell(c, r_i, SUM_COLS[c][1], v, head=last, left=(c == 3)) for c, v in enumerate(vals)) + "</hp:tr>")
    n = len(trs)
    tbl = (f'<hp:tbl id="{rnd.randint(10**9, 2 * 10**9)}" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" '
           f'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" rowCnt="{n}" '
           f'colCnt="{len(SUM_COLS)}" cellSpacing="0" borderFillIDRef="3" noAdjust="0">'
           f'<hp:sz width="{SUM_W}" widthRelTo="ABSOLUTE" height="{n * ROW_H}" heightRelTo="ABSOLUTE" protect="0"/>'
           f'<hp:pos treatAsChar="0" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
           f'vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
           f'<hp:outMargin left="283" right="283" top="283" bottom="283"/><hp:inMargin left="510" right="510" top="141" bottom="141"/>'
           + "".join(trs) + "</hp:tbl>")
    # 새 쪽에서 시작 — 제목만 앞 쪽 끝에 홀로 남지 않게
    head = ('<hp:p id="0" paraPrIDRef="12" styleIDRef="0" pageBreak="1" columnBreak="0" merged="0">'
            '<hp:run charPrIDRef="9"><hp:t>매체별 현황</hp:t></hp:run></hp:p>')
    return (head + '<hp:p id="0" paraPrIDRef="20" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
            '<hp:run charPrIDRef="8">' + tbl + '<hp:t/></hp:run></hp:p>')


def _with_summary(suffix, summary):
    """본 표가 든 문단을 닫은 직후(마지막 빈 문단 앞)에 현황 표를 끼운다."""
    close = "</hp:tbl><hp:t/></hp:run></hp:p>"
    assert suffix.startswith(close), suffix[:60]
    return close + summary + suffix[len(close):]


def build(rows, out_path, title, cat_order=None):
    """rows: [{no, date(YYYY-MM-DD), title, cat_label, score, img(경로 또는 None), press(매체 이름)}]
    cat_order: 매체별 현황 표의 구분 순서(점수표 순서의 구분 이름 목록)."""
    P = _parts()
    rnd = random.Random(time.time_ns())
    body, items, bins = [], [], []
    for r_i, r in enumerate(rows, 1):
        img = r.get("img")
        common = dict(NO=escape(str(r["no"])), DATE=escape(kdate(r["date"])), TITLE=escape(r["title"]),
                      CAT=escape(r["cat_label"]), SCORE=escape(fmt_score(r["score"])), ROW=r_i)
        if img and os.path.exists(img):
            n = len(bins) + 1
            binid = f"image{n}"
            w, h = _jpeg_size(img)
            pic = _fill(P["pic"], PICID=rnd.randint(10**9, 2 * 10**9), INSTID=rnd.randint(10**8, 9 * 10**8),
                        BINID=binid, CLIPW=w * 75, CLIPH=h * 75)
            body.append(_fill(P["row_img"], PIC=pic, **common))
            bins.append((f"BinData/{binid}.jpg", img))
            items.append(f'<opf:item id="{binid}" href="BinData/{binid}.jpg" media-type="image/jpg" isEmbeded="1"/>')
        else:
            body.append(_fill(P["row_noimg"], NOIMG="(화면 없음)", **common))
    t = escape(title)
    section = (_fill(P["prefix"], DOC_TITLE=t)
               + _fill(P["tbl_open"], ROWCNT=len(rows) + 1, TBLID=rnd.randint(10**9, 2 * 10**9))
               + P["header_row"] + "".join(body) + _with_summary(P["suffix"], _summary_table(rows, cat_order, rnd)))
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    hpf = (_fill(P["hpf_head"], DOC_TITLE=t, NOW=now) + P["hpf_header_item"] + "".join(items) + P["hpf_tail"])
    st = os.path.join(TPL_DIR, "static")
    tmp = out_path + ".tmp"
    with zipfile.ZipFile(tmp, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), open(os.path.join(st, "mimetype"), "rb").read(), compress_type=zipfile.ZIP_STORED)
        z.write(os.path.join(st, "version.xml"), "version.xml", compress_type=zipfile.ZIP_DEFLATED)
        z.write(os.path.join(st, "header.xml"), "Contents/header.xml", compress_type=zipfile.ZIP_DEFLATED)
        for arc, path in bins:
            z.write(path, arc, compress_type=zipfile.ZIP_STORED)
        z.writestr("Contents/section0.xml", section.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        z.write(os.path.join(st, "settings.xml"), "settings.xml", compress_type=zipfile.ZIP_DEFLATED)
        for name in sorted(os.listdir(os.path.join(st, "META-INF"))):
            z.write(os.path.join(st, "META-INF", name), f"META-INF/{name}", compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("Contents/content.hpf", hpf.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
    os.replace(tmp, out_path)
    return len(rows), len(bins)
