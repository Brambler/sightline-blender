"""Turns Sightline's shot files into the folder SourceMVM's importer reads: a private adapter.

Nothing outside this file knows SourceMVM's format, so replacing the importer touches nothing else. The
player bones are worked out here from Sightline's clips, in the same form a CS2 recording has them.
"""

import csv
import json
import math
import re

import numpy as np

from . import bodies
from .clips import Model
from .files import Stop, inside, plain_name, read_json, small

COLUMNS = ("camera_x", "camera_y", "camera_z", "pitch", "yaw", "roll", "fov")


def read_camera(shot_dir, frames):
    with small(shot_dir / "camera.csv").open(newline="", encoding="utf-8") as f:
        rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]
    if len(rows) != frames or any(int(r["frame"]) != i for i, r in enumerate(rows, 1)):
        raise Stop(f"camera.csv should have frames 1 to {frames}.")
    if not all(math.isfinite(v) for r in rows for v in r.values()):
        raise Stop("camera.csv has a value that isn't a number.")
    return rows


def game_model(file):
    """`agents/models/x/y.glb` in Sightline's model folder is `agents/models/x/y.vmdl` in the game."""
    return file.rsplit(".", 1)[0] + ".vmdl"


def rounded(a):
    return np.round(np.asarray(a, float), 5).tolist()


def missing(facts):
    """What a render says about players it has no model for, or "": without it an empty yard looks like the demo's."""
    gone, there = len(facts.get("players_without_a_model") or []), facts.get("players") or 0
    if not gone:
        return ""
    who = "None of the players is" if not there else f"{gone} of {gone + there} players {'is' if gone == 1 else 'are'} not"
    return f"{who} in this scene: Sightline had no model for them."


def write_take(shot_dir, models_dir, out, say=print):
    """Write the take folder. Returns how many players it holds."""
    shot = read_json(shot_dir / "shot.json")
    doc = read_json(shot_dir / "players.json")
    frames, fps = shot["time"]["frames"], shot["time"]["fps"]
    camera = read_camera(shot_dir, frames)
    out.mkdir(parents=True)
    ticks = [math.floor(r["tick"]) for r in camera]
    with (out / "frames.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(("frame_index", "demo_tick", "demo_time", *COLUMNS))
        for i, r in enumerate(camera):
            w.writerow((i, ticks[i], r["tick"] / shot["time"]["tick_rate"],
                        *(r[k] for k in ("x", "y", "z", "pitch", "yaw", "roll", "fov"))))

    loaded, assets, ids, moving = {}, [], {}, []

    def model(file):
        if file not in loaded:
            loaded[file] = None
            if models_dir and plain_name(file):
                path = inside(models_dir, file)
                loaded[file] = Model(path) if path.is_file() else None
        return loaded[file]

    def asset(file, bones):
        if file not in ids:
            ids[file] = len(assets)
            assets.append({"id": ids[file], "model": game_model(file), "meshMask": 0, "bones": bones})
        return ids[file]

    left_out = []
    for p in doc["players"]:
        body = model(p["model"]) if p["model"] else None
        if body is None:
            left_out.append(p["id"])
            continue
        say(f"Working out how player {p['id']} moves")
        names, place, turn = bodies.move(body, p, doc["clips"], fps)
        roots = bodies.transform(np.array(p["pos"], float), np.stack([bodies.yaw_matrix(a) for a in p["body_yaw"]]))
        guns, hand = {}, names.index("wpn") if "wpn" in names else None
        for k in sorted(set(p["weapon"]) - {-1}):
            gun = doc["weapons"][k]
            held = model(gun["model"]) if gun["model"] and hand is not None else None
            if held is not None and "weapon" in held.index:
                guns[k] = (asset(gun["model"], []),
                           bodies.transform(*bodies.weapon_root(held, place[:, hand], turn[:, hand])))
        moving.append((p, asset(p["model"], names), rounded(roots), rounded(bodies.transform(place, turn)),
                       {k: (a, rounded(t)) for k, (a, t) in guns.items()}))

    with (out / "scene.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        f.write('{"format": "SourceMVM scene", "version": 1}\n')
        for i in range(frames):
            entities = []
            for p, body, roots, bones, guns in moving:
                if not p["alive"][i]:
                    continue
                entities.append({"handle": p["id"], "asset": body, "role": "player",
                                 "label": f"Player {p['id']} ({p['team']})", "world": roots[i], "bones": bones[i]})
                k = p["weapon"][i]
                if k in guns:
                    entities.append({"handle": 1000 + p["id"], "asset": guns[k][0], "role": "weapon",
                                     "label": f"Player {p['id']} {doc['weapons'][k]['name']}",
                                     "world": guns[k][1][i], "bones": []})
            f.write(json.dumps({"frame": i, "tick": ticks[i], "assets": assets if i == 0 else [],
                                "entities": entities, "events": []}, separators=(",", ":")) + "\n")
    width, height = shot["size"]
    (out / "manifest.json").write_text(json.dumps({
        "tool": "SOURCE:MVM render", "status": "completed", "map": shot["map"], "startTick": ticks[0],
        "endTickExclusive": ticks[-1] + 1, "outputFps": fps, "width": width, "height": height,
        "framesWritten": frames, "sceneData": "scene.jsonl", "cameraSource": "sightline"}), encoding="utf-8")
    return len(moving), left_out
