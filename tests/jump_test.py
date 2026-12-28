"""blender --background --factory-startup --python-exit-code 1 --python tests/jump_test.py  (a few seconds, on the processor)

A figure that jumps from one picture to the next, a body's first two poses above all, is never drawn half see-through. What really moves keeps its blur."""
import math
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

ADDON = Path(__file__).resolve().parent.parent / "addon"
sys.dont_write_bytecode = True
sys.path[:0] = [str(ADDON / "worker"), str(ADDON / "pov"), str(ADDON / "sourcemvm" / "Python" / "blender")]
import blender_take as take  # noqa: E402
from sightline_blender import look  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine, scene.cycles.device, scene.cycles.samples, scene.cycles.use_denoising = "CYCLES", "CPU", 64, False
scene.cycles.use_adaptive_sampling, scene.cycles.max_bounces, scene.view_settings.view_transform = False, 0, "Raw"
scene.render.resolution_x, scene.render.resolution_y, scene.frame_end = 160, 80, 6
scene.render.image_settings.file_format = "PNG"
white = bpy.data.materials.new("white")
white.use_nodes = True
white.node_tree.nodes.clear()
shine, out = (white.node_tree.nodes.new(k) for k in ("ShaderNodeEmission", "ShaderNodeOutputMaterial"))
white.node_tree.links.new(shine.outputs[0], out.inputs[0])


def model():
    """A beam that hangs on one bone."""
    bones = bpy.data.armatures.new("bones")
    arm = bpy.data.objects.new("arm", bones)
    scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    b = bones.edit_bones.new("spine")
    b.head, b.tail = (0, 0, 0), (0, 0, 1)
    bpy.ops.object.mode_set(mode="OBJECT")
    m = bpy.data.meshes.new("beam")
    m.from_pydata([(x, y, z) for x in (-.1, .1) for y in (-.1, .1) for z in (-.6, .6)], [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    m.materials.append(white)
    o = bpy.data.objects.new("beam", m)
    o.parent = arm
    scene.collection.objects.link(o)
    o.vertex_groups.new(name="spine").add(range(8), 1, "REPLACE")
    o.modifiers.new("arm", "ARMATURE").object = arm
    return [arm, o]


def at(x, turn=0):
    """A place in Source's own numbers: inches, a turn, size 1."""
    a = math.radians(turn) / 2
    return [x, 0.0, 0.0, math.sin(a), 0.0, 0.0, math.cos(a), 1.0]


def rows(*frames):
    """For each picture: {who: (role, root, bone)}"""
    return [{"entities": [{"role": role, "handle": who, "asset": 0, "world": root, "bones": [bone]} for who, (role, root, bone) in f.items()]} for f in frames]


def drawn(frame, blur):
    look.camera(scene, None, {"zoom": 1.0, "blur": blur, "focus": "off"})
    scene.frame_set(frame)
    with tempfile.TemporaryDirectory() as d:
        scene.render.filepath = str(Path(d) / "p.png")
        bpy.ops.render.render(write_still=True)
        i = bpy.data.images.load(scene.render.filepath)
        p = np.array(i.pixels[:]).reshape(80, 160, 4)[..., 0]
        bpy.data.images.remove(i)
    return p


def scene_of(*frames):
    scene.render.fps = 64
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    asset = {"model": "agents/models/beam.vmdl", "meshMask": 1, "bones": ["spine"]}
    take.import_animation(scene, None, {}, rows(*frames), {0: asset}, {take.template_key(asset): model()}, 100)
    lens = bpy.data.objects.new("lens", bpy.data.cameras.new("lens"))
    scene.collection.objects.link(lens)
    scene.camera, lens.data.type, lens.data.ortho_scale = lens, "ORTHO", 4
    lens.location, lens.rotation_euler = (0, 0, 5), (0, 0, math.pi / 2)         # from above; Source's x runs across the picture


def clear(what, frame, blur):
    """How much of the picture is neither the figure nor the background."""
    sharp, now = drawn(frame, 0), drawn(frame, blur)
    assert sharp.max() > .9 and 50 < (sharp > .5).sum() < 4000, (what, frame, "nothing to see")
    return float(np.abs(sharp - now).mean() / (sharp > .5).mean())


alive, falling = lambda x: ("player", at(x), at(x)), lambda x, turn: ("ragdoll", at(x, turn), at(x, turn))
for blur in (.5, 1.0):
    # the living player for three pictures, then the body: first in the same pose, then turned and thrown aside
    scene_of(*[{1: alive(0)}] * 3, {2: falling(0, 0)}, {2: falling(20, 120)}, {2: falling(20, 120)})
    for f in (3, 4, 5, 6):
        n = clear("body", f, blur)
        assert n < .02, f"picture {f} at blur {blur}: {n:.3f} of the body is smeared"
# put somewhere else, and gone for a picture in between
scene_of(*[{1: alive(-30)}] * 2, *[{1: alive(-30 + 1e-3)}], *[{1: alive(-30 + 300)}] * 1, *[{1: alive(30)}] * 2)
for f in (3, 5):
    assert clear("new round", f, .5) < .02
scene_of(*[{1: alive(-30)}] * 2, {3: alive(0)}, *[{1: alive(30)}] * 3)
for f in (2, 4):
    assert clear("gone in between", f, .5) < .02
# what moves has its blur, a player as well as a body from its second picture on
scene_of(*[{1: alive(-30 + 8 * f)} for f in range(6)])
assert clear("runs", 3, .5) > .1
scene_of({1: alive(0)}, {1: alive(0)}, *[{2: falling(8 * f, 0)} for f in range(4)])
assert clear("falls", 5, .5) > .1
# at few pictures a second a real movement goes further from one to the next
one = lambda x: {"world": [x, 0, 0]}
assert not take.jumps("player", [1, 2], 3, one(0), one(150), 64) and take.jumps("player", [1, 2], 3, one(0), one(250), 64)
assert not take.jumps("player", [1, 2], 3, one(0), one(400), 10) and take.jumps("player", [1, 2], 3, one(0), one(800), 10)
print("PASSED: a jump is hard, a movement is blurred")
