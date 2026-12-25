"""Snow: lying on what is open to the sky, and falling. From a version an assistant made with its own change.py.

1. A picture of the map seen from straight above says what is under a roof: no snow lies or falls there.
2. Every map material turns white where it faces up and is open to the sky.
3. Flakes are plain meshes moved by keyframes, so any frame can be drawn on its own, on any computer.
"""

import math
import re
from contextlib import contextmanager

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .coords import to_blender
from .look import BACKDROP, Nodes, collection, curves, materials_of, objects_in, part_of_map, surfaces

WHITE = (0.70, 0.82, 0.97)
NEAR, FAR = 1.0, 0.018              # flakes per cubic metre, close to the camera and far off
MOST = 60000                        # flakes in one layer: a long shot gets fewer per metre, not a scene that won't open
CELL, MARGIN, CELLS = 0.25, 50.0, 640
AHEAD = 25.0                        # most of what is seen lies in front of the camera
LOW, SPAN = 40.0, 120.0             # heights the picture can hold: this far below the camera, and how much in all

THROUGH = re.compile("glass|foliage|leaf|leaves|branch|grass|tree|decal|overlay|wire|cable|card|light_ray|sky")
NO_ROOF = re.compile(THROUGH.pattern.replace("glass|", ""))
NEVER = re.compile("glass|water|window|light|lamp|bulb|sky|cloud|smoke")
PLANT = re.compile("foliage|leaf|leaves|branch|grass|tree|bush|ivy|weed")


def apply(shot, s, exposure, glass=False):
    """`glass`: a glass roof keeps the weather out too."""
    if s["ground"] <= 0 and s["falling"] <= 0:
        return
    path, middle, reach = area(shot)
    sky = open_sky(roofs(middle, reach, glass), middle, reach)
    if s["ground"] > 0:
        lie(sky, s["ground"])
    if s["falling"] > 0:
        # The flakes' own light keeps them even with few samples. It is meant for the finished picture, whatever its exposure.
        fall(shot, path, sky, s["falling"], min(0.8, 0.55 * 2.0 ** -exposure))


def area(shot):
    """The camera's path in metres, and the middle and half the width of the ground its weather covers."""
    path = to_blender(shot.camera)
    ahead = bpy.context.scene.camera.matrix_world.to_3x3() @ Vector((0, 0, -1))
    middle = (path.min(0) + path.max(0)) / 2 + np.array((ahead.x, ahead.y, 0.0)) * AHEAD
    return path, middle, float((path.max(0) - path.min(0))[:2].max()) / 2 + MARGIN


KEPT = None     # the roofs worked out so far, while one look is put on: it takes seconds, and the map stays as it is


@contextmanager
def once():
    global KEPT
    KEPT = {}
    try:
        yield
    finally:
        KEPT = None


def roofs(middle, reach, glass=False):
    """`seen_from_above`, worked out once per look."""
    key = (*(round(float(v), 3) for v in middle), round(float(reach), 3), glass)
    if KEPT is None:
        return seen_from_above(middle, reach, glass)
    if key not in KEPT:
        KEPT[key] = seen_from_above(middle, reach, glass)
    return KEPT[key]


