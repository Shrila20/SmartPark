"""Persistent settings (data/config.json): safe defaults, validation, atomic saves."""
import copy
import json
import os
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"


def default_device():
    return "0" if os.name == "nt" else "/dev/video0"


DEFAULTS = {
    "camera": {
        "type": "usb",            # usb | video | images
        "device": default_device(),
        "video_path": "",
        "images_dir": "",
        "width": 1280,
        "height": 720,
        "fps": 15,
    },
    "detection": {
        "process_width": 640,      # frames are shrunk to this width before analysis
        "on_threshold": 0.28,      # score needed to call a space occupied
        "off_threshold": 0.16,     # score must fall below this to call it vacant again
        "confirm_seconds": 2.0,    # a change must last this long before it counts
        "lightness_delta": 22,     # LAB lightness change that counts as "different"
        "color_delta": 14,         # LAB colour change that counts as "different"
    },
    "fees": {
        "currency": "\u20b9",
        "rate_per_hour": 20.0,
        "unit_minutes": 15,        # billing step: every started unit is charged
        "grace_minutes": 1,        # free time at the start
        "min_fee": 0.0,
    },
    "payment": {
        "upi_id": "",              # e.g. smartpark@okaxis; empty shows a DEMO QR
        "payee_name": "SmartPark Parking",
        "mode": "demo",            # demo: accept "I have paid" at once | manual: admin confirms
        "exit_grace_minutes": 15,  # time to leave after paying before extra time is charged
    },
    "log_interval_s": 30,
}

# (min, max) for numbers / lengths, or a set of allowed values for choices
RULES = {
    "camera": {
        "type": {"usb", "video", "images"},
        "device": (1, 100), "video_path": (0, 500), "images_dir": (0, 500),
        "width": (160, 3840), "height": (120, 2160), "fps": (1, 60),
    },
    "detection": {
        "process_width": (160, 1280), "on_threshold": (0.02, 0.95),
        "off_threshold": (0.01, 0.90), "confirm_seconds": (0, 60),
        "lightness_delta": (5, 120), "color_delta": (3, 80),
    },
    "fees": {
        "currency": (0, 4), "rate_per_hour": (0, 100000), "unit_minutes": (1, 1440),
        "grace_minutes": (0, 1440), "min_fee": (0, 100000),
    },
    "payment": {
        "upi_id": (0, 100), "payee_name": (1, 60), "mode": {"demo", "manual"},
        "exit_grace_minutes": (0, 240),
    },
}
INT_KEYS = {"width", "height", "fps", "process_width", "unit_minutes", "grace_minutes",
            "lightness_delta", "color_delta", "exit_grace_minutes"}
TEXT_KEYS = {"device", "video_path", "images_dir", "currency", "upi_id", "payee_name"}


def validate(section, values):
    """Return a cleaned dict for one section or raise ValueError with a readable message."""
    if section not in RULES:
        raise ValueError("Unknown settings section: %s" % section)
    rules, clean = RULES[section], {}
    for key, value in values.items():
        if key not in rules:
            continue
        rule = rules[key]
        if isinstance(rule, set):
            if value not in rule:
                raise ValueError("%s must be one of: %s" % (key, ", ".join(sorted(rule))))
            clean[key] = value
        elif key in TEXT_KEYS:
            value = str(value).strip()
            if not rule[0] <= len(value) <= rule[1]:
                raise ValueError("%s has an invalid length" % key)
            clean[key] = value
        else:
            try:
                number = float(value)
            except (TypeError, ValueError):
                raise ValueError("%s must be a number" % key)
            if not rule[0] <= number <= rule[1]:
                raise ValueError("%s must be between %s and %s" % (key, rule[0], rule[1]))
            clean[key] = int(round(number)) if key in INT_KEYS else number
    return clean


class Config:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "config.json"
        self._lock = threading.RLock()
        self._data = copy.deepcopy(DEFAULTS)
        if self.path.exists():
            try:
                stored = json.loads(self.path.read_text("utf-8"))
                for section, values in stored.items():
                    if isinstance(self._data.get(section), dict) and isinstance(values, dict):
                        for key, value in values.items():
                            if key in self._data[section]:
                                self._data[section][key] = value
                    elif section in self._data:
                        self._data[section] = values
            except (OSError, ValueError):
                pass  # unreadable file: fall back to defaults

    def get(self, section=None):
        with self._lock:
            return copy.deepcopy(self._data if section is None else self._data[section])

    def update(self, section, values):
        clean = validate(section, values)
        with self._lock:
            merged = {**self._data[section], **clean}
            if section == "detection" and merged["off_threshold"] >= merged["on_threshold"]:
                raise ValueError("off_threshold must be lower than on_threshold")
            self._data[section] = merged
            self._save()
            return copy.deepcopy(merged)

    def _save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), "utf-8")
        os.replace(tmp, self.path)
