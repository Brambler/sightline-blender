"""The first picture of a shot whose map is still being prepared: map and camera in plain grey, players in orange, long before any surface is
there. It answers the question a player has while waiting, whether the shot is framed as they meant."""
import shutil
import tempfile
from pathlib import Path

import bpy

from . import files, render

PICTURE = "early.png"


def done_with(version, root):
    """The real pictures are there, so the early one can go. One that somebody put there stays."""
    try:
        if files.own(root).mine(version / PICTURE):
            (version / PICTURE).unlink(missing_ok=True)
    except (OSError, files.Stop) as error:      # somebody is looking at it: no reason to call a finished render failed
        print(f"The early picture stays: {error}")


def see_through(material):
    """Foliage, fences, glass, fog: in plain grey each would be a solid board in front of what is behind it. The map says so in the material itself,
    long before its pictures are read."""
    vmat = material.get("vmat") or {}
    how = vmat.get("IntParams") or {}
    return bool(how.get("F_ALPHA_TEST") or how.get("F_TRANSLUCENT")) or vmat.get("ShaderName") in ("csgo_glass.vfx", "csgo_effects.vfx")


def draw(scene, frames, to, keep):
    """These frames side by side, by Blender's plain engine. Nothing of it stays in the scene. `keep`: the render folder's files.Own."""
    r, light = scene.render, scene.display.shading
    size = r.resolution_x * r.resolution_percentage / 100, r.resolution_y * r.resolution_percentage / 100
    kind = r.image_settings
    kept = [(r, k) for k in ("engine", "resolution_x", "resolution_y", "resolution_percentage", "filepath", "use_file_extension", "use_compositing",
                             "use_sequencer", "use_motion_blur", "use_persistent_data", "film_transparent")]
    kept += [(kind, k) for k in ("media_type", "file_format", "color_mode", "color_depth", "compression")]
    kept += [(scene.view_settings, k) for k in ("view_transform", "look", "exposure", "gamma")]
    kept += [(light, k) for k in ("light", "color_type", "show_cavity", "show_shadows", "background_type", "background_color")]
    before = [(of, k, v if isinstance(v := getattr(of, k), (str, int, float, bool)) else tuple(v)) for of, k in kept if hasattr(of, k)]
    people = [o for name in ("Players", "Weapons") if (c := scene.collection.children.get(name)) for o in c.all_objects]
    before += [(o, "color", tuple(o.color)) for o in people]
    clear = {m for m in bpy.data.materials if see_through(m)}
    boards = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render and o not in set(people)
              and (used := [s.material for s in o.material_slots if s.material]) and clear.issuperset(used)]
    before += [(o, "hide_render", False) for o in boards]
    shown = scene.frame_current
    folder = Path(tempfile.mkdtemp(prefix=".work-early-", dir=to.parent))
    try:
        r.engine = "BLENDER_WORKBENCH"
        r.resolution_x, r.resolution_y, r.resolution_percentage = 640, max(2, round(640 * size[1] / size[0] / 2) * 2), 100
        r.use_file_extension = r.use_compositing = r.use_sequencer = r.use_motion_blur = r.use_persistent_data = r.film_transparent = False
        kind.media_type = "IMAGE"
        kind.file_format, kind.color_mode, kind.color_depth = "PNG", "RGB", "8"
        scene.view_settings.view_transform, scene.view_settings.exposure, scene.view_settings.gamma = "Standard", 0, 1
        scene.view_settings.look = "None"
        light.light, light.color_type, light.show_cavity, light.show_shadows = "STUDIO", "OBJECT", True, False
        light.background_type, light.background_color = "VIEWPORT", (0.12, 0.14, 0.17)
        for o in people:
            o.color = 1.0, 0.36, 0.08, 1.0
        for o in boards:
            o.hide_render = True
        pictures = []
        for f in frames:
            scene.frame_set(f)
            pictures.append(folder / f"{f:06}.png")
            r.filepath = str(pictures[-1])
            bpy.ops.render.render(write_still=True)
        render.sheet(pictures, to, keep, columns=2)
    finally:
        for of, k, v in sorted(before, key=lambda b: not isinstance(b[0], bpy.types.Object)):       # the objects first: a leaf that stayed hidden would be missing from every frame
            try:
                setattr(of, k, v)
            except (AttributeError, TypeError, RuntimeError, ReferenceError) as error:
                print(f"After the early picture {k} stays as it is: {error}")
        scene.frame_set(shown)
        shutil.rmtree(folder, ignore_errors=True)


def show(scene, frames, version, job):
    """Draw it into the version's folder and let Sightline show it. A PC that can't draw it goes on without."""
    try:
        draw(scene, frames, version / PICTURE, files.own(job.folder))
    except files.Cancelled:
        raise
    except (files.Stop, RuntimeError, OSError, TypeError, AttributeError, IndexError) as error:
        print(f"No early picture: {type(error).__name__}: {error}")
        return
    job.tell(latest=(version / PICTURE).relative_to(job.folder).as_posix())
