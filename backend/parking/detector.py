"""Parking-space detection by comparing each space with a photo of the empty lot.

For every frame and every space we measure how much of the space looks different:
  * chroma_frac  - share of pixels whose colour (LAB a/b) changed. Shadows barely change colour.
  * light_frac   - share of pixels that only got lighter/darker. Counted at half weight because
                   shadows and light drift do this.
  * edge         - extra edges inside the space compared with the empty photo (cars have outlines).
A global lighting shift (median change outside all spaces) is removed first.

score = chroma_frac + 0.5 * light_frac + 0.3 * edge   (capped at 1)

SlotTracker turns scores into states with hysteresis (on/off thresholds) and a time delay, so
a passing shadow or a person walking by does not flip a space.
"""
from dataclasses import dataclass

import cv2
import numpy as np

KERNEL = np.ones((3, 3), np.uint8)


@dataclass
class Prepared:
    lab: np.ndarray       # int16, H x W x 3
    edges: np.ndarray     # bool, H x W
    size: tuple           # (w, h)


def prepare(frame, width):
    h, w = frame.shape[:2]
    ph = max(1, int(round(h * width / w)))
    small = cv2.resize(frame, (width, ph), interpolation=cv2.INTER_AREA) if w != width else frame
    small = cv2.GaussianBlur(small, (5, 5), 0)
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB)
    edges = cv2.Canny(lab[:, :, 0], 50, 150) > 0
    return Prepared(lab.astype(np.int16), edges, (width, ph))


@dataclass
class SlotGeometry:
    id: str
    bbox: tuple           # x, y, w, h
    mask: np.ndarray      # bool crop


@dataclass
class SlotResult:
    id: str
    score: float
    chroma: float
    light: float
    edge: float


def build_geometry(slots, size):
    w, h = size
    geos, outside = [], np.ones((h, w), bool)
    for s in slots:
        pts = np.round(np.array(s["points"], float) * [w, h]).astype(np.int32)
        x, y, bw, bh = cv2.boundingRect(pts)
        x, y = max(0, x), max(0, y)
        bw, bh = min(bw, w - x), min(bh, h - y)
        if bw < 2 or bh < 2:
            continue
        mask = np.zeros((bh, bw), np.uint8)
        cv2.fillPoly(mask, [pts - [x, y]], 1)
        mask = mask.astype(bool)
        outside[y:y + bh, x:x + bw][mask] = False
        geos.append(SlotGeometry(s["id"], (x, y, bw, bh), mask))
    return geos, outside


class Detector:
    def __init__(self, params):
        self.params = dict(params)
        self.slots = []
        self._reference_bgr = None
        self._ref_cache = {}
        self._geo_key, self._geo = None, None
        self.last_error = ""

    # ---- configuration
    def set_params(self, params):
        self.params = dict(params)
        self._ref_cache.clear()

    def set_slots(self, slots):
        self.slots = [dict(s) for s in slots]
        self._geo_key = None

    def set_reference(self, frame_bgr):
        self._reference_bgr = frame_bgr.copy()
        self._ref_cache.clear()

    @property
    def has_reference(self):
        return self._reference_bgr is not None

    @property
    def ready(self):
        return self.has_reference and bool(self.slots)

    # ---- internals
    def _reference(self, size, aspect_frame):
        ref = self._reference_bgr
        rh, rw = ref.shape[:2]
        fw, fh = aspect_frame
        if abs(rw / rh - fw / fh) > 0.02:
            self.last_error = "Reference photo has a different shape than the camera image. Capture it again."
            return None
        key = (size, self.params["process_width"])
        if key not in self._ref_cache:
            self._ref_cache = {key: prepare(ref, self.params["process_width"])}
        self.last_error = ""
        return self._ref_cache[key]

    def _geometry(self, size):
        key = (size, tuple((s["id"], tuple(map(tuple, s["points"]))) for s in self.slots))
        if key != self._geo_key:
            self._geo = build_geometry(self.slots, size)
            self._geo_key = key
        return self._geo

    # ---- analysis
    def analyze(self, frame):
        """Return a list of SlotResult for the current frame (empty if not ready)."""
        if not self.ready:
            return []
        p = self.params
        cur = prepare(frame, p["process_width"])
        ref = self._reference(cur.size, (frame.shape[1], frame.shape[0]))
        if ref is None:
            return []
        geos, outside = self._geometry(cur.size)
        diff = cur.lab - ref.lab
        d_light = diff[:, :, 0].astype(np.float32)
        chroma = np.hypot(diff[:, :, 1], diff[:, :, 2]).astype(np.float32)

        shift = 0.0
        if outside.mean() > 0.05:
            shift = float(np.clip(np.median(d_light[outside]), -40, 40))

        results = []
        for g in geos:
            x, y, w, h = g.bbox
            sl = (slice(y, y + h), slice(x, x + w))
            n = int(g.mask.sum())
            if n == 0:
                continue
            ch_hit = (chroma[sl] > p["color_delta"]) & g.mask
            li_hit = (np.abs(d_light[sl] - shift) > p["lightness_delta"]) & ~(chroma[sl] > p["color_delta"]) & g.mask
            ch_hit = cv2.morphologyEx(ch_hit.astype(np.uint8), cv2.MORPH_OPEN, KERNEL).astype(bool)
            li_hit = cv2.morphologyEx(li_hit.astype(np.uint8), cv2.MORPH_OPEN, KERNEL).astype(bool)
            chroma_frac, light_frac = ch_hit.sum() / n, li_hit.sum() / n
            e_cur = cur.edges[sl][g.mask].mean()
            e_ref = ref.edges[sl][g.mask].mean()
            edge = float(np.clip((e_cur - e_ref) / 0.08, 0, 1))
            score = min(1.0, chroma_frac + 0.5 * light_frac + 0.3 * edge)
            results.append(SlotResult(g.id, float(score), float(chroma_frac), float(light_frac), edge))
        return results


class SlotTracker:
    """Turns noisy scores into a stable state: unknown -> vacant/occupied, with hysteresis and delay."""

    def __init__(self):
        self.state = "unknown"
        self.since = None          # when the current state really began
        self.score = 0.0
        self._cand, self._cand_since = None, None

    def update(self, score, now, on_t, off_t, confirm_s):
        """Return 'init', (old, new) when the state changed, or None."""
        self.score = score
        if self.state == "unknown":
            self.state = "occupied" if score >= (on_t + off_t) / 2 else "vacant"
            self.since = now
            return "init"
        want = self.state
        if self.state == "vacant" and score >= on_t:
            want = "occupied"
        elif self.state == "occupied" and score <= off_t:
            want = "vacant"
        if want == self.state:
            self._cand = self._cand_since = None
            return None
        if self._cand != want:
            self._cand, self._cand_since = want, now
        if now - self._cand_since >= confirm_s:
            old, self.state, self.since = self.state, want, self._cand_since
            self._cand = self._cand_since = None
            return (old, self.state)
        return None
