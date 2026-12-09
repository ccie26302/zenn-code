#!/usr/bin/env python3
"""録画に字幕(いつ何を送ったか)を重ねて YouTube 用の mp4 を作る。字幕の時刻は「最初の映像からの秒数」。"""
import subprocess, pathlib, sys
FONT = "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"
CLIPS = {
 "camp_text_fire": ("out/rec/m_unlit1_1796829776483.mp4", "「火をつけて」と頼むと手が伸びてくる", [
    (0, 2, "AI が描いたキャンプサイト(火は消してある)"), (2, 8.5, "指示「焚き火に火をつけて」"), (9, 14.5, "指示「ランタンを灯して」"), (15, 22, "指示「夕日が沈んで空がオレンジに」")]),
 "camp_drone_orbit": ("out/rec/m_drone1_1796829867089.mp4", "ドローンで回り込む(D + ← を押し続ける)", [
    (0, 1, "ドローン視点のキャンプサイト"), (1, 25, "右へ横移動しながら左を向く → 焚き火を中心に回り込む"), (25, 28, "キーを離す")]),
 "camp_look_away": ("out/rec/m_unlit1_1796829924161.mp4", "よそを向いて戻ると、ギアは残っているか", [
    (1, 2.5, "右を向く"), (2.5, 6.5, "4秒よそ見"), (6.5, 8, "前に戻る"), (10, 11.5, "右を向く"), (11.5, 19.5, "8秒よそ見"), (19.5, 21, "前に戻る")]),
}
from PIL import Image, ImageDraw, ImageFont
out = pathlib.Path("out/youtube"); out.mkdir(parents=True, exist_ok=True)
FB = lambda n: ImageFont.truetype(FONT, n)
def png(path, text, size, pos, color, alpha_box=150):
    im = Image.new("RGBA", (1280, 720), (0, 0, 0, 0)); d = ImageDraw.Draw(im); f = FB(size)
    w = d.textlength(text, font=f); h = size * 1.25
    x = (1280 - w) / 2 if pos == "bottom" else (24 if pos == "title" else 1280 - w - 20)
    y = 720 - 110 if pos == "bottom" else (24 if pos == "title" else 720 - 40)
    if alpha_box: d.rounded_rectangle([x - 14, y - 10, x + w + 14, y + h + 6], 10, fill=(0, 0, 0, alpha_box))
    d.text((x, y), text, font=f, fill=color); im.save(path)
for name, (src, title, caps) in CLIPS.items():
    layers = []
    png(out / f"_{name}_t.png", title, 34, "title", (255, 255, 255)); layers.append((out / f"_{name}_t.png", None))
    png(out / f"_{name}_c.png", "Genie 4 (Gemini API) で生成", 22, "credit", (255, 255, 255, 210), 0); layers.append((out / f"_{name}_c.png", None))
    for i, (a, b, s) in enumerate(caps):
        png(out / f"_{name}_{i}.png", s, 40, "bottom", (255, 233, 168)); layers.append((out / f"_{name}_{i}.png", (a, b)))
    args = ["ffmpeg", "-loglevel", "error", "-y", "-i", src]
    for p, _ in layers: args += ["-i", str(p)]
    chain, last = [], "0:v"
    for k, (p, en) in enumerate(layers, start=1):
        e = f":enable='between(t,{en[0]},{en[1]})'" if en else ""
        chain.append(f"[{last}][{k}:v]overlay=0:0{e}[v{k}]"); last = f"v{k}"
    args += ["-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", "0:a?", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-c:a", "aac", "-b:a", "160k", str(out / f"{name}.mp4")]
    subprocess.run(args, check=True)
    for p, _ in layers: p.unlink()
    print(out / f"{name}.mp4")
