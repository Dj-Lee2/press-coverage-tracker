import requests, re, time
from bs4 import BeautifulSoup
from naver_news import H
def daum(q, pages=3):
    items=[]
    for p in range(1,pages+1):
        r = requests.get("https://search.daum.net/search", params={"w":"news","q":q,"sort":"recency","sd":"20260101000000","ed":"20260831235959","period":"u","p":str(p),"cluster":"n"}, headers=H, timeout=20)
        s = BeautifulSoup(r.text,"html.parser")
        n=0
        for a in s.select('a[href*="v.daum.net/v/"]'):
            t = a.get_text(" ",strip=True)
            if not t or len(t)<8: continue
            url = a["href"]
            if url in {x["url"] for x in items}: continue
            # container for press/desc
            c=a
            for _ in range(6):
                c=c.parent
                if c is None: break
                if c.select_one(".txt_info, .info_news, .tit_item, .desc_news, .item-contents"): break
            press = ""
            for el in (c.select(".txt_info, .tit_item, .item-title, .name_txt") if c else []):
                tx=el.get_text(" ",strip=True)
                if tx and not re.search(r"\d{4}\.\d{2}\.\d{2}", tx) and len(tx)<25: press=tx; break
            desc = c.select_one(".desc_news, .conts-desc, .item-contents p") if c else None
            m = re.search(r"/v/(\d{8})", url)
            items.append({"title":t,"url":url,"press":press,"date":(m.group(1)[:4]+"."+m.group(1)[4:6]+"."+m.group(1)[6:8]+".") if m else "","naver":"","desc":desc.get_text(" ",strip=True)[:200] if desc else "","query":"daum:"+q})
            n+=1
        if n==0: break
        time.sleep(0.5)
    return items
