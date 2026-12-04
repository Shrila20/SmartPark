"""UPI QR payments for parking sessions.

The fee is automatic: a session (row in `events`) opens when the camera confirms a car and
closes when the space is free again; the fee is calculated from that time (fees.py).
This module lets the driver pay it:

  1. start_payment(event)  -> amount due now + a standard UPI link (upi://pay?pa=..&am=..)
                              that the website shows as a QR code
  2. claim(payment, utr)   -> driver taps "I have paid"
       mode "demo":   accepted at once (for presentations, nothing is checked)
       mode "manual": waits until an admin sees the money in the UPI app and confirms it
  3. confirm / reject      -> admin decision; a paid payment gets a receipt number

After paying the driver has `exit_grace_minutes` to leave; staying longer is charged extra.
A UPI QR alone cannot report back that money arrived. Automatic confirmation would need a
payment gateway (Razorpay, PhonePe PG, ...) with a merchant account and internet.
"""
import re
import time
from datetime import datetime
from urllib.parse import quote

from .fees import compute_fee

QR_TTL = 10 * 60          # seconds a QR (its amount) stays valid
UPI_RE = re.compile(r"^[A-Za-z0-9._-]{2,64}@[A-Za-z0-9]{2,32}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL,
    amount REAL NOT NULL,
    covers_until REAL NOT NULL,
    created REAL NOT NULL,
    status TEXT NOT NULL,          -- created | pending | paid | rejected
    method TEXT NOT NULL,          -- upi | demo | cash
    utr TEXT,
    paid_at REAL,
    receipt_no TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_payments_event ON payments(event_id);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);
