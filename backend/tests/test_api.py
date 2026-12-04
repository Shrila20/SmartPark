import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from parking import auth
from parking.api import create_app
from parking.config import Config
from parking.detector import SlotTracker
from parking.monitor import Monitor
from parking.store import Store

ADMIN = {"email": auth.DEFAULT_ADMIN_EMAIL, "password": auth.DEFAULT_ADMIN_PASSWORD}
USER = {"name": "Asha Rao", "email": "asha@example.com", "password": "Parking123"}


@pytest.fixture()
def env():
    d = tempfile.mkdtemp()
    cfg = Config(d)
    store = Store(os.path.join(d, "p.db"))
    auth.ensure_admin(store)
    mon = Monitor(cfg, store, demo=True)          # not started: no camera thread needed
    app = create_app(mon, store, cfg)
    return app, mon, store


def client_for(app, creds=None, register=None):
    c = app.test_client()
    if creds:
        assert c.post("/api/auth/login", json=creds).status_code == 200
    if register:
        assert c.post("/api/auth/register", json=register).status_code == 201
    return c


def test_everything_requires_sign_in(env):
    app, *_ = env
    c = app.test_client()
    for path in ("/api/status", "/api/slots", "/api/history", "/api/notifications", "/api/rates"):
        assert c.get(path).status_code == 401, path
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/auth/me").status_code == 401


def test_register_login_logout_and_password_rules(env):
    app, *_ = env
    c = app.test_client()
    assert c.post("/api/auth/register", json={**USER, "password": "short"}).status_code == 400
    assert c.post("/api/auth/register", json={**USER, "password": "onlyletters"}).status_code == 400
    assert c.post("/api/auth/register", json={**USER, "email": "nope"}).status_code == 400
    r = c.post("/api/auth/register", json=USER)
    assert r.status_code == 201 and r.get_json()["user"]["role"] == "user"
    assert c.get("/api/auth/me").status_code == 200
    c.post("/api/auth/logout")
    assert c.get("/api/auth/me").status_code == 401
    assert app.test_client().post("/api/auth/register", json=USER).status_code == 400   # duplicate
    assert app.test_client().post("/api/auth/login", json={**USER, "password": "Wrong1234"}).status_code == 401
    assert app.test_client().post("/api/auth/login", json=USER).status_code == 200


def test_login_is_throttled_after_repeated_failures(env):
    app, *_ = env
    c = app.test_client()
    codes = [c.post("/api/auth/login", json={"email": "x@y.com", "password": "bad"}).status_code for _ in range(10)]
    assert codes[:8] == [401] * 8 and codes[8] == 429


def test_users_cannot_use_admin_features(env):
    app, *_ = env
    u = client_for(app, register=USER)
    assert u.get("/api/status").status_code == 200
    assert u.get("/api/history").status_code == 200
    assert u.get("/api/stats").get_json()["revenue"] is None            # revenue hidden from users
    for method, path in (("get", "/api/analytics"), ("get", "/api/users"), ("get", "/api/settings"),
                         ("get", "/api/history.csv"), ("get", "/api/snapshot.jpg"),
                         ("put", "/api/slots"), ("put", "/api/entrance"),
                         ("post", "/api/reference/capture"), ("put", "/api/settings/fees")):
        assert getattr(u, method)(path, json={}).status_code == 403, path
    a = client_for(app, ADMIN)
    assert a.get("/api/analytics").status_code == 200
    assert a.get("/api/users").status_code == 200
    assert a.get("/api/stats").get_json()["revenue"] is not None


def test_admin_user_management_keeps_one_admin(env):
    app, _, store = env
    a = client_for(app, ADMIN)
    client_for(app, register=USER)
    users = a.get("/api/users").get_json()
    me = next(u for u in users if u["role"] == "admin")
    other = next(u for u in users if u["role"] == "user")
    assert a.patch("/api/users/%d" % me["id"], json={"role": "user"}).status_code == 400   # last admin
    assert a.delete("/api/users/%d" % me["id"]).status_code == 400                           # self
    assert a.patch("/api/users/%d" % other["id"], json={"role": "admin"}).status_code == 200
    assert a.post("/api/users/%d/password" % other["id"], json={"password": "NewPass123"}).status_code == 200
    assert a.patch("/api/users/%d" % me["id"], json={"role": "user"}).status_code == 200    # now allowed


