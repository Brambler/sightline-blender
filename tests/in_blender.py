"""Everything after the import, in Blender, on a made-up scene:
blender --background --factory-startup --python tests/in_blender.py -- <new folder> <log>"""

import json
import math
import os
import re
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT, LOG = (Path(a).absolute() for a in sys.argv[sys.argv.index("--") + 1:][:2])
log = LOG.open("w", buffering=1, encoding="utf-8")
os.dup2(log.fileno(), 1)
os.dup2(log.fileno(), 2)
sys.stdout = sys.stderr = log
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent / "addon" / "worker")]

import bpy  # noqa: E402
import numpy as np  # noqa: E402
import made_up_shot  # noqa: E402
import share  # noqa: E402
from sightline_blender import doubles, families, files, look, parcel, pov, render, world  # noqa: E402
from sightline_blender.check import check  # noqa: E402
from sightline_blender.files import Job, NoRecording, Stop, read_json, sha256, write_json  # noqa: E402
from sightline_blender.folder import Folder  # noqa: E402


HERE_LOCAL = {"made": "up", "game": "no-game", "source2viewer": "no-tool"}


def fake_import(render_dir, local, job, base, shot, scratch):
    """Collections, names and controls as SourceMVM's importer leaves them, with three boxes for a map."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    picture = bpy.data.images.new("wall", 64, 64)
    picture.pixels.foreach_set([0.5, 0.3, 0.2, 1.0] * 4096)
    picture.filepath_raw, picture.file_format = str(scratch / "wall texture.png"), "PNG"
    picture.save()
    walls = bpy.data.materials.new("materials/de_test/plaster_wall.vmat")
    walls.use_nodes = True
    n = look.Nodes(walls.node_tree)
    t = n.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(str(scratch / "wall texture.png"))
    n.put(look.surfaces(walls)[0].inputs["Base Color"], t.outputs[0])

    skin = bpy.data.materials.new("skin")
    skin.use_nodes = True

    def box(name, at, size, *where, handle=None):
        bpy.ops.mesh.primitive_cube_add(size=1, location=look.to_blender(at))
        o = bpy.context.object
        o.name, o.scale = name, [v * look.UNIT for v in size]
        o.data.materials.append(skin if handle else walls)
        o["mvm_source"] = str(scratch / "x.glb")
        for c in list(o.users_collection):
            c.objects.unlink(o)
        c = None
        for w in where:
            c = look.collection(w, c)
        c.objects.link(o)
        if handle:
            root = bpy.data.objects.new(f"Player {handle}", None)
            root["source_entity_handle"] = str(handle)
            c.objects.link(root)
            o.parent = root
        return o

    box("floor", (0, 0, -8), (4000, 4000, 16), "Map", "de_test", "Geometry")
    box("wall", (400, 0, 100), (2000, 16, 300), "Map", "de_test", "Geometry")
    box("hill", (4000, 0, 100), (100, 4000, 900), "Map", "de_test", "3D skybox")
    box("body 1", (60, -30, 36), (24, 24, 72), "Players", handle=1)
    box("body 2", (60, 30, 36), (24, 24, 72), "Players", handle=2)
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy, sun.rotation_euler = 3.0, (0.6, 0.2, 0.0)
    look.collection("Lighting").objects.link(sun)
    scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    s = look.Shot(render_dir / "shot")
    cam = bpy.data.objects.new("POV camera", bpy.data.cameras.new("POV camera"))
    scene.collection.objects.link(cam)
    scene.camera, cam.rotation_euler = cam, (1.43, 0, 3.14159265)
    for f in range(1, s.frames + 1):
        cam.location = look.to_blender(s.camera[f - 1])
        cam.keyframe_insert("location", frame=f)
        cam.data.keyframe_insert("lens", frame=f)
    # The real importer saves its scene into the scratch folder first. A second save elsewhere must not leave links to it.
    bpy.ops.wm.save_as_mainfile(filepath=str(scratch / "import.blend"), copy=False)
    return {"players": 2, "players_without_a_model": [], "map_file": {"size": 1, "modified": 1}}


def pixels(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    px = np.array(image.pixels[:])
    bpy.data.images.remove(image)
    return px


def refused(what, call):
    try:
        call()
    except (Stop, ValueError) as why:
        print("refused as it should be:", why)
        return
    raise AssertionError(f"{what} was not refused")


def alike_materials():
    """Four tints of one material, two of them deep in a group two nodes share, draw the same as one material."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    inner = bpy.data.node_groups.new("Tint", "ShaderNodeTree")
    inner.interface.new_socket("Out", in_out="OUTPUT", socket_type="NodeSocketColor")
    mix, end = inner.nodes.new("ShaderNodeRGB"), inner.nodes.new("NodeGroupOutput")
    mix = inner.nodes.new("ShaderNodeVectorMath")
    mix.operation = "SCALE"
    mix.inputs[0].default_value, mix.inputs["Scale"].default_value = (0.2, 0.5, 0.8), 1.0
    inner.links.new(mix.outputs[0], end.inputs[0])
    for i in range(6):
        group = inner.copy()
        scale = next(n for n in group.nodes if n.type == "VECT_MATH")
        scale.inputs["Scale"].default_value = 0.2 + 0.15 * i
        m = bpy.data.materials.new("wall")
        t = m.node_tree
        t.nodes.clear()
        one, two = t.nodes.new("ShaderNodeGroup"), t.nodes.new("ShaderNodeGroup")
        one.node_tree = two.node_tree = group
        add, light, out = (t.nodes.new(k) for k in ("ShaderNodeVectorMath", "ShaderNodeEmission", "ShaderNodeOutputMaterial"))
        add.operation = "MULTIPLY_ADD"
        add.inputs[2].default_value = (0.1 * i, 0.0, 0.05)
        t.links.new(one.outputs[0], add.inputs[0])
        t.links.new(two.outputs[0], add.inputs[1])
        t.links.new(add.outputs[0], light.inputs[0])
        t.links.new(light.outputs[0], out.inputs[0])
        if i == 5:
            m.use_backface_culling = True     # not alike
    all_of_them = list(bpy.data.materials)
    mesh = bpy.data.meshes.new("strip")
    mesh.from_pydata([(x, y, 0) for x in range(5) for y in (0, 1)], [],
                     [(2 * x, 2 * x + 2, 2 * x + 3, 2 * x + 1) for x in range(4)])
    for m in all_of_them[:4]:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("material_index", [2, 0, 3, 1])
    scene.collection.objects.link(bpy.data.objects.new("strip", mesh))
    other = bpy.data.meshes.new("other")
    other.from_pydata([(5, 0, 0), (6, 0, 0), (6, 1, 0), (5, 1, 0)], [], [(0, 1, 2, 3)])
    other.materials.append(all_of_them[5])
    scene.collection.objects.link(bpy.data.objects.new("other", other))
    worn = bpy.data.objects.new("worn", other.copy())     # an object that wears its own material keeps it
    worn.location.x = 1
    worn.material_slots[0].link = "OBJECT"
    worn.material_slots[0].material = all_of_them[4]
    scene.collection.objects.link(worn)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.type, camera.data.ortho_scale, camera.location = "ORTHO", 7, (3.5, 0.5, 3)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising = "CYCLES", 1, False
    scene.render.resolution_x, scene.render.resolution_y = 70, 10
    drawn = []
    for name in ("apart", "alike"):
        scene.render.filepath = str(OUT.parent / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        drawn.append(pixels(OUT.parent / f"{name}.png"))
        if name == "apart":
            before, after = families.merge()
    assert (before, after) == (6, 3), (before, after)
    assert len(mesh.materials) == 1 and worn.material_slots[0].material == all_of_them[4]
    assert abs(drawn[0] - drawn[1]).max() < 0.01 and drawn[0].std() > 0.05, abs(drawn[0] - drawn[1]).max()


def back_to_back():
    """Two sides of one card part, each towards its own front; a face with nothing behind it stays."""
    card = [(0, 0, 0), (1, 0, 0), (1, 1, 0)]
    mesh = bpy.data.meshes.new("card")
    mesh.from_pydata([*card, *card, (5, 0, 0), (6, 0, 0), (6, 1, 0)], [], [(0, 1, 2), (5, 4, 3), (6, 7, 8)])
    assert doubles.part(mesh) == (2, 0)
    height = [round(v.co.z * 1000, 2) for v in mesh.vertices]
    assert all(h > 0.5 for h in height[:3]) and all(h < -0.5 for h in height[3:6]) and height[6:] == [0, 0, 0], height
    assert doubles.part(mesh) == (0, 0)
    shared = bpy.data.meshes.new("shared")
    shared.from_pydata(card, [], [(0, 1, 2), (2, 1, 0)])
    assert doubles.part(shared) == (2, 2)


def files_of_every_kind():
    """A job finds what a scene reads however it is named, and refuses code. Leaves an empty scene open."""
    root = OUT.with_name("kinds")
    root.mkdir(exist_ok=True)
    (root / "x.csv").write_text("a,b\n1,2\n")
    outside = OUT.with_name("outside.csv")
    outside.write_text("a\n1\n")

    def light(path):
        lamp = bpy.data.lights.new("lamp", "POINT")
        node = lamp.node_tree.nodes.new("ShaderNodeTexIES")
        node.mode, node.filepath = "EXTERNAL", path
        bpy.context.scene.collection.objects.link(bpy.data.objects.new("lamp", lamp))

    def moving_mesh(path):
        bpy.data.objects["Cube"].modifiers.new("cache", "MESH_CACHE").filepath = path

    def nodes(path):
        tree = bpy.data.node_groups.new("import", "GeometryNodeTree")
        tree.nodes.new("GeometryNodeImportCSV").inputs["Path"].default_value = path
        bpy.data.objects["Cube"].modifiers.new("import", "NODES").node_group = tree

    def fresh():
        bpy.ops.wm.read_factory_settings()
        bpy.ops.wm.save_as_mainfile(filepath=str(root / "s.blend"))

    fresh()
    parcel.check_scene(root, set())
    for put in (light, moving_mesh, nodes):
        fresh()
        put("//x.csv")
        assert parcel.files_used(root) == {"x.csv"}, put.__name__
        refused(f"{put.__name__}: a file the job doesn't list", lambda: parcel.check_scene(root, set()))
        fresh()
        put(str(outside))
        refused(f"{put.__name__}: a file outside", lambda: parcel.files_used(root))
    # A sequence brings its own pictures and nothing else that lies beside them.
    for name in ("cloud_001.png", "cloud_002.png", "cloud_note.txt", "private.png", "cloud_003.jpg"):
        (root / name).write_bytes(b"x")
    fresh()
    clouds = bpy.data.images.new("clouds", 4, 4)
    clouds.source, clouds.filepath = "SEQUENCE", "//cloud_001.png"
    assert parcel.files_used(root) == {"cloud_001.png", "cloud_002.png"}, parcel.files_used(root)
    try:
        (root / "cloud_004.png").symlink_to(outside)
    except OSError:
        print("links aren't allowed for this user, so the link test is skipped")
    else:
        refused("a link in a sequence", lambda: parcel.files_used(root))
        (root / "cloud_004.png").unlink()
    fresh()
    cloth = bpy.data.objects["Cube"].modifiers.new("cloth", "CLOTH")
    parcel.files_used(root)
    cloth.point_cache.use_disk_cache = True
    refused("a simulation kept in files", lambda: parcel.files_used(root))
    fresh()
    bpy.data.cameras[0].type = "CUSTOM"
    refused("a camera with code", lambda: parcel.check_scene(root, set()))
    fresh()
    bpy.context.view_layer.freestyle_settings.modules.new()
    refused("a Freestyle script", lambda: parcel.check_scene(root, set()))
    fresh()


def short_rays():
    """The map importer's own ray test finds what Blender's finds."""
    import random
    from mathutils import Euler, Vector
    sys.path.insert(0, str(HERE.parent / "addon" / "sourcemvm" / "Python" / "blender"))
    from blender_take_rays import NearRays
    bpy.ops.wm.read_factory_settings(use_empty=True)
    dice = random.Random(7)
    for i in range(60):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8) if i % 3 else bpy.ops.mesh.primitive_plane_add()
        o = bpy.context.object
        o.location = [dice.uniform(-6, 6) for _ in range(3)]
        o.rotation_euler = Euler([dice.uniform(0, 6) for _ in range(3)])
        o.scale = [dice.choice((-1, 1)) * dice.uniform(0.3, 2) for _ in range(3)]
        o.hide_viewport = i % 10 == 9
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    near, hits = NearRays(graph), 0
    for _ in range(400):
        start = Vector([dice.uniform(-6, 6) for _ in range(3)])
        way = Vector([dice.gauss(0, 1) for _ in range(3)]).normalized()
        reach = dice.choice((0.1, 1, 5))
        a, b = bpy.context.scene.ray_cast(graph, start, way, distance=reach), near.ray_cast(start, way, reach)
        assert a[0] == b[0], (start, way, reach)
        if a[0]:
            hits += 1
            assert (a[1] - b[1]).length < 1e-4 and a[2].dot(b[2]) > 0.999 and a[3] == b[3], (a, b)
            assert a[4].original == b[4].original
    assert hits > 50, hits


