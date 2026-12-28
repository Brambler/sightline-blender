"""Applies a version's settings to the open base scene. Each function reads one group of settings.json."""

import math
import re

import bpy
import numpy as np
from mathutils import Vector

from . import eclipse, lifelike, mapfix
from . import sun as sun_finder
from .coords import UNIT, to_blender, yaw_matrix
from .files import read_json, small

TEAMS = {"T": (0.86, 0.42, 0.06, 1.0), "CT": (0.05, 0.22, 0.75, 1.0)}
SMOKE_LIGHTS = ("Sun on smoke", "Room light on smoke")      # made by pov/smoke_shape.py
SMOKE_RADIUS = 144 * UNIT      # CS2's smoke is 288 units wide
BACKDROP = "3D skybox"
# Blender's real sky averages 0.4 to 0.95 per channel at strength 1 (measured, sun 14 to 60 degrees up). This makes
# its light about a seventh of the 4.5 W/m2 sun's, as on a clear day.
SKY = 0.35


class Shot:
    """The shot files, with what a look or a change.py needs worked out."""

    def __init__(self, folder):
        self.doc = read_json(folder / "shot.json")
        self.tracks = read_json(folder / "players.json")["players"]
        self.frames, self.fps = self.doc["time"]["frames"], self.doc["time"]["fps"]
        self.size = self.doc["size"]
        self.kills = [k for k in self.doc["kills"] if 1 <= k["frame"] <= self.frames]
        rows = np.loadtxt(small(folder / "camera.csv"), delimiter=",", skiprows=1, ndmin=2)
        self.camera = rows[:, 2:5]
        self.camera_angles = rows[:, 5:8]
        self.fov = rows[:, 8]


def collection(name, parent=None):
    parent = parent or bpy.context.scene.collection
    found = parent.children.get(name)
    if found is None:
        found = bpy.data.collections.new(name)
        parent.children.link(found)
    return found


def objects_in(*names):
    found = {}
    for name in names:
        c = bpy.context.scene.collection.children.get(name)
        found.update((o.name, o) for o in (c.all_objects if c else ()))
    return [found[n] for n in sorted(found)]


def player_of(o):
    """The number of the player this object belongs to, or None."""
    while o.parent:
        o = o.parent
    if "player" in o:       # a player view: `pov.number_players` worked it out
        return int(o["player"])
    try:
        return int(o.get("source_entity_handle") or 0) or None
    except ValueError:
        return None


def part_of_map(name):
    """A named collection anywhere under Map, or None."""
    root = bpy.context.scene.collection.children.get("Map")
    return next((c for c in root.children_recursive if c.name == name), None) if root else None


def materials_of(objects):
    found = {s.material.name: s.material for o in objects if o.type == "MESH" for s in o.material_slots if s.material}
    return [found[n] for n in sorted(found)]


