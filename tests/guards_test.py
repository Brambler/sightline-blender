"""Inside Blender: blender --background --factory-startup --python tests/guards_test.py. What a stranger's render folder, look or cache can't make the add-on do."""
import _winapi
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon/worker"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import made_up_shot
import run
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon/pov"))
import game_files
from sightline_blender import absent, files, folder, keep_look, lifelike, look, parcel, take, world


def refused(what, call):
    try:
        call()
    except files.Stop as e:
        return str(e)
    raise SystemExit(f"{what} was taken")


def put(path, size=10):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


with TemporaryDirectory() as t:
    t = Path(t).resolve()

    # Links and junctions, at any depth, named by their place in the folder.
    mine, render = put(t / "elsewhere/mine.txt"), t / "render"
    (render / "versions/001").mkdir(parents=True)
    files.refuse_links(render)
    for place in ("tools", "versions/001/frames"):
        _winapi.CreateJunction(str(mine.parent), str(render / place))
        assert str(Path(place)) in refused("a junction", lambda: files.refuse_links(render))
        os.rmdir(render / place)
    files.refuse_links(render)
    assert mine.is_file()

    # The cache is kept small only where it is the add-on's, and only by what no run needs.
    cache = t / "cache"
    old, new = put(cache / "maps/a.glb", 3_000_000), put(cache / "newer/b.glb", 1_000_000)
    os.environ["SIGHTLINE_BLENDER_PROGRAM"] = str(os.getpid())
    run.with_its_program()                       # as at every start: it takes the number out of what this Blender's own children get
    note, half = put(cache / f"run-{os.getpid()}"), put(cache / "map-export-7/c.glb", 3_000_000)
    os.utime(old.parent, (1, 1))
    os.utime(old, (1, 1))
    world.trim_cache(cache, .002)
    assert old.exists(), "a folder without Sightline's file was cleared"
    mark = put(cache / world.MARK)
    os.utime(mark, (1, 1))
    other = put(cache / "run-2")
    world.trim_cache(cache, .002)
    assert old.exists(), "cleared while another run was at work"
    other.unlink()
    _winapi.CreateJunction(str(mine.parent), str(cache / "linked"))
    world.trim_cache(cache, .002)
    assert not old.exists() and all(f.exists() for f in (new, note, half, mark, mine)), list(cache.iterdir())
    world.trim_cache(cache, 0)
    assert not new.exists() and all(f.exists() for f in (note, half, mark, mine)), list(cache.iterdir())
    os.rmdir(cache / "linked")

    # A scene's output nodes keep to the render folder.
    tree = bpy.data.node_groups.new("out", "CompositorNodeTree")
    bpy.context.scene.compositing_node_group = tree
    n = tree.nodes.new("CompositorNodeOutputFile")
    n.directory, n.file_name = str(render / "passes"), "depth"
    parcel.writes_inside(render)
    n.file_output_items.new("RGBA", "C:/out")
    refused("a slot on another drive", lambda: parcel.writes_inside(render))
    n.file_output_items.clear()
    for name in ("../x", "C:/x", "/x", "a/../../x"):
        n.file_name = name
        refused(name, lambda: parcel.writes_inside(render))
    n.file_name = "depth"
    for where in (t / "elsewhere", render.parent, Path(str(render) + "-2")):
        n.directory = str(where)
        refused(str(where), lambda: parcel.writes_inside(render))
    n.mute = True
    parcel.writes_inside(render)

    # It names no other computer: Blender itself would ask there for the picture.
    here = bpy.data.images.new("wall", 4, 4)
    here.source, here.filepath_raw = "FILE", str(render / "wall.png")
    parcel.reads_no_other_pc(render)
    there = bpy.data.images.new("far", 4, 4)
    there.source, there.filepath_raw = "FILE", r"\\nowhere.invalid\share\far.png"
    refused("a picture on another computer", lambda: parcel.reads_no_other_pc(render))
    parcel.reads_no_other_pc(Path(r"\\nowhere.invalid\share"))        # the render folder itself may be there
    there.filepath_raw = "//../wall.png"
    parcel.reads_no_other_pc(render)

    # Code inside a scene: only for whoever works in the folder themselves.
    def by_button(call):
        os.environ["SIGHTLINE_ADDON_RUN"] = "x"
        try:
            return call()
        finally:
            del os.environ["SIGHTLINE_ADDON_RUN"]

    def check():
        parcel.check_opened(render)
    by_button(check)
    m = bpy.data.materials.new("coded")
    m.use_nodes = True
    s = m.node_tree.nodes.new("ShaderNodeScript")
    check()
    refused("a script node", lambda: by_button(check))
    m.node_tree.nodes.remove(s)
    f = bpy.context.scene.view_layers[0].freestyle_settings
    f.modules.new()
    check()
    refused("a Freestyle script", lambda: by_button(check))
    f.modules.remove(f.modules[0])
    c = bpy.data.cameras.new("coded")
    c.type = "CUSTOM"
    refused("a camera with code", lambda: by_button(check))
    bpy.data.cameras.remove(c)
    line = bpy.data.linestyles.new("coded")
    line.use_nodes = True
    s = line.node_tree.nodes.new("ShaderNodeScript")
    refused("a script node in a line style", lambda: by_button(check))
    bpy.data.linestyles.remove(line)
    by_button(check)

    # A scene is read for other computers' names before Blender opens it, wherever in it the name stands.
    saved = t / "named/x/scene.blend"
    saved.parent.mkdir(parents=True)
    group = bpy.data.node_groups.new("import", "GeometryNodeTree")
    group.use_fake_user = True                        # else it isn't saved
    text = group.nodes.new("FunctionNodeInputString")
    for name, bad in ((r"\\pc.invalid\share\a.obj", True), ("//pc.invalid/share/a.obj", True), (r"\/10.0.0.7\x y\a.obj", True),
                      (r"\\?\UNC\pc.invalid\share\a.obj", True), (r"\\?\unc\pc\share\a.obj", True), ("//?/UNC/pc.invalid/share/a.obj", True), (r"\\.\UNC\pc\share\a.obj", True),
                      (r"\\?\D:\a.obj", True), (r"\\?\GLOBALROOT\Device\Mup\pc\share\a.obj", True), (r"\\pc.invalid\s\a.png", True), (r"\\127.0.0.1\C$\a", True), ("//pc.invalid/s", True),
                      (r"\\127.0.0.1\\C$\\a", True), ("//pc.invalid//s//a.png", True), (r"\??\C:\a.obj", True), (r"\??\UNC\127.0.0.1\C$\a", True), (r"\\päc.invalid\share\a.png", True),
                      (r"\\pc.invälid\ß\a.png", True), (r"\\日本.invalid\絵\a.png", True), (r"C:\\Users\\me\\foo.bar\\x", False), ("a //b.c", False), ("//./textures/a.png", False), ("what is it //? /x", False),
                      ("//textures/a.b/c.png", False), ("https://docs.blender.org/manual/", False), (r"C:\\my.files\\abc\\d", False)):
        text.string = name
        for packed in (False, True):
            bpy.ops.wm.save_as_mainfile(filepath=str(saved), compress=packed, copy=True)
            parcel.before_opening(saved)
            if bad:
                refused(name, lambda: by_button(lambda: parcel.before_opening(saved)))
            else:
                by_button(lambda: parcel.before_opening(saved))
    bpy.data.node_groups.remove(group)
    put(saved)

    # A look's sky names its pictures: only ones among the add-on's own.
    world = bpy.data.worlds.new(keep_look.SKY)
    world.use_nodes = world.use_fake_user = True
    world["sky"], world["sun"], world["direction"] = "stars", "map", 0.0
    picture = world.node_tree.nodes.new("ShaderNodeTexEnvironment")
    picture.image = bpy.data.images.new("sky", 4, 4)
    for name, bad in (("../../a.png", True), ("C:/a.png", True), ("stars.png", False)):
        picture.image.source, picture.image.filepath_raw = "FILE", "//textures/" + name
        bpy.data.libraries.write(str(t / "sky.blend"), {world})
        for saved_before in (False, True):          # Blender tells the picture's place by where the open scene is
            if saved_before:
                (t / "base").mkdir(exist_ok=True)
                bpy.ops.wm.save_as_mainfile(filepath=str(t / "base/scene.blend"))
            had = set(bpy.data.images)
            put_on = lambda: keep_look.apply(bpy.context.scene, t / "sky.blend", {"sky": "stars", "sun": "map", "direction": 0.0})
            if bad:
                refused(name, put_on)
            else:
                put_on()
                new, = set(bpy.data.images) - had
                assert Path(bpy.path.abspath(new.filepath)) == lifelike.TEXTURES / name, new.filepath
    refused("something else than a scene", lambda: by_button(lambda: parcel.before_opening(saved)))

    # What a converter leaves when it is stopped halfway isn't taken for the whole.
    slow = [sys.executable if "python" in Path(sys.executable).name else str(next(Path(sys.prefix).glob("**/python.exe"))), "-c",
            "import sys, time, pathlib; p = pathlib.Path(sys.argv[-1], 'a.txt'); p.write_text('half'); time.sleep(float(sys.argv[1])); p.write_text('whole')"]
    assert not absent.convert([*slow, "30"], str(t / "made"), "a.txt", 3) and not list((t / "made").iterdir())
    assert absent.convert([*slow, "0"], str(t / "made"), "a.txt", 30) and [f.read_text() for f in (t / "made").iterdir()] == ["whole"]
    broken = [slow[0], "-c", "import sys, pathlib; pathlib.Path(sys.argv[-1], 'b.txt').write_text('half'); sys.exit(1)"]
    assert not absent.convert(broken, str(t / "made"), "b.txt", 30) and not (t / "made/b.txt").exists()
    end = b"\0\0\0\0IEND\xaeB`\x82"
    for name, data, good in (("a.png", b"\x89PNG" + end, True), ("b.png", b"\x89PNG half", False), ("a.glb", b"glTF\2\0\0\0\x0e\0\0\0xx", True),
                             ("b.glb", b"glTF\2\0\0\0\x0e\0\0\0x", False), ("a.vpcf", b"x", True), ("b.vpcf", b"", False)):
        (t / name).write_bytes(data)
        assert game_files.whole(str(t / name)) == good, name

    # Sizes, and names that become paths.
    big = t / "big.json"
    with big.open("wb") as f:
        f.truncate(300_000_000)
    refused("a huge file", lambda: files.read_json(big))
    made_up_shot.write(t / "whole/shot")
    addon, shot = Path(__file__).resolve().parents[1] / "addon", t / "whole/shot/shot.json"
    whole = folder.Folder(t / "whole", addon)

    # A version's own code doesn't run from a button, whatever the version says it is; and where it comes from is a version, not a path.
    coded = whole.new(["night"])
    (coded / "change.py").write_text("raise SystemExit('it ran')", encoding="utf-8")
    assert "change.py" in refused("a stranger's code", lambda: by_button(lambda: whole.scene(coded, {}, files.Job(t / "whole"))))
    elsewhere = put(t / "elsewhere/settings.json")
    elsewhere.write_text(json.dumps({"finish": {"contrast": 1.9}}), encoding="utf-8")
    about = files.read_json(coded / "version.json")
    for name in (str(elsewhere.parent), "../../elsewhere", r"\\nowhere.invalid\share"):
        files.write_json(coded / "version.json", {**about, "from": name})
        whole.note_changes(coded, whole.schema.defaults())
        assert files.read_json(coded / "version.json").get("changed") == about.get("changed"), name

    doc = json.loads(shot.read_text(encoding="utf-8"))
    far = {**doc, "kills": [{**(doc["kills"] or [{}])[0], "frame": n} for n in (0, 1, doc["time"]["frames"], doc["time"]["frames"] + 1)]}
    shot.write_text(json.dumps(far), encoding="utf-8")
    assert [k["frame"] for k in look.Shot(shot.parent).kills] == [1, doc["time"]["frames"]]
    for change in ({"map": "../../x"}, {"map": "a" * 65}, {"map": None}, *({"time": {**doc["time"], "frames": n}} for n in (0, 10**9, "16", 1.5, True))):
        shot.write_text(json.dumps({**doc, **change}), encoding="utf-8")
        refused(change, lambda: folder.Folder(t / "whole", addon))

