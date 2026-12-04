#!/usr/bin/env python3
"""SmartPark: entry point.

  python app.py --demo                  simulated lot (no camera needed)
  python app.py                         live USB webcam (device from settings, default /dev/video0)
  python app.py --device /dev/video2    use a different camera
  python app.py --video samples/lot.mp4 test with a recorded clip
"""
import argparse
import logging
import socket
from pathlib import Path

from parking import auth
from parking.api import create_app
from parking.config import ROOT, Config
from parking.monitor import Monitor
from parking.store import Store


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="simulated parking lot, separate data folder")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--device", help="USB camera, e.g. /dev/video0 or 0")
    ap.add_argument("--video", help="video file to loop instead of a camera")
    ap.add_argument("--images", help="folder of images to cycle through")
    ap.add_argument("--data-dir", help="where settings, slots and the database are kept")
    ap.add_argument("--reset-admin-password", metavar="NEW_PASSWORD",
                    help="set a new password for the first administrator, then exit")
    a = ap.parse_args()

    data_dir = Path(a.data_dir) if a.data_dir else ROOT / "data" / ("demo" if a.demo else "live")
    first_run = not (data_dir / "config.json").exists()
    cfg = Config(data_dir)
    if a.demo and first_run:   # demo cars only stay seconds, so bill per started minute to show fees
        cfg.update("fees", {"rate_per_hour": 60, "unit_minutes": 1, "grace_minutes": 0})
    if a.device:
        cfg.update("camera", {"type": "usb", "device": a.device})
    if a.video:
        cfg.update("camera", {"type": "video", "video_path": a.video})
    if a.images:
        cfg.update("camera", {"type": "images", "images_dir": a.images})

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    log = logging.getLogger("parking")

    store = Store(data_dir / "parking.db")
    if a.reset_admin_password:
        admins = [u for u in store.list_users() if u["role"] == "admin"]
        if not admins:
            raise SystemExit("There is no administrator account yet. Start the app once to create one.")
        auth.check_password_rules(a.reset_admin_password)
        store.set_password(admins[0]["id"], auth.hash_password(a.reset_admin_password))
        raise SystemExit("Password changed for %s" % admins[0]["email"])
    created = auth.ensure_admin(store)
    monitor = Monitor(cfg, store, demo=a.demo)
    monitor.start()
    app = create_app(monitor, store, cfg)

    log.info("Mode: %s | data: %s", "DEMO" if a.demo else "LIVE", data_dir)
    if created:
        log.info("First start: administrator account created: %s / %s  (change the password after signing in)", *created)
    log.info("Dashboard:       http://127.0.0.1:%d", a.port)
    log.info("On your network: http://%s:%d", lan_ip(), a.port)
    try:
        app.run(host=a.host, port=a.port, threaded=True, use_reloader=False)
    finally:
        monitor.stop()


if __name__ == "__main__":
    main()
