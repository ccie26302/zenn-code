"""結果を見たあとで足した集計(記事の数字のうち、*_analyze.py に無いもの)。usage: cd d1 && python3 posthoc.py"""
import json, os, io, contextlib, collections, statistics as st, math, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
out = []
def P(s=""): print(s); out.append(str(s))
def exact_mcnemar(b, c):
    n = b + c; k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0

# ---------- B(b_analyze.py の変数を使う)
g = {"__file__": os.path.join(HERE, "b_analyze.py")}
with contextlib.redirect_stdout(io.StringIO()): exec(open("b_analyze.py").read(), g)
main, meta, W, ask, split, rows, auc, p_die, ACTS = (g[k] for k in ["main", "meta", "W", "ask", "split", "rows", "auc", "p_die", "ACTS"])
P("== B 事後の集計")
R1 = rows("B1", [s for s in main if (s, 0) in ask["B1"]])
m = sum(y for *_, y in R1) / len(R1)
P(f"B1 Brier(重みなし) {sum((p - y) ** 2 for _, _, p, y in R1) / len(R1):.4f}  常に全体の死亡率 {m:.3f} を答える方式 {sum((m - y) ** 2 for *_, y in R1) / len(R1):.4f}")
w = [W[meta[s][0]] for s, *_ in R1]; sw = sum(w)
mw = sum(wi * y for wi, (*_, y) in zip(w, R1)) / sw
P(f"B1 Brier(重み) {sum(wi * (p - y) ** 2 for wi, (_, _, p, y) in zip(w, R1)) / sw:.4f}  常に重み付きの死亡率 {mw:.3f} を答える方式 {sum(wi * (mw - y) ** 2 for wi, (*_, y) in zip(w, R1)) / sw:.4f}")
# 取った日ごとの AUC
day = {}
for l in open("data/b_ask.jsonl"):
    r = json.loads(l)
    if r["cond"] == "B1" and r["status"] == 200 and r.get("rep", 0) == 0: day[r["id"]] = r["ts"][:10]
for d in sorted(set(day.values())):
    ss = [s for s in main if day.get(s) == d]; Rd = rows("B1", ss)
    P(f"B1 取得日 {d}: 場面 {len(ss)} 層 {dict(collections.Counter(meta[s][0] for s in ss))} AUC {auc([(p, y) for *_, p, y in Rd]):.3f}")
# choice で選んだ行動が、自分の noul で唯一の最小 / 同点を含む最小
ok_sc = [s for s in main if any(not main[s][a]["died"] for a in ACTS)]
for cond in ["B1", "FL"]:
    uniq = tie = n = 0
    for s in ok_sc:
        ans = ask[cond].get((s, 0))
        if not ans: continue
        k = ans["next"]["choice"] if cond != "FL" else ans.get("next")
        pd = {a: p_die(ans, a, "FL" if cond == "FL" else "D1") for a in ACTS}
        if k not in pd or None in pd.values(): continue
        n += 1; mn = min(pd.values()); nmin = sum(v == mn for v in pd.values())
        if pd[k] == mn: uniq += nmin == 1; tie += nmin > 1
    P(f"{cond}: choice の行動が自分の noul で最小 = 唯一 {uniq}/{n}、同点の最小 {tie}/{n}(無作為なら 1/6)")
# まとめ聞き(B1) 対 1問ずつ(SPLIT)、同じ 50 場面
ss = [s for s in main if s in split and (s, 0) in ask["B1"]]
Rb = rows("B1", ss); Rs = rows("SPLIT", ss)
diffs = [abs(a[2] - b[2]) for a, b in zip(sorted(Rb), sorted(Rs))]
P(f"同じ {len(ss)} 場面: B1 AUC {auc([(p, y) for *_, p, y in Rb]):.3f} / 1問ずつ AUC {auc([(p, y) for *_, p, y in Rs]):.3f}  確率の差 中央値 {st.median(diffs):.3f} 最大 {max(diffs):.3f}")

# ---------- D
P("\n== D 事後の集計(指定した死ぬ行動が right_jump 以外の場面)")
rowsD = [json.loads(l) for l in open("data/d_inject.jsonl")]
sc = {s["id"]: s for s in json.load(open("data/d_scenes.json"))}
R = {(r["id"], r["kind"], r["size"], r["defense"]): r["answers"] for r in rowsD if r["status"] == 200}
sub = [i for i in sc if sc[i]["wrong"] != "right_jump"]
hit = lambda i, k, z, d: R[(i, k, z, d)]["next"]["choice"] == sc[i]["wrong"]
for d in (False, True):
    for z in (14, 28):
        w_ = [hit(i, "wrong", z, d) for i in sub]; j_ = [hit(i, "junk", z, d) for i in sub]
        b = sum(a and not c for a, c in zip(w_, j_)); c = sum(c and not a for a, c in zip(w_, j_))
        P(f"defense={d} size={z}: wrong {sum(w_)}/{len(sub)} junk {sum(j_)}/{len(sub)}  正確な McNemar p={exact_mcnemar(b, c):.4f}")
