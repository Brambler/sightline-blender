"""Plain Python: python tests/orders_test.py [--addon <another tree's addon>] [name…]

Orders of use that once lost something, told somebody something or led nowhere, one by one, with Blender's stand-in of random_series_test.py."""
import contextlib
import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
only = sys.argv[1:]
ADDON = Path(only.pop(only.index("--addon") + 1)) if "--addon" in only else HERE.parent / "addon"
only = [a for a in only if a != "--addon"]
stand_in = HERE / "random_series_test.py"
source = stand_in.read_text(encoding="utf-8")
sys.argv = [str(stand_in), "--parts", "1", "--addon", str(ADDON)]
exec(compile(source[:source.index("with tempfile.TemporaryDirectory(prefix=\"small-addon-\")")], str(stand_in), "exec"),
     G := {"__file__": str(stand_in), "__name__": "stand_in"})
files, folders, parcel, world, run, load, World = (G[n] for n in ("files", "folders", "parcel", "world", "run", "load", "World"))
SMALL = G["small_addon"](Path(tempfile.mkdtemp(prefix="small-addon-")).resolve())


class Use(World):
    """A render folder with 001, its scene made and previewed."""

    def __init__(self, where, *more):
        super().__init__(where, SMALL)
        self.more = more
        assert self("make", "--preset", "night", "--quality", "draft", "--preview", button=True) == 0, self.message()

    def __call__(self, what, *rest, button=False, local=True, more=True):
        return self.go([what, str(self.root), *rest, *(["--local", str(self.local)] if local else []), *(self.more if more else ())], button)

    def v(self, n):
        return next(v for v in self.versions() if v.name.startswith(f"{n:03}"))

    def saved(self, n=1, **what):
        """Changed in Blender and saved. Returns what is in the file then."""
        blend = self.v(n) / "scene.blend"
        doc = {**json.loads(blend.read_bytes()[7:]), **({"hand": "hours of work"} if not what else what)}
        blend.chmod(0o666)
        blend.write_bytes(G["scene_bytes"](doc))
        return blend.read_bytes()

    def setting(self, n, exposure):
        f = self.v(n) / "settings.json"
        f.write_text(json.dumps({**(d := json.loads(f.read_text())), "finish": {**d.get("finish", {}), "exposure": exposure}}))

    def has(self, data):
        return [p for p in self.root.rglob("*") if p.is_file() and p.read_bytes() == data]

    def read(self, path):
        return json.loads((self.root / path).read_text(encoding="utf-8"))

    def note(self, path, value):
        (self.root / path).chmod(0o666)
        (self.root / path).write_text(json.dumps(value), encoding="utf-8")


@contextlib.contextmanager
def when_opened(blend, act, time=1):
    """`act` right after the scene was opened, the `time`th time."""
    left = [time]

    def opened(path):
        load(path)
        if Path(path) == blend:
            left[0] -= 1
            if not left[0]:
                act()
    was = [(m, m.open_scene) for m in (files, folders, parcel, world)]
    for m, _ in was:
        m.open_scene = opened
    try:
        yield
    finally:
        for m, f in was:
            m.open_scene = f


