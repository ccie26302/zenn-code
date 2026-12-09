#!/usr/bin/env python3
"""my キャンプサイト: 手元で動かすゲームのサーバ。
- 本物の API キーはこのサーバだけが持つ。ブラウザには Genie の接続1回分の使い捨てトークンだけを渡す(公式の推奨)
- 費用の上限: data/ledger.jsonl の累計(保守的な見積もり)+今回の上限秒数ぶんが GENIE_CAP_USD を超えるなら、新しいセッションを作らない
usage: .venv/bin/python server.py  → http://localhost:8765/
"""
import base64, io, json, os, pathlib, time, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from google import genai
from PIL import Image
import gen_scene

KEY = pathlib.Path("~/.config/gemini/paid.key").expanduser().read_text().strip()
client = genai.Client(api_key=KEY)
CAP_USD = float(os.environ.get("GENIE_CAP_USD", "24"))
USD_PER_SEC = 0.10
MAX_SEC = int(os.environ.get("GENIE_MAX_SEC", "60"))
LOCK = threading.Lock()
ROOT = pathlib.Path(__file__).parent

def spent():
    p = ROOT / "data/ledger.jsonl"
    return sum(json.loads(l).get("genie_usd", 0) for l in p.open()) if p.exists() else 0.0

def ledger(rec):
    with LOCK, open(ROOT / "data/ledger.jsonl", "a") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def small_jpeg(path, limit=46_000):
    """WebRTC のデータ通路(64KB)に収まるよう、参照画像を 640×360 の JPEG に縮める"""
    im = Image.open(path).convert("RGB").resize((640, 360), Image.LANCZOS)
    for q in (85, 75, 65, 55, 45, 35):
        b = io.BytesIO(); im.save(b, "JPEG", quality=q)
        if b.tell() <= limit: return b.getvalue(), q
    return b.getvalue(), q

class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=str(ROOT), **k)
    def log_message(self, *a): pass
    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path.split("?")[0] == "/": self.path = "/static/index.html"
        if not self.path.startswith(("/static/", "/data/cards/", "/out/", "/api/")): return self._json({"error": "not found"}, 404)
        if self.path == "/api/catalog": return self._json(json.load(open(ROOT / "data/catalog.json"))["gear"])
        if self.path == "/api/budget": return self._json({"spent": round(spent(), 2), "cap": CAP_USD, "max_sec": MAX_SEC})
        return super().do_GET()
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); body = self.rfile.read(n)
        if self.path.startswith("/genai/"):
            # ブラウザから Google への WebRTC の接続要求(SDP)は CORS で止められるので、同じ出どころのこのサーバが中継する。
            # 中継するのは使い捨てトークン付きの要求だけで、本物のキーは付けない
            import urllib.request, urllib.error
            url = "https://generativelanguage.googleapis.com/" + self.path[len("/genai/"):]
            hdr = {k: v for k, v in self.headers.items() if k.lower() in ("content-type", "x-goog-api-key", "authorization", "accept", "x-goog-api-client")}
            req = urllib.request.Request(url, data=body, headers=hdr, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=30) as r: code, data, ctype = r.status, r.read(), r.headers.get("Content-Type", "application/json")
            except urllib.error.HTTPError as e:
                code, data, ctype = e.code, e.read(), e.headers.get("Content-Type", "application/json")
            self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            return
        if self.path == "/api/scene":
            lay = json.loads(body); lay["name"] = lay.get("name") or time.strftime("play_%m%d_%H%M%S")
            p = ROOT / "layouts" / f"{lay['name']}.json"; p.write_text(json.dumps(lay, ensure_ascii=False, indent=1))
            gen_scene.main(str(p))
            meta = json.load(open(ROOT / "out/scenes" / lay["name"] / "meta.json"))
            return self._json({"name": lay["name"], "scene": f"/out/scenes/{lay['name']}/scene.jpg?{int(time.time())}", "world_prompt": meta["world_prompt"]})
        if self.path == "/api/session":
            req = json.loads(body); sec = min(int(req.get("sec", MAX_SEC)), MAX_SEC)
            hold_sec = sec + 25   # 最初の映像まで最大25秒(ブラウザ側で打ち切る)ぶんも先に見込む
            if spent() + hold_sec * USD_PER_SEC > CAP_USD:
                return self._json({"error": f"予算の上限です(使用 ${spent():.2f} / 上限 ${CAP_USD})"}, 402)
            inter = client.interactions.create(model="genie-4", api_version="v1beta")
            tok = client.interactions.auth_tokens.create(interaction_id=inter.id, api_version="v1beta")
            ref, q = small_jpeg(ROOT / "out/scenes" / req["scene"] / "scene.jpg")
            wp = (ROOT / "out/scenes" / req["scene"] / "world_prompt.txt").read_text()
            # 先に上限秒数ぶんを仮に計上し、終了の報告で実際の秒数に置き換える(ブラウザが落ちても上限は守る)
            ledger({"t": time.time(), "what": "genie_hold", "name": req["scene"], "interaction": inter.id, "genie_usd": hold_sec * USD_PER_SEC})
            return self._json({"interactionId": inter.id, "authToken": tok.auth_token, "worldPrompt": wp, "ref": base64.b64encode(ref).decode(),
                               "refQuality": q, "sec": sec})
        if self.path == "/api/session_end":
            r = json.loads(body); used = min(max(r.get("connectedSec", 0), 0), 120) * USD_PER_SEC
            hold = next((json.loads(l) for l in open(ROOT / "data/ledger.jsonl") if r["interactionId"] in l and '"genie_hold"' in l), None)
            ledger({"t": time.time(), "what": "genie", "name": r.get("scene"), "interaction": r["interactionId"], "frames": r.get("frames"),
                    "first_frame_s": r.get("firstFrameSec"), "connected_s": r.get("connectedSec"), "genie_usd": round(used - (hold or {}).get("genie_usd", 0), 4),
                    "note": "hold を実際の接続秒数(保守的)に置き換え", "events": r.get("events", [])})
            return self._json({"ok": True, "spent": round(spent(), 2)})
        if self.path.startswith("/api/upload/"):
            name = pathlib.Path(self.path.split("/api/upload/", 1)[1]).name
            d = ROOT / "out/rec"; d.mkdir(parents=True, exist_ok=True); (d / name).write_bytes(body)
            return self._json({"ok": True, "path": f"/out/rec/{name}"})
        self._json({"error": "not found"}, 404)

if __name__ == "__main__":
    print(f"http://localhost:8765/  使用 ${spent():.2f} / 上限 ${CAP_USD}  1回最大 {MAX_SEC} 秒")
    ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
