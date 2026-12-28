"""Parts surfaces that lie in exactly the same place.

Which of two such surfaces a ray meets is up to the graphics card, and Cycles with OptiX can miss both and show what is behind them.
doubles.py parts the two sides of a card where both are the very same triangles and have corners of their own. This does the rest, only for a
scene that is just being made, and only where it is known which of the two is in front:

- Two sides of one card: each moves a hair towards its own front. Also where the two are cut into triangles differently (a wire fence is a
  rectangle cut along the other diagonal on its back), where they are two objects (a railing's halves), or where they share their corners.
- An overlay (road marking, stain, sign) lies on what it was put on: it moves up, by more than what lies below can.
- Two overlays: the one with the higher m_nOverlayRenderOrder in the map's world node lies above. The importer reads it (blender_take_clutter).
- The marks that a fire leaves lie on the ground and what was lifted there, and on each other in the order in which the importer has them.
- A mesh that holds a triangle twice, the same way round and the same in everything a picture uses: one is enough. A shadow ray from the one can
  end at the other, which made a pipe's clip black with CUDA and not with OptiX.

Left as they are and counted: two overlays of one order or without one, because nothing in the map says which is in front; a side of a
card that would reach or pass something else in the same place or just in front of it, for the same reason; and two copies of a triangle that
differ, mostly in their place in the map's baked light. CS2's own pictures didn't show clearly enough which of those it draws.
"""

import os
import re
from concurrent.futures import ThreadPoolExecutor

import bmesh
import bpy
import numpy as np

from .early import see_through

HAIR = 2e-4         # metres that each side moves
COARSE = 16 * np.finfo(np.float32).eps      # of a coordinate: far from the middle of the map, numbers are coarser, and the step has to survive that
SAME = 2e-5         # metres: closer than this is the same place
PLACE = 0.0254 / 256        # metres: corners are put together on a grid of the map's own inches, so that none of 1/8 or 1/4 inch lies between two
ORDER = "source_overlay_order"          # what the importer writes on an overlay
OVERLAY = re.compile(r"n\w*?_lr\d+_c\d+_s_(?:[a-z]+_)*mesh_overlay\d")
GROUND_MARK = "molotov_groundfire_snapshot_child_base"          # blender_take_particles.SURFACE
EDGE = 1e-4         # metres: two that overlap by less only touch
AT_ONCE = 50_000            # triangles, or pairs of them, in one go: few enough for the processor's own memory, which is several times faster
HANDS = max(1, min(8, (os.cpu_count() or 2) - 1))           # how many threads search. numpy lets them run side by side
SIZES, ROW = (0.1, 0.4, 1.6, 6.4), 1e5          # metres: triangles are sorted by size, and in a row that is as long as any map


def step(at):
    """How far to move what is here."""
    return np.maximum(HAIR, COARSE * np.abs(at).max(-1))


def stands_still(o):
    """True for an object that neither moves nor bends, so its corners can be compared with others' and moved for good."""
    if o.type != "MESH" or o.hide_render or o.modifiers or o.constraints or o.instance_type != "NONE" or not o.data.polygons:
        return False
    if o.data.shape_keys or o.data.animation_data or o.data.library:
        return False
    while o:
        if o.animation_data or o.parent_type != "OBJECT":
            return False
        o = o.parent
    return True


def bent_normals(mesh):
    """The directions the map gives its corners, or None. Blender keeps them relative to the faces around, so they turn when a corner moves: by a
    lot in a face of a few millimetres. Sharp edges count as well, because an edge that becomes two would be smooth."""
    if not mesh.has_custom_normals and "sharp_edge" not in mesh.attributes:
        return None
    all_of_them = np.empty(3 * len(mesh.loops), np.float32)
    mesh.corner_normals.foreach_get("vector", all_of_them)
    return all_of_them.reshape(-1, 3)


def bend(mesh, normals):
    if normals is not None:
        mesh.normals_split_custom_set(normals)


