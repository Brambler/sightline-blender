"""Builds a render's base scene: the map, the camera and the players, before any look is applied."""

import contextlib
import hashlib
import json
import mmap
import os
import re
import shutil
import sys
import time
from pathlib import Path

import bpy
import zstandard

from . import absent, doors, doubles, early, eyes, families, files, mapfix, pictures, pov, short, stacked, take
from .files import Stop, file_of, if_whole, open_scene, read_json, room, sha256, write_json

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


PLACED = "Preparing surface lighting and materials"      # what SourceMVM says once map, players and camera are in place


def import_shot(render_dir, local, job, base, shot, scratch):
    """SourceMVM's import of the map, camera and players into the open file. Returns (players, players left out)."""
    csgo = Path(local["game"])                    # .../game/csgo
    vpk = csgo / "maps" / f"{shot['map']}.vpk"
    need = {"the map's file in CS2": vpk, "CS2's gameinfo.gi": csgo / "gameinfo.gi",
            "Source2Viewer-CLI": Path(local["source2viewer"])}
    for what, path in need.items():
        if not path.is_file():
            raise Stop(f"Can't find {what}. Check CS2 and Source2Viewer under Settings > Paths. If they are right, let Steam check CS2's files.")
    cache = Path(local["cache"])
    cache.mkdir(parents=True, exist_ok=True)
    job.step("players", "Working out how the players move")
    count, left_out = take.write_take(render_dir / "shot", local.get("models"), scratch / "take")
    job.step("map", f"Loading {shot['map']}" + ("" if job.pace else ". The first time can take half an hour"))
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
            if message == PLACED and job.state.get("version"):
                from .folder import pick
                early.show(bpy.context.scene, pick(shot["time"]["frames"], [k["frame"] for k in shot["kills"]], 4),
                           job.folder / "versions" / job.state["version"], job)

        texture, ahead = mvm.load_source_texture, pictures.Ahead(cache, mvm.source_texture_key, job)

        def at_once(resource, package, converter, place, gameinfo, role):
            ahead.ready(resource, package, converter, gameinfo, role)
            return texture(resource, package, converter, place, gameinfo, role)

        mvm.export_progress, mvm.load_source_texture = tell, at_once
        try:
            mvm.main([str(a) for a in args])
            print("Eyes drawn on", eyes.apply(bpy.data.objects, eyes.loader(mvm, local, vpk)), "faces")
        finally:
            ahead.close()
    return {"players": count, "players_without_a_model": left_out,
            "map_file": {"size": vpk.stat().st_size, "modified": int(vpk.stat().st_mtime)}}


def imported(render_dir, local, job, base, shot, scratch):
    """`import_shot`, or what it left when the last try stopped after it. The import is most of the wait."""
    if pov.wanted(shot):    # nothing is left behind: its smoke is in files beside it, and the recording is still there
        return pov.import_shot(render_dir, shot, local, job, base, importer), render_dir / ".imported"
    addon = Path(__file__).resolve().parents[2]
    made = digest(json.dumps(base, sort_keys=True), *(sha256(f) for f in sorted(addon.rglob("*.py"))), *map(stamp, game_files(local, shot["map"])),
                  *(sha256(f) for f in sorted((render_dir / "shot").iterdir())), bpy.app.version_string)
    # It names this PC's folders, so it stays out of the render folder where there is another place.
    ours = local.get("cache") and (Path(local["cache"]) / MARK).is_file()
    kept = Path(local["cache"]) / f"imported-{digest(str(render_dir), made)[:16]}" if ours else render_dir / ".imported"
    if ours:
        shutil.rmtree(render_dir / ".imported", ignore_errors=True)
    note = if_whole(kept / "facts.json")
    if note.get("made") == made and (kept / "scene.blend").is_file():
        job.step("map", "Opening the map as it was imported before")
        try:
            open_scene(kept / "scene.blend")
            return note["facts"], kept
        except RuntimeError as error:       # Blender's word for a damaged file
            print(f"The kept import can't be opened, so the map is imported again: {str(error).strip()[:200]}", flush=True)
    facts = import_shot(render_dir, local, job, base, shot, scratch)
    shutil.rmtree(kept, ignore_errors=True)
    kept.mkdir()
    # A path written relative to the importer's own file would point nowhere once the scene is saved here.
    bpy.ops.file.make_paths_absolute()
    bpy.ops.wm.save_as_mainfile(filepath=str(kept / "scene.blend"), compress=True, relative_remap=False)
    files.flush(kept / "scene.blend")       # before the note that says it is there
    write_json(kept / "facts.json", {"made": made, "facts": facts})
    return facts, kept


