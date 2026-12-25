"""Recorded smoke's own lights reach nothing else and leave with the map's light. In Blender:
blender --background --factory-startup --python tests/smoke_light_test.py  (about 10 s, on the processor)"""
import json
import os
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

ADDON = Path(__file__).resolve().parents[1] / "addon"
sys.path[:0] = [str(ADDON / "pov"), str(ADDON / "worker")]
import settings as pov_settings  # noqa: E402
import smoke_shape  # noqa: E402

DOC = json.loads((ADDON / "settings.json").read_text(encoding="utf-8"))
DEFAULTS = {g["id"]: {x["id"]: x["default"] for x in g["settings"]} for g in DOC["groups"]}


def scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine, s.cycles.device, s.cycles.samples, s.cycles.use_denoising = "CYCLES", "CPU", 16, False
    bpy.ops.mesh.primitive_plane_add(size=20)
    bpy.ops.object.light_add(type="SUN")
    bpy.context.object.name, bpy.context.object.data.energy = "Sun", 3.0
    clouds = []
    for x in (-2, 2):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(x, 0, 2))
        o = bpy.context.object
        o["mvm_smoke_color"] = 1
        m = bpy.data.materials.new("smoke")
        m.use_nodes = True
        t = m.node_tree
        t.nodes.clear()
        v, out, glow = (t.nodes.new(k) for k in ("ShaderNodeVolumePrincipled", "ShaderNodeOutputMaterial", "ShaderNodeValue"))
        glow.label, glow.outputs[0].default_value = "Skylight", 0.0
        v.inputs["Density"].default_value = 8.0
        t.links.new(glow.outputs[0], v.inputs["Emission Strength"])
        t.links.new(v.outputs[0], out.inputs["Volume"])
        o.data.materials.append(m)
        clouds.append(o)
    return s, clouds


def seen(s):
    """How bright the left cloud, the right cloud and the ground between them are, from above."""
    c = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    c.data.type, c.data.ortho_scale, c.location = "ORTHO", 8, (0, 0, 9)
    s.collection.objects.link(c)
    s.camera, r = c, s.render
    r.resolution_x, r.resolution_y, r.image_settings.file_format = 64, 32, "OPEN_EXR"
    with tempfile.TemporaryDirectory() as folder:
        r.filepath = os.path.join(folder, "a.exr")
        bpy.ops.render.render(write_still=True)
        i = bpy.data.images.load(r.filepath)
        a = np.array(i.pixels[:]).reshape(32, 64, 4)[12:20, :, 0]
        bpy.data.images.remove(i)
    return [round(float(a[:, x - 2:x + 2].mean()), 3) for x in (16, 48, 32)]


s, (left, right) = scene()
Q = pov_settings.merge({})["smoke"]
smoke_shape.room_light(s, left, (0.8, 0.5, 0.3), Q["room"])
bpy.data.objects["Sun"].hide_render = True
only = seen(s)
assert only[0] > 0.1 and only[1] < 0.002 and only[2] < 0.002, ("the ceiling light reaches its own cloud alone", only)

from sightline_blender import look  # noqa: E402


def after(stored, **light):
    s, clouds = scene()
    smoke_shape.room_light(s, clouds[0], (0.8, 0.5, 0.3), Q["room"])
    assert smoke_shape.sun(s, clouds, Q["sun"]) == 2
    for o in clouds:
        next(n for n in o.data.materials[0].node_tree.nodes if n.label == "Skylight").outputs[0].default_value = 1.0
    look.light(s, {**DEFAULTS["light"], **light}, {**DEFAULTS["players"], "show": False, "gun_light": 0.0}, stored)
    lit = {o.name: round(o.data.energy, 3) for o in s.objects if o.type == "LIGHT" and not o.hide_render and o.data.energy}
    return lit, next(n for n in clouds[0].data.materials[0].node_tree.nodes if n.label == "Skylight").outputs[0].default_value


lit, glow = after(True, sun="map", sky="map", sun_strength=0.5)
assert set(lit) == {"Sun", "Sun on smoke", "Room light on smoke"} and glow == 1.0, (lit, glow)
assert lit["Sun"] == 1.5 and lit["Sun on smoke"] == round(1.5 * Q["sun"], 3), lit
lit, glow = after(False, sun="map", sky="map")
assert set(lit) == {"Sun"}, ("without the map's stored light one sun lights all", lit)
lit, glow = after(False, sun="off", sky="night")
assert not lit and glow < 0.1, ("at night smoke doesn't glow like by day", lit, glow)


def inside(pocket):
    """How bright a glowing cloud is from its middle, all in the dark."""
    s, (cloud, other) = scene()
    bpy.data.objects["Sun"].hide_render = other.hide_render = True
    t = cloud.data.materials[0].node_tree
    v = next(n for n in t.nodes if n.type == "PRINCIPLED_VOLUME")
    value = lambda x: (lambda n: (setattr(n.outputs[0], "default_value", x), n.outputs[0])[1])(t.nodes.new("ShaderNodeValue"))
    t.links.new(value(8.0), v.inputs["Density"])
    t.links.new(value(8.0), v.inputs["Emission Strength"])
    v.inputs["Color"].default_value = (0, 0, 0, 1)
    c = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    c.location, c.data.clip_start = (-2, 0, 2), 0.001
    s.collection.objects.link(c)
    s.camera, r = c, s.render
    if pocket:
        assert smoke_shape.pocket(cloud.data.materials[0], c, pocket)
    r.resolution_x, r.resolution_y, r.image_settings.file_format = 16, 16, "OPEN_EXR"
    with tempfile.TemporaryDirectory() as folder:
        r.filepath = os.path.join(folder, "a.exr")
        bpy.ops.render.render(write_still=True)
        i = bpy.data.images.load(r.filepath)
        a = float(np.array(i.pixels[:]).reshape(-1, 4)[:, 0].mean())
        bpy.data.images.remove(i)
    return round(a, 3)


full, cleared, far = inside(None), inside((0.1, 0.4)), inside((2.0, 3.0))
assert abs(cleared - full) < 0.1 * full, ("clear smoke round the camera must not glow", full, cleared)
assert far < 0.002, ("and none is left where all of it is cleared", far)
print("PASSED", only, full, cleared, far)
