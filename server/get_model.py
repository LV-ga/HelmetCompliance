"""Download a pretrained helmet YOLO model into server/models/helmet.pt.

Usage:
  python get_model.py                       # default HF repo
  python get_model.py <hf_repo_id>          # a different HF repo

Grabs the first .pt in the repo and copies it to models/helmet.pt.
"""

import os
import shutil
import sys

from huggingface_hub import hf_hub_download, list_repo_files

DEFAULT_REPO = "sharathhhhh/safetyHelmet-detection-yolov8"


def main():
    repo = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_REPO
    os.makedirs("models", exist_ok=True)

    files = list_repo_files(repo)
    print("repo files:", files)
    pts = [f for f in files if f.endswith(".pt")]
    if not pts:
        raise SystemExit(f"no .pt weights found in {repo}")

    fn = pts[0]
    print(f"downloading {repo}/{fn} ...")
    cached = hf_hub_download(repo_id=repo, filename=fn)
    dst = os.path.join("models", "helmet.pt")
    shutil.copy(cached, dst)
    print("saved ->", dst)


if __name__ == "__main__":
    main()
