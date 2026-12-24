"""Helmet-compliance detector (Milestone 3b).

Reads a video source (webcam or file), runs a pretrained YOLO helmet model,
computes a rolling compliance rate, decides ok/warn/alert, and writes that
state to the ESP32 via Firebase (same command path the node listens on).

Privacy by design:
  - faces are blurred on the displayed frame,
  - no frames are ever saved (only aggregate event rows go to CSV),
  - any "plate"/"number" class is ignored and never recorded.

Usage:
  python detect.py --source 0                 # webcam
  python detect.py --source clip.mp4          # video file
  python detect.py --no-cloud                 # local test, don't drive the LED
  python detect.py --no-show                  # headless (no window)
"""

import argparse
import collections
import csv
import os
import time

import cv2
from ultralytics import YOLO

import config
from compliance import blur_boxes, classify_names, decide_state
from firebase_rtdb import FirebaseRTDB


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.environ.get("HELMET_MODEL", "models/helmet.pt"))
    ap.add_argument("--source", default="0", help="webcam index or video path")
    ap.add_argument("--conf", type=float, default=0.35)
    ap.add_argument("--window", type=int, default=30, help="frames to average compliance over")
    ap.add_argument("--ok-thr", type=float, default=0.90)
    ap.add_argument("--warn-thr", type=float, default=0.60)
    ap.add_argument("--min-interval", type=float, default=3.0, help="min seconds between command writes")
    ap.add_argument("--csv", default="runs/events.csv")
    ap.add_argument("--no-show", action="store_true")
    ap.add_argument("--no-cloud", action="store_true")
    ap.add_argument("--max-frames", type=int, default=0, help="stop after N frames (0 = all)")
    args = ap.parse_args()

    model = YOLO(args.model)
    cat = classify_names(model.names)
    print("model classes:", model.names)
    print("mapping:", cat)

    src = int(args.source) if str(args.source).isdigit() else args.source
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise SystemExit(f"cannot open source {args.source}")

    fb = None
    if not args.no_cloud:
        fb = FirebaseRTDB(config.FB_API_KEY, config.FB_DB_URL, config.FB_EMAIL, config.FB_PASSWORD)
        print("cloud uid:", fb.uid)

    os.makedirs(os.path.dirname(args.csv) or ".", exist_ok=True)
    new_csv = not os.path.exists(args.csv)
    csvf = open(args.csv, "a", newline="")
    writer = csv.writer(csvf)
    if new_csv:
        writer.writerow(["ts", "zone_id", "with_helmet", "without_helmet",
                         "compliance", "state", "mean_conf"])

    helm_hist = collections.deque(maxlen=args.window)
    nohelm_hist = collections.deque(maxlen=args.window)
    last_state = None
    last_write = 0.0
    last_log = 0.0
    frames = 0

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("source ended")
                break
            frames += 1
            if args.max_frames and frames > args.max_frames:
                print(f"reached max-frames {args.max_frames}")
                break

            res = model.predict(frame, conf=args.conf, verbose=False)[0]
            wh = nh = 0
            confs = []
            boxes_xyxy = []
            for b in res.boxes:
                kind = cat.get(int(b.cls[0]), "other")
                if kind == "helmet":
                    wh += 1
                elif kind == "nohelmet":
                    nh += 1
                else:
                    continue
                confs.append(float(b.conf[0]))
                boxes_xyxy.append(tuple(b.xyxy[0].tolist()))

            helm_hist.append(wh)
            nohelm_hist.append(nh)
            th, tn = sum(helm_hist), sum(nohelm_hist)
            compliance = (th / (th + tn)) if (th + tn) > 0 else None
            state = decide_state(compliance, args.ok_thr, args.warn_thr)
            mean_conf = round(sum(confs) / len(confs), 3) if confs else 0.0
            now = time.time()

            if fb and state != "off" and state != last_state and now - last_write >= args.min_interval:
                cmd_id = f"det-{int(now)}"
                fb.put(config.command_path(fb.uid), {"state": state, "cmd_id": cmd_id})
                last_write, last_state = now, state
                print(f"[{time.strftime('%H:%M:%S')}] -> {state} (compliance={compliance:.2f})")

            if compliance is not None and now - last_log >= 1.0:
                writer.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), config.ZONE_ID,
                                 wh, nh, round(compliance, 3), state, mean_conf])
                csvf.flush()
                last_log = now

            if not args.no_show:
                annotated = blur_boxes(res.plot(), boxes_xyxy)
                label = ("compliance: n/a" if compliance is None
                         else f"compliance: {compliance:.2f}")
                cv2.putText(annotated, f"helmet:{wh} no-helmet:{nh}  {label}  state:{state}",
                            (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                cv2.imshow("Helmet Compliance (q to quit)", annotated)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        csvf.close()
        print("done")


if __name__ == "__main__":
    main()
