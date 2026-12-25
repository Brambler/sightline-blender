"""A thunderstorm: rain, splashes, lightning, and the gun's flash on the walls around it.

The timing of the lightning, the forks of the bolt and how hard it rains follow the lifelike look made for POV clips, which draws them over the
finished picture. Here they are in the scene: rain is lit by what is around it, and no frame needs another program.

Two limits keep a clip from strobing, and must stay: strikes are at least 1.4 s apart, and the muzzle flash never lights the surroundings with
more than its own strength.
"""

import math

import bpy
import numpy as np
from mathutils import Vector

from . import snow
from .coords import to_blender
from .look import Nodes, collection, curves

GAP = 1.4                       # seconds between strikes, at least
FAR = 900.0                     # metres to the bolt
DROPS = 45000                   # in one layer
SPLASHES = 3000                 # in one frame
SEED = 5
MUZZLE = 110.0                  # watts of the first frame of a shot, on the walls


def apply(shot, s, blur, glass=False):
    scene = bpy.context.scene
    if s["rain"] > 0:
        path, middle, reach = snow.area(shot)
        low = snow.roofs(middle, reach, glass)
        sky = snow.open_sky(low, middle, reach)
        rain(shot, path, sky, s["rain"], blur)
        splashes(shot, path, low, middle, reach, s["rain"])
    if s["lightning"] > 0:
        lightning(scene, shot, s["lightning"], strikes(shot, s["lightning_every"]))
    if s["muzzle_light"] > 0:
        surroundings(min(1.0, s["muzzle_light"]))


# Rain

def drop(sky, name, glow, solid, far):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    k = Nodes(m.node_tree)
    soft, through, light = (k.new(f"ShaderNode{t}") for t in ("BsdfDiffuse", "BsdfTranslucent", "Emission"))
    for n in (soft, through):
        n.inputs[0].default_value = (0.8, 0.87, 0.95, 1.0)
    light.inputs[0].default_value, light.inputs[1].default_value = (0.75, 0.86, 1.0, 1.0), glow
    lit, both = k.new("ShaderNodeAddShader"), k.new("ShaderNodeAddShader")
    for n, a, b in ((lit, soft, through), (both, lit, light)):
        k.put(n.inputs[0], a.outputs[0])
        k.put(n.inputs[1], b.outputs[0])
    away = k.new("ShaderNodeCameraData").outputs["View Distance"]
    seen = k.math("MULTIPLY", snow.ramp(k, away, 0.5, 1.2), snow.ramp(k, away, far * 0.5, far, solid, 0.0))
    if sky:
        seen = k.math("MULTIPLY", snow.use(k, sky).outputs[0], seen)
    pick, clear = k.new("ShaderNodeMixShader"), k.new("ShaderNodeBsdfTransparent")
    for socket, v in ((pick.inputs[0], seen), (pick.inputs[1], clear.outputs[0]), (pick.inputs[2], both.outputs[0]),
                      (k.new("ShaderNodeOutputMaterial").inputs[0], pick.outputs[0])):
        k.put(socket, v)
    m.cycles.emission_sampling = "NONE"
    return m


def unseen(o):
    """For the camera only: rain in every puddle's reflection costs time and can't be told apart there."""
    o.visible_shadow = o.visible_diffuse = o.visible_glossy = o.visible_transmission = o.visible_volume_scatter = False


