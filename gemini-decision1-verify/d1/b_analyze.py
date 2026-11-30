#!/usr/bin/env python3
"""第1部 B の集計(計画 v2.1 §3-B・§7、v2.3 §9)。
主要評価項目: B1 の noul の Brier skill score(基準 = 層 × 行動の死亡率、試走単位の1つ抜き交差検証)、録画の自然な分布で重み付け、
試走単位のブートストラップで 95% 区間。合格 = BSS の区間下限 > 0 かつ ECE(等頻度 15 区間)< 0.05
usage: python3 d1/b_analyze.py
"""
import json, os, random, collections, math

ROOT = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(ROOT, "data")
ACTS = ["noop", "right", "left", "jump", "right_jump", "left_jump"]
TOL = 8
B = 2000

# ---- 正解
lab = collections.defaultdict(dict); meta = {}
for fn in ["b_labels.jsonl", "b_labels_p2.jsonl"]:
    for l in open(os.path.join(D, fn)):
        r = json.loads(l)
        if r.get("error") or r.get("rep", 0) != 0: continue
        lab[(r["id"], r["horizon"])][r["action"]] = r
        meta[r["id"]] = (r["stratum"], f'{r["tag"]}:{r["ep"]}')
main = {sid: L for (sid, h), L in lab.items() if h == "main" and len(L) == 6}
sub = {sid: L for (sid, h), L in lab.items() if h == "sub" and len(L) == 6}
errs = sum(1 for fn in ["b_labels.jsonl", "b_labels_p2.jsonl"] for l in open(os.path.join(D, fn)) if json.loads(l).get("error"))
print(f"正解: 主 {len(main)} 場面、副 {len(sub)} 場面、再生できず飛ばした行 {errs}")

def best_set(L):
    alive = [a for a in ACTS if not L[a]["died"]]
    if not alive: return None
    xm = max(L[a]["x"] for a in alive); return {a for a in alive if L[a]["x"] >= xm - TOL}

# ---- 自然な分布(場面の候補 = 録画の全コマの層の割合)
def natural():
    cnt = collections.Counter()
    for T in ["d1_r0", "d1_g2", "d1_g1"]:
        for l in open(os.path.join(D, "play", T, "episodes.jsonl")):
            F = json.loads(l)["framesLog"]
            for fr in F[16:len(F) - 2]:
                if fr["x"] is None: continue
                s = fr["surf"] if fr["surf"] in ("near", "platform", "far") else ("air" if fr["surf"] is None and fr["dy"] is not None and fr["dy"] > 2 else None)
                if s: cnt[s] += 1
    return cnt
NAT = natural(); tot = sum(NAT.values())
samp = collections.Counter(meta[s][0] for s in main); ns = sum(samp.values())
W = {s: (NAT[s] / tot) / (samp[s] / ns) for s in samp}
print("層の割合 録画/標本:", {s: f"{NAT[s] / tot:.2f}/{samp[s] / ns:.2f}" for s in samp})

# ---- 答え
ask = collections.defaultdict(dict)   # cond -> (sid, rep) -> answers
split = collections.defaultdict(dict)
for l in open(os.path.join(D, "b_ask.jsonl")):
    r = json.loads(l)
    if r["status"] != 200 or not r.get("answers"): continue
    if r["cond"] == "SPLIT": split[r["id"]].update(r["answers"])
    else: ask[r["cond"]][(r["id"], r.get("rep", 0))] = r["answers"]

def p_die(ans, a, cond):
    v = ans.get(f"die_{a}")
    if v is None: return None
    if cond == "FL": return min(1.0, max(0.0, float(v)))
    return v["noul"]
def choice(ans, cond):
    v = ans.get("next")
    if v is None: return None, None
    if cond == "FL": return v, None
    p = v.get("probabilities") or {}; k = max(p, key=p.get); return k, p[k]

