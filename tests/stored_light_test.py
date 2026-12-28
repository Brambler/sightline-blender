"""Which stored light a map's triangle takes when two lie on the same spot. In Blender:
blender --background --factory-startup --python tests/stored_light_test.py"""
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "addon" / p) for p in ("worker", "sourcemvm/Python/blender")]
from blender_take_lightmaps import LightmapLayout  # noqa: E402

corners = np.array([(0, 0, 0), (100, 0, 0), (0, 0, 100)], "<f4")
alone = corners + (0, 500, 0)
charts = [np.array([(.1, .1, 0), (.2, .1, 0), (.1, .2, 0)], "<f4") + (n, n, 0) for n in (0, .4, .6)]
with tempfile.TemporaryDirectory() as folder:
    file = Path(folder) / "layout"
    # The front and the back of a wall have the same corners, each with its own chart. The third triangle is by itself.
    file.write_bytes(struct.pack("<8s5I", b"MVMUV001", 64, 64, 1, 9, 9)
                     + np.concatenate((corners, corners, alone)).astype("<f4").tobytes()
                     + np.concatenate(charts).astype("<f4").tobytes() + np.arange(9, dtype="<u4").tobytes())
    layout = LightmapLayout(file)
world = (np.array([corners, alone], dtype=np.float64)[:, :, (1, 0, 2)] * (0.0254, -0.0254, 0.0254)).astype(np.float32)
own = np.array([charts[1], charts[2]])[:, :, :2] * (1, -1) + (0, 1)
tiles = np.full((2, 3, 2), 7.5, np.float32)
for name, layers, want in (("the second layer", [own], 2), ("the third layer", [tiles, own], 2), ("no layer", [], 1),
                           ("another layer", [tiles], 1)):
    faces, uvs = layout.match(world, layers)
    assert len(faces) == want, (name, faces)
    for face, uv in zip(faces, uvs):
        assert np.abs(uv - own[face]).max() < 1e-5, (name, face, uv, own[face])
# The keys round to 1 cm. A corner right between two steps may be rounded one way in the map and the other in its light.
edge = np.array([alone * 0.0254]).astype(np.float64)[:, :, (1, 0, 2)] * (1, -1, 1)
edge[:, :, 2] += 0.00499
moved = edge + (0, 0, 0.00002)
layout.corners = np.concatenate((layout.corners, edge[:, (1, 2, 0)])).astype(np.float32)
layout.uvs = np.concatenate((layout.uvs, own[1:][:, (1, 2, 0)]))
layout.by_place = None
faces, uvs = layout.match(np.concatenate((world, moved)).astype(np.float32), [np.concatenate((own, own[1:]))])
assert sorted(faces) == [0, 1, 2] and np.abs(uvs[list(faces).index(2)] - own[1]).max() < 1e-5, (faces, uvs)
print("passed")
