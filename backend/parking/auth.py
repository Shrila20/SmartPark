"""Accounts: password rules, hashing, login throttling, secret key, default admin."""
import os
import re
import secrets
import threading
import time

from werkzeug.security import check_password_hash, generate_password_hash

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DEFAULT_ADMIN_EMAIL = "admin@smartpark.local"
DEFAULT_ADMIN_PASSWORD = "Admin@123"


def hash_password(password):
    return generate_password_hash(password, method="pbkdf2:sha256")


def verify_password(pw_hash, password):
    return check_password_hash(pw_hash, password)


def check_password_rules(password):
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise ValueError("Password must be 8 to 128 characters long.")
    if not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
        raise ValueError("Password must include at least one letter and one number.")


def clean_name(name):
    name = " ".join(str(name or "").split())
    if not 2 <= len(name) <= 60:
        raise ValueError("Name must be 2 to 60 characters long.")
    return name


def clean_email(email):
    email = str(email or "").strip().lower()
    if len(email) > 120 or not EMAIL_RE.match(email):
        raise ValueError("Enter a valid email address.")
    return email


def public_user(u):
    return {"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"],
            "must_change": bool(u["must_change"])}


def load_secret_key(data_dir):
    path = os.path.join(str(data_dir), "secret.key")
    try:
        with open(path, "r", encoding="ascii") as f:
            key = f.read().strip()
        if len(key) >= 32:
            return key
    except OSError:
        pass
    key = secrets.token_hex(32)
    with open(path, "w", encoding="ascii") as f:
        f.write(key)
    return key


def ensure_admin(store):
    """Create the first administrator when the database has no users. Returns (email, password) if created."""
    if store.count_users() > 0:
        return None
    email = os.environ.get("SMARTPARK_ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL).strip().lower()
    password = os.environ.get("SMARTPARK_ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD)
    store.create_user("Administrator", email, hash_password(password), "admin",
                      must_change=(password == DEFAULT_ADMIN_PASSWORD))
    return email, password


class Throttle:
    """Allow a limited number of failed sign-ins per key (IP + email) in a time window."""

    def __init__(self, limit=8, window=300):
        self.limit, self.window = limit, window
        self._fails, self._lock = {}, threading.Lock()

    def _recent(self, key):
        now = time.time()
        self._fails[key] = [t for t in self._fails.get(key, []) if now - t < self.window]
        return self._fails[key]

    def blocked(self, key):
        with self._lock:
            return len(self._recent(key)) >= self.limit

    def fail(self, key):
        with self._lock:
            self._recent(key).append(time.time())

    def reset(self, key):
        with self._lock:
            self._fails.pop(key, None)
