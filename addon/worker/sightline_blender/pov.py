"""A shot through a player's own eyes: from a recording made in CS2 to the open scene.

The gun, hands, casings, flashes, smoke, fire and bullet marks come from `pov/`, a copy of the scene builder in the
`sightline-blender` repository. This file is the only place that calls it.

A recording holds SteamIDs, names and pictures of the game. Its files are only read, and copies of them stay in its own
folder `work`; the builder takes the names out of its copy before the import and searches the scene for them afterwards.
"""

import contextlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

from . import eyes
from .coords import to_blender
from .files import NoRecording, Stop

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


CANT = "This add-on can't render a player's own view."


def not_here(why="This shot starts from a CS2 recording, which isn't here. Render it from Sightline again."):
    """What ends a player's view without its recording. A new one is only asked for where it would help."""
    return NoRecording(why) if (BUILDER / "recording.py").is_file() else Stop(CANT)


@contextlib.contextmanager
def workroom(take):
    """`work` in the recording, empty: the only place for copies of it, because a program can be ended at any moment and render
    folders are passed on. What Blender, Python and the programs they start put aside for a moment goes there too."""
    work = take / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    paths = bpy.context.preferences.filepaths
    before, own = paths.temporary_directory, {k: os.environ.get(k) for k in ("TEMP", "TMP")}
    paths.temporary_directory = str(work)
    os.environ.update(dict.fromkeys(own, str(work)))
    tempfile.tempdir = None         # it asks again
    try:
        yield work
    finally:
        for k, v in own.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})
        tempfile.tempdir = None
        paths.temporary_directory = before or tempfile.gettempdir()     # Blender stays where it is when this is emptied


def import_shot(render_dir, shot, local, job, base, importer):
    """Returns the facts kept with the base scene."""
    take = Path(local.get("recording") or "")
    if not local.get("recording") or not (take / "scene.jsonl").is_file():
        raise not_here()
    if not (BUILDER / "recording.py").is_file():
        raise Stop(CANT)
    tool = local.get("map_data_tool")
    if not tool or not Path(tool).is_file():
        raise Stop("A player's own view needs MapDataTool, which isn't installed.")
    time = shot["time"]
    first, last = round(time["start_tick"]), round(time["end_tick"])
    extras = take / "extras.json"
    sys.path.insert(0, str(BUILDER))
    try:
        with workroom(take) as work, importer(Path(local["sourcemvm"])) as mvm:
            import recording
            made = recording.import_recording(
                take, dict(local, map_data_tool=tool), work / "pov", first, last + 1,
                texture_size=base["texture_size"], tell=lambda message: job.step("map", message),
                extras=str(extras) if extras.is_file() else None, poses=render_dir / "shot" / "camera.csv",
                ahead=local.get("recording_ahead"))
            load = eyes.loader(mvm, local, Path(local["game"]) / "maps" / f"{shot['map']}.vpk")
            print("Eyes drawn on", eyes.apply(bpy.data.objects, load), "faces")
            # Here, so that nothing with a name in it is open any more when Blender's own temporary files go elsewhere again.
            number_players(bpy.context.scene, json.loads((render_dir / "shot" / "players.json").read_text(encoding="utf-8"))["players"])
    except Exception as e:
        if type(e).__name__ == "StillNamed":
            raise Stop("This shot wasn't rendered: a player's name or ID may still be in its scene, and the scene wasn't kept. Trying this shot "
                       "again won't help, but a camera path or a follow shot of the same moment works.", details=f"Found in: {e}") from None
        if isinstance(e, ValueError) and "the recording" in str(e):
            raise Stop(f"This recording can't be used: {e}. Record the shot in CS2 again.") from e
        raise
    finally:
        sys.path.remove(str(BUILDER))
    if made["frames"] != time["frames"]:
        raise Stop(f"The recording gave {made['frames']} frames and the shot has {time['frames']}.")
    print("POV scene:", json.dumps({k: v for k, v in made.items() if k != "folders"}))
    # `import_recording` looks for every name and ID of the recording in the finished scene, and stops the shot at the first. share.py asks for this note.
    return {"names_looked_for": True, **{k: made[k] for k in ("shots", "unpaired", "hits", "smokes", "fire") if k in made}}
