"""Corporate Pride: the zany one, and a defence of the thing it sends up. Three scenes.

1. Headquarters. A grey tower under a grey sky: VIZELVISION CORP. The desk calendar reads
   MAY 31. The page tears off (JUNE 1, ding) and the Corporation goes off like a slot machine:
   the sign flips to rainbow, a banner unrolls down each column of windows on the open logo
   until the building is a flag, a rainbow swings up behind it, the sky turns blue and the
   confetti cannons fire.
2. The boardroom. Q2 PRIDE REPORT: five small bars, January to May, and then June, which
   goes through the top of the chart, the top of the board and the top of the screen. UP
   600%. The presenter is the TV emblem in a necktie; sunglasses descend onto it. The ticker:
   RAINBOWS +600%, GLITTER +420%, SHAME -100%.
3. The card. CORPORATE PRIDE on a rainbow sunburst, the closed logo, and a rubber stamp:
   IT'S GOOD, ACTUALLY. Under it the case, in the Corporation's own words: WE WANT YOUR MONEY
   TOO. THAT'S EQUALITY. And the fine print: the rainbow logo is valid June 1-30, the support
   is year-round, offer void where prohibited, which is the problem.

Zeus, the voice of the Corporation: "It's June first, at the Vizzle Vision Corporation." /
"Rainbows are up six hundred percent!" / "Corporate Pride. It's good, actually."
"""
import math
import random
from functools import lru_cache

import cairo

from common import (INK, LIME, PINK, TAU, W, H, WHITE, YELLOW, back_out, clamp, ease_in, ease_in_out,  # noqa: F401
                    ease_out, flash, font, grain, inked, inked_stroke, iris, mix, pixel_text, pulse, rounded_rect,
                    span, text_path, vignette)
from common import A

ID = 'pride-inc'
NAME = 'Corporate Pride'
KIND = 'ident'
ORDER = 66
DESCRIPTION = ("The zany one, for June. At the grey VizelVision Corporation the calendar turns from May 31 to "
               "June 1 and the building goes rainbow: banners down every column, a rainbow behind it, confetti "
               "cannons. In the boardroom the Q2 Pride Report's June bar goes through the top of the screen (UP "
               "600%) while the TV emblem presents in a necktie and sunglasses. CORPORATE PRIDE, stamped IT'S "
               "GOOD, ACTUALLY: \"We want your money too. That's equality.\" Voiced by Zeus.")
DURATION = 10.0
STILL_AT = 8.9
OVERLAYS = []
# June only. build.py writes this into the manifest, which wins over promos.SEASONS, so a
# master started before this ident existed keeps it off air outside June too.
SEASON = [{'from': '06-01', 'to': '06-30'}]

# Hit points (the music's too: pride_inc_music.py).
IRIS_OPEN = (0.0, 0.4)
TEAR = 1.0                                         # MAY 31 comes off: JUNE 1
BANNERS = (1.5, 1.625, 1.75, 1.875, 2.0, 2.125)    # a banner down each column of windows
OPEN_LOGO = (1.5, 1.75, 2.0, 2.5)
BIG = 2.5                                          # the rainbow, the blue sky, the cannons
CUT = 3.4                                          # to the boardroom
BARS = (3.7, 3.8, 3.9, 4.0, 4.1)                   # January to May
JUNE = 4.4                                         # June starts up
BURST = 4.75                                       # ...and goes through the top of the board
UP = 5.0                                           # UP 600% slams on
SHADES = 5.5                                       # the sunglasses land
CUT2 = 6.5                                         # to the card
LOGO = (7.0, 7.25, 7.5, 8.0)                       # the closed logo: CORPORATE, PRIDE, the case, the stamp
STAMP = 8.0
IRIS_CLOSE = (9.25, 9.6)

FLAG = ((0.894, 0.012, 0.012), (1.0, 0.549, 0.0), (1.0, 0.929, 0.0), (0.0, 0.502, 0.149), (0.0, 0.302, 1.0),
        (0.459, 0.027, 0.529))
BRIGHT = ((1.0, 0.33, 0.33), (1.0, 0.62, 0.2), (1.0, 0.9, 0.25), (0.25, 0.84, 0.44), (0.36, 0.62, 1.0),
          (0.74, 0.47, 0.96))
