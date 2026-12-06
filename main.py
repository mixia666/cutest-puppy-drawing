#!/usr/bin/env python3
"""Draw the Cutest Puppy — a program that draws one cute puppy picture.

Draws an original golden-retriever puppy, entirely with code, to
/output/entry.png (or $MAKEFUN_OUTPUT_DIR/entry.png for local runs).
Pure standard library: no third-party packages, no network, no files read.
The picture is 1024x1024 PNG, well under the 1 MiB gate cap.

Run locally:  mkdir -p out && MAKEFUN_OUTPUT_DIR=out python3 main.py
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
SS = 2  # supersample factor: draw at 2048, downsample to 1024


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def set(self, x, y, rgb):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(rgb)

    def hline(self, x0, x1, y, rgb):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(rgb) * n

    def vgrad(self, top, bottom):
        for y in range(self.h):
            t = y / max(1, self.h - 1)
            rgb = tuple(round(top[c] + (bottom[c] - top[c]) * t) for c in range(3))
            self.hline(0, self.w - 1, y, rgb)

    def radial_glow(self, cx, cy, r, rgb, strength=0.55):
        """Soft radial glow: blends `rgb` towards the canvas, strongest at centre."""
        x0, y0 = max(0, int(cx - r)), max(0, int(cy - r))
        x1, y1 = min(self.w - 1, int(cx + r)), min(self.h - 1, int(cy + r))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                d = math.hypot(x - cx, y - cy) / r
                if d >= 1:
                    continue
                a = (1 - d * d) * strength
                i = (y * self.w + x) * 3
                for c in range(3):
                    self.px[i + c] = round(self.px[i + c] * (1 - a) + rgb[c] * a)

    def ellipse(self, cx, cy, rx, ry, rgb):
        for y in range(max(0, int(cy - ry)), min(self.h - 1, int(cy + ry)) + 1):
            dy = (y - cy) / ry
            dx = rx * math.sqrt(max(0.0, 1 - dy * dy))
            self.hline(int(cx - dx), int(cx + dx), y, rgb)

    def soft_ellipse(self, cx, cy, rx, ry, rgb, alpha=0.5, feather=0.35):
        """Ellipse with a feathered edge, alpha-blended onto the canvas."""
        x0, y0 = max(0, int(cx - rx)), max(0, int(cy - ry))
        x1, y1 = min(self.w - 1, int(cx + rx)), min(self.h - 1, int(cy + ry))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                d = math.hypot((x - cx) / rx, (y - cy) / ry)
                if d >= 1:
                    continue
                a = alpha if d <= 1 - feather else alpha * (1 - d) / feather
                i = (y * self.w + x) * 3
                for c in range(3):
                    self.px[i + c] = round(self.px[i + c] * (1 - a) + rgb[c] * a)

    def polygon(self, pts, rgb):
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h - 1, int(max(ys))) + 1):
            xs = []
            n = len(pts)
            for k in range(n):
                x1, y1 = pts[k]
                x2, y2 = pts[(k + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.hline(int(math.ceil(xs[k])), int(math.floor(xs[k + 1])), y, rgb)

    def thick_line(self, x1, y1, x2, y2, width, rgb):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L * width / 2, dx / L * width / 2
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], rgb)
        self.ellipse(x1, y1, width / 2, width / 2, rgb)
        self.ellipse(x2, y2, width / 2, width / 2, rgb)

    def arc(self, cx, cy, r, a0, a1, width, rgb, steps=48):
        pts = [(cx + r * math.cos(a0 + (a1 - a0) * k / steps),
                cy + r * math.sin(a0 + (a1 - a0) * k / steps)) for k in range(steps + 1)]
        for k in range(steps):
            self.thick_line(pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1], width, rgb)


def downsample(src, w, h):
    """Average 2x2 blocks of a 2x canvas into a 1x canvas (bytes)."""
    out = bytearray(w * h * 3)
    sw = w * 2
    for y in range(h):
        r0 = (2 * y) * sw * 3
        r1 = (2 * y + 1) * sw * 3
        for x in range(w):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            o = (y * w + x) * 3
            for c in range(3):
                out[o + c] = (src.px[i0 + c] + src.px[i0 + 3 + c] +
                              src.px[i1 + c] + src.px[i1 + 3 + c]) // 4
    return out


def write_png(path, rgb, w, h):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = bytearray(b"\x89PNG\r\n\x1a\n")
    png += struct.pack(">I", 13) + b"IHDR" + struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png += struct.pack(">I", zlib.crc32(b"IHDR" + struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) & 0xffffffff)
    data = zlib.compress(bytes(raw), 6)
    png += struct.pack(">I", len(data)) + b"IDAT" + data
    png += struct.pack(">I", zlib.crc32(b"IDAT" + data) & 0xffffffff)
    png += struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND") & 0xffffffff)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ---------------------------------------------------------------- drawing
# Colours
GOLD = (235, 180, 92)       # golden retriever fur
GOLD_D = (205, 140, 58)     # darker golden (ears, shading)
GOLD_L = (250, 214, 150)    # light golden (muzzle, chest)
CREAM = (255, 238, 205)
PINK = (255, 150, 165)
PINK_D = (240, 110, 130)
DARK = (52, 38, 28)
WHITE = (255, 255, 255)
SKY_T = (186, 226, 248)
SKY_B = (235, 247, 253)
GRASS = (140, 200, 120)
GRASS_D = (110, 175, 95)

S = SS  # scale helper: all coordinates below are in 1024 space, scaled by SS


def cloud(c, cx, cy, sc, s):
    for (ox, oy, r) in [(0, 0, 46), (-42, 12, 34), (42, 12, 36), (-18, -16, 30), (20, -14, 28)]:
        c.ellipse(s(cx + ox * sc), s(cy + oy * sc), s(r * sc), s(r * sc * 0.85), WHITE)


def draw():
    c = Canvas(W * SS, H * SS)
    s = lambda v: v * SS

    # Sky: pale blue gradient, sun with glow, clouds.
    c.vgrad(SKY_T, SKY_B)
    c.radial_glow(s(845), s(150), s(150), (255, 244, 190), 0.85)
    c.ellipse(s(845), s(150), s(62), s(62), (255, 226, 120))
    cloud(c, 170, 150, 1.0, s)
    cloud(c, 700, 90, 0.7, s)
    cloud(c, 880, 330, 0.6, s)

    # Grass band at the bottom, with a few flowers.
    for y in range(int(830 * SS), H * SS):
        t = (y / SS - 830) / (H - 830)
        rgb = tuple(round(GRASS[ch] + (GRASS_D[ch] - GRASS[ch]) * t) for ch in range(3))
        c.hline(0, W * SS - 1, y, rgb)
    c.ellipse(s(512), s(838), s(430), s(26), (158, 212, 132))  # hill crest
    for (fx, fy, col) in [(150, 900, (255, 255, 255)), (880, 920, (255, 210, 220)),
                          (90, 950, (255, 230, 150)), (940, 870, (255, 255, 255)),
                          (250, 960, (255, 210, 220))]:
        for (ox, oy) in [(0, -9), (0, 9), (-9, 0), (9, 0)]:
            c.ellipse(s(fx + ox), s(fy + oy), s(7), s(7), col)
        c.ellipse(s(fx), s(fy), s(6), s(6), (255, 200, 60))
    # A butterfly above the grass, right side.
    c.ellipse(s(835), s(700), s(16), s(22), (255, 160, 190))
    c.ellipse(s(865), s(700), s(16), s(22), (255, 190, 110))
    c.thick_line(s(850), s(700), s(850), s(730), s(4), DARK)

    # Soft shadow under the puppy.
    c.soft_ellipse(s(512), s(935), s(290), s(46), (60, 110, 60), alpha=0.25, feather=0.7)

    # Floppy ears (behind the head): long, hanging down well outside the
    # head's outline so they read as ears, not bumps.
    c.polygon([(s(310), s(320)), (s(215), s(430)), (s(225), s(660)),
               (s(300), s(700)), (s(350), s(690)), (s(375), s(480))], GOLD_D)
    c.polygon([(s(714), s(320)), (s(809), s(430)), (s(799), s(660)),
               (s(724), s(700)), (s(674), s(690)), (s(649), s(480))], GOLD_D)
    c.ellipse(s(262), s(680), s(44), s(28), GOLD_D)
    c.ellipse(s(762), s(680), s(44), s(28), GOLD_D)

    # Head: big round golden face.
    c.ellipse(s(512), s(470), s(250), s(235), GOLD)
    # Forehead tuft.
    c.polygon([(s(470), s(250)), (s(512), s(200)), (s(554), s(250))], GOLD_L)
    c.polygon([(s(492), s(252)), (s(512), s(222)), (s(532), s(252))], GOLD)
    # Cheek fluff.
    c.ellipse(s(300), s(560), s(66), s(52), GOLD)
    c.ellipse(s(724), s(560), s(66), s(52), GOLD)

    # Muzzle: cream patch, black nose, open happy mouth, pink tongue.
    c.ellipse(s(512), s(590), s(130), s(95), CREAM)
    c.ellipse(s(512), s(545), s(52), s(36), (40, 30, 24))  # nose
    c.ellipse(s(490), s(534), s(12), s(8), (120, 110, 105))  # nose shine
    c.thick_line(s(512), s(578), s(512), s(600), s(6), DARK)
    c.ellipse(s(512), s(625), s(58), s(34), (90, 55, 45))  # open mouth
    c.ellipse(s(512), s(638), s(34), s(22), PINK)  # tongue
    c.ellipse(s(512), s(630), s(18), s(10), PINK_D)

    # Eyes: huge dark round puppy eyes with big highlights.
    for ex in (400, 624):
        c.ellipse(s(ex), s(430), s(58), s(62), WHITE)
        c.ellipse(s(ex), s(434), s(44), s(48), (58, 40, 32))
        c.ellipse(s(ex), s(434), s(20), s(22), (20, 14, 10))
        c.ellipse(s(ex - 16), s(412), s(14), s(14), WHITE)
        c.ellipse(s(ex + 16), s(452), s(6), s(6), WHITE)

    # Eyebrow dots and blush.
    c.ellipse(s(400), s(350), s(16), s(10), GOLD_L)
    c.ellipse(s(624), s(350), s(16), s(10), GOLD_L)
    c.soft_ellipse(s(345), s(520), s(38), s(24), PINK, alpha=0.4, feather=0.7)
    c.soft_ellipse(s(679), s(520), s(38), s(24), PINK, alpha=0.4, feather=0.7)

    # Body: chest and front paws peeking at the bottom.
    c.ellipse(s(512), s(830), s(215), s(150), GOLD)
    c.ellipse(s(512), s(860), s(130), s(95), GOLD_L)
    c.ellipse(s(420), s(925), s(70), s(40), GOLD)
    c.ellipse(s(604), s(925), s(70), s(40), GOLD)
    c.ellipse(s(420), s(930), s(44), s(22), CREAM)
    c.ellipse(s(604), s(930), s(44), s(22), CREAM)
    for px in (400, 420, 440):
        c.thick_line(s(px), s(938), s(px), s(955), s(4), GOLD_D)
    for px in (584, 604, 624):
        c.thick_line(s(px), s(938), s(px), s(955), s(4), GOLD_D)

    return downsample(c, W, H)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    rgb = draw()
    path = os.path.join(out_dir, "entry.png")
    n = write_png(path, rgb, W, H)
    print(f"wrote {path}: {W}x{H}, {n} bytes")
    if n > 1048576:
        print("WARNING: over the 1 MiB gate cap")
    if W > 1024 or H > 1024:
        print("WARNING: over the 1024x1024 gate cap")


if __name__ == "__main__":
    main()
