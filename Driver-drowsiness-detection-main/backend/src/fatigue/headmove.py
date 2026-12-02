"""Head-movement detector: nodding off, head held down, looking away, head tilted.

Rule-based and interpretable, like behaviour.py, and NOT validated on labelled real data.
All angles are relative to the driver's own neutral pose (reference.py): raw head-pose angles carry
a per-camera, per-face offset, so absolute thresholds would misfire.

Fatigue evidence  : nod, head_down, head_tilt  -> head_level(), combined with the model's level
Inattention       : look_away                  -> attention notice only, never counted as fatigue
"""
from __future__ import annotations

import math
from collections import deque
from typing import Deque, List, Mapping, Optional, Tuple

import numpy as np

from .config import HeadMoveCfg

NOD, HEAD_DOWN, LOOK_AWAY, HEAD_TILT = "nod", "head_down", "look_away", "head_tilt"
KINDS = (NOD, HEAD_DOWN, LOOK_AWAY, HEAD_TILT)
FORWARD, UNKNOWN = "forward", "unknown"
DOWN, LEFT, RIGHT, TILTED = "down", "left", "right", "tilted"
NAN = math.nan


class _Hold:
    """Tracks one continuous excursion above `on`, ending below `on * release`."""

    def __init__(self, on: float, c: HeadMoveCfg):
        self.on, self.off, self.c = on, on * c.release_frac, c
        self.start: Optional[float] = None
        self.last: float = -math.inf
        self.flagged = False

    def reset(self) -> None:
        self.start, self.flagged = None, False

    def duration(self, t: float) -> float:
        return t - self.start if self.start is not None else 0.0

    def push(self, t: float, x: float) -> float:
        """Returns the duration of an excursion that has just ended cleanly, else 0."""
        if not math.isfinite(x):
            if self.start is not None:
                # a head that drops or turns far enough takes the face out of view: keep counting for a while
                seen = self.last - self.start
                limit = self.c.lost_hold_s if seen >= self.c.nod_min_s else self.c.max_gap_s
                if t - self.last > limit:
                    self.reset()
            return 0.0
        if self.start is None:
            if x >= self.on:
                self.start, self.flagged = t, False
            self.last = t
            return 0.0
        self.last = t
        if x < self.off:
            d = self.duration(t)
            self.reset()
            return d
        return 0.0


class HeadMovementDetector:
    """Causal: push() one frame at a time, returns the events that fired on that frame."""

    def __init__(self, cfg: HeadMoveCfg):
        self.cfg = cfg
        self._down, self._tilt = _Hold(cfg.nod_deg, cfg), _Hold(cfg.tilt_deg, cfg)
        self._away = _Hold(cfg.turn_deg, cfg)
        self._raw: Deque[Tuple[float, float, float, float]] = deque()
        self.events: Deque[Tuple[float, str]] = deque()
        self._ended: Deque[Tuple[float, str, float]] = deque()      # (t_end, kind, duration)
        self.state, self.pitch, self.yaw, self.roll = UNKNOWN, NAN, NAN, NAN
        self._side = RIGHT

    def push(self, t: float, pitch: float, yaw: float, roll: float) -> List[Tuple[float, str]]:
        c, new = self.cfg, []
        if not c.enabled:
            return new
        seen = math.isfinite(pitch) and math.isfinite(yaw) and math.isfinite(roll)
        if seen:
            self._raw.append((t, pitch, yaw, roll))
        while self._raw and t - self._raw[0][0] > c.smooth_s:
            self._raw.popleft()
        # short causal median: one bad pose solution must not start or end an excursion
        self.pitch, self.yaw, self.roll = (np.median([r[1:] for r in self._raw], axis=0).tolist()
                                           if seen else (NAN, NAN, NAN))
        if seen and abs(self.yaw) >= c.turn_deg * c.release_frac:
            self._side = RIGHT if self.yaw > 0 else LEFT            # image side (subject's left is image-right)

        self._hold(t, self._away, LOOK_AWAY, abs(self.yaw), c.away_s, new)
        # pitch and roll are unreliable on a strongly turned face, so do not start those excursions there
        turned = self._away.start is not None
        self._hold(t, self._tilt, HEAD_TILT, NAN if turned else abs(self.roll), c.tilt_s, new)
        d = self._hold(t, self._down, HEAD_DOWN, NAN if turned else self.pitch, c.down_s, new)
        if c.nod_min_s <= d < c.down_s:
            new.append((t, NOD))

        self.events.extend(new)
        keep = max(c.context_s, 10.0)
        while self.events and t - self.events[0][0] > keep:
            self.events.popleft()
        while self._ended and t - self._ended[0][0] > keep:
            self._ended.popleft()
        self.state = (DOWN if self._down.duration(t) >= c.nod_min_s else
                      self._side if self._away.duration(t) >= c.nod_min_s else
                      TILTED if self._tilt.duration(t) >= c.nod_min_s else
                      FORWARD if seen else UNKNOWN)
        return new

    def _hold(self, t: float, h: _Hold, kind: str, x: float, min_s: float, new: list) -> float:
        ended = h.push(t, x)
        if ended:
            self._ended.append((t, kind, ended))
        if h.start is not None and not h.flagged and h.duration(t) >= min_s:
            h.flagged = True
            new.append((t, kind))
        return ended

    def clear(self) -> None:
        """Driver acknowledged: past nods and holds stop counting (a hold still in progress restarts)."""
        self.events.clear(); self._ended.clear()
        for h in (self._down, self._tilt, self._away):
            h.reset()

    def features(self, t: float, window_s: float) -> dict:
        def longest(kind, h):
            past = [d for te, k, d in self._ended if k == kind and t - te <= window_s]
            return float(max(past + [h.duration(t)]))
        return {"n_head_nod": float(sum(1 for te, k in self.events if k == NOD and t - te <= self.cfg.context_s)),
                "head_down_s": longest(HEAD_DOWN, self._down), "head_tilt_s": longest(HEAD_TILT, self._tilt),
                "head_away_s": longest(LOOK_AWAY, self._away)}

    def snapshot(self, t: float) -> dict:
        """Current state for display."""
        return {"state": self.state, "pitch": self.pitch, "yaw": self.yaw, "roll": self.roll,
                **self.features(t, 0.0)}


def head_level(w: Mapping[str, float], cfg: HeadMoveCfg) -> int:
    """Instantaneous fatigue level (0..3) supported by head movement alone, before persistence."""
    if not cfg.enabled:
        return 0
    down, nods, tilt = w["head_down_s"], w["n_head_nod"], w["head_tilt_s"]
    if down >= cfg.down_severe_s:
        return 3
    if down >= cfg.down_s or nods >= cfg.nods_moderate:
        return 2
    return 1 if (nods >= cfg.nods_mild or tilt >= cfg.tilt_s) else 0


def head_reason(w: Mapping[str, float], cfg: HeadMoveCfg) -> str:
    if w["head_down_s"] >= cfg.down_s:
        return f"head down for {w['head_down_s']:.0f} s"
    if w["n_head_nod"] >= cfg.nods_mild:
        return f"nodding off ({w['n_head_nod']:.0f} nods in the last {cfg.context_s:.0f} s)"
    return "head falling to one side"


def fuse_head(raw: int, mode: str, hl: int) -> Tuple[int, str]:
    """Combine the model's raw level with head evidence (shared by live monitoring and evaluation).
    A face that left the view while the head was down is evidence, so the policy must not treat it as blind."""
    if hl <= 0:
        return raw, mode
    return max(raw, hl), ("degraded" if mode == "blind" else mode)