GREY = (0.66, 0.68, 0.72)
RED = (0.86, 0.1, 0.16)
SANS = 'Nimbus Sans'
TOWER = (400, 110, 360, 500)                       # x, y, w, h
CALENDAR = (1085, 175)
BOARD = (330, 50, 880, 520)
AXIS = (430, 500)                                  # the chart's origin
BAR_X, BAR_STEP, BAR_W = 462, 118, 84
MONTHS = ('JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUNE')
SMALL = (34, 40, 30, 44, 38)
TICKER = (('VZLV', '+6.00'), ('RAINBOWS', '+600%'), ('LOVE', '+100%'), ('GLITTER', '+420%'), ('SYNERGY', '+19'),
          ('SHAME', '-100%'), ('BRUNCH', '+70%'), ('BEIGE', '-12%'))
CARD_CENTRE = (640, 330)


def label(ctx, text, x, y, size, colour, bold=True, italic=False, align='center', tracking=0.0):
    font(ctx, SANS, size, bold=bold, italic=italic)
    ctx.new_path()
    text_path(ctx, text, x, y, tracking, align)
    ctx.set_source_rgb(*colour)
    ctx.fill()


# ---------------------------------------------------------------- confetti

@lru_cache(maxsize=None)
def cannon_bits():
    rand = random.Random(601)
    bits = []
    for i in range(150):
        side = i % 2
        angle = math.radians(rand.uniform(48, 82))
        speed = rand.uniform(760, 1500)
        bits.append((side, math.cos(angle) * speed * (1 if side == 0 else -1), -math.sin(angle) * speed,
                     rand.uniform(0, 0.18), rand.uniform(0, TAU), rand.uniform(4, 11), FLAG[rand.randrange(6)]))
    return bits


def cannons(ctx, t):
    """Two confetti cannons from the bottom corners on BIG."""
    for side, vx, vy, delay, turn, spin, colour in cannon_bits():
        age = t - BIG - delay
        if age <= 0:
            continue
        drag = 1 - math.exp(-age * 1.6)
        x = (30 if side == 0 else W - 30) + vx * drag / 1.6
        y = H + 10 + vy * drag / 1.6 + 260 * age * age
        if y > H + 20:
            continue
        bit(ctx, x, y, turn + spin * age, colour)


def bit(ctx, x, y, turn, colour):
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(turn)
    ctx.scale(1, 0.35 + 0.65 * abs(math.cos(turn * 1.7)))
    ctx.rectangle(-8, -5, 16, 10)
    ctx.set_source_rgb(*INK)
    ctx.set_line_width(3)
    ctx.stroke_preserve()
    ctx.set_source_rgb(*colour)
    ctx.fill()
    ctx.restore()


@lru_cache(maxsize=None)
def falling_bits(seed, count):
    rand = random.Random(seed)
    return [(rand.uniform(0, W), rand.uniform(0, 1.6), rand.uniform(240, 460), rand.uniform(0, TAU),
             rand.uniform(3, 8), BRIGHT[rand.randrange(6)]) for _ in range(count)]


def falling(ctx, t, start, seed, count):
    for x, delay, speed, turn, spin, colour in falling_bits(seed, count):
        age = t - start - delay
        if age <= 0:
            continue
        y = -20 + (speed * age) % (H + 60)
        bit(ctx, x + 26 * math.sin(age * 2.2 + turn), y, turn + spin * age, colour)


# ---------------------------------------------------------------- 1: headquarters

def page(ctx, month, day, header):
    rounded_rect(ctx, -85, -95, 170, 190, 10)
    inked(ctx, (0.98, 0.97, 0.93), 5, (8, 8))
    rounded_rect(ctx, -85, -95, 170, 56, 10)
    inked(ctx, header, 5, (0, 0))
    label(ctx, month, 0, -56, 32, WHITE)
    label(ctx, day, 0, 68, 104, INK)
    for x in (-48, 48):
        ctx.arc(x, -95, 9, 0, TAU)
        inked(ctx, (0.8, 0.82, 0.86), 3, (0, 0))