for good in ("agents/models/a.glb", "a.glb"):
    assert files.plain_name(good), good
for bad in ("//pc/share/a.glb", r"agents\a.glb", r"\\pc\share\a.glb", "C:/a.glb", "C:a.glb", "../a.glb", "a/../../b.glb", "/a.glb", "", "a.glb:x"):
    assert not files.plain_name(bad), bad

# Measured on de_cache at noon with CUDA, full size: 11.8 s with 4 samples, 27.1 s with 16, 67.1 s with 48.
assert 60 < folder.whole_frame((4, 11.8), (16, 27.1), 48) < 74
assert folder.whole_frame((1, 7.5), (8, 7.0), 48) == 7.0 and folder.whole_frame((1, 2.0), (1, 2.0), 1) == 2.0    # noise never makes a frame cheaper than it was

for gone, there, said in ((0, 10, ""), (10, 0, "None of the players is in"), (1, 9, "1 of 10 players is not in"), (3, 7, "3 of 10 players are not in")):
    note = take.missing({"players": there, "players_without_a_model": list(range(gone))})
    assert note.startswith(said) and bool(note) == bool(gone), note
assert take.missing({}) == ""

home = str(Path.home())
for text in (home, home.upper(), home.replace("\\", "/"), home.replace("\\", "\\\\")):
    assert files.homeless(f"No {text}/x here") == "No ~/x here", text
print("guards: all passed")
