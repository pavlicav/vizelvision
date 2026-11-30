"""The MNFL's sound (promos/music.py's kit; the MNBA's community-access bed and its drum
machine, borrowed from mnba_music.py): an afternoon outdoors (the air, a few sparrows), the
electric piano, marimba and factory-preset drums. Two steps back on the turf; the open
logo on four pump fakes, a bell and a vibraphone a note with the air off the ball; his
cleats and a riser for the run, the whistle, and the bed stops dead: three people cheer,
somebody whistles, the scoreboard clunks over to 6, the ball thumps into the turf and
bounces off. Then he cries, two slide-whistle sobs, and a gentle chord says that's OK. The
microphone arrives with a thump and a chirp of feedback; a warm, sincere pad holds the
interview, with a sniff. The closed logo on bells and a modest synth brass, the bed back
in D under the tagline, and a marimba's D F# A D for EVERYONE WATCHES MEN'S SPORTS.
"""
import numpy as np

import jingle as J
import music as M
import sonic as S
from mnba_music import arpeggio, chords, drum_machine

SR = M.SR


def thud(vel=1.0):
    """A cleat, or a football, on turf: a low thump and a little grass."""
    n = int(0.25 * SR)
    t = J.times(n)
    thump = np.sin(2 * np.pi * np.cumsum(65 + 60 * np.exp(-t / 0.015)) / SR) * np.exp(-t / 0.06)
    grass = J.butter(J.noise(n), 'band', [500, 3000]) * np.exp(-t / 0.03) * 0.3
    return (thump + grass) * vel


