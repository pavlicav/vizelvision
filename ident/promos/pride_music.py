"""Do Not Adjust Your Set's sound (pride.py). The test card: a 1 kHz tone and a little mains
hum. The COLOR control: the display's beeps climbing as it is turned up, and the tone bends
down out of the way into the key. The eight bars flip on the eight notes of the scale, do to
do (a flap, a bell, an electric piano, a kick creeping in under them). The open logo as the
plate flips to PLEASE STAND PROUD, and a four-on-the-floor starts: kick, offbeat hats, claps
on two and four, a bass bouncing its octave, a pad. A rush of air as the bars turn and fly;
the display's ticks as it types. A riser and a roll as the flag settles into the set; the hit,
up the whole step to D, and the closed logo with the choir over the same groove; a shimmer
for HAPPY PRIDE, and it rings out.
"""
import numpy as np

import jingle as J
import music as M
import sonic as S

SR = M.SR
rng = np.random.default_rng(1978)


def tone(length, hz=1000.0, bend=None):
    """The test card's tone; bend=(when, to) glides it to another pitch at the end."""
    n = int(length * SR)
    t = J.times(n)
    f = np.full(n, hz)
    if bend:
        when, to = bend
        f = hz * (to / hz) ** np.clip((t - when) / (length - when), 0, 1)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR)
    return x * np.clip(t / 0.02, 0, 1) * np.clip((length - t) / 0.04, 0, 1) * 0.3


def hum(length):
    n = int(length * SR)
    t = J.times(n)
    x = np.sin(2 * np.pi * 60 * t) + 0.5 * np.sin(2 * np.pi * 120 * t) + 0.25 * np.sin(2 * np.pi * 180 * t)
    return x * np.clip(t / 0.1, 0, 1) * np.clip((length - t) / 0.1, 0, 1) * 0.3


def flap(vel=1.0):
    """A bar flipping over: a card's snap."""
    n = int(0.09 * SR)
    t = J.times(n)
    x = J.butter(J.noise(n), 'band', [700, 6000]) * np.exp(-t / 0.012) + np.sin(2 * np.pi * 210 * t) * np.exp(-t / 0.02)
    return np.tanh(2 * x) * vel * 0.5


def groove(desk, start, stop, root, gain=1.0):
    k = 0
    while start + k * M.BEAT / 2 < stop - 1e-9:
        when = start + k * M.BEAT / 2
        if k % 2 == 0:
            desk.add(J.kick(0.9), when, 0.65 * gain, hall=0.02)
        else:
            desk.add(J.hat(0.55, open_=True), when, 0.16 * gain, 0.35, hall=0.05)
        if k % 4 == 2:
            desk.add(J.clap(0.7), when, 0.42 * gain, 0.1, hall=0.15)
        desk.add(J.bass(root + (12 if k % 2 else 0), 0.2, 0.85), when, 0.4 * gain)
        for s in (0, 0.25):
            desk.add(J.hat(0.35), when + s * M.BEAT, 0.12 * gain, -0.3, hall=0.03)
        k += 1


