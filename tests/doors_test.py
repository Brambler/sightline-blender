"""Doors from shot.json. In plain Python: what is let through, and the way round. In Blender also: python tests' doors in a made-up scene."""
import json
import math
import os
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon" / "worker"))
from sightline_blender import doors  # noqa: E402

TEXT = "\n====1====\n".join(["", *(f'classname   "{c}"\nmodel   resource_name:"models/a/{m}.vmdl"\norigin   [ {o} ]\nangles   [ 0.0, {y}, 0.0 ]\n' for c, m, o, y in (
    ("prop_door_rotating", "metal_br", "100.0, 0.0, 0.0", 180.00005), ("prop_door_rotating", "metal_br", "0.0, 0.0, 8.0", 0.0),
    ("prop_dynamic", "metal_br", "0.0, 50.0, 0.0", 0.0)))])
known = doors.in_map(TEXT)
assert known == [("metal_br", (100.0, 0.0, 0.0), 180.00005, "models/a/metal_br.vmdl"), ("metal_br", (0.0, 0.0, 8.0), 0.0, "models/a/metal_br.vmdl")], known

good = {"at": [100, 0, 0.2], "yaw": [[1, -180.0], [10, -180.0], [20, -270.0]], "gone": [[30, 39], [50, 60]]}
((door, turns, gone),) = doors.moves([good], known, 60)
assert door == known[0] and [f for f, _ in turns] == [1, 10, 20] and gone == [[30, 39], [50, 60]]
assert all(abs(a - b) < .001 for (_, a), b in zip(turns, (0, 0, -90))), turns
nan = float("nan")
for odd in ({}, 3, None, {"at": [1, 2]}, {**good, "at": [nan, 0, 0]}, {**good, "at": ["1", 0, 0]}, {**good, "yaw": []}, {**good, "yaw": [[2, 0.0]]},
            {**good, "yaw": [[1, nan]]}, {**good, "yaw": [[1, 1e300]]}, {**good, "yaw": [[1, 0], [1, 5]]}, {**good, "yaw": [[1, 0], [61, 5]]},
            {**good, "yaw": [[1, 0], [2.5, 5]]}, {**good, "yaw": [[True, 0]]}, {**good, "yaw": [[1, 0]] * 2001}, {**good, "gone": 44},
            {**good, "gone": [[0, 5]]}, {**good, "gone": [[5, None]]}, {**good, "gone": [[9, 5]]}, {**good, "gone": [[5, 9], [10, 12]]},
            {**good, "gone": [[5, 61]]}, {**good, "gone": "ab"}):
    assert doors.moves([odd], known, 60) == [], odd
assert len(doors.moves([good, good], known, 60)) == 1 and doors.moves({"at": 1}, known, 60) == [] and doors.moves(None, known, 60) == []
assert doors.moves([{**good, "at": [500, 0, 0]}], known, 60) == [] and doors.moves([{}] * 64 + [good], known, 60) == []

# A door the shot doesn't tell of was broken all along, unless the list can't be trusted.
assert doors.left([good], known, 60) == [(known[1], [(1, 0.0)], [[1, 60]])] and [g for *_, g in doors.left([], known, 60)] == [[[1, 60]]] * 2
assert [g for *_, g in doors.left([{**good, "at": [500, 0, 0]}], known, 60)] == [None] * 2       # an entry that fits no door here
assert [g for *_, g in doors.left([good, 3], known, 60)] == [None] and [g for *_, g in doors.left(None, known, 60)] == [None] * 2


def model(pose, bind, keys=1, bones=1):
    """A door's model as the converter writes one: a leaf on a bone, its export pose and its resting pose as turns about the hinge."""
    a, b = (math.radians(x) for x in (pose, bind))
    data = struct.pack("<4f", 0, math.sin(a / 2), 0, math.cos(a / 2)) * keys
    back = (math.cos(b), 0, -math.sin(b), 0, 0, 1, 0, 0, math.sin(b), 0, math.cos(b), 0, 0, 0, 0, 1)
    j = json.dumps({"skins": [{"joints": list(range(bones)), "inverseBindMatrices": 1}],
                    "animations": [{"channels": [{"sampler": 0, "target": {"node": 0, "path": "rotation"}}], "samplers": [{"output": 0}]}],
                    "accessors": [{"bufferView": 0, "count": keys, "type": "VEC4"}, {"bufferView": 1, "count": 1, "type": "MAT4"}],
                    "bufferViews": [{}, {"byteOffset": len(data)}]}).encode()
    data += struct.pack("<16f", *back)
    return b"glTF" + struct.pack("<IIII", 2, 0, len(j), 0) + j + struct.pack("<II", len(data), 0) + data


