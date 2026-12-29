"""Inside Blender: blender --background --factory-startup --python tests/guards_test.py. What a stranger's render folder, look or cache can't make the add-on do."""
import _winapi
import json
import os
import shutil
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import zstandard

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

    # Nor does a simulation, which Blender writes to its cache while it goes through the frames.
    smoke = bpy.data.objects.new("Smoke", bpy.data.meshes.new("box"))
    bpy.context.scene.collection.objects.link(smoke)
    smoke.modifiers.new("f", "FLUID").fluid_type = "DOMAIN"
    domain = smoke.modifiers["f"].domain_settings
    domain.cache_directory = str(render / "cache")
    parcel.writes_inside(render)
    for where in (t / "elsewhere", render / "../elsewhere", Path(str(render) + "-2"), Path("Q:/x")):
        domain.cache_directory = str(where)
        assert "Smoke" in refused(str(where), lambda: parcel.check_opened(render))
    bpy.data.objects.remove(smoke)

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
    shape = bpy.data.node_groups.new("shape", "GeometryNodeTree")       # its file's name may be put together from pieces, or come from a node before it
    s = shape.nodes.new("GeometryNodeImportCSV")
    check()
    refused("a node that reads a file", lambda: by_button(check))
    shape.nodes.remove(s)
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
            parcel.before_opening(saved, render)
            if bad:
                refused(name, lambda: by_button(lambda: parcel.before_opening(saved, render)))
            else:
                by_button(lambda: parcel.before_opening(saved, render))
    bpy.data.node_groups.remove(group)

    # Blender runs a simulation and reads an import node's file while it opens the scene. Both are found before, and nothing of the scene stays here.
    def by_itself(make):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        make()
        bpy.ops.wm.save_as_mainfile(filepath=str(saved), compress=True)
        bpy.ops.wm.read_factory_settings(use_empty=True)

    outside = t / "simulated"
    outside.mkdir()

    def simulation(where):
        def make():
            bpy.ops.mesh.primitive_cube_add()
            bpy.context.object.modifiers.new("f", "FLUID").fluid_type = "DOMAIN"
            domain = bpy.context.object.modifiers["f"].domain_settings
            domain.domain_type, domain.resolution_max, domain.cache_type, domain.cache_directory = "GAS", 8, "REPLAY", str(where)
        return make

    def reader():
        shape = bpy.data.node_groups.new("shape", "GeometryNodeTree")
        shape.nodes.new("GeometryNodeImportOBJ")
        bpy.ops.mesh.primitive_cube_add()
        bpy.context.object.modifiers.new("n", "NODES").node_group = shape

    def smooth():
        bpy.ops.mesh.primitive_cube_add()
        bpy.ops.object.shade_auto_smooth()

    def cloth(files=False):
        bpy.ops.mesh.primitive_grid_add()
        keep = bpy.context.object.modifiers.new("c", "CLOTH").point_cache
        bpy.ops.wm.save_as_mainfile(filepath=str(saved))        # Blender turns it on only in a scene that has a place
        keep.use_disk_cache, keep.name = files, "soft-cloth"

    def dust():         # rigid bodies are looked at too, but Blender 5.3.1 itself crashes when a script turns this on for them
        bpy.ops.mesh.primitive_cube_add()
        keep = bpy.context.object.modifiers.new("p", "PARTICLE_SYSTEM").particle_system.point_cache
        bpy.ops.wm.save_as_mainfile(filepath=str(saved))
        keep.use_disk_cache = True

    def linked():
        with bpy.data.libraries.load(str(t / "other.blend"), link=True) as (there, into):
            into.worlds = there.worlds
        bpy.context.scene.world = into.worlds[0]

    bpy.data.libraries.write(str(t / "other.blend"), {bpy.data.worlds.new("other")})
    for what, make, bad in (("a plain scene", lambda: bpy.ops.mesh.primitive_cube_add(), False), ("a simulation in the folder", simulation(render / "cache"), False),
                            ("a simulation elsewhere", simulation(outside), True), ("a node that reads", reader, True), ("a linked file", linked, True),
                            ("Blender's own Shade Auto Smooth, which is packed into the scene", smooth, False), ("cloth", cloth, False),
                            ("cloth that writes files", lambda: cloth(True), True), ("dust that writes files", dust, True)):
        by_itself(make)
        before = {*bpy.data.objects, *bpy.data.node_groups, *bpy.data.meshes}
        for f in [*outside.iterdir()]:
            shutil.rmtree(f)

        def open_it():
            by_button(lambda: parcel.before_opening(saved, render))
        refused(what, open_it) if bad else open_it()
        assert not bpy.data.libraries and {*bpy.data.objects, *bpy.data.node_groups, *bpy.data.meshes} == before, what
        assert not [*outside.iterdir()], f"{what} was run"
        if what.startswith("Blender's own"):
            assert b"LI\0\0" in files.blocks(saved), "nothing was packed into it"

    # A scene that shows Blender's reader something else than it shows this one. As packed by Blender: parts, then a table of their sizes.
    def packed(*parts, lie=None):
        z = [zstandard.ZstdCompressor().compress(p) for p in parts]
        rows = b"".join(struct.pack("<II", len(a), len(p) if lie is None or i != lie else 0) for i, (a, p) in enumerate(zip(z, parts)))
        saved.write_bytes(b"".join(z) + struct.pack("<II", 0x184D2A5E, len(rows) + 9) + rows + struct.pack("<IBI", len(z), 0, 0x8F92EAB1))

    def open_saved():
        by_button(lambda: parcel.before_opening(saved, render))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name, scale in (("CubeA", 1), ("CubeB", 2)):
        bpy.ops.mesh.primitive_cube_add(size=scale)
        bpy.context.object.name = name
    bpy.ops.wm.save_as_mainfile(filepath=str(saved), compress=False)
    plain = saved.read_bytes()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    open_saved()
    half = len(plain) // 2
    packed(plain[:half], plain[half:])
    open_saved()
    files.open_scene(saved)
    assert {o.name for o in bpy.data.objects} == {"CubeA", "CubeB"}, "the test packs a scene as Blender does"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    packed(plain[:half], b"ENDB" + bytes(28), plain[half:], lie=1)
    assert "isn't a scene" in refused("a part the table calls empty", open_saved)
    z = zstandard.ZstdCompressor().compress(bytes(1 << 30))
    rows = struct.pack("<II", len(z), 1 << 20)
    saved.write_bytes(z + struct.pack("<II", 0x184D2A5E, 17) + rows + struct.pack("<IBI", 1, 0, 0x8F92EAB1))
    assert "isn't a scene" in refused("a part bigger than the table says", open_saved)
    saved.write_bytes(zstandard.ZstdCompressor().compress(plain))
    open_saved()          # Blender reads it from start to end then, as the add-on's own
    saved.write_bytes(saved.read_bytes()[:-50])
    assert "whole" in refused("half a packed scene", open_saved)
    saved.write_bytes(plain[:half])
    assert "isn't whole" in refused("half a scene", open_saved)
    assert plain.count(b"OBCubeB\0") == 1
    saved.write_bytes(plain.replace(b"OBCubeB\0", b"OBCubeA\0"))
    assert "can't be looked at" in refused("two objects of one name", open_saved), "one would have come unseen"

    bpy.ops.wm.read_factory_settings(use_empty=True)        # a key may turn Disk Cache on later, so its name counts too. Blender cleans one that is typed in
    cloth()
    bpy.ops.wm.save_as_mainfile(filepath=str(saved), compress=False)
    plain = saved.read_bytes()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    open_saved()
    assert b"soft-cloth\0" in plain
    saved.write_bytes(plain.replace(b"soft-cloth\0", b"..\\..\\soft\0"))
    assert "keeps its files" in refused("cloth whose cache leads out of the folder", open_saved)

    (render / "versions/001/.Blender_Project").mkdir(parents=True)
    def projects(root=render):
        by_button(lambda: files.refuse_projects(root))
    files.refuse_projects(render)
    refused("a Blender project", projects)
    os.rmdir(render / "versions/001/.Blender_Project")
    projects()
    refused("a render folder that is one", lambda: projects(t / ".blender_project"))
    above = put(t / ".blender_project/project.toml")
    for text, bad in (('schema_version = 1\nname = "Mine"', False), ('schema_version = 1\nname = "x"\nocio_config = "x"', True), ("half [", True), ("[variables]", True)):
        above.write_text(text)
        refused(text, projects) if bad else projects()
    shutil.rmtree(above.parent)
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
    refused("something else than a scene", lambda: by_button(lambda: parcel.before_opening(saved, render)))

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
