"""한컴(pyhwpx)으로 만든 홍보실적 hwpx 한 개에서 서버용 템플릿 조각을 뽑는다.

사용: python make_hwpx_template.py <원본.hwpx> <출력폴더>
출력: static/(mimetype·version.xml·header.xml·settings.xml·META-INF/*), parts.json(섹션 조각)
줄 배치 정보(hp:linesegarray)는 모두 지운다 — 남겨 두면 글자가 겹친다(한글이 열 때 다시 계산).
"""
import json, os, re, sys, zipfile

src, out = sys.argv[1], sys.argv[2]
z = zipfile.ZipFile(src)
os.makedirs(os.path.join(out, "static", "META-INF"), exist_ok=True)
for name in z.namelist():
    if name in ("mimetype", "version.xml", "Contents/header.xml", "settings.xml") or name.startswith("META-INF/"):
        dst = os.path.join(out, "static", name.replace("Contents/", ""))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, "wb").write(z.read(name))

sec = z.read("Contents/section0.xml").decode("utf-8")
sec = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", sec, flags=re.S)
hpf = z.read("Contents/content.hpf").decode("utf-8")

# 제목 문단의 글자
m = re.search(r"(<hp:run charPrIDRef=\"\d+\"><hp:t>)([^<]*)(</hp:t></hp:run>)", sec)
title_old = m.group(2)
i_tbl = sec.find("<hp:tbl")
prefix = sec[:i_tbl].replace(f"<hp:t>{title_old}</hp:t>", "<hp:t>{{DOC_TITLE}}</hp:t>", 1)
tr1 = sec.find("<hp:tr", i_tbl)
tbl_open = sec[i_tbl:tr1]
tbl_open = re.sub(r'rowCnt="\d+"', 'rowCnt="{{ROWCNT}}"', tbl_open)
tbl_open = re.sub(r'<hp:tbl id="\d+"', '<hp:tbl id="{{TBLID}}"', tbl_open)
tr2 = sec.find("<hp:tr", tr1 + 5)
header_row = sec[tr1:tr2]
tr3 = sec.find("<hp:tr", tr2 + 5)
row = sec[tr2:tr3] if tr3 > 0 else sec[tr2:sec.find("</hp:tbl>")]
end = sec.rfind("</hp:tr>") + len("</hp:tr>")
suffix = sec[end:]

# 데이터 행 템플릿화
cells = re.findall(r"<hp:t>([^<]*)</hp:t>", row)
assert len(cells) >= 5, cells
no, date, title, cat, score = cells[:5]
row = row.replace(f"<hp:t>{no}</hp:t>", "<hp:t>{{NO}}</hp:t>", 1)
row = row.replace(f"<hp:t>{date}</hp:t>", "<hp:t>{{DATE}}</hp:t>", 1)
row = row.replace(f"<hp:t>{title}</hp:t>", "<hp:t>{{TITLE}}</hp:t>", 1)
row = row.replace(f"<hp:t>{cat}</hp:t>", "<hp:t>{{CAT}}</hp:t>", 1)
row = row.replace(f"<hp:t>{score}</hp:t>", "<hp:t>{{SCORE}}</hp:t>", 1)
row = re.sub(r'rowAddr="\d+"', 'rowAddr="{{ROW}}"', row)
p0, p1 = row.find("<hp:pic"), row.find("</hp:pic>") + len("</hp:pic>")
pic = row[p0:p1]
row_img = row[:p0] + "{{PIC}}" + row[p1:]
pic = re.sub(r'<hp:pic id="\d+"', '<hp:pic id="{{PICID}}"', pic)
pic = re.sub(r'instid="\d+"', 'instid="{{INSTID}}"', pic)
pic = re.sub(r'binaryItemIDRef="[^"]+"', 'binaryItemIDRef="{{BINID}}"', pic)
pic = re.sub(r'<hp:imgClip left="0" right="\d+" top="0" bottom="\d+"/>', '<hp:imgClip left="0" right="{{CLIPW}}" top="0" bottom="{{CLIPH}}"/>', pic)
pic = re.sub(r"<hp:shapeComment>.*?</hp:shapeComment>", "<hp:shapeComment>그림입니다.</hp:shapeComment>", pic, flags=re.S)
# 그림 없는 행: 그림 자리에 글자
row_noimg = row_img.replace("{{PIC}}<hp:t/>", "<hp:t>{{NOIMG}}</hp:t>")

# content.hpf 앞뒤
mi = hpf.find("<opf:manifest>") + len("<opf:manifest>")
hpf_head = hpf[:mi]
hpf_head = re.sub(r"<opf:title>[^<]*</opf:title>", "<opf:title>{{DOC_TITLE}}</opf:title>", hpf_head)
hpf_head = re.sub(r'(<opf:meta name="(?:CreatedDate|ModifiedDate)" content="text">)[^<]*', r"\1{{NOW}}", hpf_head)
hpf_head = re.sub(r'(<opf:meta name="date" content="text">)[^<]*', r"\1", hpf_head)
hpf_head = re.sub(r'(<opf:meta name="creator" content="text">)[^<]*', r"\1", hpf_head)
hpf_tail = ('<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
            '<opf:item id="settings" href="settings.xml" media-type="application/xml"/></opf:manifest>'
            '<opf:spine><opf:itemref idref="header" linear="yes"/><opf:itemref idref="section0" linear="yes"/></opf:spine></opf:package>')
parts = {"prefix": prefix, "tbl_open": tbl_open, "header_row": header_row, "row_img": row_img, "row_noimg": row_noimg,
         "pic": pic, "suffix": suffix, "hpf_head": hpf_head, "hpf_tail": hpf_tail,
         "hpf_header_item": '<opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>'}
json.dump(parts, open(os.path.join(out, "parts.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("ok", {k: len(v) for k, v in parts.items()})
print("title_old:", title_old, "| cells:", cells[:5])
print("static:", os.listdir(os.path.join(out, "static")), os.listdir(os.path.join(out, "static", "META-INF")))
