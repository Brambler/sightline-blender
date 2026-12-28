"""Run in Blender: moving models get the map's light probes, and the ground below them only where no probe volume reaches."""
import os, sys
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "addon")
sys.path[:0] = [os.path.join(A, "worker"), os.path.join(A, "pov"), os.path.join(A, "sourcemvm", "Python", "blender")]
import bpy
import numpy as np
import blender_take_lightmaps as maps
import blender_take_lightprobes as probes

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 1, 4


def made(name, place, material, ends=None, hidden=False):
    bpy.ops.mesh.primitive_cube_add(size=1, location=place)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(material)
    obj.hide_render = hidden
    if ends:
        for frame, x in ((1, place[0]), (4, ends)):
            obj.location.x = x
            obj.keyframe_insert("location", frame=frame)
    return obj


def paint(name):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    return material


# The floor carries baked light: both faces marked, and a layout from 0 to 1 over its 40 metres.
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
floor = bpy.context.object
triangles = floor.modifiers.new("t", "TRIANGULATE")       # as a map comes
bpy.ops.object.modifier_apply(modifier=triangles.name)
floor.data.uv_layers[0].name = maps.UV_LAYER
mask = floor.data.attributes.new(maps.FACE_MASK, "FLOAT", "FACE")
for face in mask.data:
    face.value = 1.0

inside, outside, both, never = (made("inside", (2, 0, 1), paint("a"), 6), made("outside", (-6, 0, 1), paint("b"), -2),
                                made("both", (-1, 5, 1), paint("c"), 3), made("never", (-8, 0, 1), paint("d"), hidden=True))
models = [inside, outside, both, never]
image = bpy.data.images.new("baked", 8, 8, float_buffer=True)


class Sampler:    # one volume: everything right of the middle
    def cube(self, point):
        return np.full((6, 3), 0.5) if point[0] > 0 else None


looked = []
real = maps.NearRays
maps.NearRays = lambda depsgraph: looked.append(1) or real(depsgraph)
groups = lambda obj: [n.node_tree.name for n in obj.material_slots[0].material.node_tree.nodes if n.type == "GROUP"]
keyed = lambda obj, name: [c for layer in obj.animation_data.action.layers for strip in layer.strips for bag in strip.channelbags
                           for c in bag.fcurves if name in c.data_path]

waiting = maps.ready_models_for_light(models, image)
assert not looked and all(groups(obj) == [waiting.name] for obj in models)
missed = set()
lit = probes.light_from_probes(scene, Sampler(), [], models, range(1, 5), (), lambda place: tuple(place), missed)
assert lit == 2 and missed == {outside}, (lit, missed)
assert maps.light_models_from_ground(scene, models, image, range(1, 5), (), missed, waiting) == 1 and looked
assert groups(inside) == groups(both) == [probes.PROBE_GROUP] and groups(outside) == groups(never) == [waiting.name]
assert all(maps.GROUND_LIGHT not in obj for obj in (inside, both, never)) and keyed(inside, probes.PROBE_FACES[0])

# What the postponed look at the ground finds is what looking right away finds.
found = [[(k.co.x, k.co.y) for k in c.keyframe_points] for c in keyed(outside, maps.GROUND_LIGHT)]
for curve in keyed(outside, maps.GROUND_LIGHT):
    for layer in outside.animation_data.action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                if curve in list(bag.fcurves):
                    bag.fcurves.remove(curve)
                    break
del outside[maps.GROUND_LIGHT]
assert maps.light_models_from_ground(scene, [outside], image, range(1, 5)) == 1
again = [[(k.co.x, k.co.y) for k in c.keyframe_points] for c in keyed(outside, maps.GROUND_LIGHT)]
assert found == again and len(found) == 3 and len(found[0]) > 1, (found, again)
print("PASSED")
