"""The MNFL: men's football, covered the way women's sports are. The MNBA's sister promo
(same community-access tape, same character generator), on a school field in the late
afternoon: aluminium bleachers with three people on them (YOU GO, BOYS! and MEN CAN PLAY
TOO on box flaps, somebody filming all of it), a bedsheet banner between two poles (THE
MNFL, MEN'S FOOTBALL!) and a grandmother's bake sale, SUPPORT MEN'S FOOTBALL, for the
richest league on earth.

No. 19, in the pink VIZELVISION jersey, drops back and pump-fakes the open logo, a pump a
note, while the character generator profiles him as it would her (A QUARTERBACK AND A DAD.
CAN HE HAVE IT ALL?). He tucks the ball and runs it in himself: the whistle, six points,
both arms up, the spike. Then he cries, in fountains, and the caption is kind about it
(HE'S CRYING. (THAT'S OK!)). The camera pushes in for the sideline interview; a reporter's
microphone arrives under his face mask and she asks what athletes get asked: "Great game!
Who are you wearing?" He looks down at his jersey. His lower third: NO. 19: HUSBAND OF
AREA DENTIST. On the closed logo the station's end card slides in: THE MNFL ON
VIZELVISION, the wordmark dropping in a letter a sixteenth, and EVERYONE WATCHES MEN'S
SPORTS. He is still being interviewed.

Aired only during an NFL game (LEAGUES). Luna, very supportive: "The MNFL. It's like the
NFL... but for men." / "Vizzle Vision. Everyone watches men's sports." Thalia, the sideline
reporter: "Great game! Who are you wearing?"
"""
import math
import random
from functools import lru_cache

import cairo

import arena
import mnba
import neighborhood
from common import (INK, PINK, TAU, TEAL, W, H, WHITE, YELLOW, back_out, ease_in, ease_in_out, ease_out,  # noqa: F401
                    grain, inked, mix, pixel_text, rounded_rect, scanlines, span, text_path, vignette)
from mnba import arm, caption, font, limb, seated, step_legs, tier_y

ID = 'mnfl'
NAME = 'The MNFL'
KIND = 'ident'
ORDER = 55
DESCRIPTION = ('Only during the NFL: men\'s football, covered the way women\'s sports are. The MNBA\'s sister promo, on '
               'a school field with a bake sale for men\'s football: No. 19 pump-fakes the open logo (A QUARTERBACK '
               'AND A DAD. CAN HE HAVE IT ALL?), runs it in, cries (THAT\'S OK!) and is asked who he is wearing. The '
               'closed logo brings THE MNFL ON VIZELVISION and EVERYONE WATCHES MEN\'S SPORTS. Luna and Thalia.')
DURATION = 10.0
STILL_AT = 8.6
LEAGUES = ('nfl',)

# Hit points (the music's too: mnfl_music.py).
DROPBACK = (0.5, 1.0)                          # two steps back in the pocket
PUMPS = (1.5, 1.75, 2.0, 2.5)                  # the open logo: a pump fake a note
TUCK = 2.62                                    # he keeps it
RUN = (2.75, 3.3)                              # and runs it in
TOUCHDOWN = 3.25                               # the whistle; both arms up
HOME_SCORES = 3.4                              # the scoreboard goes from 0 to 6
SPIKE = 3.6                                    # the ball into the turf
BOUNCES = (3.69, 3.99, 4.21, 4.36)             # and away, the way footballs go
CRY = 3.8                                      # he cries
SOBS = (3.86, 4.2)
REPORTER = (4.1, 4.5)                          # the sideline reporter walks in
ZOOM = (4.05, 4.6)                             # the camera pushes in on it, and stays for the interview
MIC = 4.55                                     # the microphone, under his face mask
LOOK_DOWN = (5.5, 6.0)                         # who is he wearing? he looks
CLOSED = 6.15                                  # the closed logo: the end card
TAGLINE = 7.95                                 # EVERYONE WATCHES MEN'S SPORTS
FADE = (9.3, 9.62)
CAPTIONS = ((1.85, 3.15, 'A QUARTERBACK AND A DAD. CAN HE HAVE IT ALL?'), (3.85, 4.8, "HE'S CRYING. (THAT'S OK!)"),
            (4.95, 6.05, 'NO. 19: HUSBAND OF AREA DENTIST'))

# The field, in pixels: No. 19 plays along BASE_Y, PPM pixels a metre there.
BASE_Y, PPM = 590, 150
START_X, END_X = 452, 1010                     # the pocket; where he ends up, in the end zone
GRASS_Y, FAR_Y, NEAR_Y = 420, 500, 712         # where the grass starts; the sidelines
GOAL_FAR = 850                                 # the goal line, at the far sideline
REPORTER_X = 1152
FOCUS = (1075, 330)                            # the push-in's centre
ZOOM_TO = 1.9

SKIN = (0.62, 0.42, 0.29)
SKIN_R = (0.93, 0.76, 0.62)                    # the reporter
HAIR_R = (0.16, 0.1, 0.08)
JERSEY = PINK
LEATHER = (0.56, 0.3, 0.14)
ALU = (0.8, 0.83, 0.87)
WOODEN = (0.55, 0.38, 0.22)
NAVY = (0.12, 0.15, 0.34)
GOLD = (1.0, 0.82, 0.1)
MARKER = mnba.MARKER
RED = (0.8, 0.12, 0.14)
TEAR = (0.55, 0.85, 1.0)

OVERLAYS = [
    {'field': 'programme', 'box': [44, 192, 208, 46], 'from': 0.3, 'to': ZOOM[0],
     'style': {'font': 'Quicksand', 'bold': True, 'size': 34, 'min_size': 14, 'color': [0.12, 0.2, 0.62],
               'align': 'center', 'lines': 2},
     'enter': {'kind': 'fade', 'seconds': 0.3}, 'exit': {'kind': 'fade', 'seconds': 0.25}},
]


def line_x(far_x, y):
    """Where a yard line that meets the far sideline at far_x is, at screen y (they fan out a little)."""
    return far_x + (far_x - W / 2) * 0.22 * (y - FAR_Y) / (NEAR_Y - FAR_Y)


# ---------------------------------------------------------------- the field (drawn once)