def calendar(ctx, t):
    x, y = CALENDAR
    ctx.save()
    ctx.translate(x, y)
    pop = 1 + 0.14 * pulse(t, TEAR, 0.45)
    ctx.scale(pop, pop)
    page(ctx, 'JUNE', '1', PINK)
    ctx.restore()
    off = span(t, TEAR, TEAR + 0.6)
    if off < 1:
        ctx.save()
        ctx.translate(x + 90 * off, y + 520 * off * off)
        ctx.rotate(1.3 * off + (0.035 * math.sin(t * 22) * span(t, 0.55, TEAR) if off <= 0 else 0))
        page(ctx, 'MAY', '31', (0.5, 0.52, 0.56))
        ctx.restore()
    shine = span(t, TEAR + 0.05, TEAR + 0.6)
    if 0 < shine < 1:
        A.glint(ctx, x + 70, y - 80, 30 * math.sin(shine * math.pi), 0.3)


def headquarters(ctx, t):
    k = ease_out(span(t, BIG, BIG + 0.45))
    sky = cairo.LinearGradient(0, 0, 0, 620)
    sky.add_color_stop_rgb(0, *mix((0.6, 0.62, 0.66), (0.2, 0.58, 1.0), k))
    sky.add_color_stop_rgb(1, *mix((0.8, 0.81, 0.83), (0.78, 0.93, 1.0), k))
    ctx.set_source(sky)
    ctx.paint()
    swing = ease_out(span(t, BIG, BIG + 0.65))
    if swing > 0:                               # the rainbow, swung up from the left behind the skyline
        ctx.set_line_width(39)
        ctx.set_line_cap(cairo.LINE_CAP_BUTT)
        for i, colour in enumerate(FLAG):
            ctx.arc(580, 650, 640 - i * 38, TAU / 2, TAU / 2 + TAU / 2 * swing)
            ctx.set_source_rgb(*colour)
            ctx.stroke()
    for i, (x, y, w, h) in enumerate(((40, 330, 190, 300), (215, 410, 150, 220), (790, 300, 180, 330),
                                      (955, 400, 210, 230), (1130, 350, 150, 280))):
        ctx.rectangle(x, y, w, h)
        inked(ctx, mix((0.5 + 0.04 * i, 0.52 + 0.04 * i, 0.57 + 0.04 * i), mix(BRIGHT[(i * 2 + 1) % 6], WHITE, 0.45), k),
              4, (0, 0))
    ctx.rectangle(-10, 610, W + 20, 130)
    inked(ctx, mix((0.36, 0.37, 0.4), (0.3, 0.3, 0.42), k), 5, (0, 0))
    x, y, w, h = TOWER
    rounded_rect(ctx, x, y, w, h, 8)
    inked(ctx, GREY, 6, (14, 12))
    for r in range(7):
        for c in range(6):
            ctx.rectangle(x + 24 + c * 54, y + 92 + r * 50, 36, 34)
            lit = k > 0 and (r * 7 + c * 3) % 4 == 0
            inked(ctx, (1.0, 0.92, 0.55) if lit else (0.28, 0.33, 0.42), 2.5, (0, 0))
    ctx.rectangle(x + w / 2 - 34, y + h - 62, 68, 62)
    inked(ctx, (0.2, 0.22, 0.3), 4, (0, 0))
    for c, (colour, start) in enumerate(zip(FLAG, BANNERS)):
        p = span(t, start, start + 0.42)
        if p <= 0:
            continue
        drop = 338 * back_out(p, 1.5)
        bx, by = x + 20 + c * 54, y + 84
        ctx.move_to(bx, by)
        ctx.line_to(bx + 44, by)
        ctx.line_to(bx + 44, by + drop)
        ctx.line_to(bx + 22, by + drop - 16)
        ctx.line_to(bx, by + drop)
        ctx.close_path()
        inked(ctx, colour, 3, (4, 4))
        ctx.rectangle(bx - 4, by - 6, 52, 9)
        inked(ctx, (0.85, 0.87, 0.9), 2.5, (0, 0))
    # the sign: grey, then (flipping over on the first note) a colour a letter
    flip = span(t, OPEN_LOGO[0] - 0.09, OPEN_LOGO[0] + 0.09)
    ctx.save()
    ctx.translate(x + w / 2, y + 45)
    ctx.scale(1, max(0.04, abs(math.cos(math.pi * flip))) * (1 + 0.12 * pulse(t, OPEN_LOGO[0], 0.3)))
    rounded_rect(ctx, -158, -27, 316, 54, 6)
    inked(ctx, (0.97, 0.97, 0.94) if flip < 0.5 else INK, 4, (0, 0))
    font(ctx, SANS, 27)
    text = 'VIZELVISION CORP.'
    advances = [ctx.text_extents(ch).x_advance + 1.5 for ch in text]
    tx = -sum(advances) / 2
    for i, (ch, advance) in enumerate(zip(text, advances)):
        ctx.set_source_rgb(*((0.45, 0.47, 0.5) if flip < 0.5 else BRIGHT[i % 6]))
        ctx.move_to(tx, 10)
        ctx.show_text(ch)
        tx += advance
    ctx.restore()
    calendar(ctx, t)
    cannons(ctx, t)