def rain(shot, path, sky, amount, blur):
    """Streaks as long as a drop falls while the shutter is open. Each layer is one block of rain, twice, one above the other along the
    fall, and moves by at most one block before it starts again, so a long shot needs no more drops than a short one."""
    rng = np.random.default_rng(SEED)
    # reach round the camera, height above it, drops per cubic metre, width in metres, how solid
    for layer, (reach, above, density, width, solid) in enumerate(
            ((5.0, 5.0, 5.0, 0.0011, 0.30), (11.0, 9.0, 3.2, 0.002, 0.24), (11.0, 9.0, 3.2, 0.002, 0.24),
             (32.0, 18.0, 0.3, 0.007, 0.16), (32.0, 18.0, 0.3, 0.007, 0.16))):
        fall = np.array((rng.uniform(0.5, 1.1), rng.uniform(-0.5, 0.2), -rng.uniform(7.4, 9.2)))
        low, high = path.min(0) - (reach, reach, min(reach, 7.0)), path.max(0) + (reach, reach, above)
        block = float(high[2] - low[2])
        time = block / -fall[2]
        count = max(1, min(DROPS, int(np.prod(high - low) * density * amount)))
        at = rng.uniform(low, high, (count, 3))
        at = np.concatenate((at, at - fall * time))             # the second block follows the first
        streak = fall * max(0.10 / 8, blur / shot.fps) * rng.uniform(0.7, 1.3, (len(at), 1))
        side = rng.normal(size=(len(at), 3)) * (1, 1, 0)
        side *= width / 2 / np.maximum(np.linalg.norm(side, axis=1), 1e-6)[:, None]
        turn = np.cross(side, fall / np.linalg.norm(fall))
        ring = [side, -side / 2 + turn * 0.87, -side / 2 - turn * 0.87]
        points = np.stack([at + streak * e + r * (1.0 if e else 0.4) for e in (0, 1) for r in ring], 1)
        sides = np.array([(0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)])
        faces = (sides[None] + 6 * np.arange(len(at))[:, None, None]).reshape(-1, 4)
        o = put(f"Rain {layer + 1}", points, faces, drop(sky, f"Rain {layer + 1}", 0.02, solid, reach))
        o.cycles.use_motion_blur = False                        # the streak is the blur
        begin = rng.uniform(0, time)
        for f in range(0, shot.frames + 2):
            o.location = fall * ((begin + (f - 1) / shot.fps) % time)
            o.keyframe_insert("location", frame=f)
        steps(o, "location")


def splashes(shot, path, low, middle, reach, amount):
    """Small crowns where drops hit what lies open to the sky. They repeat after a second or so, each time at other places than the frame before."""
    rng = np.random.default_rng(SEED + 1)
    lasts = max(2, round(0.11 * shot.fps))
    loop, n = max(24, shot.fps), low.shape[0]
    around = 12.0
    a, b = path.min(0)[:2] - around, path.max(0)[:2] + around
    alive = min(SPLASHES, int(np.prod(b - a) * 3.0 * amount))
    count = max(1, alive * loop // lasts)
    at = rng.uniform(a, b, (count, 2))
    cell = np.clip(((at - (middle[:2] - reach)) / (2 * reach) * n).astype(int), 1, n - 2)
    z = low[cell[:, 1], cell[:, 0]]
    steep = np.max([np.abs(low[cell[:, 1] + j, cell[:, 0] + i] - z) for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))], 0)
    good = (z > -900) & (steep < 0.12)
    at, born = np.column_stack((at, z))[good], rng.integers(0, loop, count)[good]
    if not len(at):
        return
    material = drop(None, "Rain splash", 0.03, 0.55, around * 1.6)
    five = np.arange(5) * 2 * math.pi / 5
    corners = np.array([(1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)]) * 0.6
    sides = np.array([(0, 1, 2), (0, 3, 1), (0, 2, 3), (1, 3, 2)])
    for step in range(loop):
        age = (step - born) % loop
        now = age < lasts
        p, u = at[now], ((age[now] + 0.5) / lasts)[:, None]
        spin = five[None] + rng.uniform(0, 6.28, (len(p), 1))
        out, up = 0.022 * (0.4 + u), 0.05 * 4 * u * (1 - u)
        crown = np.stack([p[:, :1] + out * np.cos(spin), p[:, 1:2] + out * np.sin(spin), p[:, 2:] + np.broadcast_to(up, spin.shape)], -1)
        points = (crown[:, :, None] + corners * (0.004 * (1.1 - u))[:, :, None, None]).reshape(-1, 4, 3)
        faces = (sides[None] + 4 * np.arange(len(points))[:, None, None]).reshape(-1, 3)
        o = put(f"Rain splashes {step + 1}", points, faces, material)
        o.hide_render = o.hide_viewport = True
        for f in range(step + 1, shot.frames + 1, loop):
            for frame, hidden in ((f - 1, True), (f, False), (f + 1, True)):
                o.hide_render = o.hide_viewport = hidden
                for way in ("hide_render", "hide_viewport"):
                    o.keyframe_insert(way, frame=frame)
        steps(o, "hide")


