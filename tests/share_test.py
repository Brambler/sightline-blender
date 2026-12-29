"""Plain Python: python tests/share_test.py [--addon <another tree's addon>] [name…]

A version goes to the player's other computers and its pictures come back (share.py), with Blender's stand-in of random_series_test.py.
Nothing of the player's goes along, nothing that doesn't fit comes in, and afterwards the clip is made without drawing anything again."""
import contextlib
import re
import struct
import zlib
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
orders = (HERE / "orders_test.py").read_text(encoding="utf-8")
exec(compile(orders[:orders.index("def test_names_from_outside")], str(HERE / "orders_test.py"), "exec"))
import hashlib  # noqa: E402

import share  # noqa: E402
from sightline_blender import pov, render  # noqa: E402

A, B = "a" * 64, "b" * 64
FAR = "The scene still names a player or a folder of this PC"


def chunk(kind, body=b""):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def png(size, shade=7, kind=(8, 2, 0, 0, 0), extra=(), rows=None, end=True):
    w, h = size
    raw = b"".join(b"\0" + bytes((shade + x + y) % 256 for x in range(3 * w)) for y in range(h)) if rows is None else rows
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">II5B", w, h, *kind)) + b"".join(chunk(*e) for e in extra)
            + chunk(b"IDAT", zlib.compress(raw)) + (chunk(b"IEND") if end else b""))


def walls(staged):
    f = staged / "textures" / "wall.png"
    f.write_bytes(png((2, 2)))
    G["OPEN"]["textures"] = ["wall.png"]
    return {"textures/wall.png": {"size": f.stat().st_size, "sha256": files.sha256(f)}}


world.keep_textures = walls
parcel.runs_nothing = lambda *_: None        # it asks a real Blender: guards_test
files.texts_in = parcel.texts_in = lambda blend, pattern, starts=None: [m[0] for m in pattern.finditer(Path(blend).read_bytes())]
DRAWN = []
draw = G["draw"]


def drawing(**k):
    DRAWN.append(G["scene"].frame_current)
    return draw(**k)


G["bpy"].ops.render.render = drawing


class Shared(Use):
    """A render folder with nothing in it yet but the shot, and Sightline's side of a shared render."""

    def __init__(self, where, *more):
        World.__init__(self, where, SMALL)
        self.more, self.n_into = more, 0

    def pack(self, version=None, code=0, way="cuda", **k):
        """Returns the folder it was packed into."""
        self.n_into += 1
        into = self.top / f"into-{self.n_into}"
        into.mkdir()
        what = ["pack", version] if version else ["make", "--preset", "night", "--quality", "draft"]
        assert self(*what, "--into", str(into), "--way", way, button=True, **k) == code, self.message()
        return into

    def told(self, version=1):
        return self.read(f"versions/{self.v(version).name}/receipt.json")

    def back(self, frames, by=A, version=1, **other):
        """Pictures from elsewhere for these frames. Returns the folder Sightline copied them to. `other`: what is wrong with them."""
        self.n_into += 1
        source = self.top / f"from-{self.n_into}"
        for kind in ("frames", "records"):
            (source / kind).mkdir(parents=True)
        state = self.read(f"versions/{self.v(version).name}/scene.json")
        for f in frames:
            data = other.get("data") or png(state["size"], shade=f * 20 + int(by[0], 16))
            (source / f"frames/{f:06}.png").write_bytes(data)
            record = {"frame": f, "sha256": hashlib.sha256(data).hexdigest(), "frames_id": state["frames_id"], "drawing": share.drawing(), "drawn_with": by, "way": state.get("way")}
            (source / f"records/{f:06}.json").write_text(json.dumps({**record, **other.get("record", {})}))
        return source

    def collect(self, source, code=0, version=1):
        assert self("collect", f"{version:03}", "--pictures", str(source), button=True, more=False) == code, self.message()
        return self.message()

    def frames(self, version=1):
        """{frame: who drew it} of those that count."""
        v = self.v(version)
        return {f: share.drew(r) for f, r in share.have(v, 3, self.read(f"versions/{v.name}/scene.json")["frames_id"]).items()}


def packed(into):
    return json.loads((into / "packed.json").read_text()), json.loads((into / "job/job.json").read_text())