class Piece:
    """An object's triangles in the world."""

    def __init__(self, o):
        m = o.data
        self.object, self.mesh, self.movable = o, m, m.users == 1
        at = np.empty(3 * len(m.vertices), np.float32)
        m.vertices.foreach_get("co", at)
        self.local = at.reshape(-1, 3)
        self.matrix = np.array(o.matrix_world)
        self.at = self.local.astype(np.float64) @ self.matrix[:3, :3].T + self.matrix[:3, 3]
        m.calc_loop_triangles()
        of, loops = np.empty(3 * len(m.loop_triangles), np.int32), np.empty(3 * len(m.loop_triangles), np.int32)
        m.loop_triangles.foreach_get("vertices", of)
        m.loop_triangles.foreach_get("loops", loops)
        turn = (0, 2, 1) if np.linalg.det(self.matrix[:3, :3]) < 0 else (0, 1, 2)          # a mirrored object's faces still face outwards
        self.of, self.loops = of.reshape(-1, 3)[:, turn], loops.reshape(-1, 3)[:, turn]
        slot = np.empty(len(m.loop_triangles), np.int32)
        m.loop_triangles.foreach_get("material_index", slot)
        self.ink = np.array([ink_of(s.material) for s in o.material_slots] or [0], np.int64)[np.minimum(slot, max(len(o.material_slots) - 1, 0))]
        self.low, self.high = self.at.min(0), self.at.max(0)
        self.overlay, self.order = bool(OVERLAY.match(o.name)), o.get(ORDER)

    def move_corners(self, loops, part, by):
        """Move faces' corners. `part`: corners of one vertex with different numbers here go different ways, so the vertex becomes several."""
        m = self.mesh
        of = np.empty(len(m.loops), np.int32)
        m.loops.foreach_get("vertex_index", of)
        parts, shift = np.full(len(of), -1), np.zeros((len(of), 3))
        parts[loops], shift[loops] = part, by
        touched = np.zeros(len(m.vertices), bool)
        touched[of[loops]] = True
        mine = np.flatnonzero(touched[of])
        kinds, first, which = np.unique(np.stack([of[mine], parts[mine]], 1), axis=0, return_index=True, return_inverse=True)
        whose, by = kinds[:, 0], shift[mine[first]]
        extra = np.r_[False, whose[1:] == whose[:-1]]           # what doesn't move comes first and keeps the vertex
        now = np.where(extra, len(m.vertices) + np.cumsum(extra) - 1, whose)
        back = np.linalg.inv(self.matrix[:3, :3])
        new, bent = (self.local[whose] + by @ back.T).astype(np.float32), bent_normals(m)
        if extra.any():
            count, more = len(m.vertices), int(extra.sum())
            m.vertices.add(more)
            for a in m.attributes:
                if a.domain == "POINT" and a.name != "position":
                    copy_values(a, count, whose[extra])
            of[mine] = now[which.reshape(-1)]
            m.loops.foreach_set("vertex_index", of)
            self.local = np.concatenate([self.local, np.zeros((more, 3), np.float32)])
        self.local[now] = new
        m.vertices.foreach_set("co", self.local.ravel())
        m.update(calc_edges=bool(extra.any()))
        bend(m, bent)
        return int(extra.sum())


def ink_of(material):
    """The same number for all copies of one of the game's materials: the importer gives a piece that takes its light from the ground a copy of its
    own (`separate_prop_lighting`), so the two sides of a railing can have different ones."""
    return hash((material.get("vmat") or {}).get("Name") or material) if material else 0


def kind_of(attribute):
    return next((k for k in ("value", "vector", "color") if k in attribute.data[0].bl_rna.properties), None)


def values_of(attribute):
    """An attribute's numbers, a row for each thing. None for text."""
    kind = kind_of(attribute)
    one = getattr(attribute.data[0], kind) if kind else ""
    if isinstance(one, (str, bytes)):
        return None
    values = np.empty((len(attribute.data), np.size(one)), {bool: bool, int: np.int32}.get(type(one), np.float32))
    flat = values.ravel()
    attribute.data.foreach_get(kind, flat)
    return flat.reshape(values.shape)


def copy_values(attribute, count, source):
    """Give the vertices from `count` on what the vertices `source` have."""
    values = values_of(attribute)
    if values is not None:
        values[count:] = values[source]
        attribute.data.foreach_set(kind_of(attribute), values.ravel())


def normals(corners):
    """Each triangle's direction. One without a surface has none: nothing is ever parallel to it."""
    n = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    size = np.linalg.norm(n, axis=1)
    return np.where(size[:, None] > 1e-10, n / np.maximum(size, 1e-30)[:, None], 0)


def numbered(points):
    """One number for each place, to about a tenth of a millimetre."""
    x, y, z = np.rint(points / PLACE).astype(np.int64).T
    _, xy = np.unique((x << 32) + y, return_inverse=True)
    _, place = np.unique((xy.reshape(-1).astype(np.int64) << 32) + z, return_inverse=True)
    return place.reshape(-1)


def side_by_side(work, things):
    """[work(x) for x in things], by several threads."""
    if len(things) < 2 or HANDS < 2:
        return [work(x) for x in things]
    with ThreadPoolExecutor(HANDS) as hands:
        return list(hands.map(work, things))


def pieces_of(numbers):
    return np.array_split(numbers, len(numbers) // AT_ONCE + 1)


def runs(count):
    """0, 1, 2 … for each count, one after the other."""
    return np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)


def overlap(a, b, na, nb, apart=SAME):
    """For pairs of parallel triangles: do they lie in one place (or up to `apart`), and one on the other? Edges that only touch don't count."""
    far = np.maximum(apart, COARSE * np.abs(a).max((1, 2)))
    # The smaller one lies in the other's plane, and its corners say so best.
    off = np.minimum(np.abs(np.einsum("nck,nk->nc", a - b[:, :1], nb)).max(1), np.abs(np.einsum("nck,nk->nc", b - a[:, :1], na)).max(1))
    k = np.flatnonzero(off <= far)
    for first, second, normal in ((a, b, na), (b, a, nb)):
        for c in range(3):          # apart if all of one is on the outer side of an edge of the other
            one, two = first[k], second[k]
            out = np.cross(one[:, (c + 1) % 3] - one[:, c], normal[k])
            out /= np.maximum(np.linalg.norm(out, axis=1), 1e-30)[:, None]
            k = k[np.einsum("nck,nk->nc", two - one[:, c][:, None], out).min(1) <= -EDGE]
    yes = np.zeros(len(a), bool)
    yes[k] = True
    return yes


