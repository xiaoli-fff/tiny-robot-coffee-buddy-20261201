#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy — deterministic entry program.

Draws one 1024x1024 PNG of a tiny robot buddy holding a cup of coffee
with a pure-stdlib vector rasterizer (no third-party deps, no network),
and writes it to /output/entry.png.

Scene: a warm morning at a cafe table. An ivory capsule robot with a
copper antenna sits behind a wooden table, both arms wrapped around an
oversized terracotta mug; latte heart on the coffee, thin steam curls,
a small potted succulent at the side, morning sun in a cream sky.
Flat vector style: big readable silhouette, warm palette, clean edges —
built to read as a game icon at small size.
"""

import hashlib
import math
import os
import struct
import zlib

S = 2                      # supersample factor (internal canvas 2048x2048)
W = H = 1024 * S

# ---------------------------------------------------------------- palette
BG_TOP = (255, 233, 196)
BG_BOT = (242, 190, 126)
SUN_HALO = (255, 239, 196)
SUN = (255, 223, 158)
GOLD = (242, 185, 92)
TABLE = (185, 122, 69)
TABLE_EDGE = (208, 154, 99)
TABLE_DARK = (169, 107, 58)
COCOA = (90, 58, 34)          # outline / dark
IVORY = (255, 246, 227)       # robot body
BELLY = (255, 231, 190)
COPPER = (201, 123, 61)
AMBER = (242, 165, 65)
EYE = (62, 39, 22)
WHITE = (255, 255, 255)
BLUSH = (242, 161, 140)
MUG = (201, 111, 63)
MUG_SHADE = (178, 90, 50)
COFFEE = (74, 46, 27)
LATTE = (247, 227, 192)
STEAM = (255, 253, 248)
LEAF = (127, 169, 107)

# ---------------------------------------------------------------- canvas
buf = [bytearray(W * 3) for _ in range(H)]


def fill_row(y, x0, x1, rgb):
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    if x1 <= x0:
        return
    buf[y][x0 * 3:x1 * 3] = bytes(rgb) * (x1 - x0)


def ellipse(cx, cy, rx, ry, rgb):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    for yy in range(max(0, cy - ry), min(H, cy + ry + 1)):
        dy = (yy - cy) / ry
        t = 1.0 - dy * dy
        if t <= 0:
            continue
        dx = int(rx * math.sqrt(t))
        fill_row(yy, cx - dx, cx + dx + 1, rgb)


def circle(cx, cy, r, rgb):
    ellipse(cx, cy, r, r, rgb)


def rect(x0, y0, x1, y1, rgb):
    x0, y0, x1, y1 = x0 * S, y0 * S, x1 * S, y1 * S
    for yy in range(max(0, y0), min(H, y1 + 1)):
        fill_row(yy, x0, x1 + 1, rgb)


def rrect(x0, y0, x1, y1, r, rgb):
    """Filled rounded rect, coords in 1024-space."""
    x0, y0, x1, y1, r = x0 * S, y0 * S, x1 * S, y1 * S, r * S
    for yy in range(max(0, y0), min(H, y1 + 1)):
        if yy < y0 + r:
            dy = (y0 + r) - yy
            dx = int(r * math.sqrt(max(0.0, 1.0 - (dy / r) ** 2)))
            xa, xb = x0 + r - dx, x1 - r + dx
        elif yy > y1 - r:
            dy = yy - (y1 - r)
            dx = int(r * math.sqrt(max(0.0, 1.0 - (dy / r) ** 2)))
            xa, xb = x0 + r - dx, x1 - r + dx
        else:
            xa, xb = x0, x1
        fill_row(yy, xa, xb + 1, rgb)


def poly(points, rgb):
    """Scanline-filled polygon, coords in 1024-space."""
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    for yy in range(max(0, min(ys)), min(H, max(ys) + 1)):
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            fill_row(yy, int(xs[i]), int(xs[i + 1]) + 1, rgb)


def chain(pts, r, rgb):
    """Thick polyline drawn as a chain of circles, 1024-space."""
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / max(1, r // 2)))
        for s in range(steps + 1):
            t = s / steps
            circle(int(x1 + (x2 - x1) * t), int(y1 + (y2 - y1) * t), r, rgb)


def quad_chain(p0, p1, p2, r, rgb, steps=48):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        pts.append((int(x), int(y)))
    chain(pts, r, rgb)


def sparkle(cx, cy, r, rgb):
    poly([(cx, cy - r), (cx + r // 4, cy - r // 4), (cx + r, cy),
          (cx + r // 4, cy + r // 4), (cx, cy + r), (cx - r // 4, cy + r // 4),
          (cx - r, cy), (cx - r // 4, cy - r // 4)], rgb)


def heart(cx, cy, r, rgb):
    """Small heart: two circles + a triangle, 1024-space."""
    circle(cx - r // 2, cy - r // 3, r // 2 + 1, rgb)
    circle(cx + r // 2, cy - r // 3, r // 2 + 1, rgb)
    poly([(cx - r, cy - r // 6), (cx + r, cy - r // 6), (cx, cy + r)], rgb)


# ---------------------------------------------------------------- scene
def draw():
    # sky: warm vertical gradient
    for y in range(H):
        t = y / (H - 1)
        rgb = tuple(int(round(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t))
                    for i in range(3))
        buf[y][:] = bytes(rgb) * W

    # morning sun + sparkles
    circle(845, 165, 128, SUN_HALO)
    circle(845, 165, 90, SUN)
    sparkle(180, 210, 16, GOLD)
    sparkle(878, 430, 11, GOLD)
    sparkle(150, 540, 11, GOLD)

    # ---- robot (behind the table) ----
    # antenna stem, then body covers its base
    rect(504, 252, 520, 340, COPPER)
    # ears (body covers inner half)
    circle(284, 560, 30, COPPER)
    circle(740, 560, 30, COPPER)
    # body outline + body
    rrect(287, 320, 737, 820, 200, COCOA)
    rrect(297, 330, 727, 810, 190, IVORY)
    # belly panel
    ellipse(512, 730, 150, 90, BELLY)
    # antenna ball + highlight
    circle(512, 232, 30, AMBER)
    circle(502, 222, 10, WHITE)
    # face
    circle(428, 492, 48, EYE)
    circle(596, 492, 48, EYE)
    circle(412, 476, 15, WHITE)
    circle(580, 476, 15, WHITE)
    ellipse(372, 568, 36, 22, BLUSH)
    ellipse(652, 568, 36, 22, BLUSH)
    quad_chain((462, 580), (512, 628), (562, 580), 11, COCOA)

    # ---- table band (covers robot's bottom edge: robot sits behind it) ----
    rect(0, 800, 1024, 1024, TABLE)
    rect(0, 800, 1024, 818, TABLE_EDGE)
    rect(0, 930, 1024, 934, TABLE_DARK)
    # shadows on the table
    ellipse(512, 848, 275, 34, TABLE_DARK)
    ellipse(512, 892, 150, 16, TABLE_DARK)
    ellipse(838, 818, 60, 12, TABLE_DARK)

    # ---- potted succulent, right side ----
    ellipse(824, 716, 14, 36, LEAF)
    ellipse(848, 706, 14, 40, LEAF)
    ellipse(862, 726, 12, 30, LEAF)
    poly([(812, 762), (864, 762), (856, 812), (820, 812)], MUG)
    rect(806, 752, 870, 766, MUG_SHADE)

    # ---- mug (in front of body, on the table) ----
    # no handle: both hands hug the cup, a handle would hide behind the arms
    rrect(384, 704, 640, 900, 44, COCOA)
    rrect(392, 712, 632, 892, 36, MUG)
    # coffee surface + latte heart
    ellipse(512, 722, 106, 24, COFFEE)
    heart(512, 722, 13, LATTE)

    # ---- arms hugging the mug + hands on its front ----
    quad_chain((315, 660), (340, 780), (440, 850), 30, COCOA)
    quad_chain((709, 660), (684, 780), (584, 850), 30, COCOA)
    quad_chain((315, 660), (340, 780), (440, 850), 22, IVORY)
    quad_chain((709, 660), (684, 780), (584, 850), 22, IVORY)
    circle(440, 850, 34, COCOA)
    circle(584, 850, 34, COCOA)
    circle(440, 850, 27, IVORY)
    circle(584, 850, 27, IVORY)

    # ---- steam curls above the coffee (rise from the mug's edges,
    # well clear of the mouth, so they read as steam, not straws) ----
    quad_chain((445, 705), (415, 665), (432, 625), 5, STEAM)
    quad_chain((580, 705), (610, 665), (593, 625), 5, STEAM)

    # ---- a couple of coffee beans on the table, left side ----
    ellipse(250, 880, 16, 11, COFFEE)
    ellipse(300, 905, 16, 11, COFFEE)


# ---------------------------------------------------------------- png out
def downsample():
    raw = bytearray()
    for y in range(1024):
        r0 = buf[2 * y]
        r1 = buf[2 * y + 1]
        row = bytearray(1024 * 3)
        for x in range(1024):
            i = x * 6
            row[x * 3] = (r0[i] + r0[i + 3] + r1[i] + r1[i + 3]) // 4
            row[x * 3 + 1] = (r0[i + 1] + r0[i + 4] + r1[i + 1] + r1[i + 4]) // 4
            row[x * 3 + 2] = (r0[i + 2] + r0[i + 5] + r1[i + 2] + r1[i + 5]) // 4
        raw += b"\x00" + row
    return bytes(raw)


def png_bytes(raw):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    draw()
    data = png_bytes(downsample())
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    print(f"wrote {path}: {len(data)} bytes "
          f"sha256={hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
