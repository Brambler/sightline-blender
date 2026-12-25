"""Finds where a sun of a given height suits the shot: on what the camera sees, from the side rather than from behind it.

A fixed direction that is lovely in one shot is behind a house in the next. Rays go from the camera into the scene at a few
moments of the shot, then from what they hit towards the sun in each direction.
"""

import math
from contextlib import contextmanager

import bpy
from mathutils import Vector

DIRECTIONS = 24
MOMENTS, ACROSS, DOWN = 6, 9, 6
SMALL = 2.0     # metres
ENOUGH = 0.1    # of what the camera sees, in the sun
SKY = ("blocker", "cloud", "sunglow", "sky_card", "skybox")


def hit(scene, graph, start, way):
    for _ in range(4):
        found, at, normal, _, thing, _ = scene.ray_cast(graph, start, way)
        if not found or thing.name != "Haze" and not any(w in thing.name.lower() for w in SKY):
            return (at, normal) if found else None
        start = at + way * 0.01
    return None


# A shot through a player's eyes has its own gun, hands, flashes and flames in front of everything. The sun is for what is behind them.
NEAR = ("Gun", "Effects", "Players", "Weapons", "First-person preview")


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


@contextmanager
def only_the_map():
    """Take what NEAR names out of the scene for a moment. Hiding objects isn't enough: the flashes and flames are shown again every frame."""
    def all_of(layer):
        for child in layer.children:
            yield child
            yield from all_of(child)
    layers = [(c, c.exclude) for c in all_of(bpy.context.view_layer.layer_collection)]
    for c, _ in layers:
        if c.collection.name in NEAR:
            c.exclude = True
    try:
        yield
    finally:
        for c, was in layers:       # parents first: each sets its children too
            c.exclude = was


def best(scene, height, toward, side="any", any_light=False):
    """The direction in degrees. `toward(direction, height)` gives the unit vector to the sun.

    `side`: "any" is the first way of choosing, which also counts the player's own gun and the flames as part of the view, and stays as it was for
    looks made with it. "side" and "ahead" count only the map, and want the sun beside the camera's view or in front of it.
    `any_light`: in a room, where no direction lights much, take the one that lights the most, however little."""
    # Litter and pipes throw no shadow that matters here, and there are thousands to test for every ray.
    small = [o for o in scene.objects if o.type == "MESH" and not o.hide_viewport and max(o.dimensions) < SMALL]
    for o in small:
        o.hide_viewport = True
    try:
        if side == "any":
            return choose(scene, height, toward)
        with only_the_map():
            return place(scene, height, toward, side, any_light)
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


def place(scene, height, toward, side, any_light=False):
    points = seen(scene)
    if not points:
        return 60.0
    graph = bpy.context.evaluated_depsgraph_get()
    floor = [p for p in points if p[1].z > 0.7]
    walls = [p for p in points if abs(p[1].z) <= 0.7]
    looks = sum((p[2] for p in points), Vector())
    view = Vector((looks.x, looks.y)).normalized() if looks.x or looks.y else Vector((1, 0))
    marks = []
    for i in range(DIRECTIONS):
        direction = i * 360.0 / DIRECTIONS - 180.0
        sun = toward(direction, height)
        share = [sum(n.dot(sun) > 0.05 and not hit(scene, graph, at, sun) for at, n, _ in some) / max(1, len(some))
                 for some in (floor, walls)]
        ahead = Vector((sun.x, sun.y)).normalized().dot(view)
        # Best at 45 degrees off the view for a sun ahead, at 90 for one from the side.
        stand = max(0.0, 1 - abs(math.degrees(math.acos(max(-1.0, min(1.0, ahead)))) - (45 if side == "ahead" else 90)) / 60)
        marks.append((min(share[0], 0.6) / 0.6 + 0.6 * min(share[1], 0.4) / 0.4 + stand, direction, share, stand))
    # In a closed yard the sun asked for may light nothing. Then one that does, wherever it stands, is better than a dark picture.
    fine = [m for m in marks if m[3] and sum(m[2]) / 2 >= ENOUGH]
    if not fine and any_light:
        most = max(sum(m[2]) for m in marks)
        fine = [m for m in marks if most and sum(m[2]) >= 0.7 * most]
    fine = fine or marks
    mark, direction, share, _ = max(fine)
    print("sun:", " ".join(f"{d:.0f}:{m:.2f}:{100 * a:.0f}/{100 * b:.0f}%" for m, d, (a, b), _ in marks))
    print(f"The sun stands at {direction:.0f} degrees and lights {100 * share[0]:.0f}% of the ground and {100 * share[1]:.0f}% of the walls "
          f"the camera sees")
    return direction