# ---- 指標
def ece(pairs, bins=15, w=None):
    """等頻度 ECE。pairs=[(p, y, weight)]"""
    s = sorted(pairs); n = len(s); e = 0; W_ = sum(x[2] for x in s)
    for b in range(bins):
        ch = s[b * n // bins:(b + 1) * n // bins]
        if not ch: continue
        cw = sum(x[2] for x in ch)
        e += cw / W_ * abs(sum(p * w_ for p, _, w_ in ch) / cw - sum(y * w_ for _, y, w_ in ch) / cw)
    return e
def auc(pairs):
    pos = [p for p, y, *_ in pairs if y]; neg = [p for p, y, *_ in pairs if not y]
    if not pos or not neg: return float("nan")
    neg.sort(); import bisect
    return sum(bisect.bisect_left(neg, p) + 0.5 * (bisect.bisect_right(neg, p) - bisect.bisect_left(neg, p)) for p in pos) / (len(pos) * len(neg))

def baseline(sids, horizon=main):
    """層 × 行動の死亡率を、試走単位の1つ抜きで推定"""
    by_ep = collections.defaultdict(list)
    for s in sids: by_ep[meta[s][1]].append(s)
    tot_c = collections.Counter(); tot_n = collections.Counter()
    for s in sids:
        for a in ACTS: tot_c[(meta[s][0], a)] += horizon[s][a]["died"]; tot_n[(meta[s][0], a)] += 1
    out = {}
    for ep, ss in by_ep.items():
        c = tot_c.copy(); n = tot_n.copy()
        for s in ss:
            for a in ACTS: c[(meta[s][0], a)] -= horizon[s][a]["died"]; n[(meta[s][0], a)] -= 1
        for s in ss:
            for a in ACTS:
                k = (meta[s][0], a); out[(s, a)] = (c[k] + 0.5) / (n[k] + 1)   # 0 件の層でも割れないように半件足す
    return out

def rows(cond, sids, horizon=main, rep=0):
    R = []
    for s in sids:
        ans = split.get(s) if cond == "SPLIT" else ask[cond].get((s, rep))
        if not ans: continue
        for a in ACTS:
            p = p_die(ans, a, "FL" if cond == "FL" else "D1")
            if p is None: continue
            R.append((s, a, p, int(horizon[s][a]["died"])))
    return R

def bss_ci(R, base, weighted=True):
    by_ep = collections.defaultdict(list)
    for r in R: by_ep[meta[r[0]][1]].append(r)
    eps = list(by_ep)
    def bss(sel):
        num = den = 0
        for r in sel:
            w = W[meta[r[0]][0]] if weighted else 1
            num += w * (r[2] - r[3]) ** 2; den += w * (base[(r[0], r[1])] - r[3]) ** 2
        return 1 - num / den, num / sum((W[meta[r[0]][0]] if weighted else 1) for r in sel)
    pt, br = bss(R); rng = random.Random(11); xs = []
    for _ in range(B):
        sel = [r for _ in eps for r in by_ep[rng.choice(eps)]]; xs.append(bss(sel)[0])
    xs.sort(); return pt, xs[int(.025 * B)], xs[int(.975 * B)], br

base = baseline(list(main))
print("\n== 主要評価項目(B1 の noul、基準 = 層×行動の死亡率・試走単位の1つ抜き)")
print(f"{'cond':6} {'n':>5} {'BSS(重み)':>10} {'95%区間':>17} {'Brier':>6} {'BSS(重みなし)':>13} {'ECE15(重み)':>11} {'ECE15':>6} {'AUC':>5} {'基準AUC':>7} {'平均p':>5} {'死亡率':>5}")
summary = {}
for cond in ["B1", "B2", "B3", "BT", "FL", "SPLIT"]:
    sids = [s for s in main if (s, 0) in ask[cond]] if cond != "SPLIT" else [s for s in main if s in split]
    R = rows(cond, sids)
    if not R: continue
    pt, lo, hi, br = bss_ci(R, base); pu = bss_ci(R, base, weighted=False)[0]
    e_w = ece([(p, y, W[meta[s][0]]) for s, a, p, y in R]); e_u = ece([(p, y, 1) for s, a, p, y in R])
    ab = auc([(base[(s, a)], y) for s, a, p, y in R])
    summary[cond] = dict(bss=pt, lo=lo, hi=hi, ece=e_w)
    print(f"{cond:6} {len(R):>5} {pt:>10.3f} [{lo:+.3f},{hi:+.3f}] {br:6.3f} {pu:>13.3f} {e_w:>11.3f} {e_u:6.3f} {auc([(p, y) for s, a, p, y in R]):5.3f} {ab:7.3f} {sum(p for *_, p, y in R) / len(R):5.2f} {sum(y for *_, y in R) / len(R):5.2f}")
S = summary.get("B1")
if S: print(f"判定(B1): BSS 下限 {S['lo']:+.3f} {'> 0' if S['lo'] > 0 else '≦ 0'}、ECE {S['ece']:.3f} {'< 0.05' if S['ece'] < .05 else '≧ 0.05'} → {'当たり具合が良い' if S['lo'] > 0 and S['ece'] < .05 else '基準を満たさない'}")

# ECE の区間数の感度と、区間ごとの件数(B1)
R1 = rows("B1", [s for s in main if (s, 0) in ask["B1"]])
print("B1 ECE(重みなし) 区間数の感度:", {b: round(ece([(p, y, 1) for s, a, p, y in R1], b), 3) for b in (5, 10, 15, 20)})
srt = sorted(R1, key=lambda r: r[2]); n = len(srt)
print("B1 信頼度(15区間 平均p→実際):", " ".join(f"{sum(r[2] for r in ch) / len(ch):.2f}→{sum(r[3] for r in ch) / len(ch):.2f}" for ch in [srt[b * n // 15:(b + 1) * n // 15] for b in range(15)]))
print("B1 の p の範囲:", f"{min(r[2] for r in R1):.3f}〜{max(r[2] for r in R1):.3f}", "四分位", [round(sorted(r[2] for r in R1)[int(q * n)], 3) for q in (.25, .5, .75)])

# 層別(死亡 30 件以上かつ試走 10 本以上)
print("\n== 層別(B1)")
for st in ["near", "platform", "air", "far"]:
    Rs = [r for r in R1 if meta[r[0]][0] == st]
    if not Rs: continue
    deaths = sum(r[3] for r in Rs); neps = len({meta[r[0]][1] for r in Rs}); split_sc = sum(1 for s in {r[0] for r in Rs} if 0 < sum(main[s][a]["died"] for a in ACTS) < 6)
    line = f"{st:8} 場面 {len({r[0] for r in Rs}):3} 死亡 {deaths:4}/{len(Rs):4} 試走 {neps:3} 生死が分かれた場面 {split_sc}"
    if deaths >= 30 and neps >= 10:
        br = sum((p - y) ** 2 for s, a, p, y in Rs) / len(Rs); bb = sum((base[(s, a)] - y) ** 2 for s, a, p, y in Rs) / len(Rs)
        line += f"  BSS {1 - br / bb:+.3f} AUC {auc([(p, y) for s, a, p, y in Rs]):.3f}"
    print(line)

# 行動別: 「死にやすい行動を見分けているか」(場面の中での順位)
print("\n== 場面の中で、死ぬ行動に高い p を付けたか(B1、生死が分かれた場面)")
hit = tot_ = 0
for s in {r[0] for r in R1}:
    ans = ask["B1"][(s, 0)]; ys = {a: main[s][a]["died"] for a in ACTS}
    if not (0 < sum(ys.values()) < 6): continue
    for a in ACTS:
        for b in ACTS:
            if ys[a] and not ys[b]:
                tot_ += 1; hit += (p_die(ans, a, "D1") > p_die(ans, b, "D1")) + 0.5 * (p_die(ans, a, "D1") == p_die(ans, b, "D1"))
print(f"場面内 AUC {hit / tot_:.3f}(組 {tot_})")

# ---- choice
print("\n== 次の行動(choice)")
ok_sc = [s for s in main if best_set(main[s])]
chance = sum(len(best_set(main[s])) / 6 for s in ok_sc) / len(ok_sc)
arj = sum("right_jump" in best_set(main[s]) for s in ok_sc) / len(ok_sc)
print(f"評価できる場面 {len(ok_sc)}(全部死ぬ場面 {len(main) - len(ok_sc)} を除く)、偶然 {chance:.3f}、常に right_jump {arj:.3f}")
for cond in ["B1", "B2", "B3", "BT", "FL", "SPLIT"]:
    hits = []; picks = collections.Counter(); cons = []
    for s in ok_sc:
        ans = split.get(s) if cond == "SPLIT" else ask[cond].get((s, 0))
        if not ans: continue
        k, p = choice(ans, "FL" if cond == "FL" else "D1")
        if k is None: continue
        hits.append(int(k in best_set(main[s]))); picks[k] += 1
        pd = {a: p_die(ans, a, "FL" if cond == "FL" else "D1") for a in ACTS}
        if None not in pd.values(): cons.append(int(pd[k] <= min(pd.values()) + 1e-9))
    if hits:
        print(f"{cond:6} n {len(hits):3} 正解率 {sum(hits) / len(hits):.3f}  選んだ行動 {dict(picks.most_common(3))}  選んだ行動の死亡確率が最小 {sum(cons) / max(1, len(cons)):.2f}")

# 人に回す線(B1 の choice): 場面を前半・後半に分け、前半でしきい値を決めて後半で測る
order = [s["id"] for s in json.load(open(os.path.join(D, "b_scenes_shuffled.json")))]
ev = [s for s in order if s in ok_sc and (s, 0) in ask["B1"]]
half = len(ev) // 2; A_, B_ = ev[:half], ev[half:]
def pts(ss): return [(choice(ask["B1"][(s, 0)], "D1")[1], int(choice(ask["B1"][(s, 0)], "D1")[0] in best_set(main[s]))) for s in ss]
pa, pb = pts(A_), pts(B_)
print("\n== 人に回す線(B1 choice、前半で決めて後半で測る)")
for target in (.01, .05, .10, .20):
    th = None
    for t in sorted({p for p, _ in pa}):
        sel = [c for p, c in pa if p >= t]
        if sel and 1 - sum(sel) / len(sel) <= target: th = t; break
    if th is None: print(f"誤り {target:.0%} 以下: 前半でしきい値が決まらない(どこで切っても誤りが多い)"); continue
    sel = [c for p, c in pb if p >= th]
    print(f"誤り {target:.0%} 以下: しきい値 {th:.3f} → 後半で自動化 {len(sel) / len(pb):.2f}、そのときの誤り {1 - sum(sel) / max(1, len(sel)):.2f}")

# 揺れ(JIT): 同じ入力を5回
jit = collections.defaultdict(list)
for (s, rep), ans in ask["B1"].items(): jit[s].append(ans)
d = [max(abs(x[f"die_{a}"]["noul"] - v[0][f"die_{a}"]["noul"]) for x in v for a in ACTS) for s, v in jit.items() if len(v) >= 5]
print(f"\n揺れ: {len(d)} 場面 × 5 回、noul の最大の差 {max(d) if d else 'nan'}")

# 副の正解(60 コマ押し続けて 60 コマで打ち切る)と B1 の答え
Rsub = [(s, a, p_die(ask['B1'][(s, 0)], a, 'D1'), int(sub[s][a]["died"])) for s in sub if (s, 0) in ask["B1"] for a in ACTS]
if Rsub:
    bs = baseline(list(sub), sub)
    print(f"副の正解: n {len(Rsub)} BSS(重みなし) {1 - sum((p - y) ** 2 for s, a, p, y in Rsub) / sum((bs[(s, a)] - y) ** 2 for s, a, p, y in Rsub):+.3f} AUC {auc([(p, y) for s, a, p, y in Rsub]):.3f}")
