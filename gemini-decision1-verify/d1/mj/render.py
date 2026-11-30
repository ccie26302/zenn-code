#!/usr/bin/env python3
"""麻雀の手牌(14枚)の画面を自前で描く(既存の牌画像は使わない)。640x360、緑の卓の中央に1列。
usage: python3 d1/mj/render.py <N> <OUTDIR> [seed=20261113]
出力: OUTDIR/<id>.png と OUTDIR/hands.json([{id, tiles:[...14]}])
牌の名前: 1m..9m(萬子) 1p..9p(筒子) 1s..9s(索子) E S W N(東南西北) P(白) F(發) C(中)
"""
import sys, os, json, random
from PIL import Image, ImageDraw, ImageFont

TILES = [f"{n}{s}" for s in "mps" for n in range(1, 10)] + ["E", "S", "W", "N", "P", "F", "C"]
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"
W, H = 40, 56            # 牌1枚の大きさ(px)
GAP = 3
KAN = "一二三四五六七八九"
RED, GRN, BLU, BLK = (200, 30, 30), (20, 130, 60), (30, 60, 160), (20, 20, 20)

K = 1                    # 拡大率(v2.7 で 2.5 を使う)。座標・半径・線幅・文字をすべて K 倍で描く(拡大コピーではなく描き直し)

def font(sz): return ImageFont.truetype(FONT, sz, index=1)

class SD:
    """ImageDraw の座標を K 倍にして描く薄い包み"""
    def __init__(self, raw): self.raw = raw
    def _b(self, box): return tuple(v * K for v in box) if K == 1 else tuple(round(v * K) for v in box)   # 拡大時は整数に丸める(細って見えるのを防ぐ)
    def _w(self, kw): return {k: (max(1, round(v * K)) if k == "width" else v) for k, v in kw.items()}
    def rounded_rectangle(self, box, r, **kw): self.raw.rounded_rectangle(self._b(box), r * K, **self._w(kw))
    def rectangle(self, box, **kw): self.raw.rectangle(self._b(box), **self._w(kw))
    def ellipse(self, box, **kw): self.raw.ellipse(self._b(box), **self._w(kw))
    def line(self, pts, **kw): self.raw.line(self._b(pts), **self._w(kw))

def ctext(d, cx, cy, s, sz, fill):
    f = font(round(sz * K)); b = d.raw.textbbox((0, 0), s, font=f)
    d.raw.text((cx * K - (b[0] + b[2]) / 2, cy * K - (b[1] + b[3]) / 2), s, font=f, fill=fill)

# 筒子・索子の並び(牌の中の相対位置 0..1)
PIN = {1: [(.5, .5)], 2: [(.5, .27), (.5, .73)], 3: [(.25, .2), (.5, .5), (.75, .8)], 4: [(.3, .27), (.7, .27), (.3, .73), (.7, .73)],
       5: [(.28, .22), (.72, .22), (.5, .5), (.28, .78), (.72, .78)], 6: [(.3, .2), (.7, .2), (.3, .5), (.7, .5), (.3, .8), (.7, .8)],
       7: [(.22, .15), (.5, .27), (.78, .39), (.3, .62), (.7, .62), (.3, .85), (.7, .85)],
       8: [(.3, .14), (.7, .14), (.3, .38), (.7, .38), (.3, .62), (.7, .62), (.3, .86), (.7, .86)],
       9: [(x, y) for y in (.2, .5, .8) for x in (.22, .5, .78)]}
SOU = {2: [(.5, .27), (.5, .73)], 3: [(.5, .27), (.3, .73), (.7, .73)], 4: [(.3, .27), (.7, .27), (.3, .73), (.7, .73)],
       5: [(.25, .27), (.75, .27), (.5, .5), (.25, .73), (.75, .73)], 6: [(x, y) for y in (.27, .73) for x in (.22, .5, .78)],
       7: [(.5, .15)] + [(x, y) for y in (.5, .82) for x in (.22, .5, .78)], 8: [(x, y) for y in (.27, .73) for x in (.16, .39, .61, .84)],
       9: [(x, y) for y in (.18, .5, .82) for x in (.22, .5, .78)]}

