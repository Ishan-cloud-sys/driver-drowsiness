"""One test per bug found in the November 2026 audit."""
import math
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from fatigue import live as live_mod
from fatigue.alerts import CRITICAL, SEVERE, AlertPolicy
from fatigue.cabin import get_profile
from fatigue.config import load_config
from fatigue.live import LiveSession
from fatigue.pretrip import INCONCLUSIVE, HistoryStore, PretripSession
from fatigue.report import render_driver_html
from fatigue.sinks import RecordingSink, SinkRouter
from fatigue.sources import FeatureSource

A = load_config().alerts


def test_critical_still_escalates_after_an_earlier_acknowledge():
    p = AlertPolicy(A, critical_enabled=True)
    for i in range(3):
        p.update(i * 1.5, 3)
    p.acknowledge(5)
    for i in range(30):
        p.update(10 + i * 1.5, 3)
    assert p.level == CRITICAL


def test_ignored_severe_escalates_when_the_driver_drops_out_of_view():
    p = AlertPolicy(A, critical_enabled=True)
    for i in range(4):
        p.update(i * 1.5, 3)
    assert p.level == SEVERE
    for i in range(20):
        p.update(10 + i * 1.5, 0, "blind")
    assert p.level == CRITICAL


def test_camera_that_never_sees_the_driver_says_so_privately(model):
    rec = RecordingSink()
    LiveSession(model, get_profile("ambulance_patient"), SinkRouter({}, rec), "d").run(
        FeatureSource([{"t": i / 30, "face_found": 0} for i in range(900)]))
    assert [a.channel for a in rec.actions] == ["private"]


def test_alarm_repeats_on_schedule_and_easing_off_is_silent(model, monkeypatch):
    raws = iter([3] * 10 + [2] * 5)
    monkeypatch.setattr(live_mod, "raw_level", lambda *_: next(raws))
    s = LiveSession(model, get_profile("solo_goods_truck"), SinkRouter({}, RecordingSink()), "d")
    w = dict.fromkeys(model.full_cols + ["face_found_frac", "eye_valid_frac", "ref_ready"], 1.0)
    fired = [i * 1.5 for i in range(15) if s._on_window(w, i * 1.5).actions]
    assert fired == [1.5, 3.0, 12.0]            # MODERATE, SEVERE, first repeat >= 8 s later; nothing when it eases


def test_pretrip_with_no_frames_is_inconclusive(tmp_path):
    assert PretripSession(load_config(), "d", HistoryStore(str(tmp_path))).result().verdict == INCONCLUSIVE


def test_one_row_log_renders(cfg):
    df = pd.DataFrame([dict(t=3., ts="2026-01-01T00:00:00", driver_id="d", vehicle_id="v", route="r", score=.1,
                            early_score=.1, late_score=.1, level=0, mode="full", responded=np.nan, reason="")])
    assert "Shift report" in render_driver_html(df, {}, cfg)        # also: logs from before head_events existed


@pytest.fixture()
def client(model, tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from fatigue_api import create_app
    from fatigue_api.runtime import Runtime
    rt = Runtime(var_dir=tmp_path, train_on_start=False)
    rt.set_model(model)
    with TestClient(create_app(rt)) as c:
        c.rt = rt
        yield c


def test_driver_id_with_a_dot_does_not_break_reports_or_depot(client):
    sid = client.post("/api/sessions/demo", json={"scenario": "sudden_onset", "driver_id": "J.Doe"}).json()["id"]
    for url in (f"/api/sessions/{sid}/report", "/api/sessions", "/api/depot?source=sessions"):
        assert client.get(url).status_code == 200, url


def test_session_ids_never_collide_or_escape(client):
    now = datetime(2026, 1, 1)
    assert client.rt.new_session_id(now, "d") != client.rt.new_session_id(now, "d")
    for bad in ("..", "a/b", "x..y", ""):
        with pytest.raises(KeyError):
            client.rt.session_log(bad)


def test_nan_in_history_is_served_as_null(client):
    client.rt.store.append("N1", {"ts": "2026-01-01T00:00:00", "slot": 0, "reopen_s": math.nan})
    assert client.get("/api/pretrip/history/N1").json()["sessions"][0]["reopen_s"] is None


def test_malformed_control_messages_do_not_stop_monitoring(client):
    with client.websocket_connect("/ws/live") as ws:
        ws.send_json({"source": "simulated", "scenario": "steady_alert", "speed": 120, "driver_id": "Z"})
        ws.receive_json()
        for bad in ('{"type":"speed","speed":"abc"}', "[1,2]", "not json"):
            ws.send_text(bad)
        assert all(ws.receive_json()["type"] != "ended" for _ in range(50))
        ws.send_json({"type": "stop"})


def test_head_movement_scenario_streams_head_state(client):
    with client.websocket_connect("/ws/live") as ws:
        ws.send_json({"source": "simulated", "scenario": "head_movement", "speed": 120, "driver_id": "H1",
                      "profile": "solo_goods_truck"})
        sid, events, states = ws.receive_json()["session_id"], [], set()
        while True:
            m = ws.receive_json()
            if m["type"] == "tick":
                states.add(m["head"]["state"])
            elif m["type"] == "update":
                events += m["head_events"]
            elif m["type"] in ("ended", "error"):
                assert m["type"] == "ended"
                break
    assert {"nod", "look_away", "head_down"} <= set(events) and {"forward", "down", "right"} <= states
    # 5 nods are scripted; a random simulated face dropout may hide one or two
    heads = client.get(f"/api/sessions/{sid}/report").json()["metrics"]["head_events"]
    assert heads["nod"] >= 3 and heads["head_down"] >= 1 and heads["look_away"] >= 1
