#!/usr/bin/env python3
"""第2部(人生オワタ2を遊ばせる)の集計。PLAN.md §4・§7・§10。
主要: 向こう岸に渡れた回数 G2 対 R2(同じ種の対で正確な McNemar 検定)。
副次(事前): 足場に乗れた割合、最高 x。事後(v2.4): C_rj との比較。
usage: python3 d1/p2_analyze.py   → d1/data/p2_results.txt にも書く
"""
import json, os, statistics as st, collections, math, io, sys

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "data", "play")
CONDS = [("d1_g1", "G1 画面1枚"), ("d1_g2", "G2 直前の3コマ"), ("d1_g3", "G3 判定の札付き"), ("d1_g2_0", "G2-0 G2で遅れ0"),
         ("d1_r0", "R0 ルール 遅れ0"), ("d1_r1", "R1 ルール+G1の遅れ"), ("d1_r2", "R2 ルール+G2の遅れ"), ("d1_r3", "R3 ルール+G3の遅れ"),
         ("d1_c_rj", "C_rj 右ジャンプの繰り返し(事後)")]
FRAME_MS = 1000 / 60

def load(tag):
    return {r["ep"]: r for r in (json.loads(l) for l in open(os.path.join(P, tag, "episodes.jsonl")))}

def binom_cdf(k, n, p):
    return sum(math.comb(n, i) * p**i * (1 - p)**(n - i) for i in range(0, k + 1))

def cp(k, n, a=0.05):
    def solve(f):
        lo, hi = 0.0, 1.0
        for _ in range(60):
            m = (lo + hi) / 2
            if f(m): lo = m
            else: hi = m
        return (lo + hi) / 2
    lo = 0.0 if k == 0 else solve(lambda p: 1 - binom_cdf(k - 1, n, p) < a / 2)
    hi = 1.0 if k == n else solve(lambda p: binom_cdf(k, n, p) > a / 2)
    return lo, hi

def mcnemar(b, c):
    n = b + c
    if n == 0: return 1.0
    return min(1.0, 2 * binom_cdf(min(b, c), n, 0.5))

def pct(xs, q):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(q * len(xs)))]

out = io.StringIO()
def pr(*a): print(*a); print(*a, file=out)

D = {t: load(t) for t, _ in CONDS}

pr("== 条件ごと ==")
pr(f"{'cond':8} {'n':>3} {'向こう岸':>8} {'95%CI':>14} {'足場':>5} {'時間切れ':>6} {'最高x中央':>8} {'判断':>5} {'遅れ中央(コマ)':>12} {'p90':>4} {'API中央ms':>9}  操作の内訳")
for t, name in CONDS:
    rs = list(D[t].values()); n = len(rs)
    cr = sum(r["crossed"] for r in rs); pl = sum(r["platform"] for r in rs)
    to = sum(r["outcome"] == "timeout" for r in rs)
    lo, hi = cp(cr, n)
    dec = [d for r in rs for d in r["decisionsLog"]]
    lags = [d["lagFrames"] for d in dec]
    ms = [d["modelMs"] for d in dec if d["modelMs"]]
    acts = collections.Counter(d["a"] for d in dec)
    pr(f"{t[3:]:8} {n:>3} {cr:>4}/{n:<3} [{lo:.3f},{hi:.3f}] {pl:>2}/{n:<2} {to:>4} {st.median(r['maxX'] for r in rs):>8} {len(dec):>5} {st.median(lags):>12} {pct(lags, .9):>4} {st.median(ms) if ms else '-':>9}  {dict(acts.most_common())}")
pr("  (右端に着いた試走は全条件で0。G/R の遅れは判断ごとに、G は画面の取得+API(G3 は目と予測も)、R は同じ種の G の遅れの列)")

def paired(a, b, key, eps=None):
    A, B = D[a], D[b]; eps = eps or sorted(set(A) & set(B))
    both = sum(A[e][key] and B[e][key] for e in eps); a_only = sum(A[e][key] and not B[e][key] for e in eps)
    b_only = sum(B[e][key] and not A[e][key] for e in eps); none = len(eps) - both - a_only - b_only
    return len(eps), both, a_only, b_only, none, mcnemar(a_only, b_only)

pr("\n== 主要評価項目(事前): 向こう岸 G2 対 R2、同じ種の対 ==")
n, both, ao, bo, no, p = paired("d1_g2", "d1_r2", "crossed")
pr(f"n={n} 両方={both} G2だけ={ao} R2だけ={bo} どちらも渡れず={no}  正確なMcNemar p={p:.3f}")
pr("判定: " + ("G2 が R2 を上回った" if p < 0.05 and ao > bo else "G2 が R2 を上回ったとは言えない(差は検定で見えない)"))

