"""What a player holds stays in the hand: while looking aside or down, while one clip fades into another, and per clip its own grip.
Run: python tests/held_test.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon/worker"))
from sightline_blender import bodies  # noqa: E402
from sightline_blender.clips import pose  # noqa: E402

NAMES = ("root_motion", "spine_1", "hand_R", "wpn", "weapon", "leg")
UNDER = {1: 0, 2: 1, 3: 0, 4: 3, 5: 0}
# In metres, the model's own axes. Like in CS2's models the gun's bone hangs from the root and only the clip puts it by the hand.
CLIPS = {"idle_knife": ((0, 1.2, 0), (0.1, 0.0, 0.5), (0.14, 1.2, 0.55)), "idle_pistol": ((0, 1.1, 0.1), (-0.1, 0.3, 0.4), (-0.05, 1.45, 0.62))}


class Player:
    doc = {"nodes": [{"name": n} for n in NAMES]}
    parent, clips, turning = UNDER, CLIPS, True

    def chain(self, root):
        return list(range(len(NAMES)))

    def sample(self, name, seconds, nodes):
        spine, hand, gun = CLIPS[name]
        t = np.tile(np.array(((0, 0, 0), spine, hand, gun, (0, 0, 0.2), (0.1, 0.8, 0)), float), (len(seconds), 1, 1))
        q = np.zeros((len(seconds), len(NAMES), 4))
        a = np.arange(len(NAMES)) * 0.3 + (name == "idle_pistol") * 0.7
        q[..., 1], q[..., 3] = np.sin(a / 2), np.cos(a / 2)
        return t, q


player, frames = Player(), 30
clips = list(CLIPS)
track = {"clip": [0] * 15 + [1] * 15, "clip_seconds": [i / 30 for i in range(frames)], "pos": [[100 * i, 5, 8] for i in range(frames)],
         "look": [[2 * i - 30, 3 * i] for i in range(frames)], "body_yaw": [20.0] * frames}
names, place, turn = bodies.move(player, track, clips, 30)
hand, gun, muzzle, leg = (names.index(n) for n in ("hand_R", "wpn", "weapon", "leg"))


def grip(place, turn, what):
    """Where it is and how it is turned, as the hand sees it."""
    back = np.swapaxes(turn[:, hand], -1, -2)
    return np.einsum("fij,fj->fi", back, place[:, what] - place[:, hand]), back @ turn[:, what]


for c, name in enumerate(clips):
    rows = [i for i, k in enumerate(track["clip"]) if k == c]
    rest = pose(player, range(len(NAMES)), *player.sample(name, np.zeros(1), None))
    for what in (gun, muzzle):
        for have, want in zip(grip(place[rows], turn[rows], what), grip(*rest, what)):
            assert np.abs(have - want).max() < 1e-9, (name, NAMES[what], np.abs(have - want).max())
assert np.abs(place[:, leg] - np.array(track["pos"])).max() < 60, "the rest of the body stays where it was"
print("held: ok")