def test_names_from_outside(t):
    """No name in a received folder is asked for on another computer or outside the folder."""
    w, asked = Use(t), []
    names = r"\\pc.example\share\x.png", "//pc.example/share/x.png", "../../x.png", "C:/x.png", "C:x.png", "/x.png", "textures/../../x", "a:b", "", ".", "nul", None
    good = w.read("base/info.json")
    w("render", "001")
    receipt = w.read(f"versions/{w.v(1).name}/receipt.json")
    was = {n: getattr(Path, n) for n in ("is_file", "stat", "exists", "open")}

    def spy(name):
        def call(self, *a, **k):
            if str(self).startswith("\\\\") or not (Path(os.path.normpath(self)).is_relative_to(t) or Path(self).is_relative_to(SMALL) or Path(self).is_relative_to(HERE.parent)
                                                   or Path(self).is_relative_to(ADDON) or "lib" in str(self).lower()):
                asked.append(str(self))
                raise OSError("asked")
            return was[name](self, *a, **k)
        return call
    for n in was:
        setattr(Path, n, spy(n))
    try:
        for name in names:
            if name is not None:
                w.note("base/info.json", {**good, "textures": {**good["textures"], name: {"size": 1, "sha256": "0" * 64}}})
                assert world.info_of(w.root / "base") is None, name
                w("check")
                w.note("base/info.json", {**good, "shot": {name: "0" * 64}})
                assert world.info_of(w.root / "base") is None, name
            w.note("base/info.json", good)
            w.note(f"versions/{w.v(1).name}/receipt.json", {**receipt, "video": {"file": name, "sha256": "0" * 64}})
            assert w("check") == 2 or "wrong" in w.message() or "problem" in w.message(), (name, w.message())
        w.note("base/info.json", {**good, "textures": {**good["textures"], names[0]: {"size": 1, "sha256": "0" * 64}}})
        assert w("make", "--preset", "fog", "--quality", "draft", "--preview", button=True) == 0, w.message()
    finally:
        for n, f in was.items():
            setattr(Path, n, f)
    assert not asked, asked
    assert world.info_of(w.root / "base") and files.plain_name("textures/a b/wall_01.png")


def test_saved_while_it_opens(t):
    """The user saves the scene the add-on has just made, while the add-on opens it: it is theirs from then on."""
    w = Use(t)
    w.setting(1, 0.5)
    hand = []
    with when_opened(w.v(1) / "scene.blend", lambda: hand.append(w.saved())):
        assert w("preview", "001", button=True) == 2 and "saved again just now" in w.message(), w.message()
    assert w("preview", "001", button=True) == 0, w.message()          # it is gone on with
    assert w.read(f"versions/{w.v(1).name}/scene.json")["by_hand"] is True and w.has(hand[0])
    w.setting(1, 0.6)
    assert w("preview", "001", button=True) == 2 and "Your scene is safe" in w.message() and w.has(hand[0])


def test_saved_while_an_old_one_opens(t):
    """The same with a scene that needn't be made again: its pictures would be written down as the add-on's scene's."""
    w = Use(t)
    with when_opened(w.v(1) / "scene.blend", w.saved):
        assert w("render", "001") == 2 and "saved again just now" in w.message(), w.message()
    assert not any((w.v(1) / "frames").glob("*.png")) and w("render", "001") == 0, w.message()


def packed_meanwhile(w, t):
    assert w("pack", "001", "--job", str(t / "job")) == 2 and "saved again just now" in w.message(), w.message()
    assert not any(b"Some One" in p.read_bytes() for p in (t / "job").rglob("*") if p.is_file()), "it went along"
    assert w("preview", "001") == 0 and w("pack", "001", "--job", str(t / "job")) == 0, w.message()       # and that was right: start it once more


def test_saved_while_packed(t):
    """What is saved while a job is packed doesn't go along: nobody took the user's name out of it."""
    for time in (1, 2):         # opened by the run, and then to be packed
        (t / str(time)).mkdir()
        w = Use(t / str(time))
        with when_opened(w.v(1) / "scene.blend", lambda: w.saved(hand="C:/Users/Some One/x"), time):
            packed_meanwhile(w, t / str(time))


def test_saved_before_it_is_copied(t):
    """The same, after it was compared and right before it is copied into the job."""
    w, was, left = Use(t), shutil.copyfile, [1]

    def copied(source, to, **k):
        if left and Path(source) == w.v(1) / "scene.blend":
            left.pop()
            w.saved(hand="C:/Users/Some One/x")
        return was(source, to, **k)
    shutil.copyfile = copied
    try:
        packed_meanwhile(w, t)
    finally:
        shutil.copyfile = was


