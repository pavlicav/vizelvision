"""Do Not Adjust Your Set: the Pride ident that is a test card. (The first cut, a flag turning
into the emblem on the clean ID's navy field, the user found boring: "it should strike the
viewers as fun and clever", and they asked for the eight-colour flag.)

The station's test pattern: seven colour bars, a 1 kHz tone, PLEASE STAND BY. Somebody finds
the COLOR control and turns it up, past the end of its scale. The seven bars budge up to make
room for an eighth, and flip over one at a time, a note of the scale each (eight stripes,
eight notes, do to do), into Gilbert Baker's eight of 1978: hot pink, red, orange, yellow,
green, turquoise, indigo, violet. (No labels on the bars: a first cut captioned each with
what Baker said it stood for, and the user found that tacky: "ai always over-labels
everything".) On the open
logo the plate flips to PLEASE STAND PROUD. Then the card clears, the bars turn a quarter (the
pink goes to the top, where it belongs) and fly as the flag, and the set's own on-screen
display says, in green: DO NOT ADJUST YOUR SET. IT'S MEANT TO LOOK LIKE THIS. On the closed
logo the flag settles into the TV emblem's screen over VIZELVISION, an eight-colour rule,
HAPPY PRIDE, and the test card's last word: NORMAL SERVICE WILL NOT RESUME.

Draco, the engineer: "Please stand by." / "Do not adjust your set." / "It's meant to look
like this." Thalia, the station: "Happy Pride."
"""
import math
import random
from functools import lru_cache

import cairo

from common import (TAU, W, H, WHITE, back_out, clamp, ease_in, ease_in_out, ease_out, font, grain, mix,  # noqa: F401
                    pulse, rounded_rect, scanlines, span, text_path, to_black)

ID = 'pride'
NAME = 'Do Not Adjust Your Set'
KIND = 'ident'
ORDER = 65
DESCRIPTION = ("For June: the station's test card (colour bars, a tone, PLEASE STAND BY) until someone turns "
               "COLOR up past the end. The bars flip, a note of the scale each, into the eight-colour flag of "
               "1978; the plate reads PLEASE STAND PROUD; the bars turn "
               "and fly as the flag: DO NOT ADJUST YOUR SET. IT'S MEANT TO LOOK LIKE THIS. Happy Pride: normal "
               "service will not resume. Voiced by Draco and Thalia.")
DURATION = 10.0
STILL_AT = 8.9
OVERLAYS = []
# June only. build.py writes this into the manifest, which wins over promos.SEASONS, so a
# master started before this ident existed keeps it off air outside June too.
SEASON = [{'from': '06-01', 'to': '06-30'}]

# Hit points (the music's too: pride_music.py).
FADE_IN = (0.0, 0.4)
KNOB = (0.95, 1.5)                                       # COLOR goes up, and past the end
SCALE = (1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.25)     # a bar flips on each note, do to do
OPEN_LOGO = (3.5, 3.75, 4.0, 4.5)                        # the plate flips: PLEASE STAND PROUD
CLEAR = (4.0, 4.25)                                      # the plate, the labels and the foot of the card go
TURN = (4.2, 4.85)                                       # the bars turn a quarter and fly
ADJUST = 4.25                                            # DO NOT ADJUST YOUR SET.
LOOK = 5.7                                               # IT'S MEANT TO LOOK LIKE THIS.
SHRINK = (6.55, 7.0)                                     # the flag settles into the emblem's screen
HIT = 7.0
LOGO = (7.0, 7.25, 7.5, 8.0)                             # the closed logo: the wordmark
GREETING = 8.0
FADE_OUT = (9.2, 9.6)

# The test card's seven (75% bars), and the eighth that arrives dark.
TEST = ((0.75, 0.75, 0.75), (0.75, 0.75, 0.0), (0.0, 0.75, 0.75), (0.0, 0.75, 0.0), (0.75, 0.0, 0.75),
        (0.75, 0.0, 0.0), (0.0, 0.0, 0.75), (0.03, 0.03, 0.04))
