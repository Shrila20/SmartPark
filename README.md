# SmartPark: Smart Parking Management System

One camera watches a whole parking area. A Raspberry Pi works out which spaces are free, records every car's entry, exit and fee, and serves a login-protected React website that you open from a laptop or phone.

```
USB camera ──> Raspberry Pi ───────────────────────────────────────> browser
               OpenCV detection ─> SQLite database ─> Flask API       React website
               (score per space)   (sessions, users,  (login, roles,  (dashboard, live view,
                                    notifications)     JSON, MJPEG)    find parking, fees, ...)
```

The parking fee is calculated **automatically** from the moment the camera sees a car park until the space is free again, and drivers can **pay it by scanning a UPI QR code** on the website (no account needed).

Nothing on the website is hard-coded. Counts come from the detection code, and history, fees, analytics, users and notifications come from the database.

## Sign in

The first time the program starts it creates an administrator account:

| | |
|---|---|
| Email | `admin@smartpark.local` |
| Password | `Admin@123` |

The website asks you to change this password after the first sign-in (Settings > Change password). New people use **Register** to create a normal user account. An admin can promote users, reset passwords and delete accounts under **Settings > Manage users**.

Locked out? Stop the program, then run `python backend/app.py --reset-admin-password "NewPass123"`.

## Pages and who can use them

| Page | User | Admin |
|---|---|---|
| Dashboard: total, available, occupied, occupancy rate, chart, camera status, parking-full alert, recent activity | yes | yes |
| Live Parking: live video and A1, A2, ... status | yes | yes |
| Find Parking: map of the lot with the nearest free space from the entrance | yes | yes |
| Parking History: search, filter by slot and date | all records | all records + CSV download |
| Fee Calculator: duration or a live/recent session, hourly rate, total | yes | yes |
| **Pay Parking Fee**: pick your space, see parked time and fee, pay by UPI QR, receipt (also works **without signing in**) | yes | yes |
| **Payments**: confirm UPI payments, record cash, cars that left without paying, money collected today | no | yes |
| Analytics: daily usage, weekly occupancy, busiest time, sessions, revenue | no | yes |
| Manage Parking: add/rename spaces, mark entrance, capture empty photo, sensitivity, rates, **UPI payment**, camera check | no | yes |
| Settings: profile and password | yes | yes, plus Manage users |
| Notifications (bell): "Parking is full!", "Space A3 is now occupied/available", "Camera disconnected!" | yes | yes |

The system tracks parking **spaces**, not individual cars, so it cannot say whose car was in a space. For that reason every signed-in user can see all records, and only admins can export or change things.

## Quick start on Windows (test without the Pi)

1. Install Python from python.org (tick "Add Python to PATH").
2. Open the `SmartPark` folder (the one with `run.bat` in it), click the address bar, type `powershell` and press Enter.
3. Run `.\run.bat --demo`. The first time it installs Flask, OpenCV and NumPy by itself (needs internet, a few minutes).
4. Open http://127.0.0.1:5000. Drivers use **Pay parking fee (no account needed)**; staff sign in with the admin account above.

Manual install instead: `py -m venv .venv` then `.venv\Scripts\pip install -r requirements.txt` (or double-click `setup_windows.bat`).

The demo uses a simulated lot. Cars arrive and leave, and detection, history, fees and notifications run on those pixels exactly as they would on a real camera. Demo data is kept separately in `backend/data/demo`.

## Install on the Raspberry Pi (Debian 13 Trixie)

1. Copy this folder to the Pi (pendrive, or `scp -r SmartPark pi@192.168.1.6:~`).
2. On the Pi:
   ```bash
   cd ~/SmartPark
   chmod +x run.sh scripts/install_pi.sh
   ./scripts/install_pi.sh        # one time, needs internet
   sudo reboot                    # gives your user permission to use the camera
   ```
3. Plug in the webcam and check it: `ls /dev/video*` should show `/dev/video0`.
4. Start it: `./run.sh` and leave the terminal open.
5. On your laptop open **http://192.168.1.6:5000** (use `hostname -I` on the Pi if your address differs).

To start automatically at power-on, run `./scripts/install_pi.sh --service` once. A different camera: `./run.sh --device /dev/video2`, or change it in Manage Parking > Camera.

OpenCV, NumPy and Flask come from `apt`, so nothing large is compiled and no internet is needed after installation.

## First-time setup of the lot (admin)

1. Fix the camera straight above the lot so one image covers every space. Do not move it afterwards.
2. Sign in and open **Manage Parking > Spaces and entrance**.
3. Click **Add parking space** and drag over the first space. Drag the white corner dots if the space looks angled. **Duplicate** copies the selected space next to itself. Rename each one (A1, A2, ...).
4. Click **Mark entrance** and click where cars enter. Find Parking uses this to pick the nearest free space.
5. Click **Save changes**. Take every car out, then click **Capture empty lot now**.
6. Put cars in. Spaces turn red when occupied and green when free, and the numbers, notifications and history update.
7. If a space is wrong, watch its score in the list on the right and adjust **Detection sensitivity**. With a car it should score above the "occupied" limit, and below the "free" limit without one.

Tips: even light, a matte base, cars whose colour differs from the ground. Capture the empty-lot photo again if the camera, resolution or lighting changes.

## How detection works

For each frame the program compares every space with the empty-lot photo, in LAB colour space:

- **chroma_frac**: share of pixels whose colour changed (shadows hardly change colour).
- **light_frac**: share that only got lighter or darker, counted at half weight because shadows do this.
- **edge**: extra edges inside the space (cars have outlines).
- Global lighting drift is measured outside the spaces and removed first.

`score = chroma_frac + 0.5 * light_frac + 0.3 * edge`

A tracker per space turns scores into a state using two thresholds (hysteresis) and a confirm time, so passing shadows and people walking by do not flip a space. The recorded entry time is the first moment the change was seen.

## Fees

Every started billing step is charged once the free minutes are used up. Defaults: 20 per hour, 15 minute steps, 1 free minute (demo mode uses 60 per hour, 1 minute steps so fees show quickly). Example: 50 minutes = 4 steps = 20.00. Change the rules in Manage Parking > Parking rates.

## Automatic fee and UPI QR payment

1. **Car parks** → the camera confirms it → a parking session starts with a ticket number (T00007) and the entry time.
2. **Fee runs automatically** with the parking rates until the car pays or leaves. When the space is free again the exit time and final fee are saved.
3. **Driver pays**: open **Pay Parking Fee** (from the menu, or the *Pay parking fee (no account needed)* button on the login page, link `http://192.168.1.6:5000/#/pay`) → tap your space → parked time and amount due → **Pay** → a UPI QR with your UPI ID and the exact amount appears → pay with GPay / PhonePe / Paytm / BHIM → tap **I have paid** → receipt.
4. **Confirmation** (Manage Parking → UPI payment):
   - **Demo mode** – accepted at once (for presentations, nothing is checked).
   - **Manual check** – the driver enters the 12-digit UPI transaction ID (UTR); it appears on the **Payments** page; the admin checks the money arrived in the UPI app and taps **Confirm**. The driver's page updates by itself.
5. After paying the driver has **15 minutes** (changeable) to leave; staying longer adds the extra time.
6. Cars that leave without paying are listed on **Payments** with the amount due; **Cash** records a cash payment. Parking History shows *Paid / Due* for every session and the CSV report includes it.

Set **your UPI ID** in Manage Parking → UPI payment (e.g. `yourname@okaxis`). Without it the QR shows a *DEMO QR* stamp. With a real UPI ID, scanning the QR sends real money to that ID.

Why the admin confirms: a UPI QR code alone cannot tell the website that money arrived. Fully automatic confirmation needs a payment gateway (Razorpay, PhonePe PG, …) with a merchant (KYC) account, internet on the Pi and a small fee per payment. Billing is per space, so drivers need to know their space name; paint it clearly and put a poster with the pay link (or its QR) at the entrance.

## Security notes

Passwords are stored as salted PBKDF2 hashes. Sessions use a signed cookie whose key is created on first start (`backend/data/<mode>/secret.key`; keep that file private). Repeated wrong passwords are blocked for a few minutes. Admin-only routes are enforced on the server, not just hidden in the menu. The built-in web server is meant for a trusted home or lab network; do not expose port 5000 to the internet.

## Project layout

```
backend/
  app.py                 entry point and command-line options
  parking/auth.py        passwords, throttling, default admin
  parking/api.py         Flask routes with sign-in and role checks
  parking/camera.py      camera sources + reconnecting worker + demo lot
  parking/detector.py    scoring and per-space state tracker
  parking/monitor.py     pipeline, notifications, nearest space, live stream
  parking/store.py       SQLite: sessions, users, notifications, analytics
  parking/fees.py        fee rules
  parking/payments.py    automatic bill per session, UPI QR payments, receipts, cash
  tools/check_images.py  test detection on still images
  tests/                 automated tests (pytest)
  web/                   built website (generated from frontend/)
frontend/                React + Vite source of the website
samples/                 empty lot, three occupied lots, matching spaces file
scripts/install_pi.sh    Raspberry Pi installer
```

## Testing without a camera

```bash
cd backend
python -m pytest tests -q                                     # automated tests
python tools/check_images.py ../samples/empty_lot.png ../samples/cars_1.png ../samples/cars_2.png
python app.py --video path/to/clip.mp4                        # loop a recorded video
python app.py --images path/to/folder                         # cycle through images
```

## Changing the website

The built website is already in `backend/web`, so the Pi does not need Node.js. To edit it on a laptop with Node 18+:

```bash
cd frontend
npm install
npm run dev      # live reload at http://localhost:5173 (start the backend on port 5000 first)
npm run build    # writes into backend/web
```
## Screenshots

### Dashboard
![Dashboard](screenshots/Dashboard.jpeg)

### Live Parking
![Live Parking](screenshots/Live_Parking.jpeg)

### Find Parking
![Find Parking](screenshots/Find_Parking.jpeg)

### Parking History
![Parking History](screenshots/Parking_History.jpeg)

### Fee Calculator
![Fee Calculator](screenshots/Fee%20Calculator.jpeg)

### Pay Parking
![Pay Parking](screenshots/Pay_Parking.jpeg)\

## Limits

- It tracks spaces, not individual cars.
- It needs a fixed camera and steady light. Strong shadows covering most of a space can look like a car.
- Cars very close in colour to the ground are harder to see. Lower the sensitivity sliders.
- If the program is stopped while cars are parked, those sessions stay open and continue when it restarts, provided the cars are still there.
- The browser checks and automated tests ran against the simulated lot. It has not been run on real Raspberry Pi hardware or a physical webcam, so please report any error text.
