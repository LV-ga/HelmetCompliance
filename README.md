# Helmet Compliance Mapping

Final mini-project for **Introduction to AI in Digital City** (STUST). A computer-vision
system detects whether motorcycle / scooter riders wear a helmet, drives a physical
awareness signal on an ESP32, and maps where non-compliance is most common — grounded
in Tainan being Taiwan's deadliest city for traffic.

Course pipeline: **IoT → Cloud → CSV → AI → Feedback**

```
Camera (PC webcam = disclosed demo stand-in for a future ESP32-CAM; CC0 video for testing)
   → PC Python server: YOLO detector → rolling compliance → ok/warn/alert
   → Firebase RTDB (command)  → ESP32 drives awareness LED  --ACK-->  Firebase RTDB
   → PC logs CSV + builds dashboard (live time-series + zone map + model metrics)
```

## What is measured vs simulated (honesty note)

The rubric asks for explicit measured-vs-simulated disclosure. In this project:

| Part | Status |
|---|---|
| ESP32 firmware, LEDs, telemetry, command/ACK loop | **Measured** (real hardware) |
| Firebase auth + RTDB round-trip | **Measured** |
| YOLO detections, compliance time-series, `runs/events.csv` | **Measured** (real inference) |
| Model evaluation metrics (`runs/metrics.json`) | **Measured** (real val run on a third-party labelled test set) |
| Multi-zone **map** + severity ranking (`data/zones_sim.csv`) | **Simulated** — projects a future multi-node deployment; only one physical node (gate-A) exists |
| The PC **webcam** as a field sensor | Disclosed stand-in for a future ESP32-CAM |

No model was trained (time constraint); a **pretrained** model is used and **evaluated**.

## Privacy by design (core requirement)

- Only **aggregate counts** per zone are kept — never per-person records.
- **Faces/heads are blurred** on any displayed frame (the detected head boxes are blurred).
- **Raw frames are never stored** — they are processed in memory and discarded.
- **No licence plates or identities** are ever detected or recorded (no plate model is run).

## Repository layout

```
firmware/                ESP32 PlatformIO project (Arduino framework)
  include/secrets.h.example   copy to secrets.h and fill in (git-ignored)
server/
  detect.py              live detector: camera/video → compliance → Firebase command
  compliance.py          pure decision logic (unit-tested)
  firebase_rtdb.py       REST Firebase client (sign-in + RTDB read/write)
  send_state.py          manually push ok/warn/alert from the PC (drives the LED)
  check_conn.py          non-intrusive connectivity check
  get_model.py           download the pretrained helmet model
  evaluate.py            Stage-4 evaluation → runs/metrics.json
  simulate_zones.py      generate the SIMULATED zone data
  build_dashboard.py     build the self-contained dashboard.html
  dashboard/             dashboard.html + vendored Chart.js/Leaflet (lib/)
  tests/                 3 test suites (logic / pipeline / cloud)
  .env.example           copy to .env and fill in (git-ignored)
```

## Hardware

- ESP32 dev board (serial on `/dev/ttyUSB0`).
- Breadboard with 4 LEDs: **Red = alert, Green = ok, Yellow = warn** (Blue spare/info).
- Pin map (`firmware/include/led_config.h`): RED=16, GREEN=17, BLUE=18, YELLOW=19.
- **No series resistors yet.** Until ~220–330 Ω resistors are added, the firmware drives
  the LEDs at a low PWM duty (`LED_DUTY`) to keep average current small — a stopgap, not a
  fix. Add resistors, then `LED_DUTY` can be raised.

## Setup

### 1. Firebase (one-time)
1. Create a Firebase project; add a **Realtime Database** (e.g. region `asia-southeast1`).
2. **Authentication → Sign-in method → Email/Password: enable**, then add a user
   (e.g. `node1@helmet.local` / a password).
3. **Project settings → Add app → Web (`</>`)** to obtain the **Web API Key** (`apiKey`).
4. RTDB rules (each user can read/write only their own subtree):
   ```json
   { "rules": { "helmet": { "$uid": {
       ".read":  "auth != null && auth.uid == $uid",
       ".write": "auth != null && auth.uid == $uid"
   } } } }
   ```

### 2. Firmware
```sh
cp firmware/include/secrets.h.example firmware/include/secrets.h
# edit secrets.h: WiFi SSID/pass, FIREBASE_WEB_API_KEY, FIREBASE_DATABASE_URL,
#                 FIREBASE_USER_EMAIL, FIREBASE_USER_PASSWORD
cd firmware
pio run -t upload                 # flash the ESP32 on /dev/ttyUSB0
pio device monitor -b 115200      # watch it connect, auth, and publish heartbeats
```

### 3. PC server
```sh
cd server
python -m venv .venv
./.venv/bin/pip install -r requirements.txt        # CPU torch is fine (no GPU needed)
cp .env.example .env                               # fill in the same Firebase values
./.venv/bin/python get_model.py                    # downloads models/helmet.pt
```
> PyTorch: on a machine without an NVIDIA GPU, install the CPU wheels first to avoid a
> 2.5 GB CUDA download: `pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu`

