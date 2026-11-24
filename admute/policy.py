"""When the programme audio goes quiet, given the detector's P(ad).

Everything leans towards sound: a wrongly muted programme is worse than an ad
that gets through.

  * Mute (provisionally) when P(ad) >= t_provisional with enough evidence behind
    the moment about to air, never during the grace after a take, never while
    the sports feed says play is live, and only at a seam (a black frame or a hard
    cut) after a retraction. Where a mute may start only at a seam (outside games), up
    to seam_window seconds after a black frame also counts: Haiku hears a new spot ~10 s late.
  * Confirm when P(ad) reaches t_confirm within confirm_window; otherwise unmute
    and record a *retracted* mute.
  * Unmute as soon as P(ad) < t_unmute, at the cap, or when the sports feed says
    play resumed. YouTube TV runs 12-20 s behind the feed, so while the detector is still
    sure of an ad there (P(ad) >= t_confirm, now and in what it has seen ahead), the
    feed's word waits for it, at most gate_hold seconds (not for a mute the ad label
    began: the label lingers over the programme's first seconds). After the cap or an "it's the show" override, stay audible until
    a stretch of show has passed.
  * "It's an ad" holds for at least min_hold whatever the detector says, then until
    a black frame or digital silence into show (one seen during the lock counts if it is
    still the show; the seconds seen beyond it must agree), a trusted score bug back, or the cap. Not at a cut: the operator
    pressed it because the detector said "show", and ads cut every few seconds (on
    2026-10-07 five presses each held 10 s, to the next cut, in WJLA's news breaks).
  * Never while a score bug the detector trusts is up (admute/overlays.py): the break
    begins once the game's graphics have gone. Only the operator mutes over one.
  * At once while an ad player's label is up (YouTube TV's "Sponsored"): no seam, P(ad)
    or settled look ahead needed, and the mute holds while the label stays up, even if the
    sports feed says play is live (still not in the grace after a take, or after "it's
    the show"), and through a gap in it no longer than label_gap that the look ahead sees
    the label come back after: its match drops out for a second or two mid-ad. The sound
    still comes back the first second the label is gone for good, never later.
  * ``bug_return`` (off: on 10/5 it held mutes through the stadium b-roll a game comes
    back on): the detector ends a mute only where the score bug is back.
  * In an inning break (the feed's), for reopen_window after an unmute, a mute starts again
    without a seam once the seconds after it are clearly an ad (z_hold, per second): the
    late evidence comes after the seam into a promo was judged.
  * Stable within a break (hysteresis from the lookahead, so nothing is delayed): a
    mute starts only if the seconds already seen beyond it stay ad-like, and ends on a
    dip only if everything seen beyond it agrees it is the programme. Early in an
    inning break MLB's feed knows about, only a seam into clearly the programme ends
    it: not the detector changing its mind mid-shot or about a game-looking spot.

Times are input times of the stretch being aired (the analysis edge minus the
lookahead).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class PolicyConfig:
    lookahead: float = 3.0
    t_provisional: float = 0.9
    t_confirm: float = 0.98
    t_unmute: float = 0.6
    confirm_window: float = 10.0
    min_evidence: float = 2.0
    max_mute: float = 300.0           # TV breaks run up to ~4.5 min
    max_mute_gated: float = 240.0     # with a sports feed: MLB breaks are ~2:00-2:55
    grace: float = 20.0
    show_reset: float = 60.0
    seam_after_unmute: float = 30.0   # after an unmute, re-mute only at a seam of these kinds until this much show
    rearm: tuple = ("black", "cut")   # (only "black" before 2026-10-03: TBS cuts into ads without it)
    # At a hard cut (no black), a mute starts or re-arms only if what follows the cut is clearly
    # an ad (mean per-second logit): a camera cut inside the programme is no break.
    cut_z: float = 2.0
    rearm_gap: float = 10.0           # ... and re-arms only this long after the sound came back (a black
                                      # frame at once): the programme's first seconds may look like an ad
    # Sports breaks run to a clock (MLB: 2:00 between half-innings). Once a mute has run
    # this long with a sports feed, any seam brings the sound back unless what follows it
    # is clearly an ad (P(ad) saturates in a long break, so the evidence after the seam decides).
    # 100 s until 10/7: TBS's breaks ran 137-162 s and FS1's 121-135 s, and a dark frame
    # 105-119 s in let an HBO Max promo, MLB's PSA and a Fox News promo through (10-15 s each).
    typical_break: float = 130.0
    z_hold: float = 4.0               # ... unless what follows the seam is this clearly an ad
    # ... and for this long after any unmute in an inning break (the feed's), a mute starts
    # again without a seam once what follows is that clearly an ad: the late evidence (Haiku,
    # known wording) lands seconds after the seam was judged. On 2026-10-08 a TNT football
    # promo (15 s) and an MLB Shop highlights spot (12 s) played after a seam into them was
    # taken for the game, at P(ad) 1.00 throughout, with no seam to mute at again.
    reopen_window: float = 20.0
    # Where a mute may start: "any" piece the detector is sure of, only at a "seam" (a black
    # frame or a hard cut), or only at a "black" seam. A clearly known ad (audio fingerprint)
    # may start one anywhere.
    open_at: str = "any"
    # ... or this long after a black frame (not a cut: a talk show cuts every few seconds,
    # and the detector is briefly sure in it now and then). A spot it hasn't heard before is a toss-up
    # at its black frame: Haiku's answer comes ~10 s after the words (the transcript lags).
    # On 2026-10-08 (WRC's 6 pm news) the black frames of a 2 min break came at P(ad)
    # 0.06-0.14, 100% a second later, and nothing was muted.
    seam_window: float = 10.0
    # For this long after MLB's feed says the inning ended, a mute ends only at a seam
    # into clearly the programme (the seconds after it this show-like, per-second logit):
    # a dip mid-shot, or a seam into a spot that merely looks a bit like the game, is the
    # detector second-guessing a sports-looking ad.
    break_hold: float = 130.0          # MLB tape: the game came back 124-167 s after the feed's end of inning
    break_z: float = -2.5
    min_hold: float = 30.0            # an operator's "it's an ad" stays quiet at least this long
    held_seams: tuple = ("black", "silence")   # where an operator's mute may end after min_hold
    # A mute the ad label held stays through a gap in it this short, if the look ahead sees the
    # label back by then. Its match drops out for a second or two mid-ad, and a mute it began has
    # nothing else to hold it (P(ad) may be 0: the detector cannot see the ad itself): on
    # 2026-11-23 NHL on YouTube TV went quiet for 5 s, back for 2, quiet for 4, within one ad.
    # Only what is seen ahead decides, so the programme's sound is never late.
    label_gap: float = 3.0
    agree: float = 3.0                # a mute ends when the next this-many seconds seen ahead agree it's the programme
                                      # (all of the look-ahead, 8 s, until 10/5: returns came back late)
    # On 2026-10-07 the feed's "live" ended mutes 4-15 s before YouTube TV's return, six times,
    # each at P(ad) 1.00; the detector saw the return itself 4-18 s later (and 23 s once).
    gate_hold: float = 20.0           # seconds a sure detector may hold a mute after the feed says live
    overlay_veto: bool = True         # no mute starts while a trusted score bug is up
    bug_return: bool = False          # the detector ends a mute only where the score bug is back (too late: off)

    @classmethod
    def from_sensitivity(cls, sensitivity: float, **kw) -> "PolicyConfig":
        """0 = cautious, 1 = eager. The middle is the default."""
        s = min(1.0, max(0.0, sensitivity))
        base = cls(**kw)
        base.t_provisional = 0.97 - 0.14 * s       # 0.97 .. 0.83
        base.t_confirm = 0.995 - 0.04 * s          # 0.995 .. 0.955
        base.t_unmute = 0.75 - 0.3 * s             # 0.75 .. 0.45
        return base


@dataclass
class Span:
    start: float
    end: float | None = None
    confirmed: bool = False
    end_reason: str | None = None     # show | retracted | capped | gated | override | ended
    start_reason: str = "detector"    # detector | override
    peak: float = 0.0
    seam: str | None = None
    why: list | None = None           # [headline, detail]: the confidence and the evidence, when it began
    by_label: bool = False            # an ad label began it (YouTube TV's "Sponsored")
    label_at: float | None = None     # the last second an ad label was up in it (None: never)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Policy:
    cfg: PolicyConfig = field(default_factory=PolicyConfig)
    start: float = 0.0
    gate: object = None               # callable(t) -> 'live' | 'break' | None
    spans: list[Span] = field(default_factory=list)
    current: Span | None = None
    suppressed: bool = False          # after a cap or override: wait for a show stretch
    need_seam: bool = False           # just unmuted: re-mute only at a seam (cfg.rearm)
    show_since: float | None = None
    held: str | None = None           # 'mute' while an operator's mute holds
    held_at: float | None = None      # when the operator said "it's an ad"
    held_seam: bool = False           # a seam into show seen since, with nothing ad-like after it
    break_since: float | None = None  # when the feed's current between-innings window began
    unmuted_at: float | None = None
    live_since: float | None = None   # since when the feed has said play is live
    reopen_until: float | None = None # an unmute in an inning break may be undone until then (cfg.reopen_window)
    black_at: float | None = None     # the last black frame (cfg.seam_window)

    @property
    def muted(self) -> bool:
        return self.current is not None

    def _open(self, t, reason="detector", seam=None, p=0.0):
        self.current = Span(start=t, start_reason=reason, seam=seam, peak=p)

    def _close(self, t, reason):
        span, self.current = self.current, None
        span.end, span.end_reason = t, reason
        self.spans.append(span)
        self.unmuted_at = t
        # Once the sound is back, only a new seam can take it away again: the detector
        # re-deciding that the break "never ended" is exactly the mistake to avoid (P(ad)
        # saturates in a break). In an inning break, the seconds after it clearly an ad
        # (per second, not P(ad)) also may, for a while.
        self.need_seam = True
        self.reopen_until = t + self.cfg.reopen_window if reason == "show" else None
        if reason in ("capped", "override"):
            self.suppressed = True
            self.show_since = None
        return span

    def step(self, segments, edge: float, ahead=()):
        """Apply the detector's view of the stretch about to air. ``ahead``: its view of
        what follows, up to the edge (not airing yet), for hysteresis."""
        c = self.cfg
        segments, ahead = list(segments), list(ahead)
        for i, seg in enumerate(segments):
            t, p = seg.start, seg.p_ad
            rest = [r.p_ad for r in segments[i + 1:] + ahead]
            near = [r.p_ad for r in segments[i + 1:] + ahead if r.start < t + c.agree]
            gate = self.gate(t) if self.gate else None
            if gate != "break":
                self.break_since = None
            elif self.break_since is None:
                self.break_since = t
            if gate != "live":
                self.live_since = None
            elif self.live_since is None:
                self.live_since = t
            if p < 0.5:
                self.show_since = t if self.show_since is None else self.show_since
                if self.suppressed and seg.end - self.show_since >= c.show_reset:
                    self.suppressed = False
                if self.need_seam and seg.end - self.show_since >= c.seam_after_unmute:
                    self.need_seam = False
            else:
                self.show_since = None
            labelled = getattr(seg, "ad_overlay", None)
            if seg.seam == "black":
                self.black_at = t
            if self.current:
                span = self.current
                span.peak = max(span.peak, p)
                if p >= c.t_confirm or labelled:
                    span.confirmed = True
                if labelled:
                    span.label_at = t
                if self.held == "mute":
                    if p >= c.t_unmute:
                        self.held_seam = False
                    elif ((seg.seam in c.held_seams or getattr(seg, "overlay", None))
                          and all(r < c.t_unmute for r in near)):
                        # (not the dip at a black frame between two spots: 10/8 18:10:31)
                        self.held_seam = True
                    locked = t - self.held_at < c.min_hold
                    if not locked and (self.held_seam or t - span.start >= max(c.max_mute, c.max_mute_gated)):
                        self.held = None
                        self._close(t, "show" if p < c.t_unmute else "capped")
                    continue
                back = not (c.bug_return and getattr(seg, "bug_after", None) is False)
                label = labelled or (span.label_at is not None and any(
                    getattr(r, "ad_overlay", None) for r in segments[i + 1:] + ahead if r.start <= t + c.label_gap))
                if label and t - span.start < (c.max_mute_gated if gate else c.max_mute):
                    pass                                  # an ad player's label, up or back in a moment: an ad, for sure
                elif gate == "live":
                    sure = (not span.by_label and p >= c.t_confirm and all(r >= c.t_confirm for r in near)
                            and t - self.live_since < c.gate_hold)
                    if not sure:
                        self._close(t, "gated")
                elif (gate and back and seg.seam in ("black", "silence") and t - span.start >= c.typical_break
                      and (seg.post_z is None or seg.post_z < c.z_hold)):     # (not a cut: ads cut every few seconds)
                    self._close(t, "show")
                elif (back and p < c.t_unmute and all(r < c.t_unmute for r in near)
                      and (gate != "break" or t - self.break_since >= c.break_hold
                           or (seg.seam and seg.post_z is not None and seg.post_z <= c.break_z))):
                    self._close(t, "show")
                elif not span.confirmed and t - span.start >= c.confirm_window:
                    self._close(t, "retracted")
                elif t - span.start >= (c.max_mute_gated if gate else c.max_mute):
                    self._close(t, "capped")
                continue
            known = getattr(seg, "known", False)
            clear_cut = seg.seam == "cut" and seg.post_z is not None and seg.post_z >= c.cut_z
            # a black frame a moment ago, since the sound came back
            black = (self.black_at is not None and t - self.black_at <= c.seam_window
                     and self.black_at > (self.unmuted_at or -1e9))
            where = (c.open_at == "any" or known or labelled or seg.seam == "black" or black
                     or (c.open_at == "seam" and clear_cut))
            reopen = (gate == "break" and self.reopen_until is not None and t <= self.reopen_until
                      and seg.post_z is not None and seg.post_z >= c.z_hold)
            rearmed = seg.seam == "black" or black or labelled or reopen or (
                seg.seam == "cut" and "cut" in c.rearm and clear_cut and t - (self.unmuted_at or -1e9) >= c.rearm_gap)
            over = c.overlay_veto and getattr(seg, "overlay", None) and not labelled
            if ((p >= c.t_provisional or labelled) and not self.suppressed and (gate != "live" or labelled) and not over
                    and t >= self.start + c.grace and edge - t >= c.min_evidence and where
                    and (rearmed or not self.need_seam)
                    and (labelled or all(r >= 0.5 for r in rest))):     # not a flash: what follows stays ad-like
                self.need_seam = False
                self._open(t, seam=seg.seam, p=p)
                self.current.by_label = bool(labelled)
                self.current.label_at = t if labelled else None
                if p >= c.t_confirm or labelled:
                    self.current.confirmed = True

    # operator overrides --------------------------------------------------------
    def override_unmute(self, t: float):
        """'It's the show': sound back now, and no new mute until a show stretch."""
        self.held = None
        if self.current:
            self._close(t, "override")
        else:
            self.suppressed, self.show_since = True, None

    def override_mute(self, t: float):
        """'It's an ad': quiet now, for at least min_hold, then until a black frame or silence into
        show, a trusted score bug back, or the cap."""
        if self.current:
            self.current.confirmed = True
        else:
            self._open(t, reason="override")
            self.current.confirmed = True
        self.held, self.held_at, self.held_seam = "mute", t, False
        self.suppressed = False

    def finish(self, t: float):
        if self.current:
            self._close(t, "ended")

    def learnable(self, aired: float, done: set, after: float = 600.0):
        """Closed breaks old enough to teach the ad libraries, each once: confirmed, and
        not cut short as the programme (a retraction, "it's the show", a pause)."""
        for sp in self.spans:
            if sp.start in done or sp.end is None or sp.end > aired - after:
                continue
            done.add(sp.start)
            if sp.confirmed and sp.end_reason not in ("retracted", "override", "paused"):
                yield sp

    def all_spans(self) -> list[Span]:
        return self.spans + ([self.current] if self.current else [])