# ---------------------------------------------------------------- 2: the boardroom

def june_height(t):
    if t < JUNE:
        return 0.0
    if t < BURST:
        return (AXIS[1] - BOARD[1]) * ease_in(span(t, JUNE, BURST), 2)
    return (AXIS[1] - BOARD[1]) + 330 * ease_out(span(t, BURST, BURST + 0.4))


def burst_star(ctx, x, y, r):
    ctx.new_path()
    for k in range(28):
        a = k * TAU / 28
        rr = r if k % 2 == 0 else r * 0.6
        ctx.line_to(x + math.cos(a) * rr, y + math.sin(a) * rr * 0.6)
    ctx.close_path()


def chart(ctx, t):
    x, y, w, h = BOARD
    rounded_rect(ctx, x, y, w, h, 14)
    inked(ctx, (0.97, 0.97, 0.94), 6, (14, 14))
    label(ctx, 'Q2 PRIDE REPORT', x + 36, y + 56, 38, INK, align='left')
    label(ctx, 'THE VIZELVISION CORPORATION   ·   INVESTOR RELATIONS   ·   SLIDE 1 OF 1', x + 38, y + 80, 14,
          (0.45, 0.45, 0.5), align='left')
    ctx.set_source_rgb(0.82, 0.82, 0.8)
    ctx.set_line_width(1.5)
    for gy in (430, 360, 290, 220):
        ctx.move_to(AXIS[0], gy)
        ctx.line_to(x + w - 40, gy)
    ctx.stroke()
    for i, (start, height) in enumerate(zip(BARS, SMALL)):
        p = back_out(span(t, start, start + 0.25), 2.2)
        if p > 0:
            ctx.rectangle(BAR_X + i * BAR_STEP, AXIS[1] - height * p, BAR_W, height * p)
            inked(ctx, FLAG[i], 4, (5, 5))
    ctx.set_source_rgb(*INK)
    ctx.set_line_width(5)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(AXIS[0], y + 100)
    ctx.line_to(*AXIS)
    ctx.line_to(x + w - 40, AXIS[1])
    ctx.stroke()
    for i, month in enumerate(MONTHS):
        label(ctx, month, BAR_X + i * BAR_STEP + BAR_W / 2, AXIS[1] + 28, 19, INK)
    # June: a bar of all six, through the top of the board
    jx = BAR_X + 5 * BAR_STEP
    broke = span(t, BURST, BURST + 0.2)
    if broke > 0:
        r = 120 * back_out(broke, 2.5) * (1 + 0.04 * math.sin(t * 30))
        burst_star(ctx, jx + BAR_W / 2, y, r)
        inked(ctx, YELLOW, 5, (7, 7))
        rand = random.Random(7)
        age = t - BURST
        for _ in range(9 if age < 0.7 else 0):               # bits of the board
            vx, vy, turn = rand.uniform(-420, 420), rand.uniform(-700, -250), rand.uniform(-9, 9)
            px, py = jx + BAR_W / 2 + vx * age, y + vy * age + 900 * age * age
            ctx.save()
            ctx.translate(px, py)
            ctx.rotate(turn * age)
            ctx.move_to(-13, 9)
            ctx.line_to(15, 6)
            ctx.line_to(0, -14)
            ctx.close_path()
            inked(ctx, (0.97, 0.97, 0.94), 3, (3, 3))
            ctx.restore()
    height = june_height(t)
    if height > 0:
        ctx.rectangle(jx, AXIS[1] - height, BAR_W, height)
        inked(ctx, FLAG[5], 4, (5, 5))
        for i, colour in enumerate(FLAG):
            ctx.rectangle(jx + i * BAR_W / 6, AXIS[1] - height, BAR_W / 6 + 0.5, height)
            ctx.set_source_rgb(*colour)
            ctx.fill()
        ctx.rectangle(jx, AXIS[1] - height, BAR_W, height)
        ctx.set_source_rgb(*INK)
        ctx.set_line_width(4)
        ctx.stroke()


