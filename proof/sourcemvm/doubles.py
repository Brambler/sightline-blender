"""Parts faces that lie exactly on top of each other, back to back.

CS2 draws a blade of grass or a wire fence as two cards in one place, one for each side, and leaves out the one seen from
behind. A ray that meets the wrong card first has to find the right one at the very same distance. Some graphics cards do
and some don't, so grass came out thin on one computer and full on another. Each card moves a hair towards its own front.
"""

import bpy
import numpy as np

HAIR = 1e-3         # of the face's own size: half a millimetre for a blade of half a metre


def part(mesh):
    """Move the mesh's back-to-back triangles apart. Returns how many there were, and how many couldn't move."""
    count = len(mesh.polygons)
    if not count or len(mesh.loops) != 3 * count or mesh.shape_keys:
        return 0, 0
    at = np.empty(3 * len(mesh.vertices), np.float32)
    mesh.vertices.foreach_get("co", at)
    at = at.reshape(-1, 3)
    corners = np.empty(3 * count, np.int32)
    mesh.loops.foreach_get("vertex_index", corners)
    corners = corners.reshape(-1, 3)
    _, place = np.unique(at, axis=0, return_inverse=True)       # one number per position
    of = place.reshape(-1)[corners]
    turn = of.argmin(1)[:, None]                                # start each triangle at its lowest corner
    of = np.take_along_axis(of, (turn + np.arange(3)) % 3, 1)
    flipped = of[:, [0, 2, 1]]
    kinds, which = np.unique(np.concatenate([of, flipped]), axis=0, return_inverse=True)
    which = which.reshape(-1)
    present = np.zeros(len(kinds), bool)
    present[which[:count]] = True
    flat = (of[:, 0] == of[:, 1]) | (of[:, 1] == of[:, 2]) | (of[:, 0] == of[:, 2])
    pair = np.flatnonzero(present[which[count:]] & ~flat)
    if not len(pair):
        return 0, 0
    own = corners[pair]
    a, b, c = (at[own[:, i]].astype(np.float64) for i in range(3))
    normal = np.cross(b - a, c - a)
    area = np.linalg.norm(normal, axis=1, keepdims=True)
    normal /= np.maximum(area, 1e-30)
    # Far from the mesh's origin numbers are coarser; the step has to survive that.
    step = np.maximum(HAIR * np.sqrt(area[:, 0]), 16 * np.finfo(np.float32).eps * np.abs(at[own]).max((1, 2)))
    way, size = np.zeros(at.shape), np.zeros(len(at))
    for i in range(3):
        np.add.at(way, own[:, i], normal)
        np.maximum.at(size, own[:, i], step)
    long = np.linalg.norm(way, axis=1)
    stuck = int((long[own] < 0.1).any(1).sum())                 # both cards share the corner
    moves = long >= 0.1
    at[moves] += (way[moves] / long[moves, None] * size[moves, None]).astype(np.float32)
    mesh.vertices.foreach_set("co", at.ravel())
    mesh.update()
    return len(pair), stuck


def part_all():
    found = [part(m) for m in bpy.data.meshes if m.library is None]
    return sum(f[0] for f in found), sum(f[1] for f in found)