def put(name, points, faces, material):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points.reshape(-1, 3), [], faces)
    mesh.materials.append(material)
    o = bpy.data.objects.new(name, mesh)
    collection("Look").objects.link(o)
    unseen(o)
    return o


def steps(item, *paths):
    for curve in curves(item):
        if curve.data_path.startswith(paths):
            for key in curve.keyframe_points:
                key.interpolation = "CONSTANT"


# Lightning

def strikes(shot, every):
    """Seconds at which lightning starts."""
    end = shot.frames / shot.fps
    rng, t, found = np.random.default_rng(SEED + 101), 0.3 * every, []
    while t < end:
        found.append(t)
        t += max(GAP, every * rng.uniform(0.75, 1.5))
    return found


def brightness(t, hits):
    """0 to 1.25: a hard first stroke, a weaker one along the same path, and a glow that fades over a third of a second."""
    v = 0.0
    for i, hit in enumerate(hits):
        d, second = t - hit, np.random.default_rng(SEED + i).uniform(0.078, 0.11)
        if 0 <= d < 1.2:
            v += 0.92 * math.exp(-d / 0.032) + 0.26 * math.exp(-d / 0.15)
        if 0 <= d - second < 1.2:
            v += 0.45 * math.exp(-(d - second) / 0.04)
    return min(v, 1.25)


def heading(shot, t, rng):
    """Where the bolt is, as a compass angle: in the picture, off its middle."""
    f = min(shot.frames - 1, max(0, round(t * shot.fps)))
    ahead = to_blender(np.array([(0.0, 0.0, 0.0), direction(shot.camera_angles[f])]))
    ahead = ahead[1] - ahead[0]
    half = math.radians(float(shot.fov[f])) / 2
    return math.atan2(ahead[1], ahead[0]) + rng.choice((-1, 1)) * rng.uniform(0.15, 0.6) * half


def direction(angles):
    pitch, yaw = math.radians(angles[0]), math.radians(angles[1])
    return math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), -math.sin(pitch)


def lightning(scene, shot, strength, hits):
    if not hits:
        return
    end = shot.frames
    glow = [brightness((f - 1) / shot.fps, hits) for f in range(1, end + 1)]
    path = to_blender(shot.camera)
    scene.camera.data.clip_end = max(scene.camera.data.clip_end, 3 * FAR)
    for i, hit in enumerate(hits):
        rng = np.random.default_rng(SEED + 7 + 31 * i)
        first = max(1, math.floor(hit * shot.fps) + 1)
        last = min(end, math.floor(hits[i + 1] * shot.fps)) if i + 1 < len(hits) else end
        az = heading(shot, hit, rng)
        data = bpy.data.lights.new(f"Lightning {i + 1}", "SUN")
        data.color, data.angle = (0.80, 0.87, 1.0), math.radians(3)
        lamp = bpy.data.objects.new(data.name, data)
        lamp.rotation_euler = Vector((math.cos(az), math.sin(az), 0.75)).to_track_quat("Z", "Y").to_euler()
        collection("Look").objects.link(lamp)
        key(data, "energy", [(first - 1, 0.0), *((f, 3.0 * strength * glow[f - 1]) for f in range(first, last + 1)), (last + 1, 0.0)])
        at = path[min(end, first) - 1]
        bolt(f"Lightning bolt {i + 1}", (at[0], at[1], at[2]), az, rng, strength,
             [(first - 1, 0.0), *((f, glow[f - 1] ** 1.7) for f in range(first, last + 1)), (last + 1, 0.0)])
    world = scene.world
    if world and world.node_tree:       # the clouds light up as a whole
        k = Nodes(world.node_tree)
        flash = k.new("ShaderNodeValue")
        flash.label = "Lightning in the clouds"
        key(flash.outputs[0], "default_value", [(f, 1 + 3.0 * strength * v) for f, v in enumerate(glow, 1)])
        for n in [n for n in world.node_tree.nodes if n.type == "BACKGROUND"]:
            k.put(n.inputs["Strength"], k.math("MULTIPLY", k.current(n.inputs["Strength"]), flash.outputs[0]))