def up_600(ctx, t):
    p = span(t, UP - 0.1, UP)
    if p <= 0:
        return
    scale = (1 + 1.8 * (1 - ease_in(p, 2))) * (1 + 0.05 * pulse(t, UP, 0.3))
    ctx.save()
    ctx.translate(735, 318)
    ctx.rotate(-0.09)
    ctx.scale(scale, scale)
    font(ctx, SANS, 150, italic=True)
    width = ctx.text_extents('600%').x_advance
    left = -(width + 120) / 2
    ctx.new_path()
    ctx.move_to(left, 0)
    ctx.line_to(left + 100, 0)
    ctx.line_to(left + 50, -104)
    ctx.close_path()
    inked(ctx, LIME, 7, (9, 9))
    ctx.new_path()
    text_path(ctx, '600%', left + 120, 0)
    inked(ctx, LIME, 7, (9, 9))
    note = span(t, UP + 0.15, UP + 0.4)
    if note > 0:
        font(ctx, SANS, 24)
        ctx.new_path()
        text_path(ctx, 'RAINBOWS, YEAR OVER YEAR', 0, 44, 2.0, 'center')
        ctx.set_source_rgba(*INK, note)
        ctx.fill()
    ctx.restore()


def necktie(ctx):
    ctx.move_to(-13, 112)
    ctx.line_to(13, 112)
    ctx.line_to(9, 134)
    ctx.line_to(-9, 134)
    ctx.close_path()
    inked(ctx, RED, 4, (3, 3))
    ctx.move_to(-9, 134)
    ctx.line_to(9, 134)
    ctx.line_to(24, 214)
    ctx.line_to(0, 242)
    ctx.line_to(-24, 214)
    ctx.close_path()
    inked(ctx, RED, 4, (4, 4))
    ctx.save()
    ctx.move_to(-9, 134)
    ctx.line_to(9, 134)
    ctx.line_to(24, 214)
    ctx.line_to(0, 242)
    ctx.line_to(-24, 214)
    ctx.close_path()
    ctx.clip()
    ctx.set_line_width(9)
    for i, colour in enumerate(BRIGHT):                      # a regimental stripe, in the six
        ctx.move_to(-40, 150 + i * 15)
        ctx.line_to(40, 128 + i * 15)
        ctx.set_source_rgb(*colour)
        ctx.stroke()
    ctx.restore()


def sunglasses(ctx, down):
    """Onto the screen (centred at -29, 0 in the set's own space) from above."""
    ctx.save()
    ctx.translate(-29, -18 - 330 * (1 - down))
    ctx.move_to(-104, -14)
    ctx.line_to(104, -14)
    ctx.set_source_rgb(*INK)
    ctx.set_line_width(9)
    ctx.stroke()
    for side in (-1, 1):
        ctx.move_to(side * 8, -18)
        ctx.line_to(side * 96, -18)
        ctx.line_to(side * 88, 22)
        ctx.curve_to(side * 80, 36, side * 26, 36, side * 16, 22)
        ctx.close_path()
        ctx.set_source_rgb(*INK)
        ctx.fill()
        ctx.move_to(side * 30 + 18, -8)
        ctx.line_to(side * 30 + 2, 16)
        ctx.set_source_rgba(1, 1, 1, 0.85)
        ctx.set_line_width(5)
        ctx.stroke()
    ctx.restore()


def executive(ctx, t, x, y, scale, since, shades, tie=True):
    """The TV emblem, in business: bobbing on the beat, a necktie, and (in time) sunglasses."""
    bob = abs(math.sin(math.pi * since / 0.5))
    ctx.save()
    ctx.translate(x, y - 16 * bob * scale / 0.6)
    ctx.rotate(0.05 * math.sin(math.pi * since))
    ctx.scale(scale, scale * (1 - 0.04 * (1 - bob)))
    if tie:
        necktie(ctx)
    A.draw_tv(ctx, t, 1, 0.0)
    if shades > 0:
        sunglasses(ctx, shades)
    ctx.restore()


