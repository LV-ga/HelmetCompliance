"""Stage-4 model evaluation (no training -- a pretrained model is evaluated).

Converts the Roboflow COCO test/valid splits to YOLO format, runs Ultralytics
val() to get standard detection metrics (precision / recall / F1 / mAP +
confusion matrix), and writes runs/metrics.json for the dashboard.

Dataset: harijawahar/Helmet_Detection (Roboflow COCO export), test split.
Class map: Helmet(1)->0 'With helmet', NOHelmet(2)->1 'Without helmet',
           category 0 (Roboflow placeholder) ignored.

Run:  ./.venv/bin/python evaluate.py
"""

import json
import os
import collections

from ultralytics import YOLO

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "data", "testset_dl", "extracted")
YOLO_DS = os.path.join(HERE, "data", "testset_dl", "yolo_ds")
MODEL = os.path.join(HERE, "models", "helmet.pt")
METRICS_OUT = os.path.join(HERE, "runs", "metrics.json")

# COCO category id -> YOLO class index (matching the model's class order)
CAT_MAP = {1: 0, 2: 1}            # Helmet->With helmet(0), NOHelmet->Without helmet(1)
NAMES = ["With helmet", "Without helmet"]


def convert_split(split):
    """Convert one COCO split to YOLO images/ + labels/ (symlinked images)."""
    import glob
    ann = os.path.join(SRC, split, "_annotations.coco.json")
    d = json.load(open(ann))
    imgs = {im["id"]: im for im in d["images"]}
    by_img = collections.defaultdict(list)
    for a in d["annotations"]:
        if a["category_id"] in CAT_MAP:
            by_img[a["image_id"]].append(a)

    img_dir = os.path.join(YOLO_DS, "images", split)
    lbl_dir = os.path.join(YOLO_DS, "labels", split)
    os.makedirs(img_dir, exist_ok=True)
    os.makedirs(lbl_dir, exist_ok=True)

    for iid, im in imgs.items():
        fn = im["file_name"]
        W, H = im["width"], im["height"]
        src_img = os.path.join(SRC, split, fn)
        dst_img = os.path.join(img_dir, fn)
        if not os.path.exists(dst_img):
            os.symlink(src_img, dst_img)
        stem = os.path.splitext(fn)[0]
        with open(os.path.join(lbl_dir, stem + ".txt"), "w") as lf:
            for a in by_img.get(iid, []):
                x, y, w, h = a["bbox"]
                cx, cy = (x + w / 2) / W, (y + h / 2) / H
                lf.write(f"{CAT_MAP[a['category_id']]} {cx:.6f} {cy:.6f} {w/W:.6f} {h/H:.6f}\n")
    return len(imgs)


def write_yaml():
    p = os.path.join(YOLO_DS, "data.yaml")
    with open(p, "w") as f:
        f.write(f"path: {YOLO_DS}\n")
        f.write("train: images/valid\n")      # unused, kept valid so YAML resolves
        f.write("val: images/valid\n")
        f.write("test: images/test\n")
        f.write("names:\n")
        for i, n in enumerate(NAMES):
            f.write(f"  {i}: {n}\n")
    return p


def support_counts(split="test"):
    d = json.load(open(os.path.join(SRC, split, "_annotations.coco.json")))
    c = collections.Counter(a["category_id"] for a in d["annotations"] if a["category_id"] in CAT_MAP)
    return {NAMES[CAT_MAP[k]]: v for k, v in c.items()}


def main():
    n_test = convert_split("test")
    convert_split("valid")
    yaml = write_yaml()

    model = YOLO(MODEL)
    # conf=0.25 = realistic operating threshold, so the confusion matrix and
    # P/R/F1 reflect how the detector is actually used (not conf=0.001 noise).
    res = model.val(data=yaml, split="test", conf=0.25, iou=0.5,
                    plots=True, verbose=True)

    # per-class precision / recall / f1 (arrays indexed by ap_class_index)
    per_class = {}
    idxs = list(res.box.ap_class_index)
    for row, ci in enumerate(idxs):
        name = NAMES[int(ci)]
        per_class[name] = {
            "precision": round(float(res.box.p[row]), 3),
            "recall": round(float(res.box.r[row]), 3),
            "f1": round(float(res.box.f1[row]), 3),
        }
    sup = support_counts("test")
    for name in NAMES:
        per_class.setdefault(name, {"precision": 0.0, "recall": 0.0, "f1": 0.0})
        per_class[name]["support"] = sup.get(name, 0)

    total = sum(sup.values())
    majority = max(sup, key=sup.get)
    baseline_acc = round(sup[majority] / total, 3) if total else 0.0

    cm = res.confusion_matrix.matrix.astype(int).tolist()  # rows=pred, cols=true (+background)

    metrics = {
        "dataset": "harijawahar/Helmet_Detection (Roboflow COCO) - test split",
        "note": "Pretrained YOLOv8 model evaluated as-is (NO training performed).",
        "n_images": n_test,
        "n_instances": total,
        "classes": NAMES,
        "per_class": per_class,
        "map50": round(float(res.box.map50), 3),
        "map50_95": round(float(res.box.map), 3),
        "baseline": {
            "name": f"always predict majority class ('{majority}')",
            "accuracy": baseline_acc,
            "without_helmet_recall": 0.0,
        },
        "confusion": {"labels": NAMES + ["background"], "matrix": cm},
        # convenience fields the dashboard reads directly (safety-critical class):
        "precision": per_class["Without helmet"]["precision"],
        "recall": per_class["Without helmet"]["recall"],
        "f1": per_class["Without helmet"]["f1"],
        "accuracy": round(float(res.box.map50), 3),
        "baseline_accuracy": baseline_acc,
    }

    os.makedirs(os.path.dirname(METRICS_OUT), exist_ok=True)
    with open(METRICS_OUT, "w") as f:
        json.dump(metrics, f, indent=2)
    print("\nwrote", METRICS_OUT)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