@lru_cache(maxsize=None)
def field_surface():
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(surface)
    rand = random.Random(55)
    g = cairo.LinearGradient(0, 0, 0, GRASS_Y)             # a late afternoon in the autumn
    g.add_color_stop_rgb(0, 0.34, 0.6, 0.9)
    g.add_color_stop_rgb(0.65, 0.7, 0.83, 0.93)
    g.add_color_stop_rgb(1, 1.0, 0.9, 0.7)
    ctx.set_source(g)
    ctx.paint()
    for cx, cy, size in ((180, 96, 1.0), (1090, 190, 0.8), (620, 232, 0.6)):   # clouds
        for dx, dy, r in ((-46, 6, 26), (-14, -10, 34), (24, -2, 30), (52, 8, 20)):
            ctx.arc(cx + dx * size, cy + dy * size, r * size, 0, TAU)
        ctx.rectangle(cx - 60 * size, cy + 4 * size, 124 * size, 24 * size)
        ctx.set_source_rgba(1, 1, 1, 0.75)
        ctx.fill()
    for x in range(-20, W + 40, 34):                       # the trees beyond the field, turning
        colour = rand.choice(((0.16, 0.38, 0.2), (0.2, 0.42, 0.2), (0.75, 0.42, 0.12), (0.7, 0.26, 0.12),
                              (0.85, 0.62, 0.15), (0.18, 0.36, 0.22)))
        ctx.arc(x + rand.uniform(-6, 6), GRASS_Y - rand.uniform(8, 26), rand.uniform(26, 44), 0, TAU)
        ctx.set_source_rgb(*mix(colour, INK, rand.uniform(0.1, 0.3)))
        ctx.fill()
    g = cairo.LinearGradient(0, GRASS_Y, 0, H)             # the grass
    g.add_color_stop_rgb(0, 0.2, 0.47, 0.2)
    g.add_color_stop_rgb(1, 0.32, 0.64, 0.28)
    ctx.rectangle(0, GRASS_Y - 6, W, H - GRASS_Y + 6)
    ctx.set_source(g)
    ctx.fill()
    fars = list(range(GOAL_FAR - 165 * 6, GOAL_FAR + 1, 165))
    for k, far in enumerate(fars[:-1]):                    # mown in stripes, a stripe every other five yards
        if k % 2:
            continue
        ctx.move_to(far, FAR_Y)
        ctx.line_to(far + 165, FAR_Y)
        ctx.line_to(line_x(far + 165, NEAR_Y), NEAR_Y)
        ctx.line_to(line_x(far, NEAR_Y), NEAR_Y)
        ctx.close_path()
        ctx.set_source_rgba(1, 1, 0.8, 0.07)
        ctx.fill()
    for _ in range(900):                                   # blades
        x, y = rand.uniform(0, W), rand.uniform(GRASS_Y, H)
        ctx.move_to(x, y)
        ctx.line_to(x + rand.uniform(-2, 2), y - rand.uniform(3, 7))
        ctx.set_source_rgba(0.1, 0.3, 0.1, rand.uniform(0.1, 0.25))
        ctx.set_line_width(1.2)
        ctx.stroke()
    ctx.move_to(GOAL_FAR, FAR_Y)                           # the end zone, in the station's pink
    ctx.line_to(W, FAR_Y)
    ctx.line_to(W, NEAR_Y)
    ctx.line_to(line_x(GOAL_FAR, NEAR_Y), NEAR_Y)
    ctx.close_path()
    ctx.set_source_rgba(*mix(PINK, INK, 0.3), 0.8)
    ctx.fill()
    ctx.save()                                             # with a few white diagonals
    ctx.move_to(GOAL_FAR, FAR_Y)
    ctx.line_to(W, FAR_Y)
    ctx.line_to(W, NEAR_Y)
    ctx.line_to(line_x(GOAL_FAR, NEAR_Y), NEAR_Y)
    ctx.close_path()
    ctx.clip()
    ctx.set_source_rgba(1, 1, 1, 0.16)
    ctx.set_line_width(14)
    for x in range(GOAL_FAR - 200, W + 200, 70):
        ctx.move_to(x, NEAR_Y)
        ctx.line_to(x + 150, FAR_Y)
    ctx.stroke()
    ctx.restore()
    ctx.set_source_rgb(*WHITE)
    for far in fars:                                       # the yard lines; the goal line is the last
        ctx.move_to(far, FAR_Y)
        ctx.line_to(line_x(far, NEAR_Y), NEAR_Y)
        ctx.set_line_width(8 if far == GOAL_FAR else 4)
        ctx.stroke()
    ctx.set_line_width(3)
    for far in range(fars[0], GOAL_FAR, 33):               # the hash marks
        for y in (548, 648):
            ctx.move_to(line_x(far, y), y - 6)
            ctx.line_to(line_x(far, y), y + 6)
    ctx.stroke()
    ctx.set_line_width(4)
    ctx.move_to(0, FAR_Y)
    ctx.line_to(W, FAR_Y)
    ctx.stroke()
    ctx.set_line_width(8)
    ctx.move_to(0, NEAR_Y)
    ctx.line_to(W, NEAR_Y)
    ctx.stroke()
    for x, y, h in ((GOAL_FAR, FAR_Y, 16), (line_x(GOAL_FAR, NEAR_Y), NEAR_Y, 26)):   # the pylons
        ctx.rectangle(x - h * 0.2, y - h, h * 0.4, h)
        inked(ctx, (1.0, 0.45, 0.1), 2.5, (0, 0))
    # The sign for today's game, on its posts behind the bleachers.
    for x in (64, 232):
        ctx.rectangle(x - 5, 240, 10, 110)
        inked(ctx, WOODEN, 2.5, (0, 0))
    rounded_rect(ctx, 30, 140, 236, 112, 6)
    ctx.set_source_rgb(0.98, 0.97, 0.93)
    ctx.fill_preserve()
    ctx.set_source_rgb(*INK)
    ctx.set_line_width(4)
    ctx.stroke()
    font(ctx, 'Quicksand', 26)
    ctx.move_to(46, 176)
    ctx.text_path('TODAY:')
    ctx.set_source_rgb(*RED)
    ctx.fill()
    ctx.move_to(44, 182)
    ctx.line_to(150, 180)
    ctx.set_line_width(2.5)
    ctx.stroke()
    # The scoreboard on its posts, and the poles the banner hangs between.
    for x in (826, 958):
        ctx.rectangle(x - 6, 120, 12, GRASS_Y - 112)
        inked(ctx, (0.45, 0.47, 0.52), 2.5, (0, 0))
    rounded_rect(ctx, 792, 26, 200, 104, 8)
    ctx.set_source_rgb(0.08, 0.08, 0.1)
    ctx.fill_preserve()
    ctx.set_source_rgb(*INK)
    ctx.set_line_width(4)
    ctx.stroke()
    pixel_text(ctx, 'HOME', 836, 40, 3, (0.95, 0.95, 0.9), align='center')
    pixel_text(ctx, 'GUEST', 948, 40, 3, (0.95, 0.95, 0.9), align='center')
    for x in (288, 774):
        ctx.rectangle(x - 5, 24, 10, GRASS_Y - 14)
        inked(ctx, WOODEN, 2.5, (0, 0))
    banner(ctx)
    # The goalpost, from the side: the gooseneck, its pad, the uprights one behind the other.
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for width, colour in ((15, INK), (9, GOLD)):
        ctx.move_to(1238, 520)
        ctx.curve_to(1238, 420, 1222, 348, 1197, 340)
        ctx.move_to(1190, 342)
        ctx.line_to(1190, 26)
        ctx.move_to(1205, 337)
        ctx.line_to(1205, 20)
        ctx.set_source_rgb(*colour)
        ctx.set_line_width(width)
        ctx.stroke()
    ctx.set_line_cap(cairo.LINE_CAP_BUTT)
    rounded_rect(ctx, 1224, 446, 28, 76, 8)
    inked(ctx, TEAL, 3, (0, 0))
    # The bleachers: aluminium, five rows, room for a few hundred more.
    for k in range(mnba.TIERS - 1, -1, -1):
        y, x1 = tier_y(k), 640 - k * 12
        ctx.rectangle(14, y, x1 - 14, 34)
        ctx.set_source_rgb(*mix(ALU, INK, 0.5))
        ctx.fill()
        ctx.rectangle(14, y, x1 - 14, 12)
        ctx.set_source_rgb(*ALU)
        ctx.fill_preserve()
        ctx.set_source_rgb(*INK)
        ctx.set_line_width(2.5)
        ctx.stroke()
        ctx.move_to(18, y + 4)                             # the light along each plank
        ctx.line_to(x1 - 6, y + 4)
        ctx.set_source_rgba(1, 1, 1, 0.5)
        ctx.set_line_width(2)
        ctx.stroke()
    ctx.rectangle(10, tier_y(mnba.TIERS - 1) - 40, 6, 490 - tier_y(mnba.TIERS - 1) + 40)   # the rail
    ctx.set_source_rgb(0.6, 0.62, 0.66)
    ctx.fill_preserve()
    ctx.set_source_rgb(*INK)
    ctx.set_line_width(2)
    ctx.stroke()
    return surface