def draw_tile(t):
    im = Image.new("RGBA", (round(W * K), round((H + 4) * K)), (0, 0, 0, 0)); d = SD(ImageDraw.Draw(im))
    d.rounded_rectangle((1, 4, W - 1, H + 3), 5, fill=(60, 110, 70))                  # 牌の背(下の厚み)
    d.rounded_rectangle((0, 0, W - 2, H - 1), 5, fill=(250, 246, 232), outline=(150, 150, 140))
    x0, y0, iw, ih = 4, 5, W - 10, H - 11
    P = lambda fx, fy: (x0 + fx * iw, y0 + fy * ih)
    n, s = (int(t[0]), t[1]) if t[0].isdigit() else (None, t)
    if s == "m":
        ctext(d, (W - 2) / 2, 17, KAN[n - 1], 19, BLK); ctext(d, (W - 2) / 2, 40, "萬", 20, RED)
    elif s == "p":
        r = {1: 11, 2: 7, 3: 6, 4: 6, 5: 5.5, 6: 5, 7: 4.5, 8: 4.2, 9: 4.5}[n]
        for i, (fx, fy) in enumerate(PIN[n]):
            cx, cy = P(fx, fy)
            col = RED if (n == 1 or (n == 5 and i == 2) or (n == 7 and i < 3) or (n == 9 and 3 <= i < 6) or (n == 3 and i == 1)) else (GRN if n in (2, 4, 6, 8) and i % 2 else BLU)
            if K != 1 and n != 1: col = BLU   # 拡大時は1枚の中を同じ色にそろえる(色で数がまとまりに分かれないように。v2.7 下見3回目)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=2); d.ellipse((cx - r / 3, cy - r / 3, cx + r / 3, cy + r / 3), fill=col)
    elif s == "s":
        if n == 1:                                                                    # 1索: 太い棒1本と赤い点(簡略)
            cx, cy = P(.5, .5); d.rounded_rectangle((cx - 5, cy - 17, cx + 5, cy + 17), 3, fill=GRN); d.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=RED)
        else:
            bh = {2: 18, 3: 17, 4: 17, 5: 15, 6: 16, 7: 11, 8: 16, 9: 11}[n]
            if K != 1 and n == 2: bh = 13   # 拡大時の2索は棒を短くして上下の間を空ける(1本の長い棒=1索に見えないように。v2.7 下見2回目)
            for i, (fx, fy) in enumerate(SOU[n]):
                cx, cy = P(fx, fy)
                col = RED if (n == 5 and i == 2) or (n == 7 and i == 0) or (n == 9 and i in (1, 4, 7)) else GRN
                if K != 1: col = GRN   # 同上(v2.7 下見3回目)
                hw = 1.6 if (K != 1 and n == 8) else 2.5   # 拡大時の8索は棒を細くして隣とくっつかないようにする(v2.7)
                if K == 1: d.rounded_rectangle((cx - hw, cy - bh / 2, cx + hw, cy + bh / 2), 2, fill=col)
                else: d.rectangle((cx - hw, cy - bh / 2, cx + hw, cy + bh / 2), fill=col)   # 拡大時は角を丸めない(細い棒の丸角が2本線に化けるため)   # 棒の中の線は描かない(棒が2つに割れて見え、6索が3索に見えるため。v2.6)
    elif s in "ESWN":
        ctext(d, (W - 2) / 2, (H - 1) / 2, {"E": "東", "S": "南", "W": "西", "N": "北"}[s], 26, BLK)
    elif s == "P":
        d.rectangle((9, 10, W - 11, H - 11), outline=(120, 150, 200), width=2)       # 白: 枠だけ
    elif s == "F":
        ctext(d, (W - 2) / 2, (H - 1) / 2, "發", 26, GRN)
    elif s == "C":
        ctext(d, (W - 2) / 2, (H - 1) / 2, "中", 26, RED)
    return im

def render(tiles, path):
    im = Image.new("RGB", (640, 360), (30, 95, 60))
    w, g = round(W * K), round(GAP * K)
    x = (640 - (len(tiles) * (w + g) - g)) // 2; y = (360 - round((H + 4) * K)) // 2 if K != 1 else 150
    for t in tiles:
        im.paste(dt := draw_tile(t), (x, y), dt); x += w + g
    im.save(path)

if __name__ == "__main__":
    N, OUT = int(sys.argv[1]), sys.argv[2]; seed = int(sys.argv[3]) if len(sys.argv) > 3 else 20261113
    NT = int(os.environ.get("NTILES", "14")); K = float(os.environ.get("SCALE", "1"))   # v2.7: NTILES=5 SCALE=2.5
    os.makedirs(OUT, exist_ok=True); rng = random.Random(seed)
    wall = [t for t in TILES for _ in range(4)]
    hands = []
    for i in range(N):
        tiles = rng.sample(wall, NT)          # 136枚の山から14枚。並びは無作為(整列しない=前後から推測できない)
        hid = f"h{i:03d}"; render(tiles, f"{OUT}/{hid}.png"); hands.append({"id": hid, "tiles": tiles})
    # 一覧(目で確かめる用): 34種を1列ずつ
    if N == 0 or os.environ.get("CHART"):
        for k in range(0, 34, 14): render(TILES[k:k + 14], f"{OUT}/chart_{k:02d}.png")
    json.dump(hands, open(f"{OUT}/hands.json", "w"))
