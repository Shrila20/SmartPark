"""Camera layer. Every source gives BGR frames; the rest of the app never knows which one.

Sources: USB webcam, video file, folder of images, and a synthetic demo lot.
CameraWorker runs a source in a thread, reconnects when it drops, and keeps the newest frame.
"""
import glob
import math
import os
import random
import sys
import threading
import time

import cv2
import numpy as np


class Source:
    label = "source"

    def open(self):
        return True

    def read(self):
        raise NotImplementedError

    def close(self):
        pass


class USBSource(Source):
    def __init__(self, device, width, height, fps):
        self.device, self.width, self.height, self.fps = device, width, height, fps
        self.cap = None
        self.label = "usb:%s" % device

    def open(self):
        dev = int(self.device) if str(self.device).isdigit() else self.device
        if sys.platform.startswith("linux"):
            backend = cv2.CAP_V4L2
        elif os.name == "nt":
            backend = cv2.CAP_DSHOW
        else:
            backend = cv2.CAP_ANY
        self.cap = cv2.VideoCapture(dev, backend)
        if not self.cap.isOpened():
            self.close()
            return False
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))  # less USB bandwidth
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.cap.set(cv2.CAP_PROP_FPS, self.fps)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return True

    def read(self):
        if self.cap is None:
            return None
        ok, frame = self.cap.read()
        return frame if ok else None

    def close(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None


class VideoFileSource(Source):
    def __init__(self, path):
        self.path, self.cap, self.delay = path, None, 1 / 25
        self.label = "video:%s" % os.path.basename(path)

    def open(self):
        if not os.path.isfile(self.path):
            return False
        self.cap = cv2.VideoCapture(self.path)
        if not self.cap.isOpened():
            return False
        fps = self.cap.get(cv2.CAP_PROP_FPS) or 25
        self.delay = 1.0 / min(max(fps, 1), 60)
        return True

    def read(self):
        time.sleep(self.delay)
        ok, frame = self.cap.read()
        if not ok:                      # loop the clip
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.cap.read()
        return frame if ok else None

    def close(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None


class ImageFolderSource(Source):
    EXT = ("*.jpg", "*.jpeg", "*.png", "*.bmp")

    def __init__(self, folder, interval=3.0):
        self.folder, self.interval = folder, interval
        self.files, self.i, self.last = [], 0, 0.0
        self.label = "images:%s" % os.path.basename(folder.rstrip("/\\"))

    def open(self):
        self.files = sorted(f for pat in self.EXT for f in glob.glob(os.path.join(self.folder, pat)))
        return bool(self.files)

    def read(self):
        wait = self.interval - (time.time() - self.last)
        if wait > 0:
            time.sleep(min(wait, 0.2))
            if self.last:
                return self._current if hasattr(self, "_current") else None
        path = self.files[self.i % len(self.files)]
        self.i += 1
        self.last = time.time()
        data = np.fromfile(path, np.uint8)
        self._current = cv2.imdecode(data, cv2.IMREAD_COLOR)
        return self._current


class DemoSource(Source):
    """A simulated car park (top view). Cars drive in and out on a random timetable,
    with sensor noise and slow lighting drift. Detection runs on these pixels exactly
    as it would on a real camera, so counts are never hard-coded."""

    W, H = 960, 540
    BAY_W, BAY_H = 170, 160
    COLORS = [(40, 40, 200), (200, 80, 30), (235, 235, 235), (30, 30, 30), (170, 170, 175),
              (30, 190, 220), (60, 150, 60), (120, 40, 140)]
    label = "demo:simulated-lot"

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.bays = []   # (name, x0, y0, x1, y1)
        for row, y0 in (("A", 40), ("B", 340)):
            for i in range(4):
                x0 = 100 + i * 190
                self.bays.append(("%s%d" % (row, i + 1), x0, y0, x0 + self.BAY_W, y0 + self.BAY_H))
        self.state = {}
        now = time.time()
        for name, *_ in self.bays:
            self.state[name] = {"car": self.rng.random() < 0.4,
                                "color": self.rng.choice(self.COLORS),
                                "jitter": (self.rng.randint(-8, 8), self.rng.randint(-6, 6)),
                                "next": now + self.rng.uniform(5, 25)}
        self.background = self._background()
        nrng = np.random.default_rng(seed)
        self.noise = [nrng.normal(0, 3, (self.H, self.W, 3)).astype(np.int16) for _ in range(6)]
        self.frame_no, self.last = 0, 0.0

    # ---- scene
    def _background(self):
        img = np.full((self.H, self.W, 3), (72, 72, 74), np.uint8)
        for name, x0, y0, x1, y1 in self.bays:
            top = y0 < self.H // 2
            cv2.line(img, (x0, y0), (x0, y1), (235, 235, 235), 3)
            cv2.line(img, (x1, y0), (x1, y1), (235, 235, 235), 3)
            cv2.line(img, (x0, y1 if top else y0), (x1, y1 if top else y0), (235, 235, 235), 3)
        for x in range(60, self.W - 40, 50):
            cv2.line(img, (x, 270), (x + 24, 270), (60, 200, 230), 3)
        return img

    def layout(self):
        """Slots (normalised polygons) that match the drawn bays."""
        out = []
        for name, x0, y0, x1, y1 in self.bays:
            pad = 6
            pts = [(x0 + pad, y0 + pad), (x1 - pad, y0 + pad), (x1 - pad, y1 - pad), (x0 + pad, y1 - pad)]
            out.append({"id": "demo-" + name.lower(), "name": name,
                        "points": [[round(x / self.W, 4), round(y / self.H, 4)] for x, y in pts]})
        return out

    def render(self, occupancy=None, drift=0, noisy=True):
        img = self.background.copy()
        for name, x0, y0, x1, y1 in self.bays:
            car = self.state[name]["car"] if occupancy is None else occupancy.get(name, False)
            if car:
                self._car(img, x0, y0, x1, y1, self.state[name], nose_down=y0 < self.H // 2)
        if drift:
            img = cv2.convertScaleAbs(img, alpha=1.0, beta=drift)
        if noisy:
            n = self.noise[self.frame_no % len(self.noise)]
            img = np.clip(img.astype(np.int16) + n, 0, 255).astype(np.uint8)
        return img

    def _car(self, img, x0, y0, x1, y1, st, nose_down):
        dx, dy = st["jitter"]
        cx0, cx1, cy0, cy1 = x0 + 24 + dx, x1 - 24 + dx, y0 + 22 + dy, y1 - 18 + dy
        shadow = img[cy0 + 6:cy1 + 6, cx0 + 6:cx1 + 6]
        shadow[:] = (shadow * 0.6).astype(np.uint8)
        body = st["color"]
        cv2.rectangle(img, (cx0, cy0), (cx1, cy1), body, -1)
        cv2.rectangle(img, (cx0, cy0), (cx1, cy1), (20, 20, 20), 2)
        roof = tuple(int(min(255, c * 0.8 + 40)) for c in body)
        cv2.rectangle(img, (cx0 + 14, cy0 + 38), (cx1 - 14, cy1 - 34), roof, -1)
        wy = (cy1 - 32, cy1 - 12) if nose_down else (cy0 + 12, cy0 + 32)
        cv2.rectangle(img, (cx0 + 12, wy[0]), (cx1 - 12, wy[1]), (50, 40, 35), -1)

    # ---- source interface
    def _tick(self):
        now = time.time()
        for name, st in self.state.items():
            if now >= st["next"]:
                st["car"] = not st["car"]
                if st["car"]:
                    st["color"] = self.rng.choice(self.COLORS)
                    st["jitter"] = (self.rng.randint(-8, 8), self.rng.randint(-6, 6))
                st["next"] = now + self.rng.uniform(12, 45)

    def read(self):
        wait = 1 / 12 - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.time()
        self._tick()
        self.frame_no += 1
        return self.render(drift=int(6 * math.sin(self.last / 9)))

    def empty_frame(self):
        return self.render({}, drift=0, noisy=False)

    def ground_truth(self):
        return {n: s["car"] for n, s in self.state.items()}


class CameraWorker(threading.Thread):
    """Keeps a source open, grabs frames in the background and reconnects on failure."""

    def __init__(self, factory):
        super().__init__(daemon=True, name="camera")
        self._factory = factory
        self._source = None
        self._reload = True
        self._halt = threading.Event()
        self._lock = threading.Lock()
        self._frame, self.seq, self.frame_ts = None, 0, 0.0
        self.state, self.error, self.fps, self.resolution = "connecting", "", 0.0, None
        self.label = ""

    def reconfigure(self, factory):
        self._factory = factory
        self._reload = True

    def stop(self):
        self._halt.set()

    def get_frame(self):
        with self._lock:
            return self._frame, self.seq, self.frame_ts

    def run(self):
        failures, backoff, stamps = 0, 1.0, []
        while not self._halt.is_set():
            if self._reload or self._source is None:
                self._close()
                self._reload = False
                self.state, failures = "connecting", 0
                try:
                    self._source = self._factory()
                    self.label = self._source.label
                    ok = self._source.open()
                    self.error = "" if ok else "Cannot open %s" % self.label
                except Exception as exc:   # bad path, permissions, driver errors ...
                    ok, self._source, self.error = False, None, str(exc)
                if not ok:
                    self.state = "disconnected"
                    self._close()
                    self._halt.wait(backoff)
                    backoff = min(backoff * 2, 5.0)
                    continue
                backoff = 1.0
            try:
                frame = self._source.read()
            except Exception as exc:
                frame, self.error = None, str(exc)
            if frame is None:
                failures += 1
                if failures >= 15:
                    self.state, self.error = "disconnected", self.error or "No frames from camera"
                    self._close()
                else:
                    self._halt.wait(0.05)
                continue
            failures = 0
            now = time.time()
            stamps = [t for t in stamps if now - t < 2.0] + [now]
            with self._lock:
                self._frame, self.seq, self.frame_ts = frame, self.seq + 1, now
            self.state, self.error = "connected", ""
            self.fps = len(stamps) / 2.0
            self.resolution = [frame.shape[1], frame.shape[0]]
        self._close()

    def _close(self):
        if self._source is not None:
            try:
                self._source.close()
            except Exception:
                pass
        self._source = None
