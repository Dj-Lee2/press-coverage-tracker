"""Press name normalization + category/score mapping."""
import re
from urllib.parse import urlparse

CAT_SCORE = {"중앙일간지": 5, "기타일간지": 2, "농업전문지": 1.5, "지방일간지": 1.5, "월간지": 1, "기타": 0.5,
             "정책포털": 1, "인터넷신문": 0.2, "해외홍보": 5, "농촌진흥청대표홈페이지": 0.5, "정책브리핑": 0.5,
             "지상파(중앙)": 12, "지상파(지방)": 7, "케이블(지방)": 5, "TV기타": 0.5, "라디오(중앙)": 3, "라디오(지방)": 1.5, "미확인": 0}

CENTRAL = ["경향신문", "동아일보", "조선일보", "중앙일보", "한겨레", "세계일보", "국민일보", "서울신문", "한국일보", "문화일보"]
OTHER_DAILY = ["한국경제", "매일경제", "머니투데이", "이투데이", "아주경제", "아시아경제", "헤럴드경제", "파이낸셜뉴스", "서울경제", "내일신문",
               "전자신문", "디지털타임스", "매일일보", "스포츠서울", "스포츠동아", "스포츠조선", "일간스포츠", "스포츠경향", "스포츠한국",
               "경기일보", "중부일보"]  # 경기·인천 일간지 → 지방일간지로 아래에서 재분류
AGRI = ["한국농어민신문", "농민신문", "농수축산신문", "농기자재신문", "원예산업신문", "한국영농신문", "농축유통신문", "한국농정신문",
        "한국농업신문", "축산경제신문", "한국농촌경제신문", "농업인신문", "농축산기계신문", "농업정보신문", "축산신문", "한국축산신문",
        "축산경제", "팜인사이트", "농장에서식탁까지", "농업경제신문", "농촌여성신문", "한국농기계신문", "식품저널", "식품음료신문",
        "농수축산", "전업농신문", "한국농업인신문", "농어민신문", "농업신문", "농민", "한국종축개량", "산림신문", "한국임업신문"]
MONTHLY = ["주간경향", "월간조선", "팜앤마켓매거진", "월간친환경", "시사저널", "주간동아", "주간조선", "월간중앙", "신동아", "시사IN",
           "한겨레21", "이코노미스트", "매경이코노미", "한경비즈니스", "월간 친환경", "농민신문 월간", "디지털농업", "월간 디지털농업", "월간양계", "월간 양계"]
TV_CENTRAL = ["KBS", "MBC", "SBS", "EBS", "KBS 뉴스"]  # 지상파(중앙)
TV_7 = ["kbc광주방송", "kbc", "YTN", "연합뉴스TV", "JTBC", "TV조선", "채널A", "MBN", "머니투데이방송", "MTN", "한국경제TV", "SBS Biz", "BTN",  # 종편·케이블(중앙)
        "안동MBC", "대구MBC", "전주MBC", "광주MBC", "부산MBC", "춘천MBC", "목포MBC", "MBC경남", "MBC충북", "MBC강원영동",  # 지상파(지방)
        "KBS전주", "KBS광주", "KBS대구", "JTV", "G1", "TJB", "KNN", "TBC", "OBS", "CJB", "UBC", "JIBS"]
