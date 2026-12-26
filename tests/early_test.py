"""The early picture: drawn, the scene's settings as before, and somebody's own file at its place kept.
blender --background --factory-startup --python tests/early_test.py"""
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon/worker"))
from sightline_blender import early, files


def facts():
    s = bpy.context.scene
    found = {}
    for of in (s.render, s.render.image_settings, s.view_settings, s.display.shading, s.cycles, s):
        for p in of.bl_rna.properties:
            if p.type in ("INT", "FLOAT", "BOOLEAN", "ENUM", "STRING"):
                v = getattr(of, p.identifier)
                found[of.bl_rna.identifier, p.identifier] = tuple(v) if hasattr(v, "__len__") and not isinstance(v, (str, set)) else str(v)
    return found, len(bpy.data.images), [(tuple(o.color), o.hide_render) for o in bpy.data.objects]


class Told:
    def __init__(self, folder):
        self.folder, self.said = folder, []

    def tell(self, **what):
        self.said.append(what)


scene = bpy.context.scene
people = bpy.data.collections.new("Players")
scene.collection.children.link(people)
bpy.ops.mesh.primitive_uv_sphere_add(location=(0, 2, 0))
people.objects.link(bpy.context.object)
# A leaf and a pane right in front of the camera: as solid boards they would hide the player.
for n, vmat in enumerate(({"ShaderName": "csgo_foliage.vfx", "IntParams": {"F_ALPHA_TEST": 1}}, {"ShaderName": "csgo_glass.vfx"})):
    bpy.ops.mesh.primitive_plane_add(size=50, location=scene.camera.location)
    board = bpy.context.object
    board.rotation_euler = scene.camera.rotation_euler
    board.location += scene.camera.matrix_world.to_3x3() @ Vector((0, 0, -1 - n))
    board.data.materials.append(bpy.data.materials.new("board"))
    board.data.materials[0]["vmat"] = vmat
scene.render.engine = "CYCLES"
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1000, 500, 70
scene.view_settings.exposure = 1.5
scene.frame_set(3)

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    root = Path(t)
    version = root / "versions" / "001-x"
    version.mkdir(parents=True)
    job, before = Told(root), facts()
    early.show(scene, [1, 2, 3, 4], version, job)
    assert job.said == [{"latest": "versions/001-x/early.png"}], job.said       # a broken call would only be a line in the log
    assert facts() == before
    assert [p.name for p in version.iterdir()] == ["early.png"]
    seen = bpy.data.images.load(str(version / "early.png"))
    assert tuple(seen.size) == (1280, 640), tuple(seen.size)
    px = seen.pixels[:]
    assert any(r > 0.4 and r > 2 * b for r, b in zip(px[::4], px[2::4])), "the player isn't orange"
    early.done_with(version, root)
    assert not list(version.iterdir())

    (version / "early.png").write_bytes(b"my own")
    early.done_with(version, root)
    assert (version / "early.png").read_bytes() == b"my own"
    early.show(scene, [1], version, job)
    early.done_with(version, root)
    assert [p.read_bytes() for p in version.iterdir()] == [b"my own"]

    early.show(scene, [1], version, job)
    with open(version / "early.png", "rb"):     # somebody looks at it (Windows then keeps the file): neither the import nor a finished render ends
        early.done_with(version, root)
        early.show(scene, [1], version, job)
    early.done_with(version, root)

    # The thread that watches over memory and disk goes on, whatever the time left does.
    def guarded(tell):
        looked, watch = [], files.Job.__new__(files.Job)
        watch.state, watch.pace, watch.places = {"status": "working", "updated": 0}, type("P", (), {"left": lambda self: 5.0})(), [root]
        watch.cancel_file, watch.tell = root / "cancel", tell

        def full(place):
            looked.append(place)
            watch.state["status"] = "working" if len(looked) < 3 else "done"

        kept = files.nearly_full, files.time.sleep
        files.nearly_full, files.time.sleep = full, lambda s: None
        try:
            watch.guard()
        finally:
            files.nearly_full, files.time.sleep = kept
        return len(looked)

    def refused(**what):
        raise PermissionError("progress.json is open")

    assert guarded(refused) == guarded(lambda **what: None) == 3

    draw, early.draw = early.draw, lambda *a: (_ for _ in ()).throw(RuntimeError("no graphics card"))
    early.show(scene, [1], version, job)        # a PC that can't draw it goes on without
    early.draw = draw
print("early test passed")