def key(item, path, values):
    for f, v in values:
        setattr(item, path, v)
        item.keyframe_insert(path, frame=f)
    for curve in curves(item.id_data):
        for point in curve.keyframe_points:
            point.interpolation = "CONSTANT"


def bolt(name, at, az, rng, strength, glow):
    """A forked bolt far behind the map: what stands in front hides it."""
    def path(a, b, rough):
        line = [np.array(a, float), np.array(b, float)]
        for level in range(6):
            more = [line[0]]
            for p, q in zip(line, line[1:]):
                off = rng.normal(0, rough * np.linalg.norm(q - p) * (1.0 if level < 4 else 0.45), 2)
                more += [(p + q) / 2 + off * (1.0, 0.25), q]
            line = more
        return np.array(line)

    main = path((0, 900), (rng.uniform(-70, 70), -30), 0.13)
    lines = [(main, 1.0)]
    for _ in range(6):
        p = main[int(rng.uniform(0.12, 0.75) * len(main))]
        lines.append((path(p, p + (rng.choice((-1, 1)) * rng.uniform(35, 125), -rng.uniform(55, 155)), 0.15), rng.uniform(0.25, 0.5)))
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution = "3D", 0.9, 0
    ahead, across = np.array((math.cos(az), math.sin(az))), np.array((-math.sin(az), math.cos(az)))
    for line, thick in lines:
        spline = curve.splines.new("POLY")
        spline.points.add(len(line) - 1)
        ground = np.array(at[:2]) + ahead * FAR + line[:, :1] * across
        spline.points.foreach_set("co", np.column_stack((ground, at[2] + line[:, 1], np.ones(len(line)))).ravel())
        spline.points.foreach_set("radius", np.full(len(line), thick))
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    k = Nodes(m.node_tree)
    light = k.new("ShaderNodeEmission")
    light.inputs[0].default_value = (0.76, 0.84, 1.0, 1.0)
    key(light.inputs[1], "default_value", [(f, 30.0 * strength * v) for f, v in glow])
    k.put(k.new("ShaderNodeOutputMaterial").inputs[0], light.outputs[0])
    m.cycles.emission_sampling = "NONE"
    curve.materials.append(m)
    o = bpy.data.objects.new(name, curve)
    collection("Look").objects.link(o)
    o.visible_shadow = o.visible_diffuse = o.visible_volume_scatter = False
    for f, v in glow:
        o.hide_render = o.hide_viewport = v < 0.03
        for way in ("hide_render", "hide_viewport"):
            o.keyframe_insert(way, frame=f)
    steps(o, "hide")


# The gun

def surroundings(share):
    """A recorded shot's lamp lights only the gun and hands, as in CS2. A second one at the same place and moments lights everything else."""
    gun = bpy.data.collections.get("Gun")
    if not gun:
        return
    rest = bpy.data.collections.new("All but the gun")
    rest.children.link(gun)
    rest.collection_children[0].light_linking.link_state = "EXCLUDE"
    for o in [o for o in bpy.context.scene.objects if o.type == "LIGHT" and o.name.startswith("Flash light")]:
        if not o.light_linking.receiver_collection:
            continue
        # The gun's lamp fades in its own way and has the watts that suit a gun half a metre off. This one is an ordinary lamp.
        keys = [tuple(k.co) for c in curves(o.data) if c.data_path == "energy" for k in c.keyframe_points]
        peak = max((v for _, v in keys), default=0.0)
        if peak <= 0:
            continue
        twin = o.copy()
        twin.name = o.name.replace("Flash light", "Flash light on the walls")
        twin.data = bpy.data.lights.new(twin.name, "POINT")
        twin.data.color, twin.data.shadow_soft_size = o.data.color, 0.05
        key(twin.data, "energy", [(f, MUZZLE * share * v / peak) for f, v in keys])
        twin.light_linking.receiver_collection = rest
        for c in o.users_collection:
            c.objects.link(twin)