CASTELLATIONS = ((0.0, 0.0, 0.75), (0.07, 0.07, 0.07), (0.75, 0.0, 0.75), (0.07, 0.07, 0.07), (0.0, 0.75, 0.75),
                 (0.07, 0.07, 0.07), (0.75, 0.75, 0.75), (0.07, 0.07, 0.07))
# Gilbert Baker's eight, 1978.
BAKER = ((1.0, 0.41, 0.71), (1.0, 0.0, 0.0), (1.0, 0.56, 0.0), (1.0, 1.0, 0.0), (0.0, 0.56, 0.0),
         (0.0, 0.75, 0.75), (0.25, 0.0, 0.6), (0.56, 0.0, 0.56))
# The eight again, lifted where they are lights or type on a dark ground.
BRIGHT = ((1.0, 0.5, 0.76), (1.0, 0.3, 0.3), (1.0, 0.62, 0.2), (1.0, 0.95, 0.3), (0.25, 0.82, 0.42),
          (0.25, 0.88, 0.88), (0.5, 0.42, 1.0), (0.82, 0.42, 0.9))
OSD = (0.35, 1.0, 0.45)
NAVY_TOP = (0.035, 0.05, 0.11)
NAVY_BOTTOM = (0.06, 0.085, 0.17)
FAMILY, MONO = 'Open Sans', 'DejaVu Sans Mono'
BAND = (500, 40)             # the strip under the bars: y, height
EMBLEM = (640, 244)
SCREEN = (300, 219)
WORD_Y, WORD_SIZE, WORD_TRACK = 488, 88, 7
RULE_Y, TAG_Y, LAST_Y = 524, 574, 618
WORDMARK = 'VIZELVISION'


# ---------------------------------------------------------------- the bars

def flipped(k, t):
    """How far bar k is through its flip (0 the test colour, 1 Baker's), and its colour now."""
    p = span(t, SCALE[k] - 0.1, SCALE[k] + 0.1)
    colour = TEST[k] if p < 0.5 else mix(BAKER[k], WHITE, 0.55 * pulse(t, SCALE[k], 0.3))
    return p, colour


def pose(t):
    """Where the bars are: centre, extent across them, their length, angle, corner, wave."""
    k1, k2 = ease_in_out(span(t, *TURN)), ease_in_out(span(t, *SHRINK))
    bump = 1 + 0.5 * math.sin(math.pi * k1)                 # big enough to cover the corners as it turns
    across = (W + (H - W) * k1) * bump
    along = (H + (W - H) * k1) * bump
    across += (SCREEN[1] - across) * k2
    along += (SCREEN[0] - along) * k2
    x = W / 2 + (EMBLEM[0] - W / 2) * k2
    y = H / 2 + (EMBLEM[1] - H / 2) * k2
    return x, y, across, along, k1 * TAU / 4, 39 * k2, 16 * k1 * (1 - 0.75 * k2), k2


def bars(ctx, t, across, along, wave):
    """The eight bars about the origin, standing up (the hoist is at +y once they turn)."""
    width = 1 / 7 + (1 / 8 - 1 / 7) * ease_in_out(span(t, *KNOB))
    if wave <= 0.01:
        for k in range(8):
            x0 = -across / 2 + k * width * across
            x1 = -across / 2 + (min(1.0, (k + 1) * width) if k < 7 else 1.0) * across
            if x1 - x0 < 0.5:
                continue
            p, colour = flipped(k, t)
            squash = abs(math.cos(math.pi * p))
            centre, half = (x0 + x1) / 2, (x1 - x0) / 2 * squash + 0.5
            ctx.rectangle(centre - half, -along / 2 - 2, 2 * half, along + 4)
            ctx.set_source_rgb(*colour)
            ctx.fill()
        return
    steps = 44
    ys = [-along / 2 - 2 + (along + 4) * i / steps for i in range(steps + 1)]

    def edge(k, y):
        if k in (0, 8):
            return (-across / 2 - wave - 4) if k == 0 else (across / 2 + wave + 4)
        far = (along / 2 - y) / along
        return -across / 2 + k * across / 8 + wave * far * math.sin(y * 0.0085 + t * 2.6 + k * 0.45)

    shade = cairo.LinearGradient(0, -along / 2, 0, along / 2)
    for i in range(41):
        u = i / 40
        s = math.cos((-along / 2 + u * along) * 0.0085 + t * 2.6) * (1 - u) * min(1.0, wave / 12)
        shade.add_color_stop_rgba(u, *((1, 1, 1, 0.16 * s) if s > 0 else (0, 0, 0, -0.2 * s)))
    for k, colour in enumerate(BAKER):
        ctx.move_to(edge(k, ys[0]) - 0.5, ys[0])
        for y in ys[1:]:
            ctx.line_to(edge(k, y) - 0.5, y)
        for y in reversed(ys):
            ctx.line_to(edge(k + 1, y) + 0.5, y)
        ctx.close_path()
        ctx.set_source_rgb(*colour)
        ctx.fill_preserve()
        ctx.set_source(shade)
        ctx.fill()