CABLE_LOCAL = ["CMB", "티브로드", "LG헬로비전", "헬로TV", "BBS", "BBS불교방송", "CPBC", "cpbc", "국악방송"]  # 종교방송은 과거 등록 관행(CPBC → 케이블(지방))
NEWS_AGENCY = ["연합뉴스", "뉴시스", "뉴스1"]  # 통신사 → 중앙일간지
NOT_TV = ["한국농어촌방송"]  # 이름만 방송인 인터넷 매체
LOCAL_DAILY_HINT = re.compile(r"(일보|매일|타임즈|타임스|도민|신보)$|^(전주매일|새전북신문|전북중앙|전북도민일보|전민일보|전라매일|전주일보|광주매일신문|남도일보|무등일보|전남일보|경남일보|경남도민신문|경남매일|경남신문|경북일보|경북매일신문|경북도민일보|대구신문|대구일보|영남일보|매일신문|부산일보|국제신문|울산매일|경상일보|충북일보|중부매일|충청일보|충청타임즈|충청투데이|충남일보|대전일보|중도일보|금강일보|동양일보|강원일보|강원도민일보|제주일보|제민일보|한라일보|인천일보|경인일보|기호일보|경기신문|경기일보|중부일보|인천신문|전국매일신문|대경일보|경상매일신문|경북신문|대전투데이|충청매일|한남일보)$")
INTERNET_HINT = ["뉴시스", "뉴스1", "뉴스핌", "연합뉴스", "노컷뉴스", "데일리안", "프레시안", "오마이뉴스", "브레이크뉴스", "국제뉴스", "더파워", "뉴스워커",
                 "더쎈뉴스", "임팩트온", "ESG경제", "비건뉴스", "뉴스경남", "뉴스티앤티", "잡포스트", "이뉴스투데이", "폴리뉴스", "한스경제", "굿모닝충청",
                 "뉴스타운", "라이브뉴스", "에너지경제", "에너지뉴스", "식약일보", "디아이포커스", "쿠키뉴스", "데일리NK", "M이코노미뉴스", "인더스트리뉴스",
                 "뉴데일리", "미디어펜", "이데일리", "머니S", "뉴스토마토", "아시아투데이", "메트로신문", "서울파이낸스", "파이낸셜리뷰", "핀포인트뉴스",
                 "뉴스프리존", "위키리크스한국", "포쓰저널", "뷰어스", "이코노텔링", "환경일보", "환경미디어", "그린포스트코리아", "뉴스트리코리아", "뉴스펭귄",
                 "탐사뉴스", "시민의소리", "신아일보", "스마트비즈", "시민일보", "충청리뷰", "월드코리안", "코리아헤럴드", "코리아타임스", "코리아중앙데일리",
                 "뉴스로드", "대한급식신문", "안전신문", "세이프타임즈", "보건뉴스", "메디컬투데이", "푸드아이콘", "완주신문", "정읍신문", "익산열린신문",
                 "전북일보", "전라일보"]  # 전북일보·전라일보 are daily → handled by LOCAL_DAILY_HINT first

