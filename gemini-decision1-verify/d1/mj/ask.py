#!/usr/bin/env python3
"""対照課題(麻雀牌の読み取り)を Decision 1 と Flash-Lite に聞く。
1回の呼び出し = 1枚の画面に対して: 14問の choice(左から k 枚目は34種のどれか) + 6問の noul(この牌が1枚以上あるか、3つは有り・3つは無し)
条件: MLOW / MMED / MHIGH(Decision 1、画像の解像度) / FLLOW / FLHIGH(Flash-Lite、構造化出力、思考は最小)
usage: python3 d1/mj/ask.py <IMGDIR> <OUT_JSONL> <conds> [n_hands]
"""
import sys, os, json, base64, time, datetime, random, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("D1_TPM", "12000")   # 計画 v2.5: M は 12k TPM(B と分け合う)。d1client の読み込みより前に決める
os.environ.setdefault("D1_RPM", "60")
from d1client import Client, _KEY

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOCK = os.path.join(ROOT, "d1", "data", ".api_busy_A")
SUIT = {"m": ("Characters", "a black numeral above the red character 萬"), "p": ("Circles", "{n} circle(s)"), "s": ("Bamboo", "{n} green stick(s)")}
NUM = ["One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"]
HON = {"E": "East wind (東)", "S": "South wind (南)", "W": "West wind (西)", "N": "North wind (北)",
       "P": "White dragon (a blank tile with only a thin frame)", "F": "Green dragon (發)", "C": "Red dragon (中)"}
def name(t):
    if t in HON: return HON[t]
    n, s = int(t[0]), t[1]; nm, look = SUIT[s]
    if t == "1s": look = "one thick green stick with a red dot"
    return f"{NUM[n-1]} of {nm} ({look.format(n=n)})"
TILES = [f"{n}{s}" for s in "mps" for n in range(1, 10)] + list(HON)
def ctx(n): return f"This is a picture of {n} mahjong tiles lying in one row on a green table."
CTX = ctx(14)
def pos_q(k, n=14): return {"type": "choice", "instructions": f"{ctx(n)} Which tile is tile number {k} counting from the left?", "criteria": {t: name(t) for t in TILES}}
def has_q(t, n=14): return {"type": "noul", "instructions": f"{ctx(n)} Does the row contain at least one {name(t)} tile?"}
def has_targets(h):
    r = random.Random(h["id"]); present = sorted(set(h["tiles"])); absent = [t for t in TILES if t not in present]
    k = 3 if len(h["tiles"]) == 14 else 2   # v2.7: 5枚の画面では有り2・無し2
    ts = r.sample(present, k) + r.sample(absent, k); r.shuffle(ts); return ts   # 有り3・無し3を混ぜる(v2.6)
def questions(h):
    n = len(h["tiles"])
    q = {f"pos_{k:02d}": pos_q(k, n) for k in range(1, n + 1)}
    for t in has_targets(h): q[f"has_{t}"] = has_q(t, n)
    return q

def flash(path, h, res, has_only=False):
    n = len(h["tiles"])
    pos = {} if has_only else {f"pos_{k:02d}": {"type": "STRING", "enum": TILES} for k in range(1, n + 1)}
    schema = {"type": "OBJECT", "properties": {**pos, **{f"has_{t}": {"type": "NUMBER"} for t in has_targets(h)}}, "required": list(pos) + [f"has_{t}" for t in has_targets(h)]}
    legend = "\n".join(f"{t}: {name(t)}" for t in TILES)
    prompt = (f"{ctx(n)}\nTile codes:\n{legend}\n" + ("" if has_only else f"For pos_01..pos_{n:02d} give the code of each tile, counting from the left. ") +
              "For each has_<code>, give the probability (0 to 1) that the row contains at least one tile with that code.")
    body = {"contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": "image/png", "data": base64.b64encode(open(path, "rb").read()).decode()}}, {"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema, "thinkingConfig": {"thinkingLevel": "minimal"},
                                 "mediaResolution": {"low": "MEDIA_RESOLUTION_LOW", "high": "MEDIA_RESOLUTION_HIGH"}[res]}}
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent", data=json.dumps(body).encode(),
                                 headers={"x-goog-api-key": _KEY, "Content-Type": "application/json"}, method="POST")
    t0 = time.perf_counter()
    for retry in range(6):
        try:
            out = json.loads(urllib.request.urlopen(req, timeout=60).read()); break
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(min(60, 2 ** (retry + 1))); continue
            return {"status": e.code, "error": e.read().decode()[:300], "ms": (time.perf_counter() - t0) * 1000}
        except OSError as e:
            return {"status": 0, "error": repr(e)[:300], "ms": (time.perf_counter() - t0) * 1000}
    else:
        return {"status": 429, "error": "retries exhausted", "ms": (time.perf_counter() - t0) * 1000}
    ms = (time.perf_counter() - t0) * 1000
    try: ans = json.loads(out["candidates"][0]["content"]["parts"][-1]["text"])
    except Exception as e: return {"status": 200, "ms": ms, "error": "parse: " + repr(e)[:200], "usage": out.get("usageMetadata")}
    return {"status": 200, "ms": ms, "answers": ans, "usage": out.get("usageMetadata")}

if __name__ == "__main__":
    IMGDIR, OUTP, conds = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
    hands = json.load(open(f"{IMGDIR}/hands.json"))[: int(sys.argv[4]) if len(sys.argv) > 4 else None]
    done = set()
    if os.path.exists(OUTP):
        for l in open(OUTP):   # 成功した行だけを済みとする(失敗は取り直す。v2.6)
            r = json.loads(l)
            if r.get("status") == 200 and r.get("answers"): done.add((r["id"], r["cond"]))
    cl = Client()
    with open(OUTP, "a") as f:
        for h in hands:
            path = f"{IMGDIR}/{h['id']}.png"
            for c in conds:
                if (h["id"], c) in done: continue
                while os.path.exists(LOCK): time.sleep(5)
                if c.startswith("M"):
                    res = {"MLOW": "low", "MMED": "medium", "MHIGH": "high"}[c]
                    body = {"model": "gemini-decision-1", "input": [{"type": "image", "data": base64.b64encode(open(path, "rb").read()).decode(), "mime_type": "image/png", "resolution": res}],
                            "questions": questions(h)}
                    r = cl.decide(body, est_tokens=int({"low": 10000, "medium": 10500, "high": 11000}[res] * len(h["tiles"]) / 14) + 300)
                    rec = {"status": r["status"], "ms": round(r["ms"], 1), "cold": r["cold"], "tokens": r["tokens"], "answers": r["out"].get("answers"),
                           "usage": r["out"].get("usage"), "error": r["out"].get("error", {}).get("message") if r["status"] != 200 else None}
                else:
                    rec = flash(path, h, {"FLLOW": "low", "FLHIGH": "high", "FLHAS": "low"}[c], has_only=(c == "FLHAS"))
                f.write(json.dumps({"ts": datetime.datetime.now().isoformat(timespec="seconds"), "id": h["id"], "cond": c, "truth": h["tiles"], **rec}) + "\n"); f.flush()
            print("hand", h["id"], flush=True)
