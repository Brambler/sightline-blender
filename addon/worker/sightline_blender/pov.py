"""A shot through a player's own eyes: from a recording made in CS2 to the open scene.

The gun, hands, casings, flashes, smoke, fire and bullet marks come from `pov/`, a copy of the scene builder in the
`sightline-blender` repository. This file is the only place that calls it.

A recording holds SteamIDs and names. It is only read, never copied into the render's folder; the builder takes them out
of its own working copy before the import and searches the scene for them afterwards.
"""

import json
import sys
from pathlib import Path

from .files import Stop

BUILDER = Path(__file__).resolve().parents[2] / "pov"


def wanted(shot):
    return shot["kind"] == "pov"


def import_shot(shot, local, job, base, scratch, importer):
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
        with importer(Path(local["sourcemvm"])):
            import recording
            made = recording.import_recording(
                take, dict(local, map_data_tool=tool), scratch / "pov", first, last + 1,
                texture_size=base["texture_size"], tell=lambda message: job.step("map", message),
                extras=str(extras) if extras.is_file() else None)
    finally:
        sys.path.remove(str(BUILDER))
    if made["frames"] != time["frames"]:
        raise Stop(f"The recording gave {made['frames']} frames and the shot has {time['frames']}.")
    print("POV scene:", json.dumps({k: v for k, v in made.items() if k != "folders"}))
    return {k: made[k] for k in ("shots", "hits", "smokes", "fire") if k in made}