def test_change_password_clears_default_password_flag(env):
    app, *_ = env
    a = client_for(app, ADMIN)
    assert a.get("/api/auth/me").get_json()["user"]["must_change"] is True
    assert a.post("/api/auth/password", json={"current": "wrong", "new": "Better123"}).status_code == 400
    r = a.post("/api/auth/password", json={"current": ADMIN["password"], "new": "Better123"})
    assert r.status_code == 200 and r.get_json()["user"]["must_change"] is False
    assert app.test_client().post("/api/auth/login", json={**ADMIN, "password": "Better123"}).status_code == 200


def test_nearest_free_space_uses_the_entrance(env):
    app, mon, _ = env
    for s in mon.slots:                                   # everything occupied except A1 and B4
        t = SlotTracker()
        t.state = "vacant" if s["name"] in ("A1", "B4") else "occupied"
        t.since = 1.0
        mon._trackers[s["id"]] = t
    a = client_for(app, ADMIN)
    st = a.get("/api/status").get_json()
    assert st["summary"]["available"] == 2 and st["nearest"]["name"] == "A1"   # no entrance: by name
    assert a.put("/api/entrance", json={"point": [0.9, 0.95]}).status_code == 200  # bottom right
    st = a.get("/api/status").get_json()
    assert st["entrance_set"] and st["nearest"]["name"] == "B4"
    assert [r["name"] for r in st["free_ranked"]] == ["B4", "A1"]
    assert a.put("/api/entrance", json={"point": [2, 0.5]}).status_code == 400


def test_notifications_unread_and_read(env):
    app, mon, store = env
    mon._notify("occupied", "info", "Parking space A3 is now occupied.", "demo-a3")
    mon._notify("full", "warning", "Parking is full!")
    u = client_for(app, register=USER)
    n = u.get("/api/notifications").get_json()
    assert n["unread"] == 2 and n["items"][0]["message"] == "Parking is full!"
    u.post("/api/notifications/read")
    assert u.get("/api/notifications").get_json()["unread"] == 0
    mon._notify("available", "success", "Parking space A3 is now available.")
    assert u.get("/api/notifications").get_json()["unread"] == 1


def test_fee_endpoint_matches_rules_and_history_filters(env):
    app, mon, store = env
    a = client_for(app, ADMIN)
    f = a.get("/api/fee?minutes=50").get_json()
    assert f["amount"] == 20.0 and f["units"] == 4
    assert a.get("/api/fee?minutes=abc").status_code == 400
    store.open_event("demo-a1", "A1", 1_000_000)
    store.close_event("demo-a1", 1_000_000 + 3000, mon.cfg.get("fees"))
    store.open_event("demo-b2", "B2", 1_000_100)
    assert a.get("/api/history?q=a1").get_json()["total"] == 1
    assert a.get("/api/history?status=active").get_json()["total"] == 1
    assert a.get("/api/history?from=1970-01-01&to=1970-01-31").get_json()["total"] == 2
    assert a.get("/api/history?from=bad").status_code == 400
    csv_text = a.get("/api/history.csv").get_data(as_text=True)
    assert "A1" in csv_text and "slot,entry_time" in csv_text


def test_analytics_shape(env):
    app, mon, store = env
    a = client_for(app, ADMIN)
    d = a.get("/api/analytics?range=7d").get_json()
    assert len(d["daily"]) == 7 and len(d["by_hour"]) == 24 and len(d["by_weekday"]) == 7
    assert d["now"]["total"] == 8


def test_occupancy_chart_has_points_after_a_few_minutes_of_history(env):
    import time
    app, mon, store = env
    now = time.time()
    for i in range(6):                                   # six readings, 30 s apart
        store.log_occupancy(now - 300 + i * 30, i % 4, 8)
    a = client_for(app, ADMIN)
    pts = a.get("/api/occupancy?hours=24").get_json()
    assert len(pts) >= 3 and all(0 <= p["avg_pct"] <= 100 for p in pts)
