"""Merge capture results from all runs into caps2/, downscale JPEGs for embedding, write caps2/_results_all.json"""
import json, os, glob, shutil, sys
from PIL import Image
sys.stdout.reconfigure(encoding="utf-8")
allres = {}
for f in ["caps2/_results_reused.json", "caps2/_results_partial_ok.json"] + sorted(glob.glob("caps2_r*/_results.json")):
    if os.path.exists(f):
        d = json.load(open(f, encoding="utf-8"))
        for k, v in d.items():
            if v.get("ok") or k not in allres:
                allres[k] = v
ok = [k for k, v in allres.items() if v.get("ok")]
print("results:", len(allres), "ok:", len(ok))
os.makedirs("caps2_small", exist_ok=True)
n = 0
for k in ok:
    v = allres[k]
    src = v.get("file", "")
    if not os.path.exists(src):
        for cand in glob.glob(f"caps2*/{k}.*"):
            src = cand; break
    if not os.path.exists(src):
        v["ok"] = False; v["err"] = "image missing"; continue
    ext = os.path.splitext(src)[1].lower()
    dst = os.path.join("caps2", f"{k}{ext}")
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copyfile(src, dst)
    v["file"] = dst
    # downscale for embedding
    small = os.path.join("caps2_small", f"{k}.jpg")
    if not os.path.exists(small):
        im = Image.open(dst).convert("RGB")
        im.thumbnail((880, 660))
        im.save(small, "JPEG", quality=68, optimize=True)
    n += 1
json.dump(allres, open("caps2/_results_all.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
tot = sum(os.path.getsize(os.path.join("caps2_small", f)) for f in os.listdir("caps2_small"))
print("images ready:", n, "| small total MB:", round(tot / 1e6, 1))
