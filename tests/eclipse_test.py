"""The Eclipse sky: a black disc with a bright rim where the sun stands, the same whichever way that is, and the light it gives stays its own colour.
Run in Blender: blender --background --factory-startup --python tests/eclipse_test.py"""
import math
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ADDON = Path(__file__).resolve().parents[1] / "addon"
sys.path.insert(0, str(ADDON / "worker"))
from sightline_blender import eclipse  # noqa: E402
from sightline_blender.settings import Schema, load_presets  # noqa: E402

HEIGHT, SIZE = math.radians(29.2), 96


def way(turn):
    a = math.radians(turn)
    return Vector((math.cos(a) * math.cos(HEIGHT), math.sin(a) * math.cos(HEIGHT), math.sin(HEIGHT)))


def world(toward, light=(0.04, 0.23, 0.42)):
    w = bpy.data.worlds.new("Sky")
    w.use_nodes = True
    bpy.context.scene.world = w
    eclipse.sky(w.node_tree, next(n for n in w.node_tree.nodes if n.type == "BACKGROUND"), toward, light)


def draw():
    s, out = bpy.context.scene, Path(tempfile.gettempdir()) / "sightline-eclipse-test.exr"
    s.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(out))
    p = np.array(image.pixels[:]).reshape(SIZE, SIZE, -1)[..., :3]
    bpy.data.images.remove(image)
    out.unlink()
    return p


bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.engine, s.cycles.samples, s.cycles.use_denoising = "CYCLES", 16, False
s.render.resolution_x = s.render.resolution_y = SIZE
s.render.image_settings.file_format = "OPEN_EXR"
s.camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
s.collection.objects.link(s.camera)
s.camera.data.angle = math.radians(40)

seen = []
for turn in (9.5, 130):
    world(way(turn))
    s.camera.rotation_euler = way(turn).to_track_quat("-Z", "Y").to_euler()
    seen.append(draw())
one, other = seen
mid = SIZE // 2
assert one[mid, mid].max() < 0.02, ("the disc is black", one[mid, mid])
edge = mid + round(0.083 / math.tan(math.radians(20)) * mid)
assert one[mid, edge - 1:edge + 2].max() > 5, ("with a bright rim", one[mid, edge - 2:edge + 3].tolist())
assert one[2, mid, 0] > 3 * one[2, mid, 2], ("in red dust", one[2, mid])
assert np.abs(one - other).mean() < 0.02 * one.mean(), ("the same whichever way it stands", np.abs(one - other).mean(), one.mean())

# A white matt floor sees only the light it gives.
bpy.ops.mesh.primitive_plane_add(size=50)
m = bpy.data.materials.new("White")
m.use_nodes = True
b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
b.inputs["Base Color"].default_value, b.inputs["Specular IOR Level"].default_value = (1, 1, 1, 1), 0
bpy.context.object.data.materials.append(m)
s.camera.location, s.camera.rotation_euler = (0, 0, 3), (0, 0, 0)
floor = draw().mean((0, 1))
assert np.abs(floor / (0.04, 0.23, 0.42) - 1).max() < 0.1, ("the floor has the colour of the light", floor)

schema = Schema(ADDON / "settings.json")
presets = load_presets(schema, ADDON / "presets")
look = presets["totality"]
assert presets[look["with"]["camera"]]["kind"] == "camera" and "own_sky" not in look, "it comes with its style and without a scene file"
print("eclipse: all passed")
