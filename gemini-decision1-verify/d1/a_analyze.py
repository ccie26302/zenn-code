"""A: latency analysis (PLAN.md §A, criteria in §7: median <= 250 ms; q100/q1 median ratio < 1.2)."""
import json, statistics as st, collections, random
rows = [json.loads(l) for l in open("data/a_latency.jsonl") if json.loads(l)["block"] != "smoke"]
ok = [r for r in rows if r["status"] == 200 and not r["cold"] and r["waited"] == 0]   # M0-4: first call after a wait is excluded
out = []
def P(s=""): print(s); out.append(s)
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))]
P(f"rows {len(rows)}  non-200 {sum(r['status'] != 200 for r in rows)}  excluded cold/waited {len(rows) - len(ok) - sum(r['status'] != 200 for r in rows)}")
by = collections.defaultdict(list)
for r in ok: by[r["cond"]].append(r)
P(f"{'cond':16}{'n':>4}{'med':>7}{'p90':>7}{'p99':>7}{'max':>7}{'tokens':>8}{'<=250ms':>9}  verdict(median<=250)")
for c in sorted(by):
    ms = [r["ms"] for r in by[c]]
    P(f"{c:16}{len(ms):4}{st.median(ms):7.0f}{q(ms,.9):7.0f}{q(ms,.99):7.0f}{max(ms):7.0f}{st.median(r['tokens'] for r in by[c]):8.0f}{sum(m<=250 for m in ms):9}  {'pass' if st.median(ms) <= 250 else 'FAIL'}")
a = [r["ms"] for r in by["A2_q100"]]; b = [r["ms"] for r in by["A1_img_low"]]
rng = random.Random(1)
rs = sorted(st.median([rng.choice(a) for _ in a]) / st.median([rng.choice(b) for _ in b]) for _ in range(5000))
P(f"\nq100/q1 median ratio {st.median(a)/st.median(b):.2f} [{rs[125]:.2f}, {rs[4875]:.2f}]  criterion < 1.2 -> {'pass' if st.median(a)/st.median(b) < 1.2 else 'FAIL'}")
P("\nper block (A1_img_low median ms)")
for blk in sorted({r["block"] for r in ok}):
    v = [r["ms"] for r in ok if r["block"] == blk and r["cond"] == "A1_img_low"]
    P(f"{blk} {min(r['ts'] for r in ok if r['block']==blk)[:16]} {st.median(v):.0f}")
allms = [r["ms"] for r in ok]
P(f"\nall conds: share > 2s {sum(m > 2000 for m in allms)}/{len(allms)}, > 5s {sum(m > 5000 for m in allms)}/{len(allms)}")
open("data/a_results.txt", "w").write("\n".join(out) + "\n")