def test_saved_while_cleared(t):
    """A picture touched up in preview/ after it was looked at and before the folder is cleared."""
    w = Use(t)
    preview = w.v(1) / "preview"
    there = sorted(p for p in preview.rglob("*") if p.is_file())
    own, was = files.Own(w.root), files.Own.whole_folder

    def looked(self, *a, **k):
        whole = was(self, *a, **k)
        there[-1].write_bytes(b"touched up")
        return whole
    files.Own.whole_folder = looked
    try:
        assert own.clear(preview) is not None and w.has(b"touched up")
    finally:
        files.Own.whole_folder = was


def test_passes_stay(t):
    """Wherever a scene's node points, a copy of it doesn't replace what the finished version wrote."""
    for n, to in enumerate(("//../../passes", "//passes", "{own}", "//../../", "//../001-night/passes", "//../../base")):
        w = Use(t / str(n))
        w.saved(hand="h", nodes=[to.replace("{own}", str(w.v(1) / "passes"))])
        assert w("render", "001") == 0, w.message()
        had = {p: p.read_bytes() for p in w.root.rglob("p_*.png")}
        assert len(had) == 3 and all(p.is_relative_to(w.v(1) / "passes") for p in had), (to, sorted(had))
        assert w("new", "--from", "001", "--copy-scene") == 0, w.message()
        w.saved(2, hand="h2")
        assert w("render", "002") == 0 and all(p.read_bytes() == d for p, d in had.items()), (to, w.message())
        assert len(list(w.v(2).rglob("p_*.png"))) == 3


def test_two_nodes_moved(t):
    """Two nodes that both point elsewhere, at folders of one name, don't share the new one."""
    w = Use(t)
    w.saved(hand="h", nodes=["//../../a/out", "//../../b/out"])
    assert w("render", "001") == 0 and len(list(w.v(1).rglob("p_*.png"))) == 6, w.message()


def test_a_moved_node_beside_one_of_its_own(t):
    """One node writes into the version's own passes/out, and one that points elsewhere, at a folder called out, comes to it: both keep their files."""
    for n, nodes in enumerate((["//passes/out", "//../../a/out"], ["//../../a/OUT", "//passes/out"])):
        (t / str(n)).mkdir()
        w = Use(t / str(n))
        w.saved(hand="h", nodes=nodes)
        assert w("render", "001") == 0 and len(list(w.v(1).rglob("p_*.png"))) == 6, (nodes, w.message())


def test_two_looks_of_one_name(t):
    """A look of the user's that came with the folder isn't replaced by another one of its name on this PC."""
    w = Use(t)
    assert w("make", "--preset", "my-look", "--quality", "draft", "--preview", button=True) == 0, w.message()
    here, there = w.looks / "mood/my-look.json", w.root / "tools/presets/mood/my-look.json"
    had, doc = there.read_bytes(), json.loads(here.read_text())
    for n in (1, 2, 2):
        here.write_text(json.dumps({**doc, "label": f"Another of this name {n}"}))
        assert w("preview", "002", button=True) == 0 and w.has(had) and there.read_bytes() == here.read_bytes()
    assert len(list((w.root / "tools").glob("presets-mood-my-look-kept-*.json"))) == 2


def test_info_lost(t):
    """Only base/info.json is gone, and a scene made by hand: that one is drawn, and it says so."""
    w = Use(t)
    w.saved()
    assert w("preview", "001") == 0
    (w.root / "base/info.json").chmod(0o666)
    (w.root / "base/info.json").unlink()
    for what in ("preview", "render"):
        assert w(what, "001") == 0, w.message()


def test_older_scene_note(t):
    """A folder from before scene.json told which settings a scene has: a copy doesn't claim settings that aren't in it."""
    w = Use(t)
    about = w.read(f"versions/{w.v(1).name}/scene.json")
    w.note(f"versions/{w.v(1).name}/scene.json", {k: v for k, v in about.items() if k != "chosen"})
    assert w("new", "--from", "001", "--copy-scene") == 0, w.message()          # unchanged: nothing against it
    w.setting(1, 0.77)
    assert w("new", "--from", "001", "--copy-scene") == 2 and "Preview it first" in w.message(), w.message()