def seen_from_above(middle, reach, glass=False):
    """The height of the highest solid thing over each cell, in metres. Leaves and wires don't count, and glass only when asked for."""
    through = NO_ROOF if glass else THROUGH
    backdrop = part_of_map(BACKDROP)
    far = {o.name for o in backdrop.all_objects} if backdrop else set()
    low, high = middle[:2] - reach, middle[:2] + reach
    points, count = [], 0
    for o in objects_in("Map"):
        if o.type != "MESH" or o.name in far or o.hide_render or not len(o.data.polygons):
            continue
        box = np.array([o.matrix_world @ Vector(c) for c in o.bound_box])
        if (box.max(0)[:2] < low).any() or (box.min(0)[:2] > high).any():
            continue
        mesh = o.data
        mesh.calc_loop_triangles()
        co = np.empty(len(mesh.vertices) * 3, np.float32)
        mesh.vertices.foreach_get("co", co)
        tri = np.empty(len(mesh.loop_triangles) * 3, np.int32)
        mesh.loop_triangles.foreach_get("vertices", tri)
        slot = np.empty(len(mesh.loop_triangles), np.int32)
        mesh.loop_triangles.foreach_get("material_index", slot)
        solid = np.array([not (m.material and through.search(m.material.name.lower())) for m in o.material_slots] or [True])
        tri = tri.reshape(-1, 3)[solid[np.clip(slot, 0, len(solid) - 1)]]
        w = np.array(o.matrix_world)
        p = (co.reshape(-1, 3) @ w[:3, :3].T + w[:3, 3])[tri]
        near = (p[..., :2].max(1) > low).all(1) & (p[..., :2].min(1) < high).all(1)
        e, f = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
        flat = np.abs(e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]) > 1e-6    # a wall covers nothing from above
        p = p[near & flat]
        points.append(p.reshape(-1, 3))
        count += len(p)
    n = min(CELLS, math.ceil(2 * reach / CELL))
    z = np.full((n, n), -1000.0, np.float32)
    if count:
        # One tree over the triangles nearby: Blender's own ray test tries every object for every ray.
        tree = BVHTree.FromPolygons(np.concatenate(points).tolist(), np.arange(count * 3).reshape(-1, 3).tolist(),
                                    all_triangles=True)
        top, down, cell = float(middle[2]) + SPAN - LOW, Vector((0, 0, -1)), 2 * reach / n
        for j in range(n):
            for i in range(n):
                at = tree.ray_cast(Vector((low[0] + (i + .5) * cell, low[1] + (j + .5) * cell, top)), down, SPAN)[0]
                if at:
                    z[j, i] = at.z
    # The lowest of the neighbours: poles and rails keep no snow off, and it blows a little way in under a roof.
    pad = np.pad(z, 1, mode="edge")
    return np.min([pad[1 + b:n + 1 + b, 1 + a:n + 1 + a] for a in (-1, 0, 1) for b in (-1, 0, 1)], axis=0)


def group(name, inputs, outputs):
    g = bpy.data.node_groups.new(name, "ShaderNodeTree")
    for way, sockets in (("INPUT", inputs), ("OUTPUT", outputs)):
        for label, kind in sockets:
            g.interface.new_socket(name=label, in_out=way, socket_type=f"NodeSocket{kind}")
    return g, Nodes(g)


def use(n, tree):
    node = n.new("ShaderNodeGroup")
    node.node_tree = tree
    return node


def ramp(n, value, low, high, start=0.0, end=1.0):
    r = n.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    for socket, v in zip(r.inputs, (value, low, high, start, end)):
        n.put(socket, v)
    return r.outputs[0]


def noise(n, at, scale, detail=3.0):
    t = n.new("ShaderNodeTexNoise")
    n.put(t.inputs["Vector"], at)
    t.inputs["Scale"].default_value, t.inputs["Detail"].default_value = scale, detail
    return next(o for o in t.outputs if o.type == "VALUE")


def open_sky(low, middle, reach):
    """A node group: 1 where a place is open to the sky, 0 under a roof."""
    n, base = low.shape[0], float(middle[2]) - LOW
    image = bpy.data.images.new("Snow shelter", n, n, alpha=False, float_buffer=True, is_data=True)
    pixels = np.ones((n, n, 4), np.float32)
    pixels[..., :3] = np.clip((low - base) / SPAN, 0, 1)[..., None]
    image.pixels.foreach_set(pixels.ravel())
    image.pack()
    g, k = group("Snow open sky", (), (("Open", "Float"),))
    at = k.new("ShaderNodeNewGeometry").outputs["Position"]
    x, y, z = k.split(at)
    ragged = k.math("MULTIPLY", k.math("SUBTRACT", noise(k, at, 1.7), 0.5), 0.9)
    uv = k.new("ShaderNodeCombineXYZ")
    for socket, v, start in ((uv.inputs[0], x, middle[0] - reach), (uv.inputs[1], y, middle[1] - reach)):
        k.put(socket, k.math("DIVIDE", k.math("ADD", k.math("SUBTRACT", v, float(start)), ragged), 2 * reach))
    picture = k.new("ShaderNodeTexImage", image=image, interpolation="Linear", extension="CLIP")
    k.put(picture.inputs[0], uv.outputs[0])
    roof = k.math("ADD", k.math("MULTIPLY", k.split(picture.outputs[0])[0], SPAN), base)
    k.put(k.new("NodeGroupOutput").inputs[0], ramp(k, k.math("SUBTRACT", roof, z), 0.3, 1.0, 1.0, 0.0))
    return g


