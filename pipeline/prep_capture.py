"""후보에 ID 부여, (있다면) 이전 캡처 재사용, 신규 캡처 목록 생성. 출력: shot_items.json, caps2/_results_reused.json"""
import json, os, re, shutil, sys
import pipecfg
sys.stdout.reconfigure(encoding="utf-8")
cfg = pipecfg.load(sys.argv[1] if len(sys.argv) > 1 else None)
cands = json.load(open("candidates_all.json", encoding="utf-8"))


def nu(u):
    u = re.sub(r"^https?://(www\.|m\.)?", "", (u or "").strip())
    u = re.sub(r"[?&](utm_[^&]+|ref=[^&]+|sc=[^&]+|OutUrl=[^&]+|pWise[^&]*)", "", u)
    return u.rstrip("?&/").lower()


old_by_url, old_res = {}, {}
pi, pr = cfg.get("previous_items") or "", cfg.get("previous_results") or ""
if pi and pr and os.path.exists(pi) and os.path.exists(pr):
    old_res = json.load(open(pr, encoding="utf-8"))
    old_by_url = {nu(o["url"]): o["id"] for o in json.load(open(pi, encoding="utf-8"))}
os.makedirs("caps2", exist_ok=True)
new_res, todo, reused = {}, [], 0
for i, c in enumerate(cands, 1):
    cid = f"C{i:04d}"
    c["id"] = cid
    oid = old_by_url.get(nu(c["url"]))
    if oid and oid in old_res and old_res[oid].get("ok"):
        src = old_res[oid].get("file", "")
        if src and os.path.exists(src):
            ext = os.path.splitext(src)[1]
            dst = os.path.join("caps2", f"{cid}{ext}")
            shutil.copyfile(src, dst)
            r = dict(old_res[oid]); r["id"] = cid; r["file"] = dst
            new_res[cid] = r; reused += 1
            continue
    todo.append({"id": cid, "url": c["url"]})
json.dump(cands, open("candidates_all.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(new_res, open("caps2/_results_reused.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(todo, open("shot_items.json", "w", encoding="utf-8"), ensure_ascii=False)
print("candidates:", len(cands), "| reused captures:", reused, "| to capture:", len(todo))
print("실행:", "python shot3.py shot_items.json caps2_r0  (많으면 목록을 2~3분할해 병렬, 전체 동시 페이지 12개 이하)")