def recorded_ticks():
    """A recording's frames are named ahead of what they show; pov/clock.py finds by how much and puts it right."""
    sys.path.insert(0, str(HERE.parent / "addon" / "pov"))
    import clock
    d = OUT.parent / "clock"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)

    def write(speed):
        yaw = lambda t: (170 + t * speed + 180) % 360 - 180
        (d / "manifest.json").write_text('{"startTick":4}', encoding="utf-8")
        (d / "frames.csv").write_text("demo_tick,camera_x,camera_y,camera_z,yaw\n" + "".join(
            f"{t + 6},{t * speed * 2},0,64,{yaw(t)}\n" for t in range(4, 60)), encoding="utf-8")
        (d / "scene.jsonl").write_text('{"format":1}\n' + "".join(
            json.dumps({"tick": t + 6, "events": [{"eventTick": t + 6}]}) + "\n" for t in range(4, 60)), encoding="utf-8")
        for name, off, first in (("camera", 0, 20), ("other", 500, 20), ("late", 0, 40)):
            (d / f"{name}.csv").write_text("frame,tick,x,y,z,pitch,yaw,roll,fov\n" + "".join(
                f"{t},{t}.0,{t * speed * 2 + off},0,64,0,{yaw(t)},0,90\n" for t in range(first, first + 25)), encoding="utf-8")

    write(0)
    assert clock.measure(d / "frames.csv", d / "camera.csv")[0] == 6, "someone standing still"
    write(2)
    assert clock.measure(d / "frames.csv", d / "camera.csv")[0] == 6
    for name in ("other", "late"):
        try:
            clock.measure(d / "frames.csv", d / f"{name}.csv")
        except ValueError:
            continue
        raise AssertionError(f"took a recording that doesn't fit: {name}")
    clock.rename(d, 6)
    rows = [json.loads(line) for line in (d / "scene.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[0] == {"format": 1} and rows[1] == {"tick": 4, "events": [{"eventTick": 4}]}, rows[:2]
    assert clock.measure(d / "frames.csv", d / "camera.csv")[0] == 0


def storm():
    """Lightning can't strobe, and the gun's flash on the walls leaves the gun itself alone."""
    from types import SimpleNamespace
    from sightline_blender import storm
    for every in (0.0, 1.4, 6.0):
        hits = storm.strikes(SimpleNamespace(frames=6000, fps=60), every)
        assert len(hits) > 10 and min(b - a for a, b in zip(hits, hits[1:])) > 1.4 - 1e-9, every
        assert max(storm.brightness(t / 60, hits) for t in range(6000)) <= 1.25
    bpy.ops.wm.read_factory_settings(use_empty=True)
    guns = bpy.data.collections.new("Gun")
    bpy.context.scene.collection.children.link(guns)
    lamp = bpy.data.objects.new("Flash light 1", bpy.data.lights.new("Flash light 1", "POINT"))
    bpy.context.scene.collection.objects.link(lamp)
    for f, v in ((1, 0.0), (2, 90.0)):
        lamp.data.energy = v
        lamp.data.keyframe_insert("energy", frame=f)
    lamp.light_linking.receiver_collection = guns
    storm.surroundings(0.5)
    twin = bpy.data.objects["Flash light on the walls 1"]
    bpy.context.scene.frame_set(2)
    rest = twin.light_linking.receiver_collection
    assert abs(twin.data.energy - storm.MUZZLE / 2) < 0.01 and lamp.data.energy == 90 and max(twin.data.color) == 1.0
    assert rest.collection_children[0].light_linking.link_state == "EXCLUDE" and lamp.light_linking.receiver_collection == guns


OWN_SKY = """import bpy


def change(scene, shot, tools):
    world = bpy.data.worlds.new("Mine")
    world.use_nodes = True
    scene.world = world
    t = world.node_tree
    way = t.nodes.new("ShaderNodeTexCoord").outputs["Generated"]
    t.links.new(way, next(n for n in t.nodes if n.type == "BACKGROUND").inputs["Color"])
    flash = t.nodes.new("ShaderNodeValue")
    flash.label, flash.outputs[0].default_value = "Lightning in the clouds", 4.0
    sun = next(o for o in scene.objects if o.type == "LIGHT" and o.name.startswith("Sun") and not o.hide_render)
    sun.data.color = (1.0, 0.3, 0.1)
    lamp = bpy.data.objects.new("Spot", bpy.data.lights.new("Spot", "POINT"))
    tools.add(lamp)
"""


def same_light(folder, job):
    """The quality is set again after a change.py and for a preview. It must leave alone what the look knew: that the map's stored light is used
    (no diffuse bounces on top) and that there is lightning (haze the slow way). Versions from before that was kept stay as they were."""
    from sightline_blender import pov
    real = pov.map_light
    pov.map_light = lambda scene, on: on        # the made-up map has no stored light
    try:
        for script, marked, want in ((False, True, (0, False)), (True, True, (0, False)), (True, False, (3, False))):      # its smoke has the haze drawn the slow way in any case
            v = folder.new(changes=[{"storm": {"lightning": 1.0}, "quality": {"bounces": 3, "samples": 2, "scale": 20}}], by="test")
            about = read_json(v / "version.json")
            assert about["keeps_light"]
            if not marked:
                del about["keeps_light"]
                (v / "version.json").write_text(json.dumps(about), encoding="utf-8")
            if not script:
                (v / "change.py").unlink()
            folder.scene(v, HERE_LOCAL, job)
            light = lambda: (bpy.context.scene.cycles.diffuse_bounces, bpy.context.scene.cycles.volume_biased)
            assert light() == want, ("finished", script, marked, light())
            folder.make(v, HERE_LOCAL, job, preview=True, frames=[1])
            assert light() == want, ("preview", script, marked, light())
    finally:
        pov.map_light = real


def saved_look(folder, addon, job):
    """A look goes from one version to a mood and back into another shot's version: sky and sun, not its lamps."""
    from sightline_blender import keep_look
    own = OUT.parent / "own-looks"
    shutil.rmtree(own, ignore_errors=True)
    (OUT.parent / "own.py").write_text(OWN_SKY)
    first = folder.new(changes=[{"light": {"sun": "custom", "direction": 40, "height": 30, "sky": "colour"},
                                 "storm": {"lightning": 1.0}, "finish": {"contrast": 1.3}, "quality": {"samples": 4}}], change=OUT.parent / "own.py", by="test")
    def save(folder, version, name, ident):      # as Sightline does: an empty folder, whose files it then puts in place
        into = OUT.parent / "into"
        shutil.rmtree(into, ignore_errors=True)
        into.mkdir()
        told = folder.save_look(version, name, ident, into, HERE_LOCAL, job)
        assert len(files := [f for f in into.rglob("*") if f.is_file()]) <= 4 and all(f.name.startswith(ident) for f in files), files
        shutil.copytree(into, own, dirs_exist_ok=True)
        return told

    told = save(folder, first, "Own  sky!", ident := "my-own-sky")
    doc = json.loads((own / "mood" / "my-own-sky.json").read_text(encoding="utf-8"))
    light = doc["settings"]["light"]
    assert ident == "my-own-sky" and "1 lamp " in " ".join(told) and doc["label"] == "Own sky!", (ident, told, doc)
    assert light["direction"] == 40.0 and light["height"] == 30.0 and light["sun_colour"] == [1.0, 0.3, 0.1], light
    assert "quality" not in doc["settings"] and not world.notes_of_this_pc(own / "mood" / "my-own-sky.blend")
    yaw = keep_look.camera_yaw(look.Shot(OUT / "shot"))
    assert abs(keep_look.wrap(yaw + doc["sun_from_camera"] - 40)) < 0.06, (yaw, doc)
    assert "changed" in read_json(first / "version.json")
    style = json.loads((own / "camera" / "my-own-sky-camera.json").read_text(encoding="utf-8"))
    assert style["settings"] == {"finish": {"contrast": 1.3}} and doc["with"] == {"camera": "my-own-sky-camera"}, (style, doc)
    assert doc["about"] == "Made by an assistant (test).", doc

    again = Folder(OUT, addon, own)
    other = again.new(["my-own-sky"], changes=[{"light": {"height": 31}}], by="test")
    contrast = lambda v: read_json(v / "settings.json")["finish"]["contrast"]
    named = read_json(other / "version.json")
    assert contrast(other) == 1.3 and named["name"] == "Own sky!" and named["presets"]["camera"] == "my-own-sky-camera", named
    film = again.schema.with_preset(again.schema.defaults(), again.presets["film"])["finish"]["contrast"]
    assert contrast(again.new(["my-own-sky", "film"], by="test")) == film      # one chosen beside it wins
    (other / "change.py").unlink()
    again.scene(other, HERE_LOCAL, job)
    scene = bpy.context.scene
    assert scene.world.name == keep_look.SKY and not bpy.data.objects.get("Spot"), scene.world.name
    old = [n.outputs[0].default_value for n in scene.world.node_tree.nodes if n.type == "VALUE"]
    assert old and 4.0 not in old, ("the first shot's lightning came along", old)
    main, _ = keep_look.suns()
    assert [round(c, 3) for c in main.data.color] == [1.0, 0.3, 0.1]
    # A version that wears a saved look can be saved again, sky and all.
    save(again, other, "Own sky twice", twice := "my-own-sky-twice")
    assert (own / "mood" / f"{twice}.blend").is_file()
    assert json.loads((own / "mood" / f"{twice}.json").read_text(encoding="utf-8"))["file"] == f"{twice}.blend"
    scene = bpy.context.scene
    # Turned with the sun; and another sky picked afterwards wins.
    turns = lambda: [n.inputs["Angle"].default_value for n in scene.world.node_tree.nodes if n.type == "VECTOR_ROTATE"]
    assert [round(a, 3) for a in turns()] == [0.0], turns()
    keep_look.apply(scene, other / "sky.blend", {"sky": "colour", "sun": "custom", "direction": 130.0})
    assert abs(turns()[0] + math.pi / 2) < 0.002, turns()
    keep_look.apply(scene, other / "sky.blend", {"sky": "stars", "sun": "custom", "direction": 130.0})
    assert abs(turns()[0] + math.pi / 2) < 0.002
    child = again.new(parent=other.name, by="test")
    assert (child / "sky.blend").is_file() and not (again.new(["night"], parent=other.name, by="test") / "sky.blend").exists()

    # A sky with a picture: it is found from another shot's scene too.
    golden = again.new(["golden-hour"], by="test")
    again.scene(golden, HERE_LOCAL, job)
    save(again, golden, "Own gold", "my-own-gold")
    worn = Folder(OUT, addon, own).new(["my-own-gold"], by="test")
    assert (worn / "sky.blend").is_file()
    Folder(OUT, addon, own).scene(worn, HERE_LOCAL, job)
    shown = [n.image for tree in keep_look.trees(bpy.context.scene.world.node_tree) for n in tree.nodes if getattr(n, "image", None)]
    assert shown and all(Path(bpy.path.abspath(i.filepath)).is_file() for i in shown) and not world.lost_textures(OUT), [i.filepath for i in shown]

    # One that wears a style of the add-on's and has no sky is one file.
    plain = again.new(["film"], by="test")
    (plain / "change.py").unlink()
    again.scene(plain, HERE_LOCAL, job)
    save(again, plain, "Plain", "my-plain")
    assert [f.name for f in own.glob("*/my-plain*")] == ["my-plain.json"]
    assert read_json(own / "mood" / "my-plain.json")["with"] == {"camera": "film"}
    (own / "mood" / "my-torn.json").write_text("{", encoding="utf-8")
    # The render's own tools hold copies of the looks, of the user's own only those its versions wear, and work beside the user's own.
    again = Folder(OUT, addon, own)
    again.guide()
    have = {f.stem for f in (OUT / "tools" / "presets").glob("*/*.json")}
    assert {"my-own-sky", "my-own-sky-camera", "night"} <= have and not {"my-torn", "my-plain", "my-own-sky-twice"} & have, have
    told = (OUT / "START_HERE.md").read_text(encoding="utf-8")
    assert "my-own-sky" in told and "my-plain" not in told
    assert (OUT / "tools" / "presets" / "mood" / "my-own-sky.blend").is_file()
    beside = Folder(OUT, OUT / "tools", own)
    assert (beside.new(["my-own-sky"], by="test") / "sky.blend").is_file()
    refused("a damaged look", lambda: beside.new(["my-torn"], by="test"))


def worker(*argv):
    """The worker as Sightline starts it. It sends what it prints to the folder's log, so that is put back after."""
    import run
    kept, out, err = [os.dup(1), os.dup(2)], sys.stdout, sys.stderr
    try:
        return run.main([str(a) for a in argv])
    finally:
        sys.stdout.flush()
        sys.stdout, sys.stderr = out, err
        for i, fd in enumerate(kept, 1):
            os.dup2(fd, i)
            os.close(fd)


def by_itself(*argv):
    """The same by the folder's own tools, in a Blender of its own: what tools/run.cmd starts."""
    return subprocess.run([bpy.app.binary_path, "--background", "--factory-startup", "--disable-autoexec", "--python", str(OUT / "tools" / "worker" / "run.py"),
                           "--", *map(str, argv)], stdin=subprocess.DEVNULL, stdout=log, stderr=log).returncode


def changed_by_hand(folder, one):
    """What a player does who changes a scene in Blender, and an AI with the saved folder: the scene is there after every step, to the last byte."""
    local = OUT.with_name("local.json")
    local.write_text(json.dumps({**HERE_LOCAL, "presets": str(OUT.with_name("no-presets"))}), encoding="utf-8")
    for who, run, more in (("Sightline", worker, ("--local", local)), ("the folder's tools", by_itself, ())):
        assert run("new", OUT, "--from", one.name[:3], "--copy-scene", "--by", "you", "--name", "By hand", *more) == 0, who
        mine = folder.versions()[-1]
        scene, settings = mine / "scene.blend", mine / "settings.json"
        bpy.ops.wm.open_mainfile(filepath=str(scene), load_ui=False)
        bpy.data.objects["wall"].hide_render = True
        bpy.ops.wm.save_mainfile()
        saved, chosen = sha256(scene), settings.read_bytes()

        def preview(want, words=""):
            code, told = run("preview", OUT, mine.name[:3], "--frames", "3", *more), read_json(OUT / "progress.json")
            assert code == want and words in told["message"], (who, code, told)
            assert sha256(scene) == saved, f"{who}: the scene made by hand is gone"

        preview(0)
        settings.write_text(json.dumps({**json.loads(chosen), "finish": {"exposure": 0.7}}), encoding="utf-8")
        preview(2, "Your scene is safe")
        preview(2, "Your scene is safe")
        settings.write_bytes(chosen)
        preview(0)
        # Its base folder is lost, and another version has it made again.
        (OUT / "base").rename(OUT.with_name("base elsewhere"))
        other = Job(OUT)
        folder.scene(folder.new(["night"], name=who), HERE_LOCAL, other)
        other.finish("done", "Made.")
        preview(0)
        for f in (OUT / "base").rglob("*"):
            f.chmod(0o777 if f.is_dir() else 0o666)
        shutil.rmtree(OUT / "base")
        OUT.with_name("base elsewhere").rename(OUT / "base")
        preview(0)
        shutil.rmtree(mine)
    local.unlink()


def in_one_go(away):
    """How Sightline renders on other computers: one step that makes a version and packs it, the frames from elsewhere, and
    one step that takes them in, draws what is missing and makes the video."""
    shutil.rmtree(away, ignore_errors=True)
    local = away.with_name("local.json")
    local.write_text(json.dumps({**HERE_LOCAL, "presets": str(away.with_name("no-presets"))}), encoding="utf-8")
    had = {p.name for p in (OUT / "versions").iterdir()}
    code = worker("make", OUT, "--local", local, "--preset", "night", "--quality", "draft", "--job", away)
    told = read_json(OUT / "progress.json")
    assert code == 0 and told["status"] == "done", told
    made, = {p.name for p in (OUT / "versions").iterdir()} - had
    assert told["version"] == made and not list((OUT / "versions" / made).glob("frames/*")), "it drew something here"
    every = read_json(away / "job.json")["frames"]
    parcel.run(away, sorted(every)[:-1], Job(away))
    code = worker("render", OUT, made, "--local", local, "--job", away)
    told = read_json(OUT / "progress.json")
    assert code == 0 and told["status"] == "done", told
    assert told["result"]["frames"]["done"] == len(every) and (OUT / "versions" / made / told["result"]["clip"]).is_file()
    local.unlink()
    shutil.rmtree(away)


def through_sightline(away):
    """The same through Sightline: into and from folders of its own, with records of five fields. Real pictures, so nothing in them is refused by mistake."""
    shutil.rmtree(away, ignore_errors=True)
    (away / "into").mkdir(parents=True)
    local = away / "local.json"
    local.write_text(json.dumps({**HERE_LOCAL, "presets": str(away / "no-presets")}), encoding="utf-8")
    had = {p.name for p in (OUT / "versions").iterdir()}
    code = worker("make", OUT, "--local", local, "--preset", "night", "--quality", "draft", "--into", away / "into")
    told = read_json(OUT / "progress.json")
    assert code == 0 and told["status"] == "done", told
    made, = {p.name for p in (OUT / "versions").iterdir()} - had
    about, out = read_json(away / "into" / "packed.json"), away / "into" / "job"
    packed, receipt = read_json(out / "job.json"), read_json(OUT / "versions" / made / "receipt.json")
    assert told["version"] == made and about["missing"] == packed["frames"] and (receipt["scene"], receipt["status"]) == ("scene.blend", "partial"), (told, receipt)
    scene = out / packed["scene"]
    assert packed["scene"] == "inputs/versions/001/scene.blend".replace("001", made[:3]) and sha256(scene) == sha256(OUT / "versions" / made / "scene.blend")
    texts = re.compile(b"|".join(re.escape(s.encode()) for s in (str(OUT), OUT.as_posix(), made, "sightline_shot")))
    assert not files.texts_in(scene, texts), files.texts_in(scene, texts)
    (away / "again").mkdir()
    assert worker("pack", OUT, made, "--local", local, "--into", away / "again") == 0
    assert (away / "again" / "job" / "job.json").read_bytes() == (out / "job.json").read_bytes(), "another job.json for the same version"

    records = parcel.run(out, None, Job(out))
    back = away / "from"
    for kind in ("frames", "records"):
        (back / kind).mkdir(parents=True)
    for r in records:
        shutil.copyfile(out / "frames" / f"{r['frame']:06}.png", back / "frames" / f"{r['frame']:06}.png")
        write_json(back / "records" / f"{r['frame']:06}.json", {
            "frame": r["frame"], "sha256": r["sha256"], "frames_id": packed["frames_id"], "drawing": about["drawing"], "drawn_with": "a" * 64, "way": about["way"]})
    assert worker("collect", OUT, made, "--local", local, "--pictures", back) == 0, read_json(OUT / "progress.json")
    receipt = read_json(OUT / "versions" / made / "receipt.json")
    assert (receipt["status"], receipt["frames"]["done"]) == ("partial", len(packed["frames"])), receipt
    there = OUT / "versions" / made / "frames"
    was = {p.name: p.read_bytes() for p in there.iterdir()}
    assert all((pixels(there / n) == pixels(back / "frames" / n)).all() for n in was) and len(was) == len(records)
    assert worker("render", OUT, made, "--local", local) == 0, read_json(OUT / "progress.json")
    receipt = read_json(OUT / "versions" / made / "receipt.json")
    assert receipt["status"] == "done" and (OUT / "versions" / made / receipt["clip"]).is_file() and was == {p.name: p.read_bytes() for p in there.iterdir()}
    shutil.rmtree(away)


def after_an_update(folder, finished, fast, job):
    """No clip of two kinds of pictures: a half-drawn version draws its older ones again, and a finished one stays as it is."""
    from sightline_blender import folder as module
    real = module.pictures_id
    records = lambda v: {int(f.stem): read_json(f)["recipe"] for f in (v / "records").glob("*.json")}
    half = folder.new(["low-sun"], changes=[fast])
    folder.make(half, HERE_LOCAL, job, frames=[1, 2, 3])
    was, stays = (read_json(v / "scene.json")["frames_id"] for v in (half, finished))
    module.pictures_id = lambda scene, way=None: world.digest(real(scene, way), "an update")
    try:
        assert folder.go_on(finished, 16)["frames_id"] == stays
        receipt = folder.make(half, HERE_LOCAL, job, frames=[3, 4])
        now = read_json(half / "scene.json")["frames_id"]
        assert now != was and records(half) == {1: was, 2: was, 3: now, 4: now} and receipt["frames"]["done"] == 2, records(half)
        found = check(folder)
        assert not found["problems"] and found["older_pictures"] == 2, found
        folder.make(half, HERE_LOCAL, job)
        assert set(records(half).values()) == {now} and len(records(half)) == 16
    finally:
        module.pictures_id = real
    assert folder.go_on(half, 16)["frames_id"] == now, "it is finished now"
    (half / "scene.blend").chmod(0o644)
    shutil.rmtree(half)


def a_scene_that_was_lost(folder, finished, fast):
    """A base scene that is gone or from another Blender is made again, finished versions stay whole, and Sightline always hears
    that a recording is no longer needed: also when the run that used it ended right after its scene was in place."""
    scene, info = OUT / "base" / "scene.blend", OUT / "base" / "info.json"
    recording = OUT.parent / "a recording"
    shutil.rmtree(recording, ignore_errors=True)
    (recording / "work").mkdir(parents=True)
    (recording / "work" / "copy").write_text("x")
    given = {**HERE_LOCAL, "recording": str(recording)}
    first = read_json(info)["scene"]["sha256"]
    textures = {p.name for p in (OUT / "base" / "textures").iterdir()}
    (OUT / "base" / "textures" / "of-an-older-one.png").write_bytes(b"x")

    class Ended(BaseException):
        pass

    def ended(*_):
        raise Ended

    scene.chmod(0o644)
    scene.unlink()
    say, world.done_with_recording = world.done_with_recording, ended
    version, silent = folder.new(["night"], changes=[fast]), Job(OUT)
    try:
        folder.make(version, given, silent, frames=[1])
    except Ended:
        pass
    else:
        raise AssertionError("it was to end there")
    finally:
        world.done_with_recording = say
    assert scene.is_file() and "recording_used" not in silent.state
    assert textures | {"of-an-older-one.png"} <= {p.name for p in (OUT / "base" / "textures").iterdir()}
    imports, world.import_shot = world.import_shot, ended       # the scene is there: nothing is imported now
    try:
        told = Job(OUT)
        folder.make(version, given, told, frames=[1])
        assert told.state["recording_used"] is True and not (recording / "work").exists()
        folder.make(finished, HERE_LOCAL, told)
        assert read_json(info)["earlier"] == [first]
    finally:
        world.import_shot = imports

    # A Blender update: today's Blender makes the scene again instead of refusing the shot for good.
    info.chmod(0o644)
    write_json(info, {**read_json(info), "blender": "4.5.1"})
    folder.make(folder.new(["night"], changes=[fast]), HERE_LOCAL, Job(OUT), frames=[1])
    assert read_json(info)["blender"] == bpy.app.version_string and len(read_json(info)["earlier"]) == 2
    folder.make(finished, HERE_LOCAL, Job(OUT))

    # A player view can't: Sightline has to know that it takes a new recording.
    kind = folder.shot_doc["kind"]
    lost = folder.new(["night"], changes=[fast])
    scene.chmod(0o644)
    scene.unlink()
    (version / "scene.blend").unlink()
    folder.shot_doc["kind"] = "pov"
    try:
        for v in (lost, version):
            try:
                folder.make(v, HERE_LOCAL, Job(OUT), frames=[2])
            except NoRecording:
                continue
            raise AssertionError(f"{v.name} was made from nothing")
    finally:
        folder.shot_doc["kind"] = kind


def main():
    recorded_ticks()
    storm()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    files_of_every_kind()
    alike_materials()
    short_rays()
    back_to_back()
    world.import_shot = fake_import
    world.mapfix.apply = lambda scene, shot, local: None     # needs the real map
    world.doors.apply = lambda shot, local: "The doors are drawn shut."      # the same
    world.unlit = lambda scenes: ""         # a made-up map has no light of its own
    made_up_shot.write(OUT / "shot")
    addon = HERE.parent / "addon"
    folder, job = Folder(OUT, addon), Job(OUT)
    folder.about["needs"] = {"import_gb": 3, "render_gb": 3, "render_promised_gb": 3, "folder_gb": 0, "cache_gb": 0}    # the made-up shot is small
    fast = {"quality": {"samples": 4}}

    one = folder.new(["golden-hour"], changes=[fast])
    receipt = folder.make(one, HERE_LOCAL, job)
    assert receipt["status"] == "done" and receipt["details"]["video"]["frames"] == 16 and receipt["clip"] == "clip.mp4", receipt
    assert receipt["note"] == "The doors are drawn shut.", receipt
    assert not check(folder)["problems"], check(folder)
    # The folder's own tools must be enough to build a look: nothing they load may stay behind in the add-on.
    alone = OUT / "tools" / "worker" / "sightline_blender"
    pov.BUILDER, builder = alone.parents[1] / "pov", pov.BUILDER
    pov.map_light(bpy.context.scene, True)
    pov.BUILDER = builder
    shot_file = OUT / "shot" / "players.json"
    whole = shot_file.read_bytes()
    shot_file.chmod(0o644)
    shot_file.write_bytes(whole + b" ")
    assert check(folder)["problems"] == ["shot/players.json was changed or is missing"], check(folder)
    shot_file.write_bytes(whole)
    assert look.warmed(0.0, (0.2, 0.4, 0.6)) == (0.2, 0.4, 0.6)
    assert not world.lost_textures(OUT), world.lost_textures(OUT)
    before = {p.relative_to(OUT).as_posix(): sha256(p) for d in ("base", "shot", f"versions/{one.name}")
              for p in (OUT / d).rglob("*") if p.is_file()}

    # Resume: one frame gone, one cut short; only those two are rendered again.
    gone, cut = one / "frames" / "000004.png", one / "frames" / "000011.png"
    first_time = gone.read_bytes()
    gone.unlink()
    whole = cut.read_bytes()
    cut.write_bytes(whole[:2000])
    kept = (one / "frames" / "000007.png").stat().st_mtime_ns
    folder.make(one, HERE_LOCAL, job)
    assert gone.is_file() and cut.stat().st_size > 2000 and (one / "frames" / "000007.png").stat().st_mtime_ns == kept
    # The same frame comes out the same, which is what lets another machine take over.
    for p, old in ((gone, first_time), (cut, whole)):
        (OUT / "old.png").write_bytes(old)
        far = np.abs(pixels(p) - pixels(OUT / "old.png"))
        print(f"{p.name} rendered again differs by at most {far.max() * 255:.0f} of 255, on average {far.mean() * 255:.4f}")
        assert far.mean() < 0.004
    (OUT / "old.png").unlink()
    assert b"File" not in whole and b":\\" not in whole[-200:] and b"Date" not in whole, "the picture carries notes"

    # A finished version is never drawn over.
    as_made = (one / "settings.json").read_bytes()
    values = read_json(one / "settings.json")
    values["finish"]["exposure"] = 2.0
    (one / "settings.json").write_text(json.dumps(values))
    refused("changed settings on finished frames", lambda: folder.make(one, HERE_LOCAL, job))
    (one / "settings.json").write_bytes(as_made)

    after_an_update(folder, one, fast, job)

    # The cache drops what is oldest first.
    cache = OUT / "cache"
    (cache / "old map").mkdir(parents=True)
    for k, name in enumerate(("old map/a.glb", "b.png", "c.png")):
        (cache / name).write_bytes(b"x" * 1000)
        os.utime(cache / name, (k + 1, k + 1))
    (cache / world.MARK).write_bytes(b"")
    world.trim_cache(cache, 2e-6)
    assert sorted(p.name for p in cache.iterdir()) == ["b.png", "c.png", world.MARK], list(cache.iterdir())
    shutil.rmtree(cache)

    # Asking again for a version that has no frames yet gives the same one; one with frames is left alone.
    again = folder.new(["low-sun"])
    assert folder.new(["low-sun"]) == again and folder.new(["low-sun"], "draft") != again
    for d in folder.versions()[1:]:
        shutil.rmtree(d)
    assert folder.new(["golden-hour"], changes=[fast]) != one
    shutil.rmtree(folder.versions()[-1])

    # Every preset, and every kind of setting.
    for name in folder.presets:
        v = folder.new([name], changes=[fast, {"camera": {"focus": "player"}}])
        got = folder.make(v, HERE_LOCAL, job, preview=True, frames=[1, 9, 16])
        assert got["status"] == "preview" and (v / "preview" / "sheet.png").is_file()
    mixed = folder.new(["bodycam", "night", "bricks"], "draft")
    values, about = read_json(mixed / "settings.json"), read_json(mixed / "version.json")
    assert mixed.name.endswith("-night-bodycam-toy-bricks"), mixed.name
    assert about["presets"] == {"mood": "night", "camera": "bodycam", "material": "bricks"}, about
    # Another mood takes the old one's place, and nothing else's.
    values["light"]["height"], values["finish"]["grain"], values["effects"]["smoke"] = 77.0, 0.9, False
    (mixed / "settings.json").write_text(json.dumps(values))
    dawn = folder.new(["golden-hour"], parent=mixed.name)
    now, about = read_json(dawn / "settings.json"), read_json(dawn / "version.json")
    assert (now["light"]["height"], now["finish"]["grain"], now["world"]["style"], now["quality"]["samples"]) \
        == (14.0, 0.9, "bricks", 8) and now["effects"]["smoke"] is False and now["players"]["glow"] == 0.0, now
    assert about["presets"]["mood"] == "golden-hour" and about["presets"]["camera"] == "bodycam", about
    refused("two moods", lambda: folder.new(["night", "low-sun"]))
    v = folder.new(name="Everything on", changes=[fast, {
        "world": {"wet": 1.0}, "light": {"sky": "real", "sun": "custom"}, "air": {"haze": 0.5},
        "players": {"team_colours": 1.0, "glow": 1.0}, "camera": {"zoom": 2.0, "focus": "distance", "blur": 1.0},
        "finish": {"tone": "Standard", "exposure": 0.5, "contrast": 1.2, "saturation": 0.5, "tint": [1.0, 0.9, 0.8],
                   "bloom": 1.0, "vignette": 1.0, "grain": 1.0}, "quality": {"engine": "eevee"}}])
    got = folder.make(v, HERE_LOCAL, job, preview=True, frames=list(range(1, 11)))
    assert got["clip"] == "preview/clip.mp4" and "video" not in got["details"], got

    # What an LLM does: a copy, a script, a look, then the frames.
    two = folder.new(parent=one.name, by="a test", name="Gold")
    (two / "change.py").write_text(
        "import bpy\ndef change(scene, shot, tools):\n"
        "    hit = tools.seen(1, .5, .5)\n    assert hit and abs(hit[1].length - 1) < 1e-3, hit\n"
        "    assert tools.seen(1, .5, .5)[0] == hit[0] and scene.frame_current == 1\n"
        "    ground = tools.solid(hit[0]).ray_cast(hit[0] + hit[1] + bpy.data.objects['floor'].location * 0, (0, 0, -1))\n"
        "    assert ground[0] and abs(ground[0].z) < 1e-3 and ground[1].z ** 2 > .99, ground\n"
        "    light = tools.lamp(*hit, watts=5)\n    assert light.name in scene.collection.children['Look'].all_objects\n"
        "    gold = tools.material('Gold', (1, .6, .1), roughness=.2, metallic=1)\n"
        "    for o in tools.map(): o.data.materials[0] = gold\n"
        "    bpy.ops.mesh.primitive_monkey_add(size=1, location=tools.place(shot.kills[0]['at']))\n"
        "    tools.key(tools.add(bpy.context.object), 'scale', {1: (0, 0, 0), 9: (1, 1, 1)})\n")
    folder.make(two, HERE_LOCAL, job, preview=True)
    from sightline_blender.folder import see_through
    assert [see_through(n) for n in ("ch2_blend_asphalt_gravel_grass_001", "grass_tall_a", "sheet_glass", "decal_dirt",
                                     "brick_wall")] == [False, True, True, True, False]
    held = {f: f.read_bytes() for f in two.rglob("*") if f.is_file()}
    find = two.parent / "find.py"
    find.write_text("def change(scene, shot, tools):\n    p = shot.camera[0]\n    at = tools.place(p)\n"
                    "    assert abs(at[0] - p[1] * .0254) < 1e-6 and abs(at[1] + p[0] * .0254) < 1e-6\n"
                    "    scene.camera.name = 'MEASURED'\n    print('MEASURED', at)\n")
    folder.measure(two, HERE_LOCAL, job, find)
    assert bpy.context.scene.camera.name == "MEASURED"
    find.unlink()
    assert held == {f: f.read_bytes() for f in two.rglob("*") if f.is_file()}
    text = (two / "change.py").read_text()
    (two / "change.py").write_text(text.replace("(1, .6, .1)", "(.2, .6, .1)"))
    folder.make(two, HERE_LOCAL, job, preview=True)
    folder.make(two, HERE_LOCAL, job, frames=[1, 2, 3])
    (two / "change.py").write_text("def change(scene, shot, tools):\n    nothing.at_all\n")
    refused("a changed script on finished frames", lambda: folder.make(two, HERE_LOCAL, job))
    three = folder.new(parent=two.name, by="a test")
    refused("a broken script", lambda: folder.make(three, HERE_LOCAL, job, preview=True))

    # Changed by hand in Blender: a copy, saved over, then rendered as it was saved.
    four = folder.new(parent=one.name, by="you", copy_scene=True)
    bpy.ops.wm.open_mainfile(filepath=str(four / "scene.blend"), load_ui=False)
    bpy.data.objects["wall"].hide_render = True
    bpy.ops.wm.save_mainfile()
    saved = sha256(four / "scene.blend")
    folder.make(four, HERE_LOCAL, job, preview=True)
    folder.make(four, HERE_LOCAL, job, frames=[1])
    assert read_json(four / "scene.json")["by_hand"] and not (four / "change.py").exists()
    assert sha256(four / "scene.blend") == saved, "a scene saved by hand was changed"
    parcel.pack(folder, four, OUT.with_name("job by hand"))
    packed = next(OUT.with_name("job by hand").glob("inputs/versions/*/scene.blend"))
    assert not world.notes_of_this_pc(packed) and sha256(four / "scene.blend") == saved and not list(four.glob(".scene*"))
    shutil.rmtree(OUT.with_name("job by hand"))
    far = np.abs(pixels(four / "frames" / "000001.png") - pixels(one / "frames" / "000001.png"))
    assert far.mean() > 0.01, "the change by hand isn't in the picture"
    refused("a copy of a scene with a look", lambda: folder.new(["night"], parent=one.name, copy_scene=True))

    changed_by_hand(folder, one)

    # A job for another machine: packed, rendered on its own, and put back.
    away = OUT.with_name("job")
    shutil.rmtree(away, ignore_errors=True)
    five = folder.new(["night"], changes=[fast])
    folder.make(five, HERE_LOCAL, job, preview=True)
    share.begin(folder, five, "cuda", False)        # as run.py does: the kind of card is part of what the job's pictures have to fit
    packed = parcel.pack(folder, five, away)
    assert packed["frames"][0] == 9 and len(packed["frames"]) == 16, packed["frames"]    # the kill first
    assert not world.notes_of_this_pc(away / packed["scene"]), world.notes_of_this_pc(away / packed["scene"])
    away_job = Job(away)
    assert len(parcel.run(away, [1, 9], away_job)) == 2
    assert parcel.collect(OUT, five, away) == 2 and parcel.collect(OUT, five, away) == 0
    folder.make(five, HERE_LOCAL, job, frames=[1, 2, 9])

    # Frame 2 is this PC's own, 1 and 9 came from elsewhere. Then newer code draws 9 again: 1 is missing, 2 stays.
    def drawn_by(where, frame, code):
        record = where / "records" / f"{frame:06}.json"
        write_json(record, {**read_json(record), "draws": code})
    for f in (1, 9):
        drawn_by(five, f, "older")
    drawn_by(away, 9, "newer")
    (away / "frames" / "000001.png").rename(away / "frames" / "kept.png")
    id_ = read_json(five / "scene.json")["frames_id"]
    assert parcel.collect(OUT, five, away) == 1
    assert [bool(render.is_done(five, f, id_)) for f in (1, 2, 9)] == [False, True, True]
    assert read_json(five / "records" / "000009.json")["draws"] == "newer"
    (away / "frames" / "kept.png").rename(away / "frames" / "000001.png")
    drawn_by(away, 1, "newer")
    assert parcel.collect(OUT, five, away) == 1 and render.is_done(five, 1, id_)
    refused("frames of another version", lambda: parcel.collect(OUT, one, away))
    in_one_go(away.with_name("job-in-one"))
    through_sightline(away.with_name("shared"))
    stray = away / "inputs" / "extra.png"
    stray.write_bytes(b"x")
    refused("a file that isn't listed", lambda: parcel.run(away, [2], away_job))
    stray.unlink()
    as_sent = (away / "job.json").read_text(encoding="utf-8")
    for what, change in {
            "an unknown field": {"command": "rm"}, "a path outside": {"scene": "inputs/../x.blend"},
            "another Blender": {"blender": "4.5.14"}, "no frames": {"frames": []}}.items():
        (away / "job.json").write_text(json.dumps({**json.loads(as_sent), **change}), encoding="utf-8")
        refused(what, lambda: parcel.run(away, [2], away_job))
    for path in ("inputs/../a", "inputs/con.png", "inputs/a b", "inputs//a", "/inputs/a", "inputs/a.", "inputs/a\\b", "a.blend"):
        assert not parcel.good_path(path), path

    same_light(folder, job)
    saved_look(folder, addon, job)
    folder.guide()
    guide = (OUT / "START_HERE.md").read_text(encoding="utf-8")
    assert "light.warmth" in guide and "{" not in guide.replace("{group", ""), "a gap in the guide"
    assert (OUT / "tools" / "run.cmd").is_file() and (OUT / "tools" / "worker" / "run.py").is_file()

    after = {k: sha256(OUT / k) for k in before}
    different = [k for k in before if before[k] != after[k] and not k.endswith(("receipt.json", ".mp4", "scene.json"))
                 and "/records/" not in k and not k.endswith(("000004.png", "000011.png", "sheet.png"))]
    assert not different, different
    text = "".join(p.read_text(encoding="utf-8", errors="replace") for p in OUT.rglob("*.json"))
    assert ":\\\\" not in text and "Users" not in text, "a path got into the folder's notes"
    bpy.ops.wm.open_mainfile(filepath=str(one / "scene.blend"), load_ui=False)
    for i in bpy.data.images:
        if i.source == "FILE" and not i.packed_file:       # the map's roofs, seen from above, are kept inside
            assert i.filepath.startswith("//") and Path(bpy.path.abspath(i.filepath)).is_file(), i.filepath
    assert [m.frame for m in bpy.context.scene.timeline_markers] == [9]
    a_scene_that_was_lost(folder, one, fast)
    job.finish("done", "all good")


try:
    main()
    print("PASSED")
    code = 0
except BaseException:
    traceback.print_exc()
    print("FAILED")
    code = 1
log.flush()
os._exit(code)
