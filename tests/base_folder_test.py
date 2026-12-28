"""Inside Blender: blender --background --factory-startup --python tests/base_folder_test.py. When a shot's base scene is made again, nothing the
user changed or put there is lost, and a rename Windows refuses leaves the folder as it was. Nothing is drawn."""
import json
import os
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "addon/worker"), str(HERE)]
import made_up_shot
from sightline_blender import files, folder as folders, look, world
from sightline_blender.files import Job, Stop, read_json, sha256, write_json
from sightline_blender.folder import Folder

LOCAL, imports = {"made": "up", "game": "no-game", "source2viewer": "no-tool"}, []


def fake_import(render_dir, local, job, base, shot, scratch):
    """A box with a picture of its own: another one each time."""
    imports.append(1)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    picture = bpy.data.images.new("wall", 8, 8)
    picture.pixels.foreach_set([len(imports) % 50 / 50, len(imports) // 50 / 50, 0.2, 1.0] * 64)
    file = render_dir.parent / f"{render_dir.name}-wall-{len(imports)}.png"      # as the real ones, outside what is cleared after a try
    picture.filepath_raw, picture.file_format = str(file), "PNG"
    picture.save()
    paint = bpy.data.materials.new("wall")
    paint.use_nodes = True
    paint.node_tree.nodes.new("ShaderNodeTexImage").image = bpy.data.images.load(str(file))
    bpy.ops.mesh.primitive_cube_add()
    bpy.context.object.data.materials.append(paint)
    return {"players": 0, "players_without_a_model": []}


world.import_shot = fake_import
world.absent.leave_out = lambda shot, local: None
world.doors.apply = lambda shot, local: ""
world.mapfix.apply = lambda scene, shot, local: None
look.apply = lambda *_: None
made = 0


def shot(t):
    """A render folder with a version whose scene is made, but no picture drawn."""
    global made
    made += 1
    out = t / f"r{made}"
    made_up_shot.write(out / "shot")
    folder = Folder(out, HERE.parent / "addon")
    folder.about["needs"] = {"import_gb": 1, "render_gb": 1, "render_promised_gb": 1, "folder_gb": 0, "cache_gb": 0}
    one = folder.new(["golden-hour"])
    folder.scene(one, LOCAL, Job(out))
    return folder, out, one


def write(path, data):
    if path.exists():
        path.chmod(0o666)
    path.write_bytes(data)


def note(path, value):
    """Change a file of the add-on's as the add-on does."""
    path.chmod(0o666)
    files.own(next(p for p in path.parents if (p / "shot").is_dir())).write_json(path, value)


def of_an_older_blender(info):
    note(info, {**read_json(info), "blender": "4.5.1"})


def as_made(out, name="base"):
    return files.own(out).whole_folder(out / name)


def forget(out):
    """As a folder from before there was a `.made`."""
    (out / ".made").unlink()
    files._OWN.clear()


def stops(call, words):
    try:
        call()
    except Stop as error:
        assert words in f"{error} {error.details}", error
    else:
        raise AssertionError(f"it didn't stop: {words}")


def left(out):
    return sorted(p.name for p in out.iterdir() if p.name.startswith((".", "base")) and p.name != ".made")


def test_kept(t):
    """What the user changed or added is still there after a Blender update, after info.json was lost or broken, and after the scene was."""
    def older(base): of_an_older_blender(base / "info.json")
    def gone(base): (base / "info.json").chmod(0o666), (base / "info.json").unlink()
    def broken(base): write(base / "info.json", b"{half")
    def no_scene(base): (base / "scene.blend").chmod(0o666), (base / "scene.blend").unlink()
    for why in (older, gone, broken, no_scene):
        for name in ("scene.blend", "my-scene.blend", "textures/mine.png", "a picture", "info.json"):
            if why is no_scene and name == "scene.blend" or why is not older and name == "info.json":
                continue
            folder, out, _ = shot(t)
            base = out / "base"
            if name == "a picture":
                name = "textures/" + next((base / "textures").iterdir()).name
            if name == "info.json":         # something added to it
                (base / name).chmod(0o666)
                write_json(base / name, {**read_json(base / name), "blender": "4.5.1", "mine": "by hand"})
            else:
                write(base / name, b"by hand")
                why(base)
            again = folder.new(["night"])
            folder.scene(again, LOCAL, Job(out))
            kept = out / "base-kept-1"
            assert b"by hand" in (kept / name).read_bytes(), (why.__name__, name, left(out))
            assert "base-kept-1" in folder.receipt(again)["note"], "nobody was told"
            assert left(out) == ["base", "base-kept-1"], left(out)
            assert world.info_of(base) and (name.startswith("textures") or as_made(out))


def test_not_kept(t):
    """What is only the add-on's own takes no room twice, and earlier versions keep their pictures: more than once."""
    folder, out, one = shot(t)
    pictures = {p.name for p in (out / "base/textures").iterdir()}
    for look_, count in (("night", 2), ("golden-hour", 3)):
        of_an_older_blender(out / "base/info.json")
        folder.scene(folder.new([look_], changes=[{"finish": {"exposure": count / 10}}]), LOCAL, Job(out))
        assert left(out) == ["base"] and as_made(out), left(out)
        now = {p.name for p in (out / "base/textures").iterdir()}
        assert pictures < now and len(now) == count, now
        pictures = now
    folder.scene(one, LOCAL, Job(out))
    assert not world.lost_textures(out)


def test_anew(t):
    """Asked for, the shot is imported again though its scene is fine: for a version of its own, once, and the versions there are stay as they were."""
    folder, out, one = shot(t)
    info, were = out / "base/info.json", {f: f.read_bytes() for f in one.rglob("*") if f.is_file() and f.name != "receipt.json"}
    first = read_json(info)["scene"]["sha256"]
    folder.anew = True
    two = folder.new(["golden-hour"], no_scene=True)        # the very same look
    count = len(imports)
    folder.scene(two, LOCAL, Job(out))
    assert two != one and len(imports) == count + 1 and read_json(info)["earlier"] == [first] and left(out) == ["base"]
    for f, data in were.items():
        assert f.read_bytes() == data, f
    folder.scene(one, LOCAL, Job(out))
    folder.scene(folder.new(["night"]), LOCAL, Job(out))
    assert len(imports) == count + 1 and not world.lost_textures(out), "imported once more, or a picture of the first version is gone"
    # A player's view whose recording is gone: nothing is touched, and Sightline is told that it takes one.
    wanted, folder.anew, now = folders.pov.wanted, True, sha256(out / "base/scene.blend")
    folders.pov.wanted = lambda shot: True
    try:
        folder.scene(folder.new(["night"], no_scene=True), LOCAL, Job(out))
    except folders.NoRecording:
        pass
    else:
        raise AssertionError("it went on without a recording")
    finally:
        folders.pov.wanted = wanted
    assert sha256(out / "base/scene.blend") == now and left(out) == ["base"]


def test_changed_scene_with_this_blender(t):
    """It is never used. Where it can be made again it is, and what was changed is kept; elsewhere the run stops. The same with a picture that is gone."""
    folder, out, _ = shot(t)
    write(out / "base/scene.blend", b"by hand")
    stops(lambda: folder.scene(folder.new(["night"]), {}, Job(out)), "put the original back")
    assert (out / "base/scene.blend").read_bytes() == b"by hand" and left(out) == ["base"]
    folder.scene(folder.versions()[-1], LOCAL, Job(out))
    assert (out / "base-kept-1/scene.blend").read_bytes() == b"by hand" and left(out) == ["base", "base-kept-1"]
    folder, out, _ = shot(t)
    for f in (out / "base/textures").iterdir():
        f.chmod(0o666)
        f.unlink()
    folder.scene(folder.new(["night"]), LOCAL, Job(out))
    assert not world.lost_textures(out) and left(out) == ["base"], left(out)


def test_refused_rename(t):
    """Something has a file of the new scene open: the old folder is back, the finished version still opens, and the next start goes through."""
    folder, out, one = shot(t)
    was = {p.relative_to(out).as_posix(): sha256(p) for p in (out / "base").rglob("*") if p.is_file()}
    of_an_older_blender(out / "base/info.json")
    move, held = files.move, []

    def moved(folder_, to, seconds=20):
        if folder_.parent.name.startswith(".work-") and not held:
            held.append((folder_ / "scene.blend").open("rb"))
        return move(folder_, to, 0.2)

    files.move = moved
    night = folder.new(["night"])
    try:
        folder.scene(night, LOCAL, Job(out))
    except Stop as error:
        assert "Nothing was lost" in str(error), error
    except OSError as error:
        raise AssertionError(f"not told: {error}, {left(out)}")
    else:
        raise AssertionError("the open file was moved")
    finally:
        files.move = move
        [f.close() for f in held]
    del was["base/info.json"]
    assert all(sha256(out / name) == had for name, had in was.items()), left(out)
    folder.scene(one, LOCAL, Job(out))
    folder.scene(night, LOCAL, Job(out))
    assert read_json(out / "base/info.json")["blender"] == bpy.app.version_string
    assert [p for p in left(out) if not p.startswith(".work")] == ["base"], left(out)

    # A short hold is waited out.
    of_an_older_blender(out / "base/info.json")
    import threading
    f = (out / "base/scene.blend").open("rb")
    threading.Timer(1.5, f.close).start()
    folder.scene(folder.new(["night"], changes=[{"finish": {"exposure": 0.3}}]), LOCAL, Job(out))
    assert left(out)[-1] == "base" and world.BEFORE not in left(out), left(out)


def test_cut_off(t):
    """The PC went off between the two renames, or before the old folder was dealt with."""
    folder, out, one = shot(t)
    base, before = out / "base", out / world.BEFORE
    base.rename(before)
    world.settle(out)
    assert left(out) == ["base"]
    folder.scene(one, LOCAL, Job(out))
    shutil.copytree(base, before)
    world.settle(out)
    assert left(out) == ["base"], left(out)
    shutil.copytree(base, out / world.THEIRS)          # judged before the PC went off
    world.settle(out)
    assert left(out) == ["base", "base-kept-1"], left(out)
    (out / "base-kept-1").rename(out / world.THEIRS)
    base.rename(before)
    world.settle(out)
    assert left(out) == ["base", "base-kept-1"], left(out)
    for f in (out / "base-kept-1").rglob("*"):
        f.chmod(0o777 if f.is_dir() else 0o666)
    shutil.rmtree(out / "base-kept-1")
    shutil.copytree(base, before)
    write(before / "my.blend", b"mine")
    (out / "base-kept-1").mkdir()
    world.settle(out)
    assert (out / "base-kept-2/my.blend").read_bytes() == b"mine" and left(out) == ["base", "base-kept-1", "base-kept-2"]


def test_version_of_another_blender(t):
    """After an update, pressing Render with the same look makes a new version instead of stopping at the old one each time."""
    folder, out, mine = shot(t)
    assert folder.new(["golden-hour"], by="Sightline") == mine
    write_json(mine / "scene.json", {**read_json(mine / "scene.json"), "blender": "4.5.1"})
    of_an_older_blender(out / "base/info.json")
    again = folder.new(["golden-hour"], by="Sightline")
    assert again != mine, "the version of another Blender was taken again"
    folder.scene(again, LOCAL, Job(out))
    assert (mine / "scene.blend").is_file()


def test_recording_told(t):
    """A run given a recording says that it isn't needed any more, also when its version's scene was there."""
    folder, out, one = shot(t)
    (t / "rec/work").mkdir(parents=True)
    job = Job(out)
    folder.scene(one, {**LOCAL, "recording": str(t / "rec")}, job)
    assert job.state.get("recording_used") is True and not (t / "rec/work").exists()


def test_scene_without_a_note(t):
    """A version's scene that nothing says the origin of isn't written over."""
    folder, out, one = shot(t)
    write(one / "scene.blend", b"mine")
    (one / "scene.json").unlink()
    folder.scene(one, LOCAL, Job(out))
    assert (one / "scene-kept-1.blend").read_bytes() == b"mine" and read_json(one / "scene.json")["sha256"] == sha256(one / "scene.blend")
    # The add-on's own is made again without a second copy: a run that ended before or after its scene was in place.
    (one / "scene.json").unlink()
    folder.scene(one, LOCAL, Job(out))
    had = read_json(one / "scene.json")
    write_json(one / "scene.json", {**had, "sha256": "0" * 64})
    folder.scene(one, LOCAL, Job(out))
    assert not read_json(one / "scene.json")["by_hand"]
    assert sorted(p.name for p in one.glob("scene*.blend")) == ["scene-kept-1.blend", "scene.blend"], list(one.iterdir())


def by_hand(folder, out, version):
    """The user opens the version in Blender, adds something and saves; then it is previewed once."""
    bpy.ops.wm.open_mainfile(filepath=str(version / "scene.blend"))
    bpy.data.objects.new("made by hand", None).use_fake_user = True
    bpy.ops.wm.save_as_mainfile(filepath=str(version / "scene.blend"), compress=True)
    had = sha256(version / "scene.blend")
    folder.scene(version, LOCAL, Job(out))
    assert read_json(version / "scene.json")["by_hand"] is True and sha256(version / "scene.blend") == had, "it was saved again"
    return had


def test_scene_by_hand(t):
    """A scene changed by hand and previewed once is never made again: not for other settings, and not for a base folder that got lost."""
    for how in ("a copy", "itself"):
        folder, out, one = shot(t)
        mine = folder.new(parent=one.name[:3], copy_scene=True) if how == "a copy" else one
        had = by_hand(folder, out, mine)
        settings = (mine / "settings.json").read_bytes()
        write_json(mine / "settings.json", {**read_json(mine / "settings.json"), "finish": {"exposure": 0.7}})
        stops(lambda: folder.scene(mine, LOCAL, Job(out)), "Your scene is safe")
        assert sha256(mine / "scene.blend") == had
        write(mine / "settings.json", settings)
        write(out / "base/info.json", b"{half")
        folder.scene(folder.new(["night"]), LOCAL, Job(out))
        folder.scene(mine, LOCAL, Job(out))
        assert sha256(mine / "scene.blend") == had and "made by hand" in bpy.data.objects
        # The same for one that was made before the settings had a sum of their own.
        write_json(mine / "scene.json", {k: v for k, v in read_json(mine / "scene.json").items() if k != "chosen"})
        stops(lambda: folder.scene(mine, LOCAL, Job(out)), "Your scene is safe")
        assert sha256(mine / "scene.blend") == had
        # And a copy of it, whose other settings come before its first preview.
        copy = folder.new(parent=mine.name[:3], copy_scene=True)
        write_json(copy / "settings.json", {**read_json(copy / "settings.json"), "finish": {"exposure": 0.7}})
        stops(lambda: folder.scene(copy, LOCAL, Job(out)), "Your scene is safe")


def test_cannot_be_read_now(t):
    """A file somebody holds isn't a file that isn't there."""
    folder, out, one = shot(t)
    small, tries = files.small, []

    def held(path):
        if path.name == "info.json":
            tries.append(path)
            raise PermissionError
        return small(path)

    files.small = held
    try:
        stops(lambda: folder.scene(folder.new(["night"]), LOCAL, Job(out)), "can't be read right now")
    finally:
        files.small = small
    assert len(tries) > 2 and left(out) == ["base"] and as_made(out)


def test_odd_info(t):
    """What `base/info.json` holds in a stranger's folder ends in no error, and a start sorts out what is left of a swap."""
    folder, out, one = shot(t)
    good = read_json(out / "base/info.json")
    for odd in ([], "x", 3, None, {}, {**good, "textures": []}, {**good, "textures": "x"}, {**good, "textures": {"a": 1}}, {**good, "scene": []},
                {**good, "blender": 5}, {**good, "notes": [1]}, {**good, "earlier": 4}):
        write(out / "base/info.json", b"")
        write_json(out / "base/info.json", odd)
        assert world.info_of(out / "base") is None, odd
        if not (out / world.BEFORE).exists():
            shutil.copytree(out / "base", out / world.BEFORE)
        world.settle(out)
        folder.receipt(one)
        assert left(out)[-1].startswith("base-kept"), left(out)
        for f in (kept := out / left(out)[-1]).rglob("*"):
            f.chmod(0o777 if f.is_dir() else 0o666)
        shutil.rmtree(kept)


def test_rebuilt_often(t):
    """A picture changed by hand is kept once, with the folder it was in, and not again each time."""
    folder, out, one = shot(t)
    picture = next((out / "base/textures").iterdir())
    write(picture, b"by hand")
    for n in range(3):
        of_an_older_blender(out / "base/info.json")
        folder.scene(folder.new(["night"], changes=[{"finish": {"exposure": n / 10}}]), LOCAL, Job(out))
        assert left(out) == ["base", "base-kept-1"], left(out)
        assert (out / "base/textures" / picture.name).read_bytes() == b"by hand"


def test_ended_while_deleting(t):
    """What is left of the add-on's own old folder isn't taken for the user's."""
    folder, out, one = shot(t)
    shutil.copytree(out / "base", out / world.BEFORE)
    (out / world.BEFORE / "info.json").chmod(0o666)
    (out / world.BEFORE / "info.json").unlink()
    world.settle(out)
    assert left(out) == ["base"], left(out)


def test_tools_and_guide(t):
    """What somebody changed or added in tools/ or START_HERE.md is kept; the add-on's own is replaced without a trace."""
    folder, out, one = shot(t)
    tools = out / "tools"
    folder.guide()
    folder.guide()
    kept = lambda: sorted(p.relative_to(out).as_posix() for p in out.rglob("*-kept-*") if "kept-" not in p.parent.name)
    assert not kept(), kept()
    (tools / "worker/__pycache__").mkdir()
    (tools / "worker/__pycache__/run.pyc").write_bytes(b"x")
    (tools / "presets/mood/mine.json").write_text("{}")
    (out / "START_HERE.md").write_text("my notes")
    (tools / "settings.json").write_text("{}")
    folder.guide()
    assert kept() == ["START_HERE-kept-1.md", "tools/settings-kept-1.json"], kept()
    assert (tools / "presets/mood/mine.json").is_file() and (out / "START_HERE-kept-1.md").read_text() == "my notes"
    # A look that this PC's Sightline doesn't have any more stays, whoever wrote it there. One changed here isn't left beside the new one.
    looks = t / "looks"
    (looks / "mood").mkdir(parents=True)
    write(looks / "mood/my-look.json", json.dumps({**read_json(folder.addon / "presets/mood/night.json"), "label": "My look"}).encode())
    with_looks = Folder(out, folder.addon, looks)
    with_looks.new(["my-look"])
    with_looks.guide()
    look = (tools / "presets/mood/my-look.json").read_bytes()
    folder.guide()
    assert (tools / "presets/mood/my-look.json").read_bytes() == look
    write(tools / "presets/mood/night.json", b"{}")
    folder.guide()
    assert kept()[1:] == ["tools/presets-mood-night-kept-1.json", "tools/settings-kept-1.json"], kept()
    assert (tools / "presets/mood/night.json").read_bytes() == (folder.addon / "presets/mood/night.json").read_bytes()
    # A folder from before there was a list: its tools go aside as a whole, with the pictures copied that scenes read.
    folder, out, one = shot(t)
    write(out / "tools/textures/an-old-one.png", b"x")
    (out / "START_HERE.md").write_text("an older one")
    forget(out)
    folder.guide()
    assert kept() == ["START_HERE-kept-1.md", "tools-kept-1"] and (out / "tools/textures/an-old-one.png").is_file(), kept()
    assert folder.new(["night"]) and (out / "tools/worker/run.py").is_file()
    # The run that set them aside was cut off before it had copied the pictures back.
    shutil.rmtree(out / "tools")
    folder.guide()
    assert (out / "tools/textures/an-old-one.png").is_file()


def test_preview_and_frames(t):
    """Something of the user's in preview/, and a finished picture touched up by hand, make way instead of being lost."""
    from sightline_blender import render
    folder, out, one = shot(t)
    own = files.own(out)

    def draw(where, text):
        part = where.with_name(".part")
        where.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(text)
        own.put(part, where, render.drawn(one, 1))

    draw(one / "preview/sheet.png", b"1")
    own.clear(one / "preview")
    assert not list(one.glob("preview*"))
    draw(one / "preview/sheet.png", b"2")
    write(one / "preview/better.png", b"mine")
    assert own.clear(one / "preview").name == "preview-kept-1" and (one / "preview-kept-1/better.png").is_file()
    frame = one / "frames/000001.png"
    draw(frame, b"a")
    draw(frame, b"b")
    assert len(list(frame.parent.iterdir())) == 1
    write(frame, b"touched up")
    draw(frame, b"c")
    assert (frame.parent / "000001-kept-1.png").read_bytes() == b"touched up" and frame.read_bytes() == b"c"
    # Drawn before there was a list, as its record says.
    forget(out)
    own = files.own(out)
    (one / "records").mkdir()
    write_json(one / "records/000001.json", {"sha256": sha256(frame)})
    draw(frame, b"d")
    assert len(list(frame.parent.iterdir())) == 2
    write_json(one / "receipt.json", {"details": {"video": {"sha256": "ab"}}})
    assert folder.clip_of(one) == ["ab"]
    folder.receipt(one)
    assert folder.clip_of(one) == []
    job = Job(out)
    own.kept[:] = ["a", "b"]
    job.finish("done", "Ready.")
    assert job.state["message"].endswith("was kept: a, b."), job.state["message"]


def test_failed_run(t):
    """A version whose first run failed goes, but not with settings that were changed during that run."""
    import run
    for changed in (False, True):
        folder, out, one = shot(t)
        two = folder.new(["night"], by="Sightline")
        (two / "Thumbs.db").write_bytes(b"x")
        had = (two / "settings.json").read_bytes() + (b" " if changed else b"")
        if changed:
            write(two / "settings.json", had)
        run.unmake(one, out)
        run.unmake(two, out)
        assert (one / "scene.blend").is_file() and two.exists() is changed
        assert not changed or (two / "settings.json").read_bytes() == had and files.own(out).kept == [f"versions/{two.name}"]
    folder, out, one = shot(t)
    two = folder.new(["night"], by="Sightline")
    had = sorted(p.name for p in two.iterdir())
    with open(two / "settings.json", "rb"):     # Windows keeps an open file: then all of it stays, not that file alone
        run.unmake(two, out)
    assert sorted(p.name for p in two.iterdir()) == had and files.own(out).kept == [f"versions/{two.name}"]
    run.unmake(two, out)
    assert not two.exists() and not list(out.glob(".work-gone-*"))


def test_held_list(t):
    """`.made`, or a file, that can't be read for a moment is waited for. One that can't be read at all stops the run, and nothing is moved."""
    folder, out, one = shot(t)
    folder.guide()
    there = lambda: sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.name not in ("progress.json", "cancel"))
    before = there()
    reads, wait, tries = Path.read_text, files.time.sleep, [2]

    def held(path, *a, **k):
        if path.name == ".made" and tries[0] > 0:
            tries[0] -= 1
            raise PermissionError
        return reads(path, *a, **k)

    Path.read_text, files.time.sleep = held, lambda s: None
    try:
        files._OWN.clear()
        folder.guide()
        files._OWN.clear()
        tries[0] = 99
        stops(folder.guide, "can't be read")
        job = Job(out)
        job.finish("failed", "It failed.")       # and the run can still say so
    finally:
        Path.read_text, files.time.sleep = reads, wait
    files._OWN.clear()
    assert there() == before, set(there()) ^ set(before)


def test_held_file(t):
    """The same for one of the add-on's files: held isn't changed, so it isn't moved aside."""
    folder, out, one = shot(t)
    folder.guide()
    sums, wait, tries = files.sha256, files.time.sleep, [2]

    def held(path):
        if Path(path).name == "START_HERE.md" and tries[0] > 0:
            tries[0] -= 1
            raise PermissionError
        return sums(path)

    files.sha256, files.time.sleep = held, lambda s: None
    try:
        assert files.own(out).mine(out / "START_HERE.md")
        tries[0] = 99
        stops(lambda: files.own(out).mine(out / "START_HERE.md"), "can't be read right now")
        stops(lambda: files.own(out).write_text(out / "START_HERE.md", "new"), "can't be read right now")
    finally:
        files.sha256, files.time.sleep = sums, wait
    assert not list(out.glob("*-kept-*"))


def test_cut_off_new(t):
    """A new version is there whole or not at all."""
    import sightline_blender.folder as module
    folder, out, one = shot(t)
    writes = module.write_json

    def full(path, value):
        if path.name == "version.json":
            raise OSError(28, "No space left on device")
        writes(path, value)

    module.write_json = full
    try:
        folder.new(["night"])
    except OSError:
        pass
    finally:
        module.write_json = writes
    assert [p.name for p in (out / "versions").iterdir()] == [one.name] and not list(out.glob(".work*"))


def test_copy_of_pending_settings(t):
    """A copy of a scene says which settings it goes with, so a change that isn't in the scene yet stops it."""
    folder, out, one = shot(t)
    values = read_json(one / "settings.json")
    write(one / "settings.json", json.dumps(values | {"finish": {"exposure": 0.77}}).encode())
    stops(lambda: folder.new(parent=one.name[:3], copy_scene=True), "Preview it first")
    assert [p.name for p in (out / "versions").iterdir()] == [one.name]


def test_settings_while_importing(t):
    """Settings changed while the map is imported are the ones applied, and those changed after that are applied the next time."""
    folder, out, one = shot(t)
    of_an_older_blender(out / "base/info.json")
    two, applied, real_import, real_apply = folder.new(["night"]), [], world.import_shot, look.apply

    def change(to):
        write_json(two / "settings.json", {**read_json(two / "settings.json"), "finish": {"exposure": to}})

    def importing(*a):
        change(0.7)
        return real_import(*a)

    def applying(shot, values, sky=None):
        applied.append(values["finish"]["exposure"])
        if len(applied) == 1:
            change(0.4)

    world.import_shot, look.apply = importing, applying
    try:
        for _ in range(3):
            folder.scene(two, LOCAL, Job(out))
    finally:
        world.import_shot, look.apply = real_import, real_apply
    assert applied == [0.7, 0.4], applied


def test_finished_and_changed(t):
    """A finished version's scene is read-only. With its frames deleted and another setting it is made again all the same."""
    folder, out, one = shot(t)
    (one / "scene.blend").chmod(0o444)
    had = read_json(one / "scene.json")["chosen"]
    write_json(one / "settings.json", {**read_json(one / "settings.json"), "finish": {"exposure": 0.7}})
    folder.scene(one, LOCAL, Job(out))
    assert read_json(one / "scene.json")["chosen"] != had and not list(one.glob("*-kept-*"))


def test_by_hand_before_an_update(t):
    """A scene made by hand from before the settings had a sum: opening it once notes it, and then a lost base folder doesn't matter."""
    def older(version):
        write_json(version / "scene.json", {k: v for k, v in read_json(version / "scene.json").items() if k != "chosen"})

    folder, out, one = shot(t)
    had = by_hand(folder, out, one)
    older(one)
    folder.scene(one, LOCAL, Job(out))
    assert "chosen" in read_json(one / "scene.json")
    older(one)
    aside = out / "elsewhere"
    (out / "base").rename(aside)
    folder.scene(one, LOCAL, Job(out))
    assert sha256(one / "scene.blend") == had and "chosen" in read_json(one / "scene.json")
    older(one)          # made again meanwhile: now nobody knows whether it was a setting. A copy goes on as it is
    folder.scene(folder.new(["night"]), LOCAL, Job(out))
    stops(lambda: folder.scene(one, LOCAL, Job(out)), "--copy-scene")
    copy = folder.new(parent=one.name[:3], copy_scene=True)
    folder.scene(copy, LOCAL, Job(out))
    assert sha256(copy / "scene.blend") == had


def test_leftovers(t):
    """What the system or a run that was ended leaves in preview/ doesn't make it the user's."""
    folder, out, one = shot(t)
    own = files.own(out)
    for name in ("Thumbs.db", "desktop.ini", ".DS_Store", "frames/.000002-77.part.png", "sheet.png.part"):
        write_in(one / "preview" / name)
    assert own.clear(one / "preview") is None and not (one / "preview").exists()
    for name in ("my.part.txt", "frames/000002.part2.png", ".mine.png"):
        write_in(one / "preview" / name)
        assert own.clear(one / "preview") is not None, name


def write_in(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")


def test_file_output(t):
    """The scene's own File Output nodes: nothing from a preview, a file for each finished frame, and never over somebody's own."""
    from sightline_blender import render
    folder, out, one = shot(t)
    bpy.ops.wm.read_factory_settings()
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 64, 36, 100
    tree = scene.compositing_node_group = bpy.data.node_groups.new("out", "CompositorNodeTree")
    layers, node = tree.nodes.new("CompositorNodeRLayers"), tree.nodes.new("CompositorNodeOutputFile")
    node.directory, node.file_name, node.format.media_type = "//passes", "p_", "IMAGE"
    node.file_output_items.new("RGBA", "Image")
    tree.links.new(layers.outputs["Image"], node.inputs[0])
    bpy.ops.wm.save_as_mainfile(filepath=str(one / "scene.blend"))
    write_in(one / "passes/p_Image0002.png")
    names = lambda: sorted(p.relative_to(one).as_posix() for p in (one / "passes").iterdir())
    render.render(one, [1, 2], [], "a", Job(out), "a card")
    assert names() == ["passes/p_Image0001.png", "passes/p_Image0002-kept-1.png", "passes/p_Image0002.png"], names()
    assert (one / "passes/p_Image0002-kept-1.png").read_bytes() == b"x" and node.directory == "//passes" and not list(out.glob(".work*"))
    drawn = sha256(one / "passes/p_Image0002.png")
    scene.render.resolution_percentage = 50
    render.render(one, [2], [], "b", Job(out), "a card")        # its own, drawn again: replaced
    assert sha256(one / "passes/p_Image0002.png") != drawn and len(names()) == 3
    node.file_name = "q_####"
    render.render(one, [3], [], "b", Job(out), "a card")
    assert names()[-1] == "passes/q_0003Image.png", names()
    node.file_name = "p_"
    for own in ("preview", "frames"):           # the add-on's own folders: there a preview would clear them, or they would be taken for frames
        node.directory = f"//{own}"
        render.render(one, [1], [], own, Job(out), "a card")
        assert (one / f"passes/{own}/p_Image0001.png").is_file() and not (one / own / "p_Image0001.png").exists()
    two = folder.new(["night"])
    for to in ("//../../passes", str(two / "passes"), "//../../"):      # in the render's folder, but not this version's to write in
        node.directory = to
        render.render(one, [1], [], to, Job(out), "a card")
    assert not (out / "passes").exists() and not (two / "passes").exists() and not list(out.glob("p_*")), list(out.iterdir())
    assert sum(1 for _ in (one / "passes").rglob("p_Image0001.png")) == 5, sorted((one / "passes").rglob("p_*"))
    node.directory = "//passes"
    was = {p: p.stat().st_mtime_ns for p in one.rglob("*") if p.is_file() and p.parent.name == "passes"}
    render.quiet(scene)
    render.render(one, [1, 2, 3], [], "c", Job(out), "a card")
    assert was == {p: p.stat().st_mtime_ns for p in one.rglob("*") if p.is_file() and p.parent.name == "passes"}


def test_nobodys_name(t):
    """A saved scene names no home folder: not where a packed picture came from, not by a path that leads up and over, nor one outside of Users."""
    import zstandard
    home = Path.home
    for where in ("C:/Users/Somebody", "Q:/Profiles/Somebody"):
        Path.home = staticmethod(lambda: Path(where))
        try:
            bpy.ops.wm.read_factory_settings(use_empty=True)
            inside = "/".join(Path(where).parts[1:])
            first = bpy.data.images.new("first", 4, 4)
            first.filepath_raw, first.file_format = str(t / "first.png"), "PNG"
            first.save()
            bpy.data.images.remove(first)
            for n, name in enumerate((f"{where}/pic.png", "//..\\..\\" + inside.replace("/", "\\") + "\\pic.png", f"//../../{inside}/pic.png", where.replace("/", "\\") + "\\a b.png", where.upper().replace("/", "\\") + "\\pic.png")):
                picture = bpy.data.images.load(str(t / "first.png"), check_existing=False)
                picture.pack()
                picture.use_fake_user = True
                picture.filepath_raw = name
                picture.packed_files[0].filepath = name
            bpy.context.scene["note"] = f"{where}/notes.txt"
            ordinary = ["//../base/textures/Users.png", "//pictures/home/wood.png", "//home/wood.png", "//../../stuff/Users/wood.png", "https://example.org/home/page"]
            for n, name in enumerate(ordinary):         # a folder that is only called like one, inside the render's own
                bpy.context.scene[f"kept{n}"] = name
            first = bpy.data.images.new("photo", 4, 4)
            first.filepath_raw, first.file_format = str(t / "photo.jpg"), "JPEG"
            first.save()
            bpy.data.images.remove(first)
            photo, text = (t / "photo.jpg").read_bytes(), f"<x>{where}/a.psd</x>".encode()
            (t / "photo.jpg").write_bytes(photo[:2] + b"\xff\xe1" + (len(text) + 2).to_bytes(2, "big") + text + photo[2:])      # as a camera or a program notes it
            noted = bpy.data.images.load(str(t / "photo.jpg"))
            noted.pack()
            noted.use_fake_user = True
            bpy.context.scene["long"] = f"{where}/a.psd" + " " * 2000
            world.save(t / "named.blend")
            data = zstandard.ZstdDecompressor().stream_reader((t / "named.blend").open("rb"), read_across_frames=True).read()
            assert b"somebody" not in data.lower() and all(name.encode() + b"\0" in data for name in ordinary)
            assert b"</x>" + photo[2:] in data, "the picture behind its note"
            assert not world.notes_of_this_pc(t / "named.blend")
            bpy.ops.wm.save_as_mainfile(filepath=str(t / "by-hand.blend"))
            assert world.notes_of_this_pc(t / "by-hand.blend")      # and one that does is found
            for case in (str.upper, str.lower):
                (t / "loud.blend").write_bytes(b"BLENDER " + case(where).replace("/", "\\").encode() + b"\\x.png\0")
                assert world.notes_of_this_pc(t / "loud.blend"), case
            bpy.ops.wm.open_mainfile(filepath=str(t / "named.blend"))
            assert len(bpy.data.images) == 6 and all(i.packed_file and len(i.pixels) == 64 for i in bpy.data.images)
            paths = {p for i in bpy.data.images for p in (i.filepath, i.packed_files[0].filepath)}
            assert paths == {"//pic.png", "//a b.png", "//photo.jpg"}, paths       # its name is left, and not a piece of where it was
            assert not bpy.context.scene["note"].strip("\0"), bpy.context.scene["note"]        # nor the drive
        finally:
            Path.home = home


def test_without_the_maps_light(t):
    """The importer goes on when the light stored in a map can't be read. The version's card then says why it is dark."""
    assert "darker than in the game" in world.unlit([{}, {"mvm_baked_lightmap_triangles": 0}])
    assert world.unlit([{}, {"mvm_baked_lightmap_triangles": 5}]) == ""


def test_list_cut_off(t):
    """The PC went off in the middle of a line of `.made`: the next line stands by itself."""
    own = files.Own(t)
    own.note("a b.txt", "1" * 64)
    with (t / ".made").open("a") as f:
        f.write("2222 half")
    again = files.Own(t)
    again.note("c.txt", "3" * 64)
    assert files.Own(t).sums["a b.txt"] == {"1" * 64} and files.Own(t).sums["c.txt"] == {"3" * 64}


code = 0
with TemporaryDirectory(ignore_cleanup_errors=True) as t:
    t = Path(t).resolve()
    for name, test in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
        try:
            test(t)
            print("ok", name, flush=True)
        except BaseException as error:
            import traceback
            traceback.print_exc()
            print("FAILS", name, type(error).__name__, str(error)[:200], flush=True)
            code = 1
    for f in t.rglob("*"):
        f.chmod(0o777 if f.is_dir() else 0o666)
print("base folder: failed" if code else "base folder: passed", flush=True)
os._exit(code)
