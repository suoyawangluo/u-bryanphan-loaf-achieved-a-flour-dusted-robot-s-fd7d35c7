#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted kitchen robot hoists its first sourdough.

Stdlib only, deterministic. Renders at 2x and box-downsamples for clean
edges, then writes a 1024x1024 PNG to /output/entry.png (or $OUTPUT_DIR).
"""
import math
import os
import random
import struct
import zlib

SS = 2
W = H = 1024 * SS
buf = bytearray(W * H * 3)


def S(v):
    return int(round(v * SS))


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def blend_row(y, x0, x1, c, alpha):
    if alpha >= 255:
        row = y * W * 3
        buf[row + x0 * 3:row + x1 * 3] = bytes(c) * (x1 - x0)
        return
    inv = 255 - alpha
    i = (y * W + x0) * 3
    end = (y * W + x1) * 3
    r, g, b = c
    while i < end:
        buf[i] = (r * alpha + buf[i] * inv) // 255
        buf[i + 1] = (g * alpha + buf[i + 1] * inv) // 255
        buf[i + 2] = (b * alpha + buf[i + 2] * inv) // 255
        i += 3


def rect(x0, y0, x1, y1, c0, c1=None, alpha=255):
    x0, y0, x1, y1 = S(x0), S(y0), S(x1), S(y1)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(W, x1), min(H, y1)
    for y in range(y0, y1):
        t = (y - y0) / max(1, y1 - y0 - 1) if c1 else 0.0
        blend_row(y, x0, x1, lerp(c0, c1, t) if c1 else c0, alpha)


def ellipse(cx, cy, rx, ry, c0, c1=None, alpha=255):
    cx, cy, rx, ry = S(cx), S(cy), max(1, S(rx)), max(1, S(ry))
    for y in range(max(0, cy - ry), min(H, cy + ry + 1)):
        dy = (y - cy) / ry
        if abs(dy) > 1:
            continue
        dx = int(rx * math.sqrt(max(0.0, 1 - dy * dy)))
        x0, x1 = max(0, cx - dx), min(W, cx + dx + 1)
        t = (y - (cy - ry)) / max(1, 2 * ry) if c1 else 0.0
        blend_row(y, x0, x1, lerp(c0, c1, t) if c1 else c0, alpha)


def rrect(x0, y0, x1, y1, rad, c0, c1=None, alpha=255):
    x0, y0, x1, y1, rad = S(x0), S(y0), S(x1), S(y1), S(rad)
    for y in range(max(0, y0), min(H, y1)):
        if y < y0 + rad:
            dy = (y0 + rad - y) / rad
            inset = rad - int(rad * math.sqrt(max(0.0, 1 - dy * dy)))
        elif y >= y1 - rad:
            dy = (y - (y1 - rad - 1)) / rad
            inset = rad - int(rad * math.sqrt(max(0.0, 1 - dy * dy)))
        else:
            inset = 0
        t = (y - y0) / max(1, y1 - y0 - 1) if c1 else 0.0
        blend_row(y, max(0, x0 + inset), min(W, x1 - inset),
                  lerp(c0, c1, t) if c1 else c0, alpha)


def polygon(pts, c0, c1=None, alpha=255):
    pts = [(S(x), S(y)) for x, y in pts]
    ys = [p[1] for p in pts]
    y_lo, y_hi = max(0, min(ys)), min(H - 1, max(ys))
    span = max(1, max(ys) - min(ys))
    n = len(pts)
    for y in range(y_lo, y_hi + 1):
        xs = []
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        if len(xs) >= 2:
            xs.sort()
            t = (y - min(ys)) / span if c1 else 0.0
            c = lerp(c0, c1, t) if c1 else c0
            for k in range(0, len(xs) - 1, 2):
                blend_row(y, max(0, int(xs[k])), min(W, int(xs[k + 1]) + 1), c, alpha)


def blob(cx, cy, rx, ry, c0, c1=None, alpha=255, tilt=0.0, wobble=0.0, phase=0.0):
    pts = []
    for i in range(72):
        a = 2 * math.pi * i / 72
        w = 1.0 + wobble * math.sin(3 * a + phase) + 0.4 * wobble * math.sin(5 * a + phase * 2)
        x, y = rx * w * math.cos(a), ry * w * math.sin(a)
        pts.append((cx + x * math.cos(tilt) - y * math.sin(tilt),
                    cy + x * math.sin(tilt) + y * math.cos(tilt)))
    polygon(pts, c0, c1, alpha)


def line(x0, y0, x1, y1, r, c, alpha=255):
    dx, dy = x1 - x0, y1 - y0
    d = max(1.0, math.hypot(dx, dy))
    px, py = -dy / d * r, dx / d * r
    polygon([(x0 + px, y0 + py), (x1 + px, y1 + py),
             (x1 - px, y1 - py), (x0 - px, y0 - py)], c, alpha=alpha)
    ellipse(x0, y0, r, r, c, alpha=alpha)
    ellipse(x1, y1, r, r, c, alpha=alpha)


def polyline(pts, r, c, alpha=255):
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, c, alpha)


def arc(cx, cy, rx, ry, a0, a1, r, c, alpha=255):
    pts = []
    steps = 40
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    polyline(pts, r, c, alpha)


# tiny stroke font for the chalkboard
GLYPHS = {
    "1": [[(0.3, 0.25), (0.55, 0.0), (0.55, 1.0)], [(0.3, 1.0), (0.8, 1.0)]],
    "S": [[(0.8, 0.15), (0.45, 0.0), (0.15, 0.2), (0.2, 0.45), (0.8, 0.6),
           (0.85, 0.85), (0.5, 1.0), (0.15, 0.85)]],
    "T": [[(0.05, 0.0), (0.95, 0.0)], [(0.5, 0.0), (0.5, 1.0)]],
    "L": [[(0.2, 0.0), (0.2, 1.0), (0.85, 1.0)]],
    "O": [[(0.5, 0.0), (0.85, 0.15), (0.9, 0.5), (0.85, 0.85), (0.5, 1.0),
           (0.15, 0.85), (0.1, 0.5), (0.15, 0.15), (0.5, 0.0)]],
    "A": [[(0.05, 1.0), (0.5, 0.0), (0.95, 1.0)], [(0.28, 0.62), (0.72, 0.62)]],
    "F": [[(0.85, 0.0), (0.2, 0.0), (0.2, 1.0)], [(0.2, 0.48), (0.7, 0.48)]],
    "!": [[(0.5, 0.0), (0.5, 0.68)]],
    "R": [[(0.2, 1.0), (0.2, 0.0), (0.65, 0.0), (0.85, 0.22), (0.65, 0.48),
           (0.2, 0.48)], [(0.55, 0.48), (0.88, 1.0)]],
    "U": [[(0.15, 0.0), (0.15, 0.72), (0.5, 1.0), (0.85, 0.72), (0.85, 0.0)]],
}


def text(x, y, size, s, c, r=3.2):
    cx = x
    for ch in s:
        if ch == "!":
            ellipse(cx + size * 0.5, y + size * 0.92, r + 1, r + 1, c)
        for stroke in GLYPHS.get(ch, []):
            polyline([(cx + px * size, y + py * size) for px, py in stroke], r, c)
        cx += size * 0.78


INK = (74, 48, 38)
CREAM = (255, 240, 214)

# ---------- warm kitchen ----------
rect(0, 0, 1024, 1024, (250, 222, 178), (238, 190, 138))
# wall tiles, faint
for ty in range(0, 760, 92):
    rect(0, ty, 1024, ty + 3, (255, 240, 210), alpha=70)
for tx in range(46, 1024, 92):
    rect(tx, 0, tx + 3, 760, (255, 240, 210), alpha=45)
# morning glow
ellipse(512, 430, 520, 470, (255, 214, 140), alpha=52)
ellipse(512, 430, 360, 330, (255, 228, 170), alpha=46)

# arched window, left
rrect(78, 84, 338, 548, 120, (146, 96, 62))
rrect(96, 102, 320, 530, 104, (196, 228, 232), (252, 230, 184))
ellipse(258, 196, 52, 52, (255, 214, 110))
ellipse(258, 196, 78, 78, (255, 220, 130), alpha=70)
blob(178, 478, 96, 52, (150, 190, 140), (116, 166, 116), wobble=0.08, phase=1.0)
blob(282, 496, 66, 42, (134, 180, 128), (104, 156, 108), wobble=0.08, phase=3.0)
rect(202, 108, 214, 530, (146, 96, 62))
rect(96, 306, 320, 318, (146, 96, 62))
# curtains, tied back
for curt_x, curt_ph in [(116, 0.5), (300, 2.2)]:
    blob(curt_x, 232, 25, 140, (214, 110, 96), (190, 88, 78), wobble=0.10, phase=curt_ph)
    blob(curt_x, 392, 20, 62, (206, 102, 90), (184, 84, 74), wobble=0.12, phase=curt_ph + 1)
    rect(curt_x - 24, 344, curt_x + 24, 360, (250, 226, 170))
# light shaft
polygon([(320, 160), (760, 430), (700, 760), (320, 520)], (255, 232, 170), alpha=34)

# chalkboard, right, clear of the loaf
rrect(728, 62, 964, 226, 16, (122, 82, 52))
rrect(742, 76, 950, 212, 10, (52, 82, 74), (42, 70, 64))
text(786, 92, 42, "1ST", (245, 248, 238), 3.4)
text(762, 146, 44, "LOAF!", (255, 226, 150), 3.6)
# shelf with jars, below the board's droop
rect(712, 486, 962, 504, (150, 100, 62), (128, 82, 48))
for jx, jc, jh in [(734, (226, 160, 92), 68), (798, (170, 198, 170), 86),
                   (864, (232, 196, 140), 60), (912, (206, 130, 110), 78)]:
    rrect(jx, 486 - jh, jx + 42, 486, 10, jc, lerp(jc, (90, 60, 40), 0.25))
    rect(jx - 3, 486 - jh - 12, jx + 45, 486 - jh, (110, 74, 48))
    rect(jx + 7, 486 - jh + 12, jx + 14, 476, (255, 250, 235), alpha=110)
# hanging pan, far left edge
line(48, 116, 48, 176, 6, (120, 84, 56))
ellipse(48, 222, 38, 46, (104, 112, 120))
ellipse(48, 222, 29, 37, (150, 158, 166))
ellipse(38, 204, 12, 18, (196, 202, 208), alpha=160)

# countertop the tiny robot stands on
polygon([(0, 842), (1024, 842), (1024, 1024), (0, 1024)], (146, 96, 58), (112, 70, 40))
polygon([(0, 796), (1024, 796), (1024, 856), (0, 856)], (196, 140, 88), (168, 112, 64))
for gx in range(-40, 1080, 128):
    line(gx, 852, gx + 60, 1024, 3, (96, 60, 34), alpha=90)
rect(0, 796, 1024, 804, (232, 186, 128))
ellipse(512, 902, 300, 40, (70, 42, 24), alpha=80)  # robot shadow

# ---------- flour bag, tipped over (left) ----------
ellipse(196, 884, 150, 30, (70, 42, 24), alpha=70)
blob(196, 856, 128, 34, (255, 250, 238), (238, 228, 204), wobble=0.06, phase=0.7)
polygon([(96, 852), (128, 742), (238, 726), (268, 838), (220, 868), (130, 870)],
        (232, 214, 178), (204, 182, 140))
polygon([(128, 742), (238, 726), (246, 766), (136, 782)], (250, 242, 222))
ellipse(182, 806, 52, 30, (196, 150, 96))
text(136, 792, 24, "FLOUR", (255, 246, 228), 2.2)
blob(292, 862, 62, 20, (255, 252, 242), (240, 232, 210), wobble=0.1, phase=2.0)
# scoop
line(300, 838, 356, 806, 7, (150, 104, 62))
ellipse(366, 800, 30, 16, (196, 150, 96))
ellipse(366, 794, 24, 11, (255, 250, 238))

# mixing bowl (right)
ellipse(836, 888, 118, 24, (70, 42, 24), alpha=70)
polygon([(726, 796), (946, 796), (908, 880), (764, 880)], (96, 150, 158), (66, 116, 128))
ellipse(836, 796, 110, 26, (140, 192, 196))
ellipse(836, 792, 92, 20, (255, 248, 232))
blob(812, 782, 40, 16, (255, 252, 244), wobble=0.12, phase=1.4)
line(880, 790, 946, 716, 8, (160, 110, 66))
ellipse(954, 706, 20, 26, (196, 150, 96))

# ---------- robot arms (behind board, in front of wall) ----------
# left arm up to the low end of the board, right arm stretched to the high end
for sx, sy, ex, ey, hx, hy in [(392, 668, 316, 486, 338, 322),
                               (632, 668, 716, 470, 688, 262)]:
    line(sx, sy, ex, ey, 30, (92, 128, 134))            # outline pass
    line(ex, ey, hx, hy, 26, (92, 128, 134))
    line(sx, sy, ex, ey, 23, (168, 206, 202))
    line(ex, ey, hx, hy, 19, (168, 206, 202))
    ellipse(ex, ey, 30, 30, (92, 128, 134))
    ellipse(ex, ey, 23, 23, (196, 226, 218))
    ellipse(ex, ey, 9, 9, (92, 128, 134))
    # flour smears on the forearms
    blob((ex + hx) / 2, (ey + hy) / 2, 26, 40, (255, 252, 244), alpha=170,
         tilt=0.4, wobble=0.18, phase=ex)

# ---------- the board + lopsided loaf ----------
# board shadow on the wall
polygon([(262, 352), (812, 262), (812, 292), (262, 382)], (120, 76, 44), alpha=60)
# loaf drooping over the board's high end, behind the board edge
blob(706, 262, 78, 92, (176, 106, 52), (140, 78, 36), tilt=0.35, wobble=0.05, phase=1.1)
blob(722, 322, 50, 56, (196, 126, 62), (158, 92, 42), tilt=0.3, wobble=0.07, phase=2.6)
# main loaf: proud and tall on the left, sagging to the right
blob(496, 248, 228, 112, (138, 78, 36), tilt=-0.08, wobble=0.04, phase=0.4)
blob(490, 236, 222, 108, (214, 142, 74), (172, 104, 50), tilt=-0.08, wobble=0.045, phase=0.4)
blob(404, 196, 118, 76, (228, 162, 92), (206, 136, 68), tilt=-0.16, wobble=0.05, phase=1.8)
blob(430, 188, 150, 66, (238, 178, 104), (220, 152, 82), tilt=-0.12, wobble=0.05, phase=1.8)
blob(412, 168, 92, 38, (250, 206, 140), alpha=190, tilt=-0.12, wobble=0.06, phase=0.9)
# flour dusting on the crust
blob(452, 160, 104, 30, (255, 250, 238), alpha=205, tilt=-0.10, wobble=0.16, phase=1.2)
blob(572, 190, 58, 22, (255, 250, 238), alpha=170, tilt=-0.05, wobble=0.18, phase=2.9)
# scoring slashes, opening pale
for sx, sy in [(378, 202), (462, 180), (544, 190)]:
    polyline([(sx - 34, sy + 16), (sx, sy - 6), (sx + 38, sy - 18)], 9, (146, 86, 40))
    polyline([(sx - 30, sy + 12), (sx, sy - 8), (sx + 34, sy - 20)], 5, (252, 226, 178))
# board itself, tilted, loaf sliding toward the low end
polygon([(238, 330), (806, 228), (818, 262), (250, 366)], (172, 118, 70), (138, 90, 50))
polygon([(238, 330), (806, 228), (810, 240), (242, 342)], (214, 164, 106))
for t in (0.18, 0.45, 0.72):
    x = 238 + (806 - 238) * t
    y = 330 + (228 - 330) * t
    line(x, y + 6, x + 66, y - 6, 3, (120, 78, 42), alpha=130)
# the sagging cheek spills over the board's front edge
blob(648, 296, 88, 58, (150, 86, 40), tilt=0.28, wobble=0.06, phase=3.1)
blob(644, 290, 84, 55, (206, 132, 64), (168, 100, 46), tilt=0.28, wobble=0.06, phase=3.1)
arc(606, 256, 70, 46, 0.25, 2.5, 5, (140, 82, 38), alpha=170)
blob(628, 268, 40, 16, (255, 250, 238), alpha=150, tilt=0.2, wobble=0.2, phase=0.6)
# flour handprints + dust on the board
blob(330, 322, 44, 14, (255, 252, 244), alpha=190, tilt=-0.18, wobble=0.2, phase=0.3)
# fingers gripping the board's lower edge
for fx, fy in [(322, 348), (348, 342), (374, 336), (664, 292), (690, 286), (716, 280)]:
    ellipse(fx, fy, 15, 19, (92, 128, 134))
    ellipse(fx, fy - 3, 11, 15, (196, 226, 218))
    blob(fx, fy - 8, 9, 7, (255, 252, 244), alpha=200, wobble=0.2, phase=fx)

# ---------- robot body ----------
# legs + shoes, knees bent under the weight, one foot forward
line(462, 806, 448, 866, 24, (92, 128, 134))
line(562, 806, 588, 862, 24, (92, 128, 134))
line(462, 806, 448, 866, 17, (168, 206, 202))
line(562, 806, 588, 862, 17, (168, 206, 202))
blob(436, 882, 52, 24, (196, 92, 76), (164, 70, 58), wobble=0.03)
blob(606, 876, 54, 24, (196, 92, 76), (164, 70, 58), wobble=0.03)
rect(386, 894, 488, 906, (250, 240, 220))
rect(554, 888, 658, 900, (250, 240, 220))
blob(436, 868, 30, 12, (255, 252, 244), alpha=210, wobble=0.2, phase=1.0)
# torso
blob(512, 724, 148, 118, (92, 128, 134), wobble=0.02)
blob(512, 718, 140, 112, (178, 214, 208), (138, 182, 178), wobble=0.02)
ellipse(462, 664, 62, 44, (226, 242, 236), alpha=150)
# apron
polygon([(428, 646), (596, 646), (622, 820), (402, 820)], (250, 246, 234), (232, 224, 202))
polygon([(428, 646), (596, 646), (600, 690), (424, 690)], (214, 110, 96), (196, 92, 80))
line(446, 646, 470, 606, 9, (214, 110, 96))
line(578, 646, 554, 606, 9, (214, 110, 96))
rrect(472, 744, 552, 806, 12, (240, 234, 216))
arc(512, 752, 40, 30, 0.15, math.pi - 0.15, 4, (204, 192, 166))
# little heart stitched on the pocket
blob(496, 772, 13, 12, (214, 110, 96))
blob(524, 772, 13, 12, (214, 110, 96))
polygon([(484, 776), (536, 776), (510, 802)], (214, 110, 96))
# flour handprints + smears on the apron
for hx, hy, ph in [(452, 726, 0.4), (574, 720, 2.1)]:
    blob(hx, hy, 24, 20, (255, 255, 250), alpha=215, wobble=0.22, phase=ph)
    for fi in range(4):
        ellipse(hx - 16 + fi * 11, hy - 22, 5, 9, (255, 255, 250), alpha=215)
blob(512, 660, 70, 18, (255, 255, 250), alpha=150, wobble=0.2, phase=1.3)

# ---------- robot head ----------
# side knobs / ears
ellipse(340, 512, 30, 42, (92, 128, 134))
ellipse(684, 512, 30, 42, (92, 128, 134))
ellipse(340, 512, 19, 30, (214, 110, 96))
ellipse(684, 512, 19, 30, (214, 110, 96))
# head shell
rrect(348, 382, 676, 632, 96, (92, 128, 134))
rrect(358, 390, 666, 624, 90, (196, 228, 220), (152, 196, 190))
ellipse(448, 438, 96, 52, (240, 250, 246), alpha=160)
# face screen
rrect(392, 424, 632, 586, 72, (38, 62, 66), (26, 46, 52))
rrect(404, 434, 620, 512, 60, (90, 130, 132), alpha=90)
# proud squint (left eye) + wide glowing eye looking up at the loaf (right)
arc(462, 502, 34, 26, math.pi * 1.08, math.pi * 1.92, 9, (140, 240, 220))
ellipse(566, 488, 30, 38, (140, 240, 220))
ellipse(566, 476, 20, 26, (210, 255, 244))
ellipse(574, 464, 8, 10, (255, 255, 255))
# raised brow over the wide eye, determined grin
arc(566, 438, 36, 20, math.pi * 1.15, math.pi * 1.85, 7, (140, 240, 220))
arc(512, 528, 40, 30, 0.25, math.pi - 0.55, 9, (140, 240, 220))
ellipse(540, 552, 16, 10, (255, 150, 140), alpha=200)
# rosy cheeks
ellipse(428, 540, 24, 15, (255, 150, 140), alpha=170)
ellipse(600, 540, 24, 15, (255, 150, 140), alpha=170)
# flour dusted over face + shell: it lost the fight with the bag
blob(420, 442, 36, 22, (255, 252, 244), alpha=205, wobble=0.2, phase=0.8)
blob(612, 570, 34, 20, (255, 252, 244), alpha=195, wobble=0.2, phase=2.4)
blob(596, 406, 52, 20, (255, 252, 244), alpha=215, wobble=0.18, phase=1.6)
blob(372, 560, 26, 46, (255, 252, 244), alpha=175, wobble=0.2, phase=3.3)
# tiny chef hat perched on the left of the head, band clear of the flour
blob(438, 366, 58, 34, (120, 132, 138), tilt=-0.18, wobble=0.06)
blob(438, 362, 54, 32, (252, 250, 244), (230, 226, 212), tilt=-0.18, wobble=0.06)
blob(406, 348, 30, 24, (252, 250, 244), (236, 232, 218), wobble=0.08, phase=1.0)
blob(466, 344, 28, 22, (252, 250, 244), (236, 232, 218), wobble=0.08, phase=2.0)
polygon([(390, 384), (486, 368), (492, 396), (396, 412)], (214, 110, 96))
polygon([(390, 384), (486, 368), (488, 378), (392, 394)], (232, 140, 124))

# ---------- flour cloud + sparkles ----------
rng = random.Random(20261214)
for cx, cy, r, a in [(268, 420, 54, 90), (756, 392, 62, 84), (512, 150, 70, 60),
                     (196, 640, 44, 70), (830, 600, 48, 66), (350, 250, 40, 76)]:
    for _ in range(7):
        blob(cx + rng.uniform(-r, r), cy + rng.uniform(-r * 0.6, r * 0.6),
             rng.uniform(18, 42), rng.uniform(14, 30),
             (255, 252, 244), alpha=a, wobble=0.22, phase=rng.uniform(0, 6))
for _ in range(260):
    x, y = rng.uniform(60, 964), rng.uniform(60, 900)
    if 340 < x < 690 and 380 < y < 850:
        continue
    ellipse(x, y, rng.uniform(1.6, 4.2), rng.uniform(1.6, 4.2),
            (255, 252, 244), alpha=rng.randint(90, 210))
# steam curls: fresh out of the oven
for steam_x, steam_y in [(368, 128), (478, 104), (584, 122)]:
    arc(steam_x, steam_y, 20, 34, math.pi * 0.55, math.pi * 1.75, 7,
        (255, 252, 244), alpha=170)
    arc(steam_x + 8, steam_y - 44, 16, 28, math.pi * 1.25, math.pi * 2.45, 6,
        (255, 252, 244), alpha=130)
# proud sparkles around the loaf
for sx, sy, sr in [(222, 176, 24), (958, 300, 26), (688, 84, 18), (352, 72, 16)]:
    polygon([(sx, sy - sr), (sx + sr * 0.24, sy - sr * 0.24), (sx + sr, sy),
             (sx + sr * 0.24, sy + sr * 0.24), (sx, sy + sr),
             (sx - sr * 0.24, sy + sr * 0.24), (sx - sr, sy),
             (sx - sr * 0.24, sy - sr * 0.24)], (255, 214, 110))
# soft vignette
for vx, vy in [(0, 0), (1024, 0), (0, 1024), (1024, 1024)]:
    ellipse(vx, vy, 340, 340, (96, 58, 34), alpha=34)


def write_png(path):
    out_w = out_h = 1024
    raw = bytearray()
    for y in range(out_h):
        raw.append(0)
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        for x in range(out_w):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            for k in range(3):
                v = (buf[i0 + k] + buf[i0 + k + 3] + buf[i1 + k] + buf[i1 + k + 3] + 2) // 4
                raw.append(v)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", out_w, out_h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path)
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    assert struct.unpack(">II", head[16:24]) == (1024, 1024), "wrong size"
    assert size <= 1048576, f"entry.png too large: {size} bytes"
    print(f"wrote {path}: 1024x1024, {size} bytes")


if __name__ == "__main__":
    main()
