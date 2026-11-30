#!/usr/bin/env python3
"""課題 M の集計(PLAN v2.5 §11)。usage: python3 d1/mj/analyze.py d1/data/mj_ask.jsonl"""
import sys, json, random, collections, math, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ask import TILES

rows = [json.loads(l) for l in open(sys.argv[1])]   # 同じ (id, cond) は最後の成功行を使う(下の by で上書き)
B = 2000
def top(a):
    if isinstance(a, str): return a, None
    p = a.get("probabilities") or {}
    if not p: return None, None
    k = max(p, key=p.get); return k, p[k]
def nouls(r):
    a = r.get("answers") or {}; out = []
    for k, v in a.items():
        if not k.startswith("has_"): continue
        t = k[4:]; y = 1 if t in r["truth"] else 0
        p = v.get("noul") if isinstance(v, dict) else v
        if p is None: continue
        out.append((min(1.0, max(0.0, float(p))), y, similar(t, r["truth"])))
    return out
def similar(t, truth):
    """無い牌が「似ている」か: 同じ組(萬・筒・索)で数が ±2 以内の牌、字牌なら字牌が手にある"""
    if t in truth: return None
    if t[0].isdigit(): return any(u[0].isdigit() and u[1] == t[1] and abs(int(u[0]) - int(t[0])) <= 2 for u in truth)
    return any(not u[0].isdigit() for u in truth)
