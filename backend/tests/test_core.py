import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np
import pytest

from parking.camera import DemoSource
from parking.config import DEFAULTS, Config
from parking.detector import Detector, SlotTracker
from parking.fees import compute_fee
from parking.store import Store

FEES = DEFAULTS["fees"]


def test_fee_rules():
    assert compute_fee(30, FEES) == 0.0                  # inside grace period
    assert compute_fee(2 * 60, FEES) == 5.0              # 1 started 15-minute unit at 20/h
    assert compute_fee(50 * 60, FEES) == 20.0            # 4 started units
    assert compute_fee(60 * 60, {**FEES, "min_fee": 50}) == 50.0


def test_config_validation_and_persistence():
    d = tempfile.mkdtemp()
    cfg = Config(d)
    cfg.update("fees", {"rate_per_hour": "30"})
    assert Config(d).get("fees")["rate_per_hour"] == 30
    with pytest.raises(ValueError):
        cfg.update("detection", {"on_threshold": 0.1, "off_threshold": 0.5})
    with pytest.raises(ValueError):
        cfg.update("camera", {"type": "bluetooth"})


def test_tracker_ignores_short_blips_and_uses_real_start_time():
    t = SlotTracker()
    assert t.update(0.0, 0, .28, .16, 2) == "init" and t.state == "vacant"
    t.update(0.6, 10, .28, .16, 2)           # passing shadow ...
    t.update(0.0, 11, .28, .16, 2)           # ... gone after 1 s
    assert t.state == "vacant"
    t.update(0.7, 20, .28, .16, 2)
    assert t.update(0.7, 22.5, .28, .16, 2) == ("vacant", "occupied")
    assert t.since == 20                      # entry time = first moment it was seen
    t.update(0.2, 30, .28, .16, 2)            # between thresholds: stays occupied
    assert t.state == "occupied"


def test_store_sessions():
    s = Store(os.path.join(tempfile.mkdtemp(), "t.db"))
    s.open_event("a", "A1", 1000)
    s.open_event("a", "A1", 1005)             # duplicate ignored
    assert len(s.open_events()) == 1
    fee = s.close_event("a", 1000 + 50 * 60, FEES)
    assert fee == 20.0
    rows, total = s.list_events(status="completed")
    assert total == 1 and rows[0]["duration_s"] == 3000
    assert s.stats()["revenue"] == 20.0


def test_detector_matches_ground_truth_on_demo_lot():
    demo = DemoSource(seed=7)
    det = Detector(DEFAULTS["detection"])
    det.set_slots(demo.layout())
    det.set_reference(demo.empty_frame())
    rng = np.random.default_rng(1)
    names = [b[0] for b in demo.bays]
    wrong = 0
    for trial in range(25):
        truth = {n: bool(rng.random() < 0.5) for n in names}
        for st in demo.state.values():       # new colour/position each trial
            st["color"] = demo.rng.choice(demo.COLORS)
            st["jitter"] = (demo.rng.randint(-8, 8), demo.rng.randint(-6, 6))
        demo.frame_no = trial
        frame = demo.render(truth, drift=int(rng.integers(-10, 11)))
        res = {r.id: r.score for r in det.analyze(frame)}
        for n in names:
            predicted = res["demo-" + n.lower()] >= 0.22   # midpoint of on/off thresholds
            wrong += predicted != truth[n]
    assert wrong == 0, "%d wrong space decisions out of %d" % (wrong, 25 * len(names))


def test_full_pipeline_counts_follow_the_camera_and_sessions_are_logged():
    """Run the whole monitor on the simulated lot and compare its counts with the truth."""
    import time
    from parking.monitor import Monitor

    d = tempfile.mkdtemp()
    cfg = Config(d)
    cfg.update("detection", {"confirm_seconds": 1.0})
    store = Store(os.path.join(d, "p.db"))
    mon = Monitor(cfg, store, demo=True)
    mon.start()
    try:
        time.sleep(3)
        matches = 0
        for _ in range(8):
            truth = mon._demo_source.ground_truth()
            got = {s["name"]: s["state"] == "occupied" for s in mon.status()["slots"]}
            matches += got == truth
            time.sleep(0.7)
        assert matches >= 6, "status matched the simulated lot only %d/8 times" % matches
        st = mon.status()["summary"]
        assert st["total"] == 8 and st["occupied"] + st["available"] == 8
        assert len(store.open_events()) == st["occupied"]   # every parked car has an open session
    finally:
        mon.stop()
