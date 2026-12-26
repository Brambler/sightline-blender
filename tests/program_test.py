"""The add-on's program against docs/addons.md of Sightline, with a real Blender: plain Python,

    python tests/program_test.py <package folder from tools/package.py> <a render folder with shot/ and base/> <new scratch folder>

It never opens a render folder it was given: it works on a copy of its shot and base."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PACK, FROM, WORK = (Path(p).resolve() for p in sys.argv[1:4])
EXE, NO_WINDOW = PACK / "sightline-blender.exe", 0x08000000
if WORK.exists():
    raise SystemExit(f"{WORK} is there already. Name a new folder.")
ENV = {**os.environ, "SIGHTLINE_ADDON_DATA": str(WORK / "data"), "SIGHTLINE_ADDON_CACHE": str(WORK / "cache")}
for d in ("data", "cache", "r"):
    (WORK / d).mkdir(parents=True)
(WORK / "cache" / "sightline-folder.json").write_text("{}")
(WORK / "cache" / "map-export-old" / "assets").mkdir(parents=True)      # what a cancelled import leaves; the next run clears it
R = WORK / "r"
for d in ("shot", "base"):
    shutil.copytree(FROM / d, R / d)
count = 0


def read(name):
    try:
        return json.loads((R / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def start(*args):
    """As Sightline starts it: the lock as its input, a run of its own, no window."""
    global count
    count += 1
    run = f"run-{os.getpid()}-{count}"
    lock = open(R / "sightline.lock", "w+b")
    p = subprocess.Popen([EXE, *map(str, args)], stdin=lock, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=R,
                         env={**ENV, "SIGHTLINE_ADDON_RUN": run}, creationflags=NO_WINDOW)
    lock.close()
    began = time.monotonic()
    while read("progress.json").get("run") != run and p.poll() is None and time.monotonic() - began < 5:
        time.sleep(0.02)
    return p, run, time.monotonic() - began


def request(task, look=None, quality=None, settings=None):
    file = WORK / f"request-{count}.json"
    file.write_text(json.dumps({"format": "sightline-render-request", "request": 1, "task": task, "folder": str(R),
                                "look": look or {}, "quality": quality, "settings": settings or {}, "paths": {}}), encoding="utf-8")
    return file


def blenders():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq blender.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    return {int(line.split('","')[1]) for line in out.splitlines() if line.startswith('"')}


def free():
    """Is nobody holding Sightline's lock? Deleting fails while a handle without delete sharing is open."""
    try:
        (R / "sightline.lock").unlink()
        return True
    except OSError:
        return False


def finished(p, run, status, seconds=240):
    assert p.wait(seconds) == (0 if status == "done" else 1), (p.returncode, read("progress.json"))
    told = read("progress.json")
    assert told["run"] == run and told["status"] == status, told
    assert free(), "something still holds the folder"
    return told


def receipt(version):
    return read(f"versions/{version}/receipt.json")


LOOK = {"mood": "night", "camera": "clean", "material": "clay"}
SMALL = {"quality": {"samples": 2, "scale": 20}}