for pose, bind, turned in ((0, 90, 90), (-90, 90, 0), (20, 0, 20)):       # the first is Nuke's door, with the numbers in its file
    assert abs(doors.resting(model(pose, bind)) - turned) < 1e-3, (pose, bind, doors.resting(model(pose, bind)))
assert doors.resting(model(0, 90, keys=2)) == 0 == doors.resting(model(0, 90, bones=2))
assert doors.rest_of("a/none.vmdl", "no-such-program", ["no-such-file"], os.path.join(tempfile.gettempdir(), "sightline-no-such-folder")) == 0

try:
    import bpy
except ImportError:
    print("doors: all passed, without Blender")
    raise SystemExit
from mathutils import Vector  # noqa: E402
bpy.ops.wm.read_factory_settings(use_empty=True)
holder = bpy.data.objects.new("holder", None)
bpy.context.scene.collection.objects.link(holder)
holder.location, holder.rotation_euler = (1, 2, 3), (0, 0, .3)


def panel(name, at):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 0, 2), (0, 0, 2)], [], [(0, 1, 2, 3)])
    o = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(o)
    o.parent = holder
    bpy.context.view_layer.update()
    o.matrix_world = o.matrix_world.LocRotScale(Vector(at), None, Vector((2, 2, 2)))
    return o


a, b, other = panel("metal_br.001", (5, 6, 0)), panel("metal_br.knob", (5, 6, 0)), panel("metal_br.002", (9, 9, 0))
bpy.context.view_layer.update()
for o, frames in ((b, (3, 7)), (other, (12, 20))):           # a recording's own keys: replaced for a named door, left alone for the rest
    for frame in frames:
        o.hide_render = o.hide_viewport = frame == frames[0]
        o.keyframe_insert("hide_render", frame=frame)
        o.keyframe_insert("hide_viewport", frame=frame)
stood = {o: o.matrix_world.copy() for o in (a, b, other)}
assert doors.turn([(("metal_br", (5, 6, 0), 0, "m"), [(1, 0.0), (10, 0.0), (20, 90.0)], [[30, 39], [50, 60]])], Vector) == 1


def at(frame, o):
    bpy.context.scene.frame_set(frame)
    return o.matrix_world


for o in (a, b, other):
    assert max(abs(x - y) for r, q in zip(at(5, o), stood[o]) for x, y in zip(r, q)) < 1e-5, (o.name, at(5, o), stood[o])
tip = at(20, a) @ Vector((1, 0, 0))
assert (tip - Vector((5, 8, 0))).length < 1e-5 and (at(15, a) @ Vector((1, 0, 0)) - Vector((5 + 2 ** .5, 6 + 2 ** .5, 0))).length < 1e-5, tip
assert (at(20, other).translation - Vector((9, 9, 0))).length < 1e-5
for frame, away in ((4, False), (13, False), (29, False), (30, True), (39, True), (40, False), (49, False), (50, True), (60, True)):
    bpy.context.scene.frame_set(frame)
    assert (a.hide_render, b.hide_render, other.hide_render) == (away, away, frame < 20), frame
# A door that rests a quarter turn from how it was exported, shut all along.
assert doors.turn([(("metal_br", (9, 9, 0), 0, "m"), [(1, 0.0)], None)], Vector, {"m": 90.0}) == 1
assert (at(40, other) @ Vector((1, 0, 0)) - Vector((9, 11, 0))).length < 1e-5 and (at(40, other).translation - Vector((9, 9, 0))).length < 1e-5
assert not other.hide_render
at(13, other)
assert other.hide_render, "the recording's keys went"
print("doors: all passed")