def cue(voice):
    P = M.hits('mnfl')
    length, end = P.DURATION, P.FADE[1]
    desk = S.Desk(length)
    n = int(length * SR)
    t = J.times(n)
    air = J.butter(J.noise(n), 'band', [200, 1400]) * (0.07 + 0.03 * np.sin(2 * np.pi * 0.3 * t))   # outdoors
    desk.add(air, 0.0, 0.3, hall=0.05)
    birds = np.random.default_rng(55)
    for when in (0.15, 1.15, 3.95, 5.2, 8.9):
        desk.add(M.chirp(birds), when, 0.05, float(birds.uniform(-0.8, 0.8)), hall=0.3)

    # The bed, until the whistle: C, Am, C6 under the logo (C E G A), F.
    plan = ((0.0, 1.0, (36, 60, 64, 67, 71)), (1.0, 0.5, (33, 57, 60, 64, 67)), (1.5, 1.0, (36, 60, 64, 67, 69)),
            (2.5, 0.75, (41, 57, 60, 65, 69)))
    chords(desk, plan, P.TOUCHDOWN)
    arpeggio(desk, plan, 0.0, P.TOUCHDOWN)
    drum_machine(desk, 0.0, P.TOUCHDOWN)

    for when in P.DROPBACK:                                          # two steps back
        desk.add(thud(0.7), when + 0.1, 0.4, -0.2, hall=0.15)
    for (offset, beats), when, note in zip(S.LOGO_RHYTHM, P.PUMPS, M.OPEN):   # the open logo, a note a pump fake
        desk.add(J.bell(note, 1.8, 0.9), when, 0.26, 0.2, hall=0.4)
        desk.add(M.vibes(note - 12, 1.4), when, 0.32, -0.2, hall=0.35)
        desk.add(J.brass(note - 12, beats * M.BEAT * 0.9, 0.75), when, 0.09, 0.0, hall=0.3)
        desk.add(J.whoosh(0.16), when - 0.04, 0.12, -0.2, hall=0.15)

    stride = 0.11                                                    # the run, and the whistle
    for k in range(int((P.RUN[1] - P.RUN[0]) / stride)):
        desk.add(thud(0.8), P.RUN[0] + (k + 0.5) * stride, 0.36, -0.3 + 0.12 * k, hall=0.15)
    desk.add(J.riser(P.TOUCHDOWN - P.RUN[0], 6000), P.RUN[0], 0.16, hall=0.3)
    desk.add(M.ref_whistle(0.6, 1.0), P.TOUCHDOWN, 0.42, 0.45, hall=0.4)
    hands = np.random.default_rng(19)
    for k in range(13):                                              # three people, delighted
        desk.add(J.clap(float(hands.uniform(0.5, 0.9))), P.TOUCHDOWN + 0.1 + k * 0.047 + float(hands.uniform(0, 0.02)),
                 0.2, float(hands.choice((-0.7, -0.45, -0.3))), hall=0.25)
    desk.add(M.whistle(0.8), P.TOUCHDOWN + 0.2, 0.1, -0.6, hall=0.3)
    desk.add(M.clunk(0.6), P.HOME_SCORES, 0.3, 0.35, hall=0.2)       # six points
    for k, when in enumerate(P.BOUNCES):                             # the spike, and the ball going where it likes
        desk.add(thud(1.0 - 0.22 * k), when, 0.7 - 0.14 * k, 0.4, hall=0.2)

    for k, when in enumerate(P.SOBS):                                # he cries
        desk.add(M.glide(720 - 90 * k, 400 - 60 * k, 0.3, 0.9), when, 0.24, 0.3, hall=0.3)
    for i, note in enumerate((53, 57, 60, 64)):                      # that's OK
        desk.add(J.epiano(note, 0.6, 0.45), P.CRY + 0.12 + 0.03 * i, 0.08, -0.2 + 0.15 * i, hall=0.45)

    desk.add(thud(0.6), P.MIC, 0.3, 0.45, hall=0.3)                  # the microphone, and its feedback
    desk.add(M.beep(98, 0.14, 0.5), P.MIC + 0.04, 0.05, 0.45, hall=0.5)
    desk.wide(lambda: J.pad_voice((53, 60, 64, 69), 1.1, 0.4, 0.8), P.MIC - 0.1, 0.05, hall=0.5)   # sincerely
    desk.wide(lambda: J.pad_voice((55, 62, 65, 67), 0.6, 0.3, 0.8), P.MIC + 0.95, 0.05, hall=0.5)
    for i, note in enumerate((53, 57, 60, 64, 67)):
        desk.add(J.epiano(note, 0.9, 0.5), P.MIC + 0.02 + 0.06 * i, 0.07, -0.3 + 0.15 * i, hall=0.5)
    for i, note in enumerate((55, 60, 62, 65)):
        desk.add(J.epiano(note, 0.7, 0.45), P.MIC + 0.8 + 0.05 * i, 0.06, -0.3 + 0.2 * i, hall=0.5)
    for when in (P.LOOK_DOWN[0] - 0.28, P.LOOK_DOWN[0] - 0.12):      # a sniff
        desk.add(M.hiss(0.14, 0.8), when, 0.07, 0.25, hall=0.2)

    S.logo(desk, P.CLOSED, M.CLOSED, organ_=False, gain=0.85)        # the closed logo: the end card
    plan_d = ((P.CLOSED, 1.0, (38, 62, 66, 69, 73)), (P.CLOSED + 1.0, 1.0, (35, 59, 62, 66, 69)),
              (P.CLOSED + 2.0, 0.75, (43, 59, 62, 67, 71)), (P.CLOSED + 2.75, 0.5, (45, 61, 64, 69)),
              (P.CLOSED + 3.25, 0.6, (38, 62, 66, 69, 74)))
    chords(desk, plan_d, end - 0.2, gain=0.9)
    arpeggio(desk, plan_d, P.CLOSED + 1.0, end - 0.3, gain=0.8)
    drum_machine(desk, P.CLOSED + 1.0, end - 0.3, gain=0.75)
    for i, note in enumerate((74, 78, 81, 86)):                      # EVERYONE WATCHES MEN'S SPORTS
        desk.add(J.marimba(note, 0.9), P.TAGLINE + 0.07 * i, 0.12, -0.3 + 0.2 * i, hall=0.35)
    return M.mixdown(desk, voice, length, end, grit=1.0)
