"""Plain Python: python tests/orders_test.py [--addon <another tree's addon>] [name…]

Orders of use that once lost something, told somebody something or led nowhere, one by one, with Blender's stand-in of random_series_test.py."""
import ast
import contextlib
import errno
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path
from unittest import mock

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


def test_a_version_that_is_a_link_clears_nothing_outside(t):
    """What a stopped job left is cleared in every version, so one that leads elsewhere has to be refused before that."""
    w, outside = Use(t), t / "outside"
    (outside / ".work-mine").mkdir(parents=True)
    (outside / ".work-mine/hours.txt").write_text("hours of work")
    link = w.root / "versions/002-elsewhere"
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(outside), str(link))
    else:
        link.symlink_to(outside, target_is_directory=True)
    try:
        assert "is a link that leads somewhere else" in str(w("render", "001")), w.message()
        assert (outside / ".work-mine/hours.txt").read_text() == "hours of work"
    finally:
        os.rmdir(link) if os.name == "nt" else link.unlink()


def test_an_early_picture_of_the_users(t):
    """Put there while the map is imported, and before it: it is never the add-on's to clear or to write over."""
    w = Use(t)
    G["DURING"].append(lambda: w.put(w.v(2) / "early.png", b"mine0001"))
    w.drop(w.root / "base")
    assert w("make", "--preset", "fog", "--quality", "draft", "--preview", button=True) == 0, w.message()
    w.check(0)
    assert (w.v(2) / "early.png").read_bytes() == b"mine0001"
    assert w("new", "--preset", "golden-hour") == 0, w.message()
    w.put(w.v(3) / "early.png", b"mine0002")
    w.drop(w.root / "base")
    assert w("preview", "003") == 0, w.message()
    w.check(0)
    assert [p.name for p in w.has(b"mine0002")] == ["early-kept-1.png"] and "early-kept-1.png" in w.message(), w.message()
    assert not (w.v(3) / "early.png").exists()


def kinds(w, n=1):
    """What drew each picture that counts, and the clip's way."""
    v = w.v(n)
    state = w.read(f"versions/{v.name}/scene.json")
    done = [folders.render.is_done(v, f, state["frames_id"]) for f in range(1, 4)]
    return [r and folders.render.way_of(r["device"]) for r in done], state.get("way")


def test_one_clip_one_kind_of_card(t):
    """Begun with OptiX, it goes on with OptiX, whatever is chosen on its own by then. Where that can't be, it says so and draws nothing."""
    card = G["CARD"]
    w = Use(t)
    with mock.patch.dict(card, finished="optix"):
        assert w("render", "001", "--frames", "1") == 0 and kinds(w) == (["optix", None, None], "optix"), (w.message(), kinds(w))
    with mock.patch.dict(card, finished="cuda", there=("cuda",)):
        assert w("render", "001") == 2 and "can't draw with optix" in w.message() and kinds(w)[0] == ["optix", None, None], w.message()
    with mock.patch.dict(card, finished="optix", breaks=("optix",)):
        assert w("render", "001") == 2 and "couldn't start" in w.message() and kinds(w) == (["optix", None, None], "optix"), (w.message(), kinds(w))
    with mock.patch.dict(card, finished="cuda"):
        assert w("render", "001") == 0 and kinds(w) == (["optix"] * 3, "optix"), w.message()
        assert "Optix" in w.read(f"versions/{w.v(1).name}/receipt.json")["details"]["device"]
    with mock.patch.dict(card, there=()):       # nothing left to draw: no card is needed
        assert w("render", "001") == 0 and kinds(w) == (["optix"] * 3, "optix"), w.message()


