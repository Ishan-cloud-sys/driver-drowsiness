import math
from types import SimpleNamespace

import pytest

from fatigue import live as live_mod
from fatigue.cabin import get_profile
from fatigue.config import Config, ConfigError, load_config
from fatigue.headmove import (DOWN, FORWARD, HEAD_DOWN, HEAD_TILT, LEFT, LOOK_AWAY, NOD, RIGHT, UNKNOWN,
                              HeadMovementDetector, fuse_head, head_level)
from fatigue.live import LiveSession
from fatigue.models import FusionModel
from fatigue.sinks import RecordingSink, SinkRouter
from fatigue.sources import FeatureSource
from fatigue.stream import StreamProcessor

C = load_config()
H = C.head_move
NAN = math.nan


def feed(pitch=0.0, yaw=0.0, roll=0.0, dur=6.0, det=None, t0=0.0):
    det = det or HeadMovementDetector(H)
    val = lambda f, t: f(t) if callable(f) else f
    ev = []
    for i in range(int(dur * 30)):
        t = i / 30
        ev += [k for _, k in det.push(t0 + t, val(pitch, t), val(yaw, t), val(roll, t))]
    return ev, det


def pulse(deg, a, b):
    return lambda t: deg if a <= t < b else 0.0


def test_still_head_and_small_movement_raise_nothing():
    assert feed()[0] == []
    assert feed(pitch=lambda t: 8 * math.sin(t), yaw=lambda t: 15 * math.sin(t), roll=lambda t: 8 * math.sin(t))[0] == []


def test_nod_is_a_short_drop_and_recovery():
    assert feed(pitch=pulse(25, 1, 2))[0] == [NOD]
    assert feed(pitch=pulse(25, 1, 1.07))[0] == []                  # a single-frame glitch is not a nod
    assert feed(pitch=pulse(-25, 1, 2))[0] == []                    # looking up is not a nod


def test_held_down_is_head_down_not_nod():
    ev, det = feed(pitch=pulse(25, 1, 4.5))
    assert ev == [HEAD_DOWN]
    assert det.features(6.0, 3.0)["head_down_s"] == pytest.approx(3.5, abs=0.2)


def test_look_away_needs_to_be_sustained_and_reports_side():
    assert feed(yaw=pulse(45, 1, 2))[0] == []                       # mirror check
    ev, det = feed(yaw=pulse(45, 1, 9), dur=5)
    assert ev == [LOOK_AWAY] and det.state == RIGHT
    assert feed(yaw=pulse(-45, 1, 9), dur=5)[1].state == LEFT


def test_pitch_is_ignored_while_turned():
    assert feed(pitch=pulse(25, 1.5, 2.5), yaw=pulse(45, 1, 3))[0] == []


def test_tilt():
    for s in (1, -1):
        assert feed(roll=pulse(30 * s, 1, 5))[0] == [HEAD_TILT]


def test_hysteresis_does_not_split_one_drop_into_many_nods():
    ev, _ = feed(pitch=lambda t: 15 + 3 * math.sin(20 * t) if 1 <= t < 2.5 else 0.0)
    assert ev == [NOD]


def test_face_lost_while_down_keeps_counting_but_not_forever():
    ev, det = feed(pitch=lambda t: 0.0 if t < 1 else 25.0 if t < 1.6 else NAN, dur=6)
    assert ev == [HEAD_DOWN] and det.state == DOWN
    _, det = feed(pitch=lambda t: 0.0 if t < 1 else 25.0 if t < 1.6 else NAN, dur=20)
    assert det.state == UNKNOWN and det.features(20, 3.0)["head_down_s"] == 0


def test_face_lost_from_forward_pose_is_not_head_down():
    ev, det = feed(pitch=lambda t: 0.0 if t < 1 else NAN)
    assert ev == [] and det.state == UNKNOWN


def test_levels_and_fusion():
    w = lambda **k: {"head_down_s": 0.0, "n_head_nod": 0.0, "head_tilt_s": 0.0, "head_away_s": 0.0, **k}
    assert head_level(w(), H) == 0
    assert head_level(w(head_away_s=20.0), H) == 0                  # looking away is inattention, never fatigue
    assert head_level(w(n_head_nod=H.nods_mild), H) == 1 and head_level(w(n_head_nod=H.nods_moderate), H) == 2
    assert head_level(w(head_tilt_s=H.tilt_s), H) == 1
    assert head_level(w(head_down_s=H.down_s), H) == 2 and head_level(w(head_down_s=H.down_severe_s), H) == 3
    assert fuse_head(0, "blind", 0) == (0, "blind") and fuse_head(0, "blind", 3) == (3, "degraded")
    assert fuse_head(3, "full", 1) == (3, "full")                   # head evidence can only raise the level