pr("\n== 副次(事前): 足場に乗れた G2 対 R2 ==")
n, both, ao, bo, no, p = paired("d1_g2", "d1_r2", "platform")
pr(f"n={n} 両方={both} G2だけ={ao} R2だけ={bo} どちらも={no}  正確なMcNemar p={p:.5f}")
g2, r2 = D["d1_g2"], D["d1_r2"]
dx = [g2[e]["maxX"] - r2[e]["maxX"] for e in sorted(g2)]
pos = sum(d > 0 for d in dx); neg = sum(d < 0 for d in dx)
pr(f"最高x 中央値 G2 {st.median(r['maxX'] for r in g2.values())} / R2 {st.median(r['maxX'] for r in r2.values())}  対の差の中央値 {st.median(dx)}  G2が先={pos} R2が先={neg} 同じ={len(dx)-pos-neg}  符号検定 p={mcnemar(pos, neg):.5f}")

pr("\n== 副次(記述): G1 対 R1、G3 対 R3(各20回、同じ種) ==")
for a, b in [("d1_g1", "d1_r1"), ("d1_g3", "d1_r3")]:
    for key in ["crossed", "platform"]:
        n, both, ao, bo, no, p = paired(a, b, key)
        pr(f"{a[3:]} 対 {b[3:]} {key:8}: {a[3:]}={both+ao}/{n} {b[3:]}={both+bo}/{n}  McNemar p={p:.3f}")

pr("\n== 事後(v2.4): 右ジャンプの繰り返し C_rj との比較(同じ試走番号) ==")
for a in ["d1_g2", "d1_g1", "d1_g2_0"]:
    for key in ["crossed", "platform"]:
        n, both, ao, bo, no, p = paired(a, "d1_c_rj", key)
        pr(f"{a[3:]:5} 対 C_rj {key:8}: {a[3:]}={both+ao}/{n} C_rj={both+bo}/{n}  {a[3:]}だけ={ao} C_rjだけ={bo}  McNemar p={p:.4f}")
g0, c = D["d1_g2_0"], D["d1_c_rj"]
same = sum(g0[e]["crossed"] == c[e]["crossed"] and g0[e]["platform"] == c[e]["platform"] for e in g0)
pr(f"G2-0 と C_rj で、向こう岸・足場の結果がそろった試走: {same}/{len(g0)}")
rj = sum(d["a"] == "right_jump" for r in g0.values() for d in r["decisionsLog"]); nd = sum(len(r["decisionsLog"]) for r in g0.values())
pr(f"G2-0 の判断のうち right_jump: {rj}/{nd}")

pr("\n== 事後: C_rj が渡れる開始のずらし(0〜119コマ) ==")
win = sorted(r["jitter"] for r in c.values() if r["crossed"])
pr(f"C_rj が渡れた開始のずらし(コマ): {win}  (渡れたのは {min(win)}〜{max(win)} の範囲だけ)")

pr("\n== 事後: G2 が足場に乗ったあと、渡れたかどうかと「足場の上で次の判断が届いたか」 ==")
tab = collections.Counter()
for r in g2.values():
    if not r["platform"]: continue
    onp = [f["f"] for f in r["framesLog"] if f["surf"] == "platform"]
    ready = [d["frame"] + d["lagFrames"] for d in r["decisionsLog"]]
    upd = any(onp[0] <= t <= onp[-1] + 1 for t in ready)
    tab[(upd, r["crossed"])] += 1
    pr(f"  ep{r['ep']:>2}: 足場 {onp[0]}〜{onp[-1]}コマ目  判断が届いたコマ {ready}  足場の上で届いた={upd}  渡れた={r['crossed']}  死んだ位置 x={r['deathAt']['x']}")
pr(f"足場の上で判断が届いた: 渡れた {tab[(True, True)]} / 渡れず {tab[(True, False)]}   届かなかった: 渡れた {tab[(False, True)]} / 渡れず {tab[(False, False)]}")
first = [r["decisionsLog"][0]["lagFrames"] for r in g2.values()]
pr(f"G2 の最初の判断が返るまでのコマ(その間は何も押さない): 中央値 {st.median(first)} 範囲 {min(first)}〜{max(first)}")