def game_files(local, name):
    """What a map's scene is read from: the game's own package, the tool that reads it, and the map."""
    if not local.get("game") or not local.get("source2viewer"):
        raise Stop("This scene has to be made from CS2's own files first, and Sightline didn't say where they are. Check CS2 and Source2Viewer under "
                   "Settings > Paths.")
    game = Path(local["game"])
    return [game / "pak01_dir.vpk", local["source2viewer"], game / "maps" / f"{name}.vpk"]


def stamp(file):
    """Changes when an update writes the file anew."""
    try:
        s = Path(file).stat()
    except OSError:
        return f"{Path(file).name} none"
    return f"{Path(file).name} {s.st_size} {s.st_mtime_ns}"


def fetched(local, name):
    """Where what is fetched from the game besides the import is kept: {"map_fixes": …, "impacts": …}. What lies there is never fetched again, so
    each folder is called after the files its contents come from, and an update of CS2 or of the tool that reads it begins a new one."""
    cache, files_of = Path(local["cache"]), game_files(local, name)
    sources = {"impacts": files_of[:2], "map_fixes": files_of}
    return {what: str(cache / f"{what.replace('_', '-')}-{digest(*map(stamp, files))[:16]}") for what, files in sources.items()}


def unlit(scenes):
    """What a render says when the map came without the light stored in it, or "": the importer goes on without it and only the log knew."""
    if any(s.get("mvm_baked_lightmap_triangles") for s in scenes):
        return ""
    return "The light CS2 stored in this map couldn't be read, so this is darker than in the game. Install Render in Blender again and render anew. If it "\
           "stays dark, log.txt can say why."


