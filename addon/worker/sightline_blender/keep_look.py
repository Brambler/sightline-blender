"""Saves a finished version's look as a mood for other shots: its settings and, when its change.py made one, its sky.

A saved look is `presets/mood/<id>.json`, like any mood, and beside it `<id>.blend` with the sky and any further suns.
It holds nothing of the shot, the players or the map, and no code. What stands in one place of one map (lamps, objects)
or belongs to the map (its surfaces) can't mean anything elsewhere and is left out.

Where the sky stands: a look is composed for a camera, so its sun and sky keep their place beside the way the camera
looks, not their compass direction. `sun_from_camera` is that angle.

Its picture finish is a camera style, `presets/camera/<id>-camera.json` when the version's was made by hand. The mood names
its style under `with`, so picking the look sets both.
"""

import math
import os
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from . import lifelike, look
from .coords import to_source
from .files import Stop, flush, inside, read_json, write_json
from .settings import MINE

SKY = "Saved sky"
FLASH = "Lightning in the clouds"       # storm.py's; it is made again for every shot
OWN_LIGHTS = ("Time of day", "Sun shine", "Lightning", "players sun", "players front", "Sun on the gun", "Sun on smoke", "Room light on smoke")


def camera_yaw(shot):
    """The way the camera looks over the whole shot, as a CS2 yaw angle."""
    turns = [math.radians(a) for a in shot.camera_angles[:, 1]]
    return math.degrees(math.atan2(sum(map(math.sin, turns)), sum(map(math.cos, turns))))


def wrap(angle):
    return (angle + 180) % 360 - 180


def trees(tree, seen=None):
    seen = [] if seen is None else seen
    if tree and tree not in seen:
        seen.append(tree)
        for n in tree.nodes:
            if n.type == "GROUP":
                trees(n.node_tree, seen)
    return seen


def suns():
    """The version's main sun, and any more that its own code added."""
    main, more = None, []
    for o in look.objects_in("Look"):
        if o.type != "LIGHT" or o.data.type != "SUN" or o.hide_render or o.name.startswith(OWN_LIGHTS):
            continue
        if main is None and o.name.split(".")[0] == "Sun":
            main = o
        else:
            more.append(o)
    return main, more


def sun_settings(light, sun):
    """The settings that give this sun again, whatever the version's code did to it."""
    at = to_source(sun.matrix_world.to_3x3() @ Vector((0, 0, 1)))
    white = look.warmed(light["warmth"], (1.0, 1.0, 1.0))
    colour = [c / w for c, w in zip(sun.data.color, white)]
    most = max(1.0, *colour)
    return {**light, "sun": "custom", "sun_turn": 0.0, "direction": round(math.degrees(math.atan2(at[1], at[0])), 1),
            "height": round(min(90.0, max(1.0, math.degrees(math.asin(max(-1.0, min(1.0, at[2] / math.hypot(*at))))))), 1),
            "sun_strength": round(min(5.0, sun.data.energy * most / 4.5), 3),
            "sun_colour": [round(max(0.0, c / most), 3) for c in colour],
            "softness": round(min(20.0, math.degrees(sun.data.angle)), 2)}


def pictures(world, base):
    """The sky's pictures, ready to go with it. None if one of them is the map's."""
    out = []
    for tree in trees(world.node_tree):
        for n in tree.nodes:
            image = getattr(n, "image", None)
            if image is None or image in out:
                continue
            name = Path(bpy.path.abspath(image.filepath)).name if image.filepath else ""
            if image.filepath and (lifelike.TEXTURES / name).is_file():
                image.filepath = "//textures/" + name
            elif image.source != "GENERATED" and base in Path(bpy.path.abspath(image.filepath)).resolve().parents:
                return None
            elif not image.packed_file:
                image.pack()
            if image.packed_file:
                image.filepath = "//" + name
            out.append(image)
    return out


def save(folder, version, values, name, ident, into):
    """Write the look of the open scene into the empty folder `into`, as Sightline takes it: the mood, its sky, and the
    camera style made for it, if it needs one. Returns what to tell the user. Names and older looks are Sightline's."""
    schema, shot, light = folder.schema, look.Shot(folder.root / "shot"), dict(values["light"])
    coded = (version / "change.py").is_file() or read_json(version / "scene.json").get("by_hand")
    label = " ".join(name.split())
    main, more = suns()
    sky = None
    if coded:
        if main and light["sun"] in ("custom", "shot"):
            light = sun_settings(light, main)
    world = bpy.context.scene.world
    if coded or world and world.name.startswith(SKY):       # its own, or that of the saved look it wears
        if world and world.node_tree and pictures(world, (folder.root / "base").resolve()) is not None:
            sky = world
    told, wanted = [], {**values, "light": light}
    plain = schema.defaults()
    settings = {}
    for (group, key), kind in schema.owner.items():
        if kind == "mood" and wanted[group][key] != plain[group][key]:
            settings.setdefault(group, {})[key] = wanted[group][key]
    by = read_json(version / "version.json").get("by") or "Sightline"
    doc = {"label": label, "about": f"Saved from {version.name[4:].replace('-', ' ')}." if by in ("Sightline", "you") else f"Made by an assistant ({by}).",
           "by": by, "order": 200, "settings": settings}
    if light["sun"] != "map" and (sky or light["sun"] == "custom"):
        doc["sun_from_camera"] = round(wrap(light["direction"] - camera_yaw(shot)), 1)
    (into / "mood").mkdir()
    if sky:
        doc["file"] = f"{ident}.blend"
        write_sky(into / "mood" / doc["file"], sky, more if light["sun"] != "map" else [], light)
    doc["with"] = {"camera": camera_style(folder, version, values, ident, label, into)}
    write_json(into / "mood" / f"{ident}.json", doc)
    if coded:
        lamps = [o for o in look.objects_in("Look") if o.type == "LIGHT" and o.data.type != "SUN"]
        told.append(f"Left out, because they belong to this one spot: "
                    f"{f'{len(lamps)} lamps' if len(lamps) != 1 else '1 lamp'} and any objects or changed surfaces.")
        if not sky:
            told.append("Its sky is the map's own, so each shot keeps the sky of its map.")
    return told