def cover_group(sky, amount):
    """How white a place is, and the snow's own soft bumps. Less snow leaves patches bare; it doesn't turn grey."""
    g, k = group("Snow cover", (("Plant", "Float"), ("Normal", "Vector")),
                 (("Cover", "Float"), ("Colour", "Color"), ("Normal", "Vector")))
    given, out, geo = k.new("NodeGroupInput"), k.new("NodeGroupOutput"), k.new("ShaderNodeNewGeometry")
    at = geo.outputs["Position"]
    big, mid, fine = noise(k, at, 0.33, 4.0), noise(k, at, 2.4, 5.0), noise(k, at, 22.0, 3.0)
    ragged = k.math("ADD", k.math("MULTIPLY", k.math("SUBTRACT", mid, 0.5), 0.5),
                    k.math("MULTIPLY", k.math("SUBTRACT", fine, 0.5), 0.25))
    up = ramp(k, k.math("ADD", k.split(geo.outputs["True Normal"])[2], ragged), 0.45, 0.72)
    level = k.math("ADD", k.math("MULTIPLY", big, 0.6),
                   k.math("ADD", k.math("MULTIPLY", mid, 0.3), k.math("MULTIPLY", fine, 0.1)))
    bare = 0.30 * (1.0 - amount)
    lying = k.math("MULTIPLY", up, ramp(k, level, 0.34 + bare, 0.46 + bare, 0.45 * amount, 1.0))
    # Wet snow sticks to walls here and there; leaves and grass catch a dusting whichever way they face.
    stuck = k.math("MULTIPLY", ramp(k, k.math("ADD", k.math("MULTIPLY", mid, 0.6), k.math("MULTIPLY", fine, 0.4)),
                                    0.56, 0.68), 0.30 * amount)
    dust = k.math("MULTIPLY", given.outputs[0], ramp(k, fine, 0.40, 0.60, 0.15 * amount, 0.75 * amount))
    lying = k.math("MAXIMUM", lying, k.math("MAXIMUM", stuck, dust))
    cover = k.math("MULTIPLY", lying, use(k, sky).outputs[0], clamp=True)
    k.put(out.inputs["Cover"], cover)
    k.put(out.inputs["Colour"], k.mix(tuple(0.86 * c for c in WHITE), WHITE, k.smooth(mid, 0.3, 0.7)))
    bump = k.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.6, 0.06
    k.put(bump.inputs["Height"], k.math("ADD", mid, k.math("MULTIPLY", fine, 0.12)))
    k.put(bump.inputs["Normal"], geo.outputs["Normal"])
    pick = k.new("ShaderNodeMix", data_type="VECTOR")
    for i, v in ((0, cover), (4, given.outputs[1]), (5, bump.outputs[0])):
        k.put(pick.inputs[i], v)
    k.put(out.inputs["Normal"], pick.outputs[1])
    return g


def lie(sky, amount):
    cover = cover_group(sky, amount)
    backdrop = part_of_map(BACKDROP)
    far = {o.name for o in backdrop.all_objects} if backdrop else set()
    for m in materials_of([o for o in objects_in("Map") if o.name not in far]):
        name = m.name.lower()
        if NEVER.search(name):
            continue
        for b in surfaces(m):
            k = Nodes(m.node_tree)
            s = use(k, cover)
            s.inputs["Plant"].default_value = 1.0 if PLANT.search(name) else 0.0
            normal = b.inputs["Normal"]
            k.put(s.inputs["Normal"], normal.links[0].from_socket if normal.is_linked
                  else k.new("ShaderNodeNewGeometry").outputs["Normal"])
            k.put(normal, s.outputs["Normal"])
            colour = b.inputs["Base Color"]
            k.put(colour, k.mix(k.current(colour), s.outputs["Colour"], s.outputs["Cover"]))
            for key, to in (("Roughness", 0.65), ("Metallic", 0.0)):
                f = k.new("ShaderNodeMix", data_type="FLOAT")
                for i, v in ((0, s.outputs["Cover"]), (2, k.current(b.inputs[key])), (3, to)):
                    k.put(f.inputs[i], v)
                k.put(b.inputs[key], f.outputs[0])


