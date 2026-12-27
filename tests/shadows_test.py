"""blender --background --factory-startup --python-exit-code 1 --python tests/shadows_test.py  (about 10 s, on the processor)

What spares Cycles work (shadows.py) must not change a picture: the same small room is drawn before and after, wall by wall and ray by ray."""
import os
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

ADDON = Path(__file__).resolve().parent.parent / "addon"
sys.dont_write_bytecode = True
sys.path[:0] = [str(ADDON / "worker"), str(ADDON / "pov"), str(ADDON / "sourcemvm" / "Python" / "blender")]
import sun_shadows  # noqa: E402
from blender_take_overlays import hide_back_faces, restore_overlay_blending  # noqa: E402
from sightline_blender import shadows  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine, scene.cycles.device, scene.cycles.samples, scene.cycles.use_denoising = "CYCLES", "CPU", 16, False
scene.cycles.use_adaptive_sampling, scene.cycles.max_bounces, scene.view_settings.view_transform = False, 0, "Raw"
scene.render.resolution_x, scene.render.resolution_y = 240, 80
scene.render.image_settings.file_format, scene.render.image_settings.color_depth = "PNG", "16"
picture = bpy.data.images.new("half", 64, 64, alpha=True)       # left half there, right half a hole
half = np.zeros((64, 64, 4), "f")
half[..., :3], half[:, :32, 3] = 0.5, 1
picture.pixels[:] = half.ravel()
picture.pack()