def build(render_dir, local, job, base, needs):
    """Import the shot into the open Blender file and save it as `base/scene.blend`. A base there already is one that can't be used
    any more. It is replaced once the new one is whole, and its textures stay: earlier versions' scenes read them. A base folder with
    anything of the user's in it is kept, too."""
    shot = read_json(render_dir / "shot" / "shot.json")
    out = render_dir / "base"
    settle(render_dir)
    if waiting := [n for n in (BEFORE, THEIRS) if (render_dir / n).exists()]:
        raise Stop(f"Windows doesn't let the folder {waiting[0]} be moved. Close whatever has a file in it open and start this again.")
    was = info_of(out)
    earlier = [*was.get("earlier", []), was["scene"]["sha256"]] if was else []      # versions made from those are still whole
    for left in render_dir.glob(".work-*"):       # of an import that was ended; this folder has one run at a time
        shutil.rmtree(left, ignore_errors=True)
    short.check(local.get("cache"), render_dir)
    if local.get("cache"):
        cache = Path(local["cache"])
        cache.mkdir(parents=True, exist_ok=True)
        had = any(d.is_dir() for d in cache.glob(f"{shot['map']}-*"))        # exported before, so little is added
        new = 0 if had else needs["cache_gb"]
        by_the_way = short.elsewhere(cache)     # the map's pictures pass through there on their way to the cache
        room([(render_dir, needs["folder_gb"]), (cache, new), *([(by_the_way, new)] if by_the_way else [])])
        job.places += [by_the_way] if by_the_way else []
        job.places.append(cache)
        local = {**local, **fetched(local, shot["map"])}
    recording = Path(local["recording"]) if pov.wanted(shot) and local.get("recording") else None
    if recording:
        job.places.append(recording)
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
        print("SAME PLACE", stacked.part_all(), flush=True)
        bpy.context.scene["sightline_parted"] = 1       # render.optix_first asks, here and on another computer
        materials = families.merge()
        job.step("save", "Saving the scene")
        blend = staged / "scene.blend"
        save(blend)
        if out.exists():
            images = {**carry_textures(out, staged), **images}
        info = {"format": "sightline-render-base", "version": 1, "blender": bpy.app.version_string,
                "blender_build": bpy.app.build_hash.decode(), "map": shot["map"], "settings": base,
                "scene": {"file": "scene.blend", "size": blend.stat().st_size, "sha256": sha256(blend)},
                "materials": {"imported": materials[0], "kept": materials[1]}, "parted": True, "textures": images, "notes": [n for n in (unlit(bpy.data.scenes), told, take.missing(facts)) if n],
                "earlier": earlier, "shot": {f.name: sha256(f) for f in sorted((render_dir / "shot").iterdir()) if f.is_file()}, **facts}
        write_json(staged / "info.json", info)
        # Blender keeps the file it saved open under its old name; it is opened again from its real place.
        replace(render_dir, staged)
        shutil.rmtree(kept, ignore_errors=True)
        for f in out.rglob("*"):
            if f.is_file():
                f.chmod(0o444)
        if local.get("cache"):
            trim_cache(Path(local["cache"]), local.get("cache_gb", CACHE_GB))
        open_scene(out / "scene.blend")
        done_with_recording(local, job)
        return info
    finally:
        if recording:
            shutil.rmtree(recording / "work", ignore_errors=True)
        shutil.rmtree(scratch, ignore_errors=True)


BEFORE = ".base-before"     # the base folder that was there, while the new one takes its place
THEIRS = ".base-before-to-keep"         # the same, with something of the user's in it


def info_of(base):
    """What `base/info.json` says; None when there is none or it is broken. When it only can't be read right now, that is no answer: Stop."""
    for wait in (0, .2, 1, 3):
        time.sleep(wait)
        try:
            text = files.small(base / "info.json").read_text(encoding="utf-8-sig")
            break
        except (FileNotFoundError, NotADirectoryError, UnicodeDecodeError, Stop):
            return None
        except OSError as error:
            why = type(error).__name__
    else:
        raise files.Busy(f"base/info.json can't be read right now ({why}). Close whatever has it open and start this again.")
    try:
        info = json.loads(text)
        texts = [info["scene"]["sha256"], info["blender"], *(t["sha256"] for t in info["textures"].values()), *info.get("earlier", []), *info.get("notes", [])]
        names = [*info["textures"], *info.get("shot", {})]       # what somebody else may have written there is asked for by nobody
        return info if all(isinstance(t, str) for t in texts) and all(map(files.plain_name, names)) else None
    except (ValueError, LookupError, TypeError, AttributeError):
        return None


def carry_textures(old, new):
    """Copy the textures only the old base has into the new one. Returns them as `info.json` lists them."""
    carried = {}
    for f in (old / "textures").rglob("*"):
        to = new / f.relative_to(old)
        if f.is_file() and not to.exists():
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, to)
            carried[f.relative_to(old).as_posix()] = {"size": to.stat().st_size, "sha256": sha256(to)}
    return carried


def replace(render_dir, staged):
    """Put a new base folder in the place of the one there. If that can't be done, the old one is back."""
    out, own = render_dir / "base", files.own(render_dir)
    # Judged first: pictures of the user's that go along into the new folder are the add-on's copies from here on.
    before = render_dir / (BEFORE if not out.exists() or own.whole_folder(out) else THEIRS)
    for f in staged.rglob("*"):
        if f.is_file():
            files.flush(f)          # once this is in place, a player's recording is deleted: nothing could make it again
            own.note(f"base/{f.relative_to(staged).as_posix()}", sha256(f))
    try:
        if out.exists():
            files.move(out, before)
        files.move(staged, out)
    except OSError as error:
        settle(render_dir)
        raise Stop("Windows didn't let the new scene be put in place: something, perhaps a virus scanner, has a file in it or in the "
                   f"folder base open. Nothing was lost. Start this again in a minute. ({type(error).__name__})") from None
    settle(render_dir)