def card(ctx, t):
    x, y, across, along, angle, radius, wave, settled = pose(t)
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(angle)
    if settled > 0:
        for grow, alpha in ((16, 0.05), (9, 0.08), (4, 0.1)):
            rounded_rect(ctx, -across / 2 - grow, -along / 2 - grow, across + 2 * grow, along + 2 * grow, radius + grow)
            ctx.set_source_rgba(0, 0, 0, alpha * settled)
            ctx.fill()
    ctx.save()
    if settled > 0:
        rounded_rect(ctx, -across / 2, -along / 2, across, along, max(radius, 0.01))
    else:
        ctx.rectangle(-across / 2 - 30, -along / 2 - 30, across + 60, along + 60)
    ctx.clip()
    bars(ctx, t, across, along, wave)
    if settled >= 1:                         # the glass: a corner of light
        ctx.move_to(across / 2, along / 2)
        ctx.line_to(across / 2 - 150, along / 2)
        ctx.line_to(across / 2, along / 2 - 110)
        ctx.close_path()
        ctx.set_source_rgba(1, 1, 1, 0.13)
        ctx.fill()
    ctx.restore()
    drawn = span(t, SHRINK[1] - 0.3, SHRINK[1])
    if drawn > 0:
        rounded_rect(ctx, -across / 2, -along / 2, across, along, max(radius, 0.01))
        ctx.set_source_rgba(*WHITE, ease_out(drawn))
        ctx.set_line_width(10 * ease_out(drawn))
        ctx.stroke()
    ctx.restore()


# ---------------------------------------------------------------- the test card's furniture

def outlined(ctx, colour, width=6):
    """The current path as on-screen display type: a dark edge, then the colour."""
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_source_rgba(0, 0, 0, 0.9)
    ctx.set_line_width(width)
    ctx.stroke_preserve()
    ctx.set_source_rgb(*colour)
    ctx.fill()