"""


class PaymentError(ValueError):
    pass


def ticket_no(event_id):
    return "T%05d" % event_id


def upi_link(upi_id, payee, amount, note, ref):
    params = [("pa", upi_id), ("pn", payee), ("am", "%.2f" % amount), ("cu", "INR"), ("tn", note), ("tr", ref)]
    return "upi://pay?" + "&".join("%s=%s" % (k, quote(str(v), safe="@.")) for k, v in params)


def check_upi_id(value):
    value = str(value or "").strip()
    if value and not UPI_RE.match(value):
        raise ValueError("UPI ID must look like name@bank, for example smartpark@okaxis")
    return value


class Payments:
    def __init__(self, store, cfg):
        self.store, self.cfg = store, cfg
        with store._lock:
            store._db.executescript(SCHEMA)
            store._db.commit()

    # ------------------------------------------------------------ session money
    def _event(self, event_id):
        rows = self.store._all("SELECT * FROM events WHERE id=?", (event_id,))
        if not rows:
            raise PaymentError("Parking session not found.")
        return rows[0]

    def bill(self, ev, now=None, pays=None):
        """Fee, paid, due and payment state of one session, worked out right now."""
        now = time.time() if now is None else now
        fees, pay_cfg = self.cfg.get("fees"), self.cfg.get("payment")
        active = ev["exit_ts"] is None
        stop = now if active else ev["exit_ts"]
        duration = max(0.0, stop - ev["entry_ts"])
        fee = compute_fee(duration, fees) if active else (ev["fee"] or 0.0)
        if pays is None:
            pays = self.store._all("SELECT * FROM payments WHERE event_id=? ORDER BY id", (ev["id"],))
        paid = [p for p in pays if p["status"] == "paid"]
        paid_amount = round(sum(p["amount"] for p in paid), 2)
        covers = max((p["covers_until"] for p in paid), default=None)
        grace = float(pay_cfg["exit_grace_minutes"]) * 60
        exit_by = None
        if covers is not None and stop - covers <= grace:
            due = 0.0
            exit_by = covers + grace if active else None
        else:
            due = round(max(0.0, fee - paid_amount), 2)
        pending = next((p for p in reversed(pays) if p["status"] == "pending"), None)
        if pending:
            state = "pending"
        elif fee <= 0 and paid_amount == 0:
            state = "free"
        elif due <= 0:
            state = "paid"
        else:
            state = "unpaid"
        receipts = [p["receipt_no"] for p in paid if p["receipt_no"]]
        return {"event_id": ev["id"], "ticket": ticket_no(ev["id"]), "slot_id": ev["slot_id"],
                "slot_name": ev["slot_name"], "entry_ts": ev["entry_ts"], "exit_ts": ev["exit_ts"],
                "active": active, "duration_s": duration,
                "fee": round(max(fee, paid_amount) if due == 0 and paid_amount else fee, 2),
                "paid": paid_amount, "due": due, "payment_state": state,
                "pending_payment_id": pending["id"] if pending else None,
                "exit_by": exit_by, "receipt_no": receipts[-1] if receipts else None}

    def bill_by_id(self, event_id, now=None):
        return self.bill(self._event(event_id), now)

    def bills_for(self, events, now=None):
        """Bills for many sessions with one payments query (history pages)."""
        ids = [e["id"] for e in events]
        by_event = {}
        if ids:
            marks = ",".join("?" * len(ids))
            for p in self.store._all("SELECT * FROM payments WHERE event_id IN (%s) ORDER BY id" % marks, ids):
                by_event.setdefault(p["event_id"], []).append(p)
        return {e["id"]: self.bill(e, now, by_event.get(e["id"], [])) for e in events}

    def open_bills(self, now=None):
        return {e["slot_id"]: b for e, b in
                ((e, self.bill(e, now)) for e in self.store.open_events().values())}

    # ---------------------------------------------------------------- payments
    def info(self, payment_id):
        rows = self.store._all("SELECT * FROM payments WHERE id=?", (payment_id,))
        if not rows:
            raise PaymentError("Payment not found.")
        p, ev = rows[0], self._event(rows[0]["event_id"])
        pay_cfg, cur = self.cfg.get("payment"), self.cfg.get("fees")["currency"]
        ref = "SP%06d" % p["id"]
        upi_id = pay_cfg["upi_id"] or "smartpark.demo@upi"
        return {"id": p["id"], "event_id": p["event_id"], "ticket": ticket_no(ev["id"]),
                "slot_name": ev["slot_name"], "amount": p["amount"], "currency": cur,
                "status": p["status"], "method": p["method"], "utr": p["utr"],
                "created": p["created"], "paid_at": p["paid_at"], "receipt_no": p["receipt_no"],
                "expires": p["created"] + QR_TTL if p["status"] == "created" else None,
                "reference": ref, "upi_id": upi_id, "upi_configured": bool(pay_cfg["upi_id"]),
                "payee_name": pay_cfg["payee_name"], "mode": pay_cfg["mode"],
                "upi_link": upi_link(upi_id, pay_cfg["payee_name"], p["amount"],
                                     "Parking %s %s" % (ev["slot_name"], ticket_no(ev["id"])), ref)}

    def start(self, event_id, now=None):
        now = time.time() if now is None else now
        with self.store._lock:
            ev = self._event(event_id)
            bill = self.bill(ev, now)
            if bill["payment_state"] == "pending":
                return self.info(bill["pending_payment_id"])
            if bill["due"] <= 0:
                raise PaymentError("Nothing to pay for this space right now.")
            reuse = self.store._all("SELECT id FROM payments WHERE event_id=? AND status='created' AND amount=? "
                                    "AND created>? ORDER BY id DESC LIMIT 1",
                                    (event_id, bill["due"], now - QR_TTL))
            if reuse:
                return self.info(reuse[0]["id"])
            method = "demo" if self.cfg.get("payment")["mode"] == "demo" else "upi"
            cur = self.store._run("INSERT INTO payments(event_id, amount, covers_until, created, status, method) "
                                  "VALUES (?,?,?,?, 'created', ?)",
                                  (event_id, bill["due"], ev["exit_ts"] or now, now, method))
            return self.info(cur.lastrowid)

    def claim(self, payment_id, utr="", now=None):
        now = time.time() if now is None else now
        utr = re.sub(r"[^A-Za-z0-9]", "", str(utr or ""))[:30]
        with self.store._lock:
            p = self.info(payment_id)
            if p["status"] in ("pending", "paid"):
                return p
            if p["status"] != "created" or now - p["created"] > QR_TTL:
                raise PaymentError("This QR code has expired. Go back to get the current amount.")
            if p["mode"] == "demo":
                self._mark_paid(payment_id, utr or None, now)
            else:
                if len(utr) < 6:
                    raise PaymentError("Enter the UPI transaction ID (UTR / reference number) from your UPI app.")
                self.store._run("UPDATE payments SET status='pending', utr=? WHERE id=?", (utr, payment_id))
            return self.info(payment_id)

    def confirm(self, payment_id, now=None):
        now = time.time() if now is None else now
        with self.store._lock:
            p = self.info(payment_id)
            if p["status"] == "paid":
                return p
            if p["status"] == "rejected":
                raise PaymentError("This payment was rejected.")
            self._mark_paid(payment_id, p["utr"], now)
            return self.info(payment_id)

    def reject(self, payment_id):
        with self.store._lock:
            self.info(payment_id)
            self.store._run("UPDATE payments SET status='rejected' WHERE id=? AND status IN ('created','pending')",
                            (payment_id,))
            return self.info(payment_id)

    def cash(self, event_id, now=None):
        """Admin collected the amount due in cash."""
        now = time.time() if now is None else now
        with self.store._lock:
            ev = self._event(event_id)
            bill = self.bill(ev, now)
            if bill["due"] <= 0:
                raise PaymentError("Nothing is due for this session.")
            self.store._run("UPDATE payments SET status='rejected' WHERE event_id=? AND status IN ('created','pending')",
                            (event_id,))
            cur = self.store._run("INSERT INTO payments(event_id, amount, covers_until, created, status, method) "
                                  "VALUES (?,?,?,?, 'created', 'cash')", (event_id, bill["due"], ev["exit_ts"] or now, now))
            self._mark_paid(cur.lastrowid, None, now)
            return self.info(cur.lastrowid)

    def _mark_paid(self, payment_id, utr, now):
        n = self.store._all("SELECT COUNT(*) AS n FROM payments WHERE status='paid'")[0]["n"] + 1
        receipt = "R%s-%04d" % (datetime.fromtimestamp(now).strftime("%y%m%d"), n)
        self.store._run("UPDATE payments SET status='paid', utr=?, paid_at=?, receipt_no=? WHERE id=?",
                        (utr, now, receipt, payment_id))

    # ------------------------------------------------------------------ lists
    def receipt(self, receipt_no):
        rows = self.store._all("SELECT id, event_id FROM payments WHERE receipt_no=? AND status='paid'",
                               (str(receipt_no)[:30],))
        if not rows:
            raise PaymentError("Receipt not found.")
        return {"payment": self.info(rows[0]["id"]), "session": self.bill_by_id(rows[0]["event_id"])}

    def admin_overview(self, now=None):
        now = time.time() if now is None else now
        start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        today = self.store._all("SELECT COALESCE(SUM(amount),0) AS s, COUNT(*) AS n FROM payments "
                                "WHERE status='paid' AND paid_at>=?", (start,))[0]
        pending = [self.info(r["id"]) for r in
                   self.store._all("SELECT id FROM payments WHERE status='pending' ORDER BY id")]
        recent = [self.info(r["id"]) for r in
                  self.store._all("SELECT id FROM payments WHERE status IN ('paid','rejected','pending') "
                                  "ORDER BY id DESC LIMIT 30")]
        left = self.store._all("SELECT * FROM events WHERE exit_ts IS NOT NULL AND exit_ts>=? ORDER BY exit_ts DESC",
                               (start,))
        unpaid = [b for b in self.bills_for(left, now).values() if b["due"] > 0]
        parked = [b for b in self.open_bills(now).values()]
        return {"currency": self.cfg.get("fees")["currency"], "collected_today": round(today["s"], 2),
                "payments_today": today["n"], "pending": pending, "recent": recent,
                "unpaid_left": unpaid, "unpaid_total": round(sum(b["due"] for b in unpaid), 2),
                "parked": sorted(parked, key=lambda b: b["slot_name"]), "mode": self.cfg.get("payment")["mode"]}
