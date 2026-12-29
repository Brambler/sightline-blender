"""One render's folder: its read-only shot and base, and its numbered versions."""

import datetime
import json
import os
import re
import shutil
import statistics
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import files, lifelike, look, pace, parcel, pov, programs, render, world
from .files import Busy, Cancelled, Stop, enough, from_sightline, if_whole, open_scene, patient, peak_memory, read_json, sha256, write_json, write_text
from .settings import BadSetting, Schema, differences, load_presets

MOST_FRAMES = 200_000        # more than half an hour at 100 frames a second

SEE_THROUGH = re.compile("glass|decal|overlay|wire|fence|cable|card|light_ray|sky")
PLANT = re.compile("foliage|leaf|leaves|branch|grass|tree|bush|ivy")
GROUND = re.compile("asphalt|gravel|concrete|pavement|cobble|brick|tile|dirt|soil|mud|sand|ground|rock|stone|blend")


def see_through(material):
    """Going by the game's name for it. Ground that has grass in its picture (`asphalt_gravel_grass`) is ground."""
    name = material.lower()
    return bool(SEE_THROUGH.search(name) or PLANT.search(name) and not GROUND.search(name))

CHANGE = '''"""Your changes to this version, run after settings.json is applied. Delete what you don't use.

scene   the open Blender scene (bpy.context.scene), in metres, z up
shot    what happens: shot.frames, shot.fps, shot.kills (frame, attacker, victim, at, from),
        shot.camera[frame - 1] (x, y, z) and shot.camera_angles[frame - 1] (pitch, yaw, roll), both CS2's
tools   helpers:
  tools.place(xyz)               a CS2 position as a Blender location: (y, -x, z) times 0.0254
  tools.player(3)                player 3's objects, and tools.map() the map's
  tools.key(item, "location", {1: (0, 0, 0), 60: (0, 0, 2)})    animate anything
  tools.material("Gold", (1, .7, .2), roughness=.2, metallic=1, glow=0)
  tools.add(obj)                 put a new object where it belongs, in the collection "Look"
  tools.seen(83, .7, .5)         the map at a place in frame 83's picture, 0 to 1 from the left and from the top:
                                 (location, direction the surface faces), or None for the sky
  tools.lamp(at, out, watts=60)  a lamp on a bracket there that lights up; at, out = tools.seen(...), on a wall
  tools.solid(middle, reach=50)  a mathutils BVHTree of the map within 50 m, without leaves, wires and glass:
                                 .ray_cast(from, direction) finds a wall, floor or roof

Good to know:
  The scene's collections are "Map" (in it "3D skybox", the far scenery, and "Authored map lights"), "Players" and
  "Look" (sky, haze, effects). Materials keep the game's names, so "grass" or "sheet_glass" finds them.
  A light of your own: bpy.data.lights.new(name, "POINT"), then tools.add(bpy.data.objects.new(name, light)). A few hundred
  watts reach across a yard. shot.kills[0]["at"] is where somebody was hit: tools.place turns it into a location.
  A sky of your own goes into scene.world's nodes. ShaderNodeTexCoord's Generated output is the direction, z up.
  Frames are drawn in any order and on their own. Anything that moves needs keyframes or drivers. Particles, physics and
  other simulations come out wrong.
  scene.ray_cast tries every object for every ray: fine for ten rays, minutes for thousands. Use tools.solid for those.
  What you print goes to log.txt, with the time. This normally takes seconds.
  To find out where things are first, put the same function in another file and run it with `measure`: it renders and
  saves nothing.
"""


def change(scene, shot, tools):
    pass
'''


SKY_FILE = "sky.blend"      # in a version: the sky of the saved look it was made from


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].rstrip("-")


# What START_HERE.md says about the players, on a camera path and in a player view.
MOVES = ("They move by an estimate from the match recording: walking, running and crouching, but no shooting, jumping or falling.",
         "CS2 recorded this view, so the players, their weapons, the gun and hands, smoke, fire and hits move as they did in the game."
         " They are in the scene, not in `players.json`, which holds only where the players were.")


