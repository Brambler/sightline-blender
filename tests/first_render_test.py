"""A shot's first render through the add-on's program, with a real map and a real Blender: plain Python, Windows, about ten minutes.

    python tests/first_render_test.py <package folder> <a render folder's shot> <JSON with the paths a request has> <the add-on's cache> <new scratch folder>

One Blender imports, another one draws. All the while the folder has to be busy for Sightline, both have to be the program's own children, and the
first has to be gone before the second begins. At the end the program is ended by force, as Sightline's "End it now" does it, and nothing may stay."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PACK, SHOT, PATHS, CACHE, WORK = (Path(p).resolve() for p in sys.argv[1:6])
if WORK.exists():
    raise SystemExit(f"{WORK} is there already. Name a new folder.")
R, NO_WINDOW = WORK / "r", 0x08000000
(WORK / "data").mkdir(parents=True)
shutil.copytree(SHOT, R / "shot")
lock, request = R / "sightline.lock", WORK / "request.json"
paths = {k: v for k, v in json.loads(PATHS.read_text(encoding="utf-8")).items() if k in ("game", "models", "source2viewer")}
request.write_text(json.dumps({"format": "sightline-render-request", "request": 1, "task": "preview", "folder": str(R),
                               "look": {"mood": "as-played", "camera": "clean", "material": "game"}, "quality": "draft", "settings": {}, "paths": paths}),
                   encoding="utf-8")


def progress():
    try:
        return json.loads((R / "progress.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def processes():
    """{pid: (parent, name, private GB)} of every Blender and launcher."""
    ask = ("Get-CimInstance Win32_Process -Filter \"name like '%blender%'\" | ForEach-Object { \"$($_.ProcessId) $($_.ParentProcessId) $($_.Name) "
           "$($_.PrivatePageCount)\" }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ask], capture_output=True, text=True).stdout
    return {int(a): (int(b), n, int(m) / 1e9) for a, b, n, m in (line.split() for line in out.splitlines() if line.strip())}


others = set(processes())
f = open(lock, "w+b")
env = {**os.environ, "SIGHTLINE_ADDON_DATA": str(WORK / "data"), "SIGHTLINE_ADDON_CACHE": str(CACHE), "SIGHTLINE_ADDON_RUN": "one"}
p = subprocess.Popen([PACK / "sightline-blender.exe", "render", "run", request], stdin=f, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     cwd=R, env=env, creationflags=NO_WINDOW)
f.close()
began, looked, peaks, pids, launched, drawn, step = time.monotonic(), 0, {}, [], {}, [], ""
while p.poll() is None:
    now = time.monotonic() - began
    try:
        lock.unlink()
        raise SystemExit(f"FAILED: nobody held the lock at {now:.1f} s")
    except PermissionError:
        pass
    said = progress()
    if said.get("run") == "one" and said.get("status") != "working":
        print("ended by itself:", said.get("message"))
        break
    if said.get("run") == "one" and said.get("pid") not in (None, p.pid, *pids):
        pids.append(said["pid"])
        print(f"{now:6.1f} s  Blender {len(pids)} says its first word")
    if said.get("message") != step:
        step = said.get("message")
        print(f"{now:6.1f} s  {step}", flush=True)
    if now - looked > 3:
        looked, there = now, {k: v for k, v in processes().items() if k not in others}
        for pid, (parent, name, gb) in there.items():
            peaks[pid] = max(peaks.get(pid, 0), gb)
            if parent == p.pid:
                launched[pid] = name
        if len(pids) == 2 and pids[0] in there:
            raise SystemExit("FAILED: the first Blender is still there while the second one draws")
    drawn = list(R.glob("versions/*/preview/frames/[0-9]*.png"))
    if len(pids) == 2 and len(drawn) >= 4 and "time for the whole shot" in (step or ""):
        break
    time.sleep(0.02)
print("most private memory, GB:", {("first" if k == pids[0] else "second" if k in pids[1:] else launched.get(k, "?")): round(v, 1) for k, v in peaks.items()})
assert len(pids) == 2 and len(drawn) >= 4, (pids, len(drawn), progress())
assert len(launched) == 2 or set(pids) <= set(launched), ("not the program's own children", launched, pids)
subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
p.wait(10)
for _ in range(50):
    left = [k for k in processes() if k in pids]
    if not left:
        break
    time.sleep(0.2)
assert not left, "a Blender stayed behind"
lock.unlink()
print("first render: passed")
