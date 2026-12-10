#!/usr/bin/env python3
"""四季の動画: 前半=同じ配置の夏・秋・冬を並べる / 後半=秋に「大雪を降らせて」と頼んでも降らない場面。"""
import glob, os, subprocess, pathlib
from PIL import Image, ImageDraw, ImageFont
FONT = "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"
out = pathlib.Path("out/youtube"); tmp = pathlib.Path("out/youtube/_tmp"); tmp.mkdir(parents=True, exist_ok=True)
def latest(pat): return sorted(glob.glob(pat), key=os.path.getmtime)
summer, = latest("out/rec/s_summer_*.mp4")[-1:]; winter, = latest("out/rec/s_winter_*.mp4")[-1:]
au = latest("out/rec/s_autumn_*.mp4"); autumn, snow = au[-3], au[-1]   # 秋の散歩 / 秋に雪を頼んだ2回目(公式の例文と同じ言い回し)
def png(path, items, size=(1280, 720)):
    im = Image.new("RGBA", size, (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for text, n, x, y, box in items:
        f = ImageFont.truetype(FONT, n); w = d.textlength(text, font=f)
        if x == "c": x = (size[0] - w) / 2
        if box: d.rounded_rectangle([x - 12, y - 8, x + w + 12, y + n * 1.25 + 4], 10, fill=(0, 0, 0, 160))
        d.text((x, y), text, font=f, fill=(255, 233, 168) if box else (255, 255, 255)); 
    im.save(path)
# 前半: 2×2(夏・秋・冬・説明)
png(tmp / "a.png", [("夏", 30, 16, 12, True), ("秋", 30, 656, 12, True), ("冬", 30, 16, 372, True),
                     ("同じ配置のキャンプサイトを", 30, 690, 470, False), ("最初の絵だけ変えて Genie 4 で歩く", 30, 690, 515, False),
                     ("Genie 4 (Gemini API) で生成", 20, 690, 660, False)])
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", summer, "-i", autumn, "-i", winter, "-i", str(tmp / "a.png"), "-filter_complex",
    "color=c=0x1e1e22:s=1280x720:d=12[bg];[0:v]scale=640:360,trim=0:12,setpts=PTS-STARTPTS[s];[1:v]scale=640:360,trim=0:12,setpts=PTS-STARTPTS[a];"
    "[2:v]scale=640:360,trim=0:12,setpts=PTS-STARTPTS[w];[bg][s]overlay=0:0[t1];[t1][a]overlay=640:0[t2];[t2][w]overlay=0:360[t3];[t3][3:v]overlay=0:0,fps=30[v];"
    "[0:a][1:a][2:a]amix=inputs=3:duration=shortest,atrim=0:12[au]",
    "-map", "[v]", "-map", "[au]", "-t", "12", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-c:a", "aac", "-ar", "48000", "-ac", "2", str(tmp / "a.mp4")], check=True)
# 後半: 秋に「大雪を降らせて」
png(tmp / "b0.png", [("秋のキャンプサイトで、文字で頼んでみる", 34, 24, 24, True), ("Genie 4 (Gemini API) で生成", 22, 940, 680, False)])
png(tmp / "b1.png", [("指示「キャンプサイトに大雪を降らせて」(公式の例文と同じ言い回し)", 30, "c", 610, True)])
png(tmp / "b2.png", [("…雪は降らない", 40, "c", 610, True)])
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", snow, "-i", str(tmp / "b0.png"), "-i", str(tmp / "b1.png"), "-i", str(tmp / "b2.png"), "-filter_complex",
    "[0:v]scale=1280:720,fps=30[v0];[v0][1:v]overlay=0:0[v1];[v1][2:v]overlay=0:0:enable='between(t,2,7)'[v2];[v2][3:v]overlay=0:0:enable='between(t,7.5,14)'[v]",
    "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-c:a", "aac", "-ar", "48000", "-ac", "2", str(tmp / "b.mp4")], check=True)
(tmp / "list.txt").write_text(f"file '{(tmp / 'a.mp4').resolve()}'\nfile '{(tmp / 'b.mp4').resolve()}'\n")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-c", "copy", str(out / "camp_seasons.mp4")], check=True)
print(out / "camp_seasons.mp4", summer, autumn, winter, snow)
