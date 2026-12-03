#!/usr/bin/env python3
"""
Generates every animation and picture of the Sip Time app. Nothing is read from disk: each pixel is computed
here and the random parts use fixed seeds, so two runs give identical files.

    src/animations/mug.anim      idle, pour, hot, golden, hurry, cold, done
    src/images/back_idle.png, back_hot.png, back_golden.png, back_hurry.png, back_cold.png
                                 the big mug of the back display, 56x72, gray + alpha
    src/images/icon_source.png   16x16 RGBA, the mug the app icons are made from
    tools/sheets/*.png           every section enlarged, to look at without a bar (not committed)

The animation is 72x16 at 25 fps for the front display. Run it with the project's Python (3.14 + Pillow):

    ../../.tools/venv/bin/python tools/make_art.py

The .anim file is packed with the firmware's own encoder (scripts/seq2anim.py). FIRMWARE points at a copy of
busybar-firmware; without it the copy in <busybar>/.tools is used.

The mug is drawn cut open: a cream outline, 11x9 px with a handle on its right, at x 2..15, y 7..15, and the drink
inside it in the color of the state. The steam has the seven rows above it. Mug, steam and sparkles stay in
x 0..17 in every frame of every section; from x 18 on everything is transparent, that is the app's text.
  idle    the empty mug; a twinkle inside it, then one on its rim
  pour    a stream fills the mug with a red-hot drink, and the first steam rises: ends on hot's first frame
  hot     three tall, fast columns of steam and flying embers over a red drink that bubbles
  golden  two slow, wavy wisps of golden steam over a golden drink, and a twinkle beside them
  hurry   one thin wisp left; the amber drink pulses twice a loop and the mug rattles once
  cold    no steam, an icy mug and a blue drink; frost twinkles above it and it shivers once a loop
  done    the mug is lifted, tipped and emptied, set down, and a heart pops: ends on idle's first frame
The mug's outline is at the same pixels in every section but for hurry's rattle, cold's shiver and done's sip, so
the app can change sections on any frame.
The animation only uses fully opaque or fully transparent pixels and a small fixed set of colors: frames are stored
as differences, and a color seen before costs one byte.
"""

import hashlib
import json
import math
import os
import random
import struct
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
APP = HERE.parent
FIRMWARE = Path(os.environ.get("FIRMWARE", Path(__file__).resolve().parents[3] / ".tools/busybar-firmware"))
SHEETS = HERE / "sheets"

W, H = 72, 16
FPS = 25
CLEAR = (0, 0, 0, 0)
ART_W = 18  # the art has x 0..17; from here on the frames are empty


def rgb(hex_color):
    """An opaque color from '#RRGGBB'."""
    red, green, blue = bytes.fromhex(hex_color.lstrip("#"))
    return (red, green, blue, 255)


def nearest(value):
    """Rounds halves up, so a wave steps the same way on both of its sides."""
    return math.floor(value + 0.5)


class Bitmap:
    """A small picture kept as the pixels that are lit: {(x, y): color}. Everything else is transparent."""

    def __init__(self, width=W, height=H):
        self.width, self.height = width, height
        self.lit = {}

    def plot(self, x, y, color):
        """Lights one pixel; outside the picture nothing happens."""
        if 0 <= x < self.width and 0 <= y < self.height:
            self.lit[(x, y)] = color

    def stamp(self, sprite, x, y, palette):
        """Draws a sprite (rows of palette keys, '.' is nothing) with its top left corner at x, y."""
        for j, row in enumerate(sprite):
            for i, key in enumerate(row):
                if key != ".":
                    self.plot(x + i, y + j, palette[key])

    def picture(self):
        """The bitmap as an RGBA image."""
        im = Image.new("RGBA", (self.width, self.height), CLEAR)
        for at, color in self.lit.items():
            im.putpixel(at, color)
        return im

    def colors(self):
        return set(self.lit.values())

    def lit_in(self, first, last):
        """True if a pixel is lit in the columns first..last."""
        return any(first <= px <= last for px, _ in self.lit)

    def __eq__(self, other):
        return (self.width, self.height, self.lit) == (other.width, other.height, other.lit)


# ------------------------------------------------------------------------------------------------------- the mug

MUG_X, MUG_Y = 2, 7  # the top left corner of the mug
RIM_Y = MUG_Y  # the open row between the walls; the steam starts here
FULL = 7  # rows of drink in a full mug: y 8..14

