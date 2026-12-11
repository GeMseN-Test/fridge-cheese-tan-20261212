#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M.

A giant wedge of Swiss cheese sneaks onto a lettuce towel at 3 a.m. and
sunbathes under the fridge bulb, treating it as the sun -- sunglasses on,
drink beside it, sweat flying, one corner already melting off the shelf.
Behind it, the eggs and the milk sleep on. Pure standard library: the
scene is rasterised by hand and written as a PNG.
"""

import math
import os
import struct
import zlib

W = 1024
SS = 2  # supersampling factor for smooth edges
S = W * SS

# Frame buffer, RGB bytes, supersampled.
buf = bytearray(S * S * 3)


def blend_px(x, y, color, alpha):
    if 0 <= x < S and 0 <= y < S:
        i = (y * S + x) * 3
        if alpha >= 1.0:
            buf[i:i + 3] = bytes(color)
        else:
            inv = 1.0 - alpha
            buf[i] = int(buf[i] * inv + color[0] * alpha)
            buf[i + 1] = int(buf[i + 1] * inv + color[1] * alpha)
            buf[i + 2] = int(buf[i + 2] * inv + color[2] * alpha)


_lut_cache = {}


def _blend_luts(color, alpha):
    key = (color, round(alpha, 3))
    luts = _lut_cache.get(key)
    if luts is None:
        inv = 1.0 - alpha
        luts = tuple(bytes(int(v * inv + color[c] * alpha)
                           for v in range(256)) for c in range(3))
        _lut_cache[key] = luts
    return luts


def span(y, x0, x1, color, alpha=1.0):
    """Fill a horizontal span on supersampled row y."""
    if y < 0 or y >= S:
        return
    x0 = max(0, int(x0))
    x1 = min(S - 1, int(x1))
    if x1 < x0:
        return
    row = y * S * 3
    if alpha >= 1.0:
        buf[row + x0 * 3:row + (x1 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
    else:
        # blend via per-channel lookup tables, C-speed byte translation
        luts = _blend_luts(color, alpha)
        for c in range(3):
            start = row + x0 * 3 + c
            stop = row + x1 * 3 + c + 1
            buf[start:stop:3] = bytes(buf[start:stop:3]).translate(luts[c])


def polygon(points, color, alpha=1.0):
    """Scanline-fill a polygon given in 1024-space coordinates."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y_lo, y_hi = int(min(ys)), int(max(ys))
    n = len(pts)
    for y in range(y_lo, y_hi + 1):
        yc = y + 0.5
        nodes = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                nodes.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(y, nodes[i], nodes[i + 1], color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    """Filled ellipse, optionally rotated (radians)."""
    pts = []
    steps = 72
    cosr, sinr = math.cos(rot), math.sin(rot)
    for i in range(steps):
        t = 2 * math.pi * i / steps
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * cosr - ey * sinr, cy + ex * sinr + ey * cosr))
    polygon(pts, color, alpha)


def circle(cx, cy, r, color, alpha=1.0):
    ellipse(cx, cy, r, r, color, alpha)


def thick_line(x1, y1, x2, y2, width, color, alpha=1.0):
    """A capsule: rectangle plus round caps."""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
    circle(x1, y1, width / 2, color, alpha)
    circle(x2, y2, width / 2, color, alpha)


def arc(cx, cy, r, a0, a1, width, color, alpha=1.0):
    """Stroked arc from angle a0 to a1 (radians, 0 = east, ccw positive
    in maths space; screen y grows downward so angles flip visually)."""
    steps = max(8, int(abs(a1 - a0) * r / 6))
    prev = None
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        p = (cx + r * math.cos(t), cy - r * math.sin(t))
        if prev is not None:
            thick_line(prev[0], prev[1], p[0], p[1], width, color, alpha)
        prev = p


def rounded_rect(x, y, w, h, r, color, alpha=1.0):
    polygon([(x + r, y), (x + w - r, y), (x + w, y + r), (x + w, y + h - r),
             (x + w - r, y + h), (x + r, y + h), (x, y + h - r),
             (x, y + r)], color, alpha)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + w - r, y + h - r), (x + r, y + h - r)):
        circle(cx, cy, r, color, alpha)


def outline_polygon(points, width, color, alpha=1.0):
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        thick_line(x1, y1, x2, y2, width, color, alpha)


