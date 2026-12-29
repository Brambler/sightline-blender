"""Plain Python: python tests/random_series_test.py [--seconds 60] [--seed N] [--addon <another tree's addon>] [--series "..."]

A render folder is used by the add-on's real code (run.main, Folder, world, parcel, files) in random order, with Blender replaced by a stand-in, while a
user changes and deletes things in it, also at any point of a run where a file is opened, summed, copied or drawn, the power goes off at any write,
rename or delete, and files can't be read or moved for a moment. After each step everything the user made has to be there still, byte for byte. A folder nobody touched never stops for good and never grows a "-kept-" copy, and
there is always a way on. A failure prints its seed and the shortest series that still fails; --series runs one again."""
import argparse
import builtins
import collections
import contextlib
import functools
import hashlib
import io
import json
import operator
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import types
import zlib
from pathlib import Path
from unittest.mock import MagicMock

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--seconds", type=float, default=50)
ap.add_argument("--seed", type=int, default=1, help="the first series: the same number plays the same ones. -1 for new ones")
ap.add_argument("--addon", type=Path, default=HERE.parent / "addon")
ap.add_argument("--series", help="play this one again")
ap.add_argument("--finds", type=int, default=1, help="stop after this many different failures")
ap.add_argument("--no-cuts", action="store_true", help="no power cuts and no files that are held")
ap.add_argument("--parts", type=int, default=5, help="how many of it run at the same time")
args = ap.parse_args()
if args.parts > 1 and not args.series:
    first = args.seed if args.seed >= 0 else random.SystemRandom().randrange(10**9)
    same = [a for a in ("--no-cuts",) if args.no_cuts]
    parts = [subprocess.Popen([sys.executable, __file__, "--parts", "1", "--seed", str(first + n * 10**6), "--seconds", str(args.seconds), "--addon", str(args.addon),
                               "--finds", str(args.finds), *same], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
             for n in range(args.parts)]
    for p in parts:
        print(p.communicate()[0], end="")
    sys.exit(1 if any(p.returncode for p in parts) else 0)

# ---- Blender's stand-in. A scene is a file with what matters here: its settings, what was done by hand, its output nodes. --------------------
OPEN = {}


class Item(types.SimpleNamespace):
    def as_pointer(self):
        return id(self)


scene = MagicMock()
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 320, 180, 100
bpy = MagicMock()
bpy.context.scene = scene
bpy.app.version, bpy.app.version_string = (5, 3, 1), "5.3.1"
bpy.app.build_hash = b"abc"
bpy.data.images, bpy.data.brushes, bpy.data.libraries = [], [], []
bpy.types.Object = Item
sys.modules["bpy"] = bpy
for name in ("mathutils", "mathutils.bvhtree", "mathutils.kdtree", "mathutils.noise", "gpu", "zstandard", "OpenImageIO", "bmesh"):
    sys.modules.setdefault(name, MagicMock())
NODES = []


def abspath(path, start=None, library=None):
    return os.path.join(os.path.dirname(OPEN["file"]), path[2:]) if path.startswith("//") else path


bpy.path.abspath = abspath


MEANWHILE = {}      # {"in": how many more moments, "act": what the user does then, "scene": counted from when a scene was put in its place}


def moment():
    """Anything may be saved between two things the add-on does. Not between a file's sum and what is done with it: that is an instant."""
    if MEANWHILE and not MEANWHILE.get("scene") and power.on and not power.dead:
        MEANWHILE["in"] -= 1
        if MEANWHILE["in"] < 0:
            act = MEANWHILE["act"]
            MEANWHILE.clear()
            power.on = False
            act()
            power.on = True


def load(blend):
    moment()
    data = Path(blend).read_bytes()
    if not data.startswith(b"BLENDER"):
        raise RuntimeError(f"{blend} isn't a scene")
    OPEN.clear()
    OPEN.update(json.loads(data[7:]), file=str(blend))
    NODES[:] = [Item(bl_idname="CompositorNodeOutputFile", mute=False, directory=n, file_name="p_", name="out",
                     file_output_items=[Item(name="Image")]) for n in OPEN.get("nodes", [])]
    moment()


def scene_bytes(doc):
    return b"BLENDER" + json.dumps({k: v for k, v in doc.items() if k != "file"}, sort_keys=True).encode()


def save(blend):
    assert "settled" not in OPEN, "what shadows.settle did must not be saved"
    OPEN["saved"] = OPEN.get("saved", 0) + 1
    Path(blend).write_bytes(scene_bytes(OPEN))


CARD = {"finished": "cuda", "there": ("optix", "cuda"), "breaks": (), "now": None}      # what `use_gpu` finds in this PC


def use_gpu(preview=False, way=None):
    if way and way not in CARD["there"]:
        raise files.CardFailed(f"This computer can't draw with {way} now.")
    CARD["now"] = way or CARD["finished"]
    return "a processor (no graphics card found)" if CARD["now"] == "cpu" else f"a card ({CARD['now'].capitalize()})"


def draw(write_still=False, **_):
    moment()
    if scene.render.engine != "BLENDER_WORKBENCH" and CARD["now"] in CARD["breaks"]:
        raise RuntimeError("Error: Failed to load OptiX kernel")
    frame, how = scene.frame_current, f"{scene.render.resolution_x}/{OPEN.get('samples')}"
    text = f"{sum(OPEN.get('base', []))}|{OPEN.get('values')}|{OPEN.get('hand')}|{frame}|{how}".encode()
    if write_still:
        assert OPEN.get("settled") or scene.render.engine == "BLENDER_WORKBENCH", "a picture without shadows.settle"         # early.py draws plain grey
        Path(scene.render.filepath).write_bytes(b"PNG " + text)
    for n in NODES:
        if not n.mute:
            to = Path(os.path.normpath(abspath(n.directory))) / f"{n.file_name}Image.png"
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_bytes(b"PASS " + text)
    return {"FINISHED"}


bpy.ops.render.render = draw
scene.frame_set = lambda f, **_: setattr(scene, "frame_current", f)

sys.path[:0] = [str(args.addon / "worker"), str(HERE)]
import made_up_shot                                                                     # noqa: E402
import run                                                                              # noqa: E402
try:
    import share
except ImportError:     # an older tree
    share = None
from sightline_blender import early, files, folder as folders, lifelike, look, parcel, render, world      # noqa: E402

os.dup2 = lambda *_: None
RUN = Path(run.__file__).read_text(encoding="utf-8")        # an older tree may not know every word


class Clock:
    """No waiting: a sleep only moves the hands."""
    now = 0.0

    def __getattr__(self, name):
        return getattr(time, name)

    def sleep(self, s):
        Clock.now += s

    def monotonic(self):
        Clock.now += 0.001
        return Clock.now


for module in (files, folders, render, world):
    module.time = Clock()
files.Job.guard = lambda self: None
files.free_memory = lambda: 64 * 10**9
files.free_disk = lambda folder: 500 * 10**9
if hasattr(folders, "pictures_id"):
    folders.pictures_id = functools.lru_cache(None)(folders.pictures_id)       # it reads all the code each time
if share:
    share.drawing = functools.lru_cache(None)(share.drawing)
files.open_scene = folders.open_scene = parcel.open_scene = world.open_scene = load


def before(call):
    def first(*a, **k):
        moment()
        return call(*a, **k)
    return first


real_sum, real_stat, real_open = files.sha256, os.stat, io.open
for module in [m for n, m in list(sys.modules.items()) if n.startswith("sightline_blender.") and hasattr(m, "sha256")]:
    module.sha256 = before(lambda path: known_sum(path))
KNOWN = {}


def content(path):
    """What is in the file, read once as long as nobody writes it, also under its next name: opening files is what this test spends its time with."""
    s = real_stat(path)
    at = s.st_size, s.st_mtime_ns
    if KNOWN.get(s.st_ino, (None,))[0] != at:
        with real_open(path, "rb") as f:
            KNOWN[s.st_ino] = at, f.read()
    return KNOWN[s.st_ino][1]


def known_sum(path):
    if power.on and (power.dead or power.held.get(os.path.basename(path))):
        return real_sum(path)
    return hashlib.sha256(content(path)).hexdigest()
shutil.copyfile = before(shutil.copyfile)
parcel.runs_nothing = lambda *_: None
files.texts_in = parcel.texts_in = lambda *_: []
world.save = save
IMPORTS = [0]
DURING = []     # what the user does while a map is imported
STOPS = []      # and then it is cancelled, or fails


def imported(render_dir, local, job, base, shot, scratch):
    IMPORTS[0] += 1
    if job.state.get("version"):        # the real one, with the stand-in drawing: its picture lies in the version until there are real ones
        early.show(scene, [1, 2, 3], job.folder / "versions" / job.state["version"], job)
    for act in DURING:
        act()
    DURING.clear()
    if STOPS:
        raise files.Cancelled("Cancelled.") if STOPS.pop() == "cancel" else RuntimeError("the import failed")
    OPEN.clear()
    OPEN.update(base=[IMPORTS[0]], file="")
    return {"players": 0, "players_without_a_model": []}, scratch / "kept"


WALL = b"\x89PNG\r\n\x1a\nwall"


def keep_textures(staged):
    f = staged / "textures" / "wall.png"
    f.write_bytes(WALL)
    OPEN["textures"] = ["wall.png"]
    return {"textures/wall.png": {"size": len(WALL), "sha256": files.sha256(f)}}


def apply(shot, values, sky=None):
    OPEN["values"] = json.dumps({k: v for k, v in values.items() if k not in ("quality", "output")}, sort_keys=True)
    scene.render.resolution_percentage = 100


def quality(scene_, shot, values, again=False):
    OPEN["samples"], scene.render.resolution_x = values["samples"], 32 * values["scale"] // 10


stand_ins = {
    world: dict(imported=imported, unlit=lambda _: "", keep_textures=keep_textures, mark_kills=lambda *_: None, clean_paths=lambda: None, drop_empty_libraries=lambda: None,
                lost_textures=lambda root: [t for t in OPEN.get("textures", []) if not (root / "base/textures" / t).is_file()]),
    world.absent: dict(leave_out=lambda *_: None), world.doors: dict(apply=lambda *_: ""), world.mapfix: dict(apply=lambda *_: None),
    world.doubles: dict(part_all=lambda: None), world.stacked: dict(part_all=lambda: None), world.families: dict(merge=lambda: (1, 1)),
    look: dict(apply=apply, quality=quality),
    render.shadows: dict(settle=lambda s: OPEN.update(settled=True)),
    render: dict(use_gpu=use_gpu, look_at=lambda path, size: (0.5, 0.1), steady=lambda s: None,
                 sheet=lambda pictures, out, *a, **k: made_of(pictures, out, *a), video=None),
    parcel: dict(reads_no_other_pc=lambda root: None, brings_no_code=lambda *_: None, check_scene=lambda *_: None,
                 trees=lambda s: [Item(nodes=NODES)], files_used=lambda root: {"base/textures/wall.png"} & {
                     "base/textures/wall.png" if (root / "base/textures/wall.png").is_file() else ""}),
}


def made_of(pictures, out, keep=None, *_):
    """The sheet or the clip: put in its place the way the real one is."""
    part = out.with_name(f".{out.stem}-{os.getpid()}.part{out.suffix}")
    part.write_bytes(b"of " + b"".join(p.read_bytes()[-40:] for p in pictures))
    keep.put(part, out) if hasattr(keep, "put") else os.replace(part, out)


def video(pictures, fps, out, level, keep=None, had=()):
    part = out.with_name(f".{out.stem}-{os.getpid()}.part{out.suffix}")
    part.write_bytes(b"clip " + b"".join(p.read_bytes()[-40:] for p in pictures))
    keep.put(part, out, had) if hasattr(keep, "put") else os.replace(part, out)
    return {"file": out.name, "size": out.stat().st_size, "sha256": files.sha256(out)}


stand_ins[render]["video"] = video
for module, names in stand_ins.items():
    for name, value in names.items():
        assert hasattr(module, name) or module in (render, parcel), (module.__name__, name)
        setattr(module, name, value)

# ---- Power cuts and files that are held -----------------------------------------------------------------------------------------------------


class Cut(BaseException):
    """The PC is off: nothing after this happens, no clean-up either."""


class Power:
    root, left, half, dead, on, held, stuck, hits = None, None, False, False, False, {}, 0, 0
    written, lasting = set(), {}        # files by their number on the drive: those the add-on wrote, and how each was when it was written through

    def lose(self, theirs):
        """What a drive loses when the power goes off: a file that wasn't written through keeps its name and length, and holds zeros. In place of the
        progress, which is written all the time, there may be anything; .made may lose the lines at its end. `theirs`: what the user saved."""
        for path in Path(self.root).rglob("*"):
            if not path.is_file() or path.name == "log.txt" or path in theirs or (s := path.stat()).st_ino not in self.written or self.lasting.get(s.st_ino) == (s.st_size, s.st_mtime_ns):
                continue
            kept = min(self.lasting.get(s.st_ino, (0,))[0], s.st_size) if path.name == ".made" else 0
            os.chmod(path, 0o666)
            with real_open(path, "r+b") as f:
                f.seek(kept)
                f.write(bytes(s.st_size - kept))

    def about(self, path):
        try:
            path = os.fspath(path)
        except TypeError:
            return False
        return self.on and isinstance(path, str) and path.startswith(self.root) and not path.endswith("log.txt")

    def write(self):
        """A change on disk is about to happen. True: only half of it does."""
        if self.dead:
            raise Cut
        if self.left is not None:
            self.left -= 1
            if self.left < 0:
                self.dead = True
                if self.half:
                    return True
                raise Cut
        return False


power = Power()
real = {n: getattr(os, n) for n in ("replace", "rename", "unlink", "rmdir", "mkdir", "chmod", "utime")}


class Half:
    """A file the power goes off in the middle of."""

    def __init__(self, f):
        self.f = f

    def write(self, data):
        self.f.write(data[:len(data) // 2])
        self.f.close()
        raise Cut

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.f.close()
        raise Cut

    def __getattr__(self, name):
        return getattr(self.f, name)


def an_open(path, mode="r", *a, **k):
    if not power.about(path):
        return real_open(path, mode, *a, **k)
    if mode != "r+b" and any(c in mode for c in "wax+"):       # that one is only opened to write the file through
        half = power.write()
        f = real_open(path, mode, *a, **k)
        power.written.add(os.fstat(f.fileno()).st_ino)
        return Half(f) if half else f
    if power.dead:
        raise Cut
    if power.held.get(name := os.path.basename(path), 0) > 0:
        power.held[name] -= 1
        power.hits += 1
        raise PermissionError(13, "held", path)
    return real_open(path, mode, *a, **k)


def guarded(name):
    def call(path, *a, **k):
        if power.about(path):
            if name in ("rename", "replace") and power.stuck > 0:
                power.stuck -= 1
                power.hits += 1
                raise PermissionError(13, "held", path)
            if power.write():
                real[name](path, *a, **k)
                raise Cut
            if name == "replace" and os.path.basename(os.fspath(a[0] if a else k.get("dst", ""))) == "scene.blend":
                MEANWHILE.pop("scene", None)
        return real[name](path, *a, **k)
    return call


def fsync(handle, sync=os.fsync):
    sync(handle)
    s = os.fstat(handle)
    power.lasting[s.st_ino] = s.st_size, s.st_mtime_ns


for name in real:
    setattr(os, name, guarded(name))
os.fsync = fsync
io.open = builtins.open = an_open

# ---- One render folder and its user -----------------------------------------------------------------------------------------------------------


class Failure(Exception):
    pass


class World:
    """A render folder, the user's looks on this PC, and what the user made there: {place: bytes}."""

    def __init__(self, where, small_addon):
        self.top, self.root = where, where / "r"
        made_up_shot.write(self.root / "shot", frames=3)
        self.looks, self.local = where / "looks", where / "local.json"
        (self.looks / "mood").mkdir(parents=True)
        shutil.copyfile(small_addon / "presets/mood/night.json", self.looks / "mood/my-look.json")
        doc = json.loads((self.looks / "mood/my-look.json").read_text())
        (self.looks / "mood/my-look.json").write_text(json.dumps({**doc, "label": "My look"}))
        self.local.write_text(json.dumps({"made": "up", "presets": str(self.looks)}))
        self.addon, self.theirs, self.n, self.touched, self.passes, self.cut, self.jobs = small_addon, {}, 0, False, {}, False, 0
        self.trouble, self.at = False, None
        run.HERE = small_addon / "worker"
        getattr(files, "_OWN", {}).clear()
        OPEN.clear()
        NODES.clear()

    # What the user does

    def token(self):
        self.n += 1
        return f"mine{self.n:04}"

    def put(self, path, data):
        """The user writes a file: from here on it is theirs."""
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path.chmod(0o666)
        path.write_bytes(data)
        self.theirs[path] = data
        self.passes.pop(path, None)
        self.touched = True

    def drop(self, path):
        """The user deletes it."""
        if path.is_dir():
            for f in path.rglob("*"):
                f.chmod(0o777 if f.is_dir() else 0o666)
            shutil.rmtree(path)
        elif path.exists():
            path.chmod(0o666)
            path.unlink()
        for p in [p for p in self.theirs if p == path or path in p.parents]:
            del self.theirs[p]
        for p in [p for p in self.passes if p == path or path in p.parents]:
            del self.passes[p]
        self.touched = True

    def versions(self):
        return sorted(d for d in (self.root / "versions").glob("[0-9][0-9][0-9]-*") if d.is_dir()) if (self.root / "versions").is_dir() else []

    def one(self, have, r):
        """Which version: mostly the one that was worked with last, as people do."""
        at = next((v for v in have if v.name[:3] == self.at), None)
        v = at if at and r.random() < 0.6 else r.choice(have) if have else None
        self.at = v.name[:3] if v else None
        return v

    def user(self, what, r):
        v = self.one(self.versions(), r)
        root, word = self.root, self.token()
        if what == "settings" and v and (v / "settings.json").is_file():
            doc = json.loads((v / "settings.json").read_text(encoding="utf-8"))
            doc.setdefault("finish", {})["exposure"] = round(r.uniform(0.1, 1.9), 3)
            self.put(v / "settings.json", (json.dumps(doc) + " " * self.n).encode())
        elif what == "script" and v:
            self.put(v / "change.py", f"# {word}\ndef change(scene, shot, tools):\n    pass\n".encode())
        elif what in ("by hand", "node") and v and (v / "scene.blend").is_file() and (v / "scene.blend").stat().st_mode & 0o200:
            data = (v / "scene.blend").read_bytes()
            if data.startswith(b"BLENDER"):
                doc = {**json.loads(data[7:]), "hand": word}
                if what == "node":
                    doc["nodes"] = [r.choice(["//passes", "//../../passes", "//preview", "//frames", str(v / "passes")])]
                self.put(v / "scene.blend", scene_bytes(doc))
        elif what == "touch up" and v:
            there = sorted(p for p in v.rglob("*") if p.is_file() and p.suffix in (".png", ".mp4") and p.name[0] != "." and p.stat().st_mode & 0o200)
            if there:
                self.put(r.choice(there), word.encode())
        elif what == "an early picture" and v:
            self.put(v / "early.png", word.encode())        # its name is taken by the add-on's own for as long as a map is imported
        elif what == "a frame again" and v:
            # Its picture is deleted so that it is drawn once more, and maybe what a node wrote for it was worked on before.
            n = r.randint(1, 3)
            for p in sorted(v.rglob(f"p_*{n:04}.png"))[:1] if r.random() < 0.85 else ():
                self.put(p, word.encode())
            self.drop(v / f"frames/{n:06}.png")
        elif what == "add":
            places = ["", "base", "base/textures", "tools", "tools/worker", "tools/textures", "tools/presets/mood", "versions"]
            places += [f"versions/{v.name}{p}" for p in ("", "/preview", "/frames", "/preview/frames", "/passes")] if v else []
            where = root / r.choice(places)
            if where.is_dir():
                self.put(where / f"{word}{r.choice(['.png', '.blend', '.txt'])}", word.encode())
        elif what == "change a tool":
            there = sorted(p for p in [*(root / "tools").rglob("*"), root / "START_HERE.md"] if p.is_file() and not nobodys(p))
            if there:
                f = r.choice(there)
                self.put(f, f.read_bytes() + b"\n")
        elif what == "change the base":
            there = sorted(p for p in (root / "base").rglob("*") if p.is_file() and not nobodys(p))
            if there:
                f = r.choice(there)
                self.put(f, f.read_bytes() + word.encode())
        elif what == "delete":
            there = ["base", "base/info.json", "base/scene.blend", "base/textures", "tools", "START_HERE.md", ".made", "progress.json"]
            there += [f"versions/{v.name}{p}" for p in ("", "/frames", "/records", "/scene.json", "/scene.blend", "/preview", "/receipt.json", "/clip.mp4")] if v else []
            there = [p for p in there if (root / p).exists()]
            if there:
                self.drop(root / r.choice(there))
        elif what == "delete the look" and (self.looks / "mood/my-look.json").exists():
            (self.looks / "mood/my-look.json").unlink()
            there = root / "tools/presets/mood/my-look.json"
            if there.is_file():
                self.theirs[there] = there.read_bytes()        # the last one of it
                self.touched = True
        elif what == "an older Blender" and (root / "base/info.json").is_file():
            # As if another Blender had made it: written the way the add-on does, so nobody touched it.
            info = root / "base/info.json"
            if info not in self.theirs:
                try:
                    doc = {**json.loads(info.read_text(encoding="utf-8")), "blender": "4.5.1"}
                except ValueError:
                    return
                info.chmod(0o666)
                if hasattr(files, "own"):
                    files.own(root).write_json(info, doc)
                else:
                    files.write_json(info, doc)
        elif what == "Windows' own":
            for d in r.sample(sorted(p for p in root.rglob("*") if p.is_dir()), 1):
                (d / r.choice(["Thumbs.db", "desktop.ini", ".DS_Store"])).write_bytes(word.encode())      # and again with something else in it: nobody's

    # What the add-on does

    def command(self, what, r):
        v = self.one(self.versions(), r)
        v = v.name[:3] if v else None
        look_ = r.choice(["night", "golden-hour", "my-look", "fog"])
        if look_ == "my-look" and not (self.looks / "mood/my-look.json").exists():
            look_ = "night"
        local = ["--local", str(self.local)]
        root = str(self.root)
        if what == "button":
            return ["make", root, "--preset", look_, "--quality", "draft", *local, *(["--preview"] if r.random() < 0.5 else []),
                    *(["--anew"] if "--anew" in RUN and r.random() < 0.2 else [])], True
        if v is None:
            return None, False
        if what == "new":
            return ["new", root, *local, *r.choice([["--preset", look_], ["--from", v], *[["--from", v, "--copy-scene"]] * 2])], False
        if what in ("preview", "render"):
            return [what, root, v, *(local if r.random() < 0.8 else []), *(["--frames", "1-2"] if r.random() < 0.3 else [])], r.random() < 0.4
        if what == "pack":
            self.jobs += 1
            return ["pack", root, v, *local, "--job", str(self.top / f"job{self.jobs}")], False
        if what == "hand out":
            self.jobs += 1
            into = self.top / f"into{self.jobs}"
            into.mkdir()
            return [*(["pack", root, v] if r.random() < 0.7 else ["make", root, "--preset", look_, "--quality", "draft"]), *local, "--into", str(into),
                    "--way", "metal" if r.random() < 0.2 else "cuda"], True
        if what == "take in":
            out = [x.name[:3] for x in self.versions() if (files.if_whole(x / "scene.json") or {}).get("shared")]
            v = r.choice(out) if out and r.random() < 0.8 else v
            return ["collect", root, v, "--pictures", str(self.from_elsewhere(v, r))], True
        return ["check", root, *local], False

    def from_elsewhere(self, version, r):
        """What another computer drew of this version: some of its frames, in one of two ways, and now and then a damaged one."""
        self.jobs += 1
        source = self.top / f"from{self.jobs}"
        for kind_ in ("frames", "records"):
            (source / kind_).mkdir(parents=True)
        try:
            state = json.loads((next(v for v in self.versions() if v.name.startswith(version)) / "scene.json").read_text(encoding="utf-8"))
            w, h = state["size"]
        except (OSError, ValueError, KeyError):
            return source
        for f in r.sample([1, 2, 3], r.randint(1, 3)):
            chunk = lambda kind_, body: struct.pack(">I", len(body)) + kind_ + body + struct.pack(">I", zlib.crc32(kind_ + body))
            data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">II5B", w, h, 8, 2, 0, 0, 0)) + chunk(
                b"IDAT", zlib.compress((b"\0" + bytes([f, self.jobs % 256, 9]) * w) * h)) + chunk(b"IEND", b"")
            record = {"frame": f, "sha256": hashlib.sha256(data).hexdigest(), "frames_id": state["frames_id"], "drawing": share.drawing(), "drawn_with": r.choice("ab") * 64,
                      "way": state.get("way") if r.random() < 0.9 else r.choice(("cuda", "metal", None))}
            (source / f"frames/{f:06}.png").write_bytes(data[:-9] if r.random() < 0.1 else data)
            (source / f"records/{f:06}.json").write_text(json.dumps(record))
        return source

    def go(self, argv, button, cut=None, half=False, held=None, stuck=0, meanwhile=None):
        """One run of the add-on, as a process of its own. Returns its exit code, or None if the power went off."""
        getattr(files, "_OWN", {}).clear()
        os.environ.pop("SIGHTLINE_ADDON_RUN", None)
        if button:
            os.environ["SIGHTLINE_ADDON_RUN"] = "x"
        MEANWHILE.update(meanwhile or {})
        begun = dict(self.passes)
        power.written.clear(), power.lasting.clear()
        out, err, code = sys.stdout, sys.stderr, None
        power.root, power.left, power.half, power.dead, power.held, power.stuck, power.hits, power.on = str(self.root), cut, half, False, dict(held or {}), stuck, 0, True
        try:
            code = run.main(argv)
        except Cut:
            pass
        except SystemExit as error:
            code = error.code or 0
        except (OSError, files.Stop):
            if not power.hits:
                raise
            code = 1        # not even its progress could be written
        finally:
            power.on = False
            if sys.stdout is not out:
                sys.stdout.close()
            sys.stdout, sys.stderr = out, err
            DURING.clear()
            STOPS.clear()
            MEANWHILE.clear()
        if power.dead:
            power.lose(self.theirs)
            self.cut, code = True, None
            progress = self.root / "progress.json"
            if progress.is_file():          # that process is gone; here it would be this one
                with contextlib.suppress(ValueError):
                    progress.write_text(json.dumps({**json.loads(progress.read_text(encoding="utf-8")), "pid": 99_999_999}))      # of nobody; 1 always runs on a Mac
        self.trouble = self.trouble or power.dead or power.hits > 0
        self.follow(argv, begun, code)
        if code == 0 and argv[0] in ("make", "preview", "render") and not self.trouble:
            self.no_early(argv)
        return code

    def no_early(self, argv):
        """The real pictures are there, so the add-on's grey one is gone. The user's own stays: `check` sees to that."""
        have = self.versions()
        of = have[-1] if argv[0] == "make" or argv[2] == "latest" else next((v for v in have if v.name.startswith(argv[2])), None)
        if of and (of / "early.png").is_file() and of / "early.png" not in self.theirs:
            raise Failure(f"the early picture is still there after {argv[0]}")

    def follow(self, argv, begun, code):
        """What a scene's nodes wrote beside a version's frames stays as it is, whatever is done with other versions, and in a preview of its own."""
        have = self.versions()
        drawn = (have[-1] if argv[0] == "make" else next((v for v in have if argv[2] == "latest" and v == have[-1] or v.name.startswith(argv[2])), None)) \
            if have and argv[0] in ("make", "render") and "--preview" not in argv else None
        for p, (of, data) in begun.items():
            if p in self.passes and p not in self.theirs and (drawn is None or of != drawn.name) and not self.holds(data):
                raise Failure(f"the pass {p.name} of a finished version is gone after {'its preview' if drawn is None else 'another version was drawn'}")
        if argv[0] == "new" and "--copy-scene" in argv and code == 0:       # a copy of the user's work is the user's work
            parent = next(v for v in have if v.name.startswith(argv[argv.index("--from") + 1])) / "scene.blend"
            copy = have[-1] / "scene.blend"
            if parent in self.theirs and copy.read_bytes() == self.theirs[parent]:
                self.theirs[copy] = self.theirs[parent]
        if drawn is not None:
            self.passes = {p: x for p, x in self.passes.items() if x[0] != drawn.name}
            try:
                done = json.loads((drawn / "receipt.json").read_text(encoding="utf-8")).get("status") == "done"
            except (OSError, ValueError):
                done = False
            if done:
                others = {p for p in self.passes}
                self.passes.update({p: (drawn.name, content(p)) for p in self.root.rglob("p_*.png")
                                    if ".work" not in str(p) and "-kept-" not in str(p) and p not in self.theirs and p not in others})

    def holds(self, data):
        return any(p.is_file() and content(p) == data for p in self.root.rglob("p_*.png"))

    def message(self):
        try:
            return json.loads((self.root / "progress.json").read_text(encoding="utf-8"))["message"]
        except (OSError, ValueError, KeyError):
            return "?"

    # What has to be true

    def check(self, code):
        found = collections.defaultdict(list)
        for p in self.root.rglob("*"):
            if p.is_file():
                found[content(p)].append(p)
        for place, data in list(self.theirs.items()):
            if place.is_file() and content(place) == data:
                continue
            now_at = [p for p in found.get(data, []) if p not in self.theirs]
            if not now_at:
                name = place.relative_to(self.root).as_posix()
                word = data[data.find(b"mine"):][:8] if b"mine" in data else None
                still = word and any(word in d for d in found)
                raise Failure(f"{name} of the user's {'was changed' if still else 'is gone'}")
            del self.theirs[place]
            self.theirs[now_at[0]] = data
            if code is not None and "-kept-" in str(now_at[0].relative_to(self.root)) and code in (0, 2) and not self.trouble:
                kept = next(part for part in now_at[0].relative_to(self.root).parts if "-kept-" in part)
                if kept.rpartition(".")[0] not in self.message() and kept not in self.message() and " more." not in self.message():
                    raise Failure(f"nobody was told that {kept} was kept")
        for v in self.versions() if share else ():
            try:
                now, way = operator.itemgetter("frames_id", "way")(json.loads((v / "scene.json").read_text(encoding="utf-8")))
            except (OSError, ValueError, KeyError):
                continue
            there = share.have(v, 3, now).values()
            if len({share.drew(r) for r in there} - {None}) > 1:
                raise Failure("one version holds pictures from elsewhere that two kinds of code drew")
            if odd := {r.get("way") or render.way_of(r["device"]) for r in there} - {way}:
                raise Failure(f"a version drawn with {way} holds a picture drawn with {odd}")
        if not self.touched:
            kept = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*-kept-*")]
            if kept:
                raise Failure(f"nobody touched the folder, and there is {kept[0]}")

    def as_set(self, version):
        """Are the version's settings in its scene? Only for one made from them, after a run that ended well."""
        blend, values = version / "scene.blend", version / "settings.json"
        if not blend.is_file() or not values.is_file():
            return
        doc = json.loads(blend.read_bytes()[7:])
        if doc.get("hand"):
            return
        want = json.loads(values.read_text(encoding="utf-8")).get("finish", {}).get("exposure")
        has = json.loads(doc["values"]).get("finish", {}).get("exposure") if doc.get("values") else None
        if want != has:
            raise Failure("a setting that was changed isn't in the scene, though the run ended well")


USER = ["settings", "script", "by hand", "node", "touch up", "an early picture", "a frame again", "add", "change a tool", "change the base", "delete", "delete the look", "an older Blender", "Windows' own"]
ADDON = ["button"] * 3 + ["new", "new", "preview", "preview", "preview", "render", "render", "pack", "check"] + (["hand out", "take in", "take in"] if share else [])

NEXT = {"a frame again": "render", "settings": "preview", "script": "preview", "by hand": "preview", "node": "render"}      # what people mostly do then


def random_series(seed):
    r = random.Random(seed)
    calm = r.random() < 0.25         # nobody touches it: only runs, and what goes wrong with the PC
    habits = r.sample(USER, 3)       # a few things often find more than everything once
    start = r.choice(["finished", "by hand"]) if not calm and r.random() < 0.6 else None        # the rare orders all begin with one of these
    steps = [("start", r.randrange(10**6), {"with": start})] if start else [("button", r.randrange(10**6), {"during": r.choice(["settings", "script", "add", "an early picture"]), "stops": r.choice(["cancel", "error"])}
              if not calm and r.random() < 0.15 else {})]
    if start == "finished" and r.random() < 0.7:
        habits[0] = "a frame again"
    for _ in range(r.randint(2, 11)):
        if not calm and r.random() < 0.5:
            steps.append((r.choice(habits), r.randrange(10**6), {}))
            if r.random() < 0.5 and steps[-1][0] in NEXT:
                steps.append((NEXT[steps[-1][0]], r.randrange(10**6), {}))
            continue
        how, luck = {}, r.random()
        if not calm and r.random() < 0.2:       # a scene is there, and at once it is worked on in Blender
            steps.append((r.choice(["button", "preview"]), r.randrange(10**6), {"saves": "by hand", "after": r.randrange(6), "scene": True}))
            if r.random() < 0.5:
                steps += [("settings", r.randrange(10**6), {}), ("preview", r.randrange(10**6), {})]
            continue
        if not calm and r.random() < 0.3:
            steps.append((r.choice(ADDON), r.randrange(10**6), {"saves": r.choice(["by hand", "by hand", "node", "touch up", "add", "settings"]),
                                                                "after": int(r.choice([r.uniform(0, 12), r.uniform(0, 60), r.uniform(0, 200)]))}))
            continue
        if args.no_cuts:
            luck = 1
        if luck < 0.3:
            how = {"cut": int(r.choice([r.uniform(0, 12), r.uniform(0, 80), r.uniform(0, 250)])), "half": r.random() < 0.4}
        elif luck < 0.42:
            how = {"held": {r.choice([".made", "info.json", "scene.json", "settings.json", "version.json"]): r.choice([1, 2, 99])}}
        elif luck < 0.5:
            how = {"stuck": r.choice([1, 3, 9999])}
        elif luck < 0.65 and not calm:
            how = {"during": r.choice(["settings", "settings", "script", "add", "an early picture"]), **({"stops": r.choice(["cancel", "error"])} if r.random() < 0.3 else {})}
        steps.append((r.choice(ADDON), r.randrange(10**6), how))
        if steps[-1][0] == "hand out" and not how:
            steps += [("take in", r.randrange(10**6), {}) for _ in range(r.randint(0, 2))]
    return steps


def begin(w, how, r, tell):
    """A finished version whose scene writes passes, or one whose scene was made by hand."""
    local = ["--local", str(w.local)]
    for argv in (["make", str(w.root), "--preset", "night", "--quality", "draft", "--preview", *local], "node" if how == "finished" or r.random() < 0.3 else "by hand",
                 ["render" if how == "finished" else "preview", str(w.root), "001", *local]):
        if isinstance(argv, str):
            w.user(argv, r)
            continue
        code = w.go(argv, argv[0] == "make")
        w.check(code)
        if code:
            raise Failure(f"the start, {argv[0]}, ends with {w.message()[:160]}")
    if tell:
        tell(f"  a version is there: {how}, nodes {OPEN.get('nodes')}")


def play(steps, tell=None):
    """The series in a new folder. Raises Failure, with what went wrong."""
    with tempfile.TemporaryDirectory(prefix="series-", ignore_cleanup_errors=True) as t:
        KNOWN.clear()
        w = World(Path(t).resolve(), SMALL)
        for what, seed, how in steps:
            r = random.Random(seed)
            if what == "start":
                begin(w, how["with"], r, tell)
                continue
            if what in USER:
                w.user(what, r)
                if tell:
                    tell(f"  the user: {what}")
                continue
            argv, button = w.command(what, r)
            if argv is None:
                continue
            how = dict(how)
            asked, stops, saves, after = (how.pop(k, None) for k in ("during", "stops", "saves", "after"))
            placed = how.pop("scene", False)
            if saves:
                how["meanwhile"] = {"in": after, "scene": placed, "act": lambda: w.user(saves, r)}
            if stops:
                STOPS.append(stops)
            if asked:
                DURING.append(lambda: w.user(asked, r))
            code = w.go(argv, button, **how)
            if how.pop("meanwhile", None):
                asked = f"{saves} at moment {after}{' after a scene is there' if placed else ''}"
            if tell:
                tell(f"  {argv[0]} {' '.join(a for a in argv[2:] if not a.startswith(t) and a != '--local')}{' (button)' if button else ''} {how or ''}"
                     f"{f' and meanwhile {asked}' if asked else ''}{f', {stops}' if stops else ''}: {'power off' if code is None else code} {'' if code is None else w.message()[:150]}")
            w.check(code)
            if code == 1 and stops != "error" and not (how.get("held") or how.get("stuck")):
                raise Failure(f"it ended in an error: {w.message()[:160]}")
            if code == 0 and argv[0] in ("preview", "render") and not asked and not how:
                w.as_set(next(v for v in w.versions() if v.name.startswith(argv[2])))
        # Is there a way on? What was held isn't any more.
        w.trouble, untouched = False, not w.touched
        base = [["new", str(w.root), "--preset", "night", "--local", str(w.local)], ["preview", str(w.root), "latest", "--local", str(w.local)],
                ["render", str(w.root), "latest", "--local", str(w.local)]]
        if untouched:       # and every version there is can be finished
            base = [["render", str(w.root), v.name[:3], "--local", str(w.local)] for v in w.versions()] + base
        for argv in base:
            code = w.go(argv, False)
            if tell:
                tell(f"  at the end, {argv[0]} {argv[2]}: {code} {w.message()[:170]}")
            w.check(code)
            others = "can't draw with metal" in w.message()       # it has a Mac's pictures: only Macs go on with it
            if code != 0 and not (argv[2] != "latest" and ("Make a new version from it" in w.message() or others)):
                raise Failure(f"no way on after it: {argv[0]} ends with {w.message()[:200]}")
        for v in w.versions():      # a scene made by hand can always be gone on with, if only as a copy
            blend = v / "scene.blend"
            if blend in w.theirs and (v / "scene.json").is_file() and w.theirs[blend].startswith(b"BLENDER"):
                for argv in (["new", str(w.root), "--from", v.name[:3], "--copy-scene", "--local", str(w.local)], ["preview", str(w.root), "latest", "--local", str(w.local)]):
                    code = w.go(argv, False)
                    if tell:
                        tell(f"  the scene by hand, {argv[0]} {' '.join(argv[2:5])}: {code} {w.message()[:170]}")
                    w.check(code)
                    if code != 0:
                        raise Failure(f"no way on with a scene made by hand: {argv[0]} ends with {w.message()[:200]}")
                break


def nobodys(path):
    """Nobody writes in these: what a cut-off run left, and what Windows or a Mac puts there."""
    return path.suffix == ".part" or path.name in ("Thumbs.db", "desktop.ini", ".DS_Store")


def kind(error):
    """Two failures with the same words are the same find."""
    import re
    return re.sub(r"\d+|mine\w+", "", str(error))[:70] if isinstance(error, Failure) else f"{type(error).__name__}"


def fails(steps):
    try:
        play(steps)
    except Failure as error:
        return error
    return None


def shortest(steps, want):
    """Leave out steps, and what went wrong in them, as long as it still fails the same way."""
    n = 0
    while n < len(steps):
        less = steps[:n] + steps[n + 1:]
        if (e := fails(less)) and kind(e) == want:
            steps = less
            continue
        if steps[n][2] and steps[n][0] != "start":
            plain = [*steps[:n], (steps[n][0], steps[n][1], {}), *steps[n + 1:]]
            if (e := fails(plain)) and kind(e) == want:
                steps = plain
        n += 1
    return steps


def small_addon(to):
    """The add-on with few files, so that a run takes a moment."""
    for name in ("presets/mood/night.json", "presets/mood/golden-hour.json", "presets/mood/fog.json", "presets/camera/clean.json", "presets/material/game.json", "settings.json",
                 "worker.json", "pov/stored_light.py", "folder/START_HERE.md", "folder/run.cmd", "folder/run.ps1", "folder/run.sh"):
        (to / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(args.addon / name, to / name)
    (to / "worker").mkdir()
    (to / "worker/run.py").write_text("# the worker")
    (to / "textures").mkdir()
    (to / "textures/dust.png").write_bytes(b"dust")
    return to


with tempfile.TemporaryDirectory(prefix="small-addon-") as t:
    SMALL = small_addon(Path(t).resolve())
    if args.series:
        steps = json.loads(args.series)
        try:
            play(steps, print)
            print("random series: passed")
        except Failure as error:
            print(f"random series: FAILED, {error}")
            sys.exit(1)
        sys.exit(0)
    first = args.seed if args.seed >= 0 else random.SystemRandom().randrange(10**9)
    until, n, found = time.monotonic() + args.seconds, 0, {}
    while time.monotonic() < until and len(found) < args.finds:
        steps = random_series(first + n)
        if (error := fails(steps)) and kind(error) not in found:
            short = shortest(steps, kind(error))
            found[kind(error)] = short
            print(f"\nseed {first + n}: {fails(short) or error}\n--series '{json.dumps(short)}'")
            with contextlib.suppress(Failure):
                play(short, print)
            sys.stdout.flush()
        n += 1
    print(f"\nrandom series: {f'{len(found)} FAILED of' if found else 'passed,'} {n} series from seed {first}")
    sys.exit(1 if found else 0)
