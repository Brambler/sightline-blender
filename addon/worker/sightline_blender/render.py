"""Renders frames one by one, checks each, and makes the video. A frame without a valid record isn't done."""

import math
import os
import platform
import re
import shutil
import sys
import threading
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import programs, shadows
from .look import curves
from .files import CardFailed, Stop, if_whole, own, patient, sha256, swap, write_json


FLAT = 0.002        # a picture whose colours spread less than this shows nothing
WAYS = ("optix", "cuda", "hip", "metal", "oneapi")      # Cycles' names for the kinds of card, in small letters
NAMES = {"optix": "NVIDIA's OptiX", "cuda": "NVIDIA's CUDA", "hip": "AMD's HIP", "metal": "Apple's Metal", "oneapi": "Intel's oneAPI", "eevee": "Eevee"}
MAKERS = {"cuda": ("nvidia", "geforce", "quadro"), "metal": ("apple",), "hip": ("amd", "radeon"), "oneapi": ("intel",)}     # in a card's name
HELPS = ("A clip goes on with the kind it was begun with, because two can differ a little. Go on with it on the computer it was begun on, or update the graphics driver. "
         "A new version starts again with what works here.")
AUTO_OPTIX = False      # finished pictures of scenes whose doubled surfaces are parted (stacked.py), when the user chose nothing
CAREFUL = "Careful (CUDA)"      # as settings.json calls it


