#!/usr/bin/env python3
"""ギア図鑑のカードの絵を Nano Banana で描く。費用は data/ledger.jsonl に1行ずつ記録。
usage: .venv/bin/python gen_cards.py [id ...]   (省略で全部、既にある絵は飛ばす)
"""
import json, os, pathlib, sys, time
from google import genai
from google.genai import types

KEY = pathlib.Path("~/.config/gemini/paid.key").expanduser().read_text().strip()
client = genai.Client(api_key=KEY)
MODEL = os.environ.get("IMG_MODEL", "gemini-nano-banana-3")
STYLE = ("A single piece of camping gear, shown alone in a three-quarter view, centered, on a plain warm cream background, "
         "cozy hand-painted 3D game illustration style, soft lighting, no text, no logos, no people.")

cat = json.load(open("data/catalog.json"))["gear"]
want = set(sys.argv[1:])
out = pathlib.Path("data/cards"); out.mkdir(parents=True, exist_ok=True)
for g in cat:
    if want and g["id"] not in want: continue
    p = out / f"{g['id']}.png"
    if p.exists(): continue
    t = time.time()
    r = client.models.generate_content(model=MODEL, contents=f"{STYLE} The gear: {g['visual_en']}",
        config=types.GenerateContentConfig(response_modalities=["IMAGE"], image_config=types.ImageConfig(aspect_ratio="1:1")))
    img = next((pt.inline_data for c in r.candidates for pt in c.content.parts if pt.inline_data), None)
    if img is None: print(g["id"], "no image", r.candidates[0].finish_reason); continue
    p.write_bytes(img.data)
    u = r.usage_metadata.model_dump(exclude_none=True)
    with open("data/ledger.jsonl", "a") as f:
        f.write(json.dumps({"t": time.time(), "what": "card", "id": g["id"], "model": MODEL, "sec": round(time.time() - t, 1), "usage": u}) + "\n")
    print(g["id"], f"{time.time() - t:.1f}s", u.get("candidates_token_count"), u.get("prompt_token_count"), img.mime_type)