def test_back_to_cuda_when_optix_cant_start(t):
    """Also for a preview. The clip is CUDA's from its first picture on."""
    w = Use(t)
    with mock.patch.dict(G["CARD"], finished="optix", breaks=("optix",)):
        assert w("render", "001", "--frames", "1") == 0 and kinds(w) == (["cuda", None, None], "cuda"), (w.message(), kinds(w))
    with mock.patch.dict(G["CARD"], finished="optix"):
        assert w("render", "001") == 0 and kinds(w) == (["cuda"] * 3, "cuda"), w.message()
        assert "Cuda" in w.read(f"versions/{w.v(1).name}/receipt.json")["details"]["device"]
    with mock.patch.dict(G["CARD"], finished="optix", breaks=("optix",)):
        assert w("make", "--preset", "fog", "--quality", "draft", "--preview", button=True) == 0, w.message()
    with mock.patch.dict(G["CARD"], finished="optix", breaks=("optix", "cuda")):
        assert w("render", "002", "--frames", "1") != 0 and kinds(w, 2)[0] == [None] * 3, w.message()


def test_a_job_folder_is_one_kind_of_card(t):
    """`pack --job`, by hand: never begun with OptiX and gone on with CUDA, and what comes back stays."""
    w, card = Use(t), G["CARD"]
    out = lambda n: ("--job", str(t / f"job-{n}"))
    with mock.patch.dict(card, finished="optix"):
        assert w("pack", "001", *out(1)) == 0 and kinds(w)[1] == "cuda", (w.message(), kinds(w))
        assert w("render", "001", "--frames", "1") == 0 and kinds(w) == (["cuda", None, None], "cuda"), "it turned to OptiX while others drew it"
        assert w("make", "--preset", "fog", "--quality", "draft", "--preview", button=True) == 0, w.message()
        assert w("render", "002", "--frames", "1") == 0 and kinds(w, 2)[1] == "optix"
        assert w("pack", "002", *out(2)) == 2 and "begun with NVIDIA's OptiX" in w.message() and not (t / "job-2").exists(), w.message()


def test_a_preview_without_optix(t):
    """The pictures that measure the time fall back as well, and a version begun with OptiX can still be looked at."""
    w, card = Use(t), G["CARD"]
    with mock.patch.dict(card, finished="optix"):
        assert w("render", "001", "--frames", "1") == 0 and kinds(w)[1] == "optix"
        for less in (dict(breaks=("optix",)), dict(there=("cuda",), finished="cuda")):
            with mock.patch.dict(card, **less):
                assert w("preview", "001") == 0, w.message()
                assert kinds(w) == (["optix", None, None], "optix"), kinds(w)


