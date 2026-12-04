"""Monitor: camera -> detector -> state tracking -> database, plus the annotated live stream."""
import json
import math
import os
import threading
import time

import cv2
import numpy as np

from .camera import (CameraWorker, DemoSource, ImageFolderSource, USBSource, VideoFileSource)
from .detector import Detector, SlotTracker
from .fees import compute_fee

COLORS = {"occupied": (60, 60, 220), "vacant": (80, 190, 60), "unknown": (160, 160, 160)}


def fmt_clock(seconds):
    seconds = int(max(0, seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)


class Monitor:
    MAX_FPS = 8

    def __init__(self, cfg, store, demo=False):
        self.cfg, self.store, self.demo = cfg, store, demo
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._cond = threading.Condition()
        self._jpeg, self._jpeg_seq = None, 0
        self._trackers, self._scores = {}, {}
        self._last_log, self._updated_at, self._proc_fps = 0.0, None, 0.0
        self._demo_source = DemoSource() if demo else None
        self.slots_path = cfg.data_dir / "slots.json"
        self.ref_path = cfg.data_dir / "reference.png"
        self.entrance_path = cfg.data_dir / "entrance.json"
        self.entrance = self._load_entrance()
        self._prev_available, self._last_cam, self._notes_added = None, None, 0
        self.detector = Detector(cfg.get("detection"))
        self.slots = self._load_slots()
        if demo and not self.slots:
            self.slots = self._demo_source.layout()
            self._save_slots()
        self.detector.set_slots(self.slots)
        self._load_reference()
        self.worker = CameraWorker(self._make_source)
        self.thread = threading.Thread(target=self._loop, daemon=True, name="monitor")

    # ---- lifecycle
    def start(self):
        self.worker.start()
        self.thread.start()

    def stop(self):
        self._stop.set()
        self.worker.stop()

    def _make_source(self):
        if self.demo:
            return self._demo_source
        c = self.cfg.get("camera")
        if c["type"] == "video":
            return VideoFileSource(c["video_path"])
        if c["type"] == "images":
            return ImageFolderSource(c["images_dir"])
        return USBSource(c["device"], c["width"], c["height"], c["fps"])

    def apply_camera_settings(self):
        self.worker.reconfigure(self._make_source)

    def apply_detection_settings(self):
        self.detector.set_params(self.cfg.get("detection"))

    # ---- slots & reference
    def _load_slots(self):
        try:
            return json.loads(self.slots_path.read_text("utf-8"))
        except (OSError, ValueError):
            return []

    def _save_slots(self):
        tmp = self.slots_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.slots, indent=2), "utf-8")
        os.replace(tmp, self.slots_path)

    def _load_reference(self):
        if self.demo:
            self.detector.set_reference(self._demo_source.empty_frame())
            return
        try:
            img = cv2.imdecode(np.fromfile(str(self.ref_path), np.uint8), cv2.IMREAD_COLOR)
            if img is not None:
                self.detector.set_reference(img)
        except OSError:
            pass

    def _load_entrance(self):
        try:
            pt = json.loads(self.entrance_path.read_text("utf-8"))
            return [float(pt[0]), float(pt[1])]
        except (OSError, ValueError, TypeError, IndexError, KeyError):
            return None

    def get_entrance(self):
        return list(self.entrance) if self.entrance else None

    def set_entrance(self, point):
        with self._lock:
            self.entrance = [float(point[0]), float(point[1])] if point else None
            if self.entrance:
                self.entrance_path.write_text(json.dumps(self.entrance), "utf-8")
            elif self.entrance_path.exists():
                self.entrance_path.unlink()

    def _notify(self, kind, level, message, slot_id=None):
        self.store.add_notification(time.time(), kind, level, message, slot_id)
        self._notes_added += 1
        if self._notes_added % 100 == 0:
            self.store.prune_notifications(500)

    def _watch_camera(self):
        state = self.worker.state
        if state not in ("connected", "disconnected") or state == self._last_cam:
            return
        if self._last_cam == "connected" and state == "disconnected":
            self._notify("camera", "danger", "Camera disconnected!")
        elif self._last_cam == "disconnected" and state == "connected":
            self._notify("camera", "success", "Camera reconnected.")
        self._last_cam = state

    def get_slots(self):
        with self._lock:
            return [dict(s) for s in self.slots]

    def set_slots(self, slots):
        fees = self.cfg.get("fees")
        with self._lock:
            old = {s["id"]: s for s in self.slots}
            new_ids = {s["id"] for s in slots}
            now = time.time()
            for sid in old.keys() - new_ids:          # removed slot: close its open session
                self.store.close_event(sid, now, fees)
                self._trackers.pop(sid, None)
                self._scores.pop(sid, None)
            for s in slots:
                if s["id"] in old and old[s["id"]]["name"] != s["name"]:
                    self.store.rename_open(s["id"], s["name"])
            self.slots = [dict(s) for s in slots]
            self._prev_available = None
            self._save_slots()
            self.detector.set_slots(self.slots)

    def capture_reference(self):
        """Average several frames of the EMPTY lot into the reference photo."""
        if self.demo:
            frame = self._demo_source.empty_frame()
        else:
            frames, last_seq, deadline = [], -1, time.time() + 6
            while len(frames) < 12 and time.time() < deadline:
                f, seq, _ = self.worker.get_frame()
                if f is not None and seq != last_seq:
                    frames.append(f)
                    last_seq = seq
                time.sleep(0.08)
            if len(frames) < 3:
                raise RuntimeError("The camera is not sending frames. Check the connection first.")
            frame = np.median(np.stack(frames), axis=0).astype(np.uint8)
            cv2.imencode(".png", frame)[1].tofile(str(self.ref_path))
        with self._lock:
            self.detector.set_reference(frame)
            self._trackers.clear()      # re-evaluate every space against the new reference
            self._prev_available = None
        return {"width": frame.shape[1], "height": frame.shape[0]}

    # ---- main loop
    def _loop(self):
        last_seq, last_tick = -1, 0.0
        while not self._stop.is_set():
            self._watch_camera()
            frame, seq, _ = self.worker.get_frame()
            if frame is None:
                self._publish(self._placeholder("Waiting for camera..." if self.worker.state != "disconnected"
                                                else "Camera disconnected"))
                time.sleep(0.3)
                continue
            if seq == last_seq or time.time() - last_tick < 1.0 / self.MAX_FPS:
                time.sleep(0.01)
                continue
            last_seq, now = seq, time.time()
            self._proc_fps = 0.8 * self._proc_fps + 0.2 / max(now - last_tick, 1e-3) if last_tick else 0.0
            last_tick = now
            try:
                if self.detector.ready and self.worker.state == "connected":
                    self._apply(self.detector.analyze(frame), now)
                self._publish(self._overlay(frame, now))
            except Exception as exc:                  # never let one bad frame kill the loop
                self.detector.last_error = "Processing error: %s" % exc
                time.sleep(0.2)

    def _apply(self, results, now):
        p, fees = self.cfg.get("detection"), self.cfg.get("fees")
        names = {s["id"]: s["name"] for s in self.slots}
        with self._lock:
            changed = False
            for r in results:
                t = self._trackers.setdefault(r.id, SlotTracker())
                self._scores[r.id] = r
                ev = t.update(r.score, now, p["on_threshold"], p["off_threshold"], p["confirm_seconds"])
                if ev == "init":                      # first reading after start / new reference
                    open_now = r.id in self.store.open_events()
                    if t.state == "occupied" and not open_now:
                        self.store.open_event(r.id, names.get(r.id, r.id), now)
                    elif t.state == "vacant" and open_now:
                        self.store.close_event(r.id, now, fees)
                    changed = True
                elif ev:
                    name = names.get(r.id, r.id)
                    if ev[1] == "occupied":
                        self.store.open_event(r.id, name, t.since)
                        self._notify("occupied", "info", "Parking space %s is now occupied." % name, r.id)
                    else:
                        self.store.close_event(r.id, t.since, fees)
                        self._notify("available", "success", "Parking space %s is now available." % name, r.id)
                    changed = True
            states = [t.state for t in self._trackers.values()]
            known = [x for x in states if x != "unknown"]
            if known and len(known) == len(self.slots):
                free = known.count("vacant")
                if self._prev_available is not None:
                    if self._prev_available > 0 and free == 0:
                        self._notify("full", "warning", "Parking is full!")
                    elif self._prev_available == 0 and free > 0:
                        self._notify("space", "success", "Parking has free spaces again.")
                self._prev_available = free
            self._updated_at = now
            if changed or now - self._last_log >= self.cfg.get()["log_interval_s"]:
                occ = sum(1 for t in self._trackers.values() if t.state == "occupied")
                if self._trackers:
                    self.store.log_occupancy(now, occ, len(self._trackers))
                self._last_log = now

    # ---- output
    def status(self):
        fees, now = self.cfg.get("fees"), time.time()
        with self._lock:
            slots = []
            for s in self.slots:
                t = self._trackers.get(s["id"])
                r = self._scores.get(s["id"])
                state = t.state if t else "unknown"
                dur = (now - t.since) if (t and state == "occupied" and t.since) else None
                slots.append({"id": s["id"], "name": s["name"], "state": state, "points": s["points"],
                              "score": round(r.score, 3) if r else None,
                              "since": t.since if t and t.since else None,
                              "duration_s": dur,
                              "fee": compute_fee(dur, fees) if dur is not None else None})
            known = [x for x in slots if x["state"] != "unknown"]
            occupied = sum(1 for x in known if x["state"] == "occupied")
            total = len(slots)
            ranked = self._rank_free(slots)
        w = self.worker
        return {
            "mode": "demo" if self.demo else "live",
            "server_time": now,
            "camera": {"state": w.state, "source": w.label, "fps": round(w.fps, 1),
                       "resolution": w.resolution, "error": w.error},
            "reference": {"captured": self.detector.has_reference,
                          "problem": self.detector.last_error},
            "summary": {"total": total, "occupied": occupied,
                        "available": len(known) - occupied, "unknown": total - len(known),
                        "occupancy_pct": round(100.0 * occupied / len(known), 1) if known else 0.0,
                        "updated_at": self._updated_at},
            "entrance": self.get_entrance(),
            "entrance_set": self.entrance is not None,
            "nearest": ranked[0] if ranked else None,
            "free_ranked": ranked[:6],
            "thresholds": {k: self.cfg.get("detection")[k] for k in ("on_threshold", "off_threshold")},
            "slots": slots,
        }

    def _rank_free(self, slots):
        """Free spaces ordered by straight-line distance from the entrance (or by name if none is set)."""
        res = self.worker.resolution or [16, 9]
        aspect = res[0] / res[1]
        free = [s for s in slots if s["state"] == "vacant"]
        out = []
        for s in free:
            pts = s["points"]
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            dist = None
            if self.entrance:
                dist = math.hypot((cx - self.entrance[0]) * aspect, cy - self.entrance[1])
            out.append({"id": s["id"], "name": s["name"], "distance": dist})
        if self.entrance:
            out.sort(key=lambda r: r["distance"])
        else:
            out.sort(key=lambda r: r["name"])
        return out

    def snapshot_jpeg(self):
        frame, _, _ = self.worker.get_frame()
        if frame is None:
            frame = self._placeholder("No camera image yet")
        return cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()

    def _overlay(self, frame, now):
        img = frame.copy()
        if img.shape[1] > 960:
            img = cv2.resize(img, (960, int(img.shape[0] * 960 / img.shape[1])), interpolation=cv2.INTER_AREA)
        h, w = img.shape[:2]
        layer = img.copy()
        with self._lock:
            items = [(s, self._trackers.get(s["id"])) for s in self.slots]
        for s, t in items:
            state = t.state if t else "unknown"
            pts = (np.array(s["points"]) * [w, h]).astype(np.int32)
            cv2.fillPoly(layer, [pts], COLORS[state])
        img = cv2.addWeighted(layer, 0.28, img, 0.72, 0)
        for s, t in items:
            state = t.state if t else "unknown"
            pts = (np.array(s["points"]) * [w, h]).astype(np.int32)
            cv2.polylines(img, [pts], True, COLORS[state], 3)
            label = s["name"] + (" " + fmt_clock(now - t.since) if state == "occupied" and t.since else "")
            org = (int(pts[:, 0].min()) + 6, int(pts[:, 1].min()) + 20)
            cv2.putText(img, label, org, cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 4, cv2.LINE_AA)
            cv2.putText(img, label, org, cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        if not self.detector.has_reference:
            self._banner(img, "No reference photo: empty the lot and capture it in Configure")
        elif self.detector.last_error:
            self._banner(img, self.detector.last_error[:80])
        return img

    @staticmethod
    def _banner(img, text):
        cv2.rectangle(img, (0, 0), (img.shape[1], 30), (0, 120, 220), -1)
        cv2.putText(img, text, (10, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)

    @staticmethod
    def _placeholder(text):
        img = np.full((540, 960, 3), 38, np.uint8)
        size = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2)[0]
        cv2.putText(img, text, ((960 - size[0]) // 2, 280), cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                    (200, 200, 200), 2, cv2.LINE_AA)
        return img

    def _publish(self, img):
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 72])
        if ok:
            with self._cond:
                self._jpeg, self._jpeg_seq = buf.tobytes(), self._jpeg_seq + 1
                self._cond.notify_all()

    def wait_frame(self, last_seq, timeout=2.0):
        with self._cond:
            if self._jpeg_seq == last_seq:
                self._cond.wait(timeout)
            return self._jpeg, self._jpeg_seq
