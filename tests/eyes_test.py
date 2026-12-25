"""The eyes of a face: pupil, iris and white in the right place, turning with the head, and nothing on faces without them.
Run in Blender: blender --background --factory-startup --python tests/eyes_test.py"""
import math
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon/worker"))
from sightline_blender import eyes  # noqa: E402

HOLD = tempfile.TemporaryDirectory(prefix="sightline-eyes-", ignore_cleanup_errors=True)
TEMP = Path(HOLD.name)
BALL, MIDDLES = 0.0152, {"eyeball_l": Vector((0.034, -0.055, 1.85)), "eyeball_r": Vector((-0.034, -0.055, 1.85))}


def picture(name, colours):
    """A picture file, as the importer gives them. The colours are what they are in light, so the file holds them brighter."""
    image = bpy.data.images.new(name, *colours.shape[1::-1], alpha=True)
    stored = colours.copy()
    stored[..., :3] = np.where(colours[..., :3] < 0.0031308, colours[..., :3] * 12.92, 1.055 * colours[..., :3] ** (1 / 2.4) - 0.055)
    image.alpha_mode = "CHANNEL_PACKED"
    image.pixels.foreach_set(stored.astype(np.float32).ravel())
    image.filepath_raw, image.file_format = str(TEMP / f"{name}.png"), "PNG"
    image.save()
    return bpy.data.images.load(image.filepath_raw)


def eyeball(size=128):
    """A white ball with a grey-green iris; its upper half and its right half differ, so a flipped picture shows."""
    y, x = (np.mgrid[:size, :size] + 0.5) / size * 2 - 1
    p = np.ones((size, size, 4)) * (0.8, 0.8, 0.8, 0)
    iris = np.hypot(x, y) < 0.4
    p[iris] = (0.1, 0.1, 0.1, 1)
    p[iris & (y > 0), 1] = 0.6
    p[iris & (x > 0), 0] = 0.6
    return p


def face(name, on, **numbers):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    shader = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (0, 0, 1, 1)
    m["vmat"] = {"ShaderName": "csgo_character.vfx", "IntParams": {"F_EYEBALLS": 1} if on else {"F_CLOTH_SHADING": 1},
                 "FloatParams": {f"g_flEye{k}1": float(v) for k, v in numbers.items()},
                 "TextureParams": {"g_tEyeAlbedo1": "ball", "g_tEyeMask1": "mask"}}
    return m


def head(material, x):
    rig = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    top = rig.data.edit_bones.new("head_0")
    top.head, top.tail = (0, 0, 1.75), (0, 0, 1.95)
    for n, at in dict(MIDDLES, eye_target=Vector((0, -2.54, 1.85))).items():
        b = rig.data.edit_bones.new(n)
        b.head, b.tail, b.parent = at, at + Vector((0.01, 0.02, 0)), top      # a bone's own turn mustn't matter
    bpy.ops.object.mode_set(mode="OBJECT")
    parts = []
    for at in MIDDLES.values():
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=BALL, location=at)
        bpy.ops.object.transform_apply(location=True)
        parts.append(bpy.context.object)
    bpy.context.view_layer.objects.active = parts[0]
    for p in parts:
        p.select_set(True)
    bpy.ops.object.join()
    o = bpy.context.object
    o.data.materials.append(material)
    o.vertex_groups.new(name="head_0").add(range(len(o.data.vertices)), 1, "REPLACE")
    o.modifiers.new("Rig", "ARMATURE").object = rig
    o.parent = rig
    rig.location.x = x
    return rig, o


def draw(at, size=64):
    """The bare colour of what a flat camera sees in front of `at`, one eye across the picture."""
    s = bpy.context.scene
    s.render.engine, s.cycles.samples, s.render.film_transparent = "CYCLES", 16, True
    s.render.resolution_x = s.render.resolution_y = size
    s.view_settings.view_transform = "Raw"
    s.render.image_settings.file_format, s.render.image_settings.color_depth = "PNG", "16"
    if s.camera is None:
        s.camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        s.collection.objects.link(s.camera)
        s.camera.data.type, s.camera.data.ortho_scale, s.camera.data.clip_start = "ORTHO", BALL * 2, 0.001
    s.camera.matrix_world = Matrix.Translation(at + Vector((0, -0.3, 0))) @ Matrix.Rotation(math.pi / 2, 4, "X")
    out = TEMP / "seen.png"
    s.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(out))
    image.colorspace_settings.name = "Non-Color"
    p = np.array(image.pixels[:]).reshape(size, size, 4)[..., :3]
    bpy.data.images.remove(image)
    out.unlink()
    return p


