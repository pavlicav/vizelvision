"""Corporate Pride's sound (pride_inc.py). Headquarters: office hush, a phone, and two bars of
grey hold music on an electric piano; the calendar page tears and JUNE 1 dings; the sign
clunks over and the open logo comes in brass and organ, a banner unrolling (a slide, a pop)
on each step of a run up; on the last note the works: a crash, the crowd, a horn, the cannons.
The boardroom: an eighties sales-conference groove; a blip a bar for January to May; June
rising on a slide whistle and a riser until it breaks the board (a crack, a crash); UP 600%
(an orchestra hit and a cash register); the sunglasses (a slide down, a ding). The card: a
riser, then the closed logo with everything, choir and all, as CORPORATE and PRIDE drop in;
the rubber stamp (a great thump); one last ka-ching.
"""
import numpy as np

import jingle as J
import music as M
import sonic as S

SR = M.SR
rng = np.random.default_rng(600)


def kaching(vel=1.0):
    """A cash register: the drawer's clunk and two bright bells."""
    n = int(0.9 * SR)
    out = np.zeros(n)
    drawer = M.click(1.0)
    out[:len(drawer)] += drawer
    for at, midi in ((0.05, 96), (0.13, 101)):
        bell = J.bell(midi, 0.7, 0.9)
        start = int(at * SR)
        out[start:start + len(bell)] += bell[:n - start] * 0.8
    return out * vel


def tear(vel=1.0):
    """A page torn off a pad."""
    n = int(0.28 * SR)
    t = J.times(n)
    rip = J.butter(J.noise(n), 'band', [1800, 9000]) * (0.6 + 0.4 * np.sign(np.sin(2 * np.pi * (60 + 240 * t / 0.28) * t)))
    return rip * np.clip(t / 0.01, 0, 1) * np.clip((0.28 - t) / 0.05, 0, 1) * vel * 0.6


def phone(vel=1.0):
    """An office phone trilling down the hall."""
    n = int(0.45 * SR)
    t = J.times(n)
    x = (np.sin(2 * np.pi * 1400 * t) + np.sin(2 * np.pi * 1750 * t)) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 22 * t)))
    return x * np.clip(t / 0.01, 0, 1) * np.clip((0.45 - t) / 0.03, 0, 1) * vel * 0.2


def thump(vel=1.0):
    """A rubber stamp the size of a desk."""
    n = int(0.7 * SR)
    t = J.times(n)
    body = np.sin(2 * np.pi * np.cumsum(48 + 110 * np.exp(-t / 0.025)) / SR) * np.exp(-t / 0.2)
    slap = J.butter(J.noise(n), 'band', [300, 3500]) * np.exp(-t / 0.02)
    return np.tanh(2.5 * (body + 0.7 * slap)) * vel


def stab(desk, notes, when, gate=0.18, gain=1.0):
    for i, note in enumerate(notes):
        desk.wide(lambda n=note: J.brass(n, gate, 1.0), when, 0.1 * gain, 0.3 + 0.1 * i, hall=0.25)


def groove(desk, start, stop, root, gain=1.0):
    """A sales-conference groove: kick on every beat, the gated snare on two and four, a bass
    bouncing its octave, sixteenth hats."""
    k = 0
    while start + k * M.BEAT / 2 < stop - 1e-9:
        when = start + k * M.BEAT / 2
        if k % 2 == 0:
            desk.add(J.kick(1.0), when, 0.75 * gain, hall=0.02)
        if k % 4 == 2:
            desk.add(J.snare(1.0), when, 0.5 * gain, 0.05, hall=0.05, room=1.1)
            desk.add(J.clap(0.8), when, 0.4 * gain, -0.1, hall=0.1)
        desk.add(J.bass(root + (12 if k % 2 else 0), 0.2, 0.9), when, 0.42 * gain)
        for s in (0, 0.25):
            desk.add(J.hat(0.4 if s else 0.55), when + s * M.BEAT, 0.2 * gain, 0.35, hall=0.03)
        k += 1


