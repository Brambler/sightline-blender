"""Doors as they were in the match. The map has them shut; `doors` in shot.json says where each one stood, how it turned and whether it broke.

The field is optional: Sightline leaves it out when it can't know, for example without the demo, and the doors then stay shut.

A shut door comes out of the map's export wrong on Nuke: the game holds the leaf in its model's resting pose, a quarter turn from the pose the
export draws. `resting` reads that turn from the door's own model, and every shot gets it, with or without the field.
"""

import json
import math
import re
import struct
import subprocess
from pathlib import Path

from .absent import listing, same

MOST_DOORS, MOST_TURNS, MOST_SPANS = 64, 2000, 100       # the same limits as Sightline's
HIDDEN = ("hide_render", "hide_viewport")


def in_map(text):
    """The map's doors that turn: [(model's name without its folder, place, yaw, model's file)], in Source units and degrees."""
    out = []
    for block in re.split(r"\n====\d+====\s*\n", text):
        d = {k.lower(): v.strip() for k, v in re.findall(r"^([\w.]+)[ \t]+(.*)$", block, re.M)}
        numbers = [[float(x) for x in re.findall(r"-?[\d.]+(?:e-?\d+)?", d.get(k, ""))] for k in ("origin", "angles")]
        model = re.search(r'((?:[^/":]+/)*([^/":]+))\.vmdl', d.get("model", ""))
        if d.get("classname", "").strip('"') == "prop_door_rotating" and model and list(map(len, numbers)) == [3, 3]:
            out.append((model[2], tuple(numbers[0]), numbers[1][1], model[1] + ".vmdl"))
    return out


def fits(door, frames):
    """Is this entry of shot.json one to go by? It comes from outside: anything odd, and the door stays as the map has it."""
    def number(x, most=1e6):
        return isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) <= most      # false for NaN too

    def frame(x):
        return isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= frames

    if not isinstance(door, dict):
        return False
    at, yaw, gone = door.get("at"), door.get("yaw"), door.get("gone", [])
    if not (isinstance(at, list) and len(at) == 3 and all(map(number, at)) and isinstance(yaw, list) and 1 <= len(yaw) <= MOST_TURNS
            and isinstance(gone, list) and len(gone) <= MOST_SPANS):
        return False
    if not all(isinstance(y, list) and len(y) == 2 and frame(y[0]) and number(y[1]) for y in yaw):
        return False
    if yaw[0][0] != 1 or any(a[0] >= b[0] for a, b in zip(yaw, yaw[1:])):
        return False
    if not all(isinstance(g, list) and len(g) == 2 and frame(g[0]) and frame(g[1]) and g[0] <= g[1] for g in gone):
        return False
    return all(a[1] + 1 < b[0] for a, b in zip(gone, gone[1:]))


def moves(doors, known, frames, near=1.0):
    """What the map's doors do: [(the map's door, [(frame, degrees from how the map has it)], [[first, last frame it is gone]])]."""
    out, taken = [], set()
    for door in doors[:MOST_DOORS] if isinstance(doors, list) else ():
        if not fits(door, frames):
            continue
        its = min(known, key=lambda k: math.dist(k[1], door["at"]), default=None)
        if not its or math.dist(its[1], door["at"]) > near or its in taken:
            continue
        taken.add(its)
        first = door["yaw"][0][1]
        # The whole turns are the demo's; how far it stood open at the start is the short way round.
        start = (first - its[2] + 180) % 360 - 180
        out.append((its, [(frame, start + yaw - first) for frame, yaw in door["yaw"]], door.get("gone", [])))
    return out


