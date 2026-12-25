"""Renders frames one by one, checks each, and makes the video. A frame without a valid record isn't done."""

import math
import os
import platform
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

from .look import curves
from .files import Stop, read_json, sha256, write_json


def use_gpu(preview=False):
    """The device Cycles draws with here. Returns its name. On an NVIDIA card OptiX can lose thin, see-through things far away,
    such as railings, which CUDA draws, so finished renders use CUDA unless the version's settings say otherwise."""
    scene = bpy.context.scene
    if scene.render.engine != "CYCLES":
        return eevee_card()
    prefs = bpy.context.preferences.addons["cycles"].preferences
    wish = scene.get("sightline_card", "auto")
    nvidia = ("OPTIX", "CUDA") if wish == "optix" or (wish == "auto" and preview) else ("CUDA", "OPTIX")
    for kind in (*nvidia, "HIP", "METAL", "ONEAPI"):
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
            return f"{cards[0].name} ({kind.capitalize()})"
    scene.cycles.device = "CPU"
    return f"{platform.processor() or 'processor'} (no graphics card found)"


def eevee_card():
    """The card Eevee draws with; Stop when it is really the processor pretending to be one."""
    import gpu
    try:
        gpu.init()
        card = gpu.platform.renderer_get()
    except (AttributeError, SystemError, RuntimeError):
        return "unknown (Eevee)"
    if any(w in card.lower() for w in ("llvmpipe", "lavapipe", "softpipe", "software", "swiftshader", "basic render")):
        raise Stop(f"Eevee has no graphics card here, only {card}. Use the Cycles renderer, or fix the graphics driver.")
    return f"{card} (Eevee)"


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


def other_way(a, b):
    """One was drawn with CUDA and the other with OptiX: their fences differ, so a clip never mixes them."""
    return {str(d).rpartition("(")[2] for d in (a, b)} == {"Cuda)", "Optix)"}


def is_done(folder, frame, recipe, device=None):
    """The frame's record, if the picture is there, whole and made by this recipe (and in `device`'s way)."""
    picture, record = folder / "frames" / f"{frame:06}.png", folder / "records" / f"{frame:06}.json"
    if not picture.is_file() or not record.is_file():
        return None
    try:
        r = read_json(record)
    except Stop:
        return None
    ok = r.get("recipe") == recipe and r.get("size") == picture.stat().st_size and r.get("sha256") == sha256(picture)
    return r if ok and not (device and other_way(r.get("device"), device)) else None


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


def render(folder, frames, kills, recipe, job, device, told=None):
    """Render the frames that aren't done yet into `folder`. Returns every frame's record.

    `told` is called after each with the frames there are and the newest one."""
    scene = bpy.context.scene
    steady(scene)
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
    size = (r.resolution_x * r.resolution_percentage // 100, r.resolution_y * r.resolution_percentage // 100)
    done = {f: rec for f in frames if (rec := is_done(folder, f, recipe, device))}
    todo = [f for f in order(frames, kills) if f not in done]
    times = []
    job.step("render", f"Rendering {len(todo)} frames" if len(todo) == len(frames) else
             f"Rendering the {len(todo)} frames still missing of {len(frames)}", done=len(done), total=len(frames))
    for f in todo:
        job.check()
        start = time.time()
        part = folder / "frames" / f".{f:06}-{os.getpid()}.part.png"
        scene.frame_set(f)
        r.filepath = str(part)
        try:
            bpy.ops.render.render(write_still=True)
            mean, spread = look_at(part, size)
            if spread < 0.002:
                raise Stop(f"Frame {f} came out as one flat colour. Something hides the scene from the camera.")
            picture = folder / "frames" / f"{f:06}.png"
            os.replace(part, picture)
        finally:
            part.unlink(missing_ok=True)
        times.append(time.time() - start)
        done[f] = {"frame": f, "recipe": recipe, "size": picture.stat().st_size, "sha256": sha256(picture),
                   "brightness": mean, "spread": spread, "seconds": round(times[-1], 2), "device": device,
                   "blender": bpy.app.version_string}
        write_json(folder / "records" / f"{f:06}.json", done[f])
        # The first frame also loads the scene onto the card.
        pace = float(np.median(times[1:] or times))
        left = len(frames) - len(done)
        job.tell(message=f"Frame {len(done)} of {len(frames)}", done=len(done), total=len(frames),
                 latest=picture.relative_to(job.folder).as_posix(), seconds_left=round(pace * left),
                 seconds_per_frame=round(pace, 2))
        if told:
            told(set(done), f)
    return [done[f] for f in sorted(done)]


def odd_frames(records):
    """Frames much brighter or darker than both neighbours: a flash, or a broken frame."""
    b = {r["frame"]: r["brightness"] for r in records}
    return [f for f in b if f - 1 in b and f + 1 in b and abs(b[f] - (b[f - 1] + b[f + 1]) / 2) >
            0.02 + 0.6 * abs(b[f + 1] - b[f - 1])]


def video(pictures, fps, out, level):
    """An H.264 video from whole pictures, with Blender's own encoder. Leaves the open scene alone."""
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
        os.replace(part, out)
        return {"file": out.name, "frames": found, "fps": fps, "size": [width, height], "bytes": out.stat().st_size,
                "sha256": sha256(out)}
    finally:
        bpy.context.window.scene = old
        bpy.data.scenes.remove(scene)
        Path(part).unlink(missing_ok=True)


def sheet(pictures, out, columns=3, width=640):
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
    image.filepath_raw, image.file_format = str(out), "PNG"
    image.save()
    bpy.data.images.remove(image)