def test_the_whole_way(t):
    """A new version, drawn elsewhere, taken in and finished: this PC draws nothing."""
    w = Shared(t)
    DRAWN.clear()
    into = w.pack()
    DRAWN.clear()           # the grey picture while the map was imported
    about, job = packed(into)
    v = w.v(1)
    assert about == {"format": "sightline-share-packed", "version": 2, "drawing": share.drawing(), "way": "cuda", "missing": job["frames"]} and sorted(job["frames"]) == [1, 2, 3]
    assert sorted(p.relative_to(into).as_posix() for p in into.rglob("*") if p.is_file()) == [
        "job/inputs/base/textures/wall.png", "job/inputs/versions/001/scene.blend", "job/job.json", "packed.json"]
    assert (into / "job/inputs/versions/001/scene.blend").read_bytes() == (v / "scene.blend").read_bytes()
    assert (job["version"], job["way"]) == (2, "cuda")
    assert v.name not in (into / "job/job.json").read_text() and job["scene"] == "inputs/versions/001/scene.blend"
    told = w.told()
    assert (told["scene"], told["status"], told["frames"]) == ("scene.blend", "partial", {"done": 0, "of": 3}) and w.read("progress.json")["version"] == v.name
    assert (w.pack("001") / "job/job.json").read_bytes() == (into / "job/job.json").read_bytes(), "another job.json for the same version"

    assert "Took in 2 pictures" in w.collect(w.back([1, 3]))
    assert w.told()["frames"]["done"] == 2 and packed(w.pack("001"))[0]["missing"] == [2]
    assert w("collect", "001", "--pictures", str(w.back([2])), button=True, more=False) == 0
    told = w.told()
    assert (told["status"], told["frames"]["done"]) == ("partial", 3) and (v / told["picture"]).is_file() and "clip" not in told
    assert packed(w.pack("001"))[0]["missing"] == []
    was = {p: p.read_bytes() for p in (v / "frames").iterdir()}
    assert len(was) == 3 and w("render", "001", button=True) == 0, w.message()
    told = w.told()
    assert (told["status"], told["clip"], told["frames"]["done"], told["scene"]) == ("done", "clip.mp4", 3, "scene.blend") and not DRAWN, (told, DRAWN)
    assert was == {p: p.read_bytes() for p in (v / "frames").iterdir()} and w("check") == 0, w.message()

    # Finished: it stays as it is, whatever comes.
    everything = {p: p.read_bytes() for p in v.rglob("*") if p.is_file()}
    assert "0 pictures" in w.collect(w.back([1, 2, 3], by=B)) and packed(w.pack("001"))[0]["missing"] == []
    assert everything == {p: p.read_bytes() for p in v.rglob("*") if p.is_file()}


def test_what_does_not_fit(t):
    """It is counted and left, and what fits comes in all the same."""
    w = Shared(t)
    w.pack()
    size = w.read(f"versions/{w.v(1).name}/scene.json")["size"]
    good, wide = png(size), png([size[0] + 2, size[1]])
    wrong = [dict(record={"drawing": B}), dict(record={"frames_id": B}), dict(record={"sha256": B}), dict(record={"frame": 1}), dict(record={"frame": True}),
             dict(record={"frame": 2.0}), dict(record={"drawn_with": "me"}), dict(record={"drawn_with": None}), dict(record={"way": "metal"}), dict(record={"way": None}), dict(record={"way": ["cuda"]}), dict(record={"note": "x" * 70_000}),
             dict(data=wide), dict(data=good[:-20]), dict(data=b"GIF89a"), dict(data=good + b"more"), dict(data=png(size, kind=(8, 2, 0, 0, 1)))]
    for n, how in enumerate(wrong):
        source = w.back([2], **how)
        if n % 2:           # with one beside it that fits
            shutil.copytree(w.back([1]), source, dirs_exist_ok=True)
        assert "1 didn't fit" in w.collect(source), how
        assert set(w.frames()) == ({1} if n else set()), (how, w.frames())
    for text in ("", "[]", "{", "null", '"x"', "[" * 60_000):
        source = w.back([2])
        (source / "records/000002.json").write_text(text)
        assert "1 didn't fit" in w.collect(source), text[:9]
    (alone := w.back([2, 3])).joinpath("records/000003.json").unlink()
    assert "Took in 1 pictures from the other computers." == w.collect(alone).strip() and set(w.frames()) == {1, 2}


def test_never_two_ways_in_one_clip(t):
    w = Shared(t)
    w.pack()
    w.collect(w.back([1, 2], by=A))
    assert w.frames() == {1: A, 2: A}
    w.collect(w.back([3], by=B))
    assert w.frames() == {3: B} and w.told()["frames"]["done"] == 1, "the older ones are drawn again"
    # One of this PC's own stays, and isn't replaced.
    assert w("render", "001", "--frames", "1") == 0, w.message()
    own = (w.v(1) / "frames/000001.png").read_bytes()
    w.collect(w.back([1, 2], by=A))
    assert w.frames() == {1: None, 2: A} and (w.v(1) / "frames/000001.png").read_bytes() == own
    # Only what is there already comes back: nothing is thrown out for it.
    assert "Took in 0 pictures" in w.collect(w.back([1], by=B)) and w.frames() == {1: None, 2: A}
    # Two ways together: the one with more pictures, those in the version counted.
    both = w.back([3], by=A)
    shutil.copytree(w.back([2], by=B), both, dirs_exist_ok=True)
    assert "1 didn't fit" in w.collect(both) and w.frames() == {1: None, 2: A, 3: A}
    # Records from before this way of sharing say it in another word.
    note = f"versions/{w.v(1).name}/records/000002.json"
    w.note(note, {**{k: v for k, v in w.read(note).items() if k not in ("drawn_with", "drawing")}, "draws": B})
    w.collect(w.back([2], by=A))
    assert w.frames() == {1: None, 2: A, 3: A}


def test_damaged_ones_throw_nothing_out(t):
    w = Shared(t)
    w.pack()
    w.collect(w.back([1, 2], by=A))
    assert "1 didn't fit" in w.collect(w.back([3], by=B, data=b"nothing")) and w.frames() == {1: A, 2: A}


