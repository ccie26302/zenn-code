#!/usr/bin/env python3
"""配置(3×3のマス)から、目線の高さのキャンプサイトの絵(16:9)と、Genie に渡す world_prompt を作る。
選んだギアのカードの絵も Nano Banana に渡し、カードどおりの見た目で描かせる。
layout.json: {"name": "...", "style": "photo|paint", "time": "late afternoon", "items": [{"id": "...", "col": "left|center|right", "row": "near|middle|far"}]}
usage: .venv/bin/python gen_scene.py layouts/xxx.json → out/scenes/<name>/{scene.jpg, world_prompt.txt, meta.json}
"""
import io, json, os, pathlib, sys, time
from google import genai
from google.genai import types
from PIL import Image

KEY = pathlib.Path("~/.config/gemini/paid.key").expanduser().read_text().strip()
client = genai.Client(api_key=KEY)
MODEL = os.environ.get("IMG_MODEL", "gemini-nano-banana-3")
CAT = {g["id"]: g for g in json.load(open("data/catalog.json"))["gear"]}
POS = {("left", "near"): "in the left foreground", ("center", "near"): "in the center foreground", ("right", "near"): "in the right foreground",
       ("left", "middle"): "on the left, at middle distance", ("center", "middle"): "in the center, at middle distance", ("right", "middle"): "on the right, at middle distance",
       ("left", "far"): "on the left, far back near the trees", ("center", "far"): "in the center, far back near the trees", ("right", "far"): "on the right, far back near the trees"}
STYLE = {"photo": "A photorealistic eye-level photograph", "paint": "A cozy hand-painted 3D game illustration, eye-level view"}

def describe(lay):
    return [f"{CAT[it['id']]['visual_en'].rstrip('.')} stands {POS[(it['col'], it['row'])]}." for it in lay["items"]]

def main(path):
    lay = json.load(open(path)); name = lay["name"]; out = pathlib.Path("out/scenes") / name; out.mkdir(parents=True, exist_ok=True)
    lines = describe(lay); time_of_day = lay.get("time", "late afternoon")
    if lay.get("unlit"):   # 指示で火をつける・灯す変化が見えるよう、最初は消しておく
        lines.append("The fire pit holds only stacked, unburned firewood with no flames and no smoke, and every lantern is switched off and dark.")
    drone = lay.get("view") == "drone"
    view = ("seen from a small camera drone hovering about four meters above the front edge of the site, looking down at the site at a 35 degree angle"
            if drone else "seen by a person standing on a dirt footpath at the front edge of the site, looking straight ahead")
    img_prompt = (f"{STYLE[lay.get('style', 'photo')]} of a small forest campsite on flat grass in the {time_of_day}, {view}. "
                  "Pine trees surround the site. Wide 16:9 framing, every item fully visible, "
                  "no people, no text, no logos. Place exactly these items and nothing else of camping gear: " + " ".join(lines) +
                  " The attached reference images show what each item looks like; match their shape and color.")
    refs = [types.Part.from_bytes(data=pathlib.Path(f"data/cards/{it['id']}.png").read_bytes(), mime_type="image/jpeg") for it in lay["items"]]
    t = time.time()
    r = client.models.generate_content(model=MODEL, contents=[img_prompt, *refs],
        config=types.GenerateContentConfig(response_modalities=["IMAGE"], image_config=types.ImageConfig(aspect_ratio="16:9")))
    img = next((pt.inline_data for c in r.candidates for pt in c.content.parts if pt.inline_data), None)
    if img is None: sys.exit(f"no image: {r.candidates[0].finish_reason}")
    im = Image.open(io.BytesIO(img.data)).convert("RGB").resize((1280, 720), Image.LANCZOS)
    im.save(out / "scene.jpg", quality=90)
    if drone:
        world = ("I am piloting a small quiet camera drone, hovering about four meters above the front edge of my own small forest campsite in the " + time_of_day
                 + ", looking down at the site at an angle. The drone glides smoothly and can circle around the site. " + " ".join(lines)
                 + " Pine trees surround the site on every side. Sounds: a soft drone hum, birds, a light breeze in the pines.")
    else:
        world = ("I am standing on a dirt footpath at the front edge of my own small forest campsite in the " + time_of_day + ", looking at the site. "
                 + " ".join(lines) + " Pine trees surround the site. Sounds: footsteps on dry pine needles, birds, a light breeze in the pines.")
    (out / "world_prompt.txt").write_text(world)
    u = r.usage_metadata.model_dump(exclude_none=True)
    json.dump({"layout": lay, "img_prompt": img_prompt, "world_prompt": world, "model": MODEL, "sec": round(time.time() - t, 1), "usage": u},
              open(out / "meta.json", "w"), ensure_ascii=False, indent=1)
    with open("data/ledger.jsonl", "a") as f:
        f.write(json.dumps({"t": time.time(), "what": "scene", "name": name, "model": MODEL, "usage": u}) + "\n")
    print(out / "scene.jpg", f"{time.time() - t:.1f}s")

if __name__ == "__main__":
    main(sys.argv[1])
