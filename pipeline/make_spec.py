"""config → naver_scroll용 spec(json) 생성. 사용: python make_spec.py [config.json] [spec_scroll.json]"""
import json, sys
import pipecfg
sys.stdout.reconfigure(encoding="utf-8")
cfg = pipecfg.load(sys.argv[1] if len(sys.argv) > 1 else None)
out = sys.argv[2] if len(sys.argv) > 2 else "spec_scroll.json"
wins = pipecfg.window_chunks(cfg, cfg.get("scroll", {}).get("window_months", 3), sep=".")
mx = cfg.get("scroll", {}).get("max_per_run", 700)
spec = [{"key": f"{q.replace(chr(34), '')}_{i+1}", "queries": [q], "ds": a, "de": b, "pat": "", "max": mx}
        for q in cfg["queries"]["naver_scroll"] for i, (a, b) in enumerate(wins)]
json.dump(spec, open(out, "w", encoding="utf-8"), ensure_ascii=False)
print(f"{out}: {len(spec)} runs ({len(cfg['queries']['naver_scroll'])} queries x {len(wins)} windows)")
print("실행:", f"python naver_scroll.py {out} pool_scroll.json  (오래 걸리면 spec을 나눠 2~3개 프로세스 병렬)")