pr("\n== 遅れの効果(記述、計画 v2.1 の G2-0): G2 対 G2-0、同じ試走番号0〜19 ==")
for key in ["crossed", "platform"]:
    n, both, ao, bo, no, p = paired("d1_g2", "d1_g2_0", key)
    pr(f"{key:8}: G2={both+ao}/{n} G2-0={both+bo}/{n}  G2だけ={ao} G2-0だけ={bo}  McNemar p={p:.4f}")
nr = [(r["ep"], d["frame"], d["a"], d["surf"], any(f["surf"] == "far" for f in r["framesLog"] if f["f"] <= d["frame"])) for r in g0.values() for d in r["decisionsLog"] if d["a"] != "right_jump"]
pr(f"G2-0 の右ジャンプ以外 {len(nr)} 回: 最も早いのは {min(x[1] for x in nr)} コマ目。すべて渡れた試走の中か: {all(g0[x[0]]['crossed'] for x in nr)}")
p_ok = [g0[e]["decisionsLog"][0]["probs"]["right_jump"] for e in g0 if g0[e]["crossed"]]
p_ng = [g0[e]["decisionsLog"][0]["probs"]["right_jump"] for e in g0 if not g0[e]["crossed"]]
pr(f"G2-0 の最初の判断の右ジャンプの確率: 渡れた回 {min(p_ok):.3f}〜{max(p_ok):.3f} / 渡れなかった回 {min(p_ng):.3f}〜{max(p_ng):.3f}")
gaps = [b["frame"] - a["frame"] for r in g2.values() for a, b in zip(r["decisionsLog"], r["decisionsLog"][1:])]
pr(f"G2 の質問の間隔: 中央値 {st.median(gaps)} コマ(範囲 {min(gaps)}〜{max(gaps)})")
pr(f"G2 の判断をした場所: {dict(collections.Counter(d['surf'] or 'air' for r in g2.values() for d in r['decisionsLog']))}")

def fisher(a, b, c, d):
    n = a + b + c + d; r1 = a + b; c1 = a + c
    def pmf(x): return math.comb(c1, x) * math.comb(n - c1, r1 - x) / math.comb(n, r1)
    p0 = pmf(a); return sum(pmf(x) for x in range(max(0, r1 + c1 - n), min(r1, c1) + 1) if pmf(x) <= p0 + 1e-12)
pr(f"足場の上で届いた/届かなかった × 渡れた/渡れず の Fisher の正確検定(事後): p={fisher(tab[(True, True)], tab[(True, False)], tab[(False, True)], tab[(False, False)]):.3f}")
dxs = sorted((r["deathAt"]["x"], r["deathAt"]["dy"]) for r in g2.values() if r["platform"] and not r["crossed"])
pr(f"G2 で足場に乗れたが渡れなかった12回の、最後に見えた位置(x, 高さ): {dxs}(足場の高さは約70、地面より下はマイナス)")

pr("\n== 事後: 前作とのつなぎ R0(ルール、遅れ0) ==")
r0 = D["d1_r0"]
pr(f"R0: 足場 {sum(r['platform'] for r in r0.values())}/20 向こう岸 {sum(r['crossed'] for r in r0.values())}/20(前作の同じルールは向こう岸 12/20、開始のずれなし・旧コマ送り)")
pr("R0 の死んだ位置: " + str(collections.Counter((r['deathAt']['x'] if r['deathAt'] else None) for r in r0.values()).most_common(6)))

pr("\n== 事後: Decision 1 の確率(G1/G2 の right_jump) ==")
for t in ["d1_g1", "d1_g2"]:
    p = [d["probs"]["right_jump"] for r in D[t].values() for d in r["decisionsLog"] if d.get("probs")]
    pr(f"{t[3:]}: right_jump の確率 中央値 {st.median(p):.3f} 範囲 {min(p):.3f}〜{max(p):.3f}  n={len(p)}")
tok = [d["tokens"] for t in ["d1_g1", "d1_g2", "d1_g3", "d1_g2_0"] for r in D[t].values() for d in r["decisionsLog"] if d.get("tokens")]
pr(f"G 全体の呼び出し {len(tok)} 回、1回のトークン中央値 {st.median(tok)}、合計 {sum(tok)}")
for t in ["d1_g1", "d1_g2", "d1_g3"]:
    ms = [d["modelMs"] + d["shotMs"] for r in D[t].values() for d in r["decisionsLog"]]
    pr(f"{t[3:]}: 画面の取得+API の中央値 {st.median(ms)}ms(約{st.median(ms)/FRAME_MS:.0f}コマ) p90 {pct(ms,.9)}ms")

open(os.path.join(HERE, "data", "p2_results.txt"), "w").write(out.getvalue())
