"""Run in Blender: lamps the map paints into its reflections become rectangles only reflections see, and metal given as a number arrives."""
import json, math, os, sys
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "addon")
sys.path[:0] = [os.path.join(A, "worker"), os.path.join(A, "pov"), os.path.join(A, "sourcemvm", "Python", "blender")]
import bpy
import lamp_shine, map_fixes
from mathutils import Vector
from blender_take_stationary import basis, temperature_srgb

LAMP = '''====1====
classname                      "light_barn"
directlight                    "1"
enabled                        true
bakespeculartocubemaps         true
bakespeculartocubemaps_size    [ 40.0, 10.0 ]
size_params                    [ 40.0, 10.0, 0.05 ]
brightness                     1.0
colormode                      "1"
colortemperature               4000
origin                         [ 100.0, 0.0, 50.0 ]
angles                         [ 90.0, 0.0, 0.0 ]

'''
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
off = LAMP.replace("====1====", "====2====").replace("enabled                        true", "enabled                        false")
assert len(lamp_shine.lamps(LAMP + off)) == 1
place = lambda p: Vector((p[1], -p[0], p[2])) * 0.0254
bpy.ops.mesh.primitive_cube_add(size=0.5, location=place((100, 0, 50)))
housing = bpy.context.object
assert lamp_shine.add(scene, LAMP, place, basis, temperature_srgb, 0.4) == (1, 1)
o = next(iter(bpy.data.collections["Lamp shine"].objects))
assert not (o.visible_camera or o.visible_diffuse or o.visible_shadow) and o.visible_glossy and not housing.visible_glossy
area = o.data.polygons[0].area / 0.0254 ** 2
assert abs(area - 4 * 40 * 10) < 1, area
assert lamp_shine.add(scene, LAMP, place, basis, temperature_srgb, 0.4) == (0, 0)      # never twice


def made(name, shader, floats, ints):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m["vmat"] = {"ShaderName": shader, "FloatParams": floats, "IntParams": ints}
    return m


steel = made("steel", "csgo_complex.vfx", {"g_flMetalness": 0.8}, {})
pictured = made("pictured", "csgo_complex.vfx", {"g_flMetalness": 0.8}, {"F_METALNESS_TEXTURE": 1})
paint = made("paint", "csgo_complex.vfx", {"g_flMetalness": 0.0}, {})
assert map_fixes.metal() == ["steel"]
shows = lambda m: next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Metallic"].default_value
assert abs(shows(steel) - 0.8) < 1e-6 and shows(pictured) == shows(paint) == 0
print("PASSED")