# The mug cut open, with its handle. w: wall, s: the wall in shade.
MUG = [
    "w.........w...",
    "w.........w...",
    "w.........wss.",
    "w.........w..s",
    "w.........w..s",
    "w.........w..s",
    "w.........wss.",
    "w.........w...",
    ".sssssssss....",
]
INSIDE = range(1, 10)  # the columns of MUG that hold the drink

# How far each row of the mug leans to the left as it is tipped: upright, and three steps of a sip.
TILT = [
    [0, 0, 0, 0, 0, 0, 0, 0, 0],
    [-1, -1, -1, 0, 0, 0, 0, 0, 0],
    [-2, -2, -1, -1, -1, 0, 0, 0, 0],
    [-2, -2, -1, -1, 0, 0, 0, 1, 1],
]

WHITE = rgb("#FFFFFF")
WARM_MUG = {"w": rgb("#EADBB8"), "s": rgb("#B09A70")}
ICY_MUG = {"w": rgb("#CFE4FF"), "s": rgb("#7C9CD0")}

# A drink is three colors: its surface, its body, and its shade along the right and the bottom.
HOT_DRINK = (rgb("#FF8A3C"), rgb("#E8351A"), rgb("#A81C0C"))
GOLDEN_DRINK = (rgb("#FFE680"), rgb("#F5AE1E"), rgb("#C27C08"))
COLD_DRINK = (rgb("#A8DCFF"), rgb("#2E86E8"), rgb("#1A52B0"))
HURRY_DRINK = [  # the pulse, dim to bright
    (rgb("#F0A030"), rgb("#D06800"), rgb("#8A4000")),
    (rgb("#FFC24A"), rgb("#FF8C00"), rgb("#B85A00")),
    (rgb("#FFE08A"), rgb("#FFB020"), rgb("#E07A00")),
]

# Steam, from the mug upward: the bottom of a column is the brightest.
HOT_STEAM = [rgb("#FFF0E0"), rgb("#FFB07A"), rgb("#F0683A"), rgb("#9A3418")]
GOLDEN_STEAM = [rgb("#FFF4C8"), rgb("#FFD95A"), rgb("#D9A21C"), rgb("#8A6410")]
EMBER = [rgb("#FFD95A"), rgb("#FFB07A"), rgb("#F0683A"), rgb("#9A3418")]
BUBBLE = rgb("#FFF0E0")
GOLD_STAR = [WHITE, rgb("#FFD95A")]  # a twinkle: its middle, its arms
RIM_STAR = [WHITE, rgb("#EADBB8")]
FROST_STAR = [WHITE, rgb("#A8DCFF")]
FROST_DOT = rgb("#4E86C8")
HEART_TONES = [  # bright to gone: body, shine
    {"p": rgb("#FF4D6D"), "h": rgb("#FFB3C1")},
    {"p": rgb("#C02848"), "h": rgb("#C02848")},
    {"p": rgb("#6A1428"), "h": rgb("#6A1428")},
]
HEART = [".p.p.", "phppp", "ppppp", ".ppp.", "..p.."]
SMALL_HEART = ["p.p", "ppp", ".p."]


def draw_mug(canvas, tone=WARM_MUG, drink=None, level=0, dx=0, dy=0, tilt=0):
    """The mug, moved by dx, dy and tipped `tilt` steps, with `level` rows of a drink in it."""
    lean = TILT[tilt]
    for r, row in enumerate(MUG):
        for c, key in enumerate(row):
            if key != ".":
                canvas.plot(MUG_X + c + lean[r] + dx, MUG_Y + r + dy, tone[key])
    if drink and level > 0:
        top = 1 + FULL - level
        for r in range(top, 1 + FULL):
            for c in INSIDE:
                shade = 0 if r == top else 2 if c == INSIDE[-1] or r == FULL else 1
                canvas.plot(MUG_X + c + lean[r] + dx, MUG_Y + r + dy, drink[shade])


def mug(tone=WARM_MUG, drink=None, level=FULL, **pose):
    canvas = Bitmap()
    draw_mug(canvas, tone, drink, level if drink else 0, **pose)
    return canvas


