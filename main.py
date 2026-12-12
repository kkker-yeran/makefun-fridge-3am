#!/usr/bin/env python3
"""Procedural drawing: the secret 3 AM party inside a fridge.

Pure standard library. A small RGB pixel buffer, hand-written drawing
primitives (rectangles, circles, ellipses, thick lines, polygons and a
tiny dot-matrix font) and a hand-written PNG encoder (zlib + struct).
No embedded image data: every pixel is computed by the code below, so
the output is fully deterministic.
"""

import argparse
import math
import os
import struct
import zlib

WIDTH = 1024
HEIGHT = 1024

# ---------------------------------------------------------------- palette
NAVY = (11, 16, 42)
NAVY2 = (20, 28, 66)
FLOOR = (16, 20, 48)
MOON = (250, 240, 190)
STAR = (220, 230, 255)
FRIDGE_SHELL = (196, 210, 224)
FRIDGE_EDGE = (120, 140, 165)
INTERIOR_TOP = (225, 248, 255)
INTERIOR_BOTTOM = (150, 205, 235)
SHELF = (245, 252, 255)
SHELF_EDGE = (140, 185, 215)
CHEESE = (255, 190, 40)
CHEESE_DARK = (232, 150, 20)
CARROT = (245, 115, 30)
CARROT_DARK = (205, 85, 18)
LEAF = (55, 180, 85)
LEAF_DARK = (35, 140, 65)
MILK = (250, 252, 255)
MILK_BLUE = (70, 140, 230)
TOMATO = (235, 55, 55)
EGG_WHITE = (255, 250, 240)
YOLK = (255, 180, 40)
BROCCOLI = (45, 160, 80)
CAKE = (255, 170, 200)
CAKE_DARK = (225, 110, 160)
BOTTLE = (60, 200, 190)
JAR = (170, 225, 190)
PICKLE = (90, 175, 90)
BLACK = (18, 18, 28)
WHITE = (255, 255, 255)
PINK = (255, 90, 170)
CYAN = (60, 220, 255)
PURPLE = (160, 90, 255)
LIME = (170, 255, 90)
ORANGE = (255, 150, 50)
RED = (240, 60, 80)
GREY = (90, 100, 120)

# ------------------------------------------------------------ dot-matrix
# 5x7 glyphs, one string per row, '#' = lit pixel.
FONT = {
    "3": [".###.", "#...#", "....#", "..##.", "....#", "#...#", ".###."],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "M": ["#...#", "##.##", "#.#.#", "#...#", "#...#", "#...#", "#...#"],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "z": ["#####", "...#.", "..#..", ".#...", "#####"],
}


