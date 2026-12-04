"""Flask app: auth + JSON API for the React dashboard, MJPEG stream, CSV export, static front-end."""
import csv
import io
import re
import time
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, Response, g, jsonify, request, send_from_directory, session

from . import auth
from .config import WEB_DIR, validate
from .fees import compute_fee, fee_breakdown
from .payments import PaymentError, Payments, check_upi_id

ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def range_start(name):
    now = datetime.now()
    if name == "today":
        return now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    days = {"7d": 7, "30d": 30}.get(name)
    return (now - timedelta(days=days)).timestamp() if days else None


def day_bounds(from_s, to_s):
    """Parse YYYY-MM-DD strings into [start, end) timestamps in local time (either may be None)."""
    start = end = None
    if from_s:
        start = datetime.strptime(from_s, "%Y-%m-%d").timestamp()
    if to_s:
        end = (datetime.strptime(to_s, "%Y-%m-%d") + timedelta(days=1)).timestamp()
    return start, end


def clean_slots(raw):
    if not isinstance(raw, list) or len(raw) > 64:
        raise ValueError("slots must be a list with at most 64 items")
    out, seen_ids, seen_names = [], set(), set()
    for i, s in enumerate(raw):
        s = s if isinstance(s, dict) else {}
        sid, name = str(s.get("id", "")), str(s.get("name", "")).strip()
        pts = s.get("points")
        if not ID_RE.match(sid) or sid in seen_ids:
            raise ValueError("slot %d has a missing or duplicate id" % (i + 1))
        if not 1 <= len(name) <= 20:
            raise ValueError("slot %d needs a name of 1 to 20 characters" % (i + 1))
        if name.lower() in seen_names:
            raise ValueError("two spaces are named '%s'" % name)
        if not isinstance(pts, list) or len(pts) != 4:
            raise ValueError("slot '%s' needs exactly 4 corners" % name)
        try:
            pts = [[min(1.0, max(0.0, float(x))), min(1.0, max(0.0, float(y)))] for x, y in pts]
        except (TypeError, ValueError):
            raise ValueError("slot '%s' has invalid corner values" % name)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if (max(xs) - min(xs)) < 0.01 or (max(ys) - min(ys)) < 0.01:
            raise ValueError("slot '%s' is too small" % name)
        seen_ids.add(sid)
        seen_names.add(name.lower())
        out.append({"id": sid, "name": name, "points": [[round(x, 4), round(y, 4)] for x, y in pts]})
    return out


