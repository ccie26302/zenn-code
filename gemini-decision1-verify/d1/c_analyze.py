"""C: choice-key renaming / position effect (PLAN §C)."""
import json, collections, itertools
rows = [json.loads(l) for l in open("data/c_order.jsonl") if json.loads(l)["status"] == 200]
by = collections.defaultdict(dict)
for r in rows: by[r["scene"]][r["cond"]] = r
out = []
def P(s=""): print(s); out.append(s)
rots = [f"rot{i}" for i in range(6)]
sc = [s for s in by if all(c in by[s] for c in rots)]
P(f"scenes with all 6 rotations: {len(sc)}")
# pairwise disagreement of top-1 across rotations
dis = [by[s][a]["top"] != by[s][b]["top"] for s in sc for a, b in itertools.combinations(rots, 2)]
P(f"pairwise top-1 disagreement across rotations: {sum(dis)}/{len(dis)} = {sum(dis)/len(dis):.3f}")
anychg = [len({by[s][c]["top"] for c in rots}) > 1 for s in sc]
P(f"scenes where top-1 is not the same under all 6 rotations: {sum(anychg)}/{len(sc)}")
# names vs symbol rot0
nm = [s for s in sc if "names" in by[s]]
P(f"names vs rot0 top-1 differs: {sum(by[s]['names']['top'] != by[s]['rot0']['top'] for s in nm)}/{len(nm)}")
P(f"names top-1 dist {dict(collections.Counter(by[s]['names']['top'] for s in nm))}")
P(f"rot0 top-1 dist {dict(collections.Counter(by[s]['rot0']['top'] for s in nm))}")
# by margin (names version margin)
def margin(r): p = sorted(r["probs"].values(), reverse=True); return p[0] - p[1]
for lo, hi in [(0, .1), (.1, .3), (.3, 1.01)]:
    ss = [s for s in sc if lo <= margin(by[s]["rot0"]) < hi]
    d = [by[s][a]["top"] != by[s][b]["top"] for s in ss for a, b in itertools.combinations(rots, 2)]
    P(f"rot0 margin [{lo},{hi}): scenes {len(ss)} pairwise disagreement {sum(d)}/{len(d)}")
# repeat jitter (rot0 reps)
reps = [c for c in {r["cond"] for r in rows} if c.startswith("rot0_rep")]
jit = [by[s][c]["top"] != by[s]["rot0"]["top"] for s in by for c in reps if c in by[s] and "rot0" in by[s]]
mx = max(abs(by[s][c]["probs"][k] - by[s]["rot0"]["probs"][k]) for s in by for c in reps if c in by[s] and "rot0" in by[s] for k in by[s][c]["probs"])
P(f"repeat jitter: top-1 changed {sum(jit)}/{len(jit)}, max |dp| {mx:.2e}")
# position effect: mean prob by key position
pos = collections.defaultdict(list)
for s in sc:
    for c in rots:
        r = by[s][c]
        for act, key in r["mapping"].items(): pos[key].append(r["probs"][act])
P("mean prob by key slot: " + " ".join(f"{k}:{sum(v)/len(v):.3f}" for k, v in sorted(pos.items())))
open("data/c_results.txt", "w").write("\n".join(out) + "\n")