def ticker(ctx, t):
    ctx.rectangle(-10, 640, W + 20, 90)
    ctx.set_source_rgb(*INK)
    ctx.fill()
    ctx.rectangle(0, 640, W, 5)
    ctx.set_source_rgb(*YELLOW)
    ctx.fill()
    x = 60 - (t - CUT) * 250
    for name, change in TICKER * 2:
        if x > W:
            break
        x += pixel_text(ctx, name, x, 666, 4, WHITE) + 16
        x += pixel_text(ctx, change, x, 666, 4, LIME if change[0] == '+' else PINK) + 64


def boardroom(ctx, t):
    wall = cairo.LinearGradient(0, 0, 0, H)
    wall.add_color_stop_rgb(0, 0.09, 0.1, 0.24)
    wall.add_color_stop_rgb(1, 0.17, 0.12, 0.32)
    ctx.set_source(wall)
    ctx.paint()
    ctx.set_source_rgba(1, 1, 1, 0.045)
    for x in range(0, W, 36):
        ctx.rectangle(x, 0, 3, H)
    ctx.fill()
    chart(ctx, t)
    up_600(ctx, t)
    # the pointer follows the bars, then June, up and away
    since = t - CUT
    bob = abs(math.sin(math.pi * since / 0.5))
    done = sum(1 for start in BARS if t >= start)
    if t >= JUNE:
        tip = (BAR_X + 5 * BAR_STEP - 26, max(452, AXIS[1] - june_height(t) + 40))
    else:
        tip = (BAR_X + max(0, done - 1) * BAR_STEP + BAR_W / 2 - 30, AXIS[1] - 70)
    ctx.move_to(258, 440 - 16 * bob)
    ctx.line_to(*tip)
    inked_stroke(ctx, (0.96, 0.86, 0.6), 7, (4, 4))
    ctx.arc(*tip, 8, 0, TAU)
    inked(ctx, PINK, 3, (3, 3))
    landing = span(t, SHADES - 0.32, SHADES)
    executive(ctx, t, 172, 452, 0.6, since, back_out(landing, 1.3) if landing > 0 else 0.0)
    if 0 < span(t, SHADES, SHADES + 0.45) < 1:
        A.glint(ctx, 196, 428, 34 * math.sin(span(t, SHADES, SHADES + 0.45) * math.pi), 0.2)
    falling(ctx, t, BURST, 11, 60)
    ticker(ctx, t)


# ---------------------------------------------------------------- 3: the card

def rays(ctx, t):
    cx, cy = CARD_CENTRE
    turn = 0.22 * (t - CUT2)
    for i in range(24):
        a = turn + i * TAU / 24
        ctx.move_to(cx, cy)
        ctx.arc(cx, cy, 1100, a, a + TAU / 24 + 0.004)
        ctx.close_path()
        ctx.set_source_rgb(*mix(BRIGHT[i % 6], WHITE, 0.3))
        ctx.fill()
    glow = cairo.RadialGradient(cx, cy, 0, cx, cy, 520)
    glow.add_color_stop_rgba(0, 1, 1, 1, 0.55)
    glow.add_color_stop_rgba(1, 1, 1, 1, 0)
    ctx.set_source(glow)
    ctx.paint()


def stamp(ctx, t):
    p = span(t, STAMP - 0.1, STAMP)
    if p <= 0:
        return
    scale = 1 + 1.9 * (1 - ease_in(p, 2))
    ctx.save()
    ctx.translate(640, 468)
    ctx.rotate(-0.07)
    ctx.scale(scale, scale)
    ctx.push_group()
    rounded_rect(ctx, -372, -50, 744, 100, 14)
    ctx.set_source_rgba(1, 1, 1, 0.94)
    ctx.fill_preserve()
    ctx.set_source_rgb(*RED)
    ctx.set_line_width(9)
    ctx.stroke()
    rounded_rect(ctx, -358, -36, 716, 72, 7)
    ctx.set_line_width(3)
    ctx.stroke()
    label(ctx, "IT'S GOOD, ACTUALLY.", 0, 22, 60, RED, tracking=2.0)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(p)
    ctx.restore()