def surfaces(material):
    tree = material.node_tree
    return [n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"] if tree else []


class Nodes:
    """Short node maths."""

    def __init__(self, tree):
        self.tree = tree

    def new(self, kind, **settings):
        n = self.tree.nodes.new(kind)
        for k, v in settings.items():
            setattr(n, k, v)
        n.location = (-600, -400)
        return n

    def put(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            if socket.type == "RGBA" and len(value) == 3:
                value = (*value, 1.0)
            socket.default_value = value

    def math(self, op, *values, clamp=False):
        n = self.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        for s, v in zip(n.inputs, values):
            self.put(s, v)
        return n.outputs[0]

    def mix(self, a, b, amount, how="MIX"):
        n = self.new("ShaderNodeMix", data_type="RGBA", blend_type=how)
        self.put(n.inputs[0], amount)
        self.put(n.inputs[6], a)
        self.put(n.inputs[7], b)
        return n.outputs[2]

    def smooth(self, value, low, high):
        n = self.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        for s, v in zip(n.inputs, (value, low, high, 0.0, 1.0)):
            self.put(s, v)
        return n.outputs[0]

    def split(self, vector):
        n = self.new("ShaderNodeSeparateXYZ")
        self.put(n.inputs[0], vector)
        return n.outputs

    def current(self, socket):
        """What feeds a socket now: its link or its value."""
        if socket.is_linked:
            return socket.links[0].from_socket
        v = socket.default_value
        return tuple(v) if hasattr(v, "__len__") else v

    def cut(self, node, *names):
        for name in names:
            for link in list(node.inputs[name].links):
                self.tree.links.remove(link)


def apply(shot, settings, saved=None):
    """`saved`: the sky of a look saved from another shot (keep_look.py)."""
    from . import snow
    with snow.once():
        put_on(shot, settings, saved)


def put_on(shot, settings, saved=None):
    scene = bpy.context.scene
    scene.frame_set(1)
    world(scene, shot, settings["world"])
    players(shot, settings["players"], settings["world"]["style"])
    # The light CS2 stored in the map holds only for the map's own sun and surfaces.
    from . import pov
    stored = pov.map_light(scene, settings["light"]["sun"] == "map" and settings["world"]["style"] == "game")
    from . import keep_look
    light(scene, settings["light"], settings["players"], stored, keep_look.camera_yaw(shot))
    if saved:
        keep_look.apply(scene, saved, settings["light"])
    air(shot, settings["air"])
    from . import snow, storm       # they use this file's tools
    outside = settings["world"]["dry_inside"]
    snow.apply(shot, settings["snow"], settings["finish"]["exposure"], outside)
    storm.apply(shot, settings["storm"], settings["camera"]["blur"], outside)
    effects(shot, settings["effects"])
    camera(scene, shot, settings["camera"])
    if settings["light"]["sky"] == "night":
        from . import stars
        stars.add(scene, shot.frames, STARS * settings["light"]["stars"], collection("Look"),
                  shot.size[0] * settings["quality"]["scale"] / 100)
    finish(scene, shot, settings["finish"])
    quality(scene, shot, settings["quality"], stored, stormy=settings["storm"]["lightning"] > 0)
    scene["sightline_steady"] = bool(settings["air"]["haze"] > 0 and settings["air"]["clean"])       # render.steady reads it


# World

def world(scene, shot, s):
    backdrop = part_of_map(BACKDROP)
    if backdrop:
        backdrop.hide_render = backdrop.hide_viewport = not s["backdrop"]
    far = {o.name for o in backdrop.all_objects} if backdrop else set()
    things = [o for o in objects_in("Map") if o.name not in far]
    if s["style"] == "game":
        paved, sky = set(), None
        if s["wet"] > 0 and s["dry_inside"]:
            from . import snow
            _, middle, reach = snow.area(shot)
            sky = snow.open_sky(snow.roofs(middle, reach, True), middle, reach)
        if s["weathering"] > 0:
            w = s["weathering"]
            lifelike.weather(scene, {
                "wear": {"on": 1, "dirt": w, "streaks": 2.4 * w, "bump": w, "edges": w, "panels": w, "splash": w},
                "wet": {"on": s["wet"] > 0, "amount": s["wet"], "seed": 0.0, "sky": sky}})
            if s["weathering_shade"]:
                weather_shade(materials_of(things))
            paved = {m.name for m in materials_of(things) if any(
                n.type == "GROUP" and n.node_tree.name.startswith("ground") for n in m.node_tree.nodes)}
        if s["wet"] > 0:    # weathered asphalt and concrete floors have their own puddles
            wet_ground([m for m in materials_of(things) if m.name not in paved], s["wet"], s["puddles"], sky)
        return
    flat = part_of_map("Decals and overlays")
    if flat:
        flat.hide_render = flat.hide_viewport = True
    paint = clay_paint(s["colour"]) if s["style"] == "clay" else brick_paint()
    spare = None
    for m in materials_of(things):
        found = surfaces(m)
        for b in found:
            paint(m, b)
        if not found and "water" not in m.name.lower() and not see_through(m):
            if spare is None:
                spare = bpy.data.materials.new("Sightline paint")
                spare.use_nodes = True
                paint(spare, surfaces(spare)[0])
            m.user_remap(spare)


def weather_shade(materials):
    """The light CS2 stored in the map shines on each surface's own colour, before the weathering. Give it the weathered one."""
    for m in materials:
        nodes = m.node_tree.nodes if m.node_tree else ()
        worn = [n for n in nodes if n.type == "GROUP" and n.node_tree and n.node_tree.name.startswith(("weather", "ground"))]
        for n in nodes:
            if worn and n.type == "GROUP" and n.node_tree and "Diffuse colour" in n.inputs:
                m.node_tree.links.new(worn[0].outputs["Color"], n.inputs["Diffuse colour"])


def see_through(material):
    return any(n.type in {"BSDF_TRANSPARENT", "BSDF_GLASS", "BSDF_REFRACTION"} for n in material.node_tree.nodes)


def plain(b, n, roughness, coat=0.0):
    n.cut(b, "Base Color", "Roughness", "Metallic", "Normal", "Emission Color", "Emission Strength")
    b.inputs["Metallic"].default_value = 0.0
    b.inputs["Emission Strength"].default_value = 0.0
    b.inputs["Roughness"].default_value = roughness
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.08


def clay_paint(colour):
    def paint(m, b):
        n = Nodes(m.node_tree)
        plain(b, n, 0.75)
        n.put(b.inputs["Base Color"], colour)
    return paint


BRICK_COLOURS = [(("grass", "foliage", "tree", "leaf", "leaves", "bush", "plant", "ivy", "palm"), ("2C9B45",)),
                 (("sand", "dirt", "ground", "gravel", "soil", "mud"), ("D9B871", "CFAA60")),
                 (("asphalt", "road", "pavement", "street", "sidewalk", "cobble"), ("8C949C", "9BA3AB")),
                 (("wood", "plank", "crate", "door", "pallet"), ("A8642C", "B87437", "97561F")),
                 (("roof", "tile", "brick", "clay"), ("C4281C", "D9402F", "B01E14")),
                 (("metal", "steel", "rust", "vent", "pipe", "container", "vehicle", "car"), ("1F6FC4", "2F86DD", "185CA8")),
                 (("glass", "window"), ("9FD4EE",)),
                 (("plaster", "wall", "stucco", "concrete", "stone", "cement"), ("F2EBD3", "E8DDBB", "F4C542"))]
BRICK_OTHER = ("EDE6D0", "F5B73B", "E8DDBB")


def linear(hexed):
    v = [int(hexed[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c < 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in v)


def brick_group():
    """World-space toy bricks: courses on walls, studs on top. In: three colours. Out: colour and normal."""
    g = bpy.data.node_groups.new("Sightline bricks", "ShaderNodeTree")
    for name in ("Colour 1", "Colour 2", "Colour 3"):
        g.interface.new_socket(name=name, in_out="INPUT", socket_type="NodeSocketColor")
    g.interface.new_socket(name="Colour", in_out="OUTPUT", socket_type="NodeSocketColor")
    g.interface.new_socket(name="Normal", in_out="OUTPUT", socket_type="NodeSocketVector")
    n = Nodes(g)
    m = n.math
    colours, geo, out = n.new("NodeGroupInput"), n.new("ShaderNodeNewGeometry"), n.new("NodeGroupOutput")
    p, a = n.split(geo.outputs["Position"]), [m("ABSOLUTE", c) for c in n.split(geo.outputs["Normal"])]
    unit, tall, long = 16 * UNIT, 16 * UNIT * 1.2, 4
    top = m("GREATER_THAN", a[2], 0.7)
    row = m("FLOOR", m("DIVIDE", p[2], tall))
    along_y = m("GREATER_THAN", a[0], 0.6)
    along = m("ADD", m("MULTIPLY", p[1], along_y), m("MULTIPLY", p[0], m("SUBTRACT", 1.0, along_y)))
    shift = m("ADD", along, m("MULTIPLY", m("FLOORED_MODULO", row, 2.0), unit * long / 2))
    brick = m("FLOOR", m("DIVIDE", shift, unit * long))
    edge_z = m("MULTIPLY", m("PINGPONG", m("DIVIDE", p[2], tall), 0.5), tall)
    edge_x = m("MULTIPLY", m("PINGPONG", m("DIVIDE", shift, unit * long), 0.5), unit * long)
    seam = m("MAXIMUM", n.smooth(m("MINIMUM", edge_x, edge_z), 0.003, 0.018), top)
    centre = [m("SUBTRACT", m("FRACT", m("DIVIDE", p[k], unit)), 0.5) for k in (0, 1)]
    r = m("SQRT", m("ADD", m("MULTIPLY", centre[0], centre[0]), m("MULTIPLY", centre[1], centre[1])))
    stud = m("MULTIPLY", m("SUBTRACT", 1.0, n.smooth(r, 0.30, 0.35)), top)
    ring = m("MULTIPLY", m("MULTIPLY", n.smooth(r, 0.29, 0.34), m("SUBTRACT", 1.0, n.smooth(r, 0.34, 0.42))), top)
    plate = [m("FLOOR", m("DIVIDE", p[k], unit * long)) for k in (0, 1)]
    noise = n.new("ShaderNodeTexWhiteNoise", noise_dimensions="3D")
    cell = n.new("ShaderNodeCombineXYZ")
    for k, (wall, floor) in enumerate(((brick, plate[0]), (row, plate[1]), (along_y, 7.0))):
        n.put(cell.inputs[k], m("ADD", m("MULTIPLY", wall, m("SUBTRACT", 1.0, top)), m("MULTIPLY", floor, top)))
    n.put(noise.inputs["Vector"], cell.outputs[0])
    chance = noise.outputs["Value"]
    colour = n.mix(colours.outputs[0], colours.outputs[1], m("GREATER_THAN", chance, 0.6))
    colour = n.mix(colour, colours.outputs[2], m("GREATER_THAN", chance, 0.84))
    shade = m("MULTIPLY", m("ADD", 0.45, m("MULTIPLY", seam, 0.55)), m("SUBTRACT", 1.0, m("MULTIPLY", ring, 0.3)))
    grey = n.new("ShaderNodeCombineColor")
    for k in range(3):
        n.put(grey.inputs[k], shade)
    n.put(out.inputs["Colour"], n.mix(colour, grey.outputs[0], 1.0, "MULTIPLY"))
    bump = n.new("ShaderNodeBump")
    n.put(bump.inputs["Strength"], 0.7)
    n.put(bump.inputs["Distance"], 0.04)
    n.put(bump.inputs["Height"], m("ADD", seam, m("MULTIPLY", stud, 1.6)))
    n.put(out.inputs["Normal"], bump.outputs[0])
    return g


def brick_paint():
    group = brick_group()

    def paint(m, b):
        n, name = Nodes(m.node_tree), m.name.lower()
        chosen = next((c for words, c in BRICK_COLOURS if any(w in name for w in words)), BRICK_OTHER)
        plain(b, n, 0.22, coat=0.35)
        g = n.new("ShaderNodeGroup")
        g.node_tree = group
        for k in range(3):
            n.put(g.inputs[k], linear(chosen[k % len(chosen)]))
        n.put(b.inputs["Base Color"], g.outputs["Colour"])
        n.put(b.inputs["Normal"], g.outputs["Normal"])
    return paint


def wet_ground(materials, amount, puddles=0.0, sky=None):
    """Darker and shinier where the surface faces up, with smooth puddles in a slow noise. `puddles` makes them wider and as flat as water.
    `sky`: snow.open_sky's node group, to keep what is under a roof dry."""
    g = bpy.data.node_groups.new("Sightline wet", "ShaderNodeTree")
    for name, kind, way in (("Colour", "Color", "INPUT"), ("Roughness", "Float", "INPUT"),
                            ("Colour", "Color", "OUTPUT"), ("Roughness", "Float", "OUTPUT"), ("Puddle", "Float", "OUTPUT")):
        g.interface.new_socket(name=name, in_out=way, socket_type=f"NodeSocket{kind}")
    n = Nodes(g)
    m = n.math
    given, geo, out = n.new("NodeGroupInput"), n.new("ShaderNodeNewGeometry"), n.new("NodeGroupOutput")
    up = n.smooth(n.split(geo.outputs["True Normal"])[2], 0.75, 0.97)
    noise = n.new("ShaderNodeTexNoise")
    n.put(noise.inputs["Vector"], geo.outputs["Position"])
    n.put(noise.inputs["Scale"], 0.35)
    n.put(noise.inputs["Detail"], 4.0)
    puddle = m("MULTIPLY", up, n.smooth(noise.outputs[0], 0.72 - 0.4 * amount, 0.80 - 0.4 * amount))
    if puddles > 0:
        edge = 0.60 - 0.15 * puddles
        puddle = m("MULTIPLY", up, n.smooth(noise.outputs[0], edge, edge + 0.035))
    damp = m("MULTIPLY", m("ADD", 0.35, m("MULTIPLY", up, 0.65)), amount)
    if sky:
        rained_on = n.new("ShaderNodeGroup")
        rained_on.node_tree = sky
        puddle, damp = (m("MULTIPLY", wet, rained_on.outputs[0]) for wet in (puddle, damp))
    n.put(out.inputs["Colour"], n.mix(given.outputs[0], (0, 0, 0), m("ADD", m("MULTIPLY", damp, 0.45),
                                                                    m("MULTIPLY", puddle, 0.15))))
    dry = m("MULTIPLY", given.outputs[1], m("SUBTRACT", 1.0, m("MULTIPLY", damp, 0.55)))
    n.put(out.inputs["Roughness"], m("ADD", m("MULTIPLY", dry, m("SUBTRACT", 1.0, puddle)), m("MULTIPLY", puddle, 0.03)))
    n.put(out.inputs["Puddle"], puddle)
    for mat in materials:
        for b in surfaces(mat):
            k = Nodes(mat.node_tree)
            w = k.new("ShaderNodeGroup")
            w.node_tree = g
            k.put(w.inputs[0], k.current(b.inputs["Base Color"]))
            k.put(w.inputs[1], k.current(b.inputs["Roughness"]))
            k.put(b.inputs["Base Color"], w.outputs[0])
            k.put(b.inputs["Roughness"], w.outputs[1])
            if puddles > 0:
                still = k.new("ShaderNodeMix", data_type="VECTOR")
                bumps = b.inputs["Normal"]
                given = k.current(bumps) if bumps.is_linked else k.new("ShaderNodeNewGeometry").outputs["Normal"]
                for socket, value in ((0, w.outputs[2]), (4, given), (5, k.new("ShaderNodeNewGeometry").outputs["True Normal"])):
                    k.put(still.inputs[socket], value)
                k.put(bumps, still.outputs[1])


# Players

def players(shot, s, style):
    for name in ("Players", "Weapons"):
        c = bpy.context.scene.collection.children.get(name)
        if c:
            c.hide_render = c.hide_viewport = not s["show"]
    if not s["show"]:
        return
    team = {p["id"]: p["team"] for p in shot.doc["players"]}
    bodies = objects_in("Players")
    for o in bodies:
        o.color = TEAMS.get(team.get(player_of(o)), (0.6, 0.6, 0.6, 1.0))
    toy = style != "game"
    amount = 1.0 if toy else s["team_colours"]
    if amount == 0 and s["glow"] == 0:
        return
    for m in materials_of(bodies):
        n = Nodes(m.node_tree)
        for b in surfaces(m):
            if toy:
                plain(b, n, 0.3 if style == "bricks" else 0.7, coat=0.35 if style == "bricks" else 0.0)
            colour = n.new("ShaderNodeObjectInfo").outputs["Color"]
            n.put(b.inputs["Base Color"], n.mix(n.current(b.inputs["Base Color"]), colour, amount))
            if s["glow"] > 0:
                n.cut(b, "Emission Color", "Emission Strength")
                # Dimmer in the middle and tinted by the clothes, or a body is a flat cut-out.
                n.put(b.inputs["Emission Color"], n.mix(colour, n.current(b.inputs["Base Color"]), 0.7, "MULTIPLY"))
                edge = n.new("ShaderNodeLayerWeight").outputs["Facing"]
                n.put(b.inputs["Emission Strength"],
                      n.math("MULTIPLY", 3.0 * s["glow"], n.math("MULTIPLY_ADD", edge, 0.8, 0.2)))
    if toy:
        for m in materials_of(objects_in("Weapons")):
            n = Nodes(m.node_tree)
            for b in surfaces(m):
                plain(b, n, 0.4)
                n.put(b.inputs["Base Color"], (0.05, 0.05, 0.055))


# Light

def warmed(warmth, tint):
    to = (1.0, 0.56, 0.22) if warmth > 0 else (0.42, 0.62, 1.0)
    return tuple((1 + (c - 1) * abs(warmth)) * t for c, t in zip(to, tint))


def toward_sun(direction, height):
    """Unit vector from the scene to the sun, Blender axes."""
    up = math.radians(height)
    source = yaw_matrix(direction) @ np.array((math.cos(up), 0.0, 0.0)) + np.array((0.0, 0.0, math.sin(up)))
    return Vector(to_blender(source) / UNIT).normalized()


# The painted skies: a picture in textures/ over the real sky, or over one plain colour (`dome`). From the lifelike look.
SKIES = {
    "clouds": {"picture": "sky", "aerosol": 2.2, "gain": 1.0, "warm": 0.15, "fill": 1.15, "strength": 0.18},
    "golden": {"picture": "sky_golden", "aerosol": 3.0, "gain": 0.8, "warm": 0.65, "fill": 1.15, "strength": 0.18},
    "overcast": {"picture": "sky_overcast", "dome": (1.03, 1.07, 1.1), "gain": 0.24, "warm": 0.15, "fill": 1.15,
                 "strength": 1.0},
    "dusk": {"picture": "sky_dusk", "dome": (0.028, 0.042, 0.1), "gain": 0.12, "warm": 0.65, "fill": 1.15,
             "strength": 1.0},
    "storm": {"picture": "sky_storm", "dome": (0.25, 0.29, 0.35), "gain": 0.22, "warm": 0.15, "fill": 1.15,
              "strength": 1.0},
    "blue": {"picture": "sky_storm", "dome": (0.25, 0.29, 0.35), "gain": 0.22, "warm": 0.15, "fill": 1.15,
             "strength": 1.0, "tint": (0.40, 0.70, 1.32)},
    "stars": {"picture": None, "dome": (0.0021, 0.0034, 0.007), "gain": 0.0, "warm": 0.0, "fill": 1.15, "stars": 1.0,
              "strength": 1.0},
    # Dark to look at, with the stars of stars.py in front; `seen` is its brightness in the picture beside the light it gives.
    "night": {"picture": None, "dome": (0.0021, 0.0034, 0.007), "gain": 0.0, "warm": 0.0, "fill": 1.15, "seen": 0.12, "strength": 1.0},
    "breaking": {"picture": "sky_overcast", "dome": (0.50, 0.55, 0.62), "gain": 0.105, "warm": 0.15, "fill": 1.15, "gap": 3.0,
                 "strength": 1.0},
}
STARS = 2.4
LAMP = re.compile("light|lamp|bulb")
WINDOW = re.compile("^(?!.*_trans).*(sheet_glass|glassblock|backdrop_window)")


def lamps(scene, gain):
    """The map's own lamps, turned up for dark moods, and their bright parts with them."""
    if gain == 1.0:
        return
    placed = bpy.data.collections.get("Authored map lights")
    for o in placed.all_objects if placed else ():
        if o.type == "LIGHT" and o.data.type != "SUN":
            o.data.energy *= gain
    for m in bpy.data.materials:
        if m.node_tree and m.name.startswith(mapfix.SHINE):
            for n in m.node_tree.nodes:
                if n.type == "EMISSION":
                    n.inputs["Strength"].default_value *= gain
        if m.node_tree and LAMP.search(m.name.lower()):
            for n in m.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED" and not n.inputs["Emission Strength"].is_linked:
                    # map_fixes.self_lit adds the map's stored light to the glow; only the glow is the lamp's.
                    both = next((l.from_node for l in n.inputs["Emission Color"].links), None)
                    own = both.inputs[0].links[0].from_node.inputs["Scale"] if both and both.label == "Glow and stored light" else None
                    (own or n.inputs["Emission Strength"]).default_value *= min(gain, 2.0)


def windows(share, strength=1.0, tone=(1.0, 0.66, 0.36)):
    """Someone at home behind this share of the window panes, and behind all those the map itself lights."""
    if share <= 0:
        return
    for m in list(bpy.data.materials):
        if not m.node_tree or not WINDOW.search(m.name.lower()):
            continue
        n = Nodes(m.node_tree)
        for b in surfaces(m):
            pane = n.new("ShaderNodeNewGeometry").outputs["Random Per Island"]
            other = n.math("FRACT", n.math("MULTIPLY", pane, 37.7))
            lit = 1.0 if "selfillum" in m.name else n.math("LESS_THAN", pane, share)
            # Not every room has the same bulb.
            colour = n.mix(tuple(c * k for c, k in zip(tone, (1.0, 0.83, 0.67))),
                           tuple(min(1.0, c * k) for c, k in zip(tone, (1.0, 1.18, 1.39))), other)
            n.cut(b, "Emission Color", "Emission Strength")
            n.put(b.inputs["Emission Color"], n.mix(colour, n.current(b.inputs["Base Color"]), 0.6, "MULTIPLY"))
            n.put(b.inputs["Emission Strength"], n.math("MULTIPLY", lit, n.math("MULTIPLY_ADD", other, 0.2 * strength, 0.08 * strength)))
        m.cycles.emission_sampling = "NONE"     # they are seen, and hardly light anything


def steam(share):
    """A recording's steam shines by itself, as bright as it is by day."""
    for m in bpy.data.materials:
        if m.name.startswith("steam") and m.node_tree:
            n = Nodes(m.node_tree)
            for e in [e for e in m.node_tree.nodes if e.type == "EMISSION"]:
                n.put(e.inputs["Strength"], n.math("MULTIPLY", n.current(e.inputs["Strength"]), share))


def smoke_glow(share):
    """Recorded smoke glows with the light of the day around it (pov/recording.py)."""
    for o in [o for o in bpy.data.objects if "mvm_smoke_color" in o]:
        for m in {x.material for x in o.material_slots if x.material}:
            for n in m.node_tree.nodes:
                if n.type == "VALUE" and n.label in ("Skylight", "Ambient fill"):
                    n.outputs[0].default_value *= share


# How much of a day's light each sky gives without a sun.
DAY = {"map": 1.0, "real": 1.0, "clouds": 0.8, "overcast": 0.7, "golden": 0.6, "storm": 0.4, "dusk": 0.2, "blue": 0.12,
       "stars": 0.02, "night": 0.02, "breaking": 0.7}


def daylight(s):
    """0 to 1: how light it is out there, for what shines by itself in the map as if it were day."""
    if s["sky"] in ("colour", "eclipse"):
        sky = max(s["sky_colour"]) * 0.7
    elif s["sky"] == "real" and s["sun"] != "off":
        sky = min(1.0, 0.1 + s["height"] / 20)
    else:
        sky = DAY[s["sky"]]
    sun = 0.0 if s["sun"] == "off" else s["sun_strength"]
    return min(1.0, max(0.02, sun, sky * min(1.0, s["sky_strength"])))


def fog(share):
    """The map's distance fog has the colour of its own bright day. In the dark the far scenery would glow with it."""
    for g in bpy.data.node_groups:
        if g.name.startswith("Source map fog"):
            for e in [e for e in g.nodes if e.type == "EMISSION"]:
                times_strength(g, e.inputs["Strength"], share)
    far = bpy.data.collections.get("3D skybox")     # its trees and chimney smoke are pictures that shine by themselves
    for m in {x.material for o in far.all_objects for x in o.material_slots if x.material} if far else ():
        if m.node_tree and not m.name.startswith("steam"):
            for e in [e for e in m.node_tree.nodes if e.type == "EMISSION"]:
                times_strength(m.node_tree, e.inputs["Strength"], share)


def sun_on_gun(sun, share):
    """The player's own gun and hands get `share` of the sun. They are so near that a sun behind the camera bleaches them."""
    gun = bpy.data.collections.get("Gun")
    if not gun:
        return
    rest = bpy.data.collections.new("All but the gun")
    rest.children.link(gun)
    rest.collection_children[0].light_linking.link_state = "EXCLUDE"
    sun.light_linking.receiver_collection = rest
    if share > 0:
        own = bpy.data.objects.new("Sun on the gun", sun.data.copy())
        own.data.energy *= share
        own.rotation_euler = sun.rotation_euler
        collection("Look").objects.link(own)
        own.light_linking.receiver_collection = gun


def light(scene, s, players, stored=False, view=0.0):
    lamps(scene, s["lamps"])
    windows(s["windows"], s["windows_strength"], s["windows_colour"])
    if s["sun"] != "map" or s["sky"] != "map":
        day = daylight(s)
        steam(min(day, 0.12) if s["sun"] == "off" else day)
        smoke_glow(day)
        fog(day)
    # Recorded smoke has lights of its own, made for the map's stored light. Under any other it gets what everything gets.
    own_smoke = [o for o in scene.objects if o.type == "LIGHT" and o.name.startswith(SMOKE_LIGHTS)]
    if s["sun"] != "map" or not stored:
        for o in own_smoke:
            o.hide_render = o.hide_viewport = True
    suns = [o for o in scene.objects if o.type == "LIGHT" and o.data.type == "SUN" and o not in own_smoke]
    # A second sun only adds the first one's shine to walls lit by the map's stored light.
    shine = [o for o in suns if o.name.startswith("Sun shine")]
    own = next((o for o in suns if "Time of day" not in o.name and o not in shine), None)
    for o in suns:
        if o.data.animation_data:
            for f in list(o.data.animation_data.drivers):
                if f.data_path == "energy":
                    o.data.driver_remove("energy")
        if "Time of day" in o.name:
            o.data.energy = 0.0
            o.hide_render = o.hide_viewport = True
    if not stored:
        for o in suns:      # nothing else lights these walls now
            o.light_linking.receiver_collection = None
        for name, off in (("Authored map lights", False), ("Stationary light highlights", True),
                          (mapfix.SHINE, True)):
            c = bpy.data.collections.get(name)      # the lamps were in the stored light, all but their shine
            if c:
                c.hide_render = c.hide_viewport = off
        for o in shine:
            o.hide_render = o.hide_viewport = True
    if s["sun"] == "map":
        if own:
            for o in [own, *shine, *(o for o in own_smoke if o.name.startswith(SMOKE_LIGHTS[0]))]:
                o.data.energy = (o.data.energy or 4.0) * s["sun_strength"]
                o.data.color = tuple(a * b for a, b in zip(o.data.color, warmed(s["warmth"], s["sun_colour"])))
            aim = own.matrix_world.to_3x3() @ Vector((0, 0, 1))
        else:
            aim = toward_sun(s["direction"], s["height"])
    else:
        if s["sun"] == "shot":
            s = {**s, "direction": (sun_finder.best(scene, s["height"], toward_sun, s["sun_side"], s["any_light"]) + s["sun_turn"] + 180) % 360 - 180}
        for o in suns:
            o.hide_render = o.hide_viewport = True
        aim = toward_sun(s["direction"], s["height"])
        if s["sun"] != "off":
            data = bpy.data.lights.new("Sun", "SUN")
            data.energy = 4.5 * s["sun_strength"]
            data.color = warmed(s["warmth"], s["sun_colour"])
            sun = bpy.data.objects.new("Sun", data)
            sun.rotation_euler = aim.to_track_quat("Z", "Y").to_euler()
            collection("Look").objects.link(sun)
            own = sun
            if players["gun_sun"] != 1.0:
                sun_on_gun(sun, players["gun_sun"])
    if own and s["sun"] != "off":
        for o in [own, *(shine if s["sun"] == "map" else ())]:
            o.data.angle = math.radians(s["softness"])
    if players["show"] and players["light"] > 0:
        strength = own.data.energy if own and s["sun"] != "off" else 1.0
        lifelike.players(scene, {"toward": aim, "sun": {"strength": strength},
                                 "players": {"sun": 0.35 * players["light"], "front": 0.1 * players["light"]}})
    gun = bpy.data.collections.get("Gun")
    if gun and players["gun_light"] > 0:
        data = bpy.data.lights.new("Light on the gun", "SUN")
        data.energy, data.angle, data.color = 0.6 * players["gun_light"], math.radians(40), (1.0, 0.96, 0.9)
        lamp = bpy.data.objects.new(data.name, data)
        collection("Look").objects.link(lamp)
        lamp.parent, lamp.rotation_euler = scene.camera, (math.radians(-35), math.radians(-30), 0.0)    # over the left shoulder
        lamp.light_linking.receiver_collection = lamp.light_linking.blocker_collection = gun

    world = scene.world
    if s["sky"] == "map" and world and world.node_tree:
        for n in world.node_tree.nodes:
            if n.type == "BACKGROUND":
                k = Nodes(world.node_tree)
                strength = k.current(n.inputs["Strength"])
                k.put(n.inputs["Strength"], strength * s["sky_strength"] if isinstance(strength, float)
                      else k.math("MULTIPLY", strength, s["sky_strength"]))
        return
    # The map's own sky pieces would show in front of another sky.
    for o in [o for o in objects_in("Map") if o.type == "MESH" and any(
            w in o.name.lower() for w in ("blocker", "cloud", "sunglow", "sky_card"))]:
        bpy.data.objects.remove(o)
    if s["sky"] in SKIES:
        sky = dict(SKIES[s["sky"]])
        sky["strength"] *= s["sky_strength"]
        if sky.get("stars"):        # more light from the night sky, not bigger stars
            sky["stars"] /= max(1.0, s["sky_strength"])
        # The clouds break where the camera looks, unless the sun already stands about there.
        gap = toward_sun(view, 10)
        flat = [Vector((v.x, v.y)).normalized() for v in (aim, gap)]
        lifelike.world(scene, {"toward": gap if sky.get("gap") and flat[0].dot(flat[1]) < 0.5 else aim, "sky": sky})
        if "tint" in sky:
            k = Nodes(scene.world.node_tree)
            for b in [n for n in k.tree.nodes if n.type == "BACKGROUND"]:
                k.put(b.inputs["Color"], k.mix(k.current(b.inputs["Color"]), sky["tint"], 1.0, "MULTIPLY"))
        tint_sky(scene.world, s["sky_tint"])
        return
    world = bpy.data.worlds.new("Sky")
    world.use_nodes = True
    scene.world = world
    k = Nodes(world.node_tree)
    back = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    if s["sky"] == "real":
        sky = k.new("ShaderNodeTexSky")
        sky.sun_disc = False
        sky.sun_elevation = math.asin(max(-1.0, min(1.0, aim.z)))
        sky.sun_rotation = math.atan2(aim.x, aim.y)
        k.put(back.inputs["Color"], sky.outputs[0])
        back.inputs["Strength"].default_value = SKY * s["sky_strength"]
    elif s["sky"] == "eclipse":
        eclipse.sky(world.node_tree, back, aim, tuple(c * s["sky_strength"] for c in s["sky_colour"]))
    else:
        k.put(back.inputs["Color"], s["sky_colour"])
        back.inputs["Strength"].default_value = s["sky_strength"]
    tint_sky(world, s["sky_tint"])


def tint_sky(world, tint):
    k = Nodes(world.node_tree)
    for b in [n for n in world.node_tree.nodes if n.type == "BACKGROUND"] if min(tint) < 1 else ():
        k.put(b.inputs["Color"], k.mix(k.current(b.inputs["Color"]), tint, 1.0, "MULTIPLY"))



# Air and effects

def volume(name, colour, density, anisotropy=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    n = Nodes(m.node_tree)
    out, v = n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeVolumePrincipled")
    n.put(v.inputs["Color"], colour)
    n.put(v.inputs["Density"], density)
    n.put(v.inputs["Anisotropy"], anisotropy)
    n.put(out.inputs["Volume"], v.outputs[0])
    return m, n, v


def air(shot, s):
    if s["haze"] <= 0:
        return
    m, _, _ = volume("Haze", s["haze_colour"], 0.02 * s["haze"] ** 1.5, 0.55)
    places = to_blender(shot.camera)
    low, high = places.min(0) - (260, 260, 30), places.max(0) + (260, 260, 60)
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple((low + high) / 2))
    box = bpy.context.object
    box.name, box.scale, box.display_type = "Haze", tuple(high - low), "WIRE"
    box.data.materials.append(m)
    move_to(box, "Look")


def move_to(obj, name):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    collection(name).objects.link(obj)


def show_between(obj, first, last):
    """Visible from `first` to `last`, frames of the shot."""
    for frame, hidden in ((first - 1, True), (first, False), (last + 1, True)):
        obj.hide_render = obj.hide_viewport = hidden
        for path in ("hide_render", "hide_viewport"):
            obj.keyframe_insert(path, frame=frame)
    for curve in curves(obj):
        for key in curve.keyframe_points:
            if curve.data_path.startswith("hide"):
                key.interpolation = "CONSTANT"


def curves(item):
    a = item.animation_data
    if not a or not a.action:
        return []
    return [f for layer in a.action.layers for strip in layer.strips for bag in strip.channelbags for f in bag.fcurves]


def recorded_effects(s):
    """A recording brings its own smoke and fire: they are only thinned or left out."""
    made = bpy.context.scene.collection.children.get("Effects")
    for c in made.children_recursive if made else ():
        for kind in ("smoke", "fire"):
            if kind in c.name.lower() and not s[kind]:
                c.hide_render = c.hide_viewport = True
    for m in bpy.data.materials if s["smoke_density"] != 1.0 else ():
        for n in m.node_tree.nodes if m.node_tree else ():
            if n.type == "VALUE" and n.label == "Smoke density":
                n.outputs[0].default_value *= s["smoke_density"]
    if s["glow_fade"] > 0:
        soft_glows(bpy.context.scene.objects, s["glow_fade"])
    if s["muzzle_flash"] != 1.0:
        brighter([o for o in bpy.context.scene.objects if o.name.startswith("Flash ")], s["muzzle_flash"])
    flames = [o for o in bpy.context.scene.objects if o.name.startswith("Fire flames")]
    if s["fire_cover"] or tuple(s["fire_colour"]) != (1.0, 1.0, 1.0):
        solid_flames(flames, s["fire_cover"], s["fire_colour"])
    if s["fire_strength"] != 1.0:
        brighter([o for o in bpy.context.scene.objects if o.name.startswith(("Fire flames", "Fire light"))], s["fire_strength"])


def brighter(shots, times):
    """Recorded flames and their lamps, times as bright. A lamp's energy is keyed, so its colour is scaled."""
    for light in {o.data for o in shots if o.type == "LIGHT"}:
        light.color = [x * times for x in light.color]
    for m in own_materials(shots):
        for n in [n for n in m.node_tree.nodes if n.type == "EMISSION"]:
            times_strength(m.node_tree, n.inputs["Strength"], times)


def own_materials(shots):
    """Copies of the materials these objects use, now theirs alone: hits on the walls can use the same picture."""
    own = {}
    for o in shots:
        for slot in o.material_slots if o.type == "MESH" else ():
            m = slot.material
            if m and m.node_tree:
                own[m] = own.get(m) or m.copy()
                slot.material = own[m]
    return list(own.values())


def solid_flames(flames, cover, colour):
    """Recorded flames only add their light to what is behind them, so on ground in the sun they come out white, and
    stronger ones whiter still. Here a flame also hides what is behind it, the brighter the more, and takes a colour."""
    for m in own_materials(flames):
        if "Soft glow" in m.name:    # the bloom round the fire is light in the air: it hides nothing
            continue
        t, link = m.node_tree, m.node_tree.links.new
        emission = next((n for n in t.nodes if n.type == "EMISSION"), None)
        clear = next((n for n in t.nodes if n.type == "BSDF_TRANSPARENT"), None)
        if not emission or not clear or not emission.inputs["Color"].is_linked:
            continue
        light = emission.inputs["Color"].links[0].from_socket
        if cover and emission.inputs["Strength"].is_linked:     # the others hide what is behind them already
            bright = t.nodes.new("ShaderNodeSeparateColor")
            bright.mode = "HSV"
            link(light, bright.inputs[0])
            amount = t.nodes.new("ShaderNodeMath")
            amount.operation = "MULTIPLY"
            link(bright.outputs[2], amount.inputs[0])
            link(emission.inputs["Strength"].links[0].from_socket, amount.inputs[1])
            through = t.nodes.new("ShaderNodeMath")     # what is left of the light from behind; soft at the edges
            through.operation = "POWER"
            through.inputs[0].default_value = math.exp(-cover)
            link(amount.outputs[0], through.inputs[1])
            link(through.outputs[0], clear.inputs["Color"])
        # The burst of a molotov is a little green in the game's own pictures, and most colours would make that lime. So red is at
        # least as bright as green, and green at most 0.7 of red: a warm gold. A flame that is orange already stays as it is.
        parts, warm = t.nodes.new("ShaderNodeSeparateColor"), t.nodes.new("ShaderNodeCombineColor")
        most, limit, least = (t.nodes.new("ShaderNodeMath") for _ in range(3))
        most.operation, limit.operation, least.operation = "MAXIMUM", "MULTIPLY", "MINIMUM"
        limit.inputs[1].default_value = 0.7
        link(light, parts.inputs[0])
        link(parts.outputs[0], most.inputs[0])
        link(parts.outputs[1], most.inputs[1])
        link(most.outputs[0], warm.inputs[0])
        link(most.outputs[0], limit.inputs[0])
        link(limit.outputs[0], least.inputs[0])
        link(parts.outputs[1], least.inputs[1])
        link(least.outputs[0], warm.inputs[1])
        link(parts.outputs[2], warm.inputs[2])
        tint = t.nodes.new("ShaderNodeVectorMath")
        tint.operation = "MULTIPLY"
        tint.inputs[1].default_value = colour
        link(warm.outputs[0], tint.inputs[0])
        link(tint.outputs[0], emission.inputs["Color"])


def soft_glows(shots, fade):
    """The game's glow round a burst or a muzzle flash is a round card. It reaches nothing at its rim while still falling, and in
    a dark picture that shows as a disc with an edge. A power of it runs out gently instead."""
    done = set()
    for o in shots:
        for slot in o.material_slots if o.type == "MESH" else ():
            m = slot.material
            if not m or m in done or "Soft glow" not in m.name or not m.node_tree:
                continue
            done.add(m)
            t = m.node_tree
            for n in [n for n in t.nodes if n.type == "TEX_IMAGE"]:
                for wire in list(n.outputs["Alpha"].links):
                    p = t.nodes.new("ShaderNodeMath")
                    p.operation = "POWER"
                    p.inputs[1].default_value = 1.0 + fade
                    end = wire.to_socket
                    t.links.new(n.outputs["Alpha"], p.inputs[0])
                    t.links.new(p.outputs[0], end)


def times_strength(tree, socket, times):
    if not socket.is_linked:
        socket.default_value *= times
        return
    n = tree.nodes.new("ShaderNodeMath")
    n.operation = "MULTIPLY"
    n.inputs[1].default_value = times
    tree.links.new(socket.links[0].from_socket, n.inputs[0])
    tree.links.new(n.outputs[0], socket)


def effects(shot, s):
    if shot.doc["kind"] == "pov":
        return recorded_effects(s)
    for i, e in enumerate(shot.doc["effects"], 1):
        first, last = e["frames"]
        at = Vector(to_blender(e["at"]))
        if e["kind"] == "smoke" and s["smoke"]:
            smoke(shot, i, at, first, last, s["smoke_density"])
        elif e["kind"] == "fire" and s["fire"]:
            data = bpy.data.lights.new(f"Fire {i}", "POINT")
            data.color, data.energy, data.shadow_soft_size = (1.0, 0.35, 0.08), 900.0 * s["fire_strength"], 1.2
            o = bpy.data.objects.new(f"Fire {i}", data)
            o.location = at + Vector((0, 0, 0.8))
            collection("Effects").objects.link(o)
            show_between(o, first, last)
    if not s["grenades"]:
        return
    for i, g in enumerate(shot.doc["grenades"], 1):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07, segments=16, ring_count=8)
        o = bpy.context.object
        o.name = f"Grenade {i} ({g['kind']})"
        move_to(o, "Effects")
        m = bpy.data.materials.get("Grenade") or bpy.data.materials.new("Grenade")
        m.use_nodes = True
        b = surfaces(m)[0]
        b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (0.12, 0.14, 0.1, 1), 0.4
        o.data.materials.append(m)
        for f, p in enumerate(to_blender(g["path"]), g["first_frame"]):
            o.location = p
            o.keyframe_insert("location", frame=f)
        for c in curves(o):
            for k in c.keyframe_points:
                k.interpolation = "LINEAR"
        show_between(o, g["first_frame"], g["first_frame"] + len(g["path"]) - 1)


def smoke(shot, i, at, first, last, density):
    m, n, v = volume(f"Smoke {i}", (0.82, 0.84, 0.86), 0.0, 0.2)
    c = n.new("ShaderNodeTexCoord").outputs["Object"]
    length = n.new("ShaderNodeVectorMath", operation="LENGTH")
    n.put(length.inputs[0], c)
    noise = n.new("ShaderNodeTexNoise")
    n.put(noise.inputs["Vector"], c)
    n.put(noise.inputs["Scale"], 2.6)
    n.put(noise.inputs["Detail"], 5.0)
    edge = n.math("ADD", length.outputs["Value"], n.math("MULTIPLY", n.math("SUBTRACT", noise.outputs[0], 0.5), 0.55))
    n.put(v.inputs["Density"], n.math("MULTIPLY", n.math("SUBTRACT", 1.0, n.smooth(edge, 0.72, 0.95)), 2.2 * density))
    bpy.ops.mesh.primitive_ico_sphere_add(radius=1.0, subdivisions=3, location=at + Vector((0, 0, SMOKE_RADIUS * 0.45)))
    o = bpy.context.object
    o.name = f"Smoke {i}"
    o.data.materials.append(m)
    move_to(o, "Effects")
    grow, fade = max(1, round(0.7 * shot.fps)), max(1, round(1.5 * shot.fps))
    full = Vector((SMOKE_RADIUS, SMOKE_RADIUS, SMOKE_RADIUS * 0.8))
    for frame, size in ((first, 0.08), (first + grow, 1.0), (max(last - fade, first + grow + 1), 1.0), (last, 0.5)):
        o.scale = full * size
        o.keyframe_insert("scale", frame=frame)
    show_between(o, first, last)


# Camera

def camera(scene, shot, s):
    cam = scene.camera.data
    if s["zoom"] != 1.0:
        lens = [c for c in curves(cam) if c.data_path == "lens"]
        for c in lens:
            for k in c.keyframe_points:
                k.co.y *= s["zoom"]
                k.handle_left.y *= s["zoom"]
                k.handle_right.y *= s["zoom"]
        if not lens:
            cam.lens *= s["zoom"]
    scene.render.use_motion_blur = s["blur"] > 0
    scene.render.motion_blur_shutter = min(max(0.01, s["blur"]), 0.98)          # closed for a moment between two pictures: that's when figures jump
    scene.render.motion_blur_position = "CENTER"
    cam.dof.use_dof = s["focus"] != "off"
    if s["focus"] == "off":
        return
    cam.dof.aperture_fstop = s["fstop"]
    cam.dof.focus_distance = s["focus_distance"]
    if s["focus"] == "middle":
        for f, far in zip(*lifelike.focus_curve(scene)):
            cam.dof.focus_distance = far
            cam.dof.keyframe_insert("focus_distance", frame=f)
    if s["focus"] == "player":
        far = nearest_player(shot, s["focus_distance"], s["zoom"])
        for f in range(1, shot.frames + 1):
            cam.dof.focus_distance = float(far[f - 1])
            cam.dof.keyframe_insert("focus_distance", frame=f)


def nearest_player(shot, otherwise, zoom=1.0):
    """Metres to the nearest living player in the picture, per frame, smoothed over half a second."""
    pitch, yaw = np.radians(shot.camera_angles[:, 0]), np.radians(shot.camera_angles[:, 1])
    ahead = np.stack((np.cos(pitch) * np.cos(yaw), np.cos(pitch) * np.sin(yaw), -np.sin(pitch)), -1)
    edge = np.cos(np.arctan(np.tan(np.radians(shot.fov / 2)) * shot.size[0] / shot.size[1] * 0.75 / zoom))
    best = np.full(shot.frames, np.inf)
    for t in shot.tracks:
        away = np.array(t["pos"], float) + (0, 0, 50) - shot.camera
        far = np.linalg.norm(away, axis=1)
        seen = (np.array(t["alive"]) == 1) & (np.sum(away * ahead, 1) > far * edge) & (far > 24)
        best = np.where(seen & (far < best), far, best)
    known = np.flatnonzero(np.isfinite(best))
    if not len(known):
        return np.full(shot.frames, otherwise)
    best = np.interp(np.arange(shot.frames), known, best[known]) * UNIT
    half = max(1, shot.fps // 4)
    padded = np.pad(best, half, mode="edge")
    return np.convolve(padded, np.ones(2 * half + 1) / (2 * half + 1), "valid")


# Finish and quality

def finish(scene, shot, s):
    scene.view_settings.view_transform = s["tone"]
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    old = scene.compositing_node_group
    tree = bpy.data.node_groups.new("Finish", "CompositorNodeTree")
    tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    scene.compositing_node_group = tree
    scene.render.use_compositing = True
    if old is not None and old.users == 0:
        bpy.data.node_groups.remove(old)
    n = Nodes(tree)
    layers = n.new("CompositorNodeRLayers")
    layers.scene = scene
    image, alpha = layers.outputs["Image"], layers.outputs["Alpha"]
    if s["bloom"] > 0:
        g = n.new("CompositorNodeGlare")
        n.put(g.inputs["Image"], image)
        g.inputs["Type"].default_value = "Bloom"
        g.inputs["Threshold"].default_value = 1.0
        g.inputs["Strength"].default_value = 0.6 * s["bloom"]
        g.inputs["Size"].default_value = 0.6
        image = g.outputs["Image"]
    if s["lens"] > 0:
        d = n.new("CompositorNodeLensdist")
        n.put(d.inputs["Image"], image)
        d.inputs["Distortion"].default_value = 0.05 * s["lens"]
        d.inputs["Dispersion"].default_value = 0.012 * s["lens"]
        d.inputs["Fit"].default_value = True
        image = d.outputs["Image"]
    from . import rooms
    opened = rooms.open_up(scene, shot, s["indoors"]) if s["indoors"] else []
    if not any(stops for _, stops in opened):
        opened = []
    if s["exposure"] or opened:
        e = n.new("CompositorNodeExposure")
        n.put(e.inputs[0], image)
        e.inputs[1].default_value = s["exposure"]
        for frame, stops in opened:
            e.inputs[1].default_value = s["exposure"] + stops
            e.inputs[1].keyframe_insert("default_value", frame=frame)
        if opened:
            steady(tree)
            rooms.dim_haze(opened)
        image = e.outputs[0]
    if s["contrast"] != 1.0:
        # A power around middle grey, in linear light: grey stays where it is.
        p = n.new("ShaderNodeGamma")
        n.put(p.inputs[0], image)
        p.inputs[1].default_value = s["contrast"]
        k = 0.18 ** (1 - s["contrast"])
        image = n.mix(p.outputs[0], (k, k, k), 1.0, "MULTIPLY")
    if s["saturation"] != 1.0:
        h = n.new("CompositorNodeHueSat")
        n.put(h.inputs[0], image)
        h.inputs["Saturation"].default_value = s["saturation"]
        image = h.outputs[0]
    if s["tint"] != [1.0, 1.0, 1.0]:
        image = n.mix(image, s["tint"], 1.0, "MULTIPLY")
    if s["vignette"] > 0 or s["grain"] > 0:
        where = n.new("CompositorNodeImageCoordinates")
        n.put(where.inputs[0], layers.outputs["Image"])
    if s["vignette"] > 0:
        x, y, _ = n.split(where.outputs["Normalized"])
        dx, dy = n.math("SUBTRACT", x, 0.5), n.math("SUBTRACT", y, 0.5)
        r = n.math("SQRT", n.math("ADD", n.math("MULTIPLY", dx, dx), n.math("MULTIPLY", dy, dy)))
        dark = n.math("SUBTRACT", 1.0, n.math("MULTIPLY", n.smooth(r, 0.3, 0.75), s["vignette"]))
        image = n.mix(image, grey(n, dark), 1.0, "MULTIPLY")
    if s["grain"] > 0:
        w = n.new("ShaderNodeTexWhiteNoise", noise_dimensions="4D")
        n.put(w.inputs["Vector"], where.outputs["Pixel"])
        w.inputs["W"].driver_add("default_value").driver.expression = "frame"
        speck = n.math("ADD", 1.0, n.math("MULTIPLY", n.math("SUBTRACT", w.outputs["Value"], 0.5), 0.35 * s["grain"]))
        image = n.mix(image, grey(n, speck), 1.0, "MULTIPLY")
    a = n.new("CompositorNodeSetAlpha")
    n.put(a.inputs["Image"], image)
    n.put(a.inputs["Alpha"], alpha)
    n.put(n.new("NodeGroupOutput").inputs[0], a.outputs[0])


def steady(tree):
    """Straight lines between the keys: Blender's own curves swing past them."""
    for c in curves(tree):
        for k in c.keyframe_points:
            k.interpolation = "LINEAR"


def grey(n, value):
    c = n.new("ShaderNodeCombineXYZ")
    for k in range(3):
        n.put(c.inputs[k], value)
    return c.outputs[0]


def rough(s):
    """Draft: small and grainy, to check the camera and timing. A little wrong blur on a gun matters less there than twice the wait."""
    return s["scale"] <= 50 and s["samples"] <= 8


def quality(scene, shot, s, stored=False, stormy=False, again=False):
    """`again`: the look is already on. The scene then says itself whether the map's stored light is used and how haze is drawn, and both stay."""
    was = scene.cycles.diffuse_bounces, scene.cycles.volume_biased
    if again:
        stored = was[0] == 0
    r = scene.render
    r.engine = "CYCLES" if s["engine"] == "cycles" else "BLENDER_EEVEE"
    # Video needs even sides.
    r.resolution_x, r.resolution_y = (max(4, round(v * s["scale"] / 200) * 2) for v in shot.size)
    r.resolution_percentage = 100
    r.fps, r.fps_base = shot.fps, 1.0
    scene.frame_start, scene.frame_end, scene.frame_step = 1, shot.frames, 1
    r.use_persistent_data = True
    r.film_transparent = False
    r.use_stamp = False
    c = scene.cycles
    scene["sightline_card"] = s["card"]     # render.use_gpu reads it, also on another computer
    scene["sightline_rough"] = rough(s)     # and render.nothing_kept this
    c.samples, c.max_bounces = s["samples"], s["bounces"]
    c.glossy_bounces = s["bounces"]
    c.diffuse_bounces = 0 if stored else s["bounces"]     # the stored light holds them all
    c.transmission_bounces = max(4, s["bounces"])
    # Every cut-out leaf in front of the ground takes one; past the limit a ray comes back black, as black clumps of grass.
    c.transparent_max_bounces = max(c.transparent_max_bounces, 128)    # a recorded fire needs more
    c.volume_bounces = 0
    # Even haze in 9.6 s a frame instead of 17.4, and it looks the same. Thick smoke turns flat and brighter with it, so that keeps the slow way.
    smoky = shot.doc["kind"] == "pov" or any(e["kind"] == "smoke" for e in shot.doc["effects"])
    c.volume_biased = was[1] if again else not (smoky or stormy)     # and lightning in haze comes out wrong
    # Among a map's two hundred lamps the light tree all but misses the muzzle flash's lamp on the gun and hands.
    c.use_light_tree = shot.doc["kind"] != "pov"
    c.use_adaptive_sampling, c.adaptive_threshold = True, 0.02
    c.use_denoising, c.denoiser = s["denoise"], "OPENIMAGEDENOISE"
    c.denoising_use_gpu = True      # on a PC's processor it took longer than drawing the frame; render.use_gpu turns it off on a Mac
    # The noise changes per frame but is the same for a frame on every machine.
    c.seed, c.use_animated_seed = 0, True
    c.sample_clamp_indirect = 8.0
    scene.eevee.taa_render_samples = s["samples"]


