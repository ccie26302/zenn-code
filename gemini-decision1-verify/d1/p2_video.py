#!/usr/bin/env python3
"""第2部の比較動画を作る。保存済みの全コマ(rec/epN/*.png)に判断ログを重ね、同じ開始のずれの試走を並べる。
ゲーム画面を含むので、出力はリポジトリに入れない(YouTube 用)。
usage: python3 d1/p2_video.py   → d1/video/*.mp4 と d1/video/stills/*.png
"""
import json, os, subprocess, shutil
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.join(HERE, "data", "play")
OUT = os.path.join(HERE, "video")
FB = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", 22)
FR = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc", 19)
FT = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", 34)
W, H, TOP, BOT = 640, 360, 40, 62
JA = {"noop": "何も押さない", "right": "右", "left": "左", "jump": "ジャンプ", "right_jump": "右ジャンプ", "left_jump": "左ジャンプ"}
KEYJA = {"": "なし", "ArrowRight": "→", "ArrowLeft": "←", "z": "ジャンプ", "ArrowRight+z": "→ + ジャンプ", "ArrowLeft+z": "← + ジャンプ"}

def ep(tag, n):
    for l in open(os.path.join(PLAY, tag, "episodes.jsonl")):
        r = json.loads(l)
        if r["ep"] == n: return r

def panel(tag, n, title, kind, f):
    r = ep(tag, n); fl = r["framesLog"]; last = len(fl) - 1
    k = min(f, last)
    img = Image.new("RGB", (W, TOP + H + BOT), (24, 24, 28))
    shot = Image.open(os.path.join(PLAY, tag, "rec", f"ep{n}", f"{k:05d}.png")).convert("RGB")
    if f > last: shot = Image.blend(shot, Image.new("RGB", shot.size, (0, 0, 0)), 0.45)
    img.paste(shot, (0, TOP))
    d = ImageDraw.Draw(img)
    d.text((12, 8), title, font=FB, fill=(255, 255, 255))
    d.text((W - 150, 10), f"{k} コマ目", font=FR, fill=(200, 200, 200))
    if f > last:
        res = "向こう岸に渡れた(その先で死亡)" if r["crossed"] else ("足場には乗れた → 死亡" if r["platform"] else "死亡")
        d.text((W // 2 - d.textlength(res, font=FT) // 2, TOP + H // 2 - 20), res, font=FT, fill=(255, 230, 120))
        line1, line2 = "", ""
    else:
        fr = fl[k]
        line1 = f"押しているキー: {KEYJA.get(fr['keys'], fr['keys'])}"
        if fr["surf"] == "platform": line1 += "   (足場の上)"
        elif fr["surf"] == "far": line1 += "   (向こう岸)"
        line2 = ""
        if kind == "const":
            line2 = "モデルなし: 右ジャンプを押し続ける"
        else:
            pend = [x for x in r["decisionsLog"] if x["frame"] <= k < x["frame"] + x["lagFrames"]]
            done = [x for x in r["decisionsLog"] if x["frame"] + x["lagFrames"] <= k]
            who = "Decision 1" if kind == "model" else "ルール"
            if pend:
                x = pend[-1]; line2 = f"{who}の答えを待っている … あと {x['frame'] + x['lagFrames'] - k} コマ"
            elif done:
                x = done[-1]
                p = f" {x['probs'][x['a']] * 100:.0f}%" if x.get("probs") else ""
                line2 = f"{who}の答え: {JA[x['a']]}{p}"
            if kind == "model" and fr["keys"] in ("ArrowRight", "") and fr["held"] in ("right_jump", "jump") and fr["surf"]:
                line2 += "  ← ジャンプを押し直し"
    d.text((12, TOP + H + 6), line1, font=FR, fill=(230, 230, 230))
    d.text((12, TOP + H + 32), line2, font=FR, fill=(140, 220, 255) if "待って" in line2 else (230, 230, 230))
    return img, last

def title_card(text, sub, size):
    img = Image.new("RGB", size, (16, 16, 20)); d = ImageDraw.Draw(img)
    y = size[1] // 2 - 60
    for i, t in enumerate(text.split("\n")):
        d.text((size[0] // 2 - d.textlength(t, font=FT) // 2, y + i * 48), t, font=FT, fill=(255, 255, 255))
    for i, t in enumerate(sub.split("\n")):
        d.text((size[0] // 2 - d.textlength(t, font=FR) // 2, y + 48 * len(text.split("\n")) + 20 + i * 30), t, font=FR, fill=(200, 200, 200))
    return img

def make(name, panels, cols, card, fps=30, hold=45, card_frames=90, stills=()):
    rows = (len(panels) + cols - 1) // cols
    size = (W * cols, (TOP + H + BOT) * rows)
    tmp = os.path.join(OUT, "tmp_" + name); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    lasts = [panel(*p, 0)[1] for p in panels]; total = max(lasts) + 1 + hold
    idx = 0
    cimg = title_card(*card, size)
    for _ in range(card_frames): cimg.save(os.path.join(tmp, f"{idx:05d}.png")); idx += 1
    for f in range(total):
        canvas = Image.new("RGB", size, (0, 0, 0))
        for i, p in enumerate(panels):
            im, _ = panel(*p, f); canvas.paste(im, ((i % cols) * W, (i // cols) * (TOP + H + BOT)))
        canvas.save(os.path.join(tmp, f"{idx:05d}.png")); idx += 1
        if f in stills:
            os.makedirs(os.path.join(OUT, "stills"), exist_ok=True); canvas.save(os.path.join(OUT, "stills", f"{name}_f{f:03d}.png"))
    mp4 = os.path.join(OUT, f"{name}.mp4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(fps), "-i", os.path.join(tmp, "%05d.png"),
                    "-pix_fmt", "yuv420p", "-crf", "18", mp4], check=True)
    shutil.rmtree(tmp)
    print(mp4, f"{idx} frames at {fps}fps = {idx / fps:.1f}s")

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    # 1本目: 同じ開始のずれ(待ち77コマ、ep1)で4条件を並べる。押しっぱなしは渡れ、Decision 1 は最初の答えを待つ間に機会を逃す
    make("p2_same_start_ep1", [("d1_g2", 1, "Decision 1(遅れあり)", "model"), ("d1_g2_0", 1, "Decision 1(遅れ0)", "model"),
                               ("d1_c_rj", 1, "右ジャンプ押しっぱなし", "const"), ("d1_r2", 1, "右優先ルール(同じ遅れ)", "rule")], 2,
         ("同じ開始のずれで4つを並べる", "人生オワタの大冒険2 × Gemini Decision 1 / 半分の速さ\n上の左だけが、答えを待つ時間ぶんゲームが進む条件"),
         stills=(20, 60, 100))
    # 2本目: Decision 1(遅れあり)で足場に乗った2回。足場の上で次の答えが届いたかどうかで分かれる
    make("p2_platform_ep7_ep10", [("d1_g2", 7, "答えが足場の上で届いた回(7回目)", "model"), ("d1_g2", 10, "答えが届かなかった回(10回目)", "model")], 2,
         ("足場の上で、次の答えが届くか", "Decision 1(遅れあり)が足場に乗れた2回 / 半分の速さ\nジャンプは、新しい答えが届いたときだけ押し直す"),
         stills=(100, 115))
