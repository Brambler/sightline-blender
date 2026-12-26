"""Builds a render's base scene: the map, the camera and the players, before any look is applied."""

import contextlib
import hashlib
import json
import mmap
import os
import re
import shutil
import sys
from pathlib import Path

import bpy
import zstandard

from . import absent, doors, doubles, eyes, families, mapfix, pov, take
from .files import Stop, file_of, open_scene, room, sha256, write_json

ZSTD = b"\x28\xb5\x2f\xfd"
CACHE_GB = 12      # one map takes 5 to 11
PATHS = re.compile(r"[A-Za-z]:[\\/]|/(?:home|Users|mnt|tmp)/")


@contextlib.contextmanager
def importer(folder):
    """SourceMVM's importer as a module, saving nothing by itself."""
    script = folder / "Python" / "blender"
    if not (script / "blender_take.py").is_file():
        raise Stop("The map importer (SourceMVM) isn't where the add-on expects it.")
    sys.path.insert(0, str(script))
    sys.dont_write_bytecode = True
    try:
        import blender_take
        blender_take.save_new_project = lambda output, packed: None
        yield blender_take
    finally:
        sys.path.remove(str(script))


def import_shot(render_dir, local, job, base, shot, scratch):
    """SourceMVM's import of the map, camera and players into the open file. Returns (players, players left out)."""
    csgo = Path(local["game"])                    # .../game/csgo
    vpk = csgo / "maps" / f"{shot['map']}.vpk"
    need = {"the map's file in CS2": vpk, "CS2's gameinfo.gi": csgo / "gameinfo.gi",
            "Source2Viewer-CLI": Path(local["source2viewer"])}
    for what, path in need.items():
        if not path.is_file():
            raise Stop(f"Can't find {what}.")
    cache = Path(local["cache"])
    cache.mkdir(parents=True, exist_ok=True)
    job.step("players", "Working out how the players move")
    count, left_out = take.write_take(render_dir / "shot", Path(local["models"]), scratch / "take")
    job.step("map", f"Loading {shot['map']}. The first time can take half an hour")
    args = ["--take", scratch / "take", "--output", scratch / "scene.blend", "--gameinfo", csgo / "gameinfo.gi",
            "--vrf", local["source2viewer"], "--cache", cache, "--map", vpk, "--engine", "cycles",
            "--max-texture", base["texture_size"]]
    tool = local.get("map_data_tool")
    if tool and Path(tool).is_file():
        # The light CS2 stored in the map: without it a room lit by it alone comes out nearly black.
        args += ["--map-data-tool", tool, "--baked-lighting"]
    with importer(Path(local["sourcemvm"])) as mvm:
        said = mvm.export_progress

        def tell(message):
            said(message)
            job.step("map", message)

        read, texture = [0], mvm.load_source_texture

        def counted(*args, **kwargs):
            read[0] += 1
            if read[0] % 10 == 1:
                job.step("map", f"Reading surface textures ({read[0]} so far)")
            return texture(*args, **kwargs)

        mvm.export_progress, mvm.load_source_texture = tell, counted
        mvm.main([str(a) for a in args])
        print("Eyes drawn on", eyes.apply(bpy.data.objects, eyes.loader(mvm, local, vpk)), "faces")
    return {"players": count, "players_without_a_model": left_out,
            "map_file": {"size": vpk.stat().st_size, "modified": int(vpk.stat().st_mtime)}}


