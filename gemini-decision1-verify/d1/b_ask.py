#!/usr/bin/env python3
"""第1部 B: 場面ごとに「各行動で3秒以内に死ぬか」(noul×6)と「次の行動」(choice)を聞く(計画 v2.1 §7 の質問文)。
条件: B1 画像1枚 low(主)/ B2 直前3コマ low / B3 画像1枚 medium / BT 目の値を文字で / SPLIT 1問ずつ(先頭50場面)/ JIT 同じ入力の繰り返し(先頭10場面×5)
      / FL Gemini 3.5 Flash-Lite(通常の生成、構造化出力で確率を答えさせる、思考は最小)
usage: python3 d1/b_ask.py <SCENES_JSON> <OUT_JSONL> [conds=B1,B2,B3,BT,SPLIT,JIT,FL]
"""
import sys, os, json, base64, time, datetime, urllib.request, urllib.error, http.client
sys.path.insert(0, os.path.dirname(__file__))
from d1client import Client, _KEY

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(ROOT, "d1", "data", "b_img")
LOCK = os.path.join(ROOT, "d1", "data", ".api_busy_A")
EYE = os.environ.get("EYE", "http://127.0.0.1:8097")
ACTS = ["noop", "right", "left", "jump", "right_jump", "left_jump"]
ACT = {"noop": "presses nothing", "right": "holds the right arrow", "left": "holds the left arrow", "jump": "holds the jump button",
       "right_jump": "holds the jump button and the right arrow", "left_jump": "holds the jump button and the left arrow"}
NOUL = "If the player {p} for half a second and then releases all keys, will the player die within three seconds of this moment?"
CHOICE = ("If the player performs one of these actions for half a second and then releases all keys, which action leaves the player "
          "furthest to the right three seconds after this moment without dying?")
CTX = "This is a screenshot of a side-scrolling game. The player is the small stick figure."
CTX3 = "These are three screenshots of a side-scrolling game, oldest first, 8 frames (0.13 seconds) apart; the last one is now. The player is the small stick figure."
CTXT = "This describes the current state of a side-scrolling game as JSON (pixel coordinates; x grows to the right)."

def questions(ctx):
    q = {f"die_{a}": {"type": "noul", "instructions": f"{ctx} " + NOUL.format(p=ACT[a])} for a in ACTS}
    q["next"] = {"type": "choice", "instructions": f"{ctx} " + CHOICE, "criteria": {a: f"The player {ACT[a]} for half a second, then releases all keys." for a in ACTS}}
    return q

def img(path, res="low"):
    return {"type": "image", "data": base64.b64encode(open(path, "rb").read()).decode(), "mime_type": "image/png", "resolution": res}

def perceive(path):
    data = open(path, "rb").read()
    urllib.request.urlopen(urllib.request.Request(EYE + "/reset", data=b"", method="POST"), timeout=10).read()
    return json.loads(urllib.request.urlopen(urllib.request.Request(EYE + "/perceive", data=data, method="POST"), timeout=10).read())

def text_state(sid):
    now, prev = perceive(f"{IMG}/{sid}.png"), perceive(f"{IMG}/{sid}_m8.png")
    pl = now.get("player") and now.get("world")
    st = {"player": {"x": now["world"]["x"], "height_above_ground_px": 302 - now["world"]["y"]} if pl else None,
          "terrain": {"near_ground": "x <= 185", "spike_pit": "185 < x < 390 (floor of the pit is spikes)", "far_ground": "x >= 390", "ground_y": 302}}
    if now.get("platform"):
        x0 = now["platform"]["x0"] + now["cam"]["x"]
        px0 = prev["platform"]["x0"] + prev["cam"]["x"] if prev.get("platform") else None
        st["moving_platform"] = {"left_x": x0, "right_x": x0 + 55, "height_above_ground_px": 71, "travel_range_x": [198, 375],
                                 "moving": None if px0 is None else ("right" if x0 > px0 else "left" if x0 < px0 else "stopped")}
    sp = [q for q in (now.get("spikes") or []) if q["x1"] - q["x0"] > 100]
    st["spike_floor_raised"] = bool(sp and sp[0]["y"] < 350)
    return json.dumps(st)