def boxes(triangles):
    return triangles.min(1), triangles.max(1)


def lying(upper, lower, upper_boxes=None, lower_boxes=None):
    """Which triangles of one lie in the same place as which of the other and face the same way: two lists of numbers.
    The boxes around their triangles can be given, for one that is asked about again and again."""
    ours, theirs = upper_boxes or boxes(upper), lower_boxes or boxes(lower)
    near = lambda a, b: np.flatnonzero((a[0] <= b[1].max(0) + SAME).all(1) & (a[1] >= b[0].min(0) - SAME).all(1))
    found = [(np.empty(0, int), np.empty(0, int))]
    those = near(theirs, ours)
    these = near(ours, (theirs[0][those], theirs[1][those])) if len(those) else those
    if len(these):
        b = lower[those]
        nb = normals(b)
        low, high = theirs[0][those], theirs[1][those]
        for k in range(0, len(these), 64):
            a = upper[these[k:k + 64]]
            na = normals(a)
            i, j = np.nonzero(na @ nb.T > 0.9999)
            close = np.maximum(SAME, COARSE * np.abs(a).max((1, 2)))[i] + 1e-3
            near = (ours[0][these[k + i]] <= high[j] + close[:, None]).all(1) & (ours[1][these[k + i]] >= low[j] - close[:, None]).all(1)
            i, j = i[near], j[near]
            yes = overlap(a[i], b[j], na[i], nb[j])
            found.append((these[k + i[yes]], those[j[yes]]))
    return tuple(np.concatenate(f) for f in zip(*found))