def cue(voice):
    P = M.hits('pride-inc')
    length, end = P.DURATION, P.IRIS_CLOSE[1]
    desk = S.Desk(length)
    # 1: headquarters, grey
    hush = J.butter(J.noise(int(P.OPEN_LOGO[0] * SR)), 'band', [200, 1800]) * 0.25
    desk.add(hush * np.clip((P.OPEN_LOGO[0] - J.times(len(hush))) / 0.3, 0, 1), 0.0, 0.1, 0.0, hall=0.2)
    desk.add(phone(1.0), 0.15, 0.2, 0.6, hall=0.4)
    for when, chord in ((0.5, (60, 64, 67)), (1.0, (59, 62, 67))):
        for note in chord:
            desk.add(J.epiano(note, 0.4, 0.5), when, 0.12, -0.2, hall=0.25)
    desk.add(tear(1.0), P.TEAR - 0.06, 0.4, 0.5, hall=0.15)
    desk.add(J.bell(96, 1.2, 0.9), P.TEAR + 0.04, 0.3, 0.5, hall=0.4)
    desk.add(J.riser(0.45, 6000), P.OPEN_LOGO[0] - 0.45, 0.15, 0.0, hall=0.3)
    # the sign clunks over; the open logo; a banner a step
    desk.add(M.clunk(1.0), P.OPEN_LOGO[0] - 0.02, 0.5, 0.0, hall=0.2)
    S.logo(desk, P.OPEN_LOGO[0], M.OPEN, gain=1.0)
    for k, (when, note) in enumerate(zip(P.BANNERS, (60, 62, 64, 67, 69, 72))):
        pan = -0.5 + 0.2 * k
        desk.add(M.glide(900 + 120 * k, 380 + 60 * k, 0.3, 0.7), when, 0.14, pan, hall=0.2)
        desk.add(M.pop(0.9), when + 0.3, 0.22, pan, hall=0.2)
        desk.add(J.marimba(note + 12, 0.9), when, 0.25, pan, hall=0.3)
    for when in (P.OPEN_LOGO[0], P.OPEN_LOGO[1], P.OPEN_LOGO[2]):
        desk.add(J.kick(0.9), when, 0.6, hall=0.03)
    # the works
    J.hit(desk, 60, P.BIG, big=True)
    desk.add(S.crowd(P.CUT - P.BIG + 0.2, swell=(0.0, 0.25)), P.BIG, 0.3, 0.0, hall=0.3)
    desk.add(S.horn(0.7, 48), P.BIG, 0.22, -0.3, hall=0.3)
    for when, pan in ((P.BIG, -0.8), (P.BIG + 0.06, 0.8)):
        desk.add(M.boom(0.8), when, 0.3, pan, hall=0.3)
    stab(desk, (72, 76, 79), P.BIG + 0.5)
    stab(desk, (72, 76, 81), P.BIG + 0.75)
    for k in range(2):
        desk.add(J.kick(1.0), P.BIG + 0.5 * k, 0.7, hall=0.02)
    desk.add(J.snare(1.0), P.CUT - 0.4, 0.5, hall=0.05, room=1.0)
    desk.add(J.snare(0.8), P.CUT - 0.15, 0.45, hall=0.05, room=1.0)
    # 2: the boardroom
    desk.add(J.whoosh(0.35), P.CUT - 0.3, 0.2, 0.0, hall=0.3)
    groove(desk, 3.5, P.CUT2, 36, 0.9)
    desk.wide(lambda: J.pad_voice((60, 64, 67, 70), P.JUNE - 3.5, 0.05, 0.3), 3.5, 0.05, hall=0.3)
    for k, when in enumerate(P.BARS):
        desk.add(M.square(72 + 2 * k, 0.07, 0.5, 0.7), when, 0.14, -0.3 + 0.15 * k, hall=0.2)
        desk.add(M.tap(0.9), when, 0.3, -0.3 + 0.15 * k, hall=0.15)
    rise = P.BURST - P.JUNE
    desk.add(M.glide(300, 2600, rise, 0.9), P.JUNE, 0.2, 0.4, hall=0.25)
    desk.add(J.riser(rise, 8000), P.JUNE, 0.22, 0.4, hall=0.3)
    desk.add(M.crack(1.0), P.BURST, 0.45, 0.4, hall=0.25)
    desk.add(J.crash(1.0, 2.2), P.BURST, 0.3, 0.4, hall=0.3)
    desk.add(M.boom(0.7), P.BURST, 0.25, 0.4, hall=0.3)
    desk.wide(lambda: J.orch_hit(60), P.UP, 0.3, 0.6, hall=0.4)
    desk.add(kaching(1.0), P.UP + 0.08, 0.32, -0.3, hall=0.3)
    stab(desk, (72, 76, 79, 84), P.UP)
    stab(desk, (70, 74, 77), P.UP + 0.5, gain=0.8)
    stab(desk, (72, 76, 79), P.UP + 0.75, gain=0.8)
    desk.add(M.glide(1500, 500, 0.3, 0.8), P.SHADES - 0.32, 0.16, -0.6, hall=0.2)
    desk.add(M.click(1.0), P.SHADES, 0.4, -0.6, hall=0.15)
    desk.add(J.bell(98, 1.0, 0.9), P.SHADES + 0.03, 0.22, -0.6, hall=0.4)
    stab(desk, (72, 76, 79), 6.0, gain=0.8)
    for i in range(8):
        desk.add(J.snare(0.3 + 0.09 * i), P.CUT2 + i * 0.0625, 0.4, rng.uniform(-0.2, 0.2), hall=0.1, room=0.5)
    # 3: the card
    desk.add(J.riser(P.LOGO[0] - P.CUT2, 9000), P.CUT2, 0.25, 0.0, hall=0.3)
    desk.add(S.crowd(end - P.CUT2, swell=(0.3, P.STAMP - P.CUT2)), P.CUT2, 0.16, 0.0, hall=0.3)
    J.hit(desk, 62, P.LOGO[0], big=True)
    S.logo(desk, P.LOGO[0], M.CLOSED, choir=True, gain=1.1)
    groove(desk, P.LOGO[0], P.STAMP + 0.9, 38, 1.0)
    for when, note in zip(P.LOGO, M.CLOSED):
        desk.add(J.marimba(note, 1.0), when, 0.2, -0.3, hall=0.3)
    desk.add(M.pop(1.0), P.LOGO[1] + 0.05, 0.2, 0.2, hall=0.2)
    desk.add(M.glide(400, 900, 0.25, 0.7), P.LOGO[2] - 0.1, 0.14, 0.0, hall=0.2)
    desk.add(J.riser(0.3, 5000), P.STAMP - 0.32, 0.15, 0.0, hall=0.2)
    desk.add(thump(1.0), P.STAMP, 0.8, 0.0, hall=0.3)
    desk.wide(lambda: J.orch_hit(62), P.STAMP, 0.4, 0.6, hall=0.45)
    desk.add(J.crash(1.0, 2.4), P.STAMP, 0.3, -0.3, hall=0.3)
    desk.add(S.horn(0.8, 50), P.STAMP, 0.2, 0.3, hall=0.3)
    desk.add(kaching(1.0), P.STAMP + 0.75, 0.3, 0.3, hall=0.35)
    return M.mixdown(desk, voice, length, end, grit=0.8)