DOMAIN_PRESS = {
    "agrinet.co.kr": "한국농어민신문", "nongmin.com": "농민신문", "aflnews.co.kr": "농수축산신문", "newsam.co.kr": "농기자재신문",
    "wonyesanup.co.kr": "원예산업신문", "youngnong.co.kr": "한국영농신문", "amnews.co.kr": "농축유통신문", "ikpnews.net": "한국농정신문",
    "newsfarm.co.kr": "한국농업신문", "chukkyung.co.kr": "축산경제신문", "kenews.co.kr": "한국농촌경제신문", "nongupin.co.kr": "농업인신문",
    "kamnews.co.kr": "농축산기계신문", "digitalorganic.net": "월간친환경", "farmnmarket.com": "팜앤마켓매거진", "foodnews.co.kr": "식품저널",
    "thinkfood.co.kr": "식품음료신문", "farminsight.net": "팜인사이트", "agemnews.co.kr": "농업경제신문", "rwn.co.kr": "농촌여성신문",
    "sjbnews.com": "새전북신문", "jjn.co.kr": "전북중앙", "jjan.kr": "전북일보", "domin.co.kr": "전북도민일보", "jeonmin.co.kr": "전민일보",
    "jeollailbo.com": "전라일보", "kjdaily.com": "광주매일신문", "namdonews.com": "남도일보", "jnilbo.com": "전남일보", "mdilbo.com": "무등일보",
    "gnnews.co.kr": "경남일보", "gndomin.com": "경남도민신문", "kyongbuk.co.kr": "경북일보", "kbmaeil.com": "경북매일신문", "hidomin.com": "경북도민일보",
    "idaegu.co.kr": "대구신문", "yeongnam.com": "영남일보", "imaeil.com": "매일신문", "busan.com": "부산일보", "kookje.co.kr": "국제신문",
    "inews365.com": "충북일보", "jbnews.com": "중부매일", "ccdailynews.com": "충청일보", "cctimes.kr": "충청타임즈", "cctoday.co.kr": "충청투데이",
    "chungnamilbo.co.kr": "충남일보", "daejonilbo.com": "대전일보", "joongdo.co.kr": "중도일보", "ggilbo.com": "금강일보", "dynews.co.kr": "동양일보",
    "kwnews.co.kr": "강원일보", "kado.net": "강원도민일보", "jejunews.com": "제주일보", "jemin.com": "제민일보", "ihalla.com": "한라일보",
    "incheonilbo.com": "인천일보", "kyeongin.com": "경인일보", "kihoilbo.co.kr": "기호일보", "kgnews.co.kr": "경기신문", "kyeonggi.com": "경기일보",
    "joongboo.com": "중부일보", "jeonmae.co.kr": "전국매일신문", "dkilbo.com": "대경일보", "ksmnews.co.kr": "경상매일신문", "kbsm.net": "경북신문",
    "khan.co.kr": "경향신문", "weekly.khan.co.kr": "주간경향", "donga.com": "동아일보", "chosun.com": "조선일보", "joongang.co.kr": "중앙일보",
    "hani.co.kr": "한겨레", "segye.com": "세계일보", "kmib.co.kr": "국민일보", "seoul.co.kr": "서울신문", "hankookilbo.com": "한국일보", "munhwa.com": "문화일보",
    "hankyung.com": "한국경제", "mk.co.kr": "매일경제", "mt.co.kr": "머니투데이", "etoday.co.kr": "이투데이", "ajunews.com": "아주경제",
    "asiae.co.kr": "아시아경제", "heraldcorp.com": "헤럴드경제", "fnnews.com": "파이낸셜뉴스", "sedaily.com": "서울경제", "naeil.com": "내일신문",
    "newsis.com": "뉴시스", "news1.kr": "뉴스1", "newspim.com": "뉴스핌", "yna.co.kr": "연합뉴스", "nocutnews.co.kr": "노컷뉴스", "dailian.co.kr": "데일리안",
    "pressian.com": "프레시안", "ohmynews.com": "오마이뉴스", "breaknews.com": "브레이크뉴스", "gukjenews.com": "국제뉴스", "thepowernews.co.kr": "더파워",
    "newsworker.co.kr": "뉴스워커", "mhns.co.kr": "더쎈뉴스", "impacton.net": "임팩트온", "esgeconomy.com": "ESG경제", "vegannews.co.kr": "비건뉴스",
    "hansbiz.co.kr": "한스경제", "kfdn.co.kr": "식약일보", "2news.co.kr": "에너지뉴스", "di-focus.com": "디아이포커스", "busynews.net": "비즈니스뉴스",
    "news.kbs.co.kr": "KBS", "kbs.co.kr": "KBS", "imnews.imbc.com": "MBC", "sbs.co.kr": "SBS", "ytn.co.kr": "YTN", "ikbc.co.kr": "kbc광주방송",
    "andongmbc.co.kr": "안동MBC", "news.bbsi.co.kr": "BBS", "bbsi.co.kr": "BBS", "cpbc.co.kr": "CPBC", "news.cpbc.co.kr": "CPBC",
    "rda.go.kr": "농촌진흥청", "korea.kr": "정책브리핑", "v.daum.net": "(다음뉴스)", "n.news.naver.com": "(네이버뉴스)",
    "queen.co.kr": "Queen", "ekn.kr": "에너지경제", "livesnews.com": "라이브뉴스", "newstown.co.kr": "뉴스타운", "goodmorningcc.com": "굿모닝충청",
    "kukinews.com": "쿠키뉴스", "industrynews.co.kr": "인더스트리뉴스", "newdaily.co.kr": "뉴데일리", "mediapen.com": "미디어펜", "edaily.co.kr": "이데일리",
    "moneys.co.kr": "머니S", "newstomato.com": "뉴스토마토", "asiatoday.co.kr": "아시아투데이", "metroseoul.co.kr": "메트로신문", "seoulfn.com": "서울파이낸스",
    "hkbs.co.kr": "환경일보", "greenpostkorea.co.kr": "그린포스트코리아", "newstree.kr": "뉴스트리코리아", "newspenguin.com": "뉴스펭귄",
    "shinailbo.co.kr": "신아일보", "siminilbo.co.kr": "시민일보", "foodicon.co.kr": "푸드아이콘", "wanjunews.com": "완주신문", "e-jbnews.com": "전북연합신문",
    "jeonbukdomin.com": "전북도민일보", "jbnews.co.kr": "전북일보", "jjmaeil.com": "전주매일", "dailycc.net": "데일리충청", "biotimes.co.kr": "바이오타임즈", "farmfarmnews.com": "팜팜뉴스", "knongnews.com": "한국농어촌방송", "agemnews.co.kr": "농업경제신문", "women.nongupin.co.kr": "농촌여성신문", "newsfm.kr": "뉴스FM", "busynews.net": "비즈니스뉴스", "go.seoul.co.kr": "서울신문(보도자료)", "truezin.com": "트루진", "kffnews.com": "한국농수산식품신문", "news.nate.com": "(네이트뉴스)", "gnynews.co.kr": "경남연합신문", "focus1.kr": "포커스원", "jamill.kr": "자밀", "newsin020.com": "뉴스인", "mimint.co.kr": "미민트",
}

