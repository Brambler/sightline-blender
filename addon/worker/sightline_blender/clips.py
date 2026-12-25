"""Reads the movement clips in the player models Sightline exports (glTF binary), with numpy alone."""

import json
import struct

import numpy as np

from .coords import GLTF_TO_SOURCE, UNIT

TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def quat_matrix(q):
    """(..., 4) x y z w to (..., 3, 3)."""
    q = q / np.linalg.norm(q, axis=-1, keepdims=True)
    x, y, z, w = np.moveaxis(q, -1, 0)
    return np.stack((
        np.stack((1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)), -1),
        np.stack((2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)), -1),
        np.stack((2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)), -1)), -2)


def matrix_quat(m):
    """(..., 3, 3) to (..., 4) x y z w."""
    m = np.asarray(m, float)
    t = np.stack((1 + m[..., 0, 0] - m[..., 1, 1] - m[..., 2, 2],
                  1 - m[..., 0, 0] + m[..., 1, 1] - m[..., 2, 2],
                  1 - m[..., 0, 0] - m[..., 1, 1] + m[..., 2, 2],
                  1 + m[..., 0, 0] + m[..., 1, 1] + m[..., 2, 2]), -1)
    a, b, c = m[..., 2, 1] - m[..., 1, 2], m[..., 0, 2] - m[..., 2, 0], m[..., 1, 0] - m[..., 0, 1]
    d, e, f = m[..., 0, 1] + m[..., 1, 0], m[..., 0, 2] + m[..., 2, 0], m[..., 1, 2] + m[..., 2, 1]
    rows = np.stack((np.stack((t[..., 0], d, e, a), -1), np.stack((d, t[..., 1], f, b), -1),
                     np.stack((e, f, t[..., 2], c), -1), np.stack((a, b, c, t[..., 3]), -1)), -2)
    best = np.argmax(t, -1)
    q = np.take_along_axis(rows, best[..., None, None], -2)[..., 0, :]
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


class Model:
    """One exported model: its bones, their rest pose and its clips."""

    def __init__(self, path):
        raw = path.read_bytes()
        magic, version, size = struct.unpack_from("<4sII", raw)
        if magic != b"glTF" or version != 2 or size != len(raw):
            raise ValueError(f"{path.name} is not a whole glb file")
        length = struct.unpack_from("<I", raw, 12)[0]
        self.doc = json.loads(raw[20:20 + length])
        self.raw, self.start = raw, 20 + length + 8
        nodes = self.doc["nodes"]
        self.parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", ())}
        self.index = {}
        for i, n in enumerate(nodes):
            self.index.setdefault(n.get("name", ""), i)
        # Three names are there twice: standing still with a rifle, pistol or knife, once for the body in the world and once for the
        # hands in first person. The second lays a body flat on its back.
        clips = sorted(self.doc.get("animations", ()), key=lambda a: "/world/" in a.get("name", ""))
        self.clips = {a.get("name", "").rsplit("/", 1)[-1]: a for a in clips}
        self.cache = {}

    def accessor(self, i):
        a = self.doc["accessors"][i]
        view = self.doc["bufferViews"][a["bufferView"]]
        kind, width = np.dtype(TYPES[a["componentType"]]), WIDTH[a["type"]]
        at = self.start + view.get("byteOffset", 0) + a.get("byteOffset", 0)
        step = view.get("byteStride") or kind.itemsize * width
        return np.ndarray((a["count"], width), kind, self.raw, at, (step, kind.itemsize)).astype(float)

    def chain(self, root):
        """`root` and every bone under it, parents first."""
        out, todo = [], [self.index[root]]
        while todo:
            i = todo.pop(0)
            out.append(i)
            todo += self.doc["nodes"][i].get("children", ())
        return out

    def rest(self, nodes):
        t = np.zeros((len(nodes), 3))
        q = np.tile((0.0, 0.0, 0.0, 1.0), (len(nodes), 1))
        for k, i in enumerate(nodes):
            node = self.doc["nodes"][i]
            if "matrix" in node:
                m = np.array(node["matrix"], float).reshape(4, 4).T
                t[k], q[k] = m[:3, 3], matrix_quat(m[:3, :3])
            t[k] = node.get("translation", t[k])
            q[k] = node.get("rotation", q[k])
        return t, q

    def clip(self, name, nodes):
        """The clip's keys for these bones: length and, per bone, times with values."""
        if name not in self.cache:
            a = self.clips[name]
            moves, turns, length = {}, {}, 0.0
            for channel in a["channels"]:
                target, sampler = channel["target"], a["samplers"][channel["sampler"]]
                if target.get("path") not in ("translation", "rotation"):
                    continue
                times, values = self.accessor(sampler["input"])[:, 0], self.accessor(sampler["output"])
                length = max(length, float(times[-1]))
                (moves if target["path"] == "translation" else turns)[target["node"]] = (times, values)
            self.cache[name] = (length, moves, turns)
        return self.cache[name]

    def sample(self, name, seconds, nodes):
        """Local place and turn of each bone at each of `seconds` (wrapped): (frames, bones, 3) and (…, 4)."""
        length, moves, turns = self.clip(name, nodes)
        seconds = np.asarray(seconds, float)
        at = np.mod(seconds, length) if length > 0 else np.zeros_like(seconds)
        rest_t, rest_q = self.rest(nodes)
        t = np.tile(rest_t, (len(at), 1, 1))
        q = np.tile(rest_q, (len(at), 1, 1))
        for k, i in enumerate(nodes):
            if i in moves:
                times, values = moves[i]
                t[:, k] = np.stack([np.interp(at, times, values[:, c]) for c in range(3)], -1)
            if i in turns:
                times, values = turns[i]
                values = values.copy()
                for r in range(1, len(values)):
                    if values[r] @ values[r - 1] < 0:
                        values[r] = -values[r]
                blend = np.stack([np.interp(at, times, values[:, c]) for c in range(4)], -1)
                q[:, k] = blend / np.linalg.norm(blend, axis=-1, keepdims=True)
        return t, q


def pose(model, nodes, t, q):
    """Local places and turns to each bone's place and turn in the model, in Source axes and units."""
    slot = {i: k for k, i in enumerate(nodes)}
    frames = len(t)
    turn, place = np.zeros((frames, len(nodes), 3, 3)), np.zeros((frames, len(nodes), 3))
    local = quat_matrix(q)
    for k, i in enumerate(nodes):
        up = slot.get(model.parent.get(i))
        if up is None:
            turn[:, k], place[:, k] = local[:, k], t[:, k]
        else:
            turn[:, k] = turn[:, up] @ local[:, k]
            place[:, k] = place[:, up] + np.einsum("fij,fj->fi", turn[:, up], t[:, k])
    return place @ GLTF_TO_SOURCE.T / UNIT, GLTF_TO_SOURCE @ turn
