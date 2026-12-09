#!/usr/bin/env python3
"""ギア図鑑(架空のキャンプギア15個)を Gemini に作らせる。ブランド名・ロゴは使わない。
usage: .venv/bin/python gen_catalog.py → data/catalog.json
"""
import json, os, pathlib
from google import genai
from google.genai import types

KEY = pathlib.Path("~/.config/gemini/paid.key").expanduser().read_text().strip()
client = genai.Client(api_key=KEY)
MODEL = os.environ.get("TEXT_MODEL", "gemini-4-hydrogen")

SLOTS = [("tent", 3), ("tarp", 2), ("fire", 2), ("chair", 2), ("table", 1), ("lantern", 2), ("cooker", 1), ("cot", 1), ("hammock", 1)]
PROMPT = f"""あなたはキャンプ好きのゲームデザイナーです。キャンプサイトを作るゲームのための、架空のキャンプギア図鑑を作ってください。
- 種類と数: {", ".join(f"{k}を{n}個" for k, n in SLOTS)}(合計15個)
- 実在のブランド名・製品名・ロゴは使わない。実在の製品にそっくりな説明もしない
- 同じ種類の中では、形・色・素材・雰囲気がはっきり違うようにする(画像で見分けられること)
- name_ja: 日本語の愛称(10字以内、遊び心あり)
- tagline_ja: こだわりポイントを一言(30字以内)
- visual_en: 画像生成用の英語の見た目の説明。形・色・素材・大きさ・特徴を具体的に、1〜2文。ブランドやロゴは書かない
- size: small / medium / large(地面に置いたときの大きさ)
"""
schema = {"type": "object", "properties": {"gear": {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "string", "description": "英小文字とアンダースコア、例 tent_dome_orange"},
    "kind": {"type": "string", "enum": [k for k, _ in SLOTS]},
    "name_ja": {"type": "string"}, "tagline_ja": {"type": "string"}, "visual_en": {"type": "string"},
    "size": {"type": "string", "enum": ["small", "medium", "large"]}},
    "required": ["id", "kind", "name_ja", "tagline_ja", "visual_en", "size"]}}}, "required": ["gear"]}

r = client.models.generate_content(model=MODEL, contents=PROMPT,
    config=types.GenerateContentConfig(response_mime_type="application/json", response_json_schema=schema))
gear = json.loads(r.text)["gear"]
cnt = {k: sum(g["kind"] == k for g in gear) for k, _ in SLOTS}
print("counts", cnt, "total", len(gear))
pathlib.Path("data").mkdir(exist_ok=True)
json.dump({"model": MODEL, "prompt": PROMPT, "usage": r.usage_metadata.model_dump(exclude_none=True), "gear": gear},
          open("data/catalog.json", "w"), ensure_ascii=False, indent=1)
for g in gear: print(f"{g['kind']:8} {g['name_ja']:12} {g['tagline_ja']}")
