#!/usr/bin/env python3
"""第1部 A: 応答時間(計画 v2.1 §3-A、§7)。1回の実行 = 1ブロック。各条件を N 回ずつ、順番をシャッフルして流す。
usage: python3 d1/a_latency.py <block_id> [n_a12=10] [n_a3=5]
出力: d1/data/a_latency.jsonl(1行1呼び出し)
"""
import sys, os, json, random, base64, time, glob, datetime
sys.path.insert(0, os.path.dirname(__file__))
from d1client import Client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "d1", "data", "a_latency.jsonl")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
block = sys.argv[1] if len(sys.argv) > 1 else datetime.datetime.now().strftime("%m%d%H%M")
N12 = int(sys.argv[2]) if len(sys.argv) > 2 else 10
N3 = int(sys.argv[3]) if len(sys.argv) > 3 else 5

# 送る画面: 前作の録画から固定の 20 枚(種 20261113)
rng = random.Random(20261113)
frames = sorted(glob.glob(os.path.join(ROOT, "data/play/demo_rules_labeled2_right/rec/ep*/[0-9]*.png")))
IMGS = rng.sample(frames, 20)
def b64(p): return base64.b64encode(open(p, "rb").read()).decode()
IMG_B64 = {p: b64(p) for p in IMGS}
def imgpart(p, res): return {"type": "image", "data": IMG_B64[p], "mime_type": "image/png", "resolution": res}

ACT = {"noop": "presses nothing", "right": "holds the right arrow", "left": "holds the left arrow", "jump": "holds the jump button",
       "right_jump": "holds the jump button and the right arrow", "left_jump": "holds the jump button and the left arrow"}
def q_noul(i): a = list(ACT)[i % 6]; return {"type": "noul", "instructions": f"If the player {ACT[a]} for half a second and then releases all keys, will the player die within three seconds of this moment? (variant {i})"}
def questions(n):
    return {f"q{i:03d}": q_noul(i) for i in range(n)}

# 文字の入力(長さを変える)。意味のある文章を決まった種で作る
WORDS = "the player stands near a pit with a moving platform that slides left and right while spikes wait below and the far ground lies beyond".split()
def text_of(tokens_target):
    r = random.Random(tokens_target)
    n_words = int(tokens_target * 1.0)   # 実測で単語1つ ≒ 1トークン(smoke: 12,000語で 12,113 トークン)
    return " ".join(r.choice(WORDS) for _ in range(n_words))
TEXTS = {k: text_of(k) for k in (100, 1000, 8000, 16000)}

def cond_list():
    c = []
    for _ in range(N12):
        p = rng.choice(IMGS)
        c += [("A1_text", {"input": TEXTS[100], "questions": questions(1)}),
              ("A1_img_low", {"input": [imgpart(p, "low")], "questions": questions(1)}),
              ("A1_img_medium", {"input": [imgpart(p, "medium")], "questions": questions(1)}),
              ("A1_img_high", {"input": [imgpart(p, "high")], "questions": questions(1)}),
              ("A1_img3_low", {"input": [imgpart(q, "low") for q in rng.sample(IMGS, 3)], "questions": questions(1)}),
              ("A2_q7", {"input": [imgpart(p, "low")], "questions": questions(7)}),
              ("A2_q30", {"input": [imgpart(p, "low")], "questions": questions(30)}),
              ("A2_q100", {"input": [imgpart(p, "low")], "questions": questions(100)})]
    for _ in range(N3):
        c += [("A3_1k", {"input": TEXTS[1000], "questions": questions(1)}),
              ("A3_8k", {"input": TEXTS[8000], "questions": questions(1)}),
              ("A3_16k", {"input": TEXTS[16000], "questions": questions(1)})]
    random.Random(hash(block) & 0xffff).shuffle(c)
    return c

cl = Client()
# 他の測定(試走・正解づくり)と無料枠を取り合わないよう、このブロックの間は「使用中」の印を立てる
LOCK = os.path.join(ROOT, "d1", "data", ".api_busy_A")
open(LOCK, "w").write(block)
import atexit
atexit.register(lambda: os.path.exists(LOCK) and os.remove(LOCK))
# 目印(揺れの確認)は B の場面が決まってから。ここではモデルの答えの揺れを見る固定の1問を最初と最後に流す
SENT = {"input": [imgpart(IMGS[0], "low")], "questions": questions(1)}
with open(OUT, "a") as f:
    for i, (name, body) in enumerate([("sentinel", SENT)] + cond_list() + [("sentinel", SENT)]):
        body = {"model": "gemini-decision-1", **body}
        est = {"A3_16k": 16500, "A3_8k": 8300, "A3_1k": 1100, "A2_q100": 5500, "A2_q30": 1800}.get(name, 1000)
        r = cl.decide(body, est_tokens=est)
        ans = (r["out"].get("answers") or {})
        first = next(iter(ans.values()), {}) if ans else {}
        rec = {"block": block, "ts": datetime.datetime.now().isoformat(timespec="seconds"), "i": i, "cond": name, "status": r["status"],
               "ms": round(r["ms"], 1), "cold": r["cold"], "waited": r["waited"], "retries429": r["retries429"], "bytes": r["bytes"],
               "tokens": r["tokens"], "by_modality": (r["out"].get("usage") or {}).get("input_tokens_by_modality"),
               "first_answer": first, "error": r["out"].get("error", {}).get("message") if r["status"] != 200 else None}
        f.write(json.dumps(rec) + "\n"); f.flush()
print("block", block, "done")