def furniture(ctx, t):
    """The strip under the bars, the foot of the card and the plate: all of it drops away on CLEAR."""
    gone = span(t, *CLEAR)
    if gone >= 1:
        return
    drop = 280 * ease_in(gone, 2)
    width = 1 / 7 + (1 / 8 - 1 / 7) * ease_in_out(span(t, *KNOB))
    top, height = BAND[0] + drop, BAND[1]
    ctx.rectangle(0, top, W, H - BAND[0] + 10)
    ctx.set_source_rgb(0.045, 0.045, 0.05)
    ctx.fill()
    for k in range(8):
        x0 = k * width * W
        x1 = (min(1.0, (k + 1) * width) if k < 7 else 1.0) * W
        if x1 - x0 < 1:
            continue
        p, _ = flipped(k, t)
        if p < 0.5:                                  # the strip's own colours go out as each bar flips
            ctx.rectangle(x0, top, x1 - x0 + 0.5, height)
            ctx.set_source_rgb(*CASTELLATIONS[k])
            ctx.fill()
    foot = top + height
    for x, w, colour in ((0, 228, (0.0, 0.13, 0.3)), (228, 228, (0.92, 0.92, 0.92)), (456, 228, (0.2, 0.0, 0.42))):
        ctx.rectangle(x, foot, w, H - foot + 300)
        ctx.set_source_rgb(*colour)
        ctx.fill()
    for i, grey in enumerate((0.02, 0.075, 0.11)):
        ctx.rectangle(912 + i * 60, foot, 60, H - foot + 300)
        ctx.set_source_rgb(grey, grey, grey)
        ctx.fill()
    # the plate
    scale = 1 - ease_in(gone, 2)
    ctx.save()
    ctx.translate(640, 250)
    ctx.scale(scale, scale)
    rounded_rect(ctx, -330, -88, 660, 176, 10)
    ctx.set_source_rgba(0.02, 0.02, 0.03, 0.93)
    ctx.fill_preserve()
    ctx.set_source_rgb(*WHITE)
    ctx.set_line_width(3)
    ctx.stroke()
    font(ctx, FAMILY, 22)
    ctx.new_path()
    text_path(ctx, WORDMARK, 0, -34, 9, 'center')
    ctx.set_source_rgba(1, 1, 1, 0.8)
    ctx.fill()
    ctx.rectangle(-240, -18, 480, 2)
    ctx.fill()
    flip = span(t, OPEN_LOGO[0] - 0.1, OPEN_LOGO[0] + 0.1)
    text = 'PLEASE STAND BY' if flip < 0.5 else 'PLEASE STAND PROUD'
    ctx.translate(0, 34)
    ctx.scale(1, max(0.03, abs(math.cos(math.pi * flip))) * (1 + 0.1 * pulse(t, OPEN_LOGO[0], 0.3)))
    font(ctx, FAMILY, 48)
    advances = [ctx.text_extents(ch).x_advance + 4 for ch in text]
    x = -sum(advances) / 2
    lit = (0, 2, 3, 5, 7)                                    # PROUD: five of the eight that read on black
    for i, (ch, advance) in enumerate(zip(text, advances)):
        last = i - 13
        ctx.set_source_rgb(*(BRIGHT[lit[last]] if last >= 0 and flip >= 0.5 else WHITE))
        ctx.move_to(x, 17)
        ctx.show_text(ch)
        x += advance
    ctx.restore()


def knob(ctx, t):
    """The set's on-screen display: COLOR, turned up to the end of its scale and on past it."""
    shown = span(t, KNOB[0] - 0.25, KNOB[0] - 0.1) * (1 - span(t, *CLEAR))
    if shown <= 0:
        return
    font(ctx, MONO, 30)
    ctx.new_path()
    text_path(ctx, 'COLOR', 64, 96)
    outlined(ctx, mix((0, 0, 0), OSD, shown))
    lit = 8 + 8 * ease_in_out(span(t, *KNOB))
    for i in range(24):
        x = 186 + i * 17 + (10 if i >= 16 else 0)
        if i >= 16:
            if t < SCALE[i - 16]:
                continue
            grow = 1 + 0.5 * pulse(t, SCALE[i - 16], 0.25)
            ctx.new_path()
            ctx.rectangle(x, 83 - 15 * grow, 11, 30 * grow)
            outlined(ctx, mix((0, 0, 0), BRIGHT[i - 16], shown), 5)
        elif i < lit:
            ctx.new_path()
            ctx.rectangle(x, 68, 11, 30)
            outlined(ctx, mix((0, 0, 0), OSD, shown), 5)
        else:
            ctx.new_path()
            ctx.rectangle(x, 68, 11, 30)
            ctx.set_source_rgba(0, 0, 0, 0.9 * shown)
            ctx.set_line_width(5)
            ctx.stroke_preserve()
            ctx.set_source_rgba(*OSD, 0.9 * shown)
            ctx.set_line_width(1.5)
            ctx.stroke()


