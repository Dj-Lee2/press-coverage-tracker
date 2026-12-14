"""로컬 점검: 시드 저장소 사본에서 최근 1주일만 자동 수집 한 번. 사용: python test_collect.py <상태폴더>"""
import json, os, sys
from datetime import datetime, timedelta
sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import collector, store as S
state = sys.argv[1]
defaults = json.load(open(os.path.join(ROOT, "app", "defaults.json"), encoding="utf-8"))
st = S.Store(state)
n0 = len(st.d["items"])
st.d["collect"] = {"last_end": str((datetime.now(collector.KST) - timedelta(days=1)).date())}
st.d["collect_cfg"] = {"overlap_days": 6}
c = collector.Collector(state, st, os.path.join(ROOT, "pipeline"), sys.executable, defaults,
                        lambda: {"score_table": defaults["score_table"], "context_words": defaults["context_words"][:3], "neg": defaults["neg"]})
c.run_once()
print(json.dumps(c.status(), ensure_ascii=False, indent=1))
print("items", n0, "->", len(st.d["items"]), "| releases", len(st.d["releases"]))
for r in st.d["releases"]:
    print("  ", r["date"], r["title"][:60])
new = [it for it in st.d["items"].values() if it.get("src", "").startswith("자동")]
for it in new[:15]:
    print("  +", it["date"], it["rel"], it["press"], "|", it["group"][:20], "|", it["title"][:50])