def test_what_cant_be_read_now(t):
    """A file that is busy says nothing about the pictures. The run fails, so Sightline keeps them, and the next run takes them in."""
    w = Shared(t)
    w.pack()
    v, real, reads, look = w.v(1), Path.open, Path.read_bytes, share.render.look_at
    home, whole = w.top, w.back([1, 2, 3])

    def shut(ending):
        def no(way):
            def f(self, *a, **k):
                if self.as_posix().endswith(ending) and home in self.parents:
                    raise PermissionError(13, "in use")
                return way(self, *a, **k)
            return f
        return [mock.patch.object(Path, "open", no(real)), mock.patch.object(Path, "read_bytes", no(reads)),
                mock.patch.object(Path, "read_text", no(Path.read_text))]

    def fails(patches, have):
        with contextlib.ExitStack() as all_, mock.patch.object(share.files.time, "sleep"):
            for p in patches:
                all_.enter_context(p)
            said = w.collect(whole, code=2)
        assert "right now" in said and "again in a minute" in said, said
        assert w.frames() == have and len(list(whole.rglob("*.*"))) == 6, (said, w.frames())

    for name in ("scene.blend", "scene.json", "settings.json", "records/000002.json"):
        fails(shut(f"{v.name}/{name}" if "/" not in name else name), {})
    fails(shut(f"{v.name}/receipt.json"), {})
    fails(shut(f"{whole.name}/frames/000002.png"), {1: A})      # what came before it is in and counted
    fails(shut(f"{v.name}/records/000001.json"), {1: A})        # of one the version already has

    def busy(path):
        raise PermissionError(13, "in use", str(path))
    fails([mock.patch.object(share.render, "sha256", busy)], {1: A})
    assert w.told()["frames"]["done"] == 1

    def cant(path, size):
        if ".part" in path.name:
            raise RuntimeError("Error: Cannot read '...': Permission denied")
        return look(path, size)
    fails([mock.patch.object(share.render, "look_at", cant)], {1: A})
    assert "didn't fit" not in w.collect(whole) and w.frames() == {1: A, 2: A, 3: A}

    home = Path(share.__file__).resolve().parent        # the add-on's own code, whose sum is asked for
    with contextlib.ExitStack() as all_, mock.patch.object(share.files.time, "sleep"):
        for p in shut("sightline_blender/render.py"):
            all_.enter_context(p)
        try:
            share.sum_of(home / "sightline_blender")
            raise AssertionError("a sum without render.py")
        except share.Busy:
            pass

    # One that is really gone or broken is still an answer.
    for spoil in (lambda f: f.write_text("{", encoding="utf-8"), Path.unlink):
        w = Shared(t / f"broken-{spoil.__name__.strip('<>')}")
        w.pack()
        source = w.back([1])
        spoil(w.v(1) / "scene.json")
        assert "1 didn't fit" in w.collect(source) and not (w.v(1) / "frames/000001.png").exists()