def message(ctx, t):
    """The set speaks for itself, typed in the display's green over the flag."""
    shown = 1 - span(t, SHRINK[0] - 0.1, SHRINK[0] + 0.15)
    if t < ADJUST or shown <= 0:
        return
    font(ctx, MONO, 42)
    lines = ((ADJUST, 'DO NOT ADJUST YOUR SET.', 118), (LOOK, "IT'S MEANT TO LOOK LIKE THIS.", 176))
    for i, (start, text, y) in enumerate(lines):
        if t < start:
            continue
        typed = int((t - start) * 38)
        ctx.new_path()
        ctx.move_to(70, y)
        ctx.text_path(text[:typed])
        x = ctx.get_current_point()[0] if typed else 70
        outlined(ctx, mix((0, 0, 0), OSD, shown), 8)
        current = i == len(lines) - 1 or t < lines[i + 1][0]
        if current and (typed < len(text) or int(t * 4) % 2 == 0):     # the cursor
            ctx.new_path()
            ctx.rectangle(x + 6, y - 32, 22, 38)
            outlined(ctx, mix((0, 0, 0), OSD, shown), 6)


# ---------------------------------------------------------------- the end card

def field(ctx, t):
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, *NAVY_TOP)
    g.add_color_stop_rgb(1, *NAVY_BOTTOM)
    ctx.set_source(g)
    ctx.paint()
    turn = (t - HIT) * 0.6
    if turn > 0:
        a, b = BRIGHT[int(turn) % 8], BRIGHT[(int(turn) + 1) % 8]
        r, gr, bl = mix(a, b, ease_in_out(turn % 1))
        amount = ease_out(span(t, HIT, HIT + 0.8)) * (0.17 + 0.09 * pulse(t, HIT, 1.4) + 0.05 * pulse(t, LOGO[3], 1.2))
        x, y = EMBLEM[0], EMBLEM[1] + 60
        glow = cairo.RadialGradient(x, y, 0, x, y, 560)
        glow.add_color_stop_rgba(0, r, gr, bl, amount)
        glow.add_color_stop_rgba(0.45, r, gr, bl, amount * 0.35)
        glow.add_color_stop_rgba(1, r, gr, bl, 0)
        ctx.set_source(glow)
        ctx.paint()
    v = cairo.RadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, W * 0.75)
    v.add_color_stop_rgba(0, 0, 0, 0, 0)
    v.add_color_stop_rgba(1, 0, 0, 0, 0.45)
    ctx.set_source(v)
    ctx.paint()


@lru_cache(maxsize=None)
def confetti():
    rand = random.Random(1978)
    return [(rand.uniform(-1, 1), rand.uniform(0.35, 1.0), rand.uniform(0, 0.25), rand.uniform(0, TAU),
             rand.uniform(4, 11), BRIGHT[rand.randrange(8)]) for _ in range(110)]


def burst(ctx, t):
    """Confetti out of the set on the hit, in the eight."""
    for aim, power, delay, turn, spin, colour in confetti():
        age = t - HIT - delay
        if age <= 0:
            continue
        slow = (1 - math.exp(-age * 2.2)) / 2.2
        x = EMBLEM[0] + aim * 900 * power * slow
        y = EMBLEM[1] - 1250 * power * slow + 150 * age * age
        if y > H + 20:
            continue
        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(turn + spin * age)
        ctx.scale(1, 0.3 + 0.7 * abs(math.cos(turn + spin * age * 1.3)))
        ctx.rectangle(-7, -4.5, 14, 9)
        ctx.set_source_rgba(*colour, clamp((1.5 - age) / 0.5))
        ctx.fill()
        ctx.restore()


def fittings(ctx, t):
    """The antennas springing up on the hit, and the feet."""
    up = span(t, HIT - 0.06, HIT + 0.3)
    if up <= 0:
        return
    up = back_out(up, 2.4)
    x, y = EMBLEM
    top, bottom = y - SCREEN[1] / 2, y + SCREEN[1] / 2
    ctx.set_source_rgb(*WHITE)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_width(9)
    for side in (-1, 1):
        ctx.move_to(x + side * 15, top - 8)
        ctx.line_to(x + side * (15 + 54 * up), top - 8 - 68 * up)
        ctx.stroke()
        ctx.arc(x + side * (15 + 54 * up), top - 8 - 68 * up, 9.5 * min(1.0, up), 0, TAU)
        ctx.fill()
        ctx.move_to(x + side * 78, bottom + 6)
        ctx.line_to(x + side * (78 + 15 * min(1.0, up)), bottom + 6 + 26 * min(1.0, up))
        ctx.stroke()


