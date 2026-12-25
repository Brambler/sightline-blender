"""Opens the exposure indoors, as an eye or a phone does. A mood's exposure is set for its sky; a room it lights through a few windows gets
a tenth of that and comes out black."""

import math

import bpy
import numpy as np
from mathutils import Vector

from . import snow
from .sun import hit, only_the_map

ACROSS, DOWN = 16, 9
EVERY, MOST = 0.5, 60       # seconds between looks, and how many looks at most
EASE = 0.5                  # seconds the change takes either way
OPEN, SHUT = 0.5, 0.8       # share of the picture that is indoors: nothing is done up to the first, all of it from the second
SUNNY = 0.13                # this much of the picture in the sun needs no opening up, and half of it half


def sunlight(scene):
    """Which way the sun stands, if one shines."""
    bpy.context.view_layer.update()     # look.light has only just made it
    for o in scene.objects:
        if o.type == "LIGHT" and o.data.type == "SUN" and not o.hide_render and o.name == "Sun" and o.data.energy > 0.2:
            return (o.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
    return None


def under_roof(scene, low, middle, reach, sun=None):
    """The shares of the picture that show something under a roof, and something in the sun. The sky counts as outside."""
    graph = bpy.context.evaluated_depsgraph_get()
    place, n, inside, lit = scene.camera.matrix_world.copy(), len(low), 0, 0
    turn, corners = place.to_3x3(), scene.camera.data.view_frame(scene=scene)
    left, right = min(c.x for c in corners), max(c.x for c in corners)
    bottom, top = min(c.y for c in corners), max(c.y for c in corners)
    for x in range(ACROSS):
        for y in range(DOWN):
            way = turn @ Vector((left + (right - left) * (x + 0.5) / ACROSS, bottom + (top - bottom) * (y + 0.5) / DOWN, corners[0].z))
            way /= abs(corners[0].z)
            # What is closer than the lens draws isn't in the picture: a camera may brush through a wall.
            start = place.translation + way * max(scene.camera.data.clip_start, 0.05)
            way.normalize()
            found = hit(scene, graph, start, way)
            if not found:
                continue
            at, normal = found
            normal = normal if normal.dot(way) < 0 else -normal
            lit += bool(sun and normal.dot(sun) > 0.05 and not hit(scene, graph, at + normal * 0.02, sun))
            at = at + normal * 0.4        # a wall's own top is no roof
            i, j = (math.floor((at[k] - middle[k] + reach) / (2 * reach) * n) for k in (0, 1))
            inside += 0 <= i < n and 0 <= j < n and low[j, i] - at.z > 1.0
    return inside / (ACROSS * DOWN), lit / (ACROSS * DOWN)


def stops(looks, step, most):
    """How far to open up at each look, from the shares of the picture that are indoors and in the sun then."""
    inside, lit = np.array(looks, float).T
    x = np.clip((inside - OPEN) / (SHUT - OPEN), 0, 1)
    x = x * x * (3 - 2 * x) * np.clip(1 - lit / SUNNY, 0, 1)
    near = np.exp(-((np.arange(len(x))[:, None] - np.arange(len(x))[None]) * step / EASE) ** 2)
    return (near @ x / near.sum(1) * most).tolist()


def open_up(scene, shot, most):
    """[(frame, stops)] over the shot."""
    count = min(MOST, max(2, math.ceil(shot.frames / shot.fps / EVERY) + 1))
    frames = sorted({round(1 + (shot.frames - 1) * i / (count - 1)) for i in range(count)})
    now = scene.frame_current
    _, middle, reach = snow.area(shot)
    low, looks, sun = snow.roofs(middle, reach, True), [], sunlight(scene)
    with only_the_map():
        for f in frames:
            scene.frame_set(f)
            looks.append(under_roof(scene, low, middle, reach, sun))
    scene.frame_set(now)
    step = (frames[-1] - frames[0]) / max(1, len(frames) - 1) / shot.fps
    out = list(zip(frames, stops(looks, step, most)))
    inside, lit = zip(*looks)
    print(f"Indoors: {100 * min(inside):.0f} to {100 * max(inside):.0f}% of the picture, in the sun up to {100 * max(lit):.0f}%; opened up by "
          f"{min(s for _, s in out):.1f} to {max(s for _, s in out):.1f} stops")
    return out


def dim_haze(opened):
    """The map's distance haze shines by itself, as bright as its sky. Opened up with the room it would paint the far wall blue."""
    from .look import Nodes, steady
    for g in bpy.data.node_groups:
        shining = [e for e in g.nodes if e.type == "EMISSION"] if g.name.startswith("Source map fog") else []
        if shining:
            share = g.nodes.new("ShaderNodeValue")
            for frame, stops in opened:
                share.outputs[0].default_value = 2.0 ** -stops
                share.outputs[0].keyframe_insert("default_value", frame=frame)
            steady(g)
            for e in shining:
                n = Nodes(g)
                n.put(e.inputs["Strength"], n.math("MULTIPLY", n.current(e.inputs["Strength"]), share.outputs[0]))