class Canvas:
    """An RGB pixel buffer with simple raster drawing primitives."""

    def __init__(self, width, height, background):
        self.width = width
        self.height = height
        self.pixels = bytearray(background * (width * height))

    def set_pixel(self, x, y, color):
        if 0 <= x < self.width and 0 <= y < self.height:
            i = (y * self.width + x) * 3
            self.pixels[i:i + 3] = bytes(color)

    def blend_pixel(self, x, y, color, alpha):
        """Alpha-blend color over the existing pixel (alpha 0..1)."""
        if 0 <= x < self.width and 0 <= y < self.height:
            i = (y * self.width + x) * 3
            for c in range(3):
                old = self.pixels[i + c]
                self.pixels[i + c] = int(old + (color[c] - old) * alpha)

    def fill_rect(self, x, y, w, h, color):
        row = bytes(color) * w
        for yy in range(max(0, y), min(self.height, y + h)):
            start = (yy * self.width + max(0, x)) * 3
            self.pixels[start:start + len(row)] = row

    def blend_rect(self, x, y, w, h, color, alpha):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.blend_pixel(xx, yy, color, alpha)

    def rounded_rect(self, x, y, w, h, radius, color):
        self.fill_rect(x + radius, y, w - 2 * radius, h, color)
        self.fill_rect(x, y + radius, w, h - 2 * radius, color)
        for cx, cy in ((x + radius, y + radius), (x + w - radius, y + radius),
                       (x + radius, y + h - radius), (x + w - radius, y + h - radius)):
            self.fill_circle(cx, cy, radius, color)

    def fill_circle(self, cx, cy, radius, color):
        r2 = radius * radius
        for yy in range(cy - radius, cy + radius + 1):
            dx = int(math.sqrt(max(0, r2 - (yy - cy) ** 2)))
            self.fill_rect(cx - dx, yy, 2 * dx + 1, 1, color)

    def blend_circle(self, cx, cy, radius, color, alpha):
        r2 = radius * radius
        for yy in range(cy - radius, cy + radius + 1):
            dx = int(math.sqrt(max(0, r2 - (yy - cy) ** 2)))
            for xx in range(cx - dx, cx + dx + 1):
                self.blend_pixel(xx, yy, color, alpha)

    def ring(self, cx, cy, radius, thickness, color):
        for step in range(360):
            angle = math.radians(step)
            for t in range(thickness):
                r = radius - t
                self.set_pixel(int(cx + r * math.cos(angle)),
                               int(cy + r * math.sin(angle)), color)

    def fill_ellipse(self, cx, cy, rx, ry, color):
        for yy in range(cy - ry, cy + ry + 1):
            frac = 1.0 - ((yy - cy) / ry) ** 2
            dx = int(rx * math.sqrt(max(0.0, frac)))
            self.fill_rect(cx - dx, yy, 2 * dx + 1, 1, color)

    def fill_polygon(self, points, color):
        """Scanline polygon fill."""
        ys = [p[1] for p in points]
        for yy in range(min(ys), max(ys) + 1):
            nodes = []
            for i in range(len(points)):
                x1, y1 = points[i]
                x2, y2 = points[(i + 1) % len(points)]
                if y1 == y2:
                    continue
                if min(y1, y2) <= yy < max(y1, y2):
                    nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                x_start, x_end = int(nodes[i]), int(nodes[i + 1])
                self.fill_rect(x_start, yy, max(1, x_end - x_start), 1, color)

    def line(self, x1, y1, x2, y2, color, thickness=4):
        """Thick line: stamp small circles along the segment."""
        length = max(1, int(math.hypot(x2 - x1, y2 - y1)))
        radius = max(1, thickness // 2)
        for i in range(length + 1):
            t = i / length
            self.fill_circle(int(x1 + (x2 - x1) * t),
                             int(y1 + (y2 - y1) * t), radius, color)

    def gradient_rect(self, x, y, w, h, top_color, bottom_color):
        for yy in range(y, y + h):
            t = (yy - y) / max(1, h - 1)
            color = tuple(int(top_color[c] + (bottom_color[c] - top_color[c]) * t)
                          for c in range(3))
            self.fill_rect(x, yy, w, 1, color)

    def text(self, x, y, string, color, scale=4):
        """Draw dot-matrix text; returns the x just past the text."""
        cursor = x
        for char in string:
            glyph = FONT.get(char)
            if glyph is None:
                cursor += 6 * scale
                continue
            for row, line in enumerate(glyph):
                for col, mark in enumerate(line):
                    if mark == "#":
                        self.fill_rect(cursor + col * scale, y + row * scale,
                                       scale, scale, color)
            cursor += 6 * scale
        return cursor


def write_png(canvas, path):
    """Encode the canvas as an 8-bit RGB PNG using only zlib/struct."""
    raw = bytearray()
    stride = canvas.width * 3
    for yy in range(canvas.height):
        raw.append(0)  # filter type: none
        raw.extend(canvas.pixels[yy * stride:(yy + 1) * stride])

    def chunk(kind, data):
        body = kind + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", canvas.width, canvas.height,
                                      8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    # Pre-write validation: fail loudly before touching disk if the
    # encoded bytes are not a PNG or would exceed the 1 MiB limit.
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("encoded output is missing the PNG signature")
    if len(png) > 1024 * 1024:
        raise ValueError(
            f"encoded PNG is {len(png)} bytes, exceeding the 1 MiB limit")
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(png)
    os.chmod(path, 0o644)
    # Post-write verification: read the file back and confirm it is
    # byte-for-byte what was encoded, so a truncated or corrupted
    # write is caught here instead of at submission time.
    with open(path, "rb") as handle:
        written = handle.read()
    if written != png:
        raise OSError(
            f"read-back mismatch for {path}: wrote {len(png)} bytes, "
            f"read {len(written)} bytes")


# ------------------------------------------------------------------ scene
def draw_room(cv):
    cv.gradient_rect(0, 0, WIDTH, HEIGHT, NAVY, NAVY2)
    cv.fill_rect(0, 930, WIDTH, HEIGHT - 930, FLOOR)
    # scattered stars outside the fridge glow
    stars = [(60, 420), (120, 520), (45, 640), (170, 740), (90, 830),
             (900, 430), (960, 560), (880, 700), (970, 800), (860, 300),
             (150, 330), (950, 350)]
    for sx, sy in stars:
        cv.fill_circle(sx, sy, 3, STAR)
        cv.line(sx - 8, sy, sx + 8, sy, STAR, 2)
        cv.line(sx, sy - 8, sx, sy + 8, STAR, 2)


def draw_window(cv):
    # moonlit window, top-left
    cv.rounded_rect(38, 48, 190, 250, 14, (60, 75, 120))
    cv.fill_rect(52, 62, 162, 222, (18, 30, 80))
    cv.fill_circle(160, 125, 42, MOON)
    cv.fill_circle(178, 112, 36, (18, 30, 80))  # crescent bite
    for sx, sy in ((80, 95), (95, 180), (70, 240), (185, 215), (120, 265)):
        cv.fill_circle(sx, sy, 3, STAR)
    cv.fill_rect(128, 62, 8, 222, (60, 75, 120))
    cv.fill_rect(52, 168, 162, 8, (60, 75, 120))


def draw_clock(cv):
    # wall clock reading exactly 3:00, top-right
    cx, cy, r = 905, 150, 78
    cv.fill_circle(cx, cy, r + 8, FRIDGE_EDGE)
    cv.fill_circle(cx, cy, r, WHITE)
    for hour in range(12):
        angle = math.radians(hour * 30 - 90)
        inner = r - (20 if hour % 3 == 0 else 13)
        cv.line(int(cx + inner * math.cos(angle)), int(cy + inner * math.sin(angle)),
                int(cx + (r - 6) * math.cos(angle)), int(cy + (r - 6) * math.sin(angle)),
                BLACK, 5 if hour % 3 == 0 else 3)
    cv.line(cx, cy, cx, cy - 52, BLACK, 9)       # minute hand up: :00
    cv.line(cx, cy, cx + 44, cy, RED, 11)        # hour hand right: 3
    cv.fill_circle(cx, cy, 9, BLACK)


def draw_fridge(cv):
    # open fridge shell with a cold glowing interior
    cv.blend_circle(512, 520, 470, CYAN, 0.10)   # light spill
    cv.rounded_rect(238, 66, 548, 898, 36, FRIDGE_SHELL)
    cv.rounded_rect(238, 66, 548, 898, 36, FRIDGE_SHELL)
    cv.gradient_rect(272, 100, 480, 830, INTERIOR_TOP, INTERIOR_BOTTOM)
    # cold mist pooling at the bottom
    for mx, my, mr in ((360, 880, 90), (520, 905, 110), (680, 880, 90)):
        cv.blend_circle(mx, my, mr, WHITE, 0.35)
    # shelves
    for shelf_y in (392, 622, 852):
        cv.fill_rect(272, shelf_y, 480, 14, SHELF)
        cv.fill_rect(272, shelf_y + 14, 480, 5, SHELF_EDGE)
    # door hint on the right edge with a handle
    cv.fill_rect(752, 100, 34, 830, (175, 195, 215))
    cv.rounded_rect(760, 420, 14, 180, 7, FRIDGE_EDGE)


def draw_magnets(cv):
    # colourful magnet tiles spelling 3AM across the top frame
    tiles = [("3", RED), ("A", ORANGE), ("M", PURPLE)]
    x = 408
    for char, color in tiles:
        cv.rounded_rect(x, 18, 62, 62, 12, color)
        cv.text(x + 13, 30, char, WHITE, scale=6)
        x += 74


def draw_disco_ball(cv):
    cx, cy, r = 512, 205, 58
    cv.line(cx, 100, cx, cy - r, GREY, 4)
    # light beams first, so dancers stand in front of them
    for tx, ty, color in ((330, 390, PINK), (700, 390, CYAN),
                          (380, 620, PURPLE), (660, 620, LIME)):
        cv.blend_circle(tx, ty, 46, color, 0.30)
        for step in range(24):
            t = step / 24
            cv.blend_circle(int(cx + (tx - cx) * t), int(cy + (ty - cy) * t),
                            6 + step, color, 0.10)
    cv.fill_circle(cx, cy, r, (200, 215, 235))
    # mirrored tiles: a deterministic grid clipped to the ball
    tile_colors = [CYAN, PINK, WHITE, PURPLE, LIME, ORANGE]
    index = 0
    for ty in range(cy - r + 8, cy + r - 8, 18):
        for tx in range(cx - r + 8, cx + r - 8, 18):
            if math.hypot(tx + 7 - cx, ty + 7 - cy) < r - 6:
                cv.fill_rect(tx, ty, 14, 14, tile_colors[index % len(tile_colors)])
                index += 1
    cv.fill_circle(cx - 20, cy - 24, 10, WHITE)


def sunglasses(cv, cx, cy, width=86):
    half = width // 2
    cv.rounded_rect(cx - half, cy - 16, half - 4, 34, 10, BLACK)
    cv.rounded_rect(cx + 4, cy - 16, half - 4, 34, 10, BLACK)
    cv.fill_rect(cx - 8, cy - 8, 16, 7, BLACK)
    cv.line(cx - half, cy - 6, cx - half - 22, cy - 16, BLACK, 6)
    cv.line(cx + half, cy - 6, cx + half + 22, cy - 16, BLACK, 6)
    cv.line(cx - half + 8, cy + 10, cx - half + 26, cy - 10, WHITE, 5)
    cv.line(cx + 14, cy + 10, cx + 32, cy - 10, WHITE, 5)


def smile(cv, cx, cy, radius, color=BLACK):
    for step in range(200, 341, 4):
        angle = math.radians(step)
        cv.fill_circle(int(cx + radius * math.cos(angle)),
                       int(cy - radius * math.sin(angle) * 0.7), 4, color)


def draw_cheese(cv):
    # DJ cheese wedge, centre stage on the middle shelf, wearing shades
    cx, base = 430, 622
    # dancing legs and shoes
    cv.line(cx - 40, base - 6, cx - 66, base + 34, BLACK, 11)
    cv.line(cx + 46, base - 6, cx + 84, base + 18, BLACK, 11)
    cv.fill_ellipse(cx - 74, base + 40, 24, 11, RED)
    cv.fill_ellipse(cx + 94, base + 22, 24, 11, RED)
    # wedge body
    cv.fill_polygon([(cx - 118, base), (cx + 118, base), (cx + 30, base - 185)], CHEESE)
    cv.fill_polygon([(cx + 30, base - 185), (cx + 118, base), (cx + 84, base)], CHEESE_DARK)
    # holes
    for hx, hy, hr in ((cx - 62, base - 42, 20), (cx + 8, base - 30, 15),
                       (cx - 8, base - 108, 13), (cx + 52, base - 66, 11)):
        cv.fill_circle(hx, hy, hr, CHEESE_DARK)
    # arms up in the air
    cv.line(cx - 88, base - 70, cx - 150, base - 150, BLACK, 11)
    cv.line(cx + 78, base - 84, cx + 142, base - 168, BLACK, 11)
    cv.fill_circle(cx - 152, base - 154, 13, WHITE)
    cv.fill_circle(cx + 144, base - 172, 13, WHITE)
    # party hat
    cv.fill_polygon([(cx - 8, base - 178), (cx + 52, base - 178), (cx + 30, base - 252)], PINK)
    cv.fill_circle(cx + 30, base - 256, 14, CYAN)
    sunglasses(cv, cx - 2, base - 118, width=104)
    smile(cv, cx - 2, base - 62, 30)


def draw_carrot(cv):
    # carrot doing a high kick on the top shelf
    cx, base = 655, 392
    cv.line(cx - 12, base - 4, cx - 40, base + 34, BLACK, 10)
    cv.line(cx + 14, base - 4, cx + 62, base - 26, BLACK, 10)  # kick!
    cv.fill_ellipse(cx - 48, base + 40, 22, 10, PURPLE)
    cv.fill_ellipse(cx + 74, base - 30, 22, 10, PURPLE)
    # leafy hair
    for dx, tilt in ((-34, -46), (0, -62), (34, -46)):
        cv.fill_polygon([(cx + dx - 14, base - 196), (cx + dx + 14, base - 196),
                         (cx + dx + tilt, base - 262)], LEAF)
    # tapered body
    cv.fill_polygon([(cx - 52, base - 198), (cx + 52, base - 198),
                     (cx + 10, base), (cx - 10, base)], CARROT)
    for ry, rw in ((base - 150, 34), (base - 104, 26), (base - 58, 17)):
        cv.line(cx - rw, ry, cx + rw - 14, ry + 8, CARROT_DARK, 6)
    # arms: one up, one out
    cv.line(cx - 40, base - 140, cx - 104, base - 196, BLACK, 10)
    cv.line(cx + 40, base - 140, cx + 100, base - 104, BLACK, 10)
    cv.fill_circle(cx - 106, base - 200, 12, WHITE)
    cv.fill_circle(cx + 102, base - 102, 12, WHITE)
    # happy face
    cv.fill_circle(cx - 20, base - 168, 7, BLACK)
    cv.fill_circle(cx + 20, base - 168, 7, BLACK)
    cv.fill_ellipse(cx, base - 138, 16, 11, BLACK)
    cv.fill_ellipse(cx, base - 134, 10, 6, PINK)
    cv.fill_circle(cx - 38, base - 146, 9, (255, 160, 140))
    cv.fill_circle(cx + 38, base - 146, 9, (255, 160, 140))


def draw_milk(cv):
    # milk carton fast asleep on the bottom shelf while the party rages
    x, base = 322, 852
    cv.rounded_rect(x, base - 168, 108, 168, 10, MILK)
    cv.fill_polygon([(x, base - 168), (x + 108, base - 168), (x + 54, base - 214)], MILK_BLUE)
    cv.fill_rect(x, base - 96, 108, 46, MILK_BLUE)
    cv.fill_circle(x + 54, base - 73, 17, WHITE)
    # closed sleepy eyes and a tiny open mouth
    cv.line(x + 22, base - 128, x + 40, base - 122, BLACK, 5)
    cv.line(x + 68, base - 122, x + 86, base - 128, BLACK, 5)
    cv.fill_ellipse(x + 54, base - 106, 8, 11, BLACK)
    # night cap with a drooping tip
    cv.fill_polygon([(x + 8, base - 196), (x + 84, base - 196), (x + 108, base - 258)], PURPLE)
    cv.fill_circle(x + 110, base - 260, 13, MOON)
    # drifting Zzz, growing as they float away
    cv.text(x + 118, base - 150, "z", MILK_BLUE, scale=4)
    cv.text(x + 150, base - 185, "Z", MILK_BLUE, scale=5)
    cv.text(x + 188, base - 225, "Z", PURPLE, scale=6)


def draw_supporting_cast(cv):
    # tomato with a bow tie, top shelf left
    cx, cy = 368, 330
    cv.fill_circle(cx, cy, 58, TOMATO)
    cv.fill_polygon([(cx - 30, cy - 50), (cx + 30, cy - 50), (cx, cy - 82)], LEAF_DARK)
    cv.line(cx, cy - 56, cx + 8, cy - 88, LEAF_DARK, 7)
    cv.fill_circle(cx - 20, cy - 12, 7, BLACK)
    cv.fill_circle(cx + 20, cy - 12, 7, BLACK)
    smile(cv, cx, cy + 18, 22)
    cv.fill_polygon([(cx, cy + 44), (cx - 34, cy + 30), (cx - 34, cy + 58)], CYAN)
    cv.fill_polygon([(cx, cy + 44), (cx + 34, cy + 30), (cx + 34, cy + 58)], CYAN)
    cv.fill_circle(cx, cy + 44, 8, PURPLE)
    cv.line(cx - 54, cy + 6, cx - 92, cy - 34, BLACK, 9)
    cv.fill_circle(cx - 94, cy - 38, 11, WHITE)

    # broccoli waving from the middle shelf, right side
    cx, base = 682, 622
    cv.fill_rect(cx - 14, base - 74, 28, 74, (140, 205, 140))
    for bx, by, br in ((cx, base - 128, 52), (cx - 46, base - 96, 38),
                       (cx + 46, base - 96, 38)):
        cv.fill_circle(bx, by, br, BROCCOLI)
    cv.fill_circle(cx - 18, base - 122, 7, BLACK)
    cv.fill_circle(cx + 18, base - 122, 7, BLACK)
    smile(cv, cx, base - 98, 20)
    cv.line(cx + 40, base - 60, cx + 92, base - 118, BLACK, 9)
    cv.fill_circle(cx + 94, base - 122, 11, WHITE)

    # fried egg dancing on the bottom shelf, centre
    cx, cy = 545, 788
    cv.fill_ellipse(cx, cy, 78, 56, EGG_WHITE)
    cv.fill_ellipse(cx + 30, cy + 26, 46, 30, EGG_WHITE)
    cv.fill_circle(cx, cy - 6, 34, YOLK)
    cv.fill_circle(cx - 12, cy - 14, 6, BLACK)
    cv.fill_circle(cx + 12, cy - 14, 6, BLACK)
    smile(cv, cx, cy + 12, 16)
    cv.line(cx - 66, cy + 6, cx - 104, cy - 36, BLACK, 9)
    cv.line(cx + 66, cy + 6, cx + 104, cy - 36, BLACK, 9)

    # soda bottle shaking its fizz, bottom shelf right
    cx, base = 692, 852
    cv.rounded_rect(cx - 34, base - 150, 68, 150, 16, BOTTLE)
    cv.fill_rect(cx - 15, base - 196, 30, 52, BOTTLE)
    cv.fill_rect(cx - 18, base - 212, 36, 18, RED)
    cv.fill_rect(cx - 34, base - 96, 68, 44, WHITE)
    cv.fill_circle(cx, base - 74, 14, RED)
    for bx, by in ((cx - 46, base - 230), (cx + 8, base - 248), (cx + 48, base - 224)):
        cv.ring(bx, by, 12, 4, CYAN)

    # pickle jar spectating on the top shelf, centre-left
    cx, base = 512, 392
    cv.rounded_rect(cx - 40, base - 118, 80, 118, 12, JAR)
    cv.fill_rect(cx - 44, base - 140, 88, 24, RED)
    for px in (cx - 20, cx + 2, cx + 22):
        cv.rounded_rect(px - 9, base - 104, 18, 88, 9, PICKLE)
    cv.fill_circle(cx - 14, base - 78, 5, BLACK)
    cv.fill_circle(cx + 14, base - 78, 5, BLACK)


def draw_confetti_and_notes(cv):
    # deterministic confetti inside the fridge
    colors = [PINK, CYAN, LIME, ORANGE, PURPLE, RED]
    spots = [(320, 180), (420, 140), (620, 150), (715, 230), (345, 470),
             (610, 460), (730, 520), (330, 690), (470, 680), (640, 700),
             (725, 760), (400, 300), (575, 300), (300, 560), (705, 330)]
    for i, (sx, sy) in enumerate(spots):
        cv.fill_rect(sx, sy, 14, 7, colors[i % len(colors)])
        cv.fill_circle(sx + 22, sy + 16, 5, colors[(i + 2) % len(colors)])
    # musical notes floating out of the fridge
    for nx, ny, color in ((300, 250, PINK), (728, 150, CYAN), (640, 540, PURPLE)):
        cv.fill_ellipse(nx, ny, 14, 10, color)
        cv.fill_rect(nx + 11, ny - 52, 6, 54, color)
        cv.fill_polygon([(nx + 11, ny - 52), (nx + 38, ny - 40),
                         (nx + 38, ny - 22), (nx + 11, ny - 34)], color)


def draw_cat(cv):
    # black cat outside, sitting in the cold light, watching the party
    cx, base = 898, 958
    cv.fill_ellipse(cx, base - 62, 62, 72, BLACK)          # body
    cv.fill_circle(cx, base - 168, 48, BLACK)              # head
    cv.fill_polygon([(cx - 42, base - 196), (cx - 14, base - 196),
                     (cx - 40, base - 246)], BLACK)        # ears
    cv.fill_polygon([(cx + 14, base - 196), (cx + 42, base - 196),
                     (cx + 40, base - 246)], BLACK)
    cv.fill_polygon([(cx - 34, base - 202), (cx - 20, base - 202),
                     (cx - 33, base - 228)], PINK)
    cv.fill_polygon([(cx + 20, base - 202), (cx + 34, base - 202),
                     (cx + 33, base - 228)], PINK)
    # glowing eyes fixed on the fridge
    cv.fill_ellipse(cx - 19, base - 170, 9, 13, LIME)
    cv.fill_ellipse(cx + 15, base - 170, 9, 13, LIME)
    cv.fill_rect(cx - 21, base - 182, 4, 24, BLACK)
    cv.fill_rect(cx + 13, base - 182, 4, 24, BLACK)
    cv.fill_polygon([(cx - 6, base - 146), (cx + 4, base - 146), (cx - 1, base - 138)], PINK)
    # tail curling around the paws
    for step in range(40):
        t = step / 40
        angle = math.radians(200 - 190 * t)
        tx = int(cx + 84 * math.cos(angle))
        ty = int(base - 26 + 30 * math.sin(angle))
        cv.fill_circle(tx, ty, 13, BLACK)
    cv.fill_ellipse(cx - 34, base - 6, 26, 12, BLACK)
    cv.fill_ellipse(cx + 30, base - 6, 26, 12, BLACK)


def draw_scene():
    cv = Canvas(WIDTH, HEIGHT, NAVY)
    draw_room(cv)
    draw_window(cv)
    draw_clock(cv)
    draw_fridge(cv)
    draw_disco_ball(cv)
    draw_supporting_cast(cv)
    draw_carrot(cv)
    draw_cheese(cv)
    draw_milk(cv)
    draw_confetti_and_notes(cv)
    draw_magnets(cv)
    draw_cat(cv)
    return cv


def main():
    parser = argparse.ArgumentParser(description="Draw the 3 AM fridge party.")
    parser.add_argument("--output", default="/output/entry.png",
                        help="where to write the PNG (default /output/entry.png)")
    args = parser.parse_args()
    write_png(draw_scene(), args.output)


if __name__ == "__main__":
    main()
