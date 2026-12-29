"""A PC without a graphics card Blender can use, with a real Blender: plain Python, a few minutes, up to 8 GB for a real map.

    python tests/no_card_test.py <package folder> <a render folder with shot/ and base/> <new scratch folder>

NVIDIA's cards are hidden from Blender (CUDA_VISIBLE_DEVICES), so the processor draws one small picture. The player has to read that it does."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PACK, FROM, WORK = (Path(p).resolve() for p in sys.argv[1:4])
if WORK.exists():
    raise SystemExit(f"{WORK} is there already. Name a new folder.")
R = WORK / "render"
for d in ("data", "cache"):
    (WORK / d).mkdir(parents=True)
(WORK / "cache" / "sightline-folder.json").write_text("{}")
for d in ("shot", "base"):
    shutil.copytree(FROM / d, R / d)
request = WORK / "request.json"
request.write_text(json.dumps({"format": "sightline-render-request", "request": 1, "task": "preview", "folder": str(R), "quality": "draft",
                               "look": {"mood": "as-played", "camera": "clean", "material": "game"}, "settings": {"quality": {"samples": 2, "scale": 20}},
                               "paths": {}}), encoding="utf-8")
env = {**os.environ, "SIGHTLINE_ADDON_DATA": str(WORK / "data"), "SIGHTLINE_ADDON_CACHE": str(WORK / "cache"), "SIGHTLINE_ADDON_RUN": "one",
       "CUDA_VISIBLE_DEVICES": "-1"}
with open(R / "sightline.lock", "w+b") as lock:
    p = subprocess.Popen([PACK / "sightline-blender.exe", "render", "run", request], stdin=lock, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=R,
                         env=env, creationflags=0x08000000)
said, told, began = [], {}, time.monotonic()
while p.poll() is None:
    try:
        told = json.loads((R / "progress.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    if told.get("message") not in said:
        said.append(told.get("message"))
        print(f"{time.monotonic() - began:5.0f} s  {told.get('message')}", flush=True)
    time.sleep(0.05)
told = json.loads((R / "progress.json").read_text(encoding="utf-8"))
print(told["message"])
devices = {json.loads(r.read_text(encoding="utf-8"))["device"] for r in R.glob("versions/*/preview/records/*.json")}
assert p.returncode == 0 and told["status"] == "done", told
assert devices and all("no graphics card" in d for d in devices), devices
assert any("the processor draws" in (s or "") for s in said) and "the processor draws" in told["message"], "nobody said so"
print("all passed")
