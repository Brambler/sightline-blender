"""Finds where a sun of a given height suits the shot: on what the camera sees, from the side rather than from behind it.

A fixed direction that is lovely in one shot is behind a house in the next. Rays go from the camera into the scene at a few
moments of the shot, then from what they hit towards the sun in each direction.
"""

import math

import bpy
from mathutils import Vector

DIRECTIONS = 24
MOMENTS, ACROSS, DOWN = 6, 9, 6
SMALL = 2.0     # metres
SKY = ("blocker", "cloud", "sunglow", "sky_card", "skybox")


def hit(scene, graph, start, way):
    for _ in range(4):
        found, at, normal, _, thing, _ = scene.ray_cast(graph, start, way)
        if not found or not any(w in thing.name.lower() for w in SKY):
            return (at, normal) if found else None
        start = at + way * 0.01
    return None


def seen(scene):
    """Points the camera sees over the shot: (where, which way the surface faces, which way the camera looks)."""
    points, camera, now = [], scene.camera, scene.frame_current
    for i in range(MOMENTS):
        scene.frame_set(round(scene.frame_start + (scene.frame_end - scene.frame_start) * (i + 0.5) / MOMENTS))
        graph = bpy.context.evaluated_depsgraph_get()
        place = camera.matrix_world.copy()
        turn, corners = place.to_3x3(), camera.data.view_frame(scene=scene)
        left, right = min(c.x for c in corners), max(c.x for c in corners)
        low, high = min(c.y for c in corners), max(c.y for c in corners)
        looks = turn @ Vector((0, 0, -1))
        for x in range(ACROSS):
            for y in range(DOWN):
                way = turn @ Vector((left + (right - left) * (x + 0.5) / ACROSS, low + (high - low) * (y + 0.5) / DOWN,
                                     corners[0].z))
                way.normalize()
                found = hit(scene, graph, place.translation, way)
                if found:
                    at, normal = found
                    if normal.dot(way) > 0:
                        normal = -normal
                    points.append((at + normal * 0.02, normal, looks))
    scene.frame_set(now)
    return points


def best(scene, height, toward):
    """The direction in degrees. `toward(direction, height)` gives the unit vector to the sun."""
    # Litter and pipes throw no shadow that matters here, and there are thousands to test for every ray.
    small = [o for o in scene.objects if o.type == "MESH" and not o.hide_viewport and max(o.dimensions) < SMALL]
    for o in small:
        o.hide_viewport = True
    try:
        return choose(scene, height, toward)
    finally:
        for o in small:
            o.hide_viewport = False


def choose(scene, height, toward):
    points = seen(scene)
    if not points:
        return 60.0
    graph = bpy.context.evaluated_depsgraph_get()
    marks = []
    for i in range(DIRECTIONS):
        direction = i * 360.0 / DIRECTIONS - 180.0
        sun = toward(direction, height)
        lit = side = 0.0
        for at, normal, looks in points:
            if normal.dot(sun) > 0.05 and not hit(scene, graph, at, sun):
                lit += 1
            ahead = Vector((sun.x, sun.y)).normalized().dot(Vector((looks.x, looks.y)).normalized()) if (
                looks.x or looks.y) else 0.0
            # From the side shapes stand out; from ahead shadows fall towards the camera; from behind all is flat.
            side += math.sqrt(max(0.0, 1 - ahead * ahead)) * 0.8 + max(0.0, ahead) * 0.5
        lit, side = lit / len(points), side / len(points)
        # Half in light and half in shade is a picture; much more light doesn't make it better.
        marks.append((min(lit, 0.45) / 0.45 + 0.35 * side, direction, lit))
    mark, direction, lit = max(marks)
    print("sun:", " ".join(f"{d:.0f}:{100 * share:.0f}%" for _, d, share in marks))
    print(f"The sun stands at {direction:.0f} degrees and lights {100 * lit:.0f}% of what the camera sees")
    return direction
