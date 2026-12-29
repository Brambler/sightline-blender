"""The package on a PC that isn't ready for it, with a real Blender and no game: plain Python, Windows, about two minutes, under 2 GB.

    python tests/stranger_test.py <package folder> <new scratch folder>

Every case has to end by itself, with one sentence for the player. The package lies in a folder with spaces and letters of other languages, and so
does the render folder. A PC without NVIDIA's card, a cancelled render and a map's first import need a real map: program_test.py and
first_render_test.py."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import made_up_shot  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
FROM, WORK = (Path(p).resolve() for p in sys.argv[1:3])
if WORK.exists():
    raise SystemExit(f"{WORK} is there already. Name a new folder.")
WORK = WORK / "Ein Ordner für Łukasz"
PACK, NO_WINDOW = WORK / "add ons" / "blender", 0x08000000
shutil.copytree(FROM, PACK)
ENV = {**os.environ, "SIGHTLINE_ADDON_DATA": str(WORK / "data"), "SIGHTLINE_ADDON_CACHE": str(WORK / "cache")}
for d in ("data", "cache"):
    (WORK / d).mkdir()
(WORK / "cache" / "sightline-folder.json").write_text("{}")
WORKER = json.loads((PACK / "worker.json").read_text(encoding="utf-8"))
GAME = WORK / "game" / "csgo"
SMALL = {"import_gb": 1, "render_gb": 1, "render_promised_gb": 1, "folder_gb": 1, "cache_gb": 1}
count = 0


def worker(**changes):
    (PACK / "worker.json").write_text(json.dumps({**WORKER, "needs": {**WORKER["needs"], **SMALL}, **changes}), encoding="utf-8")


def rows():
    said = subprocess.run([PACK / "sightline-blender.exe", "setup", "list"], env=ENV, capture_output=True, creationflags=NO_WINDOW, timeout=20)
    return {r["id"]: r for r in json.loads(said.stdout.decode("utf-8"))["rows"]}


def render(paths, task="preview", **shot):
    """(exit code, what the player reads) of a run in a new render folder."""
    global count
    count += 1
    r = WORK / "Meine Renders" / f"shot {count}"
    made_up_shot.write(r / "shot")
    doc = r / "shot" / "shot.json"
    doc.write_text(json.dumps({**json.loads(doc.read_text(encoding="utf-8")), **shot}), encoding="utf-8")
    request = WORK / f"request {count}.json"
    request.write_text(json.dumps({"format": "sightline-render-request", "request": 1, "task": task, "folder": str(r), "quality": "draft", "settings": {},
                                   "look": {"mood": "as-played", "camera": "clean", "material": "game"}, "paths": paths}), encoding="utf-8")
    with open(r / "sightline.lock", "w+b") as lock:
        p = subprocess.run([PACK / "sightline-blender.exe", "render", "run", request], stdin=lock, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           cwd=r, env={**ENV, "SIGHTLINE_ADDON_RUN": f"run-{count}"}, creationflags=NO_WINDOW, timeout=120)
    told = json.loads((r / "progress.json").read_text(encoding="utf-8"))
    assert told["status"] == "failed" and p.returncode == 1, (p.returncode, told)
    assert not any((r / "versions").glob("*")), "a version that never had a scene stayed"
    assert "needs_recording" not in told, told
    return told["message"]


def expect(what, said, *words):
    print(f"{what}: {said}")
    assert all(w in said for w in words) and len(said) < 320 and "Error" not in said and "went wrong" not in said, what


worker()
assert rows()["blender"]["state"] == "ok", rows()
here = rows()["blender"]["detail"]
worker(blender={"min": "9.0", "below": "9.1"})
row = rows()["blender"]
assert row["state"] == "todo" and row["action"] and row["link"].startswith("https://www.blender.org/"), row
expect("Another Blender, under Settings", row["detail"], "Blender 9.0 isn't on this PC, only 5.", "blender.org")
expect("Another Blender, and a render", render({}), "Blender 9.0 isn't on this PC")
worker()

pak, tool, models = GAME / "pak01_dir.vpk", WORK / "tools" / "Source2Viewer-CLI.exe", WORK / "models"
expect("Sightline knows no game", render({}), "Check CS2 and Source2Viewer under Settings > Paths")
expect("No Source2Viewer", render({"game": str(GAME), "models": str(models)}), "Check CS2 and Source2Viewer under Settings > Paths")
everything = {"game": str(GAME), "models": str(models), "source2viewer": str(tool)}
expect("CS2 without this map", render(everything), "Can't find the map's file in CS2", "Settings > Paths")
for f in (pak, GAME / "maps" / "de_test.vpk", GAME / "gameinfo.gi"):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b"x")
expect("Source2Viewer was deleted", render(everything), "Can't find Source2Viewer-CLI", "Settings > Paths")
if not (PACK / "pov" / "recording.py").is_file():
    expect("A player's own view", render(everything, kind="pov", animation="recording", version=2), "This add-on can't render a player's own view.")
for size in ([320], [320, 10**9], "big", [0, 180]):
    expect(f"A picture of {size}", render(everything, size=size), "a picture size or a speed no shot has")
project = WORK / ".blender_project" / "project.toml"        # above the render folder, as in a zip from somebody
project.parent.mkdir()
project.write_text('schema_version = 1\nname = "x"\nocio_config = "x"')
expect("A Blender project around it", render(everything), "There is a Blender project in", "remove .blender_project there")
shutil.rmtree(project.parent)
for need, words in (({"import_gb": 5000}, ("5000 GB of free memory", "Close other programs")), ({"cache_gb": 90000}, ("GB of free space", "Free some space"))):
    worker(needs={**WORKER["needs"], **SMALL, **need})
    expect(f"Too little: {next(iter(need))}", render(everything), *words)
worker()
shutil.copyfile(Path(os.environ["SystemRoot"]) / "System32" / "where.exe", tool.parent.mkdir() or tool)      # a program that can't do what is asked
said = render(everything)
print("A map that isn't one:", said)
assert "log.txt" in said or "map" in said, said
print(f"all passed, {count} runs, Blender: {here}")