def resting(data):
    """From a door's model as .glb: how far the game's resting pose turns the leaf from the pose the export draws it in, in degrees about the
    hinge. 0 when the model has no such pose, or one that isn't a plain turn."""
    import numpy as np
    length, = struct.unpack_from("<I", data, 12)
    j, start = json.loads(data[20:20 + length]), 28 + length
    skins, moves_ = j.get("skins"), j.get("animations")
    if not skins or not moves_ or len(skins[0]["joints"]) != 1:
        return 0.0

    def numbers(accessor):
        a = j["accessors"][accessor]
        v = j["bufferViews"][a["bufferView"]]
        n = {"VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
        return a["count"], np.frombuffer(data, "<f4", n, start + v.get("byteOffset", 0) + a.get("byteOffset", 0)).astype(float)

    joint, first = skins[0]["joints"][0], moves_[0]
    turns = [first["samplers"][c["sampler"]] for c in first["channels"] if c["target"] == {"node": joint, "path": "rotation"}]
    if len(turns) != 1:
        return 0.0
    keys, (x, y, z, w) = numbers(turns[0]["output"])
    if keys != 1:                                          # it moves by itself; that isn't a pose to rest in
        return 0.0
    pose = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    bind = numbers(skins[0]["inverseBindMatrices"])[1].reshape(4, 4).T[:3, :3]
    turned = pose @ bind
    if not abs(turned[1, 1] - 1) < 1e-3:                   # up is y in this file
        return 0.0
    return math.degrees(math.atan2(turned[0, 2], turned[2, 2]))


def rest_of(model, cli, packages, folder):
    """`resting` for a door's model from the game's own files; 0 if it can't be read. The model is kept in `folder` until the game changes."""
    glb = Path(folder) / Path(model).with_suffix(".glb")
    for package in packages:
        try:
            if glb.is_file() and glb.stat().st_mtime < max(Path(p).stat().st_mtime for p in packages):
                glb.unlink()                               # from before the game's update
            if not glb.is_file():
                subprocess.run([cli, "-i", str(package), "-f", model + "_c", "-o", str(folder), "--gltf_export_format", "glb",
                                "--gltf_export_animations"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            return resting(glb.read_bytes())
        except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error, subprocess.SubprocessError):
            continue
    print("Doors: how", Path(model).stem, "rests couldn't be read; it is drawn as the map's export has it")
    return 0.0


def left(doors, known, frames, near=1.0):
    """The map's doors the shot doesn't move: [(the map's door, [(1, 0.0)], when it is gone)]. A shot that tells of doors leaves out the ones that
    were broken all along, so those are gone. When it doesn't tell, or an entry is odd or fits no door here, nobody knows, and they stand shut."""
    told = [door for door, _, _ in moves(doors, known, frames, near)]
    listed = isinstance(doors, list) and len(doors) == len(told)
    return [(k, [(1, 0.0)], [[1, frames]] if listed else None) for k in known if k not in told]


def turn(its, place, rest=None, near=.02):
    """Set the open scene's doors in motion. `place`: a Source position in Blender. `rest`: per model's file, `resting`'s turn. Returns how many
    were found."""
    import bpy
    from mathutils import Matrix
    bpy.context.view_layer.update()
    meshes, found = [o for o in bpy.data.objects if o.type == "MESH"], 0
    for k, ((model, at, _, file), turns, gone) in enumerate(its, 1):
        hinge = place(at)
        parts = [o for o in meshes if same(model, o.name) and (o.matrix_world.translation - hinge).length < near]
        if not parts:
            continue
        found += 1
        shut = (rest or {}).get(file, 0.0)
        if any(abs(t + shut) > .05 for _, t in turns):
            axis = bpy.data.objects.new(f"Door {k}", None)
            axis.location, axis.empty_display_size = hinge, .2
            bpy.context.scene.collection.objects.link(axis)
            for o in parts:
                stood = o.matrix_world.copy()
                o.parent, o.matrix_parent_inverse = axis, Matrix.Translation(hinge).inverted()
                o.matrix_basis = stood
            for frame, degrees in turns:
                axis.rotation_euler.z = math.radians(degrees + shut)
                axis.keyframe_insert("rotation_euler", index=2, frame=frame)
            set_steps(axis, "LINEAR")
        if gone is not None:                               # a recording has its own keys for a broken door; the shot's word replaces them
            for o in parts:
                action = o.animation_data and o.animation_data.action
                for bag in [b for layer in action.layers for strip in layer.strips for b in strip.channelbags] if action else ():
                    for curve in [c for c in bag.fcurves if c.data_path in HIDDEN]:
                        bag.fcurves.remove(curve)
                o.hide_render = o.hide_viewport = False
        if gone:
            there = [(0, True)] + [(f, here) for first, last in gone for f, here in ((first, False), (last + 1, True))]
            for o in parts:
                for frame, here in there:
                    o.hide_render = o.hide_viewport = not here
                    o.keyframe_insert("hide_render", frame=frame)
                    o.keyframe_insert("hide_viewport", frame=frame)
                set_steps(o, "CONSTANT", HIDDEN)
    return found


def set_steps(o, kind, paths=("rotation_euler",)):
    from .look import curves
    for curve in curves(o):
        if curve.data_path in paths:
            for key in curve.keyframe_points:
                key.interpolation = kind


def apply(shot, local):
    """For any kind of shot, in metres, after the map is in. Returns what to note, or None."""
    import numpy as np
    from mathutils import Vector

    from .coords import to_blender
    game, folder, cli = Path(local["game"]), Path(local["cache"]) / "map-fixes", str(local["source2viewer"])
    vpk = game / "maps" / f"{shot['map']}.vpk"
    text = listing(cli, str(vpk), str(folder))
    if text is None:
        return "The map's list of doors couldn't be read, so they are drawn as the map's export has them."
    known = in_map(text)
    its = moves(shot.get("doors"), known, shot["time"]["frames"])
    rest = {model: rest_of(model, cli, (game / "pak01_dir.vpk", vpk), folder) for model in {door[3] for door in known}}
    found = turn(its + left(shot.get("doors"), known, shot["time"]["frames"]), lambda at: Vector(to_blender(np.array(at, float))), rest)
    print(f"Doors: the map has {len(known)}, the shot tells of {len(its)}, {found} are in the scene")
    if found and "doors" not in shot:
        return "The shot doesn't say how the doors stood, so they are drawn shut."
    return None