def settle(render_dir):
    """The end of `replace`, also of one that was cut off: without a new base the old one goes back, with one it is deleted if it is
    just as it was made, and otherwise kept under another name, which the new one's notes tell."""
    out, own = render_dir / "base", files.own(render_dir)
    for before in (p for n in (BEFORE, THEIRS) if (p := render_dir / n).is_dir()):
        try:
            if not out.exists():
                files.move(before, out)
                continue
            kept = own.aside(before, out) if before.name == THEIRS else own.clear(before, out)
            if kept and (info := info_of(out)):
                info["notes"] = [f"What was changed in the folder base is kept in {kept.name}.", *info.get("notes", [])]
                (out / "info.json").chmod(0o666)
                own.write_json(out / "info.json", info)
        except (OSError, Stop) as error:
            print(f"{before.name} couldn't be dealt with: {error}", flush=True)     # the next run tries again


def done_with_recording(local, job):
    """Nothing of the recording is open or needed any more: Sightline deletes it when it reads this."""
    if local and local.get("recording"):
        shutil.rmtree(Path(local["recording"]) / "work", ignore_errors=True)
        job.tell(recording_used=True)


def trim_cache(cache, most):
    """Keep the map cache under `most` GB, oldest first. It only saves time: a finished render never reads it.

    Only in the folder Sightline made for it, never Sightline's own file there or what a run has at work, and not while another run is on."""
    own = f"run-{files.PROGRAM}"
    items = list(cache.iterdir()) if (cache / MARK).is_file() else []
    if any(i.name.startswith("run-") and i.name != own for i in items):
        return
    kept = []
    for item in items:
        if item.name == MARK or item.name.startswith(AT_WORK) or item.is_symlink() or item.is_junction():
            continue
        found = [f.stat() for f in item.rglob("*") if f.is_file()] if item.is_dir() else [item.stat()]
        kept.append((max((f.st_mtime for f in found), default=0.0), sum(f.st_size for f in found), item))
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


# How a path goes on: to where no file's name does. A packed picture's own notes hold paths too, and after them comes the picture.
MORE_PATH = rb'[^\0-\x1f"<>|*?\x7f\xc0\xc1\xf5-\xff]'
NO_PATH = re.compile(MORE_PATH.replace(b"[^", b"[", 1))
# What stands before the name of a home folder: a drive, or the way up from the scene's own folder.
BEFORE_HOME = re.compile(rb"(?:[A-Za-z]:|(?://)?(?:\.\.[\\\\/]+)*\.\.)[\\\\/]*$")


class Homes:
    """Finds where a home folder is named, anybody's or, wherever it is, this user's own, to the end of the path. `starts`: how a match can begin."""

    def __init__(self):
        self.pattern, self.own, self.starts = homes()

    def match(self, data, at):
        found = self.pattern.match(data, at)
        return found if found and (self.own and self.own.match(data, at) or not self.ordinary(bytes(data[max(0, at - 400):at]), found[0][:6])) else None

    @staticmethod
    def ordinary(before, name):
        """A folder that is only called like one: //pictures/home/wood.png. `before` is what stands in front of it."""
        path = NO_PATH.split(before)[-1] + b"/"
        if inside := re.match(rb"//((?:\.\.[\\/]+){0,2})(?!\.\.)(.*)", path, re.S):     # from the scene's place, two folders deep at most: in the render's folder,
            return not inside[1] or bool(inside[2].strip(b"\\/"))                         # but straight from its top it may be the drive's
        if re.match(rb"(?!file)[a-z][a-z0-9+.-]+:/", path, re.I):
            return True             # a web address
        posix = name.startswith((b"/home/", b"/root/"))
        return posix and not re.match(rb"[\\/]|[A-Za-z]:|file:", path) and re.search(rb"[\w)\]~%\x80-\xff-]/$", path) is not None


