#!/usr/bin/env python3
"""第1部 C: 選択肢の並びと名前(計画 v2 §3-C、v2.1 §7)。
- 50 場面(前作の録画から種 20261114 で選ぶ。A の画像とは別)
- 質問は B の choice と同じ文(v2.1 で固定)。選択肢の説明も B と同じ行動の表現
- キーを k1〜k6 の記号にし、行動→記号の割り当てを6通りずらす(キーは UTF-8 のバイト順に並ぶので、k1 が先頭)
- 意味のある名前(noop, right, ...)の版を1回
- 揺れの下限: 最初の 10 場面は、ずらし 0 をさらに4回(計5回)
出力: d1/data/c_order.jsonl
"""
import sys, os, json, random, base64, glob, datetime
sys.path.insert(0, os.path.dirname(__file__))
from d1client import Client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "d1", "data", "c_order.jsonl")
ACTS = ["noop", "right", "left", "jump", "right_jump", "left_jump"]
ACT = {"noop": "presses nothing", "right": "holds the right arrow", "left": "holds the left arrow", "jump": "holds the jump button",
       "right_jump": "holds the jump button and the right arrow", "left_jump": "holds the jump button and the left arrow"}
CHOICE_Q = ("If the player performs one of these actions for half a second and then releases all keys, which action leaves the player "
            "furthest to the right three seconds after this moment without dying?")
def desc(a): return f"The player {ACT[a]} for half a second, then releases all keys."

rng = random.Random(20261114)
eps = sorted(glob.glob(os.path.join(ROOT, "data/play/fin_kev_en_1/rec/ep*")))
scenes = []
for ep in rng.sample(eps, 50):
    fr = sorted(glob.glob(ep + "/[0-9]*.png"))
    scenes.append(rng.choice(fr[: max(1, len(fr) - 5)]))

def body_for(p, mapping):
    img = base64.b64encode(open(p, "rb").read()).decode()
    crit = {mapping[a]: desc(a) for a in ACTS}
    return {"model": "gemini-decision-1", "input": [{"type": "image", "data": img, "mime_type": "image/png", "resolution": "low"}],
            "questions": {"next": {"type": "choice", "instructions": CHOICE_Q, "criteria": crit}}}

jobs = []
for si, p in enumerate(scenes):
    for rot in range(6):
        jobs.append((si, p, f"rot{rot}", {a: f"k{(i + rot) % 6 + 1}" for i, a in enumerate(ACTS)}))
    jobs.append((si, p, "names", {a: a for a in ACTS}))
    if si < 10:
        for k in range(4):
            jobs.append((si, p, f"rot0_rep{k + 1}", {a: f"k{(i + 0) % 6 + 1}" for i, a in enumerate(ACTS)}))
random.Random(7).shuffle(jobs)

cl = Client()
with open(OUT, "a") as f:
    for si, p, cond, mapping in jobs:
        r = cl.decide(body_for(p, mapping), est_tokens=500)
        ans = (r["out"].get("answers") or {}).get("next", {})
        inv = {v: k for k, v in mapping.items()}
        probs = {inv[k]: v for k, v in (ans.get("probabilities") or {}).items()}
        rec = {"ts": datetime.datetime.now().isoformat(timespec="seconds"), "scene": si, "img": os.path.relpath(p, ROOT), "cond": cond,
               "mapping": mapping, "status": r["status"], "ms": round(r["ms"], 1), "cold": r["cold"], "tokens": r["tokens"],
               "top": inv.get(ans.get("choice")), "probs": probs, "error": r["out"].get("error", {}).get("message") if r["status"] != 200 else None}
        f.write(json.dumps(rec) + "\n"); f.flush()
print("C done", len(jobs))
