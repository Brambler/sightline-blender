"""Inside Blender: blender --background --factory-startup --python tests/moods_test.py. Haze without speckles, still stars, where the sun stands."""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ADDON = Path(__file__).resolve().parents[1] / "addon"
sys.path.insert(0, str(ADDON / "worker"))
from sightline_blender import look, render, stars, sun
from sightline_blender.look import curves
from sightline_blender.settings import Schema

# Everything new is off unless a mood asks for it: looks saved before must come out as they were.
schema = Schema(ADDON / "settings.json")
plain = schema.defaults()
assert (plain["world"]["puddles"], plain["world"]["weathering_shade"], plain["air"]["clean"], plain["players"]["gun_sun"],
        plain["light"]["sun_side"], plain["light"]["sun_turn"]) == (0.0, False, False, 1.0, "any", 0.0)
assert (plain["effects"]["fire_cover"], plain["effects"]["fire_colour"], plain["effects"]["glow_fade"]) == (0.0, [1.0, 1.0, 1.0], 0.0)
assert json.loads((ADDON / "presets/mood/as-played.json").read_text("utf-8"))["settings"] == {}
assert set(look.SKIES) <= set(look.DAY)


def empty():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.use_light_tree = False
    return s


def lamp(name, kind, energy, angle=0.0):
    o = bpy.data.objects.new(name, bpy.data.lights.new(name, kind))
    o.data.energy = energy
    if kind == "SUN":
        o.data.angle = angle
    bpy.context.scene.collection.objects.link(o)
    return o


