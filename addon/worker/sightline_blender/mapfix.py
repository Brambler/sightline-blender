"""What the importer leaves out of a map's materials and lamps, for every kind of shot. The repairs come from the CS2 to
Blender proof (`pov/map_fixes.py`, `pov/lamp_shine.py`); a POV shot's own import has done the materials already."""

import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

from . import absent, pov
from .coords import to_blender

MATERIALS = dict.fromkeys(("tint_masks", "second_layer", "steam", "metal", "overlay_tint", "no_tint", "self_lit"), True)
LAMP_SHINE = 0.4    # how strongly surfaces mirror the map's lamps; 1 is what the map's numbers give, 0.4 looks like CS2
SHINE = "Lamp shine"


def apply(scene, shot, local):
    game, cache = str(local["game"]), os.path.join(str(local["cache"]), "map-fixes")
    vpk = os.path.join(game, "maps", shot["map"] + ".vpk")
    tools = [str(pov.BUILDER), os.path.join(str(local["sourcemvm"]), "Python", "blender")]
    sys.path[:0] = tools
    try:
        import lamp_shine
        import map_fixes
        from blender_take_stationary import basis, temperature_srgb
        if not pov.wanted(shot):
            map_fixes.apply(MATERIALS, cache, str(local["source2viewer"]), game + "/pak01_dir.vpk", [vpk])
            # The importer's lamps for shine only: Cycles ignores the way it says so, and they lit walls as well.
            for o in getattr(bpy.data.collections.get("Stationary light highlights"), "all_objects", ()):
                o.visible_diffuse = o.visible_volume_scatter = o.visible_transmission = False
        text = absent.listing(str(local["source2viewer"]), vpk, cache)
        made = lamp_shine.add(scene, text or "", lambda at: Vector(to_blender(at)), basis, temperature_srgb, LAMP_SHINE)
        print("Lamps painted into reflections, and housings left out of them:", made)
    finally:
        for t in tools:
            sys.path.remove(t)
