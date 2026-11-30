#!/usr/bin/env python3
"""第1部 B の場面選び(計画 v2.1 §3-B、§7)。R0 の試走から4層(穴の手前・足場の上・空中・向こう岸)で選ぶ。
同じ試走の場面どうしは 16 コマ以上あける。直前3コマの画像のため f>=16。乱数の種 20261115。
usage: python3 d1/b_scenes.py <TAG[,TAG...]> <N_PER_STRATUM> <OUT_JSON>"""
import json, random, sys, os
TAGS, N, OUT = sys.argv[1].split(","), int(sys.argv[2]), sys.argv[3]
ROOT = os.path.dirname(os.path.abspath(__file__))
eps = []
for T in TAGS:
    for l in open(os.path.join(ROOT, "data/play", T, "episodes.jsonl")):
        e = json.loads(l); e["_tag"] = T; eps.append(e)
def stratum(fr):
    if fr["x"] is None: return None
    if fr["surf"] == "near": return "near"
    if fr["surf"] == "platform": return "platform"
    if fr["surf"] == "far": return "far"
    if fr["surf"] is None and fr["dy"] is not None and fr["dy"] > 2: return "air"
    return None
cand = {"near": [], "platform": [], "air": [], "far": []}
for e in eps:
    F = e["framesLog"]
    for fr in F[16:len(F) - 2]:
        s = stratum(fr)
        if s: cand[s].append((e["_tag"], e["ep"], fr["f"]))
rng = random.Random(20261115)
out, used = [], {}
for s in ["near", "platform", "air", "far"]:
    pool = cand[s][:]; rng.shuffle(pool); k = 0
    for tag, ep, f in pool:
        if any(abs(f - g) < 16 for g in used.get((tag, ep), [])): continue
        used.setdefault((tag, ep), []).append(f)
        out.append({"id": f"{s}_{tag}_{ep}_{f}", "tag": tag, "ep": ep, "f": f, "stratum": s}); k += 1
        if k >= N: break
    print(s, "candidates", len(cand[s]), "chosen", k)
json.dump(out, open(OUT, "w"), indent=0)
print("total", len(out))