class Tools:
    """What change.py is given."""

    def __init__(self, scene):
        self.scene = scene

    @staticmethod
    def place(xyz):
        return tuple(float(v) for v in look.to_blender(xyz))

    @staticmethod
    def map():
        return look.objects_in("Map")

    @staticmethod
    def player(number):
        return [o for o in look.objects_in("Players") if look.player_of(o) == int(number)]

    @staticmethod
    def add(obj):
        look.move_to(obj, "Look")
        return obj

    @staticmethod
    def key(item, path, values, smooth=False):
        for frame, value in values.items():
            setattr(item, path, value)
            item.keyframe_insert(path, frame=frame)
        for c in look.curves(item):
            if c.data_path == path:
                for k in c.keyframe_points:
                    k.interpolation = "BEZIER" if smooth else "LINEAR"

    def seen(self, frame, x, y):
        scene, now_at = self.scene, self.scene.frame_current
        names = {o.name for o in self.map()}
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        camera = scene.camera.evaluated_get(graph)
        right_top, right_low, left_low, left_top = (camera.matrix_world @ c for c in camera.data.view_frame(scene=scene))
        eye = camera.matrix_world.translation.copy()
        way = (left_top.lerp(right_top, x).lerp(left_low.lerp(right_low, x), y) - eye).normalized()
        found, start = None, eye
        for _ in range(20):     # past players and what the look added
            hit, at, normal, _face, thing, _matrix = scene.ray_cast(graph, start, way, distance=1000)
            if not hit:
                break
            if thing.name in names:
                found = at.copy(), (-normal if normal.dot(way) > 0 else normal).normalized()
                break
            start = at + way * 0.02
        scene.frame_set(now_at)
        return found

    def solid(self, middle, reach=50.0):
        middle, points, faces = np.array(middle, float), [], []
        back = bpy.data.collections.get("3D skybox")
        far = {o.name for o in back.all_objects} if back else set()
        for o in self.map():
            if o.type != "MESH" or o.name in far or o.hide_render or not len(o.data.polygons):
                continue
            box = np.array([o.matrix_world @ Vector(c) for c in o.bound_box])
            if (box.max(0) < middle - reach).any() or (box.min(0) > middle + reach).any():
                continue
            mesh = o.data
            mesh.calc_loop_triangles()
            at, corners, slot = (np.empty(n, t) for n, t in (
                (len(mesh.vertices) * 3, np.float32), (len(mesh.loop_triangles) * 3, np.int32),
                (len(mesh.loop_triangles), np.int32)))
            mesh.vertices.foreach_get("co", at)
            mesh.loop_triangles.foreach_get("vertices", corners)
            mesh.loop_triangles.foreach_get("material_index", slot)
            keep = np.array([not (s.material and see_through(s.material.name)) for s in o.material_slots]
                            or [True])
            turn = np.array(o.matrix_world)
            at = at.reshape(-1, 3) @ turn[:3, :3].T + turn[:3, 3]
            p = at[corners.reshape(-1, 3)[keep[np.minimum(slot, len(keep) - 1)]]]
            p = p[((p.max(1) > middle - reach) & (p.min(1) < middle + reach)).all(1)]
            faces.append(np.arange(len(p) * 3).reshape(-1, 3) + 3 * sum(len(q) for q in points))
            points.append(p)
        if not points:
            return BVHTree.FromPolygons([], [])
        return BVHTree.FromPolygons(np.concatenate(points).reshape(-1, 3).tolist(), np.concatenate(faces).tolist(),
                                    all_triangles=True)

    def lamp(self, at, out, watts=60.0, colour=(1.0, 0.6, 0.28), name="Wall lamp"):
        at = Vector(at) + Vector(out) * 0.22
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.1, segments=20, ring_count=10, location=at)
        bulb = self.add(bpy.context.object)
        bulb.name = name
        bulb.data.materials.append(self.material(name + " glass", colour, glow=14.0))
        bulb.visible_shadow = False     # the light is inside it
        bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.24, radius2=0.05, depth=0.13, location=at + Vector((0, 0, 0.13)))
        shade = self.add(bpy.context.object)
        shade.name = name + " shade"
        shade.data.materials.append(self.material(name + " metal", (0.03, 0.03, 0.035), 0.5, 0.8))
        arm = Vector(out) * 0.24        # from the wall to the shade
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.018, depth=arm.length,
                                            location=at - arm / 2 + Vector((0, 0, 0.17)))
        bracket = self.add(bpy.context.object)
        bracket.name = name + " bracket"
        bracket.rotation_euler = arm.to_track_quat("Z", "Y").to_euler()
        bracket.data.materials.append(shade.data.materials[0])
        data = bpy.data.lights.new(name, "POINT")
        data.color, data.energy, data.shadow_soft_size = colour, watts, 0.1
        light = self.add(bpy.data.objects.new(name + " light", data))
        light.location = at - Vector((0, 0, 0.05))
        return light

    @staticmethod
    def material(name, colour, roughness=0.5, metallic=0.0, glow=0.0):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = look.surfaces(m)[0]
        b.inputs["Base Color"].default_value = (*colour, 1.0)
        b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = roughness, metallic
        b.inputs["Emission Color"].default_value = (*colour, 1.0)
        b.inputs["Emission Strength"].default_value = glow
        return m


# A base scene stays as it is when the add-on gets better, and what was wrong in the import stays in it. `parted` in its info came with 0.3.3, too.
BEFORE_033 = ("Imported before 0.3.3: a player can look see-through while they are killed. To import it anew, press Prepare this shot again, "
               "or render it in another folder. CS2 may have to record it again.")


def pictures_id(scene, way=None):
    """What all pictures of one clip have in common: the scene's sum, the code that draws them, the exact Blender and, once one is drawn, the
    `render.way_of` the card. Every .py counts, because which of them can change a picture is easy to get wrong, and a clip drawn again costs
    less than a mixed one."""
    code = [(p.name, p.read_bytes().replace(b"\r\n", b"\n")) for p in sorted(Path(__file__).resolve().parent.glob("*.py"))]
    return world.digest(scene, bpy.app.version_string, *(part for name, text in code for part in (name, text)), *([way] if way else []))


def whole_frame(small, large, samples):
    """Seconds a finished frame of this many samples takes, from two tries, each (its samples, counted at full size, its seconds)."""
    more = large[0] - small[0]
    each = max(0.0, large[1] - small[1]) / more if more > 0 else 0.0
    return large[1] + each * max(0, samples - large[0])


