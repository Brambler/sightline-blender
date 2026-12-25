"""A shot through a player's own eyes: from a recording made in CS2 to the open scene.

The gun, hands, casings, flashes, smoke, fire and bullet marks come from `pov/`, a copy of the scene builder in the
`sightline-blender` repository. This file is the only place that calls it.

A recording holds SteamIDs and names. It is only read, never copied into the render's folder; the builder takes them out
of its own working copy before the import and searches the scene for them afterwards.
"""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

from . import eyes
from .coords import to_blender
from .files import Stop

BUILDER = Path(__file__).resolve().parents[2] / "pov"


def wanted(shot):
    return shot["kind"] == "pov"


def map_light(scene, keep):
    """What CS2 stored of the map's light. With the map's own sun it is used as it is: it holds every bounce already, so nothing
    may bounce it again. Under another sun it would be wrong, so it goes out and the new light does all of it.
    True if the scene has any and it is kept."""
    sys.path.insert(0, str(BUILDER))
    try:
        import stored_light
    finally:
        sys.path.remove(str(BUILDER))
    stored_light.apply(scene, {"once": True, "sun_shine": True})    # nothing happens where the import did it
    groups = [g for g in bpy.data.node_groups if g.name.startswith(stored_light.GROUPS)]
    if not keep:
        for g in groups:
            for n in g.nodes:
                if n.label == stored_light.LABEL:
                    for link in list(n.inputs["Scale"].links):
                        g.links.remove(link)
                    n.inputs["Scale"].default_value = 0.0
        for m in bpy.data.materials:        # leaves have a second share of it, shining through from behind
            for n in m.node_tree.nodes if m.node_tree else ():
                if n.type == "EMISSION" and n.label == "Source probe light through the back":
                    n.inputs["Strength"].default_value = 0.0
    return bool(groups) and keep


def number_players(scene, players, near=1.5):
    """A recording names its models by CS2's own handles. Give each the number the shot's files use, by where it walks."""
    roots = {}
    for o in getattr(scene.collection.children.get("Players"), "all_objects", ()):
        while o.parent:
            o = o.parent
        if o.get("source_role") in ("player", "gloves", "povPlayer", "povWeapon", "ragdoll"):
            roots[o.name] = o
    walkers = [o for o in roots.values() if o["source_role"] == "player"]
    frames = sorted({round(1 + (scene.frame_end - 1) * k / 8) for k in range(9)})
    where = {o.name: [] for o in walkers}
    eye, now_at = [], scene.frame_current
    for f in frames:
        scene.frame_set(f)
        eye.append(tuple(scene.camera.matrix_world.translation))
        for o in walkers:
            where[o.name].append(tuple(o.matrix_world.translation))
    scene.frame_set(now_at)

    def apart(path, p):     # the middle one: a dead player's model stays where it fell
        real = to_blender([p["pos"][min(f, len(p["pos"])) - 1] for f in frames])
        return float(np.median(np.linalg.norm((np.array(path) - real)[:, :2], axis=1)))

    pairs = sorted((apart(where[o.name], p), o.name, p["id"]) for o in walkers for p in players)
    of, taken = {}, set()
    for distance, name, number in pairs:
        if distance < near and name not in of and number not in taken:
            of[name] = number
            taken.add(number)
    by_handle = {roots[name].get("source_entity_handle"): number for name, number in of.items()}
    left = sorted((apart(eye, p), p["id"]) for p in players if p["id"] not in taken)
    for o in roots.values():
        role, number = o["source_role"], by_handle.get(o.get("source_entity_handle"))
        if role.startswith("pov"):
            number = left[0][1] if left and left[0][0] < near else None
        elif role == "gloves":      # they have a handle of their own: whoever is nearest
            hands = min(walkers, key=lambda w: (w.matrix_world.translation - o.matrix_world.translation).length, default=None)
            number = of.get(hands.name) if hands else None
        if number is not None:
            o["player"] = number
    print(f"Players numbered: {len(of)} of {len(walkers)}, and the one who looks: {'yes' if left and left[0][0] < near else 'no'}")
    return of


def import_shot(render_dir, shot, local, job, base, scratch, importer):
    """Returns the facts kept with the base scene."""
    take = Path(local.get("recording") or "")
    if not local.get("recording") or not (take / "scene.jsonl").is_file():
        raise Stop("This shot starts from a CS2 recording, which isn't here. Render it from Sightline again.")
    if not (BUILDER / "recording.py").is_file():
        raise Stop("This add-on can't make POV shots.")
    tool = local.get("map_data_tool")
    if not tool or not Path(tool).is_file():
        raise Stop("POV shots need MapDataTool, which isn't installed.")
    time = shot["time"]
    first, last = round(time["start_tick"]), round(time["end_tick"])
    extras = take / "extras.json"
    sys.path.insert(0, str(BUILDER))
    try:
        with importer(Path(local["sourcemvm"])) as mvm:
            import recording
            made = recording.import_recording(
                take, dict(local, map_data_tool=tool), scratch / "pov", first, last + 1,
                texture_size=base["texture_size"], tell=lambda message: job.step("map", message),
                extras=str(extras) if extras.is_file() else None, poses=render_dir / "shot" / "camera.csv")
            load = eyes.loader(mvm, local, Path(local["game"]) / "maps" / f"{shot['map']}.vpk")
            print("Eyes drawn on", eyes.apply(bpy.data.objects, load), "faces")
    except ValueError as e:
        if "the recording" in str(e):
            raise Stop(f"This recording can't be used: {e}. Record the shot in CS2 again.") from e
        raise
    finally:
        sys.path.remove(str(BUILDER))
    if made["frames"] != time["frames"]:
        raise Stop(f"The recording gave {made['frames']} frames and the shot has {time['frames']}.")
    number_players(bpy.context.scene, json.loads((render_dir / "shot" / "players.json").read_text(encoding="utf-8"))["players"])
    print("POV scene:", json.dumps({k: v for k, v in made.items() if k != "folders"}))
    return {k: made[k] for k in ("shots", "unpaired", "hits", "smokes", "fire") if k in made}