def imported(render_dir, local, job, base, shot, scratch):
    """`import_shot`, or what it left when the last try stopped after it. The import is most of the wait."""
    if pov.wanted(shot):    # nothing is left behind: its smoke is in files beside it, and the recording is still there
        return pov.import_shot(render_dir, shot, local, job, base, scratch, importer), render_dir / ".imported"
    made = digest(json.dumps(base, sort_keys=True), "stored light, eyes", *(sha256(f) for f in sorted((render_dir / "shot").iterdir())),
                  bpy.app.version_string)
    # It names this PC's folders, so it stays out of the render folder where there is another place.
    ours = local.get("cache") and (Path(local["cache"]) / MARK).is_file()
    kept = Path(local["cache"]) / f"imported-{digest(str(render_dir), made)[:16]}" if ours else render_dir / ".imported"
    if ours:
        shutil.rmtree(render_dir / ".imported", ignore_errors=True)
    try:
        note = json.loads((kept / "facts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        note = {}
    if note.get("made") == made and (kept / "scene.blend").is_file():
        job.step("map", "Opening the map as it was imported before")
        open_scene(kept / "scene.blend")
        return note["facts"], kept
    facts = import_shot(render_dir, local, job, base, shot, scratch)
    shutil.rmtree(kept, ignore_errors=True)
    kept.mkdir()
    # A path written relative to the importer's own file would point nowhere once the scene is saved here.
    bpy.ops.file.make_paths_absolute()
    bpy.ops.wm.save_as_mainfile(filepath=str(kept / "scene.blend"), compress=True, relative_remap=False)
    write_json(kept / "facts.json", {"made": made, "facts": facts})
    return facts, kept


def build(render_dir, local, job, base, needs):
    """Import the shot into the open Blender file and save it as `base/scene.blend`."""
    shot = json.loads((render_dir / "shot" / "shot.json").read_text(encoding="utf-8"))
    out = render_dir / "base"
    if out.exists():
        raise Stop("This render already has a base scene.")
    for left in render_dir.glob(".work-*"):       # of an import that was ended; this folder has one run at a time
        shutil.rmtree(left, ignore_errors=True)
    if local.get("cache"):
        cache = Path(local["cache"])
        cache.mkdir(parents=True, exist_ok=True)
        had = any(d.is_dir() for d in cache.glob(f"{shot['map']}-*"))        # exported before, so little is added
        room([(render_dir, needs["folder_gb"]), (cache, 0 if had else needs["cache_gb"])])
        job.places.append(cache)
    scratch = render_dir / f".work-{os.getpid()}"
    scratch.mkdir()
    try:
        facts, kept = imported(render_dir, local, job, base, shot, scratch)
        absent.leave_out(shot, local)
        told = doors.apply(shot, local)
        job.step("textures", "Repairing the map's surfaces and lamps")
        mapfix.apply(bpy.context.scene, shot, local)
        job.step("textures", "Copying the textures into the render's folder")
        staged = scratch / "base"
        (staged / "textures").mkdir(parents=True)
        images = keep_textures(staged)
        mark_kills(bpy.context.scene, shot)
        clean_paths()
        job.step("textures", "Merging materials that look the same")
        doubles.part_all()
        materials = families.merge()
        bpy.context.scene["sightline_shot"] = shot["name"]
        job.step("save", "Saving the scene")
        blend = staged / "scene.blend"
        save(blend)
        info = {"format": "sightline-render-base", "version": 1, "blender": bpy.app.version_string,
                "blender_build": bpy.app.build_hash.decode(), "map": shot["map"], "settings": base,
                "scene": {"file": "scene.blend", "size": blend.stat().st_size, "sha256": sha256(blend)},
                "materials": {"imported": materials[0], "kept": materials[1]}, "textures": images, "notes": [told] if told else [],
                "shot": {f.name: sha256(f) for f in sorted((render_dir / "shot").iterdir()) if f.is_file()}, **facts}
        write_json(staged / "info.json", info)
        # Blender keeps the file it saved open under its old name; it is opened again from its real place.
        staged.rename(out)
        shutil.rmtree(kept, ignore_errors=True)
        for f in out.rglob("*"):
            if f.is_file():
                f.chmod(0o444)
        if local.get("cache"):
            trim_cache(Path(local["cache"]), local.get("cache_gb", CACHE_GB))
        open_scene(out / "scene.blend")
        return info
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def trim_cache(cache, most):
    """Keep the map cache under `most` GB, oldest first. It only saves time: a finished render never reads it.

    Only in the folder Sightline made for it, never Sightline's own file there or what a run has at work, and not while another run is on."""
    own = f"run-{os.environ.get('SIGHTLINE_BLENDER_PROGRAM')}"
    items = list(cache.iterdir()) if (cache / MARK).is_file() else []
    if any(i.name.startswith("run-") and i.name != own for i in items):
        return
    kept = []
    for item in items:
        if item.name == MARK or item.name.startswith(AT_WORK) or item.is_symlink() or item.is_junction():
            continue
        files = [f.stat() for f in item.rglob("*") if f.is_file()] if item.is_dir() else [item.stat()]
        kept.append((max((f.st_mtime for f in files), default=0.0), sum(f.st_size for f in files), item))
    total = sum(size for _, size, _ in kept)
    for _, size, item in sorted(kept, key=lambda k: (k[0], k[2].name)):
        if total <= most * 1e9:
            break
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
        else:
            item.unlink(missing_ok=True)
        total -= size


MARK = "sightline-folder.json"        # Sightline puts it in the folders it made for an add-on
AT_WORK = ("run-", "map-export-", "lightmap-export-", "light-probe-export-", "probe-export-", "sky-export-", "material-texture-")    # as in program/src/cache.rs


# Where a home folder's name is written, to the end of the text it is in.
HOME = re.compile(rb"(?:[A-Za-z]:[\\\\/]+Users[\\\\/]|/home/|/Users/|/root/)[^\0]{1,1023}(?=\0)")


def save(blend):
    """Save the open scene, compressed and without this user's folders in it."""
    for brush in [b for b in bpy.data.brushes if b.library]:    # Blender's own, linked by a path that is only right here
        bpy.data.brushes.remove(brush)
    drop_empty_libraries()
    # Written by hand: Blender's own remap leaves full paths alone once a file was saved before.
    for image in bpy.data.images:
        if image.filepath and not image.packed_file:
            image.filepath_raw = bpy.path.relpath(bpy.path.abspath(image.filepath),
                                                  start=str(blend.parent)).replace("\\", "/")
    raw = blend.with_name(f"{blend.name}.raw")
    try:
        if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(raw), compress=False, relative_remap=False):
            raise Stop("Blender couldn't save the scene. Is the disk full?")
        with raw.open("r+b") as f, mmap.mmap(f.fileno(), 0) as data:
            for m in list(HOME.finditer(data)):    # Blender notes where each file was saved
                data[m.start():m.end()] = bytes(m.end() - m.start())
        with raw.open("rb") as f, blend.open("wb") as out:
            zstandard.ZstdCompressor(level=3, threads=-1).copy_stream(f, out)
    finally:
        raw.unlink(missing_ok=True)


def lost_textures(root):
    """Picture files the open scene names that are missing, or outside the render's folder."""
    lost = []
    for image in bpy.data.images:
        if image.users and image.filepath and not image.packed_file and image.source in {"FILE", "SEQUENCE", "MOVIE"}:
            path = file_of(image)
            if not path.is_file() or not path.is_relative_to(root):
                lost.append(path.name)
    return lost


def drop_empty_libraries():
    """Files things were copied from are still listed, though nothing is read from them any more."""
    for library in [x for x in bpy.data.libraries if not x.users_id]:
        bpy.data.libraries.remove(library)


def notes_of_this_pc(blend):
    """Texts in a saved scene that name a home folder. There should be none."""
    found, tail = [], b""
    with blend.open("rb") as f:
        packed = f.read(4) == ZSTD
        f.seek(0)
        data = zstandard.ZstdDecompressor().stream_reader(f, read_across_frames=True) if packed else f
        while block := data.read(1 << 20):
            text = tail + block
            found += [m[0][:120].decode("utf-8", "replace") for m in HOME.finditer(text)]
            tail = text[-1100:]
    return found


def keep_textures(base):
    """Copy every file the scene reads into `base/textures`, named by content, and point the scene there."""
    seen, listed = {}, {}
    bpy.ops.file.make_paths_absolute()
    missing = []
    for image in list(bpy.data.images):
        if image.packed_file or image.source not in {"FILE", "SEQUENCE", "MOVIE"} or not image.filepath:
            continue
        path = Path(bpy.path.abspath(image.filepath))
        if not image.users:
            bpy.data.images.remove(image)
            continue
        if not path.is_file():
            missing.append(path.name)
            continue
        if image.source == "SEQUENCE":
            image.filepath = str(keep_sequence(path, base, seen, listed))
            continue
        if path not in seen:
            digest = sha256(path)
            name = f"{digest[:20]}{path.suffix.lower()}"
            target = base / "textures" / name
            if not target.exists():
                shutil.copyfile(path, target)
            seen[path] = target
            listed[f"textures/{name}"] = {"size": target.stat().st_size, "sha256": digest}
        image.filepath = str(seen[path])
        if len(image.name) > 60 or PATHS.search(image.name):
            image.name = seen[path].stem
    if missing:
        raise Stop(f"{len(missing)} textures are missing, among them {missing[0]}.")
    drop_empty_libraries()
    for kind in ("movieclips", "sounds", "volumes", "cache_files", "libraries"):
        for item in list(getattr(bpy.data, kind)):
            if item.filepath and not getattr(item, "packed_file", None):
                raise Stop(f"The scene uses a file this version can't keep: {Path(item.filepath).name}.")
    return listed


def keep_sequence(path, base, seen, listed):
    """Copy a numbered run of files (a recorded smoke cloud, one file a frame), numbers kept. Returns `path`'s copy."""
    if path not in seen:
        name = re.fullmatch(r"(.*?)(\d+)", path.stem)
        if not name:
            raise Stop(f"{path.name} is part of a sequence but has no number.")
        files = sorted(f for f in path.parent.iterdir() if f.suffix == path.suffix and f.stem.startswith(name[1])
                       and f.stem[len(name[1]):].isdigit())
        sums = [sha256(f) for f in files]
        folder = base / "textures" / f"run-{digest(*sums)[:20]}"
        folder.mkdir(exist_ok=True)
        for f, found in zip(files, sums):
            number = f.stem[len(name[1]):]
            target = folder / f"{number}{f.suffix.lower()}"
            shutil.copyfile(f, target)
            listed[f"textures/{folder.name}/{target.name}"] = {"size": target.stat().st_size, "sha256": found}
        seen[path] = folder / f"{name[2]}{path.suffix.lower()}"
    return seen[path]


def clean_paths():
    """Take this PC's folders out of the scene's notes; they name the Windows user and mean nothing elsewhere."""
    for kind in ("scenes", "objects", "materials", "meshes", "images", "worlds", "collections", "node_groups"):
        for item in getattr(bpy.data, kind):
            for key in list(item.keys()):
                value = item.get(key)
                if isinstance(value, str) and PATHS.search(value):
                    if PATHS.match(value) and "\n" not in value and len(value) < 300:
                        item[key] = re.split(r"[\\/]", value)[-1]
                    else:
                        del item[key]


def mark_kills(scene, shot):
    for k in shot["kills"]:
        who = f"Player {k['attacker']}" if k["attacker"] else "Someone"
        whom = f"player {k['victim']}" if k["victim"] else "someone"
        scene.timeline_markers.new(f"{who} kills {whom} ({k['weapon']}{', headshot' if k['headshot'] else ''})",
                                   frame=k["frame"])


def digest(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode())
        h.update(b"\0")
    return h.hexdigest()