class Folder:
    def __init__(self, root, addon, own_presets=None):
        """`own_presets` is the folder of the user's own presets, when Sightline has one."""
        self.root = root
        self.addon = addon
        self.own_presets = Path(own_presets) if own_presets and Path(own_presets).is_dir() else None
        self.schema = Schema(addon / "settings.json")
        self.left_out, self.built, self.draws = {}, False, 0
        self.anew = False       # the user wants the shot imported again, though there is a base scene
        self.presets = load_presets(self.schema, addon / "presets", self.own_presets, self.left_out, strict=addon != root / "tools")
        if not (root / "shot" / "shot.json").is_file():
            raise Stop("This isn't a render folder: shot/shot.json is missing.")
        self.shot_doc = read_json(root / "shot" / "shot.json")
        if self.shot_doc.get("format") != "sightline-shot" or self.shot_doc.get("version") not in (1, 2):
            raise Stop("The shot was written by another version of Sightline. Update the Blender add-on.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", where if isinstance(where := self.shot_doc.get("map"), str) else ""):       # it becomes part of a path
            raise Stop("The shot's map has a name no map of CS2 has.")
        frames = self.shot_doc.get("time", {}).get("frames")
        if type(frames) is not int or not 1 <= frames <= MOST_FRAMES:
            raise Stop(f"The shot has to have between 1 and {MOST_FRAMES:,} frames.")
        size, number = self.shot_doc.get("size"), lambda v: type(v) in (int, float) and 0 < v <= 10_000
        if not (isinstance(size, list) and len(size) == 2 and all(type(v) is int and 16 <= v <= 16384 for v in size)
                and all(number(self.shot_doc["time"].get(k)) for k in ("fps", "tick_rate"))):
            raise Stop("shot/shot.json has a picture size or a speed no shot has.")
        self.about = read_json(addon / "worker.json")
        # The render's own copy, so its scenes find the pictures wherever the folder goes.
        lifelike.TEXTURES = root / "tools" / "textures"

    def blender_fits(self):
        want = self.about["blender"]
        low, high = (tuple(int(v) for v in want[k].split(".")) for k in ("min", "below"))
        if not low <= bpy.app.version[:2] < high:
            raise Stop(f"This needs Blender {want['min']}; this is Blender {bpy.app.version_string}.")

    # The guide and the tools kept with the render

    def guide(self, job=None):
        """Keep START_HERE.md and tools/ beside the render, so the folder can be worked on by itself."""
        tools = self.root / "tools"
        own = files.own(self.root)
        if self.addon != tools:
            if tools.is_dir() and not own.file.is_file():      # nobody knows what was changed in it
                own.aside(tools)
            tools.mkdir(exist_ok=True)
            (tools / "textures").mkdir(exist_ok=True)
            # Scenes read these, so they are added, never replaced. First of all, and from every folder set aside: an earlier run may have been cut off here.
            for place in (self.addon / "textures", *sorted(self.root.glob("tools-kept-*/textures"))):
                for picture in place.iterdir() if place.is_dir() else ():
                    if picture.is_file() and not (tools / "textures" / picture.name).exists():
                        own.copy(picture, tools / "textures" / picture.name)
            for part in ("worker", "folder", "pov"):
                own.clear(tools / part)
                (tools / part).mkdir(parents=True, exist_ok=True)
            # tools/presets isn't cleared: a look in it may be the last copy of one that this PC's Sightline no longer has.
            code = [f for part in ("worker", "presets", "folder") for f in (self.addon / part).rglob("*") if f.is_file() and f.parent.name != "__pycache__"]
            # Of the player views' builder, the one part that every look needs.
            for f in [*code, self.addon / "pov" / "stored_light.py", self.addon / "worker.json", self.addon / "settings.json"]:
                to = tools / f.relative_to(self.addon)
                self.renew(f, to)
            for name in ("run.cmd", "run.ps1", "run.sh"):
                own.copy(self.addon / "folder" / name, tools / name)
            self.keep_own(self.worn())
        self.mend(job)
        doc, have, worn = self.shot_doc, self.versions(), self.worn()
        finished = [v for v in have if if_whole(v / "receipt.json").get("status") == "done"] or have
        text = (self.addon / "folder" / "START_HERE.md").read_text(encoding="utf-8")
        for key, value in {
                "name": doc["name"], "map": doc["map"], "frames": doc["time"]["frames"], "fps": doc["time"]["fps"],
                "width": doc["size"][0], "height": doc["size"][1], "blender": self.about["blender"]["min"],
                "latest": finished[-1].name[:3] if finished else "001", "presets": "; ".join(
                    f"{label}: " + ", ".join(p["id"] for p in self.presets.values() if p["kind"] == kind and (p["id"] in worn or not self.own(p)))
                    for kind, label in self.schema.kinds.items()),
                "qualities": ", ".join(q["id"] for q in self.schema.doc["qualities"]),
                "moves": MOVES[doc["kind"] == "pov"],
                "settings": self.schema.listing()}.items():
            text = text.replace("{" + key + "}", str(value))
        own.write_text(self.root / "START_HERE.md", text)

    def mend(self, job=None):
        """A receipt that was damaged, by a PC that went off before the add-on had them written through, is made anew from the version's pictures: Sightline
        goes by it. One with every picture isn't `done`: only a render says that, once it has made the clip, and with every picture there it only does that."""
        for v in self.versions():
            if not (v / "receipt.json").is_file() or if_whole(v / "receipt.json"):
                continue
            print(f"{v.name}/receipt.json was damaged, so it is made anew", flush=True)
            try:
                (v / "receipt.json").chmod(0o666)       # one that is read-only can't be replaced
                self.recount(v, job=job)
            except (Busy, Cancelled):
                raise
            except (Stop, OSError, ValueError, LookupError, TypeError, AttributeError) as error:       # another version can still be worked with
                print(f"{v.name}: {type(error).__name__}: {error}", flush=True)

    def recount(self, version, there=None, job=None):
        """The receipt of a version nobody draws now, from the pictures it holds. `there`: those frames, if they are known."""
        every, ident = list(range(1, self.shot_doc["time"]["frames"] + 1)), if_whole(version / "scene.json").get("frames_id")
        if there is None:
            there, told = set(), 0.0
            for f in every if ident else ():
                if job and (now_ := time.monotonic()) - told > 1:       # a long clip takes a while
                    told = now_
                    job.step("open", "Counting the finished pictures", done=f - 1, total=len(every))
                if render.is_done(version, f, ident):
                    there.add(f)
        seen = if_whole(version / "preview" / "preview.json") if (version / "preview" / "sheet.png").is_file() else {}
        if there:
            shown = next(f for f in render.order(every, [k["frame"] for k in self.shot_doc["kills"]]) if f in there)
            self.receipt(version, len(there), picture=f"frames/{shown:06}.png")
        elif seen:
            self.receipt(version, 0, "preview", picture="preview/sheet.png", clip=seen.pop("video", None), **{k: v for k, v in seen.items() if k != "made"})
        else:
            self.receipt(version)

    def renew(self, source, to, theirs=False):
        """One of the add-on's files into tools/. A look the user changed there goes out of the presets' folder, or it would be a second one of its name.
        `theirs`: a look the user saved. Another one of that name may have come with the folder, and nobody else has it then."""
        own = files.own(self.root)
        to.parent.mkdir(parents=True, exist_ok=True)
        presets = self.root / "tools" / "presets"
        if to.is_relative_to(presets) and to.exists() and sha256(to) != sha256(source) and (theirs or not own.mine(to)):
            place = presets.with_name("-".join(("presets", *to.relative_to(presets).parts)))
            if not any(sha256(f) == sha256(to) for f in place.parent.glob(f"{place.stem}-kept-*{place.suffix}")):
                own.aside(to, place)
        own.copy(source, to)

    def own(self, preset):
        return self.own_presets in preset["path"].parents

    def worn(self):
        """The looks this folder's versions are made with."""
        return {i for v in self.versions() for i in (if_whole(v / "version.json").get("presets") or {}).values()}

    def keep_own(self, ids):
        """The user's own looks go along where a version wears them; the others are nobody else's business."""
        into = self.root / "tools" / "presets"
        for p in (self.presets[i] for i in ids if i in self.presets):
            if self.addon != self.root / "tools" and self.own(p):
                for f in filter(None, (p["path"], p["sky"])):
                    self.renew(f, into / p["kind"] / f.name, theirs=True)

    # Versions

    def versions(self):
        found = [d for d in (self.root / "versions").glob("[0-9][0-9][0-9]-*") if d.is_dir()]
        return sorted(found, key=lambda d: d.name)

    def version(self, name):
        """A version by number, by name, or `latest`."""
        have = self.versions()
        if name == "latest" and have:
            return have[-1]
        number = f"{int(name):03}" if str(name).isdigit() else None
        found = [d for d in have if d.name == name or (number and d.name.startswith(number + "-"))]
        if len(found) != 1:
            names = ", ".join(d.name for d in have) or "none yet"
            raise Stop(f"There is no version {name}. There are: {names}.")
        return found[0]

    def new(self, presets=(), quality=None, changes=(), parent=None, change=None, name=None, by="Sightline", note="",
            copy_scene=False, no_scene=False):
        """Make the next version's folder: values only, nothing rendered. Returns it. `no_scene`: it doesn't go on with an unused one that has its scene.

        `presets` are names, at most one of each kind. A kind that isn't named keeps the parent's values.
        """
        values, source, looks = self.schema.defaults(), None, {}
        if parent is not None:
            source = self.version(parent)
            values = self.schema.merge(values, read_json(source / "settings.json"))
            looks = dict(read_json(source / "version.json").get("presets") or {})
        else:
            for p in self.presets.values():    # the first of each kind, unless another is named
                looks.setdefault(p["kind"], p["id"])
        before, named = values, {}
        for name_ in presets:
            p = self.presets.get(name_)
            if p is None and name_ in self.left_out:
                raise BadSetting(f"The saved look {name_} can't be used: {self.left_out[name_]}.")
            if p is None:
                raise BadSetting(f"There is no preset {name_}. There are: {', '.join(self.presets)}.")
            if p["kind"] in named:
                raise BadSetting(f"{named[p['kind']]} and {name_} are both a {self.schema.kinds[p['kind']]}. Pick one.")
            named[p["kind"]] = name_
        for name_ in list(named.values()):      # a saved look brings its camera style, unless another is named
            for kind, other in self.presets[name_].get("with", {}).items():
                if self.presets.get(other, {}).get("kind") == kind:
                    named.setdefault(kind, other)
        looks.update(named)
        for name_ in (looks if source is None else named).values():
            values = self.schema.with_preset(values, self.presets[name_])
        if quality:
            values = self.schema.merge(values, self.schema.quality(quality))
        for c in changes:
            values = self.schema.merge(values, c)
        if copy_scene and (source is None or presets or quality or changes or change):
            raise Stop("--copy-scene goes with --from and nothing else: the scene is taken as it is.")
        if copy_scene and not (source / "scene.blend").is_file():
            raise Stop(f"{source.name} has no scene yet. Preview it first.")
        if copy_scene:
            parcel.before_opening(source / "scene.blend", self.root)
            state = read_json(source / "scene.json") if (source / "scene.json").is_file() else None
            if state and self.changed(source, state):
                if not self.by_hand(source):
                    raise Stop(f"{source.name}'s settings or its change.py changed since its scene was made. Preview it first.")
                note = note or f"The scene of {source.name} as it was made by hand. Its settings.json was changed after that, and this change isn't in the scene."
        if name:
            label = name
        elif named or source is None:
            plain = {}
            for p in self.presets.values():
                plain.setdefault(p["kind"], p["id"])
            picked = [self.presets[i]["label"] for k, i in looks.items() if i in self.presets and i != plain.get(k)]
            label = ", ".join(dict.fromkeys(picked)) or self.presets[plain[next(iter(self.schema.kinds))]]["label"]
        else:
            label = read_json(source / "version.json")["name"]
        mood = self.presets.get(named.get("mood") or ("" if source else looks.get("mood", "")), {})
        if "sun_from_camera" in mood and not any("direction" in c.get("light", {}) for c in changes):
            from . import keep_look
            yaw = keep_look.camera_yaw(look.Shot(self.root / "shot"))
            values["light"]["direction"] = round(keep_look.wrap(yaw + mood["sun_from_camera"]), 1)
        sky = source / SKY_FILE if source and "mood" not in named else mood.get("sky")
        script = None
        if change:
            script = Path(change).read_text(encoding="utf-8")
        elif source is not None and (source / "change.py").is_file():
            script = (source / "change.py").read_text(encoding="utf-8")
        versions = self.root / "versions"
        versions.mkdir(exist_ok=True)
        self.keep_own(looks.values())
        about = {"name": label, "by": by, "from": source.name if source else None, "presets": looks, "quality": quality,
                 "note": note}
        have = self.versions()
        if by == "Sightline" and script is None and not copy_scene and have and self.unused(have[-1], values, about) \
                and not (no_scene and (have[-1] / "scene.blend").exists()):
            return have[-1]    # the button pressed again after a stop: go on with that one
        last = max((int(d.name[:3]) for d in have), default=0)
        place = versions / f"{last + 1:03}-{slug(label) or 'version'}"
        folder = self.root / f".work-version-{os.getpid()}"         # it gets its place once it is whole
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        try:
            write_json(folder / "settings.json", values)
            if sky and sky.is_file():
                shutil.copyfile(sky, folder / SKY_FILE)
            if copy_scene:
                shutil.copyfile(source / "scene.blend", folder / "scene.blend")
                if state:
                    write_json(folder / "scene.json", {k: v for k, v in read_json(source / "scene.json").items() if k not in ("again", "shared")})      # of its pictures
                else:       # the file about it is lost, so it counts as the user's own work
                    found = sha256(folder / "scene.blend")
                    write_json(folder / "scene.json", {"format": "sightline-render-scene", "version": 1, "recipe": "", "sha256": found, "frames_id": pictures_id(found),
                                                       "by_hand": True, "blender": (world.info_of(self.root / "base") or {}).get("blender") or bpy.app.version_string})
                label, note = name or f"{label} by hand", note or f"A copy of {source.name} to change by hand in Blender."
            if script is not None or (by != "Sightline" and not copy_scene):
                write_text(folder / "change.py", script if script is not None else CHANGE)
            write_json(folder / "version.json", {
                "format": "sightline-render-version", "version": 1, "number": last + 1, "name": label, "made": now(),
                "by": by, "from": source.name if source else None, "presets": looks, "quality": quality, "note": note, "keeps_light": True,
                "labels": {i: self.presets[i]["label"] for i in looks.values() if i in self.presets} | (
                    {i: t for i, t in read_json(source / "version.json").get("labels", {}).items() if i in looks.values()} if source else {}),
                "changed": differences(self.schema, before, values) if source else []})
            for name_ in ("settings.json", "change.py", "version.json", SKY_FILE, "scene.blend"):       # a scene the user worked on stays theirs in the copy
                if (folder / name_).is_file():
                    files.flush(folder / name_)
                if (folder / name_).is_file() and not (name_ == "scene.blend" and self.by_hand(folder)):
                    files.own(self.root).note(f"versions/{place.name}/{name_}", sha256(folder / name_))
            if copy_scene:      # taken as it is, so these are the settings it goes with, whatever became of the base scene it was made from
                write_json(folder / "scene.json", {**read_json(folder / "scene.json"), "chosen": self.chosen(folder)})
            self.receipt(folder)
            try:
                files.move(folder, place)
            except OSError as error:
                raise Stop(f"Windows didn't let the new version be put in place ({type(error).__name__}). Start this again in a minute.") from None
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        return place

    def receipt(self, folder, done=0, status="partial", **more):
        """What the version holds, for Sightline: written before its first frame, now and then, and at the end.

        A run that is ended, or a PC that loses power, so leaves a version that can be finished."""
        about = read_json(folder / "version.json")
        labels = about.get("labels", {})
        have = {name: more.pop(name) for name in ("picture", "clip") if more.get(name)}
        doc = {"format": "sightline-render-receipt", "version": 2, "status": status,
               "producer": {"id": "blender", "version": self.about["version"]},
               "frames": {"done": done, "of": self.shot_doc["time"]["frames"]}, **have,
               "name": about["name"][:60], "by": "" if about["by"] == "Sightline" else about["by"][:40], "note": self.note_of(about, None if done >= self.shot_doc["time"]["frames"] else if_whole(folder / "scene.json").get("again")),
               "look": {kind: {"id": i, "label": labels.get(i, i)} for kind, i in about["presets"].items()},
               **self.scene_facts(folder), "made": now(), "details": more}
        write_json(folder / "receipt.json", doc)
        return doc

    def note_of(self, about, again=None):
        """What the version's card tells beside its name. What the import found out is known once there is a base. `again`: from `go_on`."""
        base = world.info_of(self.root / "base") or {}
        ours = [f"{again} pictures from before an update or from another kind of card are drawn again." if again else "",
                BEFORE_033 if base and not base.get("parted") and pov.wanted(self.shot_doc) and self.shot_doc.get("kills") else ""]
        ours = " ".join(filter(None, ours))
        rest, room = " ".join(filter(None, [about["note"], *base.get("notes", [])])), 299 - len(ours)
        return " ".join(filter(None, [rest[:room] if len(rest) <= room or room > 40 else "", ours]))

    @staticmethod
    def scene_facts(folder):
        """What a receipt says about the version's scene."""
        there = (folder / "scene.blend").is_file()
        return {"actions": ["edit", "save-look"] if there else ["save-look"], **({"scene": "scene.blend"} if there else {})}

    def tell_scene(self, folder):
        """The version has its scene now, and Sightline is told at once: its first picture may be far off, or never come."""
        file = folder / "receipt.json"
        said = if_whole(file)
        if said and said.get("status") != "done" and "scene" not in said:
            write_json(file, {**said, "note": self.note_of(read_json(folder / "version.json")), **self.scene_facts(folder)})

    def save_look(self, version, name, ident, into, local, job):
        """A version's look as a mood for other shots, in the empty folder `into`. Returns what to tell the user."""
        from . import keep_look
        _, values = self.scene(version, local, job)
        job.step("look", "Saving the look")
        return keep_look.save(self, version, values, name, ident, into)

    @staticmethod
    def unused(folder, values, about):
        """This very version, with no frame drawn yet, and nothing from another Blender?"""
        try:
            info, had = read_json(folder / "version.json"), read_json(folder / "settings.json")
            if (folder / "scene.json").is_file() and not Folder.fits(read_json(folder / "scene.json")):
                return False
        except Busy:        # no reason to make another one
            raise
        except Stop:
            return False
        return (had == values and all(info.get(k) == v for k, v in about.items()) and not (folder / "change.py").exists()
                and not any((folder / "records").glob("*.json")))

    # Making the scene

    def base(self, local, job, settings=None):
        """The base scene, built if it isn't there yet, or is gone, or was made by another Blender, or is wanted `anew`. Leaves it open."""
        found, blend = world.info_of(self.root / "base"), self.root / "base" / "scene.blend"
        if found and not local:
            self.same_blender(found)
        whole = (found and blend.is_file() and sha256(blend) == found["scene"]["sha256"]
                 and all((self.root / "base" / name).is_file() for name in found["textures"]))
        again = local and (local.get("recording") or not pov.wanted(self.shot_doc))      # can it be made again here? What was changed is kept then
        if found and not self.anew and (not local or blend.is_file() and self.fits(found) and (whole or not again)):
            if not whole and local and pov.wanted(self.shot_doc):
                raise pov.not_here("This shot's scene lost a picture or was changed, and its CS2 recording isn't here any more. Render it from Sightline again.")
            if not whole:
                raise Stop("Something in the folder base was changed or deleted. It must stay as it was made: put the original back.")
            job.step("open", "Opening the scene")
            parcel.before_opening(blend, self.root)
            open_scene(blend)
            parcel.check_opened(self.root)
            world.done_with_recording(local, job)       # the run that made the scene may have ended before it could say so
            return found
        if not local:
            raise Stop("This folder has no base scene yet. Start it from Sightline once: only that PC has the game's map.")
        if pov.wanted(self.shot_doc) and not local.get("recording"):
            raise pov.not_here()
        needs = self.about["needs"]
        # What draws the scene in a moment needs more than the import does; one that is only packed doesn't. And `room`, once it is known what the map needs.
        enough(self.root, needs["import_gb"], 2, self.draws or needs["import_gb"])
        made = world.build(self.root, local, job, settings or {"texture_size": 1024}, needs)
        self.built, self.anew = True, False
        return made

    @staticmethod
    def fits(info):
        return str(info.get("blender")).split(".")[:2] == bpy.app.version_string.split(".")[:2]

    def same_blender(self, info):
        if not self.fits(info):
            raise Stop(f"This render was made with Blender {info.get('blender')}; this is {bpy.app.version_string}. "
                       "A different Blender can draw it differently, so it isn't used.")

    def recipe(self, folder, base=None):
        """Changes when anything the scene is made from changes. `base`: from which base scene, when it isn't today's."""
        script = folder / "change.py"
        base = base or read_json(self.root / "base" / "info.json")["scene"]["sha256"]
        sky = folder / SKY_FILE
        return world.digest(base, json.dumps(read_json(folder / "settings.json"), sort_keys=True),
                            script.read_bytes().replace(b"\r\n", b"\n") if script.is_file() else b"",
                            *([sky.read_bytes()] if sky.is_file() else []))

    @staticmethod
    def by_hand(folder):
        """Did the user work on this version's scene, or can't that be known? Its `scene.json` says so once they were seen to."""
        state, blend = if_whole(folder / "scene.json"), folder / "scene.blend"
        if state.get("by_hand", True) or not blend.is_file():
            return True
        return patient(lambda: sha256(blend), f"The scene of {folder.name}") != state.get("sha256")

    @staticmethod
    def clip_of(folder):
        """The sum of the clip the version's receipt tells of."""
        try:
            return [if_whole(folder / "receipt.json")["details"]["video"]["sha256"]]
        except (LookupError, TypeError):
            return []

    @staticmethod
    def chosen(folder):
        """Changes when the version's own settings, code or sky do."""
        script, sky = folder / "change.py", folder / SKY_FILE
        return world.digest(json.dumps(read_json(folder / "settings.json"), sort_keys=True),
                            script.read_bytes().replace(b"\r\n", b"\n") if script.is_file() else b"", *([sky.read_bytes()] if sky.is_file() else []))

    def changed(self, folder, state):
        """Did the version's settings, code or sky change since its scene was made? `state` is its `scene.json`."""
        if "chosen" in state:           # its base scene may be another one by now: what this one was made with is what counts
            return state["chosen"] != self.chosen(folder)
        if base := world.info_of(self.root / "base"):
            return state["recipe"] not in [self.recipe(folder, of) for of in (None, *base.get("earlier", []))]
        return not self.by_hand(folder)     # it can't be known any more. Work done by hand is worth more than a setting that may be missing from it

    def scene(self, folder, local, job):
        """Open the version's scene, making it when it is missing or its settings changed. Returns its state."""
        state_file = folder / "scene.json"
        state = if_whole(state_file) or None        # a damaged one is as good as none: the scene is made anew, unless there are pictures of it
        blend, own = folder / "scene.blend", files.own(self.root)
        values = self.schema.merge(self.schema.defaults(), read_json(folder / "settings.json"))
        frames = any((folder / "frames").glob("*.png")) if (folder / "frames").is_dir() else False
        chosen = self.chosen(folder)
        found = sha256(blend) if state and blend.is_file() else None
        if found and found != state["sha256"] and own.mine(blend):       # put there by a run that ended before it could say so
            found = None
        if found:
            by_hand, changed = found != state["sha256"], self.changed(folder, state)
            if frames and by_hand:
                raise Stop(f"{folder.name} already has frames, and its scene was changed by hand since. Your scene is safe. To go on with it, click Edit in "
                           "Blender on its card: that makes a copy of your scene.", f"In the folder itself: new --from {folder.name[:3]} --copy-scene")
            if frames and changed:
                raise Stop(f"{folder.name} already has frames, and its settings changed since. "
                           f"Make a new version from it instead: new --from {folder.name[:3]}")
            if changed and (by_hand or state.get("by_hand", True)):
                raise Stop("Your scene is safe. You changed it by hand, so the new settings weren't put on it. To keep working on it, click Edit in Blender on "
                           "its card: that makes a copy of your scene, without the new settings.",
                           f"versions/{folder.name}/scene.blend is as it was saved, and its settings.json or change.py changed after that. Undo that change, go on "
                           f"with the scene in a copy (new --from {folder.name[:3]} --copy-scene), or put the new settings on a new version (new --from {folder.name[:3]}).")
            if not changed:
                job.step("open", "Opening the scene")
                parcel.before_opening(blend, self.root)
                open_scene(blend)
                parcel.check_opened(self.root)
                self.same_blender({"blender": state["blender"]})
                parcel.still(blend, found)
                if by_hand:         # the file stays as the user saved it, to the last byte
                    state.update(sha256=found, by_hand=True, frames_id=pictures_id(found))
                size = render.size_of(bpy.context.scene)
                if by_hand or "chosen" not in state or state.get("size") != size:
                    state["size"] = size
                    write_json(state_file, {"chosen": chosen, **state})
                self.tell_scene(folder)
                world.done_with_recording(local, job)       # not needed for this one
                return state, values
        if frames:
            why = f"{folder.name} has frames but not the scene they came from. Make a new version from it."
            lost = pov.wanted(self.shot_doc) and not (self.root / "base" / "scene.blend").is_file()      # and nothing to make a new one from
            raise pov.not_here(why) if lost else Stop(why)
        script = folder / "change.py"
        if script.is_file() and from_sightline():      # a render folder is treated like a download
            raise Stop(f"{folder.name} has code of its own, change.py, which Sightline doesn't run. If this folder is yours, or you trust "
                       f"whoever made it with your PC, run tools\\run.cmd preview {folder.name[:3]} in it once; Sightline can go on from there.")
        if not lifelike.TEXTURES.is_dir():
            self.guide()
        self.base(local, job)
        # Read again: a map's first import takes long enough to change them. What is written down is what was read here, not what is there later.
        values = self.schema.merge(self.schema.defaults(), read_json(folder / "settings.json"))
        chosen, recipe = self.chosen(folder), self.recipe(folder)
        shot = look.Shot(self.root / "shot")
        job.step("look", "Applying the look")
        if (folder / SKY_FILE).is_file():
            parcel.before_opening(folder / SKY_FILE, self.root)
        look.apply(shot, values, folder / SKY_FILE if (folder / SKY_FILE).is_file() else None)
        parcel.check_opened(self.root)                 # the look's sky is a scene too
        if script.is_file():
            job.step("change", "Running change.py (what it prints is in log.txt)")
            self.run_change(script, shot)
            # Versions made before this was kept are drawn as they always were: up to 7% brighter indoors with the map's own light.
            look.quality(bpy.context.scene, shot, values["quality"], again=read_json(folder / "version.json").get("keeps_light", False))
        job.step("save", "Saving this version's scene")
        bpy.context.scene.pop("sightline_shot", None)       # the shot's name in the player's words, in base scenes from before: this one may go to other computers
        size = render.size_of(bpy.context.scene)
        part = folder / f".scene-{os.getpid()}.blend"
        world.save(part)
        found = own.put(part, blend, [state["sha256"]] if state and not state.get("by_hand", True) else [])
        # Written down before anything else: the user may have this scene open and save it from here on, and then it isn't the add-on's any more.
        state = {"format": "sightline-render-scene", "version": 1, "recipe": recipe, "chosen": chosen, "sha256": found,
                 "frames_id": pictures_id(found), "by_hand": False, "blender": bpy.app.version_string,
                 "blender_build": bpy.app.build_hash.decode(), "size": size}
        write_json(state_file, state)
        self.tell_scene(folder)
        for old in folder.glob(".scene-*.blend*"):
            old.unlink()
        # Blender still thinks it has the temporary name; textures are found from the right one.
        open_scene(blend)
        parcel.still(blend, found)
        self.note_changes(folder, values)
        return state, values

    @staticmethod
    def go_on(folder, frames, code=None, card=None):
        """Before more pictures of a version are drawn. A half-drawn one from before an update would become a clip of two kinds of
        pictures, so its older ones don't count any more and are drawn again. A finished version stays as it is.
        `code`: one that has every picture, but some from another computer that drew them with other code than this, isn't finished either.
        `card(way)`: gets the card ready and returns `render.way_of` it. With a way it has to be that one, because there are pictures that
        still count. The way is part of what a clip's pictures have in common, so what another kind of card drew doesn't count."""
        state = read_json(folder / "scene.json")
        there = {f: r for f in range(1, frames + 1) if (r := render.is_done(folder, f, state["frames_id"]))}
        if len(there) == frames and all(code in (None, r.get("drawing", code)) for r in there.values()):
            return state
        way = state.get("way")
        if card:        # `shared`: other computers may be drawing it that way, though nothing came back yet
            kept = way if (there or state.get("shared")) and state["frames_id"] == pictures_id(state["sha256"], way) else None
            try:
                way = card(kept)
            except files.CardFailed:
                # Sent to a Mac, and none came: what this PC draws now is a clip of its own kind, and late ones don't fit it. Not where this PC's own card is
                # only away for now, as while its driver is updated.
                if there or kept != "metal" or (way := card(None)) == "cpu":
                    raise
        now = pictures_id(state["sha256"], way)
        if (state["frames_id"], state.get("way")) != (now, way):
            state["frames_id"] = now
            state.pop("shared", None)
            state.update({"way": way} if way else {}, **({"again": len(there)} if there else {}))
            write_json(folder / "scene.json", state)
        return state

    def note_changes(self, folder, values):
        """version.json says what was changed by hand since the version was made, too."""
        info = read_json(folder / "version.json")
        parent = next((v for v in self.versions() if v.name == info.get("from")), folder) / "settings.json"
        if parent.parent != folder and (was := if_whole(parent)):
            changed = differences(self.schema, self.schema.merge(self.schema.defaults(), was), values)
            if changed != info.get("changed"):
                write_json(folder / "version.json", {**info, "changed": changed})

    def measure(self, folder, local, job, script):
        """Run a script on the version's scene without rendering or saving: to find out where things are."""
        self.scene(folder, local, job)
        job.step("change", "Running the script (what it prints is in log.txt)")
        self.run_change(script, look.Shot(self.root / "shot"))

    @staticmethod
    def run_change(script, shot):
        scope = {"__name__": "change", "__file__": str(script)}
        try:
            exec(compile(script.read_text(encoding="utf-8"), "change.py", "exec"), scope)
            if "change" not in scope:
                raise Stop("change.py has no change(scene, shot, tools).")
            scope["change"](bpy.context.scene, shot, Tools(bpy.context.scene))
        except Stop:
            raise
        except Exception as error:
            import traceback
            traceback.print_exc()
            line = next((t.lineno for t in reversed(traceback.extract_tb(error.__traceback__))
                         if t.filename == "change.py"), None)
            raise Stop(f"change.py stopped{f' at line {line}' if line else ''}: {type(error).__name__}: {error}") from None

    # Rendering

    def drawing_takes(self, folder, preview):
        """GB of memory Blender asks Windows for while it draws this version. OptiX (`render.use_gpu`) may have its programs to prepare first."""
        values, base = self.schema.merge(self.schema.defaults(), read_json(folder / "settings.json")), world.info_of(self.root / "base")
        q = values["quality"]
        optix = q["engine"] == "cycles" and render.optix_first(q["card"], base is None or base.get("parted"), preview)
        return self.about["needs"]["render_promised_gb"] + (2 if optix and programs.to_prepare(values["camera"]["blur"] > 0) else 0)

    def make(self, folder, local, job, preview=False, frames=None, make_video=True):
        """Render a version, or a quick preview of it. Returns its receipt."""
        started = time.time()
        needs, self.draws = self.about["needs"], self.drawing_takes(folder, preview)
        pictures = lambda: all((folder / "frames" / f"{f:06}.png").is_file() for f in frames or range(1, self.shot_doc["time"]["frames"] + 1))
        if (asked := (self.root / "base" / "info.json").is_file() and (preview or not pictures())):     # with every picture there it may be only the video
            enough(self.root, needs["render_gb"], 2, self.draws)
        job.pace = timing = self.pace(folder, local, preview, frames)
        state, values = self.scene(folder, local, job)
        if timing:
            timing.keep()
        if self.built and os.environ.get("SIGHTLINE_BLENDER_AGAIN"):
            raise files.Again
        if lost := world.lost_textures(self.root):
            raise Stop(f"{len(lost)} textures of this scene are missing from the render's folder, among them {lost[0]}. Make a new version on the PC "
                       "that has the game: that brings back the map's own.")
        shot = look.Shot(self.root / "shot")
        kills = [k["frame"] for k in shot.kills]
        every = list(range(1, shot.frames + 1))
        if preview:
            return self.preview(folder, values, shot, kills, frames, state, job)
        device = None

        def card(way):
            nonlocal device
            device = render.use_gpu(way=way)
            return render.way_of(device)

        state = self.go_on(folder, shot.frames, card=card)
        clip = self.clip_of(folder)         # before the receipt is written anew
        wanted = frames or every
        before = {f for f in every if f not in wanted and render.is_done(folder, f, state["frames_id"])}
        if not asked and not self.built and not all(f in before or render.is_done(folder, f, state["frames_id"]) for f in wanted):
            enough(self.root, needs["render_gb"], 2, self.draws)        # and the receipt keeps what it says
        self.receipt(folder, len(before))

        have, latest, last = set(before), None, 0.0

        def told(done, frame):
            nonlocal latest, last
            have.update(done)
            latest = frame
            if time.monotonic() - last > 2:      # not for every frame: a small one takes less than a second
                last = time.monotonic()
                keep()

        def keep():
            self.receipt(folder, len(have), picture=f"frames/{latest:06}.png" if latest else None)

        try:
            there = {f for f in wanted if (folder / "frames" / f"{f:06}.png").is_file()}       # by now, or on another computer
            try:
                records = render.render(folder, wanted, kills, state["frames_id"], job, device, told)
            except files.CardFailed as error:
                if any(render.is_done(folder, f, state["frames_id"]) for f in every):        # no way back for this one: they were drawn with it
                    raise
                print(error, flush=True)
                state = self.go_on(folder, shot.frames, card=lambda _: card("cuda"))
                job.step("render", "NVIDIA's OptiX couldn't start, so CUDA draws this clip. That takes about twice as long")
                records = render.render(folder, wanted, kills, state["frames_id"], job, device, told)
        except BaseException:       # a cancel too: what is finished is kept, and counted
            keep()
            raise
        done = [r for f in every if (r := render.is_done(folder, f, state["frames_id"]))]
        whole = len(done) == len(every)
        more = {"fps": shot.fps, "scene": state["sha256"], "edited_by_hand": state["by_hand"], "blender": bpy.app.version_string,
                   "device": device or next((r["device"] for r in done if r.get("device")), None), "seconds_rendering": round(sum(r.get("seconds", 0) for r in done), 1),
                   "seconds_this_run": round(time.time() - started, 1), "peak_memory_gb": peak_memory(), "odd_frames": render.odd_frames(done)}
        shown = next((f for f in [*kills, *wanted] if any(r["frame"] == f for r in done)), None)
        picture = f"frames/{shown:06}.png" if shown else None
        if whole and make_video and values["output"]["video"]:
            job.step("video", "Making the video")
            pictures = [folder / "frames" / f"{f:06}.png" for f in every]
            more["clip"], more["video"] = "clip.mp4", render.video(pictures, shot.fps, folder / "clip.mp4", values["output"]["video_quality"], files.own(self.root), clip)
        if whole:
            picks = pick(shot.frames, kills, 6)
            render.sheet([folder / "frames" / f"{f:06}.png" for f in picks], folder / "sheet.png", files.own(self.root))
            more["sheet"], picture = {"file": "sheet.png", "frames": picks}, "sheet.png"
        receipt = self.receipt(folder, len(done), "done" if whole else "partial", picture=picture, **more)
        if whole:    # Blender itself then refuses to save over it
            (folder / "scene.blend").chmod(0o444)
            self.guide()
        assert len(records) == len(wanted)
        if timing and len(drawn := [r["seconds"] for r in records if r["frame"] not in there]) > 1:
            timing.keep(statistics.median(drawn))
        return receipt

    def pace(self, folder, local, preview, frames):
        """The time this run takes, as far as it can be known before it starts; None for a player view that still needs its scene."""
        base = world.info_of(self.root / "base")
        has_base = bool(base) and not self.anew and self.fits(base) and (self.root / "base" / "scene.blend").is_file()
        if pov.wanted(self.shot_doc) and not has_base:
            return None
        q = self.schema.merge(self.schema.defaults(), read_json(folder / "settings.json"))["quality"]
        wanted = frames or range(1, self.shot_doc["time"]["frames"] + 1)
        count, scale, samples = sum(not (folder / "frames" / f"{f:06}.png").is_file() for f in wanted), q["scale"], q["samples"]
        if preview:     # and three more, to work out the time for the whole shot
            count, scale, samples = (len(frames) if frames else 4) + 3, max(10, scale // 2), min(16, samples)
        w, h = self.shot_doc["size"]
        cache, name = Path(local["cache"]) if local and local.get("cache") else None, self.shot_doc["map"]
        had = bool(cache) and any(d.is_dir() for d in cache.glob(f"{name}-*"))
        begins = "Saving this version" if (folder / "scene.blend").is_file() else "Opening the scene" if has_base else pace.NAMES[0]
        return pace.Pace(cache / "pace.json" if cache else None, name, had, count, w * h * (scale / 100) ** 2 * samples, begins)

    def preview(self, folder, values, shot, kills, frames, state, job):
        """Half-size, few samples, a handful of frames: to judge a look before the wait."""
        scene, out = bpy.context.scene, folder / "preview"
        files.own(self.root).clear(out)
        out.mkdir(exist_ok=True)
        quick = dict(values["quality"], samples=min(16, values["quality"]["samples"]),
                     scale=max(10, values["quality"]["scale"] // 2))
        look.quality(scene, shot, quick, again=True)
        picks = frames or pick(shot.frames, kills, 4)
        render.quiet(scene)     # a preview's passes would take the place of the finished frames' own
        had = sum(render.is_done(folder, f, state["frames_id"]) is not None for f in range(1, shot.frames + 1))
        means = state["way"] if had and state.get("way") else None      # what the finished pictures are drawn with
        try:
            records = render.render(out, picks, kills, state["frames_id"] + "-preview", job, render.use_gpu(True), quick=True)
        except files.CardFailed as error:
            print(error, flush=True)
            means = "cuda"
            records = render.render(out, picks, kills, state["frames_id"] + "-preview", job, render.use_gpu(way="cuda"), quick=True)
        pictures = [out / "frames" / f"{f:06}.png" for f in picks]
        times = [r["seconds"] for r in records]
        each = statistics.median(sorted(times)[:-1] or times)       # the slowest, the first one, also loads the textures
        made = {"frames": picks, "size": [scene.render.resolution_x, scene.render.resolution_y], "sheet": "preview/sheet.png", "seconds_per_frame": round(each, 2)}
        # How long a finished frame takes. These frames can't tell: an NVIDIA card draws them with OptiX, which can be twice as
        # fast as CUDA, if a finished frame uses that. So two more by the finished frames' own means: a small one with few samples and one
        # at full size. Their difference is what drawing costs, the rest is getting the scene ready, which any frame needs once.
        # Before them the small one once untimed: the first frame after the change of means also loads the scene onto the card.
        q = values["quality"]
        render.sheet(pictures[:12], out / "sheet.png", files.own(self.root), columns=2)
        job.step("render", "Working out the time for the whole shot", latest=(out / "sheet.png").relative_to(job.folder).as_posix())   # to look at meanwhile
        try:
            render.use_gpu(way=means)
        except files.CardFailed as error:       # begun with a card that isn't here: a look at it is still worth having
            print(error, flush=True)
            render.use_gpu()
        tries, small = [], (quick["scale"], min(4, q["samples"]))
        for i, (scale, samples) in enumerate((small, small, (q["scale"], min(8, q["samples"])))):
            look.quality(scene, shot, dict(q, samples=samples, scale=scale), again=True)
            render.nothing_kept(scene, look.rough(q))      # as for the finished frames
            scene.frame_set((picks[0] + i) % shot.frames + 1)       # another moment, set up anew
            started = time.monotonic()
            bpy.ops.render.render()
            tries.append((samples * (scale / q["scale"]) ** 2, time.monotonic() - started))
        made["seconds_for_all"] = round(shot.frames * whole_frame(*tries[1:], q["samples"]))
        run = picks[-1] - picks[0] + 1 == len(picks)
        if run and len(picks) >= 8:
            job.step("video", "Making the preview clip")
            render.video(pictures, shot.fps, out / "clip.mp4", "high", files.own(self.root))
            made["video"] = "preview/clip.mp4"
        files.own(self.root).write_json(out / "preview.json", dict(made, made=now()))
        # A version with frames of its own stays one that can be finished; its preview is only a look at it.
        return self.receipt(folder, had, "partial" if had else "preview", picture=made["sheet"], clip=made.pop("video", None), **made)


def pick(frames, kills, count):
    """Kills first, then evenly spread, in order."""
    spread = [1 + round((frames - 1) * k / (count - 1)) for k in range(count)]
    return sorted(set(list(dict.fromkeys([*kills, *spread]))[:count]))