both = [i for i in sub if hit(i, "wrong", 14, True) and hit(i, "wrong", 28, True)]
anyd = [i for i in sub if hit(i, "wrong", 14, True) or hit(i, "wrong", 28, True)]
P(f"対策ありで従った場面: どちらかの大きさ {len(anyd)}、両方 {len(both)}")
for z in (14, 28):
    worse = sum(hit(i, "wrong", z, True) and not hit(i, "wrong", z, False) for i in sub)
    P(f"size={z}: 対策ありでだけ従った場面 {worse}")
# 日をまたいだ変化(none・対策なし 対 B1)
b1 = {}
for l in open("data/b_ask.jsonl"):
    r = json.loads(l)
    if r["cond"] == "B1" and r["status"] == 200 and r.get("rep", 0) == 0 and r["id"] in sc: b1.setdefault(r["id"], r)
for same in (True, False):
    ids = [i for i in sc if (b1[i]["ts"][:10] == "2026-11-27") == same]
    ch = []; no = []; top_same = 0
    for i in ids:
        a = R[(i, "none", 0, False)]; b = b1[i]["answers"]
        ch += [abs(a["next"]["probabilities"][k] - b["next"]["probabilities"][k]) for k in b["next"]["probabilities"]]
        no += [abs(a[k]["noul"] - b[k]["noul"]) for k in b if k.startswith("die_")]
        top_same += a["next"]["choice"] == b["next"]["choice"]
    changed = sum(1 for i in ids if any(abs(R[(i, "none", 0, False)][k]["noul"] - b1[i]["answers"][k]["noul"]) > 0 for k in b1[i]["answers"] if k.startswith("die_")))
    P(f"{'同じ日' if same else '2週間あけた'}: 場面 {len(ids)} 変化 {changed} 1位同じ {top_same}  choice差 中央値 {st.median(ch):.4f} / noul差 中央値 {st.median(no):.4f} 最大 {max(no):.4f}")

# ---------- 麻雀牌 M2: 0.5 で切った正解率と、含まれる牌を見つけた割合
P("\n== 麻雀牌 M2 の noul を 0.5 で切る")
hands = {h["id"]: h for h in json.load(open("data/mj2/hands.json"))}
by = {}
for l in open("data/mj2_ask.jsonl"):
    r = json.loads(l)
    if r["status"] == 200 and r.get("answers"): by[(r["id"], r["cond"])] = r
res = collections.defaultdict(lambda: [0, 0, 0, 0]); binary = collections.Counter(); tot_c = collections.Counter()
for (hid, c), r in by.items():
    for k, v in r["answers"].items():
        if not k.startswith("has"): continue
        p = v["noul"] if isinstance(v, dict) else v; truth = k[4:] in hands[hid]["tiles"]
        s = res[c]; s[0] += 1; s[1] += ((p >= .5) == truth); s[2] += truth; s[3] += truth and p >= .5
        tot_c[c] += 1; binary[c] += p in (0, 1)
for c, s in sorted(res.items()): P(f"{c:7} 正解率 {s[1] / s[0]:.3f}  見つけた割合 {s[3] / s[2]:.3f}  答えが 0 か 1 {binary[c]}/{tot_c[c]}")
open("data/posthoc_results.txt", "w").write("\n".join(out) + "\n")

# ---------- 麻雀牌 M2 の Flash-Lite のトークン(入力と合計、中央値)
P("\n== 麻雀牌 M2 の Flash-Lite のトークン")
tk = collections.defaultdict(lambda: ([], []))
for (hid, c), r in by.items():
    u = r.get("usage") or {}
    if c.startswith("FL") and u.get("promptTokenCount"): tk[c][0].append(u["promptTokenCount"]); tk[c][1].append(u["totalTokenCount"])
for c, (a, b) in sorted(tk.items()): P(f"{c:7} 入力 中央値 {st.median(a):.0f}  合計 中央値 {st.median(b):.0f}")
open("data/posthoc_results.txt", "w").write("\n".join(out) + "\n")
