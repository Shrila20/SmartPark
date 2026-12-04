"""Automatic fee + UPI QR payment tests:  python -m pytest tests -q"""
import os
import sys
import tempfile
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from parking import auth
from parking.api import create_app
from parking.config import Config
from parking.monitor import Monitor
from parking.payments import PaymentError, Payments
from parking.store import Store

ADMIN = {"email": auth.DEFAULT_ADMIN_EMAIL, "password": auth.DEFAULT_ADMIN_PASSWORD}
FEES = {"rate_per_hour": 20, "unit_minutes": 15, "grace_minutes": 1}   # 5 per started 15 min


@pytest.fixture()
def pay():
    d = tempfile.mkdtemp()
    cfg = Config(d)
    cfg.update("fees", FEES)
    store = Store(os.path.join(d, "p.db"))
    return cfg, store, Payments(store, cfg)


def park(store, at, slot="a1"):
    store.open_event(slot, "A1", at)
    return store.open_events()[slot]["id"]


def test_fee_runs_from_parking_until_leaving(pay):
    cfg, store, p = pay
    eid = park(store, 1000)
    assert p.bill_by_id(eid, now=1030)["payment_state"] == "free"          # inside 1 free minute
    assert p.bill_by_id(eid, now=1000 + 50 * 60)["due"] == 20               # 50 min -> 4 x 15 min
    store.close_event("a1", 1000 + 70 * 60, cfg.get("fees"))                 # car leaves after 70 min
    b = p.bill_by_id(eid)
    assert (b["active"], b["fee"], b["due"], b["payment_state"]) == (False, 25, 25, "unpaid")


def test_demo_qr_payment_and_receipt(pay):
    cfg, store, p = pay
    cfg.update("payment", {"upi_id": "shop@okaxis", "mode": "demo"})
    eid = park(store, 1000)
    q = p.start(eid, now=1000 + 50 * 60)
    link = parse_qs(urlparse(q["upi_link"]).query)
    assert (link["pa"][0], link["am"][0], link["cu"][0]) == ("shop@okaxis", "20.00", "INR")
    done = p.claim(q["id"], now=1000 + 51 * 60)
    assert done["status"] == "paid" and done["receipt_no"]
    assert p.bill_by_id(eid, now=1000 + 60 * 60)["due"] == 0                # still inside 15 min to leave
    store.close_event("a1", 1000 + 60 * 60, cfg.get("fees"))
    assert p.bill_by_id(eid)["payment_state"] == "paid"
    assert p.receipt(done["receipt_no"])["payment"]["amount"] == 20


def test_staying_longer_after_paying_costs_extra(pay):
    cfg, store, p = pay
    eid = park(store, 1000)
    q = p.start(eid, now=1000 + 50 * 60)
    p.claim(q["id"], now=1000 + 50 * 60)
    later = p.bill_by_id(eid, now=1000 + 50 * 60 + 20 * 60)                  # 20 min > 15 min grace
    assert later["payment_state"] == "unpaid" and later["due"] > 0


def test_manual_mode_needs_utr_and_admin(pay):
    cfg, store, p = pay
    cfg.update("payment", {"mode": "manual"})
    eid = park(store, 1000)
    q = p.start(eid, now=1000 + 50 * 60)
    with pytest.raises(PaymentError):
        p.claim(q["id"], utr="", now=1000 + 50 * 60)
    assert p.claim(q["id"], utr="412345678901", now=1000 + 50 * 60)["status"] == "pending"
    assert p.bill_by_id(eid, now=1000 + 51 * 60)["payment_state"] == "pending"
    assert p.confirm(q["id"], now=1000 + 52 * 60)["status"] == "paid"


def test_qr_expires_and_cash(pay):
    cfg, store, p = pay
    eid = park(store, 1000)
    q = p.start(eid, now=1000 + 50 * 60)
    with pytest.raises(PaymentError):
        p.claim(q["id"], now=1000 + 50 * 60 + 11 * 60)
    store.close_event("a1", 1000 + 70 * 60, cfg.get("fees"))
    p.cash(eid, now=1000 + 71 * 60)
    assert p.bill_by_id(eid)["payment_state"] == "paid"


def test_api_driver_can_pay_without_account():
    d = tempfile.mkdtemp()
    cfg = Config(d)
    cfg.update("fees", FEES)
    store = Store(os.path.join(d, "p.db"))
    auth.ensure_admin(store)
    app = create_app(Monitor(cfg, store, demo=True), store, cfg)
    eid = park(store, 1000)
    c = app.test_client()                                                    # not signed in
    assert c.get("/api/public/lot").status_code == 200
    s = c.get("/api/public/session/%d" % eid).get_json()
    assert s["due"] > 0
    q = c.post("/api/pay/start", json={"event_id": eid}).get_json()
    assert q["upi_link"].startswith("upi://pay?")
    done = c.post("/api/pay/%d/claim" % q["id"], json={}).get_json()
    assert done["status"] == "paid"
    assert c.get("/api/receipt/" + done["receipt_no"]).status_code == 200
    # admin-only parts stay protected
    assert c.get("/api/payments").status_code == 401
    assert c.put("/api/settings/payment", json={"upi_id": "x@y"}).status_code == 401
    a = app.test_client()
    a.post("/api/auth/login", json=ADMIN)
    assert a.get("/api/payments").get_json()["collected_today"] == q["amount"]
    assert a.put("/api/settings/payment", json={"upi_id": "not valid"}).status_code == 400
    assert a.put("/api/settings/payment", json={"upi_id": "shop@okaxis"}).status_code == 200
    hist = a.get("/api/history").get_json()["items"][0]
    assert hist["payment_state"] == "paid" and hist["ticket"].startswith("T")