def test_what_an_update_does_is_told(t):
    """A clip that starts again says why, until it is whole. A player's view imported before the see-through figure was put right says that."""
    w, card = Use(t), G["CARD"]
    note = lambda: w.read(f"versions/{w.v(1).name}/receipt.json")["note"]
    with mock.patch.dict(card, finished="cuda"):
        assert w("render", "001", "--frames", "1,2") == 0 and "again" not in note(), note()
        state = w.v(1) / "scene.json"
        said = json.loads(state.read_text(encoding="utf-8"))
        for f in (1, 2):        # as an older version of the add-on would have written them
            r = w.v(1) / f"records/{f:06}.json"
            r.write_text(json.dumps({**json.loads(r.read_text(encoding="utf-8")), "recipe": "older"}), encoding="utf-8")
        state.write_text(json.dumps({**said, "frames_id": "older"}), encoding="utf-8")
        assert w("render", "001", "--frames", "1") == 0 and note().startswith("2 pictures from before an update"), note()
        assert w("new", "--from", "001", "--copy-scene") == 0 and "again" not in w.read(f"versions/{w.v(2).name}/receipt.json")["note"]
        assert "again" not in w.read(f"versions/{w.v(2).name}/scene.json")
        assert w("render", "001") == 0 and "again" not in note(), note()
        assert w("preview", "001") == 0 and "again" not in note(), note()
    folder = types.SimpleNamespace(root=w.root, shot_doc={"kills": [{"frame": 2}]})
    say = lambda base, view=True, about="": (mock.patch.object(folders.world, "info_of", lambda _: base).__enter__(),
                                             mock.patch.object(folders.pov, "wanted", lambda _: view).__enter__(), folders.Folder.note_of(folder, {"note": about}))[2]
    with mock.patch.object(folders.world, "info_of", folders.world.info_of), mock.patch.object(folders.pov, "wanted", folders.pov.wanted):
        old, new = {"notes": ["Dark."]}, {"notes": ["Dark."], "parted": True}
        assert say(old) == "Dark. " + folders.BEFORE_033 and say(new) == say(old, view=False) == "Dark." and say(None) == ""
        assert len(say(old, about="x" * 400)) <= 300 and say(old, about="x" * 400).endswith(folders.BEFORE_033)
        assert len(folders.Folder.note_of(folder, {"note": ""}, 1000)) <= 300, "Sightline keeps 300 characters"
        for long in range(0, 300, 7):       # no scraps of what was there first
            said = say(old, about="word " * (long // 5)).removesuffix(folders.BEFORE_033).strip()
            assert said == "" or said.endswith("Dark.") or len(said) > 30, said
        folder.shot_doc = {"kills": []}
        assert say(old) == "Dark."


def test_one_name_one_thing(where):
    """A text once took the name of the pattern `see_through` asks: every change.py that wanted solid ground stopped."""
    names = ("ch2_blend_asphalt_gravel_grass_001", "grass_tall_a", "sheet_glass", "decal_dirt", "brick_wall")
    assert [folders.see_through(n) for n in names] == [False, True, True, True, False]
    for path in sorted((ADDON / "worker").rglob("*.py")):
        seen = set()
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            targets = node.targets if isinstance(node, ast.Assign) else ()
            bound = [n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]
            bound += [node.name] if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else []
            twice = seen & set(bound)
            assert not twice, (path.name, twice)
            seen.update(bound)


def itself():
    """render.py without the stand-in's own use_gpu."""
    spec = importlib.util.spec_from_file_location("sightline_blender.render_itself", ADDON / "worker/sightline_blender/render.py")
    spec.loader.exec_module(module := importlib.util.module_from_spec(spec))
    return module


def pc(render, *kinds_, card="auto", parted=1):
    Item, has = types.SimpleNamespace, {"sightline_card": card, "sightline_parted": parted}
    scene = Item(cycles=Item(denoising_use_gpu=True, device=""), render=Item(engine="CYCLES"), get=lambda name, other=None: has.get(name, other))
    devices = [Item(type=k, name="card", use=False) for k in kinds_] + [Item(type="CPU", name="processor", use=True)]
    prefs = Item(compute_device_type="", refresh_devices=lambda: None, devices=devices)
    render.bpy = Item(context=Item(scene=scene, preferences=Item(addons={"cycles": Item(preferences=prefs)})), data=Item(scenes=[scene]))
    return render


def test_which_card(t):
    r = itself()
    way = lambda *here, card="auto", parted=1, **k: r.way_of(pc(r, *here, card=card, parted=parted).use_gpu(**k))
    both = ("OPTIX", "CUDA")
    for auto in (False, True):
        r.AUTO_OPTIX = auto
        assert way(*both) == ("optix" if auto else "cuda") and way(*both, parted=None) == "cuda" and way(*both, preview=True) == "optix"
        assert way(*both, card="cuda", preview=True) == "cuda" and way(*both, card="optix", parted=None) == "optix"
        assert way("CUDA", card="optix") == "cuda" and way("METAL") == "metal" and way() == "cpu"
        assert way(*both, way="cuda", card="optix") == "cuda" and way(*both, way="optix", card="cuda") == "optix" and way(*both, way="cpu") == "cpu"
    for here, wanted in ((("CUDA",), "optix"), (("METAL",), "cuda"), ((), "metal")):
        try:
            way(*here, way=wanted)
        except files.CardFailed as error:
            assert r.NAMES[wanted] in str(error) and r.NAMES[wanted] in error.short and len(error.short) < 100
        else:
            raise AssertionError((here, wanted))
    # With Eevee it is the card's maker, so that a Mac and this PC don't share a clip there either.
    r.bpy.context.scene.render.engine = "BLENDER_EEVEE"
    for card, kind in (("NVIDIA GeForce RTX 3060/PCIe/SSE2", "cuda"), ("Apple M2 Pro", "metal"), ("AMD Radeon RX 7800 XT", "hip"), ("unknown", "eevee")):
        r.eevee_card = lambda: f"{card} (Eevee)"
        assert r.way_of(r.use_gpu()) == r.way_of(r.use_gpu(way=kind)) == kind
        try:
            r.use_gpu(way="metal" if kind == "cuda" else "cuda")
        except files.CardFailed:
            pass
        else:
            raise AssertionError(card)
    for system, says in (("win32", "with a Mac chosen"), ("darwin", "graphics driver")):
        with mock.patch.object(r.sys, "platform", system):
            assert says in str(r.cant("metal")) and len(str(r.cant("metal"))) < 300 and "Metal" in r.cant("metal").short
    # Where the system doesn't name the card, Cycles knows it.
    r, card = itself(), None
    named = types.SimpleNamespace(init=lambda: None, platform=types.SimpleNamespace(renderer_get=lambda: card))
    with mock.patch.dict(sys.modules, gpu=named):
        for card, system, here, kind in ((None, "win32", ("CUDA", "OPTIX"), "cuda"), ("Quiet Card", "linux", ("CUDA",), "cuda"), (None, "darwin", ("METAL",), "metal"),
                                         (None, "linux", (), "eevee"), ("Apple M4", "darwin", ("METAL",), "metal"), ("NVIDIA GeForce RTX 3060/PCIe/SSE2", "linux", (), "cuda")):
            pc(r, *here).bpy.context.scene.render.engine = "BLENDER_EEVEE"
            with mock.patch.object(r.sys, "platform", system):
                assert r.way_of(r.use_gpu()) == kind, (card, system, here, r.use_gpu())


def test_getting_the_card_ready_is_told(t):
    r = itself()
    told, state, heard = [], {"message": "Rendering"}, []
    job = types.SimpleNamespace(state=state, tell=lambda message: (told.append(message), state.update(message=message)))
    r.bpy = types.SimpleNamespace(app=types.SimpleNamespace(handlers=types.SimpleNamespace(render_stats=heard)))
    r.Preparing.AFTER = 0.05
    with r.Preparing(job):
        heard[0]("Mem: 1M | Loading render kernels (may take a few minutes the first time)")
        heard[0]("Sample 1/16")     # at once: they were ready
        time.sleep(0.1)
        assert not told
        for _ in range(3):
            heard[0]("Loading render kernels (may take a few minutes the first time)")
        time.sleep(0.2)
        assert told == [r.Preparing.SAYS]
        heard[0]("Sample 1/16")
        assert told == [r.Preparing.SAYS, "Rendering"]
        heard[0]("Loading render kernels")
        time.sleep(0.2)
    assert told == [r.Preparing.SAYS, "Rendering"] * 2 and not heard


def test_noise_on_a_macs_processor(t):
    """Both scenes of a player's view, on a Mac only."""
    spec = importlib.util.spec_from_file_location("sightline_blender.render_itself", ADDON / "worker/sightline_blender/render.py")
    spec.loader.exec_module(itself := importlib.util.module_from_spec(spec))        # the stand-in has a use_gpu of its own
    Item = types.SimpleNamespace
    for here, wanted in (("METAL", False), ("CUDA", True), ("OPTIX", True), ("HIP", True), (None, True)):
        scenes = [Item(cycles=Item(denoising_use_gpu=True, device=""), render=Item(engine="CYCLES"), get=lambda _, other=None: other) for _ in range(2)]
        card = Item(type=here, name="card", use=False)
        prefs = Item(compute_device_type="", refresh_devices=lambda: None, devices=[card, Item(type="CPU", name="processor", use=True)])
        itself.bpy = Item(context=Item(scene=scenes[0], preferences=Item(addons={"cycles": Item(preferences=prefs)})), data=Item(scenes=scenes))
        name = itself.use_gpu()
        assert [s.cycles.denoising_use_gpu for s in scenes] == [wanted] * 2 and scenes[0].cycles.device == ("GPU" if here else "CPU"), (here, name)


def test_fetched_again_after_an_update(t):
    """What is fetched from the game for repairs and hits is kept by its sources: after an update of CS2 or of the tool it comes anew."""
    game, tool = t / "game" / "csgo", t / "reader.exe"
    (game / "maps").mkdir(parents=True)
    pak, first, second = game / "pak01_dir.vpk", game / "maps" / "de_a.vpk", game / "maps" / "de_b.vpk"
    for f in (pak, first, second, tool):
        f.write_bytes(b"one")
        os.utime(f, (1_000_000_000,) * 2)
    local = {"game": str(game), "cache": str(t / "cache"), "source2viewer": str(tool)}
    was = world.fetched(local, "de_a")
    assert was == world.fetched(local, "de_a") and all(Path(p).parent == t / "cache" for p in was.values()) and len(set(was.values())) == 2
    other = world.fetched(local, "de_b")
    assert other["map_fixes"] != was["map_fixes"] and other["impacts"] == was["impacts"]
    for changed, what in ((first, {"map_fixes"}), (pak, {"map_fixes", "impacts"}), (tool, {"map_fixes", "impacts"})):
        os.utime(changed, (1_100_000_000,) * 2)         # as long as before, only newer
        now = world.fetched(local, "de_a")
        assert {k for k in now if now[k] != was[k]} == what, changed.name
        was = now
    pak.unlink()        # in the middle of an update; the import then says itself what is missing
    assert world.fetched(local, "de_a") != was
    for f in ADDON.rglob("*.py"):       # nobody goes round it
        assert not any(w in f.read_text(encoding="utf-8") for w in ("'map-fixes'", '"map-fixes"', "'impacts')", '"impacts")')), f.name


def test_no_blur_of_the_picture_before(t):
    """Blender's kept data goes off for finished pictures with blur, in whatever order and however few at a time they are asked for."""
    spec = importlib.util.spec_from_file_location("sightline_blender.render_itself", ADDON / "worker/sightline_blender/render.py")
    spec.loader.exec_module(itself := importlib.util.module_from_spec(spec))

    class Enough(Exception):
        pass

    class Out:
        def __truediv__(self, _):
            raise Enough
    itself.steady = lambda scene: None
    class Scene(dict):
        pass
    for engine, blur, quick, said, samples, kept in (
            ("CYCLES", True, False, {}, 8, False), ("CYCLES", True, True, {}, 48, True), ("CYCLES", False, False, {}, 48, True),
            ("BLENDER_EEVEE", True, False, {}, 48, True), ("CYCLES", True, False, {"sightline_rough": False}, 8, False),
            ("CYCLES", True, False, {"sightline_rough": True}, 8, True),        # a draft
            ("CYCLES", True, False, {"sightline_rough": True}, 64, False)):     # a draft somebody made finer in Blender
        r = types.SimpleNamespace(engine=engine, use_motion_blur=blur, use_persistent_data=True)
        scene = Scene(said)
        scene.render, scene.cycles = r, types.SimpleNamespace(samples=samples)
        itself.bpy = types.SimpleNamespace(context=types.SimpleNamespace(scene=scene))
        with contextlib.suppress(Enough):
            itself.render(Out(), [86], [], "", None, "", **({"quick": True} if quick else {}))
        assert r.use_persistent_data is kept, (engine, blur, quick, said, samples)
    for q in json.loads((ADDON / "settings.json").read_text(encoding="utf-8"))["qualities"]:
        s = {"samples": 48, "scale": 100, **q["settings"]["quality"]}
        assert (s["scale"] <= 50 and s["samples"] <= 8) is (q["id"] == "draft"), q["id"]        # what look.rough goes by


def test_a_new_blender_draws(t):
    """After an import the run may stop with the scene saved, for a new Blender to draw it: the import's memory is gone then. To Sightline it is one run."""
    for quick in (True, False):
        w = World(t / f"quick-{quick}", SMALL)
        make = ["make", str(w.root), "--preset", "night", "--quality", "draft", *(["--preview"] if quick else []), "--local", str(w.local)]
        with mock.patch.dict(os.environ, {"SIGHTLINE_BLENDER_AGAIN": "1"}):
            w.trouble = True        # the grey picture stays until the real ones are there
            assert w.go(make, True) == 0, w.message()
            w.trouble = False
        said = json.loads((w.root / "progress.json").read_text())
        name = w.versions()[0].name
        assert said["status"] == "working" and said["again"] is True and said["version"] == name and (w.root / "versions" / name / "scene.blend").is_file()
        assert not list(w.root.glob("versions/*/frames/*")) and not list(w.root.glob("versions/*/preview/*"))
        # A cancel that came just before the second one began is heard, not taken for an old one.
        (w.root / "cancel").touch()
        assert w.go(["preview" if quick else "render", str(w.root), name, "--local", str(w.local)], True) == 3, w.message()
        assert not (w.root / "cancel").exists() and not list(w.root.glob("versions/*/frames/*.png"))
        (w.root / "progress.json").write_text(json.dumps({**said, "started": 5, "recording_used": True, "kept": ["base-kept-1"]}))
        assert w.go(["preview" if quick else "render", str(w.root), name, "--local", str(w.local)], True) == 0, w.message()
        assert not list(w.root.glob("versions/*/early.png"))
        end = json.loads((w.root / "progress.json").read_text())
        assert end["status"] == "done" and end["started"] == 5 and end["recording_used"] and "again" not in end and "base-kept-1" in end["message"], end
        assert end["result"]["status"] == ("preview" if quick else "done")
        # With the map there already nothing is left to get rid of, so the same Blender draws.
        with mock.patch.dict(os.environ, {"SIGHTLINE_BLENDER_AGAIN": "1"}):
            assert w.go([*make[:4], "--quality", "good", *make[6:]], True) == 0 and len(w.versions()) == 2, w.message()
        end = json.loads((w.root / "progress.json").read_text())
        assert end["status"] == "done" and end["started"] != 5 and "recording_used" not in end


def test_a_kept_import(t):
    """The import that is kept for the next try: written through before the note that says it is there, and made again when it can't be opened."""
    text = (ADDON / "worker/sightline_blender/world.py").read_text(encoding="utf-8")        # the stand-in has one of its own
    real = {**world.__dict__, "import_shot": lambda *a: made.append(1) or {"players": 0}, "pov": mock.Mock(wanted=lambda shot: False)}
    exec(compile(text[text.index("def imported("):text.index("def fetched(")], "world.imported", "exec"), real)
    made, flushed, was = [], [], files.flush

    def open_scene(blend):
        if not blend.read_bytes().startswith(b"BLENDER"):
            raise RuntimeError("Error: File format is not supported")
    real["open_scene"] = open_scene
    (t / "r/shot").mkdir(parents=True), (t / "cache").mkdir()
    (t / "r/shot/shot.json").write_text("{}"), (t / "cache" / world.MARK).write_text("{}")
    save = types.SimpleNamespace(save_as_mainfile=lambda filepath, **k: Path(filepath).write_bytes(b"BLENDER{}"))
    ops = types.SimpleNamespace(wm=save, file=types.SimpleNamespace(make_paths_absolute=lambda: None))
    real["bpy"] = types.SimpleNamespace(ops=ops, app=types.SimpleNamespace(version_string="5.3.1"))
    (t / "game/maps").mkdir(parents=True), (t / "game/pak01_dir.vpk").write_bytes(b"1"), (t / "game/maps/de_x.vpk").write_bytes(b"1")
    local = {"cache": str(t / "cache"), "game": str(t / "game"), "source2viewer": str(t / "cli.exe")}
    go = lambda: real["imported"](t / "r", local, mock.Mock(), {}, {"map": "de_x"}, t)
    with mock.patch.object(files, "flush", lambda path: (flushed.append(path.name), was(path))):
        kept = go()[1]
    assert flushed == ["scene.blend", "facts.json.part"] and go()[1] == kept and made == [1]
    (kept / "scene.blend").write_bytes(bytes(9))
    assert go()[1] == kept and made == [1, 1] and go()[1] == kept and made == [1, 1]
    for part in ("pak01_dir.vpk", "maps/de_x.vpk"):     # an update of the game: another map
        (t / "game" / part).write_bytes(b"newer")
        made.clear()
        assert go()[1] != kept and made == [1] and go() and made == [1], part


def test_a_drive_that_cant_flush(t):
    """Some network drives and sticks can't be asked to. A full one still is an error."""
    def no(code):
        def fsync(handle):
            raise OSError(code, "no")
        return mock.patch.object(os, "fsync", fsync)
    w = World(t, SMALL)
    make = ["make", str(w.root), "--preset", "night", "--quality", "draft", "--preview", "--local", str(w.local)]
    with no(errno.EBADF):
        assert w.go(make, True) == 0, w.message()
    with no(errno.ENOSPC):
        assert w.go(make, True) == 1 and "No space" not in w.message(), w.message()


def test_too_little_memory(t):
    gb = 2**30
    drives = lambda **free: (lambda path: types.SimpleNamespace(total=4000 * gb if path[0] != "S" else 200 * gb, free=free.get(path[0], 0) * gb))
    most = lambda lines: [n / gb for _, n in files.page_files(16 * gb, lines, drives())]
    assert most(["?:\\pagefile.sys"]) == most([r"C:\pagefile.sys 0 0"]) == [48] and most([r"S:\pagefile.sys"]) == [25] and most([]) == most([""]) == []
    assert most([r"C:\pagefile.sys 1024 8192", r"D:\my files\pagefile.sys 16 1024"]) == [8, 1]
    # What a page file can still grow by is a matter of its own drive, not of Windows' one.
    size = {r"C:\pagefile.sys": 2 * gb, r"D:\pagefile.sys": 4 * gb}.__getitem__
    grow = lambda lines, there=4, size=size, **free: files.page_growth(16 * gb, there * gb, lines, drives(**free), size) / gb
    assert grow([r"D:\pagefile.sys 0 0"], C=3, D=1000) == 44 and grow([r"D:\pagefile.sys 0 0"], C=1000, D=3) == 2 and grow([r"D:\pagefile.sys 0 0"], C=900) == 0
    assert grow([r"C:\pagefile.sys 0 0", r"D:\pagefile.sys 4096 8192"], 6, C=11, D=900) == 14 and grow([]) == 0
    assert grow([r"C:\pagefile.sys 0 5120", r"c:\b\pagefile.sys 0 5120"], 3, lambda path: 2 * gb if path[0] == "C" else gb, C=6) == 5

    def hidden(path):
        raise OSError
    assert grow([r"D:\pagefile.sys 0 0"], 4, hidden, D=1000) == 44 and grow([r"C:\pagefile.sys 0 5120", r"D:\pagefile.sys 0 5120"], 4, hidden, C=90, D=90) == 6
    if os.name == "nt":
        assert files.promised_memory() > 0
    w = World(t, SMALL)
    make = ["make", str(w.root), "--preset", "night", "--quality", "draft", "--preview", "--local", str(w.local)]
    for name, free, says in (("promised_memory", 5 * 10**9, "can give programs only 5.0 GB more"), ("free_memory", 3 * 10**9, "3.0 GB is free")):
        with mock.patch.object(files, name, lambda: free):
            assert w.go(make, True) == 2 and says in w.message() and "Close other programs" in w.message(), w.message()
    with mock.patch.object(files, "promised_memory", lambda: 15 * 10**9), mock.patch.object(folders.programs, "to_prepare", lambda blur: True):
        assert w.go(make, True) == 2 and "about 16 GB" in w.message(), w.message()
        for card, preview, code in (("cuda", True, 0), ("auto", False, 0), ("optix", False, 2)):       # who draws with OptiX prepares it
            assert w.go([a for a in make if preview or a != "--preview"] + ["--set", f"quality.card={card}"], True) == code, (card, w.message())
    assert w.go(make, True) == 0, w.message()


def test_no_memory_asked_for_what_draws_nothing(t):
    """A PC with too little to draw still gets a clip ready for other computers, and makes the video of what they drew."""
    needs = json.loads((ADDON / "worker.json").read_text())["needs"]
    little = lambda: (needs["import_gb"] + needs["render_promised_gb"]) / 2 * 1e9
    w = World(t, SMALL)
    look, local = ["--preset", "night", "--quality", "draft"], ["--local", str(w.local)]
    with mock.patch.object(files, "promised_memory", little):
        assert w.go(["make", str(w.root), *look, "--job", str(t / "job"), *local], True) == 0, w.message()
        name = w.versions()[0].name
        draw = ["render", str(w.root), name, *local]
        assert w.go(draw, True) == 2 and "can give programs only" in w.message(), w.message()
    assert w.go([*draw, "--no-video"], True) == 0 and not (w.root / "versions" / name / "clip.mp4").exists(), w.message()
    with mock.patch.object(files, "promised_memory", little):
        assert w.go(draw, True) == 0 and (w.root / "versions" / name / "clip.mp4").exists(), w.message()
        assert w.go(["preview", str(w.root), name, *local], True) == 2, w.message()
        # A picture that is there but isn't this version's has to be drawn, which only shows once the scene is open.
        next((w.root / "versions" / name / "frames").glob("*.png")).write_bytes(b"another")
        said = (w.root / "versions" / name / "receipt.json").read_bytes()
        assert w.go(draw, True) == 2 and "can give programs only" in w.message(), w.message()
        assert (w.root / "versions" / name / "receipt.json").read_bytes() == said       # and it doesn't look empty for that


def test_again_is_told(t):
    """Without that word a whole import would count as a failure."""
    w = World(t, SMALL)
    was, tried, w.trouble = files.write_json, [], True      # the grey picture stays until the real ones are there

    def held(path, data, **more):
        if data.get("again") and len(tried) < 3:
            tried.append(1)
            raise files.Busy(path)
        return was(path, data, **more)
    with mock.patch.dict(os.environ, {"SIGHTLINE_BLENDER_AGAIN": "1"}), mock.patch.object(files, "write_json", held):
        assert w.go(["make", str(w.root), "--preset", "night", "--quality", "draft", "--local", str(w.local)], True) == 0
    assert len(tried) == 3 and json.loads((w.root / "progress.json").read_text())["again"] is True


failed = 0
for name, test in [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and (not only or any(o in n for o in only))]:
    where = Path(tempfile.mkdtemp(prefix="orders-")).resolve()
    try:
        test(where)
        print("ok", name)
    except Exception as error:
        failed += 1
        last = traceback.extract_tb(error.__traceback__)
        print("FAILS", name, next((f"line {f.lineno}" for f in reversed(last) if f.filename == __file__ or f.filename.endswith("orders_test.py")), ""), type(error).__name__, str(error)[:300])
    finally:
        for f in where.rglob("*"):
            G["real"]["chmod"](f, 0o777)
        shutil.rmtree(where, ignore_errors=True)
shutil.rmtree(SMALL, ignore_errors=True)
print(f"orders: {f'{failed} FAILED' if failed else 'passed'}")
sys.exit(1 if failed else 0)