def meeting(at, normal, kind, first, second, apart=None):
    """Which of the triangles `first` lie in the same place as which of `second`, whichever way they face: two lists of numbers. Only those of one
    `kind`. With `apart`, only others that face the same way, and they may be that far in front or behind instead of in the same place.
    Small ones can be missed far from the middle: slivers, and with `apart` others of up to some ten centimetres that are a little tilted."""
    either = apart is None
    apart = np.full(len(at), SAME) if either else np.maximum(apart, SAME)
    _, sort = np.unique(kind, return_inverse=True)
    sort = sort.reshape(-1).astype(np.int64) << 39

    def drawers(use):
        """Every triangle goes into a drawer by its plane, and into the next one as well where its numbers are too coarse to say which: `next_`
        has a bit for each of the four numbers that is the higher one of two. What stands square to the map, most of it, is in 8 drawers or 16."""
        ahead = np.sign(normal[use] @ (0.5377, 0.7193, 0.4398))          # the two sides of a plane have opposite signs
        use, ahead = use[ahead != 0], ahead[ahead != 0]
        corners, plane = at[use], normal[use] * ahead[:, None]
        middle, noise = corners.mean(1), 2 * np.finfo(np.float32).eps * np.abs(corners).max((1, 2))
        longest = np.linalg.norm(corners - np.roll(corners, -1, 1), axis=2).max(1)
        height = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1) / longest
        tilt = np.minimum(2 * noise / height, 0.02)
        value = np.c_[plane * 20, np.einsum("nk,nk->n", plane, middle) * 50]
        give = np.c_[np.repeat(20 * tilt[:, None], 3, 1), np.minimum(50 * (tilt * np.linalg.norm(middle, axis=1) + noise + apart[use]), 0.45)]
        lowest, highest = np.floor(value - give).astype(np.int64), np.floor(value + give).astype(np.int64)
        whose, key, next_ = [], [], []
        for corner in np.ndindex(2, 2, 2, 2):
            there = np.flatnonzero((highest > lowest)[:, np.flatnonzero(corner)].all(1))
            n = lowest[there] + corner
            whose.append(use[there])
            next_.append(np.full(len(there), int(np.dot(corner, (1, 2, 4, 8))), np.uint8))
            key.append(sort[use[there]] + ((((n[:, 0] + 32 << 6) + n[:, 1] + 32 << 6) + n[:, 2] + 32) << 21) + np.clip(n[:, 3] + (1 << 20), 0, (1 << 21) - 1))
        return np.concatenate(whose), np.concatenate(key), np.concatenate(next_)

    whose, key, next_ = (np.concatenate(x) for x in zip(*side_by_side(drawers, pieces_of(np.flatnonzero(first | second)))))
    # Most drawers hold only one of the two sorts, and nothing has to be looked for there. (Two drawers can share a mark; then one too many stays.)
    marks = 1 << 22 if len(key) > 100_000 else 1 << 16
    mark = (key ^ key >> 20 ^ key >> 41) & marks - 1
    both = np.ones(marks, bool)
    for those in (first, second):
        has = np.zeros(marks, bool)
        has[mark[those[whose]]] = True
        both &= has
    keep = both[mark]
    whose, key, next_ = whose[keep], key[keep], next_[keep]
    order = np.argsort(key)
    whose, key, next_ = whose[order], key[order], next_[order]
    # Two that share several drawers are compared in the first of them only: there, no number is the higher one for both.
    begins = np.r_[True, key[1:] != key[:-1]][:len(key)]
    if len(key):
        keep = np.repeat(np.bitwise_and.reduceat(next_, np.flatnonzero(begins)) == 0, np.diff(np.r_[np.flatnonzero(begins), len(key)]))
        whose, key, next_, begins = whose[keep], key[keep], next_[keep], begins[keep]
    drawer = np.cumsum(begins)
    # In a drawer the second ones lie in a row by where they begin, those of about one size together, so that few are looked at in vain.

    def lie(these):
        """Where the triangles lie, along their drawer and across it."""
        k, t = key[these], whose[these]
        n = np.abs(np.stack([k >> 33, k >> 27, k >> 21], 1) % 64 - 31.5)
        along = n.argmin(1)         # a direction in which the drawer's plane is long, the same for all in it
        other = (along + 1 + (n.argmax(1) == (along + 1) % 3)) % 3
        c, k, far = at[t], np.arange(len(t)), apart[t]
        one, two = c[k, :, along], c[k, :, other]
        return (np.clip(one.min(1) - far, -ROW / 8, ROW / 8), np.clip(one.max(1) + far, -ROW / 8, ROW / 8), two.min(1) - far, two.max(1) + far)

    begin, end, lower, upper = (np.concatenate(x) for x in zip(*side_by_side(lie, pieces_of(np.arange(len(key))))))
    size = np.searchsorted(SIZES, end - begin)
    row = np.flatnonzero(second[whose])
    spot = (drawer[row] * (len(SIZES) + 1) + size[row]) * ROW + begin[row]
    order = np.argsort(spot, kind="stable")
    row, spot = row[order], spot[order]
    ask = np.flatnonzero(first[whose] & (np.bincount(drawer, second[whose])[drawer] > 0)) if len(whose) else whose

    def compare(these):
        found = [(np.empty(0, int), np.empty(0, int))]
        for k, wide in enumerate((*SIZES, ROW / 4)):
            of = (drawer[these] * (len(SIZES) + 1) + k) * ROW
            start = np.searchsorted(spot, of + begin[these] - wide - 1e-3)
            each = np.searchsorted(spot, of + end[these] + 1e-3, "right") - start
            some = np.flatnonzero(each)
            for some in np.split(some, np.flatnonzero(np.diff(np.cumsum(each[some]) // AT_ONCE)) + 1):
                i, j = np.repeat(these[some], each[some]), row[np.repeat(start[some], each[some]) + runs(each[some])]
                near = next_[i] & next_[j] == 0
                i, j = i[near], j[near]
                near = (lower[i] <= upper[j]) & (upper[i] >= lower[j])
                i, j = whose[i[near]], whose[j[near]]
                near = np.einsum("nk,nk->n", normal[i], normal[j])
                near = np.abs(near) > 0.9999 if either else (near > 0.9999) & (i != j)
                i, j = i[near], j[near]
                a, b = at[i], at[j]
                far, away = (np.maximum(apart[k], COARSE * np.abs(c).max((1, 2)))[:, None] for k, c in ((i, a), (j, b)))      # what `overlap` allows
                near = (a.min(1) - far <= b.max(1) + away).all(1) & (a.max(1) + far >= b.min(1) - away).all(1)
                i, j = i[near], j[near]
                yes = overlap(a[near], b[near], normal[i], normal[j], apart[i])
                found.append((i[yes], j[yes]))
        return tuple(np.concatenate(f) for f in zip(*found))

    return tuple(np.concatenate(f) for f in zip(*side_by_side(compare, pieces_of(ask))))


def two_sided(at, normal, ink):
    """The triangles that have the back of another one of the same material of the game in the same place, all of one or a part."""
    ahead = normal @ (0.5377, 0.7193, 0.4398)
    found = np.zeros(len(at), bool)
    for those in meeting(at, normal, ink, ahead > 0, ahead < 0):
        found[those] = True
    return found


def joined(a, b, count):
    """Things joined in pairs: the lowest number of each one's group."""
    group = np.arange(count)
    while len(a):
        lowest = np.minimum(group[a], group[b])
        before = group.copy()
        np.minimum.at(group, a, lowest)
        np.minimum.at(group, b, lowest)
        group = group[group]
        if (group == before).all():
            break
    return group


def kept_together(spot, facing, corners):
    """Which corners of these triangles have to move as one: a number for each corner, the same in a group. `spot`: the number of each corner's place.

    Faces that share an edge stay together there, in one object or in two, so nothing opens between neighbours. Where several meet at an edge
    it's the first one in front of a face, turning around the edge: the two bound the same space. A card's own back is the last, and no neighbour."""
    count, places = len(spot), int(spot.max()) + 1
    face, side = np.repeat(np.arange(count), 3), np.tile(np.arange(3), count)
    a, b = spot.ravel(), np.roll(spot, -1, 1).ravel()
    key, back = a * places + b, b * places + a
    order = np.argsort(key, kind="stable")
    first, last = np.searchsorted(key[order], back, "left"), np.searchsorted(key[order], back, "right")
    e = np.repeat(np.arange(len(key)), last - first)
    f = order[np.repeat(first, last - first) + runs(last - first)]
    along = (np.roll(corners, -1, 1) - corners).reshape(-1, 3)
    inward = np.cross(facing[face], along / np.maximum(np.linalg.norm(along, axis=1), 1e-30)[:, None])
    turn = np.arctan2(np.einsum("nk,nk->n", inward[f], facing[face[e]]), np.einsum("nk,nk->n", inward[f], inward[e])) % (2 * np.pi)
    turn[turn < 0.01] = 2 * np.pi
    nearest = np.full(len(key), np.inf)
    np.minimum.at(nearest, e, turn)
    keep = (turn < 2 * np.pi - 0.01) & (turn < nearest[e] + 0.001)
    e, f = e[keep], f[keep]
    corner = lambda edge, end: face[edge] * 3 + (side[edge] + end) % 3
    return joined(np.r_[corner(e, 0), corner(e, 1)], np.r_[corner(f, 1), corner(f, 0)], 3 * count)


def overtakes(at, normal, i, j, up):
    """For pairs of parallel triangles that lie on each other: does i, by going up as far as `up` says at each corner, come in front of j, or into
    its place, or out of the place they share, although it wasn't in front before?"""
    size = np.linalg.norm(np.cross(at[:, 1] - at[:, 0], at[:, 2] - at[:, 0]), axis=1)
    small = np.where(size[i] <= size[j], i, j)
    large = i + j - small
    # How far j is in front, and how far both go up at the smaller one's corners.
    gap = np.einsum("nk,nk->n", at[small].mean(1) - at[large, 0], normal[large]) * np.where(small == j, 1, -1)
    one, two = at[large, 1] - at[large, 0], at[large, 2] - at[large, 0]
    q = at[small] - at[large, 0][:, None]
    a, b, c = (np.einsum("nk,nk->n", x, y) for x, y in ((one, one), (one, two), (two, two)))
    x, y = np.einsum("nck,nk->nc", q, one), np.einsum("nck,nk->nc", q, two)
    whole = np.maximum(a * c - b * b, 1e-30)[:, None]
    v, w = (c[:, None] * x - b[:, None] * y) / whole, (a[:, None] * y - b[:, None] * x) / whole
    part = np.maximum(np.stack([1 - v - w, v, w], 2), 0)            # a corner outside the larger one counts at its edge
    of_large = np.einsum("nck,nk->nc", part / part.sum(2, keepdims=True), up[large])
    more = (up[small] - of_large) * np.where(small == i, 1, -1)[:, None]
    same = np.maximum(SAME, COARSE * np.abs(at[i]).max((1, 2)))
    return (gap > -same) & (more.max(1) > np.where(gap <= same, HAIR / 10, gap - same))


def move_groups(pieces, start, around, by, going):
    """Move the corners of the triangles `around` that are `going`; the triangles of a piece begin at `start`. Returns how many corners became two."""
    split, ends = 0, np.searchsorted(around, [*start, np.inf])          # `around` goes up, so a piece's triangles are side by side in it
    for i, (a, b) in enumerate(zip(ends, ends[1:])):
        here = going[0][3 * a:3 * b]
        if here.any():
            loops = pieces[i].loops[around[a:b] - start[i]].ravel()
            split += pieces[i].move_corners(loops[here], going[1][3 * a:3 * b][here], by[3 * a:3 * b][here])
    return split


def cards(pieces, still=np.empty((0, 3, 3))):
    """Part the two sides of cards. `still`: the corners of triangles that stay where they are and have to stay in front. Returns how many triangles
    moved, how many didn't, and how many corners were made two."""
    if not pieces:
        return 0, 0, 0
    whose = np.repeat(np.arange(len(pieces)), [len(p.of) for p in pieces])
    at = np.concatenate([p.at[p.of] for p in pieces])
    normal = normals(at)
    pair = two_sided(at, normal, np.concatenate([p.ink for p in pieces]))
    if not pair.any():
        return 0, 0, 0
    place = numbered(at.reshape(-1, 3)).reshape(-1, 3)
    near = np.zeros(place.max() + 1, bool)
    near[place[pair]] = True
    around = np.flatnonzero(near[place].any(1))         # everything that has a corner where one moves
    spot, facing, moves = place[around], normal[around], pair[around]
    corners = at[around]
    group = kept_together(spot, facing, corners)
    # Each group goes the way its cards face. One in which that isn't forward for all of them, or with a corner that can't move, stays.
    way = np.zeros((len(group), 3))
    np.add.at(way, group[np.repeat(moves, 3)], np.repeat(facing[moves], 3, 0))
    long = np.linalg.norm(way, axis=1)
    way /= np.maximum(long, 1e-30)[:, None]
    forward = np.full(len(group), np.inf)
    np.minimum.at(forward, group[np.repeat(moves, 3)], np.einsum("nk,nk->n", way[group], np.repeat(facing, 3, 0))[np.repeat(moves, 3)])
    stays = ~((forward > 0.2) & (forward < np.inf))
    stays[group[np.repeat(~np.array([p.movable for p in pieces])[whose[around]], 3)]] = True
    by = way[group] * step(corners.reshape(-1, 3))[:, None]
    # Something else in the same place or a hair in front that faces the same way, a poster on a board: which of the two is in front isn't known, or
    # it is the other, so what would pass it stays, and what would sink behind it. One that faces the other
    # way is no question: from each side its own front is seen.
    every, facing_all = np.concatenate([at, still]), np.concatenate([normal, normals(still)])
    number = np.full(len(every), -1)
    number[around] = np.arange(len(around))
    up = np.zeros((len(every), 3))
    ahead = np.einsum("nk,nk->n", by, np.repeat(facing, 3, 0))
    up[around] = np.where(stays[group], 0, ahead).reshape(-1, 3)
    i, j = meeting(every, facing_all, np.zeros(len(every), int), np.abs(up).max(1) > HAIR / 10, np.ones(len(every), bool),
                   2 * step(every).max(1) + np.maximum(SAME, COARSE * np.abs(every).max((1, 2))))          # one can go up and the other down
    i, j = np.r_[i, j], np.r_[j, i]
    while (passes := overtakes(every, facing_all, i, j, up)).any():
        for those, wrong in ((i[passes], up > 0), (j[passes], up < 0)):
            stays[group.reshape(-1, 3)[number[those]][wrong[those]]] = True
        up[around] = np.where(stays[group], 0, ahead).reshape(-1, 3)
    going = ~stays[group]
    split = move_groups(pieces, np.cumsum([0, *(len(p.of) for p in pieces[:-1])]), around, by, (going, group))
    stuck = ~going.reshape(-1, 3).any(1) & moves
    return int(moves.sum() - stuck.sum()), int(stuck.sum()), split


def overlays(pieces):
    """Lift overlays off what they lie on, further than cards() can move that afterwards. Returns how many triangles were lifted, how many couldn't
    be, how many share their place with an overlay where the order isn't known, for each overlay that moved its box and how high it went, and the
    corners of all overlay triangles that weren't lifted."""
    flat = sorted((p for p in pieces if p.overlay), key=lambda p: (p.order or 0, p.order is None))          # the lower ones first
    others = flat + [p for p in pieces if not p.overlay]
    if not flat:
        return 0, 0, 0, [], np.empty((0, 3, 3))
    low, high = np.array([q.low for q in others]), np.array([q.high for q in others])
    start = np.cumsum([0, *(len(p.of) for p in flat)])
    at = np.concatenate([p.at[p.of] for p in flat])
    normal, one = normals(at), step(at).max(1)
    ground, unsure, alone, on, under = np.zeros(len(at)), np.zeros(len(at), bool), np.zeros(len(at), bool), [np.empty(0, int)], [np.empty(0, int)]
    corners = {}         # of the pieces that lie near an overlay: many do near several

    def of(q):
        if id(q) not in corners:
            at_ = q.at[q.of]
            corners[id(q)] = at_, boxes(at_)
        return corners[id(q)]

    for p, s in zip(flat, start):
        mine, box = of(p)
        for k in np.flatnonzero((low <= p.high + SAME).all(1) & (high >= p.low - SAME).all(1)):
            q = others[k]
            if q is p or q.overlay and None not in (p.order, q.order) and q.order > p.order:
                continue
            theirs, their_box = of(q)
            i, j = lying(mine, theirs, box, their_box)
            if not q.overlay:
                np.maximum.at(ground, s + i, one[s + i] + step(theirs[j]).max(1))
            elif None in (p.order, q.order) or q.order == p.order:
                unsure[s + i] = True
                alone[s + i] |= p.order != q.order          # one of them has no order: neither may move
            else:
                on.append(s + i)
                under.append(start[k] + j)
    on, under = np.concatenate(on), np.concatenate(under)
    ends = [0, *(k for k in range(1, len(flat)) if flat[k].order != flat[k - 1].order), len(flat)]
    layers = [slice(start[a], start[b]) for a, b in zip(ends, ends[1:])]
    held = alone | np.repeat([not p.movable for p in flat], np.diff(start))
    while True:
        up, need, moves = np.zeros((len(at), 3)), ground.copy(), []
        for layer in layers:
            here = (on >= layer.start) & (on < layer.stop)
            np.maximum.at(need, on[here], one[on[here]] + np.maximum(up[under[here]].max(1), 0))           # it has to pass the highest corner
            if need[layer].any():
                need[layer], up[layer], move = lift(at[layer], normal[layer], need[layer], held[layer])
                moves.append((layer.start + move[0], *move[1:]))
        fully = (need > 0) & (up.min(1) > 0.99 * need)
        covers = ~fully[on] & (up[under].max(1) > 0) & ~held[under]         # what lies under one that can't rise stays too, or it would cover it
        if not covers.any():
            break
        held[under[covers]] = True
    for around, by, going in moves:
        move_groups(flat, start[:-1], around, by, going)
    height = np.maximum(up.max(1), 0)
    went = [(p.low, p.high, height[a:b].max()) for p, a, b in zip(flat, start, start[1:]) if height[a:b].any()]
    return int(fully.sum()), int((need > 0).sum() - fully.sum()), int(unsure.sum()), went, at[~fully]


def lift(at, normal, need, held):
    """How to lift overlays of one order, each triangle by what it `need`s. Those that are `held` can't move. Returns what each needs in the end, how
    far it goes up at its corners, and what move_groups() has to move."""
    # Two of one order in one place rise together, also where only one of them lies on something, or it would come in front of the other.
    all_ = np.ones(len(at), bool)
    i, j = meeting(at, normal, np.zeros(len(at), int), all_, all_, np.zeros(len(at)))
    tied, most = joined(i, j, len(at)), np.zeros(len(at))
    np.maximum.at(most, tied, need)
    need = most[tied]
    place = numbered(at.reshape(-1, 3)).reshape(-1, 3)
    near = np.zeros(place.max() + 1, bool)
    near[place[need > 0]] = True
    while not near[place[j[near[place[i]].any(1)]]].all():          # and what only goes along at a corner takes along what shares its place
        near[place[j[near[place[i]].any(1)]]] = True
    along = near[place[i]].any(1) & near[place[j]].any(1)
    i, j, around = i[along], j[along], np.flatnonzero(near[place].any(1))
    facing, needs = np.repeat(normal[around], 3, 0), np.repeat(need[around], 3)
    group = kept_together(place[around], normal[around], at[around])
    # So do those that share a corner and face the same way.
    by_place = np.argsort(place[around].ravel(), kind="stable")
    _, first, each = np.unique(place[around].ravel()[by_place], return_index=True, return_counts=True)
    each, first = np.repeat(each, each), np.repeat(first, each)
    a, b = np.repeat(by_place, each), by_place[np.repeat(first, each) + runs(each)]
    level = np.einsum("nk,nk->n", facing[a], facing[b]) > 0.9999
    number = np.zeros(len(at), int)
    number[around] = 3 * np.arange(len(around))
    corners = (number[i][:, None] + (0, 1, 2)).ravel()
    group = joined(np.r_[np.arange(len(group)), a[level], corners], np.r_[group, b[level], np.repeat(number[j], 3)], len(group))
    # Each group goes the way its faces look, so far that every one of them rises enough. Where they look too far apart for that, it stays.
    on = np.flatnonzero(needs)
    way, forward, far = np.zeros((len(group), 3)), np.full(len(group), np.inf), np.zeros(len(group))
    np.add.at(way, group[on], facing[on])
    way /= np.maximum(np.linalg.norm(way, axis=1), 1e-30)[:, None]
    along = np.einsum("nk,nk->n", way[group], facing)
    np.minimum.at(forward, group[on], along[on])
    np.maximum.at(far, group[on], needs[on] / np.maximum(along[on], 0.3))
    stays = ~((forward > 0.3) & (forward < np.inf))
    stays[group[np.repeat(held[around], 3)]] = True
    going, up = ~stays[group], np.zeros((len(at), 3))
    up[around] = np.where(going, along * far[group], 0).reshape(-1, 3)
    return need, up, (around, way[group] * far[group][:, None], (going, group))


def solid(material):
    """Nothing shows through it, so a second one in the same place adds nothing. The same glass twice is darker than once, and so is what is laid
    over the picture below by adding or multiplying. False too where the map doesn't say."""
    vmat = (material.get("vmat") if material else None) or {}
    shader = vmat.get("ShaderName") or ""
    if not shader or see_through(material) or "mvm_overlay_blend" in material or (vmat.get("IntParams") or {}).get("F_BLEND_MODE"):
        return False
    return not any(word in shader for word in ("overlay", "decal", "water"))


def same_twice(p):
    """The triangles that a mesh holds twice, the same way round: two lists of numbers, the earlier one of each pair first."""
    place = numbered(p.at)[p.of]
    count = place.max() + 1
    start = (place.argmin(1)[:, None] + np.arange(3)) % 3           # from each one's lowest corner on
    a, b, c = np.take_along_axis(place, start, 1).T
    _, ab = np.unique(a * count + b, return_inverse=True)
    key = ab.reshape(-1) * count + c
    order = np.argsort(key, kind="stable")
    order = order[((a != b) & (b != c) & (a != c))[order]]
    again = np.flatnonzero(key[order][1:] == key[order][:-1])
    return order[again], order[again + 1], start


def equal(mesh, loops, faces, one, two, start):
    """For pairs of triangles: is everything the same that they carry themselves or at their corners?"""
    a, b = (np.take_along_axis(loops[k], start[k], 1) for k in (one, two))
    of = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", of)
    normal = np.empty(3 * len(of), np.float32)
    mesh.corner_normals.foreach_get("vector", normal)
    normal = normal.reshape(-1, 3)
    yes = np.abs(normal[a] - normal[b]).max((1, 2)) < 1e-3
    for x in mesh.attributes:
        if x.name.startswith(".") or x.name in ("custom_normal", "sharp_edge") or x.domain not in ("POINT", "CORNER", "FACE") or not len(x.data):
            continue
        values = values_of(x)
        if values is None:
            return np.zeros(len(one), bool)
        i, j = (faces[one][:, None], faces[two][:, None]) if x.domain == "FACE" else (a, b) if x.domain == "CORNER" else (of[a], of[b])
        yes &= np.abs(values[i].astype(np.float64) - values[j]).max((1, 2)) < 1e-5
    return yes


def copies(pieces):
    """Drop the second of two equal triangles. Returns how many went, and how many stay because they differ or something shows through."""
    gone, stay = 0, 0
    for p in pieces:
        one, two, start = same_twice(p)
        if not len(one) or not p.movable:
            stay += len(one)
            continue
        m = p.mesh
        faces = np.empty(len(m.loop_triangles), np.int32)
        m.loop_triangles.foreach_get("polygon_index", faces)
        clear = np.array([solid(s.material) for s in p.object.material_slots] or [False])
        slot = np.empty(len(m.polygons), np.int32)
        m.polygons.foreach_get("material_index", slot)
        whole = np.bincount(faces, minlength=len(m.polygons)) == 1          # not a part of a larger face
        go = equal(m, p.loops, faces, one, two, start) & clear[np.minimum(slot[faces[two]], len(clear) - 1)] & whole[faces[one]] & whole[faces[two]]
        gone, stay = gone + int(go.sum()), stay + int((~go).sum())
        if not go.any():
            continue
        drop = np.zeros(len(m.polygons), bool)
        drop[faces[two[go]]] = True
        size = np.empty(len(m.polygons), np.int32)
        m.polygons.foreach_get("loop_total", size)
        bent = bent_normals(m)
        b = bmesh.new()
        b.from_mesh(m)
        b.faces.ensure_lookup_table()
        bmesh.ops.delete(b, geom=[b.faces[k] for k in np.flatnonzero(drop)], context="FACES")
        b.to_mesh(m)
        b.free()
        bend(m, None if bent is None else bent[~np.repeat(drop, size)])
        m.update()
        p.__init__(p.object)
    return gone, stay


def ground_marks(went):
    """The marks of a fire lie on the ground, one for each spot that burns, and the importer puts them exactly there and in each other's place. Lift
    each above the ground, the overlays that were lifted there (`went`, from overlays()) and the earlier marks it can touch.
    Returns how many marks."""
    done = 0
    for m in bpy.data.meshes:
        if m.library or not any(GROUND_MARK in (x.get("mvm_vpcf") or "") for x in m.materials if x):
            continue
        users = [o for o in bpy.data.objects if o.data == m]
        if len(users) != 1 or not m.polygons:
            continue
        matrix = np.array(users[0].matrix_world)
        turn = matrix[:3, :3]
        at = np.empty(3 * len(m.vertices), np.float32)
        m.vertices.foreach_get("co", at)
        at = at.reshape(-1, 3)
        corner = m.attributes.get("Sprite corner")          # a mark lies there as a single point; this is where its corners go when it's drawn
        wide = np.linalg.norm(values_of(corner), axis=1) if corner else np.zeros(len(at))
        up = np.zeros(len(at))
        seen = []
        for f in m.polygons:
            of = list(f.vertices)
            c = turn @ at[of].mean(0) + matrix[:3, 3]
            far = max(wide[of].max(), np.linalg.norm((at[of] - at[of].mean(0)) @ turn.T, axis=1).max())
            reach = (far, far, 1e-3)
            below = [h for low, high, h in went if (low <= c + reach).all() and (high >= c - reach).all()]
            below += [h for d, r, h in seen if abs(d[2] - c[2]) < 1e-3 and np.hypot(*(d - c)[:2]) < far + r]
            hair = step(np.abs(c) + far)
            seen.append((c, far, max(below, default=hair) + hair))
            up[of] = seen[-1][2]
        m.vertices.foreach_set("co", (at + np.outer(up, np.linalg.inv(turn) @ (0, 0, 1))).astype(np.float32).ravel())
        m.update()
        done += len(m.polygons)
    return done


def part_all():
    """Part what lies in the same place, in the open scene. Returns what it did and what it left alone, in triangles."""
    bpy.context.view_layer.update()
    pieces = [Piece(o) for o in bpy.context.scene.objects if stands_still(o)]
    dropped, differ = copies(pieces)
    lifted, flat, unknown, went, still = overlays(pieces)           # before the cards: it has to see what still lies in the same place
    moved, stuck, split = cards([p for p in pieces if not p.overlay], still)
    return {"copies": dropped, "copies_differ": differ, "cards": moved, "cards_stuck": stuck, "corners_split": split, "overlays": lifted,
            "overlays_stuck": flat, "overlays_unknown": unknown, "marks": ground_marks(went)}