def banner(ctx):
    """A bedsheet between two poles, hand-painted: THE MNFL, MEN'S FOOTBALL!"""
    x, y, w, h = 296, 38, 470, 140
    ctx.save()
    ctx.move_to(x, y)
    ctx.curve_to(x + w * 0.3, y + 12, x + w * 0.7, y + 12, x + w, y)
    ctx.curve_to(x + w + 6, y + h * 0.4, x + w - 4, y + h * 0.7, x + w + 2, y + h)
    ctx.curve_to(x + w * 0.65, y + h + 14, x + w * 0.35, y + h + 14, x - 2, y + h)
    ctx.curve_to(x + 4, y + h * 0.7, x - 5, y + h * 0.35, x, y)
    ctx.close_path()
    ctx.set_source_rgb(0.98, 0.97, 0.93)
    ctx.fill_preserve()
    ctx.set_source_rgba(*INK, 0.6)
    ctx.set_line_width(2.5)
    ctx.stroke()
    for fx in (0.3, 0.62):                                # its folds
        ctx.move_to(x + w * fx, y + 8)
        ctx.curve_to(x + w * fx + 6, y + 50, x + w * fx - 6, y + 90, x + w * fx + 2, y + h + 6)
        ctx.set_source_rgba(*INK, 0.08)
        ctx.set_line_width(5)
        ctx.stroke()
    ctx.set_source_rgb(0.85, 0.8, 0.65)                   # twine at the corners
    ctx.set_line_width(3)
    for tx, ty, px in ((x, y, 288), (x - 2, y + h, 288), (x + w, y, 774), (x + w + 2, y + h, 774)):
        ctx.move_to(tx, ty)
        ctx.line_to(px, ty + 2)
    ctx.stroke()
    ctx.translate(x + w / 2, y + 74)
    ctx.rotate(-0.025)
    font(ctx, 'URW Gothic', 78)
    ctx.new_path()
    width = text_path(ctx, 'THE MNFL', 0, 0, tracking=4, align='center')
    ctx.set_source_rgb(*MARKER)
    ctx.fill()
    for dx in (-0.36, -0.1, 0.22, 0.4):                   # the paint ran a little
        ctx.rectangle(width * dx, -4, 4, 14 + 10 * abs(math.sin(dx * 40)))
    ctx.fill()
    font(ctx, 'URW Bookman', 27)
    ctx.new_path()
    text_path(ctx, "MEN'S FOOTBALL!", 0, 44, tracking=2, align='center')
    ctx.set_source_rgb(*RED)
    ctx.fill()
    ctx.restore()


# ---------------------------------------------------------------- the crowd (all three of them) and the bake sale

def box_flap(ctx, lines, size, w, h):
    """A sign in marker on a box flap, drawn about the origin."""
    rounded_rect(ctx, -w / 2, -h / 2, w, h, 3)
    inked(ctx, (0.8, 0.64, 0.42), 2.5, (0, 0))
    font(ctx, 'Quicksand', size)
    top = -(len(lines) - 1) * size * 0.52
    for i, line in enumerate(lines):
        ctx.new_path()
        text_path(ctx, line, 0, top + i * size * 1.04 + size * 0.36, align='center')
        ctx.set_source_rgb(*(MARKER if i % 2 == 0 else RED))
        ctx.fill()


def crowd(ctx, t):
    cheer = math.sin(math.pi * span(t, TOUCHDOWN, TOUCHDOWN + 0.55))
    # Somebody's mother, recording all of it.
    ls, rs, (hx, hy) = seated(ctx, 92, 1, (0.2, 0.42, 0.7), hair=(0.45, 0.25, 0.12))
    arm(ctx, ls, (ls[0] + 4, ls[1] + 18), (hx + 4, hy + 6), (0.2, 0.42, 0.7))
    arm(ctx, rs, (rs[0] + 10, rs[1] + 16), (hx + 16, hy + 6), (0.2, 0.42, 0.7))
    rounded_rect(ctx, hx - 4, hy - 13, 42, 24, 4)           # the camcorder
    inked(ctx, (0.15, 0.15, 0.17), 2.5, (0, 0))
    ctx.arc(hx + 40, hy - 1, 8, 0, TAU)
    inked(ctx, (0.25, 0.25, 0.3), 2, (0, 0))
    if (t % 1.0) < 0.6:
        ctx.arc(hx + 8, hy - 8, 2.5, 0, TAU)
        ctx.set_source_rgb(1, 0.15, 0.1)
        ctx.fill()
    # MEN CAN PLAY TOO, held steady, two rows up.
    ls, rs, (hx, hy) = seated(ctx, 566, 2, (0.55, 0.3, 0.6), skin=(0.95, 0.8, 0.68), hair=(0.85, 0.7, 0.3))
    sy = hy - 58 - 10 * cheer
    arm(ctx, ls, (ls[0] - 12, ls[1] - 22), (hx - 34, sy + 22), (0.55, 0.3, 0.6))
    arm(ctx, rs, (rs[0] + 12, rs[1] - 22), (hx + 34, sy + 22), (0.55, 0.3, 0.6))
    ctx.save()
    ctx.translate(hx, sy)
    ctx.rotate(0.03 * math.sin(t * 2.1))
    box_flap(ctx, ('MEN CAN', 'PLAY TOO'), 23, 136, 62)
    ctx.restore()
    # YOU GO, BOYS!, shaken on every note.
    ls, rs, (hx, hy) = seated(ctx, 250, 0, (0.95, 0.75, 0.2), skin=(0.78, 0.56, 0.4))
    note = sum(math.exp(-max(0.0, t - n) / 0.12) * (t >= n) for n in PUMPS)
    shake = 4 * math.sin(t * 9)
    sy = hy - 62 - 8 * note - 22 * cheer
    arm(ctx, ls, (ls[0] - 14, ls[1] - 26), (hx - 60 + shake, sy + 20), (0.95, 0.75, 0.2))
    arm(ctx, rs, (rs[0] + 14, rs[1] - 26), (hx + 60 + shake, sy + 20), (0.95, 0.75, 0.2))
    ctx.save()
    ctx.translate(hx + shake, sy)
    ctx.rotate(-0.05 + 0.04 * math.sin(t * 4.5))
    box_flap(ctx, ('YOU GO, BOYS!',), 28, 226, 54)
    ctx.restore()