def v_gradient(top, bottom):
    for y in range(S):
        t = y / (S - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        span(y, 0, S - 1, color)


def radial_glow(cx, cy, r, color, max_alpha):
    """Soft radial glow, drawn ring by ring with falling alpha."""
    rings = 72
    for i in range(rings, 0, -1):
        t = i / rings
        alpha = max_alpha * (1 - t) ** 2.0 + 0.004
        circle(cx, cy, r * t, color, min(alpha, max_alpha))


def zzz(x, y, scale, color):
    """A sleepy Z made of three strokes."""
    w = 9 * scale
    thick_line(x, y, x + 34 * scale, y, w, color)
    thick_line(x + 34 * scale, y, x, y + 36 * scale, w, color)
    thick_line(x, y + 36 * scale, x + 34 * scale, y + 36 * scale, w, color)


def sweat_drop(x, y, size, color):
    pts = []
    for i in range(40):
        t = 2 * math.pi * i / 40
        # teardrop: narrow at the top, round at the bottom
        r = size * (0.55 + 0.45 * math.sin(t))
        pts.append((x + r * math.cos(t) * 0.72, y - size * math.cos(t)
                    - r * math.sin(t) * 0.4))
    polygon(pts, color)


# ---------------------------------------------------------------- palette
INK = (24, 26, 48)
WALL_TOP = (38, 52, 96)
WALL_BOT = (16, 22, 52)
BACK = (52, 70, 122)
SHELF = (96, 120, 168)
SHELF_EDGE = (150, 178, 220)
WARM = (255, 214, 120)
BULB = (255, 240, 190)
CHEESE = (255, 196, 46)
CHEESE_LIGHT = (255, 220, 96)
CHEESE_DARK = (232, 154, 26)
HOLE = (214, 138, 20)
RIND = (244, 124, 32)
LETTUCE = (92, 196, 92)
LETTUCE_DARK = (52, 150, 66)
SUNBURN = (244, 96, 72)
EGG = (250, 244, 228)
CARTON = (168, 132, 96)
MILK = (238, 244, 252)
MILK_CAP = (70, 130, 220)
GLASS_BLUE = (140, 210, 244)
DROP = (150, 220, 255)


def draw_background():
    v_gradient(WALL_TOP, WALL_BOT)
    # fridge back panel and side walls
    polygon([(120, 60), (904, 60), (904, 964), (120, 964)], BACK)
    polygon([(0, 0), (120, 60), (120, 964), (0, 1024)], (30, 42, 82))
    polygon([(1024, 0), (904, 60), (904, 964), (1024, 1024)], (30, 42, 82))
    polygon([(0, 0), (1024, 0), (904, 60), (120, 60)], (44, 60, 108))
    # back-panel vent slits, dim
    for i in range(5):
        rounded_rect(452, 96 + i * 22, 120, 9, 4, (40, 56, 102))
    # upper shelf (sleepers) and main shelf (the tanning deck)
    polygon([(120, 452), (904, 452), (904, 478), (120, 478)], SHELF)
    polygon([(120, 452), (904, 452), (904, 460), (120, 460)], SHELF_EDGE)
    polygon([(90, 712), (934, 712), (934, 748), (90, 748)], SHELF)
    polygon([(90, 712), (934, 712), (934, 722), (90, 722)], SHELF_EDGE)
    # lower shadow shelf
    polygon([(120, 964), (904, 964), (904, 990), (120, 990)], (34, 46, 88))


def draw_clock():
    # wall clock reading 3:00, top left
    circle(212, 196, 62, (226, 234, 248))
    circle(212, 196, 62, INK, 0.0)
    arc(212, 196, 62, 0, 2 * math.pi, 7, INK)
    for ang in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
        x = 212 + 48 * math.cos(ang)
        y = 196 - 48 * math.sin(ang)
        circle(x, y, 5, INK)
    thick_line(212, 196, 212, 158, 9, INK)          # minute hand up
    thick_line(212, 196, 248, 196, 11, INK)         # hour hand at 3
    circle(212, 196, 8, SUNBURN)


def draw_sleepers():
    # egg carton, upper left shelf, eggs asleep
    polygon([(150, 452), (176, 392), (392, 392), (418, 452)], CARTON)
    polygon([(150, 452), (418, 452), (418, 466), (150, 466)], (140, 108, 76))
    for i, ex in enumerate((205, 284, 363)):
        ellipse(ex, 368, 42, 52, EGG)
        arc(ex - 16, 372, 11, math.radians(200), math.radians(340), 5, INK)
        arc(ex + 16, 372, 11, math.radians(200), math.radians(340), 5, INK)
        ellipse(ex, 398, 9, 6, (244, 170, 160))
    zzz(424, 300, 0.85, (190, 214, 255))
    zzz(462, 262, 0.6, (160, 192, 245))

    # milk bottle, upper right shelf, asleep standing up
    polygon([(742, 452), (742, 330), (768, 292), (768, 262),
             (824, 262), (824, 292), (850, 330), (850, 452)], MILK)
    rounded_rect(760, 232, 72, 36, 8, MILK_CAP)
    rounded_rect(742, 372, 108, 52, 10, (170, 204, 244))
    arc(772, 340, 12, math.radians(200), math.radians(340), 6, INK)
    arc(820, 340, 12, math.radians(200), math.radians(340), 6, INK)
    ellipse(796, 366, 10, 7, (244, 170, 160))
    zzz(862, 250, 0.9, (190, 214, 255))
    zzz(900, 212, 0.62, (160, 192, 245))

    # a dim jar between them, lid on, also out cold
    rounded_rect(520, 356, 92, 96, 16, (120, 170, 150))
    rounded_rect(512, 330, 108, 30, 10, (210, 90, 80))
    arc(548, 404, 10, math.radians(200), math.radians(340), 5, INK)
    arc(584, 404, 10, math.radians(200), math.radians(340), 5, INK)


def draw_bulb_and_light():
    # warm cone from the bulb down onto the tanning deck
    polygon([(470, 150), (554, 150), (860, 716), (180, 716)], WARM, 0.16)
    polygon([(488, 150), (536, 150), (760, 716), (290, 716)], WARM, 0.14)
    ellipse(522, 718, 330, 34, WARM, 0.35)
    radial_glow(512, 150, 300, WARM, 0.5)
    # socket and bulb
    rounded_rect(484, 58, 56, 34, 8, (90, 100, 130))
    circle(512, 150, 58, BULB)
    circle(512, 150, 40, (255, 250, 224))
    arc(512, 150, 58, 0, 2 * math.pi, 6, (255, 196, 92))
    # sun rays: the cheese thinks this is the sun
    for ang in range(0, 360, 30):
        t = math.radians(ang)
        if 200 < ang < 340:  # keep the top clear of the socket
            continue
        x1 = 512 + 76 * math.cos(t)
        y1 = 150 - 76 * math.sin(t)
        x2 = 512 + 104 * math.cos(t)
        y2 = 150 - 104 * math.sin(t)
        thick_line(x1, y1, x2, y2, 10, (255, 205, 92))


def draw_towel_and_drink():
    # lettuce-leaf beach towel under the cheese, wavy edge
    pts = []
    for i in range(90):
        t = 2 * math.pi * i / 90
        wobble = 1 + 0.045 * math.sin(t * 9)
        pts.append((520 + 360 * wobble * math.cos(t),
                    706 + 46 * wobble * math.sin(t)))
    polygon(pts, LETTUCE_DARK)
    pts = []
    for i in range(90):
        t = 2 * math.pi * i / 90
        wobble = 1 + 0.04 * math.sin(t * 9 + 1)
        pts.append((520 + 338 * wobble * math.cos(t),
                    700 + 40 * wobble * math.sin(t)))
    polygon(pts, LETTUCE)
    arc(360, 700, 60, math.radians(180), math.radians(330), 6,
        LETTUCE_DARK, 0.7)
    arc(680, 702, 70, math.radians(200), math.radians(350), 6,
        LETTUCE_DARK, 0.7)

    # tiny drink with straw and umbrella, front-left of the cheese tip
    polygon([(128, 724), (142, 612), (232, 612), (246, 724)], GLASS_BLUE, 0.9)
    polygon([(137, 724), (148, 644), (226, 644), (237, 724)], (255, 150, 70))
    thick_line(208, 632, 252, 548, 12, SUNBURN)
    polygon([(252, 548), (178, 596), (322, 602)], (255, 92, 120))
    thick_line(252, 548, 252, 594, 6, INK)
    circle(172, 686, 15, (255, 240, 200), 0.9)
    circle(208, 660, 10, (255, 240, 200), 0.7)


def draw_cheese():
    # melt pool spreading on the shelf first
    ellipse(690, 714, 150, 20, CHEESE_DARK)
    ellipse(660, 710, 116, 15, CHEESE)

    # main wedge: tip at lower left, tall rind at the right, reclined
    wedge = [(238, 676), (700, 372), (806, 430), (828, 690), (420, 712)]
    polygon(wedge, CHEESE)
    # top face, lighter, catching the bulb light
    polygon([(238, 676), (700, 372), (806, 430), (470, 640)], CHEESE_LIGHT)
    # rind band down the tall right edge
    polygon([(700, 372), (806, 430), (828, 690), (748, 700), (736, 470),
             (660, 408)], RIND)
    outline_polygon(wedge, 9, (160, 92, 10))

    # holes
    for cx, cy, rx, ry in ((430, 612, 44, 34), (560, 540, 34, 28),
                           (352, 656, 26, 20), (640, 620, 40, 30),
                           (500, 656, 24, 18), (612, 462, 22, 18)):
        ellipse(cx, cy, rx, ry, HOLE)
        ellipse(cx - rx * 0.18, cy - ry * 0.22, rx * 0.72, ry * 0.68,
                (226, 158, 34))

    # sunburn patch on top, where the bulb hits hardest
    ellipse(618, 452, 96, 40, SUNBURN, 0.55, rot=-0.5)

    # sunglasses, tilted with the wedge
    tilt = -0.42
    for cx, cy in ((596, 500), (700, 452)):
        pts = []
        for dx, dy in ((-52, -30), (52, -30), (46, 34), (-46, 34)):
            pts.append((cx + dx * math.cos(tilt) - dy * math.sin(tilt),
                        cy + dx * math.sin(tilt) + dy * math.cos(tilt)))
        polygon(pts, INK)
        # lens shine
        thick_line(cx - 26, cy + 12, cx + 6, cy - 18, 9, (150, 190, 235))
    thick_line(640, 486, 662, 470, 13, INK)          # bridge
    thick_line(552, 518, 486, 548, 11, INK)          # strap to the tip side

    # blissful open grin and cheeks
    grin = [(618 + 36 * math.cos(math.radians(a)),
             540 - 30 * math.sin(math.radians(a)))
            for a in range(195, 346, 10)]
    polygon(grin, (120, 52, 24))
    ellipse(618, 562, 20, 9, (255, 120, 130))
    ellipse(556, 560, 20, 13, SUNBURN, 0.65)
    ellipse(690, 512, 20, 13, SUNBURN, 0.65)

    # little feet crossed at the tip
    thick_line(300, 690, 238, 724, 26, CHEESE_DARK)
    ellipse(226, 728, 30, 16, CHEESE, rot=0.4)
    thick_line(356, 696, 312, 736, 26, CHEESE_DARK)
    ellipse(300, 742, 30, 16, CHEESE, rot=0.2)

    # the melting corner: wavy drips running off the shelf front edge
    drip = [(736, 696), (806, 696), (798, 756), (786, 800), (792, 852),
            (778, 896), (758, 896), (748, 848), (740, 796), (748, 748)]
    polygon(drip, CHEESE)
    outline_polygon(drip, 7, (160, 92, 10))
    circle(768, 922, 19, CHEESE)
    # a second, shorter drip beside it
    drip2 = [(648, 706), (692, 706), (686, 772), (678, 812), (660, 812),
             (654, 768)]
    polygon(drip2, CHEESE)
    outline_polygon(drip2, 6, (160, 92, 10))
    circle(669, 834, 13, CHEESE)
    ellipse(760, 968, 58, 13, CHEESE_DARK)
    ellipse(760, 964, 44, 10, CHEESE)
    thick_line(760, 728, 756, 862, 9, CHEESE_LIGHT)

    # sweat drops flying off the sunbathing cheese
    for x, y, size in ((512, 392, 27), (438, 452, 21), (586, 330, 19)):
        sweat_drop(x, y, size, DROP)
    arc(492, 428, 70, math.radians(45), math.radians(125), 7, DROP, 0.8)


def draw_foreground():
    # door frame edge and a cold mist strip at the bottom
    polygon([(0, 1024), (0, 986), (1024, 986), (1024, 1024)], (24, 34, 72))
    ellipse(300, 972, 300, 30, (190, 220, 255), 0.16)
    ellipse(740, 980, 320, 28, (190, 220, 255), 0.13)


def render():
    draw_background()
    draw_clock()
    draw_sleepers()
    draw_bulb_and_light()
    draw_towel_and_drink()
    draw_cheese()
    draw_foreground()


def downscale():
    """Box-downscale the supersampled buffer to 1024x1024 RGB rows."""
    rows = []
    for y in range(W):
        row = bytearray(W * 3)
        base0 = (2 * y) * S * 3
        base1 = (2 * y + 1) * S * 3
        for x in range(W):
            i0 = base0 + 2 * x * 3
            i1 = base1 + 2 * x * 3
            o = x * 3
            row[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            row[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                          + buf[i1 + 4]) >> 2
            row[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                          + buf[i1 + 5]) >> 2
        rows.append(bytes(row))
    return rows


def write_png(path, rows):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + row for row in rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    render()
    rows = downscale()
    out_dir = "/output"
    if not os.path.isdir(out_dir):
        out_dir = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, rows)
    print(f"wrote {path} ({size} bytes, {W}x{W})")


if __name__ == "__main__":
    main()