def rings(ctx, t):
    for i, colour in enumerate(BRIGHT):
        k = span(t, HIT + 0.06 * i, HIT + 0.06 * i + 1.2)
        if 0 < k < 1:
            ctx.set_source_rgba(*colour, 0.65 * (1 - k) ** 2)
            ctx.set_line_width(4)
            ctx.arc(EMBLEM[0], EMBLEM[1], 170 + 340 * ease_out(k), 0, TAU)
            ctx.stroke()


@lru_cache(maxsize=None)
def word_layout():
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8)
    ctx = cairo.Context(surface)
    font(ctx, FAMILY, WORD_SIZE)
    advances = [ctx.text_extents(letter).x_advance for letter in WORDMARK]
    total = sum(advances) + WORD_TRACK * (len(WORDMARK) - 1)
    x, placed = (W - total) / 2, []
    for letter, advance in zip(WORDMARK, advances):
        placed.append((letter, x))
        x += advance + WORD_TRACK
    return tuple(placed), (W - total) / 2, total


def spaced(ctx, text, y, size, track, alpha, bold=False):
    font(ctx, FAMILY, size, bold=bold)
    ctx.new_path()
    text_path(ctx, text, W / 2, y, track, 'center')
    ctx.set_source_rgba(*WHITE, alpha)
    ctx.fill()


def lockup(ctx, t):
    """VIZELVISION a letter at a time on the closed logo; a rule in the eight; HAPPY PRIDE; and
    the test card's last word."""
    if t < LOGO[0]:
        return
    placed, left, total = word_layout()
    font(ctx, FAMILY, WORD_SIZE)
    step = (LOGO[3] - LOGO[0]) / (len(placed) - 1)
    for index, (letter, x) in enumerate(placed):
        k = span(t, LOGO[0] + index * step, LOGO[0] + index * step + 0.35)
        if k <= 0:
            continue
        ctx.set_source_rgba(*WHITE, min(1.0, k * 2))
        ctx.move_to(x, WORD_Y + 26 * (1 - back_out(k, 2.6)))
        ctx.show_text(letter)
    k = ease_out(span(t, GREETING - 0.1, GREETING + 0.5))
    if k <= 0:
        return
    for i, colour in enumerate(BRIGHT):                     # eight hard stripes, as bars
        seg = total / 8
        grown = clamp(k * 8 - i)
        ctx.rectangle(left + i * seg, RULE_Y, seg * grown + 0.5, 6)
        ctx.set_source_rgb(*colour)
        ctx.fill()
    fade = ease_out(span(t, GREETING + 0.15, GREETING + 0.8))
    spaced(ctx, 'HAPPY PRIDE', TAG_Y + 8 * (1 - fade), 30, 12, 0.95 * fade, bold=True)
    last = ease_out(span(t, GREETING + 0.6, GREETING + 1.2))
    spaced(ctx, 'NORMAL SERVICE WILL NOT RESUME', LAST_Y, 16, 6, 0.6 * last)


# ---------------------------------------------------------------- the frame

def draw(ctx, t, frame):
    ctx.set_source_rgb(0, 0, 0)
    ctx.paint()
    if t >= FADE_OUT[1]:
        return
    settled = span(t, *SHRINK)
    if settled > 0:
        field(ctx, t)
        rings(ctx, t)
        fittings(ctx, t)
    card(ctx, t)
    furniture(ctx, t)
    knob(ctx, t)
    message(ctx, t)
    burst(ctx, t)
    lockup(ctx, t)
    if settled < 1:
        scanlines(ctx, 0.1 * (1 - settled), 3)
    grain(ctx, frame, 0.35)
    opening = span(t, *FADE_IN)
    if opening < 1:                               # the set warming up: a line of light opens
        k = ease_out(opening)
        ctx.set_source_rgb(0, 0, 0)
        ctx.rectangle(0, 0, W, H / 2 * (1 - k))
        ctx.rectangle(0, H - H / 2 * (1 - k), W, H / 2 * (1 - k))
        ctx.fill()
        ctx.set_source_rgba(1, 1, 1, 0.8 * (1 - k))
        ctx.paint()
    to_black(ctx, t, *FADE_OUT)