@lru_cache(maxsize=None)
def table_surface():
    """The bake sale: a folding table in a gingham cloth, a paper sign taped to the front."""
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 290, 110)
    ctx = cairo.Context(surface)
    ctx.translate(-580, -400)
    for x in (604, 836):                                   # its legs
        ctx.rectangle(x - 3, 480, 6, 26)
        inked(ctx, (0.5, 0.52, 0.56), 2, (0, 0))
    ctx.rectangle(596, 446, 248, 48)                      # the cloth
    ctx.set_source_rgb(0.99, 0.98, 0.96)
    ctx.fill()
    ctx.save()
    ctx.rectangle(596, 446, 248, 48)
    ctx.clip()
    ctx.set_source_rgba(*PINK, 0.4)
    for x in range(596, 846, 16):
        ctx.rectangle(x, 446, 8, 48)
    for y in range(446, 496, 16):
        ctx.rectangle(596, y, 248, 8)
    ctx.fill()
    ctx.restore()
    ctx.rectangle(596, 446, 248, 48)
    ctx.set_source_rgb(*INK)
    ctx.set_line_width(2.5)
    ctx.stroke()
    rounded_rect(ctx, 590, 438, 260, 10, 3)               # the top
    inked(ctx, (0.75, 0.6, 0.4), 2.5, (0, 0))
    ctx.save()                                            # the sign
    ctx.translate(720, 474)
    ctx.rotate(-0.02)
    ctx.rectangle(-112, -24, 224, 52)
    ctx.set_source_rgb(0.99, 0.99, 0.97)
    ctx.fill_preserve()
    ctx.set_source_rgba(*INK, 0.7)
    ctx.set_line_width(2)
    ctx.stroke()
    for tx in (-112, 94):
        ctx.rectangle(tx, -30, 18, 11)
        ctx.set_source_rgba(0.85, 0.85, 0.75, 0.9)
        ctx.fill()
    font(ctx, 'Quicksand', 27)
    ctx.new_path()
    text_path(ctx, 'BAKE SALE', 0, 0, tracking=2, align='center')
    ctx.set_source_rgb(*RED)
    ctx.fill()
    font(ctx, 'Nimbus Sans Narrow', 17)
    ctx.new_path()
    text_path(ctx, "SUPPORT MEN'S FOOTBALL", 0, 20, tracking=1, align='center')
    ctx.set_source_rgb(*MARKER)
    ctx.fill()
    ctx.restore()
    for k, x in enumerate((716, 744, 772)):               # cupcakes
        cupcake(ctx, x, 438, (PINK, WHITE, YELLOW)[k])
    ctx.save()                                            # a pie
    ctx.translate(814, 432)
    ctx.scale(1, 0.4)
    ctx.arc(0, 0, 22, 0, TAU)
    ctx.restore()
    inked(ctx, (0.9, 0.66, 0.3), 2.5, (0, 0))
    ctx.save()
    ctx.translate(814, 431)
    ctx.scale(1, 0.4)
    ctx.arc(0, 0, 15, 0, TAU)
    ctx.restore()
    ctx.set_source_rgb(0.78, 0.4, 0.14)
    ctx.fill()
    rounded_rect(ctx, 602, 420, 36, 18, 3)                # the cash box
    inked(ctx, (0.45, 0.5, 0.58), 2.5, (0, 0))
    font(ctx, 'Nimbus Sans', 15)
    ctx.move_to(615, 435)
    ctx.set_source_rgb(*WHITE)
    ctx.show_text('$')
    return surface


def cupcake(ctx, x, y, frosting):
    """A cupcake standing on y."""
    ctx.move_to(x - 7, y)
    ctx.line_to(x + 7, y)
    ctx.line_to(x + 9, y - 10)
    ctx.line_to(x - 9, y - 10)
    ctx.close_path()
    inked(ctx, TEAL, 2, (0, 0))
    ctx.arc(x, y - 13, 10, math.pi, TAU)
    ctx.close_path()
    inked(ctx, frosting, 2, (0, 0))
    ctx.arc(x, y - 23, 2.5, 0, TAU)
    ctx.set_source_rgb(0.85, 0.1, 0.15)
    ctx.fill()


def bake_sale(ctx, t):
    """Grandma, behind her table, lifts a cupcake an inch on each note of the logo, and a
    little more for the touchdown."""
    x = 660
    lift = sum(12 * math.exp(-max(0.0, t - n) / 0.12) * (t >= n) for n in PUMPS)
    lift += 26 * math.sin(math.pi * span(t, TOUCHDOWN, TOUCHDOWN + 0.6))
    rounded_rect(ctx, x - 24, 384, 48, 62, 12)             # a cardigan
    inked(ctx, (0.45, 0.6, 0.85), 2.5, (0, 0))
    rounded_rect(ctx, x - 13, 398, 26, 48, 4)              # her apron
    inked(ctx, WHITE, 2, (0, 0))
    ctx.arc(x, 352, 9, 0, TAU)                             # her bun
    inked(ctx, (0.86, 0.86, 0.9), 2.5, (0, 0))
    ctx.arc(x, 368, 14, 0, TAU)
    inked(ctx, (0.95, 0.8, 0.68), 2.5, (0, 0))
    ctx.arc(x, 366, 14.5, math.pi * 1.02, math.pi * 1.98)
    ctx.close_path()
    ctx.set_source_rgb(0.86, 0.86, 0.9)
    ctx.fill()
    ctx.set_source_rgb(*INK)
    ctx.set_line_width(2)
    for side in (-1, 1):                                   # her glasses
        ctx.arc(x + side * 6, 370, 4.5, 0, TAU)
        ctx.stroke()
    ctx.arc(x, 375, 5, 0.3, math.pi - 0.3)
    ctx.stroke()
    hand = (x + 38, 404 - lift)
    arm(ctx, (x + 20, 396), (x + 34, 418 - lift * 0.4), hand, (0.45, 0.6, 0.85), 7)
    cupcake(ctx, hand[0], hand[1] - 2, PINK)
    ctx.set_source_surface(table_surface(), 580, 400)
    ctx.paint()


def scoreboard(ctx, t):
    arena.seven_segment(ctx, '6' if t >= HOME_SCORES else '0', 824, 62, 50, (1.0, 0.22, 0.12))
    arena.seven_segment(ctx, '0', 936, 62, 50, (1.0, 0.22, 0.12))


# ---------------------------------------------------------------- No. 19

LEGS = {'pelvis': (0, 0.95), 'neck': (0, 1.5), 'head': (0, 1.72), 'ls': (-0.3, 1.46), 'rs': (0.3, 1.46),
        'lk': (-0.17, 0.5), 'rk': (0.18, 0.5), 'lf': (-0.22, 0.04), 'rf': (0.24, 0.04)}
ARMS = {
    # metres: x right, y up from the turf between his feet; he faces the camera.
    'ready': {'le': (-0.4, 1.16), 'lh': (-0.1, 1.14), 're': (0.4, 1.16), 'rh': (0.1, 1.14)},      # the ball in both hands
    'cock': {'le': (-0.46, 1.3), 'lh': (-0.62, 1.42), 're': (0.52, 1.46), 'rh': (0.4, 1.78)},     # by his ear
    'tuck': {'le': (-0.42, 1.2), 'lh': (-0.2, 1.1), 're': (0.44, 1.2), 'rh': (0.5, 1.0)},         # under his arm
    'up': {'le': (-0.36, 1.84), 'lh': (-0.4, 2.22), 're': (0.36, 1.84), 'rh': (0.4, 2.22)},       # touchdown
    'spike': {'le': (-0.42, 1.62), 'lh': (-0.34, 1.9), 're': (0.46, 1.22), 'rh': (0.5, 0.9)},
    'cry': {'le': (-0.44, 1.34), 'lh': (-0.2, 1.6), 're': (0.44, 1.34), 'rh': (0.2, 1.6)},        # hands to his face mask
    'talk': {'le': (-0.37, 1.16), 'lh': (-0.35, 0.86), 're': (0.37, 1.16), 'rh': (0.35, 0.86)},
}
KEYS = ((0.0, 'ready'), (1.2, 'ready'), (1.4, 'cock'), (TUCK - 0.1, 'cock'), (TUCK + 0.04, 'tuck'), (RUN[1], 'tuck'),
        (RUN[1] + 0.12, 'up'), (SPIKE - 0.08, 'up'), (SPIKE + 0.06, 'spike'), (CRY - 0.02, 'spike'),
        (CRY + 0.14, 'cry'), (REPORTER[1] - 0.15, 'cry'), (MIC + 0.05, 'talk'))


