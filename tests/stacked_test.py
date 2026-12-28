"""blender --background --factory-startup --python-exit-code 1 --python tests/stacked_test.py  (about 5 s)

Surfaces of different objects in one place (stacked.py): what is known to be in front moves a hair, the rest stays, and nothing opens."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import bpy
import numpy as np
from mathutils import Matrix, Vector

ADDON = Path(__file__).resolve().parent.parent / "addon"
sys.dont_write_bytecode = True
sys.path[:0] = [str(ADDON / "worker"), str(ADDON / "sourcemvm" / "Python" / "blender")]
import blender_take_clutter  # noqa: E402
from blender_take_clutter import parse_overlay_orders  # noqa: E402
from sightline_blender import doubles, stacked  # noqa: E402
from sightline_blender.stacked import HAIR  # noqa: E402


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def thing(name, points, faces, order=None, matrix=None):
    m = bpy.data.meshes.new(name)
    m.from_pydata(points, [], faces)
    o = bpy.data.objects.new(name, m)
    if matrix:
        o.matrix_world = matrix
    if order is not None:
        o[stacked.ORDER] = order
    bpy.context.scene.collection.objects.link(o)
    return o


def square(name, x0, y0, x1, y1, z=0.0, down=False, **more):
    faces = [(0, 1, 2), (0, 2, 3)]
    return thing(name, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [f[::-1] for f in faces] if down else faces, **more)


def at(o):
    return np.array([o.matrix_world @ v.co for v in o.data.vertices])


def did(**wanted):
    told = stacked.part_all()
    assert told == {**dict(copies=0, copies_differ=0, cards=0, cards_stuck=0, corners_split=0, overlays=0, overlays_stuck=0, overlays_unknown=0, marks=0), **wanted}, told


def near(a, b):
    assert np.abs(np.asarray(a) - b).max() < 2e-5, (a, b)


# ---- The two sides of a railing, one with the importer's copy of the material for its light from the ground; and two that only touch ----
for name, parted in (("materials/railing.vmat", 4), ("materials/crate.vmat", 0)):
    fresh()
    for o, vmat in ((square("a", 0, 0, 32, 0.6), "materials/railing.vmat"), (square("b", 0, 0, 32, 0.6, down=True), name)):
        paint = bpy.data.materials.new("railing (prop)")
        paint["vmat"] = {"Name": vmat}
        o.data.materials.append(None)
        o.material_slots[0].link = "OBJECT"
        o.material_slots[0].material = paint
    did(cards=parted)
    near(at(bpy.data.objects["a"])[:, 2], HAIR if parted else 0)

# ---- Far out, where numbers are coarser, the two sides may be a little apart ----
for far, gap in ((30, 5e-5), (90, 1.2e-4)):
    fresh()
    square("a", far, 0, far + 2, 1, z=far)
    square("b", far, 0, far + 2, 1, z=far + gap, down=True)
    assert stacked.part_all()["cards"] == 4, (far, gap)

OVER = "n0_lr0_c{0}_s_mesh_overlay{0}.meshset_0"

# ---- Two sides of a railing, two objects ----
fresh()
front, back = square("front", 0, 0, 2, 1), square("back", 0, 0, 2, 1, down=True)
did(cards=4)
near(at(front)[:, 2], HAIR)
near(at(back)[:, 2], -HAIR)
did()                                   # a second time there is nothing left to part

# A wire fence: its back is cut along the other diagonal, or into smaller pieces, in the same mesh.
fresh()
fence = thing("fence", [(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0)] * 2, [(0, 1, 2), (0, 2, 3), (4, 7, 5), (5, 7, 6)])
fine = thing("fine", [(5, 0, 0), (7, 0, 0), (7, 1, 0), (5, 1, 0), (5, 0, 0), (6, 0, 0), (7, 0, 0), (7, 1, 0), (5, 1, 0)], [(0, 1, 2), (0, 2, 3), (4, 8, 5), (5, 8, 7), (5, 7, 6)])
did(cards=9)
for o in (fence, fine):
    near(at(o)[:4, 2], HAIR)
    near(at(o)[4:, 2], -HAIR)

# Both sides use the same corners: each side gets its own, with everything they carry.
fresh()
card = thing("card", [(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0)], [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)])
tone = card.data.attributes.new("tone", "FLOAT", "POINT")
tone.data.foreach_set("value", [1, 2, 3, 4])
turned = card.data.attributes.new("turned", "FLOAT4X4", "POINT")          # 16 numbers, in four rows
turned.data.foreach_set("value", range(64))
sway = card.data.attributes.new("sway", "FLOAT_VECTOR", "POINT")
sway.data.foreach_set("vector", range(12))
place = card.data.uv_layers.new(name="UVMap")
place.uv.foreach_set("vector", [i / 24 for i in range(24)])
tilted = np.array([[0.1, 0.2, 1 if k < 6 else -1] for k in range(12)])
tilted /= np.linalg.norm(tilted, axis=1)[:, None]
card.data.normals_split_custom_set(tilted)
did(cards=4, corners_split=4)
m = card.data
assert len(m.vertices) == 8 and len(m.polygons) == 4 and not m.validate()
for face in m.polygons:
    near([m.vertices[v].co.z for v in face.vertices], HAIR if face.index < 2 else -HAIR)
    for v in face.vertices:
        x, y, _ = m.vertices[v].co
        old = {(0, 0): 0, (2, 0): 1, (2, 1): 2, (0, 1): 3}[round(x), round(y)]
        assert m.attributes["tone"].data[v].value == old + 1
        near(np.ravel(m.attributes["turned"].data[v].value).sum(), 256 * old + 120)
        near(m.attributes["sway"].data[v].vector, [3 * old, 3 * old + 1, 3 * old + 2])
near([u.vector for u in m.uv_layers["UVMap"].uv], np.arange(24).reshape(-1, 2) / 24)
assert np.abs(np.array([n.vector for n in m.corner_normals]) - tilted).max() < 1e-3
did()

# A bend: each side stays in one piece, and turned or scaled objects are compared where they are in the world.
fresh()
points, faces = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (1, 0, 0), (1, 0, 1), (1, 1, 1), (1, 1, 0)], [(0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7)]
turn = Matrix.Translation((30, -20, 3)) @ Matrix.Rotation(0.7, 4, "Z") @ Matrix.Scale(0.0254, 4)
big = [tuple(np.array(p) / 0.0254) for p in points]
one = thing("one", big, faces, matrix=turn)
two = thing("two", big, [f[::-1] for f in faces], matrix=turn)
was = at(one)
did(cards=8)
for o in (one, two):
    p = at(o)
    near(p[1], p[4])
    near(p[2], p[7])
assert np.linalg.norm(at(one) - at(two), axis=1).min() > HAIR
assert np.linalg.norm(at(one) - was, axis=1).max() < 1.5 * HAIR

# Three cards that meet at one edge: six sides, and the two that bound the same space keep their edge together.
fresh()
wings = []
for k in range(3):
    spin = Matrix.Rotation(k * 2.0944, 4, "Z")
    points = [tuple(spin @ Vector(p)) for p in ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))]
    wings += [thing(f"wing {k} {n}", points, f) for n, f in enumerate(([(0, 1, 2), (0, 2, 3)], [(2, 1, 0), (3, 2, 0)]))]
did(cards=12)
inner = np.array([at(o)[0] for o in wings])
apart = np.linalg.norm(inner[:, None] - inner[None], axis=2)
assert ((apart < 2e-5).sum(1) == 2).all() and len(np.unique(inner.round(5), axis=0)) == 3, inner
did()

# A neighbour of the front goes along at the edge they share, so nothing opens.
fresh()
front, back, beside = square("front", 0, 0, 2, 1), square("back", 0, 0, 2, 1, down=True), square("beside", 2, 0, 3, 1)
did(cards=4)
near(at(front)[:, 2], HAIR)
near(at(back)[:, 2], -HAIR)
near(at(beside)[:, 2], [HAIR, 0, 0, HAIR])

# In a tiny face the step turns the surface, but the directions that the map gives its corners stay.
fresh()
front, back = (thing(n, [(0, 0, 0), (0.004, 0, 0), (0.004, 0.004, 0), (0, 0.004, 0), (0, 0, -0.004), (0.004, 0, -0.004)], f) for n, f in (
    ("front", [(0, 1, 2), (0, 2, 3), (4, 5, 1), (4, 1, 0)]), ("back", [(2, 1, 0), (3, 2, 0)])))
lean = np.tile([0.0, -0.6, 0.8], (12, 1))
front.data.normals_split_custom_set(lean)
did(cards=4)
near(at(front)[3], [0, 0.004, HAIR])
assert np.abs(np.array([n.vector for n in front.data.corner_normals]) - lean).max() < 1e-3

# Far from the middle the step is large enough to survive the rounding.
fresh()
front, back = square("front", 900, 0, 901, 1, 900), square("back", 900, 0, 901, 1, 900, down=True)
did(cards=4)
assert (at(front)[:, 2] - at(back)[:, 2]).min() > 2 * HAIR

# A box on a floor of another material isn't a card. Two that only touch at an edge aren't one either, nor are two the same way round.
fresh()
floor, box = square("floor", -5, -5, 5, 5), square("box", 0, 0, 1, 1, down=True)
for o in (floor, box):
    o.data.materials.append(bpy.data.materials.new(o.name))
square("left", 10, 0, 11, 1), square("right", 11, 0, 12, 1, down=True)
square("a", 20, 0, 21, 1), square("b", 20, 0, 21, 1)
did()

# A poster of another material on a board: which is in front isn't known, so that side of the board stays, and so does a wall that would go along.
for down in (False, True):
    fresh()
    paper = square("poster", 0.5, 0.2, 1.5, 0.8, down=down)
    front, back = square("front", 0, 0, 2, 1), square("back", 0, 0, 2, 1, down=True)
    beside, clear = square("front 2", 9, 0, 11, 1), square("back 2", 9, 0, 11, 1, down=True)
    paper.data.materials.append(bpy.data.materials.new("paper"))
    did(cards=6, cards_stuck=2)
    near(at(front)[:, 2], HAIR if down else 0), near(at(back)[:, 2], 0 if down else -HAIR), near(at(paper)[:, 2], 0), near(at(beside)[:, 2], HAIR)
fresh()
front, back, wall, paper = square("front", 0, 0, 2, 1), square("back", 0, 0, 2, 1, down=True), square("wall", 2, 0, 4, 1), square("poster", 2.2, 0.2, 2.8, 0.8)
paper.data.materials.append(bpy.data.materials.new("paper"))
did(cards=4)
near(at(wall)[:, 2], 0), near(at(front)[:, 2], [HAIR, 0, 0, HAIR]), near(at(back)[:, 2], -HAIR)

# The same material too, when the two are cut differently and only one of them has a back. And a poster that hangs less than a step in front.
fresh()
front, back = square("front", 0, 0, 2, 1), square("back", 0, 0, 2, 1, down=True)
other = thing("other cut", [(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0), (2, 0, -1), (0, 0, -1)], [(0, 1, 3), (1, 2, 3), (0, 5, 4), (0, 4, 1), (1, 0, 5), (1, 5, 4)])
other.data.materials.append(bpy.data.materials.new("paper"))
told = stacked.part_all()
rise = [at(o)[:4, 2] for o in (front, other)]
assert np.abs(rise[0] - rise[1]).max() < 2e-5 or told["cards_stuck"], (told, rise)
for gap in (0.2, 0.6, 1, 1.05):
    fresh()
    front, back, paper = square("front", 0, 0, 2, 1), square("back", 0, 0, 2, 1, down=True), square("poster", 0.5, 0.2, 1.5, 0.8, gap * HAIR)
    paper.data.materials.append(bpy.data.materials.new("paper"))
    did(cards=2, cards_stuck=2)
    near(at(front)[:, 2], 0), near(at(back)[:, 2], -HAIR), near(at(paper)[:, 2], gap * HAIR)

# What doubles.py has just moved is no longer in a card's way, or the card stays: the two never land in one place.
for size in (0.1, 0.19, 0.2, 0.21, 0.3):
    fresh()
    card = thing("card", [(x, y, 0) for _ in range(2) for x, y in ((0, 0), (size, 0), (size, size), (0, size))], [(0, 1, 2), (0, 2, 3), (6, 5, 4), (7, 6, 4)])
    strip, under = square("strip", 0, 0, 2 * size, size), square("under", 0, 0, 2 * size, size, down=True)
    doubles.part_all()
    was = at(card)[:4, 2] - at(strip)[0, 2]
    stacked.part_all()
    now = at(card)[:4, 2] - at(strip)[0, 2]
    assert np.abs(was).max() < stacked.SAME or np.abs(now).min() > stacked.SAME, (size, was, now)
fresh()
fresh()
front, back, paper = square("front", 0, 0, 2, 1), square("back", 0, 0, 2, 1, down=True), square("poster", 0.5, 0.2, 1.5, 0.8, 1.5 * HAIR)
did(cards=4)                    # far enough in front

# A neighbour that would sink behind what lies in its place: the edge it shares stays, however the card there faces.
fresh()
front, back = (thing(n, [(0, 0, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1)], f) for n, f in (("front", [(0, 1, 2), (0, 2, 3)]), ("back", [(2, 1, 0), (3, 2, 0)])))
slope = thing("slope", [(0, 0, 0), (2, 0, -1), (2, 1, -1), (0, 1, 0)], [(0, 1, 2), (0, 2, 3)])
lies = thing("lies on it", [(0, 0, 0), (1, 0, -0.5), (1, 1, -0.5), (0, 1, 0)], [(0, 1, 2), (0, 2, 3)])
lies.data.materials.append(bpy.data.materials.new("paper"))
stacked.part_all()
up = np.array((1, 0, 2)) / 5 ** 0.5
near(at(slope) @ up, at(lies)[[0, 1, 2, 3]] @ up)

# Mirrored objects: each side still goes to its own front.
fresh()
flip = Matrix.Scale(-1, 4, (1, 0, 0))
front, back = square("front", 0, 0, 2, 1, down=True, matrix=flip), square("back", 0, 0, 2, 1, matrix=flip)
bpy.context.view_layer.update()
facing = lambda o: (o.matrix_world.to_3x3().inverted().transposed() @ o.data.polygons[0].normal).z          # as Cycles sees it
did(cards=4)
near(at(front)[:, 2], HAIR * facing(front)), near(at(back)[:, 2], HAIR * facing(back))
assert facing(front) * facing(back) < -0.99

# Corners on every quarter of an inch: the numbers' rounding never puts two objects' shared corner into two places.
fresh()
inch, count = 0.0254, 40
random = np.random.default_rng(5)
for k in range(count):
    shift = random.uniform(-90, 90, 3)
    x0, x1, y1, z = 0.25 * k, 0.25 * (k + 1), 0.25, 0.25 * 7
    for name, down in (("front", False), ("back", True)):
        o = square(f"{name} {k}", x0, 0, x1, y1, z, down=down)
        o.data.transform(Matrix.Translation(-shift))
        o.matrix_world = Matrix.Scale(inch, 4) @ Matrix.Translation(shift)
did(cards=4 * count)
fronts = [at(bpy.data.objects[f"front {k}"]) for k in range(count)]
assert max(np.abs(a[1] - b[0]).max() for a, b in zip(fronts, fronts[1:])) < HAIR / 4

# Cards turned at random anywhere on a map, their backs cut along the other diagonal: every one of this size is found.
fresh()
for k in range(150):
    turn = Matrix.Translation(random.uniform(-100, 100, 3)) @ Vector(random.normal(size=3)).to_track_quat("Z", "Y").to_matrix().to_4x4()
    a, b, c, d = (tuple(turn @ Vector(p)) for p in ((0, 0, 0), (2, 0, 0), (2, 0.3, 0), (0, 0.3, 0)))
    thing(f"turned {k}", [a, b, c, d] * 2, [(0, 1, 2), (0, 2, 3), (4, 7, 5), (5, 7, 6)])
did(cards=600)

# Sharp edges stay sharp, also in a mesh without directions of its own.
fresh()
roof = thing("roof", [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, 0.3), (2, 1, 0.3)], [(0, 1, 2, 3), (1, 4, 5, 2), (3, 2, 1, 0), (2, 5, 4, 1)])
roof.data.polygons.foreach_set("use_smooth", [True] * 4)
sharp = roof.data.attributes.new("sharp_edge", "BOOLEAN", "EDGE")
sharp.data.foreach_set("value", [True] * len(roof.data.edges))
was = np.array([n.vector for n in roof.data.corner_normals])
assert np.linalg.norm(was, axis=1).min() > 0.99
did(cards=8, corners_split=6)
assert np.abs(np.array([n.vector for n in roof.data.corner_normals]) - was).max() < 2e-3

# ---- A triangle that a mesh holds twice, the same way round ----


def twice(name, change=None, shader="csgo_environment.vfx", **ints):
    """A square and a second one in the same place, with corners of its own, and a third that nothing is wrong with."""
    o = thing(name, [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)] * 2 + [(3, 0, 0), (4, 0, 0), (4, 1, 0)], [(0, 1, 2), (0, 2, 3), (6, 4, 5), (7, 4, 6), (8, 9, 10)])
    m = o.data
    ink = bpy.data.materials.new(name)
    ink["vmat"] = {"ShaderName": shader, "IntParams": ints}
    m.materials.append(ink)
    corner = [m.vertices[l.vertex_index].co for l in m.loops]
    m.uv_layers.new(name="UVMap").uv.foreach_set("vector", [v for c in corner for v in c[:2]])
    m.uv_layers.new(name="Light").uv.foreach_set("vector", [v / 2 for c in corner for v in c[:2]])
    tint = m.color_attributes.new("Tint", "FLOAT_COLOR", "CORNER")
    tint.data.foreach_set("color", [v for c in corner for v in (c[0], c[1], 0.5, 1)])
    bent = np.array([(c[0] / 5, 0.2, 1) for c in corner])
    m.normals_split_custom_set(bent / np.linalg.norm(bent, axis=1)[:, None])
    if change:
        change(m)
    return o


def shift(layer):
    def change(m):
        m.uv_layers[layer].uv[7].vector.x += 0.1
    return change


def tint_one(m):
    m.color_attributes["Tint"].data[7].color = (1, 0, 0, 1)


def paint_other(m):
    m.materials.append(bpy.data.materials.new("another"))
    m.polygons[2].material_index = m.polygons[3].material_index = 1


fresh()
o = twice("equal")
keep = [0, 1, 2, 3, 4, 5, 12, 13, 14]
told = lambda m: [np.array([getattr(x, k)[:] for x in d]) for d, k in ((m.corner_normals, "vector"), (m.uv_layers["UVMap"].uv, "vector"), (m.uv_layers["Light"].uv, "vector"), (m.color_attributes["Tint"].data, "color"))]
was = [t[keep] for t in told(o.data)]
did(copies=2)
assert len(o.data.polygons) == 3 and len(o.data.vertices) == 7 and not o.data.validate()
for a, b in zip(was, told(o.data)):
    assert np.abs(a - b).max() < 1e-3
did()

# Not equal, or something shows through: both stay. A pair of which one half differs loses the other half only.
for name, change, more, left in (("light", shift("Light"), {}, 1), ("texture", shift("UVMap"), {}, 1), ("tint", tint_one, {}, 1), ("material", paint_other, {}, 2),
                                 ("glass", None, dict(shader="csgo_glass.vfx"), 2), ("cut out", None, dict(F_ALPHA_TEST=1), 2),
                                 ("sticker", None, dict(shader="csgo_static_overlay.vfx"), 2), ("water", None, dict(shader="csgo_water_fancy.vfx"), 2),
                                 ("unknown", None, dict(shader=""), 2), ("multiplied", None, dict(shader="csgo_unlitgeneric.vfx", F_BLEND_MODE=3), 2)):
    fresh()
    o = twice(name, change, **more)
    did(copies=2 - left, copies_differ=left)
    assert len(o.data.polygons) == 3 + left, name
fresh()
twice("used twice")
bpy.context.scene.collection.objects.link(bpy.data.objects.new("its twin", bpy.data.objects["used twice"].data))
did(copies_differ=4)            # what both use stays as it is

# ---- Overlays ----
fresh()
floor = square("floor", -5, -5, 5, 5)
low, high, other = square(OVER.format(1), 0, 0, 2, 2, order=0), square(OVER.format(2), 1, 1, 3, 3, order=1), square(OVER.format(3), -3, -3, -2, -2, order=1)
did(overlays=6)
near(at(floor)[:, 2], 0)
near(at(low)[:, 2], 2 * HAIR)           # a floor can rise by one
near(at(high)[:, 2], 3 * HAIR)          # above the one that lies on the floor
near(at(other)[:, 2], 2 * HAIR)

# Two in one place with the same order, or both without one: both leave the floor, neither goes above the other.
for orders in ((0, 0), (None, None)):
    fresh()
    square("floor", -5, -5, 5, 5)
    pair = [square(OVER.format(k), 0, 0, 2, 2, order=o) for k, o in enumerate(orders)]
    told = stacked.part_all()
    assert told["overlays"] == 4 and told["overlays_unknown"] == 4, (orders, told)
    near(at(pair[0])[:, 2], 2 * HAIR)
    near(at(pair[0]), at(pair[1]))
fresh()
[square(OVER.format(k), 0, 0, 2, 2, order=0) for k in range(3)]
did(overlays_unknown=6)                 # counted in triangles, however many share the place

# Two of one order that overlap in a part, and only one of them lies on the floor: they rise together, a third far away doesn't.
fresh()
square("floor", 0, 0, 1, 2)
some = [square(OVER.format(k), x, 0.5, x + 1, 1.5, order=0) for k, x in enumerate((0.5, 1.2, 1.9, 5))]
did(overlays=6, overlays_unknown=6)
near([at(o)[:, 2] for o in some], np.outer([2 * HAIR] * 3 + [0], np.ones(4)))

# The same when the one beside the floor only goes along at a corner.
fresh()
square("floor", 0, 0, 1, 1)
first, second = thing(OVER.format(1), [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0.5), (2, 0, 0), (2, -1, 0)], [(0, 1, 2), (1, 5, 4)], order=0), square(OVER.format(2), 1.4, -0.4, 1.8, -0.1, order=0)
told = stacked.part_all()
assert told["overlays_unknown"], told
near(at(second)[:, 2], 2 * HAIR), near(at(first)[[0, 1, 2, 4, 5], 2], 2 * HAIR)

# If only one has no order, nothing says where it belongs: neither moves, nor what lies under them. One elsewhere does.
fresh()
square("floor", -5, -5, 5, 5)
some = [square(OVER.format(k), x, 0, x + 2, 2, order=o) for k, (x, o) in enumerate(((0, 0), (0, None), (0, 1), (-4, None)))]
did(overlays=2, overlays_stuck=6, overlays_unknown=6)
near([at(o)[:, 2].max() for o in some], [0, 0, 0, 2 * HAIR])

# One that is in front already, one on the floor's other side, one that only touches: nothing to do.
fresh()
square("floor", 0, 0, 5, 5)
square(OVER.format(1), 0, 0, 2, 2, 0.002, order=0)
square(OVER.format(2), 0, 0, 2, 2, down=True, order=0)
square(OVER.format(3), 5, 0, 6, 5, order=0)
did()

# An overlay over an edge between two floors, half of it on neither: it stays in one piece, also with the one beside it.
fresh()
square("floor", 0, 0, 1, 4)
strip = thing(OVER.format(1), [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, -1), (2, 1, -1)], [(0, 1, 2), (0, 2, 3), (1, 4, 5), (1, 5, 2)], order=0)
beside = square(OVER.format(2), 0, 1, 1, 2, order=0)
did(overlays=4)
near(at(strip)[:, 2], [2 * HAIR] * 4 + [-1, -1])
near(at(beside)[:2], at(strip)[[3, 2]])

# A sign on a board that has two sides: the board's front rises, and the sign stays above it. Also far out, where the steps are larger.
for x, z in ((0, 0), (900, 300)):
    fresh()
    square("front", x, 0, x + 2, 1, z), square("back", x, 0, x + 2, 1, z, down=True)
    sign = square(OVER.format(1), x + 0.5, 0.2, x + 1.5, 0.8, z, order=0)
    did(cards=4, overlays=2)
    hair = at(bpy.data.objects["front"])[:, 2].max() - z
    assert hair > 0.9 * HAIR and at(sign)[:, 2].min() - z > 1.9 * hair

# The same sign on both sides of a board, in two objects or in one that shares its corners, cut alike or not: each goes to its own front.
for cut in ([(0, 2, 1), (0, 3, 2)], [(0, 3, 1), (1, 3, 2)]):
    corners = [(0.5, 0.2, 0), (1.5, 0.2, 0), (1.5, 0.8, 0), (0.5, 0.8, 0)]
    for together in (False, True):
        fresh()
        square("front", 0, 0, 2, 1), square("back", 0, 0, 2, 1, down=True)
        ahead = [(0, 1, 2), (0, 2, 3)]
        signs = [thing(OVER.format(1), corners, ahead + cut, order=0)] if together else [thing(OVER.format(k), corners, f, order=0) for k, f in enumerate((ahead, cut))]
        told = stacked.part_all()
        assert (told["cards"], told["overlays"], told["overlays_stuck"], told["cards_stuck"]) == (4, 4, 0, 0), told
        for o in signs:
            for f in o.data.polygons:
                near([o.data.vertices[v].co.z for v in f.vertices], 2 * HAIR * (1 if (f.index < 2 if together else o == signs[0]) else -1))

# An overlay around an edge, a surface under each half, and one more on its first half: every face rises as far as it has to, the edge stays shut.
fresh()
square("floor", 0, 0, 1, 1), thing("side", [(1, 0, 0), (1, 0, -1), (1, 1, -1), (1, 1, 0)], [(0, 1, 2), (0, 2, 3)])
under = square(OVER.format(1), 0.2, 0.2, 0.8, 0.8, order=0)
around = thing(OVER.format(2), [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (1, 0, -1), (1, 1, -1)], [(0, 1, 2), (0, 2, 3), (1, 4, 5), (1, 5, 2)], order=1)
did(overlays=6)
near(at(under)[:, 2], 2 * HAIR)
p = at(around)
assert len(p) == 6 and p[:4, 2].min() > 2.99 * HAIR and p[[1, 2, 4, 5], 0].min() > 1 + 1.99 * HAIR, p

# One that can't move, because two objects use its mesh: the board under it stays too, or it would swallow the sign.
fresh()
front, back = square("front", 0, 0, 2, 1), square("back", 0, 0, 2, 1, down=True)
sign = square(OVER.format(1), 0.5, 0.2, 1.5, 0.8, order=0)
twin = bpy.data.objects.new(OVER.format(2), sign.data)
twin.location.x = 50
bpy.context.scene.collection.objects.link(twin)
did(cards=2, cards_stuck=2, overlays_stuck=2)
near(at(front)[:, 2], 0), near(at(sign)[:, 2], 0), near(at(back)[:, 2], -HAIR)

# One that can't move and lies on another overlay: that one stays as well, or it would cover it.
fresh()
square("floor", -5, -5, 5, 5)
low, high, clear = square(OVER.format(1), 0, 0, 2, 2, order=0), square(OVER.format(2), 1, 1, 3, 3, order=1), square(OVER.format(3), -3, 0, -2, 1, order=0)
twin = bpy.data.objects.new(OVER.format(4), high.data)
twin.location.x = 50
bpy.context.scene.collection.objects.link(twin)
did(overlays=2, overlays_stuck=4)
near(at(low)[:, 2], 0), near(at(high)[:, 2], 0), near(at(clear)[:, 2], 2 * HAIR)

# Five orders, where a corner of the second is lifted more than the triangle beside it needs: each stays above what is below it.
fresh()
square("floor", -5, -5, 20, 5)
stack = [square(OVER.format(k), *where, order=k) for k, where in enumerate(((0, 0, 2, 2), (0, 0, 2, 2), (0, 0, 2, 2)))]
long = thing(OVER.format(3), [(1, 0, 0), (3, 0, 0), (3, 2, 0), (1, 2, 0), (6, 0, 0), (6, 2, 0)], [(0, 1, 2), (0, 2, 3), (1, 4, 5), (1, 5, 2)], order=3)
top = square(OVER.format(4), 4, 0.5, 5, 1.5, order=4)
did(overlays=12)
near([at(o)[:, 2].max() for o in stack], [2 * HAIR, 3 * HAIR, 4 * HAIR])
near(at(long)[:, 2], [5 * HAIR] * 4 + [2 * HAIR] * 2)
near(at(top)[:, 2], 6 * HAIR)           # its place on the long one lies between two and five

# ---- What moves or bends is left alone ----
fresh()
for k, change in enumerate((lambda o: o.keyframe_insert("location"), lambda o: o.modifiers.new("x", "ARMATURE"), lambda o: o.shape_key_add(name="x"),
                            lambda o: setattr(o, "hide_render", True), lambda o: o.constraints.new("COPY_LOCATION"))):
    square(f"front {k}", 3 * k, 0, 3 * k + 1, 1)
    change(square(f"back {k}", 3 * k, 0, 3 * k + 1, 1, down=True))
shared = square("shared", 20, 0, 21, 1)
bpy.context.scene.collection.objects.link(bpy.data.objects.new("its twin", shared.data))
bpy.data.objects["its twin"].location.x = 5
square("behind it", 20, 0, 21, 1, down=True)
did(cards=2, cards_stuck=2)              # a mesh that two objects use stays; its other side moves away from it
near(at(shared)[:, 2], 0)

# ---- The marks of a fire: each a point whose corners the playback spreads. The third touches the first two, the last is far away ----
fresh()
mark = thing("marks", [p for p in ((0, 0, 0), (1, 0, 0), (0, 1, 0), (9, 0, 0)) for _ in range(4)], [tuple(range(k, k + 4)) for k in (0, 4, 8, 12)])
corner = mark.data.attributes.new("Sprite corner", "FLOAT_VECTOR", "POINT")
corner.data.foreach_set("vector", [v for _ in range(4) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)) for v in (x, y, 0)])
ink = bpy.data.materials.new("mark")
ink["mvm_vpcf"] = f"particles/inferno_fx/{stacked.GROUND_MARK}.vpcf"
mark.data.materials.append(ink)
mark.modifiers.new("playback", "NODES")
square("floor", -20, -20, 20, 20)
square(OVER.format(1), 8.5, -0.5, 9.5, 0.5, order=0)
did(marks=4, overlays=2)
near(at(mark)[:, 2], np.repeat([2 * HAIR, 3 * HAIR, 4 * HAIR, 3 * HAIR], 4))            # the last one lies on the overlay

# ---- The order as the converter prints it ----
entry = """{{ m_nObjectID = 0 m_vTransform = [ [ 1.0, 0.0 ], ] m_skin = "" m_nObjectTypeFlags = "OBJECT_TYPE_OVERLAY" m_nOverlayRenderOrder = {1}
 m_vLightingOrigin = [ 340282346638528859811704183484516925440.0, 1.0 ] m_renderableModel = resource:"maps/x/worldnodes/{0}.vmdl" m_renderable = null }},"""
text = "m_aggregateSceneObjects = [ ] m_sceneObjects = \n[\n" + "".join(entry.format(*e) for e in (
    ("n0_lr0_c1_s_mesh_overlay1", 0), ("n0_lr0_c2_s_nv_mesh_overlay2", 2), ("n0_lr0_c3_s_mesh_wall", 1), ("n0_lr0_c4_s_mesh_overlay4", 1))) + "]\n"
assert parse_overlay_orders(text) == {"n0_lr0_c1_s_mesh_overlay1": 0, "n0_lr0_c2_s_nv_mesh_overlay2": 2, "n0_lr0_c4_s_mesh_overlay4": 1}
assert parse_overlay_orders(text + text.replace("Order = 2", "Order = 1")) == {"n0_lr0_c1_s_mesh_overlay1": 0, "n0_lr0_c4_s_mesh_overlay4": 1}

# If the orders can't be read, the grass still is.
with tempfile.TemporaryDirectory() as folder:
    for bad in ("Order = -inf", "Order = #[ 00 01 ]"):
        said = SimpleNamespace(returncode=0, stdout=text.replace("Order = 2", bad))
        with mock.patch.object(blender_take_clutter.subprocess, "run", return_value=said), mock.patch.object(blender_take_clutter, "parse_clutter", return_value=["grass"]):
            assert blender_take_clutter.read_clutter(Path("map.vpk"), Path("cli"), Path(folder) / f"{len(bad)}.json") == (["grass"], {})
for name in ("n0_lr0_c1_s_mesh_overlay1.meshset_0", "n0_lr0_c2_s_cb_nv_mesh_overlay2_nsh.meshset_0", "node000_world_lr0_c3_s_mesh_overlay3"):
    assert stacked.OVERLAY.match(name), name
assert not stacked.OVERLAY.match("n0_lr0_agg_merge_overlay_wall_0")
print("stacked: all passed")