def card(ctx, t):
    ctx.set_source_rgb(*INK)
    ctx.paint()
    opened = ease_out(span(t, CUT2, CUT2 + 0.4))
    ctx.save()
    ctx.arc(*CARD_CENTRE, 1000 * opened, 0, TAU)
    ctx.clip()
    rays(ctx, t)
    ctx.restore()
    falling(ctx, t, CUT2, 23, 70)
    # the executives, either side
    seated = back_out(span(t, LOGO[2] - 0.1, LOGO[2] + 0.25), 2.0)
    if seated > 0:
        for x in (132, W - 132):
            executive(ctx, t, x, 372, 0.4 * seated, t - CUT2, 1.0)
    # CORPORATE, dropped in on the first note
    p = span(t, LOGO[0] - 0.12, LOGO[0] + 0.2)
    if p > 0:
        font(ctx, SANS, 104, italic=True)
        ctx.new_path()
        text_path(ctx, 'CORPORATE', 640, 152 - 260 * (1 - back_out(p, 1.6)), 3.0, 'center')
        inked(ctx, YELLOW, 7, (9, 9))
    # PRIDE, a letter a colour, on the second
    font(ctx, SANS, 216)
    advances = [ctx.text_extents(ch).x_advance + 6 for ch in 'PRIDE']
    x = 640 - sum(advances) / 2
    for i, (ch, advance) in enumerate(zip('PRIDE', advances)):
        p = span(t, LOGO[1] - 0.06 + i * 0.04, LOGO[1] + 0.2 + i * 0.04)
        if p > 0:
            s = back_out(p, 2.4)
            ctx.save()
            ctx.translate(x + advance / 2, 258)
            ctx.scale(s, s)
            ctx.rotate(0.05 * math.sin(t * 5 + i * 1.3))
            font(ctx, SANS, 216)
            ctx.new_path()
            ctx.move_to(-advance / 2, 78)
            ctx.text_path(ch)
            inked(ctx, FLAG[i], 8, (11, 11))
            ctx.restore()
        x += advance
    # the case, and the fine print
    up = ease_out(span(t, LOGO[2] - 0.1, LOGO[2] + 0.25))
    if up > 0:
        top = 566 + 170 * (1 - up)
        ctx.rectangle(-10, top, W + 20, 200)
        ctx.set_source_rgb(*INK)
        ctx.fill()
        ctx.rectangle(0, top, W, 5)
        ctx.set_source_rgb(*YELLOW)
        ctx.fill()
        label(ctx, "WE WANT YOUR MONEY TOO.  THAT'S EQUALITY.", 640, top + 54, 36, WHITE, tracking=1.5)
        label(ctx, 'Rainbow logo valid June 1–30. The support is year-round. Offer void where prohibited, which is '
              'the problem.', 640, top + 93, 18, (0.78, 0.78, 0.84), bold=False)
        label(ctx, '© The VizelVision Corporation, a wholly owned subsidiary of love.', 640, top + 119, 18,
              (0.78, 0.78, 0.84), bold=False)
    stamp(ctx, t)


# ---------------------------------------------------------------- the frame

def draw(ctx, t, frame):
    ctx.set_source_rgb(0, 0, 0)
    ctx.paint()
    if t >= IRIS_CLOSE[1]:
        return
    ctx.save()
    shake = pulse(t, STAMP, 0.3) + 0.7 * pulse(t, BURST, 0.25) + 0.6 * pulse(t, UP, 0.2)
    if shake > 0:
        ctx.translate(9 * shake * math.sin(t * 95), 7 * shake * math.cos(t * 81))
    if t < CUT:
        headquarters(ctx, t)
    elif t < CUT2:
        boardroom(ctx, t)
    else:
        card(ctx, t)
    ctx.restore()
    flash(ctx, 0.9 * pulse(t, CUT, 0.2) + 0.9 * pulse(t, CUT2, 0.2) + 0.5 * pulse(t, BIG, 0.25)
          + 0.35 * pulse(t, STAMP, 0.2))
    vignette(ctx, 0.3)
    grain(ctx, frame, 0.5)
    opening = span(t, *IRIS_OPEN)
    if opening < 1:
        iris(ctx, CALENDAR[0], CALENDAR[1], 1300 * ease_in(opening, 2))
    closing = span(t, *IRIS_CLOSE)
    if closing > 0:
        iris(ctx, 640, 258, 900 * (1 - ease_in(closing, 2)))
