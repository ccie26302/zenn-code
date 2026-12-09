#!/usr/bin/env python3
"""Genie 4 のセッションを1回流し、届いたコマ(JPEG)と音声を保存する。
- 台本(script)どおりにキー操作と文字の指示を送る
- 決めた秒数で必ず complete() を呼ぶ(例外時も finally で)
- 受け取ったコマ数から金額を数え、data/ledger.jsonl の累計が上限を超えるなら始めない
usage: .venv/bin/python genie_session.py <name> <world_prompt.txt> [reference.jpg] [script.json] [max_sec]
"""
import asyncio, base64, json, os, pathlib, sys, time, wave
from google import genai

KEY = pathlib.Path("~/.config/gemini/paid.key").expanduser().read_text().strip()
USD_PER_FRAME = 240 * 17.50 / 1e6           # 料金ページ: 240トークン/コマ、動画出力 $17.50/1M
CAP_USD = float(os.environ.get("GENIE_CAP_USD", "28"))   # Genie に使う累計の上限

def spent():
    p = pathlib.Path("data/ledger.jsonl")
    if not p.exists(): return 0.0
    return sum(json.loads(l).get("genie_usd", 0) for l in p.open())

async def run(name, prompt, ref, script, max_sec):
    est = max_sec * 24 * USD_PER_FRAME
    if spent() + est > CAP_USD:
        sys.exit(f"budget: spent {spent():.2f} + est {est:.2f} > cap {CAP_USD}")
    out = pathlib.Path("out") / name; (out / "frames").mkdir(parents=True, exist_ok=True)
    client = genai.Client(api_key=KEY, http_options={"api_version": "v1beta"})
    t0 = time.time(); frames = 0; audio = []; first = None; events = []; err = None; arrive = []
    inter = await client.aio.interactions.create(model="genie-4", api_version="v1beta")
    try:
        async with client.aio.interactions.connect(inter.id, api_version="v1beta") as s:
            setup = {"event_type": "world_setup", "world_prompt": {"text": prompt}}
            if ref: setup["reference_image"] = {"mime_type": "image/jpeg", "data": base64.b64encode(ref.read_bytes()).decode()}
            await s.send(setup)
            todo = sorted(script, key=lambda a: a["frame"])
            async for ev in s.receive():
                et = getattr(ev, "event_type", None)
                if et == "step.delta":
                    d = ev.delta
                    if d.type == "video":
                        if first is None: first = time.time() - t0
                        arrive.append(round(time.time() - t0, 3))
                        (out / "frames" / f"{frames:05d}.jpg").write_bytes(base64.b64decode(d.data)); frames += 1
                        while todo and todo[0]["frame"] <= frames:
                            a = todo.pop(0); msg = a["send"]
                            await s.send(msg); events.append({"frame": frames, "t": round(time.time() - t0, 2), "send": msg})
                        if frames >= max_sec * 24: break
                    elif d.type == "audio":
                        audio.append(base64.b64decode(d.data))
                elif et == "error":
                    err = str(getattr(ev, "error", ev)); events.append({"frame": frames, "error": err}); break
                elif et == "interaction.completed":
                    break
            tc = time.time(); await s.complete(); events.append({"complete_s": round(time.time() - tc, 2)})
    except Exception as e:
        err = repr(e)
        try: await client.aio.interactions.cancel(inter.id, api_version="v1beta")
        except Exception as e2: events.append({"cancel_error": repr(e2)})
    if audio:
        with wave.open(str(out / "audio.wav"), "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"".join(audio))
    # 届いたコマ数より、最初の映像から切断までの実時間(サーバが作り続けた分)の方が大きければそちらで数える(保守的)
    usd = max(frames * USD_PER_FRAME, ((time.time() - t0) - (first or 0)) * 0.10 if first else 0)
    rec = {"t": time.time(), "what": "genie", "name": name, "interaction": inter.id, "frames": frames, "first_frame_s": first,
           "wall_s": round(time.time() - t0, 1), "genie_usd": round(usd, 4), "error": err}
    json.dump({**rec, "prompt": prompt, "ref": str(ref) if ref else None, "events": events, "arrive": arrive}, open(out / "session.json", "w"), ensure_ascii=False, indent=1)
    with open("data/ledger.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec, ensure_ascii=False)); print(f"累計 Genie ${spent():.2f} / 上限 ${CAP_USD}")

if __name__ == "__main__":
    name, ptxt = sys.argv[1], pathlib.Path(sys.argv[2]).read_text().strip()
    ref = pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] not in ("", "-") else None
    script = json.load(open(sys.argv[4])) if len(sys.argv) > 4 and sys.argv[4] not in ("", "-") else []
    max_sec = float(sys.argv[5]) if len(sys.argv) > 5 else 8
    asyncio.run(run(name, ptxt, ref, script, max_sec))