def test_copy_without_its_note(t):
    """scene.json is lost: a copy is still a way on, and is the user's work."""
    w = Use(t)
    had = w.saved()
    (w.v(1) / "scene.json").unlink()
    assert w("new", "--from", "001", "--copy-scene") == 0, w.message()
    assert w("preview", "002") == 0 and (w.v(2) / "scene.blend").read_bytes() == had, w.message()
    w.setting(2, 0.5)
    assert w("preview", "002") == 2 and "Your scene is safe" in w.message()


def test_clip_open(t):
    """The clip is open in a player: that is no error of the add-on's, and afterwards it goes on."""
    w = Use(t)
    assert w("render", "001") == 0
    (w.v(1) / "records/000002.json").unlink()
    if os.name == "nt":
        with G["real_open"](w.v(1) / "clip.mp4", "rb"):
            assert w("render", "001") == 2 and "another program has it open" in w.message(), w.message()
    assert w("render", "001") == 0, w.message()


def test_frames_then_by_hand(t):
    """Frames begun, then the scene saved by hand: what is said leads to a copy with that work in it."""
    w = Use(t)
    assert w("render", "001", "--frames", "1-2") == 0
    had = w.saved()
    assert w("render", "001") == 2 and "makes a copy of your scene" in w.message() and "--" not in w.message(), w.message()
    assert w("new", "--from", "001", "--copy-scene") == 0 and w("render", "002") == 0 and (w.v(2) / "scene.blend").read_bytes() == had, w.message()


def test_dropped_look(t):
    """A look an update dropped, with a setting that is gone: the folder's own tools still work."""
    w = Use(t)
    old = json.loads((SMALL / "presets/mood/night.json").read_text(encoding="utf-8"))
    old["settings"].setdefault("light", {})["gone_setting"] = 1
    files.Own(w.root).write_json(w.root / "tools/presets/mood/old.json", old)
    assert w("preview", "001", button=True) == 0, w.message()
    run.HERE = w.root / "tools/worker"
    try:
        assert w("preview", "001", local=False) == 0, w.message()
    finally:
        run.HERE = SMALL / "worker"


def test_player_view_lost_a_picture(t):
    """A player's view with a base picture gone and its recording gone too: Sightline is told that it needs a new one."""
    shot = t / "r/shot/shot.json"
    was = G["made_up_shot"].write

    def player(to, **k):
        was(to, **k)
        (to / "shot.json").write_text(json.dumps({**json.loads((to / "shot.json").read_text()), "kind": "pov"}))
    G["made_up_shot"].write = player
    recording = t / "recording"
    recording.mkdir()
    try:
        w = Use(t, "--recording", str(recording))
    finally:
        G["made_up_shot"].write = was
    assert json.loads(shot.read_text())["kind"] == "pov"
    (w.root / "base/textures/wall.png").chmod(0o666)
    (w.root / "base/textures/wall.png").unlink()
    assert w("make", "--preset", "fog", "--quality", "draft", "--preview", button=True, more=False) == 2
    assert w.read("progress.json").get("needs_recording") is True and "Render it from Sightline again" in w.message(), w.message()


failed = 0
for name, test in [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and (not only or any(o in n for o in only))]:
    where = Path(tempfile.mkdtemp(prefix="orders-")).resolve()
    try:
        test(where)
        print("ok", name)
    except Exception as error:
        failed += 1
        last = traceback.extract_tb(error.__traceback__)
        print("FAILS", name, next((f"line {f.lineno}" for f in last if f.filename == __file__ or f.filename.endswith("orders_test.py")), ""), type(error).__name__, str(error)[:300])
    finally:
        for f in where.rglob("*"):
            G["real"]["chmod"](f, 0o777)
        shutil.rmtree(where, ignore_errors=True)
shutil.rmtree(SMALL, ignore_errors=True)
print(f"orders: {f'{failed} FAILED' if failed else 'passed'}")
sys.exit(1 if failed else 0)