## Running

```sh
cd server
# --- live detection (drives the ESP32 LED) ---
./.venv/bin/python detect.py --source 0                               # webcam (interactive)
./.venv/bin/python detect.py --source data/videos/taiwan_crossing_720p.mp4   # demo video
#   add --conf 0.5 for fewer false positives, --no-show for headless, --no-cloud to skip the LED

# --- manual feedback test ---
./.venv/bin/python send_state.py alert|warn|ok|off

# --- evaluation (Stage 4) ---
./.venv/bin/python evaluate.py                       # writes runs/metrics.json

# --- dashboard ---
./.venv/bin/python build_dashboard.py                # writes dashboard/dashboard.html
xdg-open dashboard/dashboard.html

# --- tests ---
./.venv/bin/python -m unittest discover -s tests -t . -v
```

### Live demo

A single-window demo for presenting in class — switch sources live with the number keys:

```sh
./demo.sh                 # from the repo root; starts in DATASET mode
./demo.sh --start camera  # start on the webcam
./demo.sh --no-cloud      # don't drive the ESP32 LED (offline)
```

| key | action |
|---|---|
| `1` / `2` / `3` | camera / Tainan video / dataset images |
| `n` or `SPACE` | next dataset image (video/camera: pause/resume) |
| `p` | previous dataset image |
| `b` | toggle privacy blur |
| `f` | toggle ESP32 LED feedback |
| `q` / `ESC` | quit |

Dataset mode plays a **curated playlist** (most reliable); the webcam is the "live" source but is
out-of-domain, so the street video and dataset read noticeably cleaner (see Limitations).

#### Curate the dataset playlist (once, before class)

```sh
./demo.sh --scan          # runs the model over the test set, keeps only images with a detection
```

It writes `server/runs/demo_playlist.csv` (full data per kept image) and
`server/runs/demo_contact_sheet_NN.jpg` (thumbnails for private review — not for class). Images
that detect nothing are left out of the demo automatically.

To **hide** an image from the demo **without deleting anything**, set its `show` column from `1` to
`0` — the row and the image file both stay put; the demo just skips it. The normal `./demo.sh` then
plays only rows with `show=1`.

Instead of editing the CSV by hand, use the point-and-click grid curator:

```sh
./curate.sh               # click a thumbnail to show/hide; Save (Ctrl+S) writes the CSV
```

Green border = shown, dimmed red = hidden. Buttons: Show all / Hide all / Invert / Only no-helmet.
Nothing is ever deleted — it only flips the `show` column.

## Data & model provenance

| Asset | Source | License |
|---|---|---|
| Detector model (`models/helmet.pt`) | HF `sharathhhhh/safetyHelmet-detection-yolov8` (YOLOv8, classes *With/Without helmet*) | Apache-2.0 |
| Evaluation test set | HF `harijawahar/Helmet_Detection` (Roboflow COCO export), **test** split, 200 img / 260 inst | (per dataset page) |
| Demo video | Wikimedia Commons — *Xuetian Road Level Crossing* (Tainan) | **CC0** (public domain) |

## Results (measured)

Pretrained model on the third-party test split (conf 0.25 / IoU 0.5):

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| With helmet | 0.79 | 0.43 | 0.56 | 212 |
| **Without helmet** (safety-critical) | **0.77** | **0.63** | **0.69** | 48 |

mAP@50 = 0.46. **Baseline** (always predict the majority class *With helmet*): accuracy 0.82
but **0 % recall on *Without helmet*** — it never flags a bare head. The model beats the
baseline where it matters (0.63 recall / 0.69 F1 on the no-helmet class).

## Limitations & honesty

- **No training.** A pretrained model is used as-is; metrics are *evaluation only*. Recall is
  modest (mAP@50 0.46) partly because the test set is **out-of-domain** vs the model's training
  data and vs the Taiwan clip.
- **Live webcam errors observed:** hair sometimes read as a helmet (false positive) and a helmet
  occasionally read as no-helmet (false negative). Close-up webcam faces are out-of-distribution
  for a model trained on street-scene riders; the street-level video runs noticeably cleaner.
- **One physical node.** The geographic map is **simulated**; a real deployment needs multiple
  ESP32-CAM nodes.
- **CSV rows** come from replaying the demo clip (continuous monitoring over several passes), a
  disclosed stand-in for continuous field capture.
- **No resistors** on the LEDs yet (low-PWM stopgap, see Hardware).

## Future work

- Fine-tune / train the detector on in-domain Tainan footage to raise recall.
- Replace the webcam with a real ESP32-CAM field node; deploy several for a true map.
- Stretch layers sketched in the design doc: accident-hotspot overlay, time/weather patterns,
  per-zone-hour **violation forecaster**.

Design doc (full plan): `~/.local/share/notyst/notes/homework/ai-digital-city/Helmet-Compliance-Mapping-Plan.typ`