def damaged(file):
    """The two ways a file is found after a PC went off while it was written: full length but only zeros, and cut off."""
    whole = file.read_bytes()
    for data in (bytes(len(whole)), whole[:len(whole) // 2]):
        file.chmod(0o666)
        file.write_bytes(data)
        yield data


def test_a_damaged_receipt(t):
    """It is made anew from what the version holds, whichever version is asked for: Sightline goes by it, and one damaged file must not stop the folder."""
    make = ("make", "--preset", "night", "--quality", "draft")
    w = Shared(t / "partial")
    w.pack()
    w.collect(w.back([1, 2]))
    file, before = w.v(1) / "receipt.json", w.told()
    assert before["frames"] == {"done": 2, "of": 3} and before["status"] == "partial"
    orders_ = [("check",), ("new", "--from", "001", "--name", "Other"), ("preview", "002"), (*make, "--preview")]
    for data, order in ((d, o) for o in orders_ for d in damaged(file)):
        assert w(*order, button=order[0] != "preview", more=order[0] == "make") == 0, (order, data[:4], w.message())
        assert {**w.told(), "made": ""} == {**before, "made": ""}, (order, w.told())
    for _ in damaged(file):
        w.pack("001", more=False)
        assert w.told()["frames"]["done"] == 2 and w.frames() == {1: A, 2: A}
    for _ in damaged(file):     # and what comes back is taken in and counted
        w.collect(w.back([1, 2, 3]))
        assert w.told()["frames"]["done"] == 3 and w.told()["status"] == "partial"
    assert w("render", "001", button=True, more=False) == 0 and w.told()["status"] == "done", w.message()

    # A finished one: with every picture there, a render only makes the clip.
    done = w.told()
    pictures = {f: f.read_bytes() for f in w.v(1).glob("frames/*.png")}
    for _ in damaged(file):
        assert w("check", "001", button=True, more=False) == 0, w.message()
        assert w.told()["frames"] == done["frames"] and w.told()["status"] == "partial"
        assert w("render", "001", button=True, more=False) == 0 and w.told()["status"] == "done", w.message()
        assert w.told().get("clip") == done.get("clip") and pictures == {f: f.read_bytes() for f in w.v(1).glob("frames/*.png")}

    # One with only a preview, and one with nothing yet.
    w = Use(t / "preview")
    file, before = w.v(1) / "receipt.json", w.read(f"versions/{w.v(1).name}/receipt.json")
    assert before["status"] == "preview"
    for _ in damaged(file):
        assert w("check") == 0, w.message()
        assert {**w.read(f"versions/{w.v(1).name}/receipt.json"), "made": ""} == {**before, "made": ""}
    w = Shared(t / "empty")
    w.pack()
    before = w.told()
    for _ in damaged(w.v(1) / "receipt.json"):
        assert w("check") == 0 and {**w.told(), "made": ""} == {**before, "made": ""}, w.message()


def test_other_damaged_notes(t):
    """What a version can't do without stops only that version; a damaged scene.json without pictures only means that the scene is made anew."""
    for name in ("version.json", "settings.json", "scene.json", "receipt.json"):
        w = Shared(t / name)
        w.pack()
        w.collect(w.back([1]))
        for _ in damaged(w.v(1) / name):
            assert w("make", "--preset", "night", "--quality", "good", button=True) == 0, (name, w.message())
            w("check", button=True)
            assert "problem" not in w.message() or name == "scene.json" and "1 problems: 001-night/scene.json is damaged" in w.message(), (name, w.message())
    w = Shared(t / "scene")
    w.pack()
    for _ in damaged(w.v(1) / "scene.json"):
        assert w("render", "001", "--frames", "1", button=True, more=False) == 0, w.message()
        shutil.rmtree(w.v(1) / "frames")
    for _ in damaged(w.root / "progress.json"):
        assert w("check") == 0, w.message()


def test_pack_is_one_blender(t):
    """It draws nothing, so nothing is gained by a second one, and Sightline looks at its files right after."""
    w = Shared(t)
    with mock.patch.dict(os.environ, {"SIGHTLINE_BLENDER_AGAIN": "1"}):
        assert (w.pack() / "packed.json").is_file()
    said = w.read("progress.json")
    assert said["status"] == "done" and "again" not in said


def test_a_receipt_that_cant_be_made_anew(t):
    """Its version is left alone, and the folder still works. One that is only read-only is replaced."""
    w = Shared(t)
    w.pack()
    w.collect(w.back([1]))
    receipt, about = w.v(1) / "receipt.json", w.v(1) / "version.json"
    for _ in damaged(receipt):
        receipt.chmod(0o444)
        assert w("check") == 0 and w.told()["frames"]["done"] == 1, w.message()
    whole = about.read_bytes()
    for _ in damaged(receipt):
        about.write_text("{}")
        assert w("make", "--preset", "night", "--quality", "good", button=True) == 0, w.message()
        about.write_bytes(whole)
    for _ in damaged(receipt):      # a cancel is heard while the pictures are counted
        real = share.render.is_done

        def counted(*a, **k):
            (w.root / "cancel").touch()
            Clock_ = share.files.time
            Clock_.sleep(5)
            return real(*a, **k)
        with mock.patch.object(share.render, "is_done", counted):
            assert w("check", button=True) == 3, w.message()


def test_written_through(t):
    """Every file is on the drive before it gets its name, and so is the line about it in .made. Only progress.json, which is written all the time, isn't."""
    lasting, swapped, real_sync, real_replace = {}, [], os.fsync, os.replace

    def sync(handle):
        real_sync(handle)
        s = os.fstat(handle)
        lasting[s.st_ino] = s.st_size, s.st_mtime_ns

    def replace(part, to):
        s = os.stat(part)
        swapped.append((Path(to).name, lasting.get(s.st_ino) == (s.st_size, s.st_mtime_ns)))
        if ".made" in {p.name for p in Path(to).parents[0].iterdir()}:
            m = os.stat(Path(to).parent / ".made")
            assert lasting.get(m.st_ino) == (m.st_size, m.st_mtime_ns), to
        real_replace(part, to)

    with mock.patch.object(os, "fsync", sync), mock.patch.object(os, "replace", replace):
        w = Shared(t)
        w.pack()
        w.collect(w.back([1]))
        assert w("render", "001", button=True, more=False) == 0, w.message()
        assert w("new", "--from", "001", "--copy-scene") == 0, w.message()
    names = {n for n, _ in swapped}
    assert {"receipt.json", "scene.json", "version.json", "settings.json", "scene.blend", "000001.png", "000001.json", "clip.mp4"} <= names, names
    assert {n for n, ok in swapped if not ok} == {"progress.json"}, {n for n, ok in swapped if not ok}
    for f in [*(w.root / "base").rglob("*"), *w.v(2).glob("s*")]:       # moved in as a folder
        s = f.stat()
        assert f.is_dir() or f.name == "info.json" or lasting.get(s.st_ino) == (s.st_size, s.st_mtime_ns), f


def test_a_note_that_is_held(t):
    """The receipt is open somewhere when it has to be written: that is said, and nothing is lost. A held progress.json ends no run."""
    w = Shared(t)
    w.pack()
    source, real = w.back([1, 2, 3]), os.replace

    def held(name):
        def replace(part, to):
            if Path(to).name == name and json.loads(Path(part).read_text(encoding="utf-8")).get("status") in ("working", "partial"):
                raise PermissionError(13, "in use")
            real(part, to)
        return mock.patch.object(os, "replace", replace)
    with held("receipt.json"), mock.patch.object(share.files.time, "sleep"):
        assert "receipt.json can't be written right now" in w.collect(source, code=2)
    assert w.frames() == {1: A, 2: A, 3: A}
    with held("progress.json"), mock.patch.object(share.files.time, "sleep"):
        w.collect(source)
    assert w.told()["frames"]["done"] == 3


def test_cancelled_while_it_comes_in(t):
    """What is in stays and is counted."""
    w, was, n = Shared(t), share.put, []
    w.pack()

    def put(*a):
        was(*a)
        n.append(a[2])
        (w.root / "cancel").write_text("")
    share.put = put
    try:
        w.collect(w.back([1, 2, 3]), code=3)
    finally:
        share.put = was
    assert len(n) == 1 and len(w.frames()) == 1 and w.told()["frames"]["done"] == 1
    w.collect(w.back([1, 2, 3]))
    assert len(w.frames()) == 3


def test_by_hand(t):
    """The player's own work doesn't leave, nor do pictures of the scene before it come in, and it stays as it is."""
    w = Shared(t)
    w.pack()
    hand = w.saved()
    assert not any(w.pack("001", code=2).iterdir()) and w.message().startswith(share.BY_HAND), w.message()
    assert "3 didn't fit" in w.collect(w.back([1, 2, 3])) and not w.frames()
    assert w("preview", "001") == 0, w.message()           # and now it is written down as theirs
    assert not any(w.pack("001", code=2).iterdir()) and w.message().startswith(share.BY_HAND), w.message()
    assert (w.v(1) / "scene.blend").read_bytes() == hand and w("render", "001") == 0, w.message()
    w.pack()            # and one that has pictures already says the same
    w.collect(w.back([1], version=2), version=2)
    w.saved(2)
    assert not any(w.pack("002", code=2).iterdir()) and w.message().startswith(share.BY_HAND), w.message()


def test_saved_while_it_is_packed(t):
    w, was, left = Shared(t), shutil.copyfile, [1]
    w.pack()

    def copied(source, to, **k):
        if left and Path(source) == w.v(1) / "scene.blend":
            left.pop()
            w.saved(hand="C:/Users/Some One/x")
        return was(source, to, **k)
    shutil.copyfile = copied
    try:
        assert not any(w.pack("001", code=2).iterdir()) and share.BY_HAND in w.message(), w.message()
    finally:
        shutil.copyfile = was


def test_changed_settings(t):
    """Its settings changed after it was packed: pictures of the scene before don't come in."""
    w = Shared(t)
    w.pack()
    w.setting(1, 0.7)
    assert "3 didn't fit" in w.collect(w.back([1, 2, 3])) and not (w.v(1) / "frames").exists()
    w.pack("001")
    assert "Took in 3" in w.collect(w.back([1, 2, 3]))


def test_a_new_version_or_the_unused_one(t):
    """Only one without its scene is gone on with: Sightline has no note for a scene it didn't see made."""
    w = Shared(t)
    w.pack()
    w.pack()
    assert len(w.versions()) == 2
    w.drop(w.v(2) / "scene.blend")
    w.pack()
    assert len(w.versions()) == 2 and (w.v(2) / "scene.blend").is_file()
    G["STOPS"].append("cancel")         # and one that failed before it had a scene leaves nothing behind
    w.drop(w.root / "base")
    assert not any(w.pack(code=3).iterdir()) and len(w.versions()) == 2, w.message()


def test_what_may_not_leave(t):
    """Each stops with a reason, and nothing is left in Sightline's folder."""
    w = Shared(t)
    w.pack()
    wall = w.root / "base/textures/wall.png"
    was = {n: getattr(parcel, n) for n in ("files_used",)}
    disk, blend, state = files.free_disk, w.v(1) / "scene.blend", w.read(f"versions/{w.v(1).name}/scene.json")

    def refused(why):
        assert not any(w.pack("001", code=2).iterdir()) and why in w.message(), (why, w.message())

    def used(*names):
        for n in names:
            (w.root / n).parent.mkdir(parents=True, exist_ok=True)
            (w.root / n).write_bytes(b"BLENDER" if n.endswith(".blend") else png((2, 2)))
        parcel.files_used = lambda root: {"base/textures/wall.png", *names}
    try:
        for name in ("tools/textures/other.blend", "tools/textures/clouds.vdb", "tools/textures/LOUD.PNG"):
            used(name)
            refused("isn't a picture")
        used("tools/textures/is-it.jpg")
        refused("isn't a picture")                      # by how it begins
        used("versions/002-the-name/x.png")
        refused("another version")
        used("tools/textures/two words.png")
        refused("a name another computer may not take")
        used("tools/1/2/3/4/5/x.png")            # eight parts with inputs/ in front, and that is the most
        w.pack("001")
        used("tools/1/2/3/4/5/6/x.png")
        refused("a name another computer may not take")
        used(f"versions/{w.v(1).name}/mine.png")         # its own goes along, under its number
        assert (w.pack("001") / "job/inputs/versions/001/mine.png").is_file()
    finally:
        for n, f in was.items():
            setattr(parcel, n, f)
    most, share.short.MOST = share.short.MOST, len(str(w.top / "into-99/job")) + 20
    try:
        refused("has too long a path for Blender")
    finally:
        share.short.MOST = most
    files.free_disk = lambda folder: 0.4e9
    try:
        refused("0.6 GB more is needed")
    finally:
        files.free_disk = disk
    good = wall.read_bytes()
    wall.chmod(0o666)
    wall.write_bytes(png((2, 2), shade=9))
    refused("base/textures/wall.png was changed")
    wall.write_bytes(good)
    doc = json.loads(blend.read_bytes()[7:])
    for text in ("76561197960265728", w.root.as_posix() + "/versions/001"):
        blend.chmod(0o666)
        blend.write_bytes(G["scene_bytes"]({**doc, "text": text}))          # as if the add-on had saved it so
        digest = files.sha256(blend)
        files.Own(w.root).note(files.Own(w.root).name(blend), digest)
        w.note(f"versions/{w.v(1).name}/scene.json", {**state, "sha256": digest})
        refused(FAR)
    (t / "any").write_bytes(b"BLENDER" + str(w.root).encode() + b"\\versions")
    try:
        share.names_nobody(G["Item"](root=w.root), t / "any")
        raise AssertionError("a folder of this PC would have gone along")
    except files.Stop as error:
        assert FAR in str(error)
    size, w.shot = state["size"], w.read("shot/shot.json")
    w.note("shot/shot.json", {**w.shot, "size": [size[0] - 2, size[1]]})
    refused("drawn larger than the shot")
    (w.top / "full").mkdir()
    (w.top / "full/x").write_text("")
    for into in ("full", "not-there"):
        assert w("pack", "001", "--into", str(w.top / into), button=True) == 2 and "isn't empty" in w.message(), w.message()


def test_a_players_view_needs_its_note(t):
    """The names in a recording can only be looked for while it is there, so a scene without that note stays here, and nothing new is made for it."""
    was, recording = G["made_up_shot"].write, t / "recording"
    recording.mkdir()

    def player(to, **k):
        was(to, **k)
        (to / "shot.json").write_text(json.dumps({**json.loads((to / "shot.json").read_text()), "kind": "pov"}))
    G["made_up_shot"].write = player
    try:
        w = Shared(t, "--recording", str(recording))
    finally:
        G["made_up_shot"].write = was
    assert not any(w.pack(code=2).iterdir()) and "drawn on this PC only" in w.message() and w.read("progress.json")["recording_used"] is True, w.message()
    made = len(w.versions())
    assert not any(w.pack(code=2, more=False).iterdir()) and len(w.versions()) == made, w.message()
    # As `pov.import_shot` writes it, after the search.
    info = w.read("base/info.json")
    w.note("base/info.json", {**info, "names_looked_for": True})
    w.pack(more=False)
    w.note("base/info.json", {**info, "names_looked_for": "yes"})
    w.pack(code=2, more=False)
    assert '"names_looked_for": True' in Path(pov.__file__).read_text(encoding="utf-8")


def test_after_an_update(t):
    """All pictures are there, drawn elsewhere by older code, but no clip yet: all of them are drawn again, none of them beside newer ones."""
    w, was, ids = Shared(t), share.drawing, folders.pictures_id
    w.pack()
    w.collect(w.back([1, 2, 3]))
    share.drawing, folders.pictures_id = lambda: "c" * 64, lambda scene, way=None: hashlib.sha256(f"{scene}{way}".encode()).hexdigest()
    try:
        old = w.back([1, 2, 3])
        about, job = packed(w.pack("001"))
        assert sorted(about["missing"]) == [1, 2, 3] and about["drawing"] == "c" * 64 and job["frames_id"] == w.read(f"versions/{w.v(1).name}/scene.json")["frames_id"]
        assert "3 didn't fit" in w.collect(old) and not w.frames()
        assert "Took in 3" in w.collect(w.back([1, 2, 3])) and w("render", "001") == 0 and w.told()["status"] == "done"
    finally:
        share.drawing, folders.pictures_id = was, ids


def test_begun_with_optix(t):
    """Nobody else draws with OptiX, so one that has such pictures isn't sent."""
    w = Shared(t)
    w.pack()
    assert w.read(f"versions/{w.v(1).name}/scene.json")["way"] == "cuda"
    with mock.patch.dict(G["CARD"], finished="optix"):
        assert w("make", "--preset", "fog", "--quality", "draft", "--frames", "1", button=True) == 0, w.message()
        w.pack("002", code=2)
        assert "OptiX" in w.message() and "Careful (CUDA)" in w.message() and len(w.frames(2)) == 1, w.message()


def way(w, version=1):
    return w.read(f"versions/{w.v(version).name}/scene.json")["way"]


def test_the_card_is_away_for_now(t):
    """While its driver is updated, say: the clip that is out stays what it is, and nothing is drawn with what is left."""
    w = Shared(t)
    w.pack()
    for left in ("hip", "cpu"):
        with mock.patch.dict(G["CARD"], finished=left, there=(left,)):
            assert w("render", "001", button=True) == 2 and "can't draw with cuda" in w.message() and way(w) == "cuda" and not w.frames(), w.message()
    assert "Took in 3" in w.collect(w.back([1, 2, 3]))
    w.pack(way="metal")
    with mock.patch.dict(G["CARD"], finished="cpu", there=("cpu",)):
        assert w("render", "002", button=True) == 2 and way(w, 2) == "metal", w.message()


def test_eevees_card_wasnt_noted(t):
    """0.3.3 wrote only "eevee". A finished one is told as it is; one with a part of its pictures keeps them, and isn't sent."""
    w = Shared(t)
    for frames in (["--frames", "1-2"], []):
        with mock.patch.dict(G["CARD"], finished="eevee"):
            assert w("make", "--preset", "fog", "--quality", "draft", *frames, button=True) == 0, w.message()
        number = f"{len(w.versions()):03}"
        had = w.frames(int(number))
        into = w.pack(number, code=2 if frames else 0)
        assert any(into.iterdir()) != bool(frames) and way(w, int(number)) == "eevee" and w.frames(int(number)) == had and had, w.message()


def test_the_button_for_a_new_import(t):
    """`make --anew` imports the shot once more, tells no time that knows nothing of it, and the version there stays."""
    w = Shared(t)
    make = ("make", "--preset", "fog", "--quality", "draft")
    assert w(*make, button=True) == 0, w.message()
    first, count, told = w.frames(1), G["IMPORTS"][0], []
    pace = folders.Folder.pace
    with mock.patch.object(folders.Folder, "pace", lambda self, *a: (p := pace(self, *a), told.append(p.at))[0]):
        assert w(*make, "--anew", button=True) == 0 and G["IMPORTS"][0] == count + 1, w.message()
        assert w(*make[:2], "night", *make[3:], button=True) == 0 and G["IMPORTS"][0] == count + 1, w.message()
    assert len(w.versions()) == 3 and w.frames(1) == first
    assert told[0] < told[1], "it is told as if only the scene were opened"


def test_an_older_version_after_a_new_import(t):
    """One with a part of its pictures goes on as if nothing had been: after a new import that was cancelled or failed, and after a whole one."""
    w = Shared(t)
    assert w("make", "--preset", "fog", "--quality", "draft", "--frames", "1", button=True) == 0, w.message()
    v = w.v(1)
    base = lambda: {f.relative_to(w.root): f.read_bytes() for f in (w.root / "base").rglob("*") if f.is_file()}
    held = lambda: {f: f.read_bytes() for f in (v / "scene.blend", v / "frames/000001.png", v / "settings.json")}
    had, prepared, count = held(), base(), G["IMPORTS"][0]
    for stops in ("cancel", "error"):
        G["STOPS"].append(stops)
        assert w("make", "--preset", "night", "--quality", "draft", "--anew", button=True) != 0 and base() == prepared and held() == had, w.message()
        assert w("render", "001", "--frames", "2" if stops == "cancel" else "1-2", button=True) == 0 and held() == had, w.message()
    second = (v / "frames/000002.png").read_bytes()
    assert G["IMPORTS"][0] == count + 2
    assert w("make", "--preset", "night", "--quality", "draft", "--anew", button=True) == 0 and base() != prepared and held() == had, w.message()
    assert w("render", "001", button=True) == 0 and G["IMPORTS"][0] == count + 3 and held() == had, w.message()
    third = (v / "frames/000003.png").read_bytes()
    assert (v / "frames/000002.png").read_bytes() == second and third.split(b"|")[0] == second.split(b"|")[0], "drawn from another scene"


def test_a_macs_clip(t):
    """Drawn with Metal from its first picture to its last: this PC adds none, and makes the clip in the end."""
    w = Shared(t)
    into = w.pack(way="metal")
    DRAWN.clear()
    about, job = packed(into)
    assert about["way"] == job["way"] == way(w) == "metal"
    late = w.back([3])
    assert "Took in 2" in w.collect(w.back([1, 2]))
    assert w("render", "001", button=True) == 2 and "can't draw with metal" in w.message() and w.frames() == {1: A, 2: A}, w.message()
    for asked in ("cuda", "metal"):
        into = w.pack("001", code=2 if asked == "cuda" else 0, way=asked)
        assert not any(into.iterdir()) if asked == "cuda" else packed(into)[0]["missing"] == [3], w.message()
        assert asked == "metal" or "Apple's Metal" in w.message() and "never holds both" in w.message(), w.message()
    w.collect(late)
    assert w("render", "001", button=True) == 0 and w.told()["status"] == "done" and not DRAWN, (w.message(), DRAWN)
    assert not any(w.pack("001", code=2).iterdir()) and packed(w.pack("001", way="metal"))[0]["missing"] == []


def test_another_way_before_the_first_picture(t):
    """Nothing came back yet: it takes the new way, and late pictures of the one before don't fit."""
    w = Shared(t)
    first = packed(w.pack())[1]
    late = w.back([1, 2, 3])
    then = packed(w.pack("001", way="metal"))[1]
    assert (first["way"], then["way"]) == ("cuda", "metal") and first["frames_id"] != then["frames_id"] and way(w) == "metal"
    assert "3 didn't fit" in w.collect(late) and not w.frames()
    assert packed(w.pack("001"))[1] == first and "Took in 3" in w.collect(late), "back again: the same job, byte for byte"

    # Or the player draws it here after all.
    w.pack(way="metal")
    late = w.back([1, 2, 3], version=2)
    assert w("render", "002", "--frames", "1", button=True) == 0, w.message()
    assert way(w, 2) == "cuda" and "3 didn't fit" in w.collect(late, version=2) and w.frames(2) == {1: None}
    assert not any(w.pack("002", code=2, way="metal").iterdir()) and "NVIDIA's CUDA" in w.message(), w.message()


def test_the_scene_is_told_at_once(t):
    """Also by a render on this PC, before its first picture: Sightline notes the scene it saw made."""
    seen = []

    def drawing_(**k):
        for p in t.glob("r/versions/*/receipt.json"):
            if (p.parent / "scene.blend").is_file():        # not yet for the grey picture while the map is imported
                seen.append(json.loads(p.read_text()).get("scene"))
        return draw(**k)
    G["bpy"].ops.render.render = drawing_
    try:
        w = Use(t)
        assert seen and set(seen) == {"scene.blend"}, seen
        seen.clear()
        assert w("render", "001") == 0 and seen == ["scene.blend"] * 3, seen
    finally:
        G["bpy"].ops.render.render = drawing


def test_pictures(t):
    """What another computer sends is one plain picture of the right size, with every note but its colours left out, or it is nothing."""
    size = (6, 4)
    good = png(size)
    assert share.clean_picture(good, size) == good
    noted = png(size, extra=[(b"sRGB", b"\0"), (b"tEXt", b"Comment\0somebody"), (b"gAMA", bytes(5))])
    assert share.clean_picture(noted, size) == png(size, extra=[(b"sRGB", b"\0")])
    row = b"\0" + bytes(18)
    for name, bad in {
            "another size": png((6, 5)), "16 bits": png(size, kind=(16, 2, 0, 0, 0)), "grey": png(size, kind=(8, 0, 0, 0, 0)), "interlaced": png(size, kind=(8, 2, 0, 0, 1)),
            "a row short": png(size, rows=row * 3), "a row too many": png(size, rows=row * 5), "no such filter": png(size, rows=b"\5" + bytes(18) + row * 3),
            "no end": png(size, end=False), "more after it": good + chunk(b"tEXt", b"x"), "a palette": png(size, extra=[(b"PLTE", bytes(3))]), "nothing": b"",
            "two heads": good[:33] + good[8:33] + good[33:], "no pixels": good[:33] + chunk(b"IEND"), "a bomb": png(size, rows=bytes(50_000_000)),
            "colours twice": png(size, extra=[(b"sRGB", b"\0")] * 2), "huge length": good[:33] + b"\xff\xff\xff\xff" + good[37:]}.items():
        assert share.clean_picture(bad, size) is None, name
    for at in range(len(good)):         # any one byte changed, or cut off there
        assert share.clean_picture(good[:at] + bytes([good[at] ^ 0x41]) + good[at + 1:], size) is None, at
        assert share.clean_picture(good[:at], size) is None, at


def test_the_same_sum_as_the_other_side(t):
    """Worked out with `addon_sum` of the render program (drawer.py at cd33d19) over the same folder."""
    sample = HERE / "drawing-sample"
    want = "6f6babd67a0991a1dd7b54d24f66f713a902fabaea1d2c3e417121cda23a8145"
    assert share.sum_of(sample) == want, share.sum_of(sample)
    shutil.copytree(sample, t / "s")
    for f in (t / "s").rglob("*.py"):       # as another system would write it
        f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    (t / "s/__pycache__").mkdir()
    (t / "s/__pycache__/x.pyc").write_bytes(b"x")
    assert share.sum_of(t / "s") == want
    (t / "s/deeper/empty.py").unlink()
    assert share.sum_of(t / "s") != want
    drawn = Path(render.__file__).resolve().parent      # sharing itself changes no picture, so a repair there leaves older pictures good
    assert share.drawing() == share.sum_of(drawn) and drawn not in Path(share.__file__).resolve().parents


def test_where_it_was_saved(t):
    """A render's folder is called after the shot, so a saved scene doesn't keep it, on any drive."""
    raw = Path("D:/Renders/2026-12-27-somebody/versions/001-a/.scene-1.blend.raw")
    data = bytearray(b"GLOB" + str(raw).encode() + b"\0next" + raw.as_posix().encode() + b"\0//../../base/textures/a.png\0")
    size = len(data)
    world.without_place(data, raw)
    assert len(data) == size and b"somebody" not in data and b"next" in data and b"//../../base/textures/a.png" in data


exec(compile(orders[orders.index("failed = 0\n"):].replace("orders: ", "sharing: "), str(HERE / "share_test.py"), "exec"))