def flake(sky, glow):
    m = bpy.data.materials.new("Snowflake")
    m.use_nodes = True
    m.node_tree.nodes.clear()
    k = Nodes(m.node_tree)
    soft, light, both = k.new("ShaderNodeBsdfDiffuse"), k.new("ShaderNodeEmission"), k.new("ShaderNodeAddShader")
    soft.inputs[0].default_value = (0.75, 0.8, 0.88, 1.0)
    light.inputs[0].default_value, light.inputs[1].default_value = (0.62, 0.80, 1.0, 1.0), glow
    k.put(both.inputs[0], soft.outputs[0])
    k.put(both.inputs[1], light.outputs[0])
    # Not under a roof, not right against the lens, and far ones melt into the air.
    away = k.new("ShaderNodeCameraData").outputs["View Distance"]
    seen = k.math("MULTIPLY", ramp(k, away, 1.0, 2.0), ramp(k, away, 8.0, 40.0, 1.0, 0.3))
    pick, clear = k.new("ShaderNodeMixShader"), k.new("ShaderNodeBsdfTransparent")
    k.put(pick.inputs[0], k.math("MULTIPLY", use(k, sky).outputs[0], seen))
    k.put(pick.inputs[1], clear.outputs[0])
    k.put(pick.inputs[2], both.outputs[0])
    k.put(k.new("ShaderNodeOutputMaterial").inputs[0], pick.outputs[0])
    m.cycles.emission_sampling = "NONE"
    return m


def fall(shot, path, sky, amount, glow):
    rng = np.random.default_rng(24)
    seconds, material = shot.frames / shot.fps, flake(sky, glow)
    corners = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float)
    sides = np.array([(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)])
    for layer in range(8):
        far = layer >= 5
        reach, above, density = (42.0, 20.0, FAR / 3) if far else (19.0, 11.0, NEAR / 5)
        speed = rng.uniform(1.0, 1.9)
        drift = np.array((rng.uniform(0.25, 0.7), rng.uniform(-0.5, -0.1)))
        moved = np.array((*(drift * seconds), -speed * seconds))
        low = path.min(0) - (reach, reach, 9.0) - (*np.maximum(moved[:2], 0), 0)
        high = path.max(0) + (reach, reach, above - moved[2]) - (*np.minimum(moved[:2], 0), 0)
        count = max(1, min(MOST, int(np.prod(high - low) * density * amount)))
        at = rng.uniform(low, high, (count, 3))
        # Far flakes are drawn as clumps, or they'd be thinner than a pixel and flicker.
        half = at + moved / 2
        away = np.linalg.norm(np.clip(half, path.min(0), path.max(0)) - half, axis=1)
        size = np.maximum(rng.uniform(0.010, 0.022, count), 0.0018 * away * rng.uniform(0.6, 1.4, count))
        turn = np.linalg.qr(rng.normal(size=(count, 3, 3)))[0]
        shape = corners * rng.uniform(0.6, 1.15, (count, 6, 1))
        points = np.einsum("nij,nkj->nki", turn, shape) * size[:, None, None] + at[:, None, :]
        faces = (sides[None] + 6 * np.arange(count)[:, None, None]).reshape(-1, 3)
        mesh = bpy.data.meshes.new(f"Snowfall {layer + 1}")
        mesh.from_pydata(points.reshape(-1, 3), [], faces)
        mesh.materials.append(material)
        o = bpy.data.objects.new(mesh.name, mesh)
        collection("Look").objects.link(o)
        o.visible_shadow = o.visible_diffuse = o.visible_glossy = False
        sway, pace, phase = rng.uniform(0.10, 0.28), rng.uniform(1.6, 2.6), rng.uniform(0, 2 * math.pi)
        for f in range(-4, shot.frames + 12, 6):
            t = (f - 1) / shot.fps
            swing = 2 * math.pi * t / pace + phase
            o.location = (drift[0] * t + sway * math.sin(swing), drift[1] * t + sway * math.cos(swing * 0.8),
                          -speed * t + 0.05 * math.sin(2 * swing))
            o.keyframe_insert("location", frame=f)
        for curve in curves(o):
            for key in curve.keyframe_points:
                key.interpolation = "BEZIER"
