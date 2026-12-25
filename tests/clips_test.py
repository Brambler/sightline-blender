"""python tests/clips_test.py. A player who stands still plays the body's own clip, not the first-person hands' clip of the same name."""
import json
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon/worker"))
from sightline_blender.clips import Model

WORLD, HANDS = "animation/anims/world/rifle/_default_rifle/idle_rifle", "animation/anims/viewmodel/rifle/_default_rifle/idle_rifle"


def model(path, names):
    """A one-bone glb whose clips put the bone at height 1, 2, … in the order given."""
    raw = np.array([0.0], "<f4").tobytes() + b"".join(np.array([0, k + 1, 0], "<f4").tobytes() for k in range(len(names)))
    views = [{"buffer": 0, "byteOffset": 0, "byteLength": 4}] + [
        {"buffer": 0, "byteOffset": 4 + 12 * k, "byteLength": 12} for k in range(len(names))]
    doc = {"asset": {"version": "2.0"}, "nodes": [{"name": "root_motion"}], "buffers": [{"byteLength": len(raw)}], "bufferViews": views,
           "accessors": [{"bufferView": k, "componentType": 5126, "count": 1, "type": "VEC3" if k else "SCALAR"} for k in range(len(views))],
           "animations": [{"name": n, "samplers": [{"input": 0, "output": k + 1}],
                           "channels": [{"sampler": 0, "target": {"node": 0, "path": "translation"}}]} for k, n in enumerate(names)]}
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(text) + 8 + len(raw)) + struct.pack("<I4s", len(text), b"JSON") + text
                     + struct.pack("<I4s", len(raw), b"BIN\0") + raw)
    return Model(path)


with tempfile.TemporaryDirectory() as folder:
    for names in ((WORLD, HANDS), (HANDS, WORLD)):
        m = model(Path(folder) / "one.glb", names)
        assert m.sample("idle_rifle", [0.0], [0])[0][0, 0, 1] == names.index(WORLD) + 1, names
    assert model(Path(folder) / "two.glb", (HANDS,)).clips.keys() == {"idle_rifle"}        # better than none
print("clips: ok")