def cue(voice):
    P = M.hits('pride')
    length, end = P.DURATION, P.FADE_OUT[1]
    desk = S.Desk(length)
    # the test card
    desk.add(tone(P.SCALE[0] - 0.12, bend=(P.KNOB[0] - 0.12, float(J.hz(72)))), 0.12, 0.3, 0.0, hall=0.05)
    desk.add(hum(P.SCALE[0]), 0.1, 0.12, 0.0, hall=0.1)
    desk.add(M.click(1.0), 0.02, 0.3, 0.0, hall=0.1)                        # the set switched on
    for i in range(8):                                                     # COLOR, up and up
        when = P.KNOB[0] + (P.KNOB[1] - P.KNOB[0]) * i / 8
        desk.add(M.square(84 + i, 0.045, 0.5, 0.6), when, 0.16, -0.5, hall=0.1)
    # eight bars, eight notes
    for k, (when, note) in enumerate(zip(P.SCALE, (72, 74, 76, 77, 79, 81, 83, 84))):
        pan = -0.7 + 0.2 * k
        desk.add(flap(1.0), when - 0.03, 0.4, pan, hall=0.15)
        desk.add(J.bell(note + 12, 1.6, 0.8), when, 0.22, pan, hall=0.4)
        desk.add(J.epiano(note, 0.3, 0.8), when, 0.26, -pan, hall=0.3)
        desk.add(J.marimba(note - 12, 0.9), when, 0.22, pan / 2, hall=0.3)
        desk.add(M.square(note + 12, 0.04, 0.5, 0.5), when, 0.08, -0.5, hall=0.1)
        if k % 2 == 0:
            desk.add(J.kick(0.5 + 0.1 * k), when, 0.3 + 0.07 * k, hall=0.02)
        if k >= 4:
            desk.add(J.hat(0.5), when + 0.125, 0.14, 0.3, hall=0.03)
    desk.wide(lambda: J.pad_voice((48, 55, 60, 64), P.OPEN_LOGO[0] - P.SCALE[0], 1.2, 0.3), P.SCALE[0], 0.08, hall=0.4)
    for i in range(4):
        desk.add(J.snare(0.4 + 0.15 * i), P.OPEN_LOGO[0] - 0.25 + i * 0.0625, 0.35, 0.1, hall=0.1, room=0.5)
    # PLEASE STAND PROUD: the open logo, and the groove
    desk.add(flap(1.0), P.OPEN_LOGO[0] - 0.03, 0.5, 0.0, hall=0.2)
    desk.add(J.crash(0.8, 2.2), P.OPEN_LOGO[0], 0.2, 0.3, hall=0.3)
    S.logo(desk, P.OPEN_LOGO[0], M.OPEN, gain=1.0)
    groove(desk, P.OPEN_LOGO[0], P.SHRINK[0] + 0.2, 36)
    desk.wide(lambda: J.pad_voice((60, 64, 67, 71, 74), P.SHRINK[0] - P.OPEN_LOGO[0] - 0.3, 0.2, 0.5),
              P.OPEN_LOGO[0], 0.07, hall=0.4)
    for k, when in enumerate(np.arange(P.OPEN_LOGO[3] + 0.5, P.SHRINK[0], 0.5)):     # stabs on the offbeats
        for note in (67, 72, 76):
            desk.add(J.epiano(note, 0.14, 0.8), when + 0.25, 0.1, 0.4, hall=0.25)
    # the turn, and the display typing
    desk.add(J.whoosh(P.TURN[1] - P.TURN[0] + 0.15), P.TURN[0] - 0.1, 0.24, 0.0, hall=0.3)
    desk.add(S.crowd(P.SHRINK[1] - P.TURN[0], swell=(0.0, 0.6)), P.TURN[0], 0.07, 0.0, hall=0.3)
    for start, count in ((P.ADJUST, 23), (P.LOOK, 29)):
        for i in range(0, count, 2):
            desk.add(M.tap(0.6), start + i / 38, 0.1, -0.6, hall=0.05)
    # into the set
    desk.add(J.riser(P.SHRINK[1] - P.SHRINK[0], 9000), P.SHRINK[0], 0.24, 0.0, hall=0.3)
    for i in range(6):
        desk.add(J.snare(0.35 + 0.12 * i), P.HIT - 0.375 + i * 0.0625, 0.4, rng.uniform(-0.2, 0.2), hall=0.1, room=0.6)
    J.hit(desk, 62, P.HIT, big=True)
    for when, pan in ((P.HIT, -0.7), (P.HIT + 0.05, 0.7)):
        desk.add(M.pop(1.0), when, 0.25, pan, hall=0.25)
    S.logo(desk, P.LOGO[0], M.CLOSED, choir=True, gain=1.05)
    groove(desk, P.HIT, P.FADE_OUT[0] - 0.45, 38)
    desk.wide(lambda: J.pad_voice((62, 66, 69, 73, 76), P.FADE_OUT[0] - P.HIT - 0.5, 0.1, 0.7), P.HIT, 0.08, hall=0.45)
    for when, note in zip(P.LOGO, M.CLOSED):
        desk.add(J.epiano(note - 12, 0.4, 0.8), when, 0.18, 0.25, hall=0.3)
    for i, note in enumerate((74, 78, 81, 86, 90, 93, 98, 102)):                   # eight, once more, for the rule
        desk.add(M.glass(note, 1.6, 0.6), P.GREETING - 0.1 + i * 0.06, 0.06, -0.7 + 0.2 * i, hall=0.55)
    desk.add(J.bass(38, 1.0, 0.8), P.FADE_OUT[0] - 0.4, 0.3)
    desk.add(J.bell(86, 2.0, 0.7), P.FADE_OUT[0] - 0.4, 0.14, 0.0, hall=0.5)
    return M.mixdown(desk, voice, length, end, grit=0.4)