def size_of(scene):
    """What the scene is drawn at, in pixels."""
    r = scene.render
    return [r.resolution_x * r.resolution_percentage // 100, r.resolution_y * r.resolution_percentage // 100]


def optix_first(card, parted, preview=False):
    """On an NVIDIA card, is OptiX what these settings ask for? It is up to twice as fast. It can lose thin things
    far away, such as railings, in a scene whose doubled surfaces weren't all parted when it was made (before 0.3.4)."""
    return card == "optix" or card == "auto" and (preview or AUTO_OPTIX and bool(parted))


def way_of(device):
    """How a device draws, one of WAYS or "cpu", from the name that `use_gpu` gave it. None for another computer's. With Eevee it is the kind of
    card too, so that a clip isn't drawn half on a Mac ("eevee" where the card isn't known)."""
    name = str(device).rpartition("(")[2].rstrip(")").lower()
    if name == "eevee":
        return next((way for way, words in MAKERS.items() if any(w in str(device).lower() for w in words)), name)
    return name if name in (*WAYS, "eevee") else "cpu" if name == "no graphics card found" else None


SLOWLY = "Blender found no graphics card it can use, so the processor draws. That takes many times longer"


def use_gpu(preview=False, way=None):
    """The device that draws here. Returns its name. `way`: only this one of `way_of` will do, because a clip has pictures drawn in it; a
    CardFailed without it."""
    scene = bpy.context.scene
    if scene.render.engine != "CYCLES":
        device = eevee_card()
        if way and way_of(device) != way:
            raise cant(way)
        return device
    prefs = bpy.context.preferences.addons["cycles"].preferences
    first = optix_first(scene.get("sightline_card", "auto"), scene.get("sightline_parted"), preview)
    for kind in ((way,) if way else WAYS if first else ("cuda", "optix", *WAYS[2:])):
        if way == "cpu":
            break
        kind = kind.upper()
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.refresh_devices()
        cards = [d for d in prefs.devices if d.type == kind]
        if cards:
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            if kind == "METAL":
                # The card shares the Mac's memory. With the noise removed there too, 1920x1080 made a Mac swap. The processor takes no longer
                # there, and the picture is the same to 1 of 255. Not saved in the scene: it is up to the computer that draws.
                for each in bpy.data.scenes:
                    each.cycles.denoising_use_gpu = False
            return f"{cards[0].name} ({kind.capitalize()})"
    if way and way != "cpu":
        raise cant(way)
    scene.cycles.device = "CPU"
    return f"{platform.processor() or 'processor'} (no graphics card found)"


def cant(way):
    """`short`: for a clip that others go on with, where it is said among other things."""
    if way == "metal" and sys.platform != "darwin":
        error = CardFailed("This clip was begun on a Mac, with Apple's Metal, and one clip is never drawn by two kinds of graphics card. Go on with it under Render on with a Mac "
                           "chosen, or make a new version to draw it here.")
    else:
        error = CardFailed(f"This clip was begun with {NAMES.get(way, way)}, and this computer can't draw with it now. {HELPS}")
    error.short = f"This clip is drawn with {NAMES.get(way, way)}, and this computer can't do that now."
    return error


def eevee_card():
    """The card Eevee draws with; Stop when it is really the processor pretending to be one. Where the system doesn't name it, by what Cycles finds,
    because `way_of` needs its kind."""
    import gpu
    card = "unknown"
    try:
        gpu.init()
        card = gpu.platform.renderer_get() or card
    except (AttributeError, SystemError, RuntimeError):
        pass
    if any(w in card.lower() for w in ("llvmpipe", "lavapipe", "softpipe", "software", "swiftshader", "basic render")):
        raise Stop(f"Eevee has no graphics card here, only {card}. Use the Cycles renderer, or fix the graphics driver.")
    if way_of(f"{card} (Eevee)") == "eevee":
        card += f": {'Apple' if sys.platform == 'darwin' else nvidia_card() or 'no known maker'}"
    return f"{card} (Eevee)"


def nvidia_card():
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "CUDA"
    except TypeError:
        return None
    prefs.refresh_devices()
    return next((f"NVIDIA {d.name}" for d in prefs.devices if d.type == "CUDA"), None)


def look_at(path, size):
    """(mean brightness, spread) of a finished picture; Stop if it isn't a whole one of the right size."""
    raw = path.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n" or b"IEND" not in raw[-12:]:
        raise Stop(f"{path.name} isn't a whole picture.")
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        if tuple(image.size) != tuple(size):
            raise Stop(f"{path.name} is {image.size[0]}x{image.size[1]}, not {size[0]}x{size[1]}.")
        px = np.empty(len(image.pixels), np.float32)
        image.pixels.foreach_get(px)
        rgb = px.reshape(-1, image.channels)[:, :3]
        return round(float(rgb.mean()), 5), round(float(rgb.std()), 5)
    finally:
        bpy.data.images.remove(image)


def is_done(folder, frame, recipe):
    """The frame's record, if the picture is there, whole and made by this recipe. Busy if one of the two can't be read right now."""
    picture, record = folder / "frames" / f"{frame:06}.png", folder / "records" / f"{frame:06}.json"
    if not picture.is_file() or not record.is_file():
        return None
    r = if_whole(record)
    ok = r.get("recipe") == recipe and patient(lambda: r.get("size") == picture.stat().st_size and r.get("sha256") == sha256(picture), picture.name)
    return r if ok else None


def drawn(folder, frame):
    """The sum the frame's record gives, however the picture was drawn."""
    found = if_whole(folder / "records" / f"{frame:06}.json").get("sha256")
    return [found] if found else []


def order(frames, kills):
    """Kills, first, last and middle before the rest, so a mistake shows early."""
    first = [f for f in [*kills, frames[0], frames[-1], frames[len(frames) // 2]] if f in set(frames)]
    first = list(dict.fromkeys(first))
    return first + [f for f in frames if f not in set(first)]


def steady(scene):
    """Draw a sun as many weak ones in the same place: the same light, without speckles in haze.

    A point in the haze asks one lamp, picked at random, for its light. In a player's view every lamp has the same chance (look.quality says why),
    so a single sun among two hundred lamps is asked almost never, and where it is, that dot comes out two hundred times too bright.
    A wide sun is cut into small ones side by side: whole copies on top of each other speckle again, where light scattered in the haze hits them.
    """
    if not scene.get("sightline_steady") or scene.render.engine != "CYCLES" or scene.cycles.use_light_tree:
        return
    lamps = [o for o in scene.objects if o.type == "LIGHT" and not o.hide_render]
    many = min(200, len(lamps) // 2)
    for sun in lamps if len(lamps) > 6 else ():
        only = sun.light_linking.receiver_collection
        if sun.data.type != "SUN" or sun.get("sightline_shared") or only and only.name != "All but the gun":
            continue
        moves = sun.data.animation_data
        if moves and moves.drivers:
            continue
        sun.data = sun.data.copy()
        sun.data.energy /= many
        if sun.data.animation_data and sun.data.animation_data.action:
            sun.data.animation_data.action = sun.data.animation_data.action.copy()
            for curve in curves(sun.data):
                if curve.data_path == "energy":
                    for key in curve.keyframe_points:
                        for at in (key.co, key.handle_left, key.handle_right):
                            at.y /= many
        sun["sightline_shared"] = many
        wide = sun.data.angle
        still = not sun.parent and not sun.animation_data and not sun.constraints
        if still:
            sun.data.angle = min(wide, 1.25 * wide / math.sqrt(many))
        middle = sun.matrix_basis.copy()
        for i in range(many):
            one = sun.copy() if i else sun
            if i:
                scene.collection.objects.link(one)
            if still:
                turn = i * math.pi * (3 - math.sqrt(5))
                one.matrix_basis = middle @ Matrix.Rotation(wide / 2 * math.sqrt((i + 0.5) / many), 4,
                                                            Vector((math.cos(turn), math.sin(turn), 0.0)))


def nothing_kept(scene, rough=None):
    """Blender can keep its data from one picture to the next, which saves a few seconds each. But it doesn't clear all of the old blur: a mesh that
    didn't change keeps the one of the picture before, and a thing that has just appeared starts from where it was then (sync_object_motion_init and
    sync_geometry_motion in Blender 5.3's intern/cycles/blender). So a picture would depend on which one was drawn before it. Not saved in the scene.

    `rough`: a draft keeps the data all the same. Left out, the scene says so itself; one that says nothing is no draft."""
    if rough is None:
        rough = scene.get("sightline_rough") == 1 and scene.cycles.samples <= 8      # somebody may have raised them by hand
    if scene.render.engine == "CYCLES" and scene.render.use_motion_blur and not rough:
        scene.render.use_persistent_data = False


class Preparing:
    """Says so when the card's programs are being made ready, which can take minutes before the first picture of a computer. Blender tells
    (`Loading render kernels` in its status), so this is no guess. For NVIDIA's OptiX it happens once for each mix of a few things in a scene
    (`OptiXDevice::load_kernels`, `Scene::update_kernel_features`); ours only differ in the blur of what moves."""
    AFTER = 4       # seconds; when they are ready it takes less than one
    SAYS = "Getting the graphics card ready. This can take a few minutes, but only the first time"

    def __init__(self, job):
        self.job, self.timer, self.before = job, None, None

    def __enter__(self):
        bpy.app.handlers.render_stats.append(self.heard)
        return self

    def __exit__(self, *_):
        bpy.app.handlers.render_stats.remove(self.heard)
        self.over()

    def heard(self, *said):
        loading = any(isinstance(s, str) and "Loading render kernels" in s for s in said)
        if loading and not self.timer:
            self.timer = threading.Timer(self.AFTER, self.tell)
            self.timer.daemon = True
            self.timer.start()
        elif not loading and self.timer:
            self.over()

    def tell(self):
        self.before = self.job.state.get("message")
        self.job.tell(message=self.SAYS)

    def over(self):
        timer, self.timer = self.timer, None
        if timer:
            timer.cancel()
            timer.join()
        if self.before is not None:
            self.job.tell(message=self.before)
            self.before = None


def draw(first, device):
    """Blender draws the open scene's picture and writes it. A CardFailed when OptiX can't even draw the first one, but not for lack of memory:
    CUDA would need as much."""
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as error:
        why = " ".join(str(error).split())
        if first and way_of(device) == "optix" and "memory" not in why.lower():
            raise CardFailed(f"NVIDIA's OptiX couldn't start on this computer ({why[:200]}). {HELPS}") from None
        raise


def render(folder, frames, kills, recipe, job, device, told=None, quick=False):
    """Render the frames that aren't done yet into `folder`. Returns every frame's record.

    `told` is called after each with the frames there are and the newest one."""
    scene = bpy.context.scene
    steady(scene)
    shadows.settle(scene)
    if not quick:       # a preview may be a little off for being there sooner
        nothing_kept(scene)
    (folder / "frames").mkdir(exist_ok=True)
    (folder / "records").mkdir(exist_ok=True)
    r = scene.render
    r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "PNG", "RGB", "8"
    r.image_settings.compression = 30
    r.use_file_extension = False
    r.use_sequencer = False
    # Pictures would otherwise carry this PC's folders and the time.
    for note in [p.identifier for p in r.bl_rna.properties if p.identifier.startswith("use_stamp")]:
        setattr(r, note, False)
    size = size_of(scene)
    done = {f: rec for f in frames if (rec := is_done(folder, f, recipe))}
    todo = [f for f in order(frames, kills) if f not in done]
    times = []
    keep = None if folder == job.folder else own(job.folder)       # a job's own folder holds nothing of anybody's
    passes = Passes(folder, job.folder, keep)
    job.slowly = way_of(device) == "cpu"
    job.step("render", (f"Rendering {len(todo)} frames" if len(todo) == len(frames) else
             f"Rendering the {len(todo)} frames still missing of {len(frames)}") + (f". {SLOWLY}" if job.slowly else ""), done=len(done), total=len(frames))
    job.pace = None     # from here on the frames are counted
    for f in todo if not passes.nodes else passes.around(todo):
        job.check()
        start = time.time()
        part = folder / "frames" / f".{f:06}-{os.getpid()}.part.png"
        scene.frame_set(f)
        r.filepath = str(part)
        try:
            if times:
                draw(False, device)
            else:
                with Preparing(job):
                    draw(True, device)
                if way_of(device) == "optix":
                    programs.prepared(scene.render.use_motion_blur)
            mean, spread = look_at(part, size)
            if spread < FLAT:
                raise Stop(f"Frame {f} came out as one flat colour. Something hides the scene from the camera.")
            picture = folder / "frames" / f"{f:06}.png"
            passes.place(f)
            swap(part, picture) if keep is None else keep.put(part, picture, drawn(folder, f))
        finally:
            part.unlink(missing_ok=True)
        times.append(time.time() - start)
        done[f] = {"frame": f, "recipe": recipe, "size": picture.stat().st_size, "sha256": sha256(picture),
                   "brightness": mean, "spread": spread, "seconds": round(times[-1], 2), "device": device,
                   "blender": bpy.app.version_string}
        record = folder / "records" / f"{f:06}.json"
        write_json(record, done[f]) if keep is None else keep.write_json(record, done[f], by_name=True)
        # The first frame also loads the scene onto the card.
        pace = float(np.median(times[1:] or times))
        left = len(frames) - len(done)
        job.tell(message=f"Frame {len(done)} of {len(frames)}{', drawn by the processor' if job.slowly else ''}", done=len(done), total=len(frames),
                 latest=picture.relative_to(job.folder).as_posix(), seconds_left=round(pace * left),
                 seconds_per_frame=round(pace, 2))
        if told:
            told(set(done), f)
    return [done[f] for f in sorted(done)]


def writers(scene):
    """The scene's File Output nodes that aren't muted. A group used twice is one tree."""
    from .parcel import trees
    return list({n.as_pointer(): n for t in trees(scene) for n in t.nodes if n.bl_idname == "CompositorNodeOutputFile" and not n.mute}.values())


def quiet(scene):
    """No files from the scene's File Output nodes. Only in the open scene, which isn't saved after this."""
    for n in writers(scene):
        n.mute = True


class Passes:
    """What the scene's File Output nodes write, beside a finished frame. Blender would write it over whatever is there, and give every frame the
    same name when they are drawn one by one. So it goes into a folder of its own first, and from there to its place by the same rule as all."""

    def __init__(self, folder, root, keep):
        self.root, self.keep, self.nodes, self.moved = root, keep, writers(bpy.context.scene), {}
        self.work = root / f".work-passes-{os.getpid()}"
        if self.nodes:
            from .parcel import writes_inside
            writes_inside(root)
            ours = [self.ours(n, folder) for n in self.nodes]
            passes = folder / "passes"
            self.taken = {p.relative_to(passes).parts[0].lower() for p in ours if p and p != passes and p.is_relative_to(passes)}
            self.to = [p or self.into(n, folder) for n, p in zip(self.nodes, ours)]

    @staticmethod
    def written(node):
        return Path(os.path.normpath(bpy.path.abspath(node.directory))).resolve()

    def ours(self, node, folder):
        """The node's folder if it may write there itself, else None."""
        to, home = self.written(node), folder.resolve()
        if to.is_relative_to(home) and not (to != home and to.relative_to(home).parts[0].lower() in ("frames", "records", "preview")):
            return folder / to.relative_to(home)
        return None

    def into(self, node, folder):
        """Where its files go instead: always in the version that is drawn. A copy of its scene, or a node that names a folder by its full path, would
        otherwise replace what a finished version wrote there. The version's own folders for pictures are cleared or counted on, so not those either."""
        to = self.written(node)
        if to not in self.moved:
            name = to.name or "passes"
            name = next(n for n in (name, *(f"{name}-{i}" for i in range(2, 10**6))) if n.lower() not in self.taken)
            self.taken.add(name.lower())
            self.moved[to] = folder / "passes" / name
            print(f"The scene's node {node.name} writes into {to.relative_to(self.root.resolve()).as_posix()}, which isn't this version's to write in. "
                  f"Its files go into passes/{name} instead.")
        return self.moved[to]

    def around(self, frames):
        """The frames; the nodes are as they were as soon as the loop over them is left."""
        before = [n.directory for n in self.nodes]
        try:
            for i, n in enumerate(self.nodes):
                n.directory = str(self.work / str(i))
            yield from frames
        finally:
            for n, there in zip(self.nodes, before):
                n.directory = there
            shutil.rmtree(self.work, ignore_errors=True)

    def place(self, frame):
        for i, n in enumerate(self.nodes):
            counted = "#" in n.file_name + "".join(item.name for item in n.file_output_items)
            for part in sorted(p for p in (self.work / str(i)).rglob("*") if p.is_file()):
                to = self.to[i] / part.relative_to(self.work / str(i))
                if not (counted and re.search(rf"(?<!\d)0*{frame}(?!\d)", to.stem)):       # as Blender numbers them in an animation
                    to = to.with_name(f"{to.stem}{frame:04}{to.suffix}")
                to.parent.mkdir(parents=True, exist_ok=True)
                swap(part, to) if self.keep is None else self.keep.put(part, to)


def odd_frames(records):
    """Frames much brighter or darker than both neighbours: a flash, or a broken frame."""
    b = {r["frame"]: r["brightness"] for r in records}
    return [f for f in b if f - 1 in b and f + 1 in b and abs(b[f] - (b[f - 1] + b[f + 1]) / 2) >
            0.02 + 0.6 * abs(b[f + 1] - b[f - 1])]


def video(pictures, fps, out, level, keep, had=()):
    """An H.264 video from whole pictures, with Blender's own encoder, put in its place by `keep`. `had`: sums of the add-on's earlier ones. Leaves the open scene alone."""
    old = bpy.context.window.scene
    scene = bpy.data.scenes.new("Video")
    part = out.with_name(f".{out.stem}-{os.getpid()}.part{out.suffix}")
    try:
        bpy.context.window.scene = scene
        first = bpy.data.images.load(str(pictures[0]))
        width, height = first.size
        bpy.data.images.remove(first)
        r = scene.render
        r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, 100
        r.fps, r.fps_base = fps, 1.0
        scene.frame_start, scene.frame_end = 1, len(pictures)
        scene.view_settings.view_transform = "Standard"
        scene.sequencer_colorspace_settings.name = "sRGB"
        strip = scene.sequence_editor_create().strips.new_image("Frames", str(pictures[0]), channel=1, frame_start=1)
        for p in pictures[1:]:
            strip.elements.append(p.name)
        strip.colorspace_settings.name = "sRGB"
        r.use_sequencer, r.use_compositing = True, False
        r.image_settings.media_type = "VIDEO"
        r.image_settings.color_mode = "RGB"
        f = r.ffmpeg
        f.format, f.codec, f.audio_codec = "MPEG4", "H264", "NONE"
        f.constant_rate_factor = {"medium": "MEDIUM", "high": "HIGH", "lossless": "PERC_LOSSLESS"}[level]
        f.ffmpeg_preset, f.gopsize = "GOOD", max(1, fps // 2)
        r.use_file_extension = False
        r.filepath = str(part)
        bpy.ops.render.render(animation=True, scene=scene.name)
        if not part.is_file() or part.stat().st_size < 1000:
            raise Stop("Blender made no video from the frames.")
        clip = bpy.data.movieclips.load(str(part))
        found, shape = clip.frame_duration, tuple(clip.size)
        bpy.data.movieclips.remove(clip)
        if found != len(pictures) or shape != (width, height):
            raise Stop(f"The video has {found} frames of {shape}, not {len(pictures)} of {(width, height)}.")
        digest = keep.put(part, out, had)
        return {"file": out.name, "frames": found, "fps": fps, "size": [width, height], "bytes": out.stat().st_size, "sha256": digest}
    finally:
        bpy.context.window.scene = old
        bpy.data.scenes.remove(scene)
        Path(part).unlink(missing_ok=True)


def sheet(pictures, out, keep, columns=3, width=640):
    """One picture with several frames side by side, to judge a look at a glance."""
    tiles = []
    for p in pictures:
        image = bpy.data.images.load(str(p), check_existing=False)
        image.scale(width, max(1, round(width * image.size[1] / image.size[0])))
        px = np.empty(len(image.pixels), np.float32)
        image.pixels.foreach_get(px)
        tiles.append(px.reshape(image.size[1], image.size[0], 4)[::-1])
        bpy.data.images.remove(image)
    columns = min(columns, len(tiles))
    rows = -(-len(tiles) // columns)
    h, w = tiles[0].shape[:2]
    page = np.zeros((rows * h, columns * w, 4), np.float32)
    page[..., 3] = 1
    for i, t in enumerate(tiles):
        y, x = divmod(i, columns)
        page[y * h:(y + 1) * h, x * w:(x + 1) * w] = t
    image = bpy.data.images.new("sheet", columns * w, rows * h)
    image.pixels.foreach_set(page[::-1].ravel())
    part = out.with_name(f".{out.stem}-{os.getpid()}.part.png")
    image.filepath_raw, image.file_format = str(part), "PNG"
    image.save()
    bpy.data.images.remove(image)
    keep.put(part, out)
