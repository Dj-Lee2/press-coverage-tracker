import json, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from googlenewsdecoder import gnewsdecoder
sys.stdout.reconfigure(encoding="utf-8")
import os
vals = json.load(open("pool_gnews.json" if os.path.exists("pool_gnews.json") else "pool_gnews_raw.json", encoding="utf-8"))
todo = [v for v in vals if not v.get("url")]
print("to decode:", len(todo), flush=True)
def dec(v):
    for attempt in range(3):
        try:
            d = gnewsdecoder(v["glink"], interval=0)
            if d.get("status"):
                v["url"] = d.get("decoded_url", ""); return True
        except Exception:
            pass
        time.sleep(1 + attempt)
    return False
done = 0
with ThreadPoolExecutor(max_workers=16) as ex:
    futs = [ex.submit(dec, v) for v in todo]
    for f in as_completed(futs):
        done += 1
        if done % 100 == 0:
            print(f"decoded {done}/{len(todo)}", flush=True)
            json.dump(vals, open("pool_gnews.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(vals, open("pool_gnews.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DONE gnews", len(vals), "decoded", sum(1 for v in vals if v.get("url")), flush=True)