def quad(name, x, z, w, material, h=None):
    m = bpy.data.meshes.new(name)
    h = h or w
    m.from_pydata([(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], [], [(0, 1, 2, 3)])
    m.uv_layers.new(name="UVMap").data.foreach_set("uv", [0, 0, 1, 0, 1, 1, 0, 1])
    m.materials.append(material)
    o = bpy.data.objects.new(name, m)
    o.location = x, 0, z
    scene.collection.objects.link(o)
    return o


def drawn():
    f = os.path.join(tempfile.mkdtemp(prefix="sightline-shadows-"), "t.png")
    scene.render.filepath = f
    bpy.ops.render.render(write_still=True)
    i = bpy.data.images.load(f)
    i.colorspace_settings.name = "Non-Color"
    p = np.array(i.pixels[:]).reshape(80, 240, 4)[..., :3].copy()
    bpy.data.images.remove(i)
    os.remove(f)
    os.rmdir(os.path.dirname(f))
    return p


def wall(name, change=None, hidden=True, vmat=None):
    """A material as the importer makes them: Principled, and its back hidden from the camera."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m["vmat"] = vmat or {"ShaderName": "csgo_environment.vfx"}
    m.use_backface_culling = True
    t = m.node_tree
    b = next(n for n in t.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    if change:
        change(t, b)
    if hidden:
        assert hide_back_faces([m]) == 1, name
    return m


def inside(tree, shader):
    """The shader, mixed half and half into what the surface was."""
    out = next(n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
    mix = tree.nodes.new("ShaderNodeMixShader")
    tree.links.new(out.inputs[0].links[0].from_socket, mix.inputs[1])
    tree.links.new(tree.nodes.new(shader).outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], out.inputs[0])


def fence(t, b):
    n = t.nodes.new("ShaderNodeTexImage")
    n.image = picture
    t.links.new(n.outputs["Alpha"], b.inputs["Alpha"])


def in_a_group(t, _):
    g = bpy.data.node_groups.new("holds a see-through one", "ShaderNodeTree")
    g.interface.new_socket(name="Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    g.links.new(g.nodes.new("ShaderNodeBsdfTransparent").outputs[0], g.nodes.new("NodeGroupOutput").inputs[0])
    n = t.nodes.new("ShaderNodeGroup")
    n.node_tree = g


def changed(name, change):
    """A wall whose hidden back somebody changed afterwards."""
    m = wall(name)
    change(m.node_tree, next(n for n in m.node_tree.nodes if n.label == shadows.HIDES_BACKS))
    return m


# ---- Which materials are solid ---------------------------------------------------------------------------------------------------------------

def keyed(name, node, value, how="keyed"):
    """A wall in which one value changes with time."""
    m = wall(name)
    s = node(m.node_tree).inputs[value]
    if how == "keyed":
        s.keyframe_insert("default_value", frame=1)
    elif how == "in a strip":
        s.keyframe_insert("default_value", frame=1)
        moves = m.node_tree.animation_data
        moves.nla_tracks.new().strips.new("fade", 1, moves.action)
        moves.action = None
    else:
        s.driver_add("default_value").driver.expression = "1"
    return m


the = lambda kind, k=0: lambda t: [n for n in t.nodes if n.bl_idname == "ShaderNode" + kind][k]
plain = wall("plain")
rough = wall("something else in it changes")
rough.node_tree.nodes.new("ShaderNodeValue").outputs[0].keyframe_insert("default_value", frame=1)
overlay = wall("graffiti", hidden=False, vmat={"ShaderName": "csgo_static_overlay.vfx", "IntParams": {"F_BLEND_MODE": 5}})
overlaid = restore_overlay_blending([overlay])
through = {
    "a fence": wall("a fence", fence),
    "half there": wall("half there", lambda t, b: setattr(b.inputs["Alpha"], "default_value", 0.5)),
    "glass": wall("glass", lambda t, b: setattr(b.inputs["Transmission Weight"], "default_value", 1.0)),
    "a glass shader": wall("a glass shader", lambda t, b: inside(t, "ShaderNodeBsdfGlass")),
    "a second see-through shader": wall("a second see-through shader", lambda t, b: inside(t, "ShaderNodeBsdfTransparent")),
    "one in a group": wall("one in a group", in_a_group),
    "never hidden": wall("never hidden", hidden=False),         # Cycles sees for itself that it is solid
    "hidden from all rays": changed("hidden from all rays", lambda t, n: t.links.remove(n.inputs[0].links[0].from_node.inputs[1].links[0])),
    "a hair shader": wall("a hair shader", lambda t, b: inside(t, "ShaderNodeBsdfHairPrincipled")),
    "fades out": keyed("fades out", the("BsdfPrincipled"), "Alpha"),
    "fades out in a strip": keyed("fades out in a strip", the("BsdfPrincipled"), "Alpha", "in a strip"),
    "turns to glass": keyed("turns to glass", the("BsdfPrincipled"), "Transmission Weight", "driven"),
    "a share that changes": keyed("a share that changes", lambda t: next(n for n in t.nodes if n.bl_idname == "ShaderNodeMath" and n.operation == "SUBTRACT"), 0),
    "a muted mix": changed("a muted mix", lambda t, n: setattr(n, "mute", True)),
    "a muted link": changed("a muted link", lambda t, n: setattr(n.inputs[0].links[0], "is_muted", True)),
    "a fixed share": changed("a fixed share", lambda t, n: t.links.remove(n.inputs[0].links[0])),
}
assert overlaid == 1
through["graffiti"] = overlay
assert shadows.solid(plain) and shadows.solid(rough)
for name, m in through.items():
    assert not shadows.solid(m), name
print("which materials are solid: passed")

# ---- A lamp behind walls: the shadows stay as they were -------------------------------------------------------------------------------------

floor = quad("floor", 0, 0, 3.2, wall("floor", hidden=False), 1.2)
back = plain.copy()                 # its back is towards the lamp and the camera: not to be seen, but its shadow is
row = (plain, through["a fence"], through["half there"], through["glass"], back)
for k, m in enumerate(row):
    o = quad(m.name, -2.4 + 1.2 * k, 1, 0.4, m)
    o.visible_camera = m is back
    if m is back:
        o.rotation_euler.x = np.pi
lamp = bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", "SUN"))
lamp.data.energy, lamp.data.angle, lamp.location = 3, 0.05, (0, 0, 4)
camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
camera.data.type, camera.data.ortho_scale, camera.location = "ORTHO", 6, (0, 0, 5)
for o in (lamp, camera):
    scene.collection.objects.link(o)
scene.camera = camera
before = drawn()
assert shadows.settle(scene) == (3, 0) and not plain.use_transparent_shadow and not back.use_transparent_shadow and all(m.use_transparent_shadow for m in through.values())
after = drawn()
for x in (24, 216):
    assert before[40, x].max() < 0.02 < 0.2 < before[40, 48].min(), (before[40, x], before[40, 48], "there must be a shadow and light beside it")
assert np.abs(after - before).max() < 0.002, np.abs(after - before).max()
assert shadows.settle(scene) == (0, 0), "a second time finds nothing left to do"
print("walls: passed, largest difference", np.abs(after - before).max())

# ---- Rays towards the sun: sent only where they count ----------------------------------------------------------------------------------------

for o in list(scene.objects):
    if o.type != "CAMERA":
        bpy.data.objects.remove(o)
crate = bpy.data.materials.new("crate")
link_fence = wall("metal_chainlink_01", fence, hidden=False)
things = [quad("fence", -1.5, 1, 0.8, link_fence), quad("fence behind it", -1.5, 1.5, 0.8, link_fence), quad("pole", -0.85, 2, 0.1, crate),
          quad("crate", 0.6, 1, 0.3, crate), quad("crate in the dark", 2, 1, 0.8, crate)]
for o in things:
    o.visible_camera = False


def sunlit(through):
    """A ground whose baked sunlight is 1 up to x = 1 and 0 beyond, with the rays of sun_shadows.py. Blue shows whether the first ray hit."""
    g = bpy.data.node_groups.new("Source baked irradiance", "ShaderNodeTree")
    for n in ("Light", "Hit"):
        g.interface.new_socket(name=n, in_out="OUTPUT", socket_type="NodeSocketFloat")
    N, L = g.nodes.new, g.links.new
    at, x, light, direct, length, out = (N("ShaderNode" + k) if k != "Out" else N("NodeGroupOutput") for k in
                                         ("NewGeometry", "SeparateXYZ", "Math", "VectorMath", "VectorMath", "Out"))
    light.operation, light.inputs[1].default_value = "LESS_THAN", 1.0
    direct.operation, direct.label, length.operation = "SCALE", sun_shadows.LABEL, "DOT_PRODUCT"
    direct.inputs[0].default_value, length.inputs[1].default_value = (1, 1, 1), (1, 0, 0)
    L(at.outputs["Position"], x.inputs[0])
    L(x.outputs[0], light.inputs[0])
    L(light.outputs[0], direct.inputs["Scale"])
    L(direct.outputs[0], length.inputs[0])
    L(length.outputs["Value"], out.inputs[0])
    _, _, pictures = sun_shadows.mark(things, ["chainlink"])
    assert len(pictures) == 1 and sun_shadows.wire(g, (0, 0, 1), 50, 0.01, pictures, through)
    first = next(n for n in g.nodes if n.bl_idname == "ShaderNodeRaycast" and n.inputs["Position"].links[0].from_node.operation == "ADD")
    L(first.outputs["Is Hit"], out.inputs[1])
    m = bpy.data.materials.new("ground")
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    group, colour, glow, end = (t.nodes.new("ShaderNode" + k) for k in ("Group", "CombineXYZ", "Emission", "OutputMaterial"))
    group.node_tree = g
    t.links.new(group.outputs[0], colour.inputs[0])
    t.links.new(group.outputs[1], colour.inputs[2])
    t.links.new(colour.outputs[0], glow.inputs[0])
    t.links.new(glow.outputs[0], end.inputs[0])
    return g, m


for deep in (3, 0):
    group, ground = sunlit(deep)
    o = quad("ground", 0, 0, 3.2, ground, 1.2)
    before = drawn()
    other = next(n for n in group.nodes if n.bl_idname == "ShaderNodeSeparateXYZ")
    other.mute = True
    assert shadows.settle(scene)[1] == 0, "somebody muted a part of it"
    other.mute = False
    assert shadows.settle(scene)[1] == deep + 1
    after = drawn()
    x = lambda v: int((v + 3) * 40)
    # wire, both holes, the pole behind both holes, open ground, the crate, and the dark side with a crate over it
    seen = [round(float(before[40, x(v), 0]), 2) for v in (-2.0, -1.2, -0.85, 0.0, 0.6, 2.0)]
    assert seen == ([0, 1, 0, 1, 0, 0] if deep else [0, 1, 1, 1, 0, 0]), seen
    assert np.abs(after[..., 0] - before[..., 0]).max() == 0, "the sunlight changed"
    assert before[40, x(2.0), 2] == 1 and after[40, x(2.0), 2] == 0, "in the dark no ray should be sent"
    assert (after[:, :x(0.95), 2] == before[:, :x(0.95), 2]).all()
    assert shadows.settle(scene)[1] == 0, "a second time finds nothing left to do"
    bpy.data.objects.remove(o)
    bpy.data.node_groups.remove(group)
print("rays towards the sun: passed")

scene.render.engine = "BLENDER_EEVEE"
assert shadows.settle(scene) == (0, 0)
print("shadows: all passed")