def pose(t):
    p = dict(LEGS)
    for (t0, a), (t1, b) in zip(KEYS, KEYS[1:]):
        if t < t1:
            k = ease_in_out(span(t, t0, t1))
            p.update({j: (ARMS[a][j][0] + (ARMS[b][j][0] - ARMS[a][j][0]) * k,
                          ARMS[a][j][1] + (ARMS[b][j][1] - ARMS[a][j][1]) * k) for j in ARMS[a]})
            break
    else:
        p.update(ARMS[KEYS[-1][1]])
    if 1.4 <= t < TUCK - 0.1:                              # the pump fakes: the ball forward, and back
        pump = sum(math.exp(-(t - n) / 0.09) for n in PUMPS if t >= n)
        p['rh'] = (p['rh'][0] - 0.1 * pump, p['rh'][1] - 0.24 * pump)
        p['re'] = (p['re'][0], p['re'][1] - 0.08 * pump)
    if RUN[0] <= t < RUN[1]:                               # his free arm, running
        swing = math.sin((t - RUN[0]) / 0.11 * math.pi)
        p['rh'] = (p['rh'][0], p['rh'][1] + 0.16 * swing)
    if CRY <= t < REPORTER[1]:                             # sobbing
        sob = 0.03 * math.sin((t - CRY) * 19)
        for j in ('ls', 'rs', 'le', 're', 'lh', 'rh', 'head', 'neck'):
            p[j] = (p[j][0], p[j][1] + sob)
    return p


def root(t):
    """His centre on screen, and how far off the turf he is (metres)."""
    if t < RUN[0]:
        back = 0.0
        for when in DROPBACK:
            back += 9 * ease_in_out(span(t, when, when + 0.2))
        return START_X - back + 3 * math.sin(t * 2.2), 0.0
    if t < RUN[1]:
        u = span(t, *RUN)
        return START_X - 18 + (END_X - START_X + 18) * ease_in_out(u), 0.04 * abs(math.sin(u * 5 * math.pi))
    hop = 0.22 * math.sin(math.pi * span(t, RUN[1], RUN[1] + 0.3))
    return END_X, hop


def joints(t):
    """His joints on screen."""
    p = pose(t)
    if t < RUN[0]:
        for k, when in enumerate(DROPBACK):
            step_legs(p, 'lr'[k % 2], math.sin(math.pi * span(t, when, when + 0.2)))
    elif t < RUN[1]:
        phase = (t - RUN[0]) / 0.11
        step_legs(p, 'lr'[int(phase) % 2], abs(math.sin(math.pi * phase)) * 1.2)
    x0, lift = root(t)
    j = {k: (x0 + x * PPM, BASE_Y - (y + lift) * PPM) for k, (x, y) in p.items()}
    return j, x0, lift


def ball(t):
    """The football: (screen x, screen y, its turn in radians, in his hands?)."""
    j, x0, lift = joints(t)
    two = ((j['lh'][0] + j['rh'][0]) / 2, j['lh'][1] - 0.03 * PPM)
    right = (j['rh'][0] - 0.02 * PPM, j['rh'][1] - 0.05 * PPM)
    left = (j['lh'][0] - 0.07 * PPM, j['lh'][1] + 0.03 * PPM)

    def between(a, b, k):
        return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k

    if t < TUCK - 0.1:
        k = ease_in_out(span(t, 1.2, 1.4))
        return (*between(two, right, k), 0.3 + 0.9 * k, True)
    if t < RUN[1]:
        k = ease_in_out(span(t, TUCK - 0.1, TUCK + 0.04))
        return (*between(right, left, k), 1.2 - 1.3 * k, True)
    if t < SPIKE:
        k = ease_in_out(span(t, RUN[1], RUN[1] + 0.12))
        return (*between(left, right, k), -0.1 + 1.6 * k, True)
    sx, ground = END_X + 0.5 * PPM, BASE_Y - 0.09 * PPM
    if t < BOUNCES[0]:                                     # straight down
        u = span(t, SPIKE, BOUNCES[0])
        return sx, BASE_Y - 2.2 * PPM + (ground - BASE_Y + 2.2 * PPM) * u * u, 1.5 + 3 * u, False
    drift = 150 * ease_out(span(t, BOUNCES[0], BOUNCES[-1] + 0.5), 2)
    for k, (a, b) in enumerate(zip(BOUNCES, BOUNCES[1:])):
        if a <= t < b:
            height = (1.0, 0.42, 0.14)[k] * PPM * math.sin(math.pi * (t - a) / (b - a))
            return sx - drift, ground - height, 4.5 - 9 * (t - BOUNCES[0]), False
    return sx - drift, ground, 4.5 - 9 * (BOUNCES[-1] - BOUNCES[0]) - 0.2 * ease_out(span(t, BOUNCES[-1], BOUNCES[-1] + 0.5)), False


def draw_ball(ctx, x, y, turn, s=PPM):
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(turn)
    a, b = 0.15 * s, 0.088 * s
    ctx.move_to(-a, 0)
    ctx.curve_to(-a * 0.5, -b * 1.25, a * 0.5, -b * 1.25, a, 0)
    ctx.curve_to(a * 0.5, b * 1.25, -a * 0.5, b * 1.25, -a, 0)
    ctx.close_path()
    inked(ctx, LEATHER, 2.5, (0, 0))
    ctx.set_source_rgb(*WHITE)
    ctx.set_line_width(max(1.5, 0.014 * s))
    ctx.move_to(-a * 0.35, -b * 0.25)
    ctx.line_to(a * 0.35, -b * 0.25)
    for k in range(4):
        lx = -a * 0.27 + k * a * 0.18
        ctx.move_to(lx, -b * 0.5)
        ctx.line_to(lx, 0)
    ctx.stroke()
    ctx.restore()