def twinkle(canvas, x, y, size, colors):
    """A sparkle: -1 nothing, 0 a faint point, 1 a bright point, 2 a plus."""
    if size < 0:
        return
    if size >= 2:
        for ax, ay in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            canvas.plot(x + ax, y + ay, colors[1])
    canvas.plot(x, y, colors[1] if size == 0 else colors[0])


TWINKLE = [0, 0, 1, 1, 2, 2, 2, 2, 1, 1, 0, 0]  # a sparkle opening and closing, a size per frame


def twinkling(canvas, k, start, x, y, colors, sizes=TWINKLE):
    if start <= k < start + len(sizes):
        twinkle(canvas, x, y, sizes[k - start], colors)


def steam(canvas, k, loop, columns, step, gap, dash, wavelength, ramp, sway=1.0):
    """
    Columns of steam in frame k of a loop: puffs `dash` rows long, a gap of `gap` rows from one to the next, rising
    one row every `step` frames and bending as a wave that rises with them. columns: (x at the rim, turn of the
    wave, rows the puffs are shifted). ramp: a color per row, from the rim up; its length is the steam's height.
    The loop closes if loop / step is a multiple of gap.
    """
    assert (loop // step) % gap == 0 and loop % step == 0
    risen = (k % loop) // step
    for base, turn, shift in columns:
        for h, color in enumerate(ramp):
            if (h - risen + shift) % gap >= dash:
                continue
            wave = math.sin(2 * math.pi * ((h - risen) / wavelength + turn))
            canvas.plot(base + nearest(min(1.0, h / 2) * sway * wave), RIM_Y - h, color)


def tall(colors, rows):
    """A color for each row of steam: `rows` is how many rows each color has, from the rim up."""
    return [color for color, count in zip(colors, rows) for _ in range(count)]


# ------------------------------------------------------------------------------------------------- the sections


def idle(count=60):
    """The empty mug. A twinkle inside it, where nothing else is lit, and a second one on its rim a second later."""
    frames = []
    for k in range(count):
        canvas = mug()
        twinkling(canvas, k, 12, MUG_X + 4, MUG_Y + 4, RIM_STAR)
        twinkling(canvas, k, 38, MUG_X + 10, MUG_Y, RIM_STAR)
        frames.append(canvas)
    return frames


HOT_LOOP = 50
HOT_COLUMNS = [(4, 0.0, 0), (7, 0.35, 2), (10, 0.7, 4)]
HOT_RAMP = tall(HOT_STEAM, (3, 2, 2, 1))


def hot_extras():
    """Where the embers fly and the bubbles pop: fixed, so every run draws the same loop."""
    rng = random.Random(7)
    embers = [(i * 12 + rng.randrange(4), rng.choice([2, 12, 13, 1]), rng.choice([-1, 1])) for i in range(4)]
    bubbles = [(i * 5 + rng.randrange(2), rng.choice([3, 4, 5, 6, 8, 9, 10])) for i in range(10)]
    return embers, bubbles


EMBERS, BUBBLES = hot_extras()


def hot_frame(k, rows=8):
    """Frame k of hot; with rows < 8 only that many rows of steam over the mug are drawn (the end of pour)."""
    air = Bitmap()
    steam(air, k, HOT_LOOP, HOT_COLUMNS, step=2, gap=5, dash=4, wavelength=25 / 3, ramp=HOT_RAMP)
    for start, x, drift in EMBERS:
        age = (k - start) % HOT_LOOP
        if age < 7:
            air.plot(x + drift * (age // 3), RIM_Y - 1 - age, EMBER[age // 2])
    canvas = mug(drink=HOT_DRINK)
    for start, x in BUBBLES:
        if (k - start) % HOT_LOOP < 3:
            canvas.plot(x, MUG_Y + 1, BUBBLE)
    for (x, y), color in air.lit.items():
        if y > RIM_Y - rows:
            canvas.plot(x, y, color)
    return canvas


def hot():
    return [hot_frame(k) for k in range(HOT_LOOP)]


POUR_FRAMES = 25
STREAM_X = 7
POUR_FULL = 16  # the frame the mug is full


def pour():
    """A stream from above fills the empty mug; then the steam grows out of it until it is hot's first frame."""
    frames = []
    first_steam = POUR_FRAMES - 7
    for k in range(POUR_FRAMES):
        if k >= first_steam:
            j = k - first_steam  # 0..6: more of the steam each frame, running into hot's first frame
            frames.append(hot_frame((j - 6) % HOT_LOOP, rows=j + 2))
            continue
        level = max(0, min(FULL, (k - 2) // 2))
        canvas = mug(drink=HOT_DRINK, level=level)
        surface = MUG_Y + 1 + FULL - level  # the row the stream lands on
        head = min(surface, 5 * k - 2)
        tail = max(0, (k - 13) * 5)
        for y in range(tail, head):
            canvas.plot(STREAM_X, y, HOT_DRINK[0])
            canvas.plot(STREAM_X + 1, y, HOT_DRINK[1])
        if 3 <= k < POUR_FULL and tail < surface:
            # The splash: a drop jumping up beside the stream, left and right in turn.
            side = -2 if k % 2 else 3
            canvas.plot(STREAM_X + side, surface - 1 - (k % 3 == 0), HOT_DRINK[0])
        if k == POUR_FULL:
            canvas.plot(STREAM_X, MUG_Y + 1, BUBBLE)
            canvas.plot(STREAM_X + 1, MUG_Y + 1, BUBBLE)
        frames.append(canvas)
    return frames


GOLDEN_LOOP = 80
GOLDEN_COLUMNS = [(5, 0.0, 0), (9, 0.5, 5)]
GOLDEN_RAMP = tall(GOLDEN_STEAM, (2, 3, 2, 1))


def golden():
    frames = []
    for k in range(GOLDEN_LOOP):
        canvas = mug(drink=GOLDEN_DRINK)
        steam(canvas, k, GOLDEN_LOOP, GOLDEN_COLUMNS, step=4, gap=10, dash=7, wavelength=10, ramp=GOLDEN_RAMP, sway=1.5)
        twinkling(canvas, k, 22, 15, 3, GOLD_STAR)
        twinkling(canvas, k, 60, 1, 4, GOLD_STAR, [0, 0, 1, 1, 1, 1, 0, 0])
        frames.append(canvas)
    return frames


HURRY_LOOP = 30
HURRY_RAMP = tall(GOLDEN_STEAM, (1, 1, 2, 1))
HURRY_PULSE = [0, 0, 1, 1, 2, 2, 2, 2, 2, 1, 1, 1, 0, 0, 0]  # twice a loop
HURRY_RATTLE = {4: 1, 5: 1, 6: -1, 7: -1, 8: 1, 9: 1, 10: -1, 11: -1}  # frame: dx


def hurry():
    frames = []
    for k in range(HURRY_LOOP):
        canvas = mug(drink=HURRY_DRINK[HURRY_PULSE[k % len(HURRY_PULSE)]], dx=HURRY_RATTLE.get(k, 0))
        steam(canvas, k, HURRY_LOOP, [(7, 0.0, 0)], step=3, gap=5, dash=3, wavelength=10, ramp=HURRY_RAMP)
        frames.append(canvas)
    return frames


COLD_LOOP = 75
COLD_SHIVER = {38: 1, 39: 1, 40: -1, 41: -1, 42: 1, 43: 1, 44: -1, 45: -1}  # frame: dx


def cold():
    frames = []
    for k in range(COLD_LOOP):
        canvas = mug(ICY_MUG, COLD_DRINK, dx=COLD_SHIVER.get(k, 0))
        twinkling(canvas, k, 10, 6, 3, FROST_STAR)
        twinkling(canvas, k, 16, 12, 5, [FROST_STAR[1], FROST_DOT], [0, 0, 1, 1, 1, 1, 0, 0])
        twinkling(canvas, k, 54, 10, 2, FROST_STAR)
        twinkling(canvas, k, 60, 3, 5, [FROST_STAR[1], FROST_DOT], [0, 0, 1, 1, 1, 1, 0, 0])
        frames.append(canvas)
    return frames


DONE_FRAMES = 30
# The sip, frame by frame: lift (dy), tilt, rows of drink left.
SIP = [
    (0, 0, 7),
    (0, 0, 7),
    (-1, 0, 7),
    (-2, 1, 7),
    (-2, 2, 6),
    (-2, 3, 6),
    (-2, 3, 5),
    (-2, 3, 4),
    (-2, 3, 4),
    (-2, 3, 3),
    (-2, 3, 2),
    (-2, 3, 2),
    (-2, 3, 1),
    (-2, 3, 0),
    (-2, 3, 0),
    (-2, 2, 0),
    (-1, 1, 0),
    (0, 0, 0),
]
# The heart after it, frame by frame: sprite, its top row, tone, sparkle sizes (left, right).
HEART_X = 5
CHEER = [
    (SMALL_HEART, 4, 0, (-1, -1)),
    (HEART, 2, 0, (-1, -1)),
    (HEART, 1, 0, (1, -1)),
    (HEART, 1, 0, (2, 0)),
    (HEART, 1, 0, (1, 1)),
    (HEART, 1, 0, (0, 2)),
    (HEART, 0, 0, (-1, 1)),
    (HEART, 0, 1, (-1, 0)),
    (HEART, -1, 1, (-1, -1)),
    (SMALL_HEART, -1, 2, (-1, -1)),
]


ICON_STEAM = [
    "....c...........",
    "...c....c.......",
    "...b....b.......",
    "....b....b......",
    ".....b....b.....",
    ".....a....a.....",
    "....a....a......",
]


def done():
    """The golden drink is sipped: the mug is lifted, tipped and emptied, set down, and a heart rises from it."""
    frames = []
    for dy, tilt, level in SIP:
        frames.append(mug(drink=GOLDEN_DRINK, level=level, dy=dy, tilt=tilt))
    for sprite, top, tone, (left, right) in CHEER:
        canvas = mug()
        canvas.stamp(sprite, HEART_X + (5 - len(sprite[0])) // 2, top, HEART_TONES[tone])
        twinkle(canvas, 2, 3, left, GOLD_STAR)
        twinkle(canvas, 13, 2, right, GOLD_STAR)
        frames.append(canvas)
    while len(frames) < DONE_FRAMES:
        frames.append(mug())
    return frames


# ------------------------------------------------------------------------------------------- the back display

BACK_W, BACK_H = 56, 72
GRAY_STEPS = 15  # the back display shows 16 grays
# The big mug: its body's box (left, top, right, bottom), walls 3 px thick, and the ring of its handle.
BODY = (4.0, 38.0, 40.0, 70.0)
WALL = 3.0
BODY_ROUND = 8.0
HANDLE = (40.0, 53.0, 12.0, 10.0, 4.0)  # middle x, y; reach x, y; thickness
BIG_SURFACE = 43.0  # the top of the drink in a full mug
STEAM_FOOT = 35.0  # the steam starts just over the rim


def in_round_box(x, y, box, radius):
    """Inside a box whose two bottom corners are rounded."""
    left, top, right, bottom = box
    if not (left <= x <= right and top <= y <= bottom):
        return False
    if y > bottom - radius:
        for cx in (left + radius, right - radius):
            if (x < cx) == (cx < (left + right) / 2) and math.hypot(x - cx, y - (bottom - radius)) > radius:
                return False
    return True


def near_segment(x, y, ax, ay, bx, by, reach):
    """Within `reach` of the line from a to b."""
    vx, vy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / (vx * vx + vy * vy)))
    return math.hypot(x - ax - t * vx, y - ay - t * vy) <= reach


def big_mug(x, y, drink=None, surface=None):
    """The gray of the big mug at x, y, or None: drink is (surface gray, body gray)."""
    left, top, right, bottom = BODY
    inner = (left + WALL, top - 1, right - WALL, bottom - WALL)
    if in_round_box(x, y, BODY, BODY_ROUND):
        if not in_round_box(x, y, inner, BODY_ROUND - WALL):
            return 255 if x < right - WALL and y < bottom - WALL else 204  # the right wall and the bottom in shade
        if drink and y >= BIG_SURFACE:
            if y < BIG_SURFACE + 2.5:
                return drink[0]
            return drink[1] - 34 if x > right - WALL - 3 or y > bottom - WALL - 3 else drink[1]
        if not drink and left + WALL + 2.5 <= x < left + WALL + 4.5 and top + 5 <= y < top + 17:
            return 68  # a shine on the inside of the empty mug
        return None
    cx, cy, rx, ry, thick = HANDLE
    if x > right:
        outer = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
        hole = ((x - cx) / (rx - thick)) ** 2 + ((y - cy) / (ry - thick)) ** 2
        if outer <= 1 < hole:
            return 204
    return None


def wisp(x, y, base, top, sway, wavelength, turn, width, foot=STEAM_FOOT):
    """Inside a wavy ribbon of steam that rises from (base, foot) to the row `top`, thin at both ends."""
    if not (top <= y <= foot):
        return False
    u = (foot - y) / (foot - top)
    middle = base + sway * min(1.0, u * 3) * math.sin(2 * math.pi * ((foot - y) / wavelength + turn))
    return abs(x - middle) <= width * max(0.0, math.sin(math.pi * min(1.0, u * 0.94 + 0.06))) ** 0.6


def star(x, y, cx, cy, reach):
    """Inside a four-pointed sparkle."""
    return math.sqrt(abs(x - cx)) + math.sqrt(abs(y - cy)) <= math.sqrt(reach)


def snowflake(x, y, cx, cy, reach, thick=1.1):
    """Inside a six-armed snowflake with a small fork on every arm."""
    for i in range(6):
        a = math.pi / 2 + i * math.pi / 3
        ux, uy = math.cos(a), math.sin(a)
        if near_segment(x, y, cx, cy, cx + ux * reach, cy + uy * reach, thick):
            return True
        fx, fy = cx + ux * reach * 0.55, cy + uy * reach * 0.55
        for turn in (-math.pi / 3, math.pi / 3):
            if near_segment(x, y, fx, fy, fx + math.cos(a + turn) * reach * 0.34, fy + math.sin(a + turn) * reach * 0.34, thick * 0.8):
                return True
    return False


def back_idle(x, y):
    if star(x, y, 46.5, 28.5, 6.5):
        return 255
    return big_mug(x, y)


def back_hot(x, y):
    for base, top in ((11.0, 7.0), (22.0, 2.0), (33.0, 7.0)):
        if wisp(x, y, base, top, 3.0, 15.0, 0.0, 2.3):
            return 255
    return big_mug(x, y, (255, 153))


def back_golden(x, y):
    if star(x, y, 47.5, 15.5, 7.5) or star(x, y, 5.5, 22.5, 3.5):
        return 255
    for base, turn, top in ((15.0, 0.0, 9.0), (29.0, 0.5, 5.0)):
        if wisp(x, y, base, top, 3.6, 22.0, turn, 2.2):
            return 238
    return big_mug(x, y, (255, 170))


def back_hurry(x, y):
    if wisp(x, y, 22.0, 17.0, 2.4, 14.0, 0.0, 1.3):
        return 187
    for ax, ay, bx, by in ((9.5, 30.0, 4.5, 21.0), (34.5, 30.0, 39.5, 21.0), (45.0, 36.0, 52.0, 30.0)):  # look here
        if near_segment(x, y, ax, ay, bx, by, 1.2):
            return 255
    return big_mug(x, y, (221, 136))


def back_cold(x, y):
    if snowflake(x, y, 22.0, 18.5, 12.5):
        return 255
    if star(x, y, 46.5, 12.5, 4.5) or star(x, y, 48.5, 34.5, 3.5):
        return 170
    for cx, cy in ((11.5, 50.5), (22.5, 58.5), (31.5, 49.5)):  # frost in the drink
        if star(x, y, cx, cy, 3.5):
            return 187
    return big_mug(x, y, (153, 68))


def back_image(shader, samples=4):
    """A gray + alpha picture from a shader(x, y) -> gray or None: smooth inside, a hard edge outside."""
    im = Image.new("LA", (BACK_W, BACK_H), (0, 0))
    for py in range(BACK_H):
        for px in range(BACK_W):
            tones = []
            for sy in range(samples):
                for sx in range(samples):
                    tone = shader(px + (sx + 0.5) / samples, py + (sy + 0.5) / samples)
                    if tone is not None:
                        tones.append(tone)
            if len(tones) * 2 >= samples * samples:
                gray = round(sum(tones) / len(tones) / 255 * GRAY_STEPS) * 255 // GRAY_STEPS
                im.putpixel((px, py), (gray, 255))
    return im


# ----------------------------------------------------------------------------------------------------- output


def firmware_encoder():
    """The firmware's .anim encoder, imported from its scripts folder."""
    scripts = FIRMWARE / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    try:
        from seq2anim import BSBAnimConverter
    except ImportError as problem:
        raise SystemExit(f"Cannot import seq2anim from {scripts}: {problem}. Point FIRMWARE at a busybar-firmware checkout.")
    return BSBAnimConverter()


def encode_anim(frames, sections, target):
    """Writes bitmaps and their (name, first, last) sections as one .anim file; returns its size in bytes."""
    encoder = firmware_encoder()
    meta = {"fps": FPS, "color_mode": "argb8888", "sections": [{"name": n, "start": a, "end": b} for n, a, b in sections]}
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sip-time-frames-") as scratch:
        folder = Path(scratch)
        (folder / "meta.json").write_text(json.dumps(meta))
        for index, frame in enumerate(frames):
            frame.picture().save(folder / f"frame_{index}.png")
        encoder.convert_dir(folder, target)
    return target.stat().st_size


GUTTER = 4  # px between the tiles of a sheet
SHEET_GROUND = (40, 40, 60)
WINDOW = (0, 0, 20, 16)  # the part of a frame the sheets show


def tile(bitmap, zoom=1, window=None):
    """A bitmap as it looks on the unlit display, optionally cut to a window (left, top, right, bottom) and enlarged."""
    lit = bitmap.picture()
    seen = Image.new("RGB", lit.size, (0, 0, 0))
    seen.paste(lit, mask=lit)
    if window:
        seen = seen.crop(window)
    return seen.resize((seen.width * zoom, seen.height * zoom), Image.NEAREST) if zoom != 1 else seen


def contact_sheet(frames, target, zoom=6, columns=10, window=WINDOW):
    """An animation as one picture: its frames in reading order, `columns` to a line."""
    tiles = [tile(frame, zoom, window) for frame in frames]
    step_x, step_y = tiles[0].width + GUTTER, tiles[0].height + GUTTER
    board = Image.new("RGB", (columns * step_x, -(-len(tiles) // columns) * step_y), SHEET_GROUND)
    for index, picture in enumerate(tiles):
        line, column = divmod(index, columns)
        board.paste(picture, (column * step_x, line * step_y))
    target.parent.mkdir(parents=True, exist_ok=True)
    board.save(target)


def states_sheet(shown, target):
    """One frame of each state side by side at 1x, 2x and 8x: how they read at a glance, and how they differ."""
    step = 20 * 8 + GUTTER
    board = Image.new("RGB", (len(shown) * step, 16 + 8 + 32 + 8 + 128), SHEET_GROUND)
    for i, frame in enumerate(shown):
        board.paste(tile(frame, 1, WINDOW), (i * step, 0))
        board.paste(tile(frame, 2, WINDOW), (i * step, 24))
        board.paste(tile(frame, 8, WINDOW), (i * step, 64))
    board.save(target)


def back_sheet(images, target, scale=4):
    """The back pictures on the unlit display, enlarged and at their own size."""
    step = BACK_W * scale + 8
    out = Image.new("RGB", (len(images) * step, BACK_H * scale + 8 + BACK_H), SHEET_GROUND)
    for i, im in enumerate(images):
        on_black = Image.new("LA", im.size, (0, 255))
        on_black.alpha_composite(im)
        on_black = on_black.convert("RGB")
        out.paste(on_black.resize((BACK_W * scale, BACK_H * scale), Image.NEAREST), (i * step, 0))
        out.paste(on_black, (i * step, BACK_H * scale + 8))
    out.save(target)


ONE_SHOT = ("pour", "done")
LOOP_MS = {"idle": (2000, 3000), "hot": (1500, 3000), "golden": (2000, 4000), "hurry": (1000, 2000), "cold": (2000, 4000)}


def write_anim(stem, named):
    """Checks the frames of the animation, packs them into src/animations/<stem>.anim and writes its sheets."""
    for name, part in named:
        for i, frame in enumerate(part):
            assert frame.width == W and frame.height == H
            assert all(color[3] == 255 for color in frame.colors()), f"{name}: a half transparent pixel"
            assert not frame.lit_in(ART_W, W - 1), f"{name} frame {i} draws where the text goes"
        if name in LOOP_MS:
            low, high = LOOP_MS[name]
            assert low <= len(part) * 1000 // FPS <= high, f"{name} is {len(part)} frames"

    frames, sections = [], []
    for name, part in named:
        sections.append((name, len(frames), len(frames) + len(part) - 1))
        frames += part
    anim = APP / f"src/animations/{stem}.anim"
    size = encode_anim(frames, sections, anim)

    # Read the file back: its header and its sections.
    data = anim.read_bytes()
    head = "<8s BBBB HHBB II II"
    sig, _flags, width, height, mode, _mm, _mp, fps, _pad, _sections_len, _frames_len, section_count, frame_count = struct.unpack_from(head, data)
    assert (sig, width, height, mode, fps, frame_count) == (b"bicycle1", W, H, 2, FPS, len(frames))
    found, at = [], struct.calcsize(head)
    for _ in range(section_count):
        start, end, _offs = struct.unpack_from("<III", data, at)
        stop = data.index(b"\0", at + 12)
        found.append((data[at + 12 : stop].decode(), start, end))
        at = stop + 1
    assert found == [("default", 0, len(frames) - 1)] + sections, found

    colors = set().union(*(frame.colors() for frame in frames))
    print(f"src/animations/{stem}.anim: {W}x{H}, {FPS} fps, {len(frames)} frames, {len(colors)} colors, {size} bytes")
    with tempfile.TemporaryDirectory(prefix="sip-time-size-") as tmp:
        for (name, first, last), (_, part) in zip(sections, named):
            alone = encode_anim(part, [], Path(tmp) / f"{name}.anim")
            kind = "one-shot" if name in ONE_SHOT else "loop"
            print(f"  {name:<7} frames {first:>3}..{last:<3} {len(part):>2} frames  {len(part) * 1000 // FPS:>4} ms  {kind:<8} ~{alone} bytes")
    print("  colors: " + " ".join(sorted("#%02X%02X%02X" % color[:3] for color in colors)))

    for name, part in named:
        contact_sheet(part, SHEETS / f"{stem}-{name}.png")
    return anim


def main():
    SHEETS.mkdir(parents=True, exist_ok=True)
    written = []

    named = [("idle", idle()), ("pour", pour()), ("hot", hot()), ("golden", golden()), ("hurry", hurry()), ("cold", cold()), ("done", done())]
    part = dict(named)
    assert len(part["pour"]) == POUR_FRAMES == 25 and len(part["done"]) == DONE_FRAMES == 30
    assert part["idle"][0] == mug(), "idle must open on the plain empty mug"
    assert part["pour"][0] == part["idle"][0], "pour must start from the idle mug"
    assert part["pour"][-1] == part["hot"][0], "pour must end on hot's first frame"
    assert part["done"][-1] == part["idle"][0], "done must end on idle's first frame"
    written.append(write_anim("mug", named))
    states = [part["idle"][0], part["pour"][9], part["hot"][0], part["hot"][21], part["golden"][8], part["golden"][26], part["hurry"][6], part["cold"][14], part["done"][21]]
    states_sheet(states, SHEETS / "states.png")

    images = APP / "src/images"
    images.mkdir(parents=True, exist_ok=True)
    backs = {
        "back_idle.png": back_image(back_idle),
        "back_hot.png": back_image(back_hot),
        "back_golden.png": back_image(back_golden),
        "back_hurry.png": back_image(back_hurry),
        "back_cold.png": back_image(back_cold),
    }
    for name, im in backs.items():
        assert im.size == (BACK_W, BACK_H) and im.mode == "LA"
        im.save(images / name, optimize=True)

    # The icon: the golden mug, moved one column to the left so it sits in the middle of 16 px, under two wisps
    # drawn for it: one frame of the loop's steam is too thin to read as steam on its own.
    icon = Bitmap(16, 16)
    draw_mug(icon, WARM_MUG, GOLDEN_DRINK, FULL, dx=-1)
    icon.stamp(ICON_STEAM, 0, 0, dict(zip("abc", GOLDEN_STEAM)))
    icon.picture().save(images / "icon_source.png", optimize=True)

    for name in [*backs, "icon_source.png"]:
        with Image.open(images / name) as im:
            print(f"src/images/{name}: {im.size[0]}x{im.size[1]} {im.mode}, {(images / name).stat().st_size} bytes")
        written.append(images / name)
    back_sheet(list(backs.values()), SHEETS / "back.png")
    tile(icon, 16).save(SHEETS / "icon.png")

    digest = hashlib.sha256()
    for path in written:
        digest.update(path.read_bytes())
    print(f"sheets in tools/sheets/; sha256 of the art {digest.hexdigest()[:16]}")


if __name__ == "__main__":
    main()
