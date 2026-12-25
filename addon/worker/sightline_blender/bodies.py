"""Moves players from Sightline's shot files: clips to bones, frame by frame, in Source units.

Sightline picks each player's clip and the time in it. Here the clips are blended where they change, the
upper body is turned to where the player looks, and the bones are placed in the world. It is an estimate:
no recoil, reloads, jumps or falls. A recording (POVs, later) gives CS2's own movement instead.
"""

import numpy as np

from .clips import matrix_quat, pose
from .coords import yaw_matrix

BLEND_SECONDS = 0.18
SPINE = ("spine_1", "spine_2", "spine_3")
MAX_TWIST = 70.0
HAND, HELD = "hand_R", "wpn"


def turn_about(axis, degrees):
    a = np.radians(degrees)
    c, s = np.cos(a), np.sin(a)
    x, y, z = axis
    k = np.array(((0, -z, y), (z, 0, -x), (-y, x, 0)), float)
    return np.eye(3) + s[..., None, None] * k + (1 - c)[..., None, None] * (k @ k)


def weights(clip, count, fps):
    """How much of each clip plays per frame: a short fade where the choice changes."""
    w = np.zeros((len(clip), count))
    w[np.arange(len(clip)), clip] = 1.0
    half = int(round(BLEND_SECONDS * fps / 2))
    if half < 1:
        return w
    pad = np.pad(w, ((half, half), (0, 0)), mode="edge")
    total = np.cumsum(np.vstack((np.zeros((1, count)), pad)), 0)
    return (total[2 * half + 1:] - total[:-2 * half - 1]) / (2 * half + 1)


def unwrapped_angle(a, b):
    return (np.asarray(a) - np.asarray(b) + 180.0) % 360.0 - 180.0


def move(model, track, clips, fps):
    """(bone names, places, turns) for every frame, in the world."""
    nodes = model.chain("root_motion")
    names = [model.doc["nodes"][i]["name"] for i in nodes]
    clip, seconds = np.array(track["clip"]), np.array(track["clip_seconds"], float)
    w = weights(clip, len(clips), fps)
    t = np.zeros((len(clip), len(nodes), 3))
    q = np.zeros((len(clip), len(nodes), 4))
    for c in np.flatnonzero(w.any(0)):
        if clips[c] not in model.clips:
            raise ValueError(f"the player model has no {clips[c]} clip")
        rows = np.flatnonzero(w[:, c])
        # A clip that is fading in or out keeps its own clock running at the edge of its stretch.
        own = np.flatnonzero(clip == c)
        near = own[np.clip(np.searchsorted(own, rows), 0, len(own) - 1)]
        before = own[np.clip(np.searchsorted(own, rows) - 1, 0, len(own) - 1)]
        near = np.where(np.abs(before - rows) < np.abs(near - rows), before, near)
        at = seconds[near] + (rows - near) / fps
        ct, cq = model.sample(clips[c], at, nodes)
        flip = np.sign(np.sum(q[rows] * cq, -1, keepdims=True))
        t[rows] += w[rows, c, None, None] * ct
        q[rows] += w[rows, c, None, None] * np.where(flip < 0, -cq, cq)
    q /= np.linalg.norm(q, axis=-1, keepdims=True)
    place, turn = pose(model, nodes, t, q)

    look, yaw = np.array(track["look"], float), np.array(track["body_yaw"], float)
    twist = np.clip(unwrapped_angle(look[:, 1], yaw), -MAX_TWIST, MAX_TWIST)
    slot = {n: k for k, n in enumerate(names)}
    under = {n: [k for k, i in enumerate(nodes) if below(model, i, nodes[slot[n]])] for n in SPINE if n in slot}
    for n, bones in under.items():
        # Each of the three spine bones takes a third, so the bend is spread out.
        share = turn_about((0, 0, 1), twist / len(under)) @ turn_about((0, 1, 0), look[:, 0] / len(under))
        pivot = place[:, slot[n], None]
        place[:, bones] = np.einsum("fij,fbj->fbi", share, place[:, bones] - pivot) + pivot
        turn[:, bones] = share[:, None] @ turn[:, bones]

    if HAND in slot and HELD in slot:
        hold(model, nodes, slot, clips, clip, seconds, place, turn)

    body = np.stack([yaw_matrix(a) for a in yaw])
    place = np.einsum("fij,fbj->fbi", body, place) + np.array(track["pos"], float)[:, None]
    return names, place, body[:, None] @ turn


def hold(model, nodes, slot, clips, clip, seconds, place, turn):
    """Keep what is held in the right hand. Its bone hangs from the root, not from the arm: where the back is bent or one clip fades
    into another, the hand goes one way and the gun stays behind. It takes the place in the hand that the frame's own clip gives it."""
    hand, held = slot[HAND], slot[HELD]
    along = [k for k, i in enumerate(nodes) if below(model, i, nodes[held])]
    for c in np.unique(clip):
        rows = np.flatnonzero(clip == c)
        p, r = pose(model, nodes, *model.sample(clips[c], seconds[rows], nodes))
        back = np.swapaxes(r[:, hand], -1, -2)
        place[np.ix_(rows, along)] = place[rows, hand][:, None] + np.einsum(
            "fij,fjk,fbk->fbi", turn[rows, hand], back, p[:, along] - p[:, hand][:, None])
        turn[np.ix_(rows, along)] = np.einsum("fij,fjk,fbkl->fbil", turn[rows, hand], back, r[:, along])


def below(model, i, top):
    while i is not None:
        if i == top:
            return True
        i = model.parent.get(i)
    return False


def transform(place, turn):
    """SourceMVM's eight numbers: x y z, quaternion x y z w, scale."""
    q = matrix_quat(turn)
    ones = np.ones(place.shape[:-1] + (1,))
    return np.concatenate((place, q, ones), -1)


def weapon_root(weapon, hand_place, hand_turn):
    """Where a held weapon's origin goes, so that its `weapon` bone sits on the player's `wpn` bone."""
    nodes = weapon.chain("weapon")
    t, q = weapon.rest(nodes[:1])
    place, turn = pose(weapon, nodes[:1], t[None], q[None])
    back = np.linalg.inv(turn[0, 0])
    root_turn = hand_turn @ back
    return hand_place - np.einsum("fij,j->fi", root_turn, place[0, 0]), root_turn