def player(ctx, t):
    j, x0, lift = joints(t)
    s = PPM
    ctx.save()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    hips = {}
    for side in ('l', 'r'):                                # pink socks, black cleats, white pants to the knee
        hip = hips[side] = (x0 + (-0.13 if side == 'l' else 0.13) * s, j['pelvis'][1])
        knee, foot = j[side + 'k'], j[side + 'f']
        limb(ctx, (knee, (foot[0], foot[1] - 0.05 * s)), PINK, 0.12 * s)
        for k in (0.2, 0.3):
            a = (knee[0] + (foot[0] - knee[0]) * k, knee[1] + (foot[1] - knee[1]) * k)
            b = (knee[0] + (foot[0] - knee[0]) * (k + 0.05), knee[1] + (foot[1] - knee[1]) * (k + 0.05))
            ctx.move_to(*a)
            ctx.line_to(*b)
            ctx.set_source_rgb(*WHITE)
            ctx.set_line_width(0.12 * s)
            ctx.stroke()
        rounded_rect(ctx, foot[0] - 0.1 * s, foot[1] - 0.11 * s, 0.22 * s, 0.14 * s, 0.05 * s)
        inked(ctx, (0.14, 0.13, 0.2), 3, (0, 0))
        limb(ctx, (hip, knee), WHITE, 0.17 * s)
    rounded_rect(ctx, x0 - 0.22 * s, j['pelvis'][1] - 0.14 * s, 0.44 * s, 0.24 * s, 0.07 * s)
    inked(ctx, WHITE, 3, (0, 0))
    for side in ('l', 'r'):                                # a teal stripe down each leg
        hip, knee = hips[side], j[side + 'k']
        sign = -1 if side == 'l' else 1
        ctx.move_to(hip[0] + sign * 0.06 * s, hip[1] - 0.08 * s)
        ctx.line_to(knee[0] + sign * 0.055 * s, knee[1] - 0.02 * s)
        ctx.set_source_rgb(*TEAL)
        ctx.set_line_width(0.028 * s)
        ctx.stroke()
    ls, rs = j['ls'], j['rs']
    for side in ('l', 'r'):                                # arms: a sleeve to the elbow, a wristband
        sh, e, h_ = j[side + 's'], j[side + 'e'], j[side + 'h']
        limb(ctx, (e, h_), SKIN, 0.1 * s)
        ctx.move_to(e[0] + (h_[0] - e[0]) * 0.62, e[1] + (h_[1] - e[1]) * 0.62)
        ctx.line_to(e[0] + (h_[0] - e[0]) * 0.8, e[1] + (h_[1] - e[1]) * 0.8)
        ctx.set_source_rgb(*WHITE)
        ctx.set_line_width(0.105 * s)
        ctx.stroke()
        limb(ctx, (sh, (sh[0] + (e[0] - sh[0]) * 0.8, sh[1] + (e[1] - sh[1]) * 0.8)), JERSEY, 0.13 * s)
    waist = j['pelvis'][1] - 0.1 * s
    nx, ny = j['neck']
    ctx.move_to(ls[0] - 0.09 * s, ls[1] + 0.07 * s)        # the jersey, over his pads
    ctx.curve_to(ls[0] - 0.1 * s, ls[1] - 0.1 * s, ls[0] + 0.1 * s, ls[1] - 0.13 * s, nx - 0.09 * s, ny - 0.02 * s)
    ctx.curve_to(nx - 0.04 * s, ny + 0.06 * s, nx + 0.04 * s, ny + 0.06 * s, nx + 0.09 * s, ny - 0.02 * s)
    ctx.curve_to(rs[0] - 0.1 * s, rs[1] - 0.13 * s, rs[0] + 0.1 * s, rs[1] - 0.1 * s, rs[0] + 0.09 * s, rs[1] + 0.07 * s)
    ctx.curve_to(rs[0] - 0.02 * s, rs[1] + 0.16 * s, x0 + 0.24 * s, waist - 0.2 * s, x0 + 0.23 * s, waist)
    ctx.line_to(x0 - 0.23 * s, waist)
    ctx.curve_to(x0 - 0.24 * s, waist - 0.2 * s, ls[0] + 0.02 * s, ls[1] + 0.16 * s, ls[0] - 0.09 * s, ls[1] + 0.07 * s)
    ctx.close_path()
    inked(ctx, JERSEY, 3, (0, 0))
    cx = (ls[0] + rs[0]) / 2
    ctx.save()
    ctx.select_font_face('URW Gothic', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(0.062 * s)
    ctx.new_path()
    text_path(ctx, 'VIZELVISION', cx, ls[1] + 0.13 * s, tracking=0.003 * s, align='center')
    ctx.set_source_rgb(*WHITE)
    ctx.fill()
    ctx.set_font_size(0.26 * s)
    ctx.new_path()
    text_path(ctx, '19', cx, ls[1] + 0.4 * s, tracking=0.01 * s, align='center')
    path = ctx.copy_path()
    ctx.set_source_rgb(*TEAL)
    ctx.set_line_width(0.024 * s)
    ctx.stroke()
    ctx.append_path(path)
    ctx.set_source_rgb(*WHITE)
    ctx.fill()
    ctx.restore()
    head(ctx, t, j, s)
    bx, by, turn, held = ball(t)
    if held:
        draw_ball(ctx, bx, by, turn)
    for side in ('l', 'r'):                                # hands
        hx, hy = j[side + 'h']
        ctx.arc(hx, hy, 0.055 * s, 0, TAU)
        inked(ctx, SKIN, 2.5, (0, 0))
    ctx.restore()


def mood(t):
    if t < TOUCHDOWN:
        return 'focus'
    if t < CRY:
        return 'joy'
    if t < REPORTER[1] + 0.05:
        return 'cry'
    return 'talk'


def head(ctx, t, j, s):
    nx, ny = j['neck']
    limb(ctx, ((nx, ny), (nx, ny - 0.08 * s)), SKIN, 0.1 * s)
    hx, hy = j['head']
    state = mood(t)
    down = math.sin(math.pi * span(t, *LOOK_DOWN))         # looking at what he is wearing
    if state == 'cry':
        hy -= 0.02 * s
    hy += 0.025 * s * down
    r = 0.185 * s
    ctx.arc(hx, hy, r, 0, TAU)                             # the helmet
    inked(ctx, PINK, 3, (0, 0))
    ctx.save()
    ctx.arc(hx, hy, r - 1.5, 0, TAU)
    ctx.clip()
    ctx.rectangle(hx - 0.03 * s, hy - r, 0.06 * s, r)
    ctx.set_source_rgb(*TEAL)
    ctx.fill()
    for side in (-1, 1):
        ctx.rectangle(hx + side * 0.042 * s - 0.008 * s, hy - r, 0.016 * s, r)
    ctx.set_source_rgb(*WHITE)
    ctx.fill()
    ctx.arc(hx - 0.07 * s, hy - 0.1 * s, 0.05 * s, 0, TAU)  # the light on it
    ctx.set_source_rgba(1, 1, 1, 0.3)
    ctx.fill()
    ctx.restore()
    rounded_rect(ctx, hx - 0.108 * s, hy - 0.055 * s, 0.216 * s, 0.2 * s, 0.05 * s)   # his face, in its window
    inked(ctx, SKIN, 2.5, (0, 0))
    ex, ey, my = 0.05 * s, hy + 0.015 * s + 0.012 * s * down, hy + 0.085 * s
    blink = state == 'talk' and (t % 1.3) < 0.09
    ctx.set_source_rgb(*INK)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_width(0.014 * s)
    for side in (-1, 1):
        x = hx + side * ex
        if state == 'cry':                                 # squeezed shut
            ctx.move_to(x - side * 0.028 * s, ey - 0.014 * s)
            ctx.line_to(x + side * 0.02 * s, ey)
            ctx.line_to(x - side * 0.028 * s, ey + 0.014 * s)
            ctx.stroke()
            continue
        if state == 'joy':                                 # happy arcs
            ctx.arc(x, ey + 0.012 * s, 0.022 * s, math.pi, TAU)
            ctx.stroke()
            continue
        if blink:
            ctx.move_to(x - 0.02 * s, ey)
            ctx.line_to(x + 0.02 * s, ey)
            ctx.stroke()
        else:
            if state == 'talk':                            # wide and wet
                ctx.arc(x, ey, 0.027 * s, 0, TAU)
                ctx.set_source_rgb(*WHITE)
                ctx.fill()
                ctx.set_source_rgb(*INK)
            ctx.arc(x + (0.006 * s if state == 'talk' else 0), ey + 0.008 * s * down, 0.017 * s, 0, TAU)
            ctx.fill()
        tilt = -0.3 * side if state == 'focus' else 0.5 * side      # brows: set, then not at all sure
        ctx.move_to(x - 0.03 * s, ey - 0.042 * s - tilt * 0.022 * s)
        ctx.line_to(x + 0.03 * s, ey - 0.042 * s + tilt * 0.022 * s)
        ctx.stroke()
    if state == 'focus':
        ctx.move_to(hx - 0.035 * s, my)
        ctx.line_to(hx + 0.035 * s, my)
        ctx.stroke()
    elif state == 'joy':
        ctx.arc(hx, my - 0.015 * s, 0.045 * s, 0, math.pi)
        ctx.close_path()
        ctx.set_source_rgb(0.35, 0.05, 0.1)
        ctx.fill_preserve()
        ctx.set_source_rgb(*INK)
        ctx.stroke()
    elif state == 'cry':                                   # wailing
        wide = 0.03 * s * (1 + 0.25 * math.sin((t - CRY) * 19))
        ctx.save()
        ctx.translate(hx, my)
        ctx.scale(1.25, 1)
        ctx.arc(0, 0, wide, 0, TAU)
        ctx.restore()
        ctx.set_source_rgb(0.35, 0.05, 0.1)
        ctx.fill_preserve()
        ctx.set_source_rgb(*INK)
        ctx.stroke()
    else:                                                  # a wobbly little mouth
        w = 0.004 * s * math.sin(t * 13)
        ctx.move_to(hx - 0.04 * s, my + w)
        ctx.curve_to(hx - 0.015 * s, my - 0.012 * s - w, hx + 0.012 * s, my + 0.014 * s + w, hx + 0.04 * s, my - w)
        ctx.stroke()
        for side in (-1, 1):
            ctx.arc(hx + side * 0.078 * s, hy + 0.06 * s, 0.02 * s, 0, TAU)
            ctx.set_source_rgba(1, 0.4, 0.4, 0.45)
            ctx.fill()
    bar = hy + 0.132 * s                                   # one bar: a kicker's face mask
    for width, colour in ((0.04 * s + 4, INK), (0.04 * s, (0.75, 0.77, 0.82))):
        ctx.move_to(hx - 0.17 * s, hy + 0.05 * s)
        ctx.line_to(hx - 0.14 * s, bar)
        ctx.line_to(hx + 0.14 * s, bar)
        ctx.line_to(hx + 0.17 * s, hy + 0.05 * s)
        ctx.set_source_rgb(*colour)
        ctx.set_line_width(width)
        ctx.stroke()
    tears(ctx, t, hx, ey, s, state)


def teardrop(ctx, x, y, r, alpha=1.0):
    ctx.move_to(x, y - r * 1.7)
    ctx.curve_to(x + r * 1.2, y - r * 0.2, x + r, y + r, x, y + r)
    ctx.curve_to(x - r, y + r, x - r * 1.2, y - r * 0.2, x, y - r * 1.7)
    ctx.close_path()
    ctx.set_source_rgba(*TEAR, alpha)
    ctx.fill_preserve()
    ctx.set_source_rgba(*INK, alpha)
    ctx.set_line_width(1.5)
    ctx.stroke()


def tears(ctx, t, hx, ey, s, state):
    if state == 'cry':                                     # in fountains
        since = t - CRY
        for side in (-1, 1):
            for k in range(6):
                u = since * 2.4 - k / 6
                if u < 0:
                    continue
                u %= 1.0
                x = hx + side * (0.06 + 0.42 * u) * s
                y = ey - 0.34 * s * u + 0.62 * s * u * u
                teardrop(ctx, x, y, (0.02 + 0.012 * u) * s, 1 - u ** 3)
    elif state == 'talk':                                  # and one more, now and then
        u = ((t - MIC) / 1.1) % 1.0
        if u < 0.7:
            teardrop(ctx, hx + 0.085 * s, ey + 0.03 * s + 0.12 * s * (u / 0.7), 0.017 * s, 1 - (u / 0.7) ** 3)


# ---------------------------------------------------------------- the sideline reporter

def reporter(ctx, t):
    walk = span(t, *REPORTER)
    if walk <= 0:
        return
    s = PPM
    x0 = 1350 + (REPORTER_X - 1350) * ease_out(walk)
    bob = 0.025 * abs(math.sin(math.pi * 3 * walk)) if walk < 1 else 0.0
    base = BASE_Y + 12
    talking = MIC + 0.05 < t < MIC + 2.0
    nod = 0.012 * math.sin((t - MIC) * 11) if talking else 0.0

    def at(x, y):
        return x0 + x * s, base - (y + bob) * s

    ctx.save()
    ctx.translate(x0, base)                                # her shadow
    ctx.scale(1, 0.18)
    ctx.arc(0, 0, 0.36 * s, 0, TAU)
    ctx.restore()
    ctx.set_source_rgba(0, 0, 0, 0.28)
    ctx.fill()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    for side in (-1, 1):                                   # trousers, sensible shoes
        foot = at(side * 0.11, 0.05)
        limb(ctx, (at(side * 0.09, 0.86), at(side * 0.1, 0.46), foot), NAVY, 0.13 * s)
        rounded_rect(ctx, foot[0] - 0.1 * s, foot[1] - 0.05 * s, 0.2 * s, 0.1 * s, 0.04 * s)
        inked(ctx, (0.14, 0.13, 0.2), 2.5, (0, 0))
    cards = at(0.1, 1.02)                                  # her notes, in the far hand
    limb(ctx, (at(0.2, 1.31), at(0.3, 1.06), cards), TEAL, 0.09 * s)
    a, b, c, d = at(-0.21, 1.36), at(0.21, 1.36), at(0.19, 0.78), at(-0.19, 0.78)   # the blazer
    ctx.move_to(*a)
    ctx.curve_to(a[0] + 0.1 * s, a[1] - 0.05 * s, b[0] - 0.1 * s, b[1] - 0.05 * s, *b)
    ctx.curve_to(b[0] + 0.03 * s, b[1] + 0.3 * s, c[0] + 0.02 * s, c[1] - 0.2 * s, *c)
    ctx.line_to(*d)
    ctx.curve_to(d[0] - 0.02 * s, d[1] - 0.2 * s, a[0] - 0.03 * s, a[1] + 0.3 * s, *a)
    ctx.close_path()
    inked(ctx, TEAL, 3, (0, 0))
    top, low = at(0, 1.4), at(0, 1.08)                     # her blouse, the lapels
    ctx.move_to(top[0] - 0.07 * s, top[1])
    ctx.line_to(top[0] + 0.07 * s, top[1])
    ctx.line_to(*low)
    ctx.close_path()
    inked(ctx, WHITE, 2.5, (0, 0))
    ctx.rectangle(cards[0] - 0.09 * s, cards[1] - 0.09 * s, 0.14 * s, 0.17 * s)
    inked(ctx, (0.99, 0.98, 0.9), 2.5, (0, 0))
    ctx.arc(*cards, 0.045 * s, 0, TAU)
    inked(ctx, SKIN_R, 2.5, (0, 0))
    hx, hy = at(0, 1.57 + nod)
    limb(ctx, (at(0, 1.4), (hx, hy + 0.1 * s)), SKIN_R, 0.08 * s)
    rounded_rect(ctx, hx - 0.16 * s, hy - 0.15 * s, 0.32 * s, 0.26 * s, 0.11 * s)    # a bob, to her chin
    inked(ctx, HAIR_R, 2.5, (0, 0))
    limb(ctx, ((hx, hy + 0.08 * s), (hx, hy + 0.13 * s)), SKIN_R, 0.08 * s)
    ctx.arc(hx, hy, 0.125 * s, 0, TAU)
    inked(ctx, SKIN_R, 2.5, (0, 0))
    ctx.arc(hx, hy - 0.012 * s, 0.128 * s, math.pi * 0.98, math.pi * 1.86)           # her fringe, swept
    ctx.close_path()
    ctx.set_source_rgb(*HAIR_R)
    ctx.fill()
    ctx.set_source_rgb(*INK)
    for side in (-1, 1):                                   # looking at him
        ctx.arc(hx + side * 0.045 * s - 0.012 * s, hy + 0.012 * s, 0.015 * s, 0, TAU)
        ctx.fill()
    ctx.set_line_width(0.013 * s)
    if talking:
        ctx.save()
        ctx.translate(hx - 0.01 * s, hy + 0.065 * s)
        ctx.scale(1, 0.35 + 0.5 * abs(math.sin((t - MIC) * 14)))
        ctx.arc(0, 0, 0.03 * s, 0, TAU)
        ctx.restore()
        ctx.set_source_rgb(0.45, 0.06, 0.12)
        ctx.fill_preserve()
        ctx.set_source_rgb(*INK)
        ctx.stroke()
    else:                                                  # a professional smile
        ctx.arc(hx - 0.01 * s, hy + 0.04 * s, 0.045 * s, 0.25, math.pi - 0.25)
        ctx.stroke()
    out = ease_in_out(span(t, MIC - 0.18, MIC))            # the microphone, up under his face mask
    elbow = at(-0.27 - 0.15 * out, 1.06 + 0.2 * out)
    hand = at(-0.2 - 0.42 * out, 0.92 + 0.56 * out)
    limb(ctx, (at(-0.2, 1.31), elbow, hand), TEAL, 0.09 * s)
    tip = (hand[0] - (0.06 + 0.1 * out) * s, hand[1] - 0.15 * s)
    limb(ctx, ((hand[0] + 0.02 * s, hand[1] + 0.05 * s), tip), (0.16, 0.16, 0.2), 0.035 * s)
    ctx.arc(*tip, 0.05 * s, 0, TAU)
    inked(ctx, (0.6, 0.62, 0.68), 2.5, (0, 0))
    fx, fy = hand[0] + (tip[0] - hand[0]) * 0.52, hand[1] + (tip[1] - hand[1]) * 0.52
    ctx.rectangle(fx - 0.055 * s, fy - 0.05 * s, 0.11 * s, 0.1 * s)                  # its flag
    inked(ctx, PINK, 2.5, (0, 0))
    font(ctx, 'URW Gothic', 0.07 * s)
    ctx.new_path()
    text_path(ctx, '19', fx, fy + 0.026 * s, align='center')
    ctx.set_source_rgb(*WHITE)
    ctx.fill()
    ctx.arc(*hand, 0.045 * s, 0, TAU)
    inked(ctx, SKIN_R, 2.5, (0, 0))


# ---------------------------------------------------------------- the character generator's end card

def bug(ctx, t):
    pixel_text(ctx, 'CH 19  COMMUNITY SPORTS', 1236, 690, 2, (0.95, 0.95, 0.95), align='right',
               shadow=(1, 1, (0.1, 0.1, 0.1)))


def end_card(ctx, t):
    slide = ease_out(span(t, CLOSED - 0.35, CLOSED - 0.02))
    if slide <= 0:
        return
    cx = 405
    ctx.save()
    ctx.translate(-840 * (1 - slide), 0)
    ctx.set_source_surface(mnba.panel_surface(), 0, 0)
    ctx.paint()
    pop = back_out(span(t, CLOSED - 0.15, CLOSED + 0.2))
    if pop > 0:                                            # THE MNFL
        ctx.save()
        ctx.translate(cx, 200)
        ctx.scale(pop, pop)
        font(ctx, 'URW Gothic', 112)
        ctx.new_path()
        text_path(ctx, 'THE MNFL', 0, 0, tracking=6, align='center')
        inked(ctx, YELLOW, 6, (7, 7))
        ctx.restore()
    on = span(t, CLOSED + 0.15, CLOSED + 0.4)
    if on > 0:
        ctx.save()
        font(ctx, 'Nimbus Sans', 30)
        ctx.new_path()
        text_path(ctx, 'ON', cx, 268, tracking=8, align='center')
        ctx.set_source_rgba(1, 1, 1, on)
        ctx.fill()
        ctx.restore()
    ctx.save()                                             # the wordmark, a letter a sixteenth
    ctx.translate(cx - W / 2, 0)
    neighborhood.lockup(ctx, t, CLOSED + 0.1, 392, scale=0.54)
    ctx.restore()
    rib = back_out(span(t, TAGLINE, TAGLINE + 0.3))
    if rib > 0:                                            # EVERYONE WATCHES MEN'S SPORTS
        tagline = "EVERYONE WATCHES MEN'S SPORTS"
        ctx.save()
        ctx.translate(cx, 506)
        ctx.scale(rib, rib)
        ctx.rotate(-0.03)
        font(ctx, 'Nimbus Sans Narrow', 40)
        width = ctx.text_extents(tagline).x_advance + 1.5 * len(tagline) + 40
        ctx.move_to(-width / 2 - 26, -28)
        ctx.line_to(width / 2 + 26, -28)
        ctx.line_to(width / 2 + 8, 0)
        ctx.line_to(width / 2 + 26, 28)
        ctx.line_to(-width / 2 - 26, 28)
        ctx.line_to(-width / 2 - 8, 0)
        ctx.close_path()
        inked(ctx, PINK, 5, (6, 6))
        ctx.new_path()
        text_path(ctx, tagline, 0, 14, tracking=1.5, align='center')
        ctx.set_source_rgb(*WHITE)
        ctx.fill()
        ctx.restore()
    ctx.restore()


# ---------------------------------------------------------------- the frame

def zoom(t):
    return 1 + (ZOOM_TO - 1) * ease_in_out(span(t, *ZOOM)) * (1 - ease_in_out(span(t, CLOSED - 0.4, CLOSED + 0.05)))


def shadow(ctx, x, lift, width):
    ctx.save()
    ctx.translate(x, BASE_Y)
    ctx.scale(1, 0.18)
    ctx.arc(0, 0, width * (1 - 0.3 * min(1.0, lift * 3)), 0, TAU)
    ctx.restore()
    ctx.set_source_rgba(0, 0, 0, 0.28)
    ctx.fill()


def draw(ctx, t, frame):
    ctx.set_source_rgb(0, 0, 0)
    ctx.paint()
    if t >= FADE[1]:
        return
    ctx.save()
    k = zoom(t)                                            # the camera operator, and her hands
    shake_x = 1.6 * math.sin(t * 1.7) + 0.8 * math.sin(t * 4.3 + 1)
    shake_y = 1.2 * math.sin(t * 2.1 + 2) + 0.6 * math.sin(t * 5.7)
    ctx.translate(FOCUS[0] + shake_x, FOCUS[1] + shake_y)
    ctx.scale(k, k)
    ctx.translate(-FOCUS[0], -FOCUS[1])
    ctx.set_source_surface(field_surface(), 0, 0)
    ctx.paint()
    scoreboard(ctx, t)
    crowd(ctx, t)
    bake_sale(ctx, t)
    bx, by, turn, held = ball(t)
    if not held:
        shadow(ctx, bx, (BASE_Y - by) / PPM / 3, 0.16 * PPM)
        draw_ball(ctx, bx, by, turn)
    _, x0, lift = joints(t)
    shadow(ctx, x0, lift, 0.42 * PPM)
    player(ctx, t)
    reporter(ctx, t)
    ctx.restore()
    for start, end, text in CAPTIONS:
        caption(ctx, t, start, end, text)
    end_card(ctx, t)
    bug(ctx, t)
    scanlines(ctx, 0.07, 3)
    vignette(ctx, 0.35)
    grain(ctx, frame, 0.3)
    opening = 1 - ease_out(span(t, 0.0, 0.3))
    if opening > 0:
        ctx.set_source_rgba(0, 0, 0, opening)
        ctx.paint()
    out = span(t, *FADE)
    if out > 0:
        ctx.set_source_rgba(0, 0, 0, ease_in_out(out))
        ctx.paint()