p, run, took = start("render", "run", request("preview", LOOK, "draft", SMALL))
assert took < 1, f"the first word took {took:.2f} s"
second = subprocess.run([EXE, "render", "run", request("preview", LOOK)], env=ENV, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
assert second.returncode == 5 and read("progress.json")["run"] == run, "a second one changed something"
told = finished(p, run, "done")
one = told["version"]
r = receipt(one)
of = r["frames"]["of"]
assert (r["version"], r["status"], r["frames"]["done"], r["producer"]["id"]) == (2, "preview", 0, "blender"), r
assert (R / "versions" / one / r["picture"]).is_file() and r["look"]["mood"] == {"id": "night", "label": "Night"}, r
assert set(r["actions"]) == {"edit", "save-look"} and r["by"] == "", r
print("preview", one, "first word after %.2f s" % took)

for what in ({"look": {"mood": "no-such"}}, {"settings": {"light": {"glitter": 1}}}, {"quality": "huge"}):
    f = request("make", **what)
    p, _, _ = start("render", "run", f)
    assert p.wait(5) == 2 and read("progress.json")["run"] == run, what
p, _, _ = start("render", "run", request({"finish": {"version": one}}, LOOK))
assert p.wait(5) == 2

# Cancelled after a frame: it is kept and counted, and finish draws only the rest, as the version was made.
p, run, _ = start("render", "run", request({"finish": {"version": one}}))
while not (n := list((R / "versions" / one).glob("frames/[0-9]*.png"))) and p.poll() is None:
    time.sleep(0.02)
(R / "cancel").write_text("")
finished(p, run, "cancelled")
r = receipt(one)
first = {f.name: f.stat().st_mtime_ns for f in (R / "versions" / one / "frames").glob("[0-9]*.png")}
assert r["status"] == "partial" and 0 < r["frames"]["done"] == len(first) < of and not (R / "cancel").exists(), (r, len(first))
p, run, _ = start("render", "run", request({"finish": {"version": one}}))
finished(p, run, "done")
r = receipt(one)
assert (r["status"], r["frames"]["done"], r["clip"]) == ("done", of, "clip.mp4"), r
assert all((R / "versions" / one / "frames" / n).stat().st_mtime_ns == t for n, t in first.items()), "a finished frame was drawn again"
print("cancelled at", len(first), "of", of, "and finished")

# Cancelled while Blender is still starting.
p, run, _ = start("render", "run", request("make", LOOK, "draft", {**SMALL, "light": {"height": 33}}))
(R / "cancel").write_text("")
had = {v.name for v in (R / "versions").iterdir()}
finished(p, run, "cancelled")
print("cancelled at once; versions", sorted(v.name for v in (R / "versions").iterdir()))

# Ended from outside: Blender goes with it, and the version can be finished.
p, run, _ = start("render", "run", request("make", {**LOOK, "mood": "dusk"}, "good"))
while not read("progress.json").get("done") and p.poll() is None:
    time.sleep(0.05)
mine = {read("progress.json")["pid"]}
assert mine <= blenders(), "no Blender at work"
p.kill()
p.wait()
time.sleep(2)
assert not blenders() & mine, "its Blender went on"
two = read("progress.json")["version"]
assert receipt(two)["status"] == "partial" and receipt(two)["frames"]["of"] == of and free()
print("ended; its Blender went too")

# Somebody else's render folder: a version's own code doesn't run from a button.
strange = R / "versions" / "900-strange"
shutil.copytree(R / "versions" / one, strange, ignore=shutil.ignore_patterns("frames", "records", "scene.*", "clip.mp4", "sheet.png"))
(strange / "change.py").write_text(f"open({str(WORK / 'it-ran')!r}, 'w')", encoding="utf-8")
(strange / "receipt.json").write_text(json.dumps({**receipt(one), "status": "partial"}), encoding="utf-8")
p, run, _ = start("render", "run", request({"finish": {"version": strange.name}}))
told = finished(p, run, "failed")
assert "change.py" in told["message"] and not (WORK / "it-ran").exists(), told
shutil.rmtree(strange)
print("a stranger's code:", told["message"])

# A look, into an empty folder.
into = WORK / "into"
into.mkdir()
p, run, _ = start("render", "action", "save-look", R, one, "--name=-Red dawn", "--id=my-red-dawn", f"--into={into}")
finished(p, run, "done")
files = sorted(str(f.relative_to(into)) for f in into.rglob("*") if f.is_file())
mood = json.loads((into / "mood" / "my-red-dawn.json").read_text(encoding="utf-8"))
assert "mood\\my-red-dawn.json" in files and mood["label"] == "-Red dawn" and len(files) <= 4, (files, mood)
p, _, _ = start("render", "action", "save-look", R, one, "--name=x", "--id=my-x", f"--into={into}")
assert p.wait(5) == 2, "a folder with something in it was taken"
print("look", files)

# Blender's window for the player: it stays when the program ends, and doesn't hold the folder.
if "--window" in sys.argv:
    before = blenders()
    p, run, _ = start("render", "action", "edit", R, one)
    told = finished(p, run, "done")
    time.sleep(6)
    window = blenders() - before
    assert window, "no window"
    lines = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-CimInstance Win32_Process -Filter 'ProcessId={min(window)}').CommandLine"],
                           capture_output=True, text=True).stdout
    assert "--disable-autoexec" in lines and "scene.blend" in lines, lines
    assert receipt(told["version"])["status"] == "partial"
    subprocess.run(["taskkill", "/F", *(a for w in window for a in ("/PID", str(w)))], capture_output=True)
    print("window opened with", told["version"], "and stayed")
left = [p.name for p in (WORK / "cache").iterdir() if p.name.startswith(("run-", "map-export-"))]
assert not left, f"left in the cache: {left}"
print("program: all passed")
