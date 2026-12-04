"""SQLite storage: parking sessions (entry/exit/fee) and occupancy history."""
import sqlite3
import threading

from .fees import compute_fee

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_id TEXT NOT NULL,
    slot_name TEXT NOT NULL,
    entry_ts REAL NOT NULL,
    exit_ts REAL,
    duration_s REAL,
    fee REAL
);
CREATE INDEX IF NOT EXISTS idx_events_entry ON events(entry_ts);
CREATE INDEX IF NOT EXISTS idx_events_slot ON events(slot_id, exit_ts);
CREATE TABLE IF NOT EXISTS occupancy (
    ts REAL NOT NULL,
    occupied INTEGER NOT NULL,
    total INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_occ_ts ON occupancy(ts);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    pw_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    must_change INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    notif_seen_id INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    kind TEXT NOT NULL,
    level TEXT NOT NULL,
    message TEXT NOT NULL,
    slot_id TEXT
);
"""


class Store:
    def __init__(self, path):
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.executescript(SCHEMA)
            self._db.commit()

    def _run(self, sql, args=()):
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _all(self, sql, args=()):
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    # ---- sessions
    def open_event(self, slot_id, slot_name, ts):
        if self.open_events().get(slot_id):
            return
        self._run("INSERT INTO events(slot_id, slot_name, entry_ts) VALUES (?,?,?)",
                  (slot_id, slot_name, ts))

    def close_event(self, slot_id, ts, fees):
        row = self._all("SELECT id, entry_ts FROM events WHERE slot_id=? AND exit_ts IS NULL "
                        "ORDER BY id DESC LIMIT 1", (slot_id,))
        if not row:
            return None
        duration = max(0.0, ts - row[0]["entry_ts"])
        fee = compute_fee(duration, fees)
        self._run("UPDATE events SET exit_ts=?, duration_s=?, fee=? WHERE id=?",
                  (ts, duration, fee, row[0]["id"]))
        return fee

    def open_events(self):
        return {r["slot_id"]: r for r in
                self._all("SELECT * FROM events WHERE exit_ts IS NULL")}

    def rename_open(self, slot_id, name):
        self._run("UPDATE events SET slot_name=? WHERE slot_id=? AND exit_ts IS NULL",
                  (name, slot_id))

    @staticmethod
    def _where(slot, status, since, until, q=None):
        clauses, args = [], []
        if q:
            clauses.append("slot_name LIKE ? ESCAPE '\\'")
            args.append("%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
        if slot:
            clauses.append("slot_id=?"); args.append(slot)
        if status == "active":
            clauses.append("exit_ts IS NULL")
        elif status == "completed":
            clauses.append("exit_ts IS NOT NULL")
        if since is not None:
            clauses.append("entry_ts>=?"); args.append(since)
        if until is not None:
            clauses.append("entry_ts<?"); args.append(until)
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", args

    def list_events(self, slot=None, status=None, since=None, until=None, limit=20, offset=0, q=None):
        where, args = self._where(slot, status, since, until, q)
        total = self._all("SELECT COUNT(*) AS n FROM events" + where, args)[0]["n"]
        rows = self._all("SELECT * FROM events" + where + " ORDER BY entry_ts DESC LIMIT ? OFFSET ?",
                         args + [limit, offset])
        return rows, total

    def all_events(self, slot=None, status=None, since=None, until=None, q=None):
        where, args = self._where(slot, status, since, until, q)
        return self._all("SELECT * FROM events" + where + " ORDER BY entry_ts DESC", args)

    def stats(self, since=None):
        where, args = self._where(None, None, since, None)
        row = self._all(
            "SELECT COUNT(*) AS sessions, COUNT(exit_ts) AS completed, "
            "AVG(duration_s) AS avg_s, MAX(duration_s) AS max_s, COALESCE(SUM(fee),0) AS revenue "
            "FROM events" + where, args)[0]
        by_hour = [0] * 24
        for r in self._all("SELECT CAST(strftime('%H', entry_ts, 'unixepoch', 'localtime') AS INTEGER) AS h, "
                           "COUNT(*) AS n FROM events" + where + " GROUP BY h", args):
            by_hour[r["h"]] = r["n"]
        busiest = max(range(24), key=lambda h: by_hour[h]) if any(by_hour) else None
        return {"sessions": row["sessions"], "completed": row["completed"],
                "active": row["sessions"] - row["completed"],
                "avg_duration_s": row["avg_s"], "longest_s": row["max_s"],
                "revenue": round(row["revenue"], 2), "by_hour": by_hour, "busiest_hour": busiest}

    # ---- occupancy history
    def log_occupancy(self, ts, occupied, total):
        self._run("INSERT INTO occupancy(ts, occupied, total) VALUES (?,?,?)", (ts, occupied, total))

    def first_occupancy_ts(self, since):
        return self._all("SELECT MIN(ts) AS t FROM occupancy WHERE ts>=?", (since,))[0]["t"]

    def occupancy_series(self, since, bucket_s):
        return self._all(
            "SELECT CAST(ts / ? AS INTEGER) * ? AS ts, "
            "AVG(occupied * 100.0 / total) AS avg_pct, MAX(occupied) AS peak, MAX(total) AS total "
            "FROM occupancy WHERE ts>=? AND total>0 GROUP BY 1 ORDER BY 1",
            (bucket_s, bucket_s, since))

    # ---- analytics
    def daily(self, since):
        where, args = self._where(None, None, since, None)
        return self._all(
            "SELECT strftime('%Y-%m-%d', entry_ts, 'unixepoch', 'localtime') AS day, COUNT(*) AS sessions, "
            "COALESCE(SUM(fee),0) AS revenue, AVG(duration_s) AS avg_s FROM events" + where +
            " GROUP BY day ORDER BY day", args)

    def occupancy_profile(self, since):
        """Average occupancy % by hour of day (0-23) and by weekday (0=Sunday .. 6=Saturday)."""
        out = {}
        for key, fmt, size in (("by_hour", "%H", 24), ("by_weekday", "%w", 7)):
            vals = [None] * size
            for r in self._all(
                    "SELECT CAST(strftime(?, ts, 'unixepoch', 'localtime') AS INTEGER) AS k, "
                    "AVG(occupied * 100.0 / total) AS pct FROM occupancy "
                    "WHERE total>0 AND (? IS NULL OR ts>=?) GROUP BY k", (fmt, since, since)):
                vals[r["k"]] = round(r["pct"], 1)
            out[key] = vals
        return out

    # ---- users
    def count_users(self):
        return self._all("SELECT COUNT(*) AS n FROM users")[0]["n"]

    def count_admins(self):
        return self._all("SELECT COUNT(*) AS n FROM users WHERE role='admin'")[0]["n"]

    def create_user(self, name, email, pw_hash, role="user", must_change=False):
        import time
        try:
            cur = self._run("INSERT INTO users(name, email, pw_hash, role, must_change, created_at) "
                            "VALUES (?,?,?,?,?,?)", (name, email, pw_hash, role, int(must_change), time.time()))
        except sqlite3.IntegrityError:
            raise ValueError("An account with this email already exists.")
        return cur.lastrowid

    def get_user(self, user_id):
        rows = self._all("SELECT * FROM users WHERE id=?", (user_id,))
        return rows[0] if rows else None

    def get_user_by_email(self, email):
        rows = self._all("SELECT * FROM users WHERE email=?", (email,))
        return rows[0] if rows else None

    def list_users(self):
        return self._all("SELECT id, name, email, role, must_change, created_at FROM users ORDER BY id")

    def set_role(self, user_id, role):
        self._run("UPDATE users SET role=? WHERE id=?", (role, user_id))

    def set_name(self, user_id, name):
        self._run("UPDATE users SET name=? WHERE id=?", (name, user_id))

    def set_password(self, user_id, pw_hash, must_change=False):
        self._run("UPDATE users SET pw_hash=?, must_change=? WHERE id=?", (pw_hash, int(must_change), user_id))

    def delete_user(self, user_id):
        self._run("DELETE FROM users WHERE id=?", (user_id,))

    # ---- notifications
    def add_notification(self, ts, kind, level, message, slot_id=None):
        self._run("INSERT INTO notifications(ts, kind, level, message, slot_id) VALUES (?,?,?,?,?)",
                  (ts, kind, level, message, slot_id))

    def list_notifications(self, limit=30):
        return self._all("SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,))

    def latest_notification_id(self):
        return self._all("SELECT COALESCE(MAX(id),0) AS m FROM notifications")[0]["m"]

    def unread_count(self, seen_id):
        return self._all("SELECT COUNT(*) AS n FROM notifications WHERE id>?", (seen_id,))[0]["n"]

    def mark_notifications_read(self, user_id):
        self._run("UPDATE users SET notif_seen_id=? WHERE id=?", (self.latest_notification_id(), user_id))

    def prune_notifications(self, keep=500):
        self._run("DELETE FROM notifications WHERE id <= (SELECT COALESCE(MAX(id),0) FROM notifications) - ?",
                  (keep,))
