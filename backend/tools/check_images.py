#!/usr/bin/env python3
"""Test detection on still images, no camera or server needed.

  python tools/check_images.py samples/empty_lot.png samples/cars_1.png [more images...]

The first image is the EMPTY lot (the reference); every other image is analysed against it.
Spaces come from --slots (default: samples/slots_demo.json). Writes <image>_result.png next to each.
"""
import argparse
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from parking.config import DEFAULTS  # noqa: E402
from parking.detector import Detector  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("empty")
    ap.add_argument("images", nargs="+")
    ap.add_argument("--slots", default=os.path.join(os.path.dirname(__file__), "..", "..", "samples", "slots_demo.json"))
    a = ap.parse_args()
    params = DEFAULTS["detection"]
    mid = (params["on_threshold"] + params["off_threshold"]) / 2
    det = Detector(params)
    det.set_slots(json.load(open(a.slots)))
    det.set_reference(cv2.imdecode(np.fromfile(a.empty, np.uint8), cv2.IMREAD_COLOR))
    names = {s["id"]: s["name"] for s in det.slots}
    for path in a.images:
        img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        res = det.analyze(img)
        occupied = [r for r in res if r.score >= mid]
        print("\n%s: %d occupied, %d free" % (os.path.basename(path), len(occupied), len(res) - len(occupied)))
        out = img.copy()
        h, w = out.shape[:2]
        for r in res:
            s = next(x for x in det.slots if x["id"] == r.id)
            pts = (np.array(s["points"]) * [w, h]).astype(np.int32)
            busy = r.score >= mid
            cv2.polylines(out, [pts], True, (60, 60, 220) if busy else (80, 190, 60), 3)
            print("  %-4s score %.2f  %s" % (names[r.id], r.score, "OCCUPIED" if busy else "free"))
        cv2.imwrite(os.path.splitext(path)[0] + "_result.png", out)


if __name__ == "__main__":
    main()