def press_from_url(url):
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return ""
    host = re.sub(r"^(www|m|news|www2)\.", "", host)
    for d, p in DOMAIN_PRESS.items():
        if host == d or host.endswith("." + d) or d.endswith(host):
            return p
    return ""

def norm_press(p):
    p = (p or "").strip()
    p = re.sub(r"\s*(언론사 선정|새 창 열림)\s*", "", p)
    p = re.sub(r"\(주\)|㈜", "", p).strip()
    p = re.sub(r"\s+foodnews$", "", p)
    aliases = {"KBS 뉴스": "KBS", "KBS뉴스": "KBS", "kbc": "kbc광주방송", "식품저널 foodnews": "식품저널", "Queen 이코노미": "Queen", "Queen 이코": "Queen",
               "BBS NEWS": "BBS", "BBS NEW": "BBS", "CPBC NEWS": "CPBC", "CPBC NE": "CPBC", "cpbc 가톨릭평화방송": "CPBC", "전북중앙신문": "전북중앙",
               "농기자재신문(주)": "농기자재신문", "월간 친환경": "월간친환경", "농업인신문사": "농업인신문"}
    return aliases.get(p, p)

def classify(press, url=""):
    p = norm_press(press)
    if not p:
        p = press_from_url(url)
    if p in ("농촌진흥청",): return p, "농촌진흥청대표홈페이지"
    if p in ("정책브리핑",): return p, "정책브리핑"
    if p in CENTRAL or p in NEWS_AGENCY: return p, "중앙일간지"
    if p in ("경기일보", "중부일보", "인천일보", "경인일보", "기호일보", "경기신문"): return p, "지방일간지"
    if p in OTHER_DAILY: return p, "기타일간지"
    if p in AGRI or any(p.startswith(a) for a in AGRI if len(a) >= 4): return p, "농업전문지"
    if p in MONTHLY or re.search(r"^(월간|주간)\s*", p) or "매거진" in p: return p, "월간지"
    if p in NOT_TV: return p, "인터넷신문"
    if p in TV_CENTRAL: return p, "지상파(중앙)"
    if p in TV_7 or re.search(r"MBC|KBS", p): return p, "지상파(지방)"
    if p in CABLE_LOCAL or re.search(r"방송$", p): return p, "케이블(지방)"
    if LOCAL_DAILY_HINT.search(p): return p, "지방일간지"
    if p in INTERNET_HINT: return p, "인터넷신문"
    if not p: return "", "미확인"
    return p, "인터넷신문"