def box(name, at, size, into=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    o = bpy.context.object
    o.name, o.scale = name, size
    if into:
        for c in o.users_collection:
            c.objects.unlink(o)
        into.objects.link(o)
    return o


def suns():
    return [o for o in bpy.context.scene.objects if o.type == "LIGHT" and o.data.type == "SUN" and not o.hide_render]


# A sun in haze is drawn as many, with the same light in all.
s = empty()
for i in range(40):
    lamp(f"lamp {i}", "POINT", 5)
one, bolt = lamp("Sun", "SUN", 12.0, math.radians(6)), lamp("Lightning 1", "SUN", 0.0)
one.rotation_euler = (0.9, 0.0, 0.7)
aim = one.rotation_euler.to_matrix() @ Vector((0, 0, 1))
for f, v in ((1, 0.0), (10, 4.0)):
    bolt.data.energy = v
    bolt.data.keyframe_insert("energy", frame=f)
players = bpy.data.collections.new("lit players")
own = lamp("players sun", "SUN", 3.0)
own.light_linking.receiver_collection = players
render.steady(s)
assert len(suns()) == 3, "nothing asked for it"
s["sightline_steady"] = True
s.cycles.use_light_tree = True
render.steady(s)
assert len(suns()) == 3, "the light tree doesn't need it"
s.cycles.use_light_tree = False
render.steady(s)
s.frame_set(10)
many = 43 // 2
kinds = {n: [o for o in suns() if o.name.startswith(n)] for n in ("Sun", "Lightning", "players")}
assert [len(kinds[n]) for n in ("Sun", "Lightning", "players")] == [many, many, 1], {n: len(k) for n, k in kinds.items()}
assert abs(sum(o.data.energy for o in kinds["Sun"]) - 12) < 1e-3 and abs(sum(o.data.energy for o in kinds["Lightning"]) - 4) < 1e-3
bpy.context.view_layer.update()
ways = [o.matrix_world.to_3x3() @ Vector((0, 0, 1)) for o in kinds["Sun"]]
assert max(math.degrees(w.angle(aim)) for w in ways) < 3.01 and sum(ways, Vector()).normalized().angle(aim) < math.radians(0.3)
assert math.degrees(kinds["Sun"][0].data.angle) < 2
render.steady(s)
assert len(suns()) == 2 * many + 1, "asking again changed it"

# Stars: still in the world from frame to frame, still in the picture while one frame's shutter is open.
s = empty()
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
s.collection.objects.link(cam)
s.camera = cam
cam.rotation_mode = "XYZ"
for f in range(1, 11):
    cam.rotation_euler, cam.location = (1.4, 0.02 * f, 0.13 * f), (f, 2 * f, 1)
    cam.keyframe_insert("rotation_euler", frame=f)
    cam.keyframe_insert("location", frame=f)
sky = stars.add(s, 10, 1.0, s.collection)
assert len(sky.data.polygons) == stars.COUNT and not sky.visible_diffuse and not sky.visible_volume_scatter and sky.visible_camera
assert cam.data.clip_end > stars.FAR and all(k.interpolation == "CONSTANT" for c in curves(sky) for k in c.keyframe_points)


# A star smaller than a pixel is made bigger and dimmer, with the same light; one that is big enough stays.
_, size, colour = stars.places()
big, dim = stars.drawn(size, colour, 0.119)
assert big.min() > 0.08 and abs((big ** 2)[:, None] * dim - (size ** 2)[:, None] * colour).max() < 1e-9
assert stars.drawn(size, colour, 0.0)[0] is not None and (stars.drawn(size, colour, 0.0)[1] == colour).all()
s.camera.data.angle_x = math.radians(106.26)
assert abs(stars.pixel(s, 1280) - 0.1194) < 1e-3 and abs(stars.pixel(s, 1920) - 0.0796) < 1e-3


def seen_from(frame, part):
    s.frame_set(frame, subframe=part)
    graph = bpy.context.evaluated_depsgraph_get()
    a, b = (o.evaluated_get(graph).matrix_world for o in (sky, cam))
    return a, b.inverted() @ a


for f in (1, 4, 10):
    world, middle = seen_from(f, 0.0)
    assert world.to_quaternion().rotation_difference(Matrix().to_quaternion()).angle < 1e-3, (f, world)
    for part in (-0.25, 0.25):
        g = f + part
        _, moved = seen_from(int(g // 1), g % 1)
        assert moved.to_quaternion().rotation_difference(middle.to_quaternion()).angle < 1e-3, (f, part)
assert abs(stars.places()[0] - stars.places()[0]).max() == 0 and stars.places()[0][:, 2].min() > 0


# The sun stands ahead of the camera, whatever the player's own gun does in front of it; in a yard that is dark so, it stands where it lights.
def yard(walls):
    s = empty()
    s.frame_start, s.frame_end = 1, 6
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    s.collection.objects.link(cam)
    s.camera, cam.location, cam.rotation_euler = cam, (0, 0, 1.7), (math.radians(80), 0, 0)      # looks along +Y
    box("floor", (0, 0, -0.5), (400, 400, 1))
    for at, size in walls:
        box("wall", at, size)
    for name in ("Gun", "Effects"):
        c = bpy.data.collections.new(name)
        s.collection.children.link(c)
        box(name, (0.2, 1.0, 1.6), (3, 0.1, 3), c)
    bpy.context.view_layer.update()
    return s


def way(direction, height):
    d, h = math.radians(direction), math.radians(height)
    return Vector((math.cos(d) * math.cos(h), math.sin(d) * math.cos(h), math.sin(h)))


def off_view(direction):
    return abs((direction - 90 + 180) % 360 - 180)


s = yard([])
assert 30 <= off_view(sun.best(s, 14, way, "ahead")) <= 60 and 75 <= off_view(sun.best(s, 14, way, "side")) <= 105
assert not any(c.exclude for c in bpy.context.view_layer.layer_collection.children), "the gun stayed out of the scene"
s = yard([((0, 60, 30), (300, 1, 60)), ((-60, 0, 30), (1, 300, 60)), ((60, 0, 30), (1, 300, 60))])
assert off_view(sun.best(s, 14, way, "ahead")) > 120, "a dark yard"

# A share of the sun for the gun, the whole of it for everything else.
s = empty()
gun = bpy.data.collections.new("Gun")
s.collection.children.link(gun)
main = lamp("Sun", "SUN", 10.0)
look.sun_on_gun(main, 0.25)
less = bpy.data.objects["Sun on the gun"]
assert less.data.energy == 2.5 and main.data.energy == 10 and less.light_linking.receiver_collection == gun
assert main.light_linking.receiver_collection.collection_children[0].light_linking.link_state == "EXCLUDE"

# Weathering reaches the light CS2 stored in the map, and puddles lie flat only when asked for.
def surface():
    m = bpy.data.materials.new("wall")
    m.use_nodes = True
    baked, worn = (bpy.data.node_groups.new(n, "ShaderNodeTree") for n in ("Source baked irradiance", "weather"))
    baked.interface.new_socket("Diffuse colour", in_out="INPUT", socket_type="NodeSocketColor")
    worn.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
    for t in (baked, worn):
        m.node_tree.nodes.new("ShaderNodeGroup").node_tree = t
    return m


m = surface()
look.weather_shade([m])
assert [link.from_node.node_tree.name for link in m.node_tree.links if link.to_socket.name == "Diffuse colour"] == ["weather"]
for puddles, bumps in ((0.0, 0), (1.0, 1)):
    m = bpy.data.materials.new("floor")
    m.use_nodes = True
    look.wet_ground([m], 1.0, puddles)
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    assert len(b.inputs["Normal"].links) == bumps, puddles


# A flame in front of something as bright as ground in the sun: added to it, it is white; solid, it is orange. The bloom hides nothing.
def flame(name, own=(1.5, 0.9, 0.6, 1)):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    colour, strength = t.nodes.new("ShaderNodeRGB"), t.nodes.new("ShaderNodeValue")
    colour.outputs[0].default_value, strength.outputs[0].default_value = own, 1.0
    light, clear, both, out = (t.nodes.new("ShaderNode" + n) for n in ("Emission", "BsdfTransparent", "AddShader", "OutputMaterial"))
    for a, b in ((colour.outputs[0], light.inputs[0]), (strength.outputs[0], light.inputs[1]), (light.outputs[0], both.inputs[0]),
                 (clear.outputs[0], both.inputs[1]), (both.outputs[0], out.inputs["Surface"])):
        t.links.new(a, b)
    return m


def seen(names, cover, colour, strength=1.0, own=(1.5, 0.9, 0.6, 1)):
    """What one flame looks like in front of white, and whether a wall with the same picture kept its material."""
    s = empty()
    s.world = bpy.data.worlds.new("bright")
    s.world.use_nodes = True
    s.world.node_tree.nodes["Background"].inputs[0].default_value = (4, 4, 4, 1)
    s.camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    s.collection.objects.link(s.camera)
    m = flame(names, own)
    for name, z in (("Fire flames 1", -2), ("Hit on a wall", 5)):
        bpy.ops.mesh.primitive_plane_add(size=9, location=(0, 0, z))
        o = bpy.context.object
        o.name = name
        o.data.materials.append(m)
    look.recorded_effects(dict(plain["effects"], fire_cover=cover, fire_colour=colour, fire_strength=strength))
    r = s.render
    r.resolution_x = r.resolution_y = 4
    s.cycles.samples, s.cycles.use_denoising, s.view_settings.view_transform = 1, False, "Raw"
    r.image_settings.file_format, r.filepath = "OPEN_EXR", str(Path(bpy.app.tempdir) / "flame.exr")
    bpy.ops.render.render(write_still=True)
    picture = bpy.data.images.load(r.filepath)
    assert bpy.data.objects["Hit on a wall"].material_slots[0].material == m and len(m.node_tree.nodes) == 6
    return list(picture.pixels[:3]), bpy.data.objects["Fire flames 1"].material_slots[0].material == m


ORANGE = [1.0, 0.6, 0.28]
(r, g, b), same = seen("Impact fire glow", 0.0, [1.0, 1.0, 1.0])
assert same and b / r > 0.8, (r, g, b)
(r, g, b), same = seen("Impact fire glow", 3.0, ORANGE)
assert not same and b / r < 0.25 and r > 1, (r, g, b)
weak = seen("Impact fire glow", 3.0, ORANGE, 0.5)[0]
assert weak[0] < 0.6 * r and weak[2] / weak[0] < 0.3, ("a weaker flame still hides as much", weak)
green = seen("Impact burst glow", 3.0, ORANGE, own=(1.3, 1.5, 1.2, 1))[0]
assert green[1] < 0.5 * green[0], ("a greenish burst", green)
bloom = seen("Impact Soft glow.001 glow", 3.0, ORANGE)[0]
assert bloom[2] / bloom[0] > 0.8, bloom

# In the dark: a colour without cover still adds its light, and caps the green.
(r, g, b), _ = seen("Impact burst glow", 0.0, [1.0, 0.75, 0.12], own=(1.3, 1.5, 1.2, 1))
assert r - 4 > 1.4 and 0 < g - 4 < 0.6 * (r - 4) and b - 4 < g - 4, (r, g, b)

# A glow runs out gently: less near its rim, as much in its middle; other pictures are left alone.
empty()
for name, wired in (("Impact Soft glow glow", True), ("Impact fire glow", False)):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    picture, light = m.node_tree.nodes.new("ShaderNodeTexImage"), m.node_tree.nodes.new("ShaderNodeEmission")
    m.node_tree.links.new(picture.outputs["Alpha"], light.inputs["Strength"])
    for _ in range(2):      # two bursts share it: it is changed once
        bpy.ops.mesh.primitive_plane_add()
        bpy.context.object.data.materials.append(m)
    look.soft_glows(bpy.context.scene.objects, 2.0)
    first = light.inputs["Strength"].links[0].from_node
    assert (first.type == "MATH" and first.inputs[1].default_value == 3 and first.inputs[0].links[0].from_node == picture) if wired else first == picture, name
print("moods: all passed")