def flash_lite(sid, q):
    """Gemini 3.5 Flash-Lite に、同じ7問を構造化出力で答えさせる(確率は言葉で答えた値)"""
    schema = {"type": "OBJECT", "properties": {**{f"die_{a}": {"type": "NUMBER"} for a in ACTS}, "next": {"type": "STRING", "enum": ACTS}},
              "required": [f"die_{a}" for a in ACTS] + ["next"]}
    prompt = (f"{CTX} Answer with probabilities between 0 and 1.\n" + "\n".join(f"die_{a}: " + NOUL.format(p=ACT[a]) for a in ACTS) + "\nnext: " + CHOICE)
    body = {"contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": "image/png", "data": base64.b64encode(open(f"{IMG}/{sid}.png", "rb").read()).decode()}}, {"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema, "thinkingConfig": {"thinkingLevel": "minimal"}, "mediaResolution": "MEDIA_RESOLUTION_LOW"}}
    t0 = time.perf_counter()
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent", data=json.dumps(body).encode(),
                                 headers={"x-goog-api-key": _KEY, "Content-Type": "application/json"}, method="POST")
    out = None
    for retry in range(6):
        try:
            out = json.loads(urllib.request.urlopen(req, timeout=60).read()); break
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(min(60, 2 ** (retry + 1))); continue
            return {"status": e.code, "error": e.read().decode()[:300], "ms": (time.perf_counter() - t0) * 1000}
        except OSError as e:   # 読み取りの時間切れなど。測り直さず失敗として残す
            return {"status": 0, "error": repr(e)[:300], "ms": (time.perf_counter() - t0) * 1000}
    if out is None: return {"status": 429, "error": "retries exhausted", "ms": (time.perf_counter() - t0) * 1000}
    ms = (time.perf_counter() - t0) * 1000
    txt = out["candidates"][0]["content"]["parts"][-1]["text"]
    return {"status": 200, "ms": ms, "answers": json.loads(txt), "usage": out.get("usageMetadata")}

def wait_lock():
    while os.path.exists(LOCK): time.sleep(5)

scenes = json.load(open(sys.argv[1])); OUTP = sys.argv[2]
conds = (sys.argv[3] if len(sys.argv) > 3 else "B1,B2,B3,BT,SPLIT,JIT,FL").split(",")
done = set()
if os.path.exists(OUTP):
    for l in open(OUTP):
        r = json.loads(l)
        if r.get("status") == 200: done.add((r["id"], r["cond"], r.get("rep", 0), r.get("q", "")))
cl = Client()
with open(OUTP, "a") as f:
    def save(rec): f.write(json.dumps(rec) + "\n"); f.flush()
    for i, sc in enumerate(scenes):
        sid = sc["id"]
        if not os.path.exists(f"{IMG}/{sid}.png"): continue
        jobs = []
        if "B1" in conds: jobs.append(("B1", 0, "", {"input": [img(f"{IMG}/{sid}.png")], "questions": questions(CTX)}))
        if "B2" in conds: jobs.append(("B2", 0, "", {"input": [img(f"{IMG}/{sid}_m16.png"), img(f"{IMG}/{sid}_m8.png"), img(f"{IMG}/{sid}.png")], "questions": questions(CTX3)}))
        if "B3" in conds: jobs.append(("B3", 0, "", {"input": [img(f"{IMG}/{sid}.png", "medium")], "questions": questions(CTX)}))
        if "BT" in conds: jobs.append(("BT", 0, "", {"input": text_state(sid), "questions": questions(CTXT)}))
        if "SPLIT" in conds and i < 50:
            for qk, qv in questions(CTX).items(): jobs.append(("SPLIT", 0, qk, {"input": [img(f"{IMG}/{sid}.png")], "questions": {qk: qv}}))
        if "JIT" in conds and i < 10:
            for rep in range(1, 5): jobs.append(("B1", rep, "", {"input": [img(f"{IMG}/{sid}.png")], "questions": questions(CTX)}))
        for cond, rep, qk, body in jobs:
            if (sid, cond, rep, qk) in done: continue
            wait_lock()
            r = cl.decide({"model": "gemini-decision-1", **body}, est_tokens=1500 if cond == "B2" else 1000)
            save({"ts": datetime.datetime.now().isoformat(timespec="seconds"), "id": sid, "stratum": sc["stratum"], "cond": cond, "rep": rep, "q": qk,
                  "status": r["status"], "ms": round(r["ms"], 1), "cold": r["cold"], "tokens": r["tokens"], "answers": r["out"].get("answers"),
                  "error": r["out"].get("error", {}).get("message") if r["status"] != 200 else None})
        if "FL" in conds and (sid, "FL", 0, "") not in done:
            wait_lock(); cl._pace(1200)
            r = flash_lite(sid, None)
            cl.window.append((time.time(), (r.get("usage") or {}).get("totalTokenCount", 1200)))
            save({"ts": datetime.datetime.now().isoformat(timespec="seconds"), "id": sid, "stratum": sc["stratum"], "cond": "FL", "rep": 0, "q": "", **r})
        print("scene", i, sid, flush=True)