def homes():
    """(what names a home folder, what names this user's own, how a match can begin)."""
    own = [p.encode() for p in re.split(r"[\\/]+", str(Path.home())) if p][os.name == "nt":]       # without the drive
    kinds = [rb"[\\\\/]Users[\\\\/]+[^\\\\/\0]", rb"/home/[^/\0]", rb"/root/"]
    if own:
        mine = rb"[\\\\/]" + rb"[\\\\/]+".join(map(re.escape, own)) + rb"(?![\w-])"
        kinds.append(mine)
    starts = {s for name in (b"Users", *own[:1]) for sep in (b"\\", b"/") for s in (sep + name, sep + name.lower(), sep + name.upper())} | {b"/home/", b"/root/"}
    return re.compile(rb"(?:" + rb"|".join(kinds) + rb")" + MORE_PATH + rb"{0,1023}", re.I), re.compile(mine, re.I) if own else None, sorted(starts)


def without_homes(data):
    """Blank every path in a saved scene from where it names a home folder. Blender notes where each file was saved."""
    names = Homes()
    for start in names.starts:
        for at in files.places(data, start):
            if m := names.match(data, at):
                before = BEFORE_HOME.search(data[max(0, at - 200):at])
                begin = at - (len(before[0]) if before else 0)
                ends = m.end() >= len(data) or not data[m.end()]        # and in the middle of a longer text the rest of it stays
                data[begin:m.end()] = (b"\0" if ends else b" ") * (m.end() - begin)


def without_place(data, saved):
    """Blank where the scene was saved, on any drive: a render's folder is called after the shot, which the player named."""
    for name in {str(saved).encode(), saved.as_posix().encode()}:
        for at in files.places(data, name):
            data[at:at + len(name)] = b"\0" * len(name)


def put_path(item, name, path):
    """Blender leaves the end of a longer path that stood there behind the new one, in the saved file too."""
    setattr(item, name, "x" * 1023)
    setattr(item, name, path)


def save(blend):
    """Save the open scene, compressed and without this user's folders in it."""
    for brush in [b for b in bpy.data.brushes if b.library]:    # Blender's own, linked by a path that is only right here
        bpy.data.brushes.remove(brush)
    drop_empty_libraries()
    # Written by hand: Blender's own remap leaves full paths alone once a file was saved before.
    for image in bpy.data.images:
        if image.packed_file:       # it is inside: where it came from says only whose PC that was
            for item, name in ((image, "filepath_raw"), *((p, "filepath") for p in image.packed_files)):
                put_path(item, name, "//" + re.split(r"[\\/]", getattr(item, name))[-1])
        elif image.filepath:
            put_path(image, "filepath_raw", bpy.path.relpath(bpy.path.abspath(image.filepath), start=str(blend.parent)).replace("\\", "/"))
    raw = blend.with_name(f"{blend.name}.raw")
    try:
        if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(raw), compress=False, relative_remap=False):
            raise Stop("Blender couldn't save the scene. Is the disk full?")
        with raw.open("r+b") as f, mmap.mmap(f.fileno(), 0) as data:
            without_homes(data)
            without_place(data, raw)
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
            if not path.is_relative_to(root) or not path.is_file():
                lost.append(path.name)
    return lost


def drop_empty_libraries():
    """Files things were copied from are still listed, though nothing is read from them any more."""
    for library in [x for x in bpy.data.libraries if not x.users_id]:
        bpy.data.libraries.remove(library)


def notes_of_this_pc(blend):
    """Texts in a saved scene that name a home folder. There should be none."""
    names = Homes()
    return files.texts_in(blend, names, names.starts)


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