def test_disabled():
    cfg = C.replace(head_move={"enabled": False})
    det = HeadMovementDetector(cfg.head_move)
    assert feed(pitch=pulse(25, 1, 4), det=det)[0] == []
    assert head_level({"head_down_s": 9, "n_head_nod": 9, "head_tilt_s": 9}, cfg.head_move) == 0


def test_config_validation():
    with pytest.raises(ConfigError):
        C.replace(head_move={"down_s": 0.1})
    with pytest.raises(ConfigError):
        C.replace(head_move={"nods_mild": 9})


# ------------------------------------------------------------------------- in the pipeline
def rows(dur, pitch=0.0, yaw=0.0, face=lambda t: 1):
    """An otherwise awake driver whose camera sits off-centre (raw neutral: pitch +25, yaw -12)."""
    val = lambda f, t: f(t) if callable(f) else f
    out = []
    for i in range(int(dur * 30)):
        t = i / 30
        ear = 0.05 if (t % 4) < 0.15 else 0.30
        ok = face(t)
        out.append({"t": t, "face_found": ok, "ear": ear if ok else NAN, "ear_l": ear if ok else NAN,
                    "ear_r": ear if ok else NAN, "mar": .1, "squint": 0.05, "pitch": 25 + val(pitch, t), "yaw": -12 + val(yaw, t),
                    "roll": 1.0, "head_above": .85, "tilt": 0.0, "wrist_dist": 2.0, "wrist_vis": .9})
    return out


def test_neutral_pose_is_learned_so_camera_offset_is_not_head_down():
    sp = StreamProcessor(C)
    w = sp.run(rows(60))
    assert not sp.head.events and sp.head.state == FORWARD and all(x["head_level"] == 0 for x in w)


def test_nothing_fires_before_the_neutral_pose_is_known():
    sp = StreamProcessor(C); sp.run(rows(15, pitch=pulse(30, 5, 12)))
    assert not sp.head.events


def quiet(monkeypatch):
    monkeypatch.setattr(live_mod, "raw_level", lambda *_: 0)        # isolate head evidence from the learned model


def run(model, r, profile="solo_goods_truck", **k):
    rec = RecordingSink()
    s = LiveSession(model, get_profile(profile), SinkRouter({}, rec), "d", **k)
    return s.run(FeatureSource(r)), rec, s


def test_live_nods_raise_alert_with_head_reason(model, monkeypatch):
    quiet(monkeypatch)
    ups, rec, _ = run(model, rows(90, pitch=lambda t: 28.0 if 50 < t < 80 and (t % 6) < 1 else 0.0))
    assert max(u.level for u in ups) == 2 and any("nodding off" in a.message for a in rec.actions)
    assert sum(u.head_events.count(NOD) for u in ups) == 5          # each event reported exactly once


def test_live_head_down_reaches_severe_even_when_the_face_is_lost(model, monkeypatch):
    quiet(monkeypatch)
    ups, rec, _ = run(model, rows(75, pitch=pulse(28, 60, 99), face=lambda t: 0 if t > 60.8 else 1))
    assert max(u.level for u in ups) == 3
    assert any(a.style == "alarm" and "head down" in a.message for a in rec.actions)


def test_live_look_away_is_a_notice_not_a_fatigue_level(model, monkeypatch):
    quiet(monkeypatch)
    ups, rec, _ = run(model, rows(80, yaw=pulse(45, 60, 64)), profile="ambulance_patient")
    assert max(u.level for u in ups) == 0
    n = [a for a in rec.actions if "Eyes on the road" in a.message]
    assert len(n) == 1 and n[0].channel == "private"                # never spoken aloud next to a patient


def test_acknowledge_clears_past_nods(model, monkeypatch):
    quiet(monkeypatch)
    rec = RecordingSink()
    s = LiveSession(model, get_profile("solo_goods_truck"), SinkRouter({}, rec), "d")
    for r in rows(90, pitch=lambda t: 28.0 if 50 < t < 80 and (t % 6) < 1 else 0.0):
        s.process(SimpleNamespace(t=r["t"], features=r, image=None))
        if abs(r["t"] - 82) < 1e-6:
            s.acknowledge(r["t"])
    assert s.policy.level == 0


def test_evaluation_uses_the_same_rule(cfg, windows):
    from fatigue import evaluation as ev
    D = ev.prepare(windows[0], cfg)
    pred = ev.run_loso(D, cfg, "adaptive", prepared=True)
    on = ev.add_levels(pred.assign(head_level=3), cfg)
    assert (on["level"].groupby(on["video"]).max() == 3).all()
    off = ev.add_levels(pred.assign(head_level=0), cfg)
    assert off["level"].sum() < on["level"].sum()


def test_old_bundle_without_head_config_still_loads(model, tmp_path):
    import copy
    m = copy.deepcopy(model)
    del m.cfg.__dict__["head_move"]
    p = str(tmp_path / "old.joblib")
    import joblib
    joblib.dump({"version": 1, "model": m}, p)
    assert FusionModel.load(p).cfg.to_dict() == Config().to_dict()