def camera_style(folder, version, values, ident, label, into):
    """The name of the camera style that gives the version's picture finish: the one it wears, or one made for the mood."""
    schema = folder.schema
    worn = folder.presets.get(read_json(version / "version.json")["presets"].get("camera"))
    # Not one that is only a copy in this render's tools.
    lasts = worn and (not worn["id"].startswith(MINE) or folder.own_presets and folder.own_presets in worn["path"].parents)
    if lasts and all(schema.with_preset(values, worn)[g][k] == values[g][k] for g, k in finish_of(schema)):
        return worn["id"]
    plain, settings = schema.defaults(), {}
    for group, key in finish_of(schema):
        if values[group][key] != plain[group][key]:
            settings.setdefault(group, {})[key] = values[group][key]
    name = f"{ident}-camera"
    (into / "camera").mkdir()
    write_json(into / "camera" / f"{name}.json", {
        "label": label, "about": f"Goes with the mood {label}.", "order": 200, "made_for": ident, "settings": settings})
    return name


def finish_of(schema):
    """A camera style's settings but what the lens is pointed at: zoom and focus belong to the shot."""
    return [(g, k) for (g, k), kind in schema.owner.items() if kind == "camera" and (g == "finish" or k == "blur")]


def write_sky(blend, world, more, light):
    """Write the sky as a file of its own. One that holds something of the shot isn't left there."""
    for tree in trees(world.node_tree):
        for n in tree.nodes:
            if n.type == "VALUE" and n.label == FLASH:
                if tree.animation_data:
                    tree.animation_data_clear()
                n.outputs[0].default_value, n.label = 1.0, ""
            if getattr(n, "object", None):
                raise Stop("This sky follows an object of the shot, so it can't be used elsewhere.")
    world.name = SKY
    world["sky"], world["direction"], world["sun"] = light["sky"], light["direction"], light["sun"]
    for o in more:
        o.light_linking.receiver_collection = o.light_linking.blocker_collection = None
        o.parent = None
        o.name = f"{SKY} light"
    bpy.data.libraries.write(str(blend), {world, *more}, path_remap="NONE", fake_user=True, compress=True)
    from .world import notes_of_this_pc
    with bpy.data.libraries.load(str(blend), link=False) as (inside, _):
        foreign = [*inside.meshes, *inside.materials, *inside.collections, *inside.scenes, *inside.texts, *inside.armatures,
                   *(o for o in inside.objects if not o.startswith(SKY))]
    if foreign or notes_of_this_pc(blend):
        blend.unlink()
        raise Stop("This sky holds something of the shot or of this PC, so it wasn't saved.")
    flush(blend)


def turned(world, degrees):
    """Turn a sky about the vertical: everything in it that asks for a direction gets it turned the other way."""
    for tree in trees(world.node_tree):
        k = look.Nodes(tree)

        def turn(direction):
            n = k.new("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
            k.put(n.inputs["Angle"], -math.radians(degrees))
            tree.links.new(direction, n.inputs["Vector"])
            return n.outputs[0]

        for n in list(tree.nodes):
            sockets = {"TEX_COORD": ("Generated",), "NEW_GEOMETRY": ("Position", "Incoming", "Normal")}.get(n.type, ())
            for s in [n.outputs[name] for name in sockets]:
                to = [link.to_socket for link in s.links]
                if to:
                    out = turn(s)
                    for t in to:
                        tree.links.new(out, t)
            if n.type in {"TEX_ENVIRONMENT", "TEX_SKY"} and "Vector" in n.inputs and not n.inputs["Vector"].is_linked:
                tree.links.new(turn(k.new("ShaderNodeTexCoord").outputs["Generated"]), n.inputs["Vector"])


def found(image, blend):
    """A sky's picture is //textures/sky.png as it was saved, one of the add-on's own. Blender has made another path of that by now, seen from the open scene."""
    path, there = Path(os.path.normpath(bpy.path.abspath(image.filepath))), Path(os.path.normpath(blend.parent / "textures"))
    if not path.is_relative_to(there):
        if path.is_relative_to(lifelike.TEXTURES):
            return          # two parts of the sky show the same picture
        raise Stop("This look's sky uses a picture that didn't come with it.")
    image.filepath = str(inside(lifelike.TEXTURES, path.relative_to(there).as_posix()))


def apply(scene, blend, light):
    """Put a saved look's sky into the open scene. Another sky picked since then wins."""
    with bpy.data.libraries.load(str(blend), link=False) as (there, into):
        into.worlds, into.objects = list(there.worlds), list(there.objects)
    world = into.worlds[0]
    delta = 0.0 if world["sun"] == "map" else wrap(light["direction"] - world["direction"])
    if world["sky"] != light["sky"]:
        bpy.data.worlds.remove(world)
    else:
        for tree in trees(world.node_tree):
            for n in tree.nodes:
                if (image := getattr(n, "image", None)) and image.filepath and not image.packed_file:
                    found(image, blend)
        turned(world, delta)
        scene.world = world
        world.use_fake_user = False
    for o in into.objects:
        o.matrix_world = Matrix.Rotation(math.radians(delta), 4, "Z") @ o.matrix_world
        look.collection("Look").objects.link(o)
        o.use_fake_user = False