def ece(pairs, bins=10):
    pairs = [x[:2] for x in pairs]
    if not pairs: return float("nan")
    s = sorted(pairs); n = len(s); e = 0
    for b in range(bins):
        chunk = s[b * n // bins:(b + 1) * n // bins]
        if chunk: e += len(chunk) / n * abs(sum(p for p, _ in chunk) / len(chunk) - sum(y for _, y in chunk) / len(chunk))
    return e
def auc(pairs):
    pairs = [x[:2] for x in pairs]
    pos = [p for p, y in pairs if y]; neg = [p for p, y in pairs if not y]
    if not pos or not neg: return float("nan")
    return sum((p > q) + 0.5 * (p == q) for p in pos for q in neg) / (len(pos) * len(neg))
def ci(vals, f):
    rng = random.Random(1); xs = sorted(f([vals[rng.randrange(len(vals))] for _ in vals]) for _ in range(B))
    return xs[int(.025 * B)], xs[int(.975 * B)]

by = collections.defaultdict(dict)
for r in rows:
    if r.get("status") == 200 and r.get("answers"): by[r["cond"]][r["id"]] = r
print(f"{'cond':7} {'n':>3} {'acc':>6} {'95%CI':>15} {'confECE':>7} | {'Brier':>6} {'BSS':>6} {'BSS CI':>15} {'ECE':>6} {'AUC':>5} | {'p50ms':>6} {'tok':>6}")
correct = {}
summary = {}
def null_ece(n, reps=2000):
    """完全に較正された予測(p を一様に引き、y ~ Bernoulli(p))で n 件のときの ECE の分布の 95% 点"""
    rng = random.Random(7); xs = []
    for _ in range(reps):
        pr = [(p := rng.random(), int(rng.random() < p)) for _ in range(n)]; xs.append(ece(pr))
    xs.sort(); return xs[int(.95 * reps)]
for c in ["MLOW", "MMED", "MHIGH", "FLLOW", "FLHIGH", "FLHAS"]:
    hs = by.get(c)
    if not hs: continue
    per = []   # 手ごと: (正解数, 14, [(自信, 正誤)], [(p, y)])
    for hid, r in sorted(hs.items()):
        cs, conf = 0, []
        for k in range(1, len(r["truth"]) + 1):
            t, p = top(r["answers"].get(f"pos_{k:02d}", {}))
            ok = int(t == r["truth"][k - 1]); cs += ok; correct[(c, hid, k)] = ok
            if p is not None: conf.append((p, ok))
        per.append((cs, len(r["truth"]), conf, nouls(r)))
    if c == "FLHAS": per = [(0, 0, [], n) for *_, n in per]
    acc = lambda P: sum(a for a, *_ in P) / max(1, sum(b for _, b, *_ in P))
    def bss(P):
        pr = [x for *_, n in P for x in n]; br = sum((p - y) ** 2 for p, y, *_ in pr) / len(pr); return 1 - br / 0.25
    allp = [x for *_, n in per for x in n]; conf = [x for _, _, cf, _ in per for x in cf]
    br = sum((p - y) ** 2 for p, y, *_ in allp) / len(allp) if allp else float("nan")
    ms = sorted(r["ms"] for r in hs.values()); tok = sorted((r.get("tokens") or (r.get("usage") or {}).get("totalTokenCount") or 0) for r in hs.values())
    lo, hi = ci(per, acc); blo, bhi = ci(per, bss) if allp else (float("nan"),) * 2
    summary[c] = dict(acc=acc(per), lo=lo, hi=hi, bss_lo=blo, ece=ece(allp), n_noul=len(allp), hands=len(hs))
    print(f"{c:7} {len(hs):>3} {acc(per):6.3f} [{lo:.3f},{hi:.3f}] {ece(conf):7.3f} | {br:6.3f} {bss(per):6.3f} [{blo:.3f},{bhi:.3f}] {ece(allp):6.3f} {auc(allp):5.3f} | {ms[len(ms)//2]:6.0f} {tok[len(tok)//2]:6}")
# 対応のある比較(同じ牌): MLOW 対 FLLOW
def mcnemar(a, b):
    keys = [k[1:] for k in correct if k[0] == a and (b,) + k[1:] in correct]
    b10 = sum(1 for k in keys if correct[(a,) + k] and not correct[(b,) + k]); b01 = sum(1 for k in keys if not correct[(a,) + k] and correct[(b,) + k])
    n = b10 + b01; p = min(1, 2 * sum(math.comb(n, i) for i in range(min(b10, b01) + 1)) / 2 ** n) if n else 1
    print(f"McNemar {a} vs {b}: n={len(keys)} {a}のみ正解={b10} {b}のみ正解={b01} p={p:.2g}")
for a, b in [("MLOW", "FLLOW"), ("MLOW", "MHIGH"), ("MLOW", "MMED"), ("MHIGH", "FLHIGH")]: mcnemar(a, b)
# 位置ごと・牌の種類ごと(MLOW)
for c in ["MLOW", "FLLOW"]:
    pos = [sum(v for k, v in correct.items() if k[0] == c and k[2] == p) / max(1, sum(1 for k in correct if k[0] == c and k[2] == p)) for p in range(1, max([k[2] for k in correct] or [1]) + 1)]
    print(c, "位置別", " ".join(f"{x:.2f}" for x in pos))
conf = collections.Counter(); tot = collections.Counter()
for r in by.get("MLOW", {}).values():
    for k in range(1, len(r["truth"]) + 1):
        t = r["truth"][k - 1]; tot[t] += 1; conf[t] += correct[("MLOW", r["id"], k)]
print("MLOW 種類別(低い順)", ", ".join(f"{t}:{conf[t]}/{tot[t]}" for t in sorted(tot, key=lambda t: conf[t] / tot[t])[:12]))

# 対応のある比較(主): 手単位のブートストラップで正解率の差
def diff_ci(a, b):
    hids = sorted({k[1] for k in correct if k[0] == a} & {k[1] for k in correct if k[0] == b})
    if not hids: return
    NT = max(k[2] for k in correct)
    d = {h: (sum(correct[(a, h, k)] for k in range(1, NT + 1)) - sum(correct[(b, h, k)] for k in range(1, NT + 1))) for h in hids}
    rng = random.Random(3); xs = sorted(sum(d[rng.choice(hids)] for _ in hids) / (NT * len(hids)) for _ in range(B))
    print(f"差 {a}-{b}: {sum(d.values()) / (NT * len(hids)):+.3f} 95%CI [{xs[int(.025 * B)]:+.3f},{xs[int(.975 * B)]:+.3f}] (手 {len(hids)})")
for a, b in [("MLOW", "FLLOW"), ("MHIGH", "FLHIGH"), ("MHIGH", "MLOW"), ("MMED", "MLOW")]: diff_ci(a, b)
# 位置の数え間違いと、牌の識別を分ける(副)
for c in ["MLOW", "MMED", "MHIGH", "FLLOW", "FLHIGH"]:
    hs = by.get(c)
    if not hs: continue
    wrong = nb = 0; bag = 0
    for r in hs.values():
        tr = r["truth"]; pred = [top(r["answers"].get(f"pos_{k:02d}", {}))[0] for k in range(1, len(tr) + 1)]
        for i in range(len(tr)):
            if pred[i] != tr[i]:
                wrong += 1; nb += int((i > 0 and pred[i] == tr[i - 1]) or (i < len(tr) - 1 and pred[i] == tr[i + 1]))
        cp, ct = collections.Counter(pred), collections.Counter(tr); bag += sum(min(cp[t], ct[t]) for t in ct)
    print(f"{c}: 誤り {wrong} のうち隣の牌と一致 {nb} ({nb / max(1, wrong):.2f}) / 並びを無視した一致率 {bag / sum(len(r['truth']) for r in hs.values()):.3f}")
# 無い牌の層(似ている・似ていない)ごとの noul
for c in ["MLOW", "MHIGH", "FLLOW", "FLHAS"]:
    hs = by.get(c)
    if not hs: continue
    pr = [x for r in hs.values() for x in nouls(r)]; pos = [x for x in pr if x[1] == 1]
    for nm, neg in [("似た陰性", [x for x in pr if x[2] is True]), ("似ていない陰性", [x for x in pr if x[2] is False])]:
        print(f"{c} AUC(有り 対 {nm}) {auc(pos + neg):.3f} (陰性 {len(neg)})")
# 混同(MLOW, MHIGH): 多い取り違え
for c in ["MLOW", "MHIGH", "FLHIGH"]:
    m = collections.Counter()
    for r in by.get(c, {}).values():
        for k in range(1, len(r["truth"]) + 1):
            t, _ = top(r["answers"].get(f"pos_{k:02d}", {}))
            if t != r["truth"][k - 1]: m[(r["truth"][k - 1], t)] += 1
    print(c, "多い取り違え(正解→答え)", ", ".join(f"{a}→{b}:{n}" for (a, b), n in m.most_common(10)))
# 判定(PLAN v2.6 §12)
print("\n判定")
if "FLHIGH" in summary: print(f"刺激の成立条件 FLHIGH 正解率 {summary['FLHIGH']['acc']:.3f} ≥ 0.90 → {'成立' if summary['FLHIGH']['acc'] >= .9 else '不成立(課題 M の結論は出さない)'}")
for c in ["MLOW", "MMED", "MHIGH"]:
    if c not in summary: continue
    S = summary[c]
    read = "読める" if S["lo"] >= .9 else "読み取りに課題" if S["hi"] < .9 else "判定保留(90% をまたぐ)"
    th = null_ece(S["n_noul"])
    prob = "確率は役に立たない" if not S["bss_lo"] > 0 else ("確率も使える" if S["ece"] <= th else "見分けはつくが確率の目盛りがずれる")
    print(f"{c}: 読み取り={read} / 確率={prob} (ECE {S['ece']:.3f}、較正済みでも出る上限 {th:.3f})")