def create_app(monitor, store, cfg):
    app = Flask(__name__, static_folder=None)
    app.config.update(SECRET_KEY=auth.load_secret_key(cfg.data_dir), SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
                      MAX_CONTENT_LENGTH=1024 * 1024)
    throttle = auth.Throttle()
    payments = Payments(store, cfg)
    app.extensions["payments"] = payments

    @app.errorhandler(PaymentError)
    def payment_error(e):
        return jsonify({"error": str(e)}), 400

    def err(message, code=400):
        return jsonify({"error": message}), code

    def body():
        data = request.get_json(force=True, silent=True)
        return data if isinstance(data, dict) else {}

    # ---- access control
    def current_user():
        if "user" not in g:
            uid = session.get("uid")
            g.user = store.get_user(uid) if uid is not None else None
            if uid is not None and g.user is None:
                session.clear()
        return g.user

    def login_required(fn):
        @wraps(fn)
        def wrapper(*a, **k):
            if not current_user():
                return err("Please sign in.", 401)
            return fn(*a, **k)
        return wrapper

    def admin_required(fn):
        @wraps(fn)
        def wrapper(*a, **k):
            user = current_user()
            if not user:
                return err("Please sign in.", 401)
            if user["role"] != "admin":
                return err("Administrator access is required.", 403)
            return fn(*a, **k)
        return wrapper

    def start_session(user):
        session.clear()
        session["uid"] = user["id"]
        session.permanent = True

    # ---- accounts
    @app.post("/api/auth/register")
    def register():
        data = body()
        try:
            name = auth.clean_name(data.get("name"))
            email = auth.clean_email(data.get("email"))
            auth.check_password_rules(data.get("password"))
            uid = store.create_user(name, email, auth.hash_password(data["password"]), "user")
        except ValueError as e:
            return err(str(e))
        user = store.get_user(uid)
        start_session(user)
        return jsonify({"user": auth.public_user(user)}), 201

    @app.post("/api/auth/login")
    def login():
        data = body()
        email = str(data.get("email", "")).strip().lower()
        key = "%s|%s" % (request.remote_addr, email)
        if throttle.blocked(key):
            return err("Too many failed attempts. Try again in a few minutes.", 429)
        user = store.get_user_by_email(email)
        if not user or not auth.verify_password(user["pw_hash"], str(data.get("password", ""))):
            throttle.fail(key)
            return err("Incorrect email or password.", 401)
        throttle.reset(key)
        start_session(user)
        return jsonify({"user": auth.public_user(user)})

    @app.post("/api/auth/logout")
    def logout():
        session.clear()
        return jsonify({"ok": True})

    @app.get("/api/auth/me")
    def me():
        user = current_user()
        if not user:
            return err("Not signed in.", 401)
        return jsonify({"user": auth.public_user(user)})

    @app.put("/api/auth/profile")
    @login_required
    def update_profile():
        try:
            name = auth.clean_name(body().get("name"))
        except ValueError as e:
            return err(str(e))
        store.set_name(current_user()["id"], name)
        return jsonify({"user": auth.public_user(store.get_user(current_user()["id"]))})

    @app.post("/api/auth/password")
    @login_required
    def change_password():
        data, user = body(), current_user()
        if not auth.verify_password(user["pw_hash"], str(data.get("current", ""))):
            return err("Your current password is not correct.", 400)
        try:
            auth.check_password_rules(data.get("new"))
        except ValueError as e:
            return err(str(e))
        store.set_password(user["id"], auth.hash_password(data["new"]), must_change=False)
        return jsonify({"user": auth.public_user(store.get_user(user["id"]))})

    # ---- user management (admin)
    @app.get("/api/users")
    @admin_required
    def users():
        return jsonify([{**auth.public_user({**u, "must_change": u["must_change"]}),
                         "created_at": u["created_at"]} for u in store.list_users()])

    @app.patch("/api/users/<int:uid>")
    @admin_required
    def set_role(uid):
        role, target = body().get("role"), store.get_user(uid)
        if role not in ("admin", "user"):
            return err("Role must be admin or user.")
        if not target:
            return err("User not found.", 404)
        if target["role"] == "admin" and role == "user" and store.count_admins() <= 1:
            return err("There must be at least one administrator.")
        store.set_role(uid, role)
        return jsonify({"ok": True})

    @app.post("/api/users/<int:uid>/password")
    @admin_required
    def reset_password(uid):
        if not store.get_user(uid):
            return err("User not found.", 404)
        try:
            auth.check_password_rules(body().get("password"))
        except ValueError as e:
            return err(str(e))
        store.set_password(uid, auth.hash_password(body()["password"]), must_change=True)
        return jsonify({"ok": True})

    @app.delete("/api/users/<int:uid>")
    @admin_required
    def delete_user(uid):
        target = store.get_user(uid)
        if not target:
            return err("User not found.", 404)
        if uid == current_user()["id"]:
            return err("You cannot delete your own account.")
        if target["role"] == "admin" and store.count_admins() <= 1:
            return err("There must be at least one administrator.")
        store.delete_user(uid)
        return jsonify({"ok": True})

    # ---- live data
    @app.get("/api/status")
    @login_required
    def status():
        return jsonify(monitor.status())

    @app.get("/api/stream")
    @login_required
    def stream():
        def gen():
            seq = -1
            while True:
                jpeg, seq2 = monitor.wait_frame(seq)
                if jpeg is None or seq2 == seq:
                    continue
                seq = seq2
                yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpeg)
                       + jpeg + b"\r\n")
        return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame",
                        headers={"Cache-Control": "no-store"})

    @app.get("/api/snapshot.jpg")
    @admin_required
    def snapshot():
        return Response(monitor.snapshot_jpeg(), mimetype="image/jpeg", headers={"Cache-Control": "no-store"})

    # ---- spaces, entrance, reference (admin changes)
    @app.get("/api/slots")
    @login_required
    def get_slots():
        return jsonify(monitor.get_slots())

    @app.put("/api/slots")
    @admin_required
    def put_slots():
        try:
            slots = clean_slots(request.get_json(force=True, silent=True))
        except ValueError as e:
            return err(str(e))
        monitor.set_slots(slots)
        return jsonify(monitor.get_slots())

    @app.get("/api/entrance")
    @login_required
    def get_entrance():
        return jsonify({"point": monitor.get_entrance()})

    @app.put("/api/entrance")
    @admin_required
    def put_entrance():
        pt = body().get("point")
        if pt is not None:
            try:
                x, y = float(pt[0]), float(pt[1])
            except (TypeError, ValueError, IndexError):
                return err("point must be [x, y] or null")
            if not (0 <= x <= 1 and 0 <= y <= 1):
                return err("point must be inside the image")
            pt = [round(x, 4), round(y, 4)]
        monitor.set_entrance(pt)
        return jsonify({"point": monitor.get_entrance()})

    @app.post("/api/reference/capture")
    @admin_required
    def capture():
        try:
            return jsonify(monitor.capture_reference())
        except RuntimeError as e:
            return err(str(e), 503)

    # ---- settings and rates
    @app.get("/api/settings")
    @admin_required
    def get_settings():
        data = cfg.get()
        data.pop("log_interval_s", None)
        data["mode"] = "demo" if monitor.demo else "live"
        return jsonify(data)

    @app.put("/api/settings/<section>")
    @admin_required
    def put_settings(section):
        data = request.get_json(force=True, silent=True)
        if not isinstance(data, dict):
            return err("Send a JSON object")
        try:
            validate(section, data)
            if section == "payment" and "upi_id" in data:
                data = {**data, "upi_id": check_upi_id(data["upi_id"])}
            saved = cfg.update(section, data)
        except ValueError as e:
            return err(str(e))
        if section == "camera":
            monitor.apply_camera_settings()
        elif section == "detection":
            monitor.apply_detection_settings()
        return jsonify(saved)

    @app.get("/api/rates")
    @login_required
    def rates():
        return jsonify(cfg.get("fees"))

    @app.get("/api/fee")
    @login_required
    def fee():
        minutes = request.args.get("minutes", type=float)
        if minutes is None or not 0 <= minutes <= 100000:
            return err("minutes must be a number between 0 and 100000")
        fees = cfg.get("fees")
        b = fee_breakdown(minutes * 60, fees)
        return jsonify({**b, "currency": fees["currency"], "rate_per_hour": fees["rate_per_hour"],
                        "unit_minutes": fees["unit_minutes"], "grace_minutes": fees["grace_minutes"],
                        "min_fee": fees["min_fee"]})

    # ---- history
    def event_row(r, fees, now, bill=None):
        active = r["exit_ts"] is None
        duration = (now - r["entry_ts"]) if active else r["duration_s"]
        fee_ = compute_fee(duration, fees) if active else r["fee"]
        bill = bill or payments.bill(r, now)
        return {"id": r["id"], "ticket": bill["ticket"], "slot_id": r["slot_id"], "slot_name": r["slot_name"],
                "entry_ts": r["entry_ts"], "exit_ts": r["exit_ts"],
                "duration_s": duration, "fee": fee_, "status": "active" if active else "completed",
                "paid": bill["paid"], "due": bill["due"], "payment_state": bill["payment_state"]}

    def history_filters():
        start, end = day_bounds(request.args.get("from"), request.args.get("to"))
        if start is None and end is None:
            start = range_start(request.args.get("range", "all"))
        return dict(slot=request.args.get("slot") or None, status=request.args.get("status") or None,
                    since=start, until=end, q=(request.args.get("q") or "").strip()[:30] or None)

    @app.get("/api/history")
    @login_required
    def history():
        fees, now = cfg.get("fees"), time.time()
        page = max(1, request.args.get("page", 1, type=int))
        size = min(100, max(1, request.args.get("page_size", 15, type=int)))
        try:
            flt = history_filters()
        except ValueError:
            return err("Dates must look like 2026-11-14.")
        rows, total = store.list_events(limit=size, offset=(page - 1) * size, **flt)
        bills = payments.bills_for(rows, now)
        return jsonify({"items": [event_row(r, fees, now, bills[r["id"]]) for r in rows], "total": total,
                        "page": page, "page_size": size, "currency": fees["currency"]})

    @app.get("/api/history.csv")
    @admin_required
    def history_csv():
        fees, now = cfg.get("fees"), time.time()
        try:
            rows = store.all_events(**history_filters())
        except ValueError:
            return err("Dates must look like 2026-11-14.")
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["ticket", "slot", "entry_time", "exit_time", "duration_minutes", "fee", "paid", "due",
                    "payment", "status"])
        fmt = lambda ts: datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else ""
        bills = payments.bills_for(rows, now)
        for r in rows:
            e = event_row(r, fees, now, bills[r["id"]])
            w.writerow([e["ticket"], e["slot_name"], fmt(e["entry_ts"]), fmt(e["exit_ts"]),
                        round(e["duration_s"] / 60, 2), e["fee"], e["paid"], e["due"], e["payment_state"],
                        e["status"]])
        return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=parking_history.csv"})

    @app.get("/api/stats")
    @login_required
    def stats():
        s = store.stats(range_start(request.args.get("range", "today")))
        s["currency"] = cfg.get("fees")["currency"]
        if current_user()["role"] != "admin":
            s["revenue"] = None
        return jsonify(s)

    @app.get("/api/occupancy")
    @login_required
    def occupancy():
        hours = min(24 * 30, max(1, request.args.get("hours", 24, type=int)))
        since = time.time() - hours * 3600
        first = store.first_occupancy_ts(since)
        span = (time.time() - first) if first else 0
        # finer buckets while there is little history, so the chart has points straight away
        bucket = 60 if span <= 2 * 3600 else (300 if hours <= 24 else 3600)
        return jsonify(store.occupancy_series(since, bucket))

    @app.get("/api/analytics")
    @admin_required
    def analytics():
        rng = request.args.get("range", "7d")
        since = range_start(rng)
        days = {"today": 1, "7d": 7, "30d": 30}.get(rng)
        by_day = {r["day"]: r for r in store.daily(since)}
        if days:  # include days with no cars so the chart has no gaps
            keys = [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days - 1, -1, -1)]
        else:
            keys = sorted(by_day)
        daily = [{"day": k, "sessions": by_day.get(k, {}).get("sessions", 0),
                  "revenue": round(by_day.get(k, {}).get("revenue", 0), 2)} for k in keys]
        profile = store.occupancy_profile(since)
        by_hour = profile["by_hour"]
        peak = max(range(24), key=lambda h: by_hour[h] or -1) if any(v is not None for v in by_hour) else None
        s = store.stats(since)
        summary = monitor.status()["summary"]
        return jsonify({"range": rng, "currency": cfg.get("fees")["currency"], "stats": s, "daily": daily,
                        "by_hour": by_hour, "by_weekday": profile["by_weekday"],
                        "peak_hour": peak, "peak_pct": by_hour[peak] if peak is not None else None,
                        "now": {"occupied": summary["occupied"], "available": summary["available"],
                                "total": summary["total"]}})

    # ---- notifications
    @app.get("/api/notifications")
    @login_required
    def notifications():
        user = current_user()
        limit = min(100, max(1, request.args.get("limit", 20, type=int)))
        return jsonify({"items": store.list_notifications(limit), "seen_id": user["notif_seen_id"],
                        "unread": store.unread_count(user["notif_seen_id"])})

    @app.post("/api/notifications/read")
    @login_required
    def notifications_read():
        store.mark_notifications_read(current_user()["id"])
        return jsonify({"ok": True})

    # ---- paying the parking fee (public: drivers do not need an account)
    @app.get("/api/public/lot")
    def public_lot():
        st, bills = monitor.status(), payments.open_bills()
        pay_cfg = cfg.get("payment")
        slots = []
        for s in st["slots"]:
            b = bills.get(s["id"]) if s["state"] == "occupied" else None
            slots.append({"id": s["id"], "name": s["name"], "state": s["state"],
                          "session": None if b is None else {k: b[k] for k in (
                              "event_id", "ticket", "entry_ts", "duration_s", "fee", "paid", "due",
                              "payment_state", "exit_by")}})
        return jsonify({"slots": slots, "summary": st["summary"], "mode": st["mode"],
                        "currency": cfg.get("fees")["currency"], "payment_mode": pay_cfg["mode"],
                        "exit_grace_minutes": pay_cfg["exit_grace_minutes"], "server_time": time.time(),
                        "nearest": st["nearest"]})

    @app.get("/api/public/session/<int:event_id>")
    def public_session(event_id):
        return jsonify({**payments.bill_by_id(event_id), "currency": cfg.get("fees")["currency"]})

    @app.post("/api/pay/start")
    def pay_start():
        try:
            event_id = int(body().get("event_id"))
        except (TypeError, ValueError):
            return err("event_id is missing")
        return jsonify(payments.start(event_id))

    @app.get("/api/pay/<int:payment_id>")
    def pay_status(payment_id):
        return jsonify(payments.info(payment_id))

    @app.post("/api/pay/<int:payment_id>/claim")
    def pay_claim(payment_id):
        return jsonify(payments.claim(payment_id, body().get("utr", "")))

    @app.get("/api/receipt/<receipt_no>")
    def receipt(receipt_no):
        return jsonify(payments.receipt(receipt_no))

    # ---- payments (admin)
    @app.get("/api/payments")
    @admin_required
    def payments_overview():
        return jsonify(payments.admin_overview())

    @app.post("/api/payments/<int:payment_id>/confirm")
    @admin_required
    def payment_confirm(payment_id):
        return jsonify(payments.confirm(payment_id))

    @app.post("/api/payments/<int:payment_id>/reject")
    @admin_required
    def payment_reject(payment_id):
        return jsonify(payments.reject(payment_id))

    @app.post("/api/events/<int:event_id>/cash")
    @admin_required
    def payment_cash(event_id):
        return jsonify(payments.cash(event_id))

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True})

    # ---- front-end
    @app.errorhandler(404)
    def not_found(_):
        if request.path.startswith("/api/"):
            return err("Not found", 404)
        return serve("")

    @app.errorhandler(405)
    def bad_method(_):
        return err("Method not allowed", 405)

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def serve(path):
        if path and (WEB_DIR / path).is_file():
            return send_from_directory(WEB_DIR, path)
        if (WEB_DIR / "index.html").is_file():
            return send_from_directory(WEB_DIR, "index.html")
        return ("The dashboard has not been built yet. Run: cd frontend && npm install && npm run build",
                503)

    return app