def bare(material):
    t = material.node_tree
    shader = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    glow, end = t.nodes.new("ShaderNodeEmission"), next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL")
    if shader.inputs["Base Color"].is_linked:
        t.links.new(shader.inputs["Base Color"].links[0].from_socket, glow.inputs["Color"])
    else:
        glow.inputs["Color"].default_value = shader.inputs["Base Color"].default_value
    t.links.new(glow.outputs[0], end.inputs["Surface"])


def near(have, want, what, slack=0.06):
    assert np.abs(np.array(have) - want).max() < slack, (what, np.round(have, 2).tolist(), want)


bpy.ops.wm.read_factory_settings(use_empty=True)
pictures = {"ball": picture("ball", eyeball()), "mask": picture("mask", np.ones((4, 4, 4)))}
one, covered = face("Face", True, PupilSize=0.15), face("Gas mask", False)
turned = face("Hue", True, PupilSize=0.15, HueShift=math.pi, BallWalleyeL=20, BallWalleyeR=20)
(rig, _), (_, plain), (_, other) = head(one, 0), head(covered, 1), head(turned, 2)
nodes = len(covered.node_tree.nodes)
tree = one.node_tree                        # as in an imported map: the face's colour goes to the shader and to the stored light
skin, light = tree.nodes.new("ShaderNodeRGB"), tree.nodes.new("ShaderNodeVectorMath")
skin.outputs[0].default_value = (0, 0, 1, 1)
tree.links.new(skin.outputs[0], light.inputs[0])
tree.links.new(skin.outputs[0], next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"])
assert eyes.apply(bpy.data.objects, pictures.get) == 2
assert len(covered.node_tree.nodes) == nodes and eyes.PLACE not in plain.data.attributes, "a covered face stays as it was"
assert eyes.apply(bpy.data.objects, pictures.get) == 0, "not twice"
shader = next(n for n in one.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
assert shader.inputs["Roughness"].is_linked, "eyes shine"
assert light.inputs[0].links[0].from_socket == shader.inputs["Base Color"].links[0].from_socket, "the stored light falls on the eyes too"
for m in (one, turned):
    bare(m)

for name in MIDDLES:
    p = draw(MIDDLES[name])
    near(p[32, 32], (0, 0, 0), f"{name}: the pupil")
    f = 0.96        # a little darker away from the middle
    near(p[40, 40], (0.6 * f, 0.6 * f, 0.1), f"{name}: up and right")
    near(p[24, 24], (0.1, 0.1, 0.1), f"{name}: down and left")
    near(p[40, 24], (0.1, 0.6 * f, 0.1), f"{name}: up and left")
    near(p[32, 50], (0.8 * 0.82,) * 3, f"{name}: the white", 0.08)
    assert p[32, 63, 2] > 5 * p[32, 63, 0], (f"{name}: the rim is the face's own", p[32, 63])

rig.rotation_euler.z = math.radians(30)     # to their left: seen from in front the pupil goes right
bpy.context.view_layer.update()
p = draw(rig.matrix_world @ MIDDLES["eyeball_l"])
near(p[32, 32 + round(32 * math.sin(math.radians(30)))], (0, 0, 0), "the eye turns with the head")
near(p[32, 32], (0.8 * 0.866,) * 3, "and the white comes to the front")

for name, side in (("eyeball_l", 1), ("eyeball_r", -1)):
    p = draw(MIDDLES[name] + Vector((2, 0, 0)))
    near(p[32, 32 + side * round(32 * math.sin(math.radians(20)))], (0, 0, 0), f"{name}: outward")
p = draw(MIDDLES["eyeball_l"] + Vector((2, 0, 0)))
c = p[40, 32 + round(32 * math.sin(math.radians(20))) + 4]
assert c[2] > c[0] and c[2] > c[1], ("half a turn makes yellow blue", c)
print("eyes: all passed")
