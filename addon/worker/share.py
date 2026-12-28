"""A version drawn on the player's other computers, through Sightline: `pack` writes what they need into a folder of Sightline's, `take_in` puts
the pictures that came back into the version. Sightline's docs/addons.md, "Sharing a render", is the agreement; docs/job-folder.md tells ours.
It lies beside run.py because nothing here changes a picture: every change to sightline_blender means new code on all the computers."""

import collections
import hashlib
import json
import os
import re
import shutil
import struct
import zlib
from pathlib import Path

import bpy

from sightline_blender import files, parcel, pov, render, short, world
from sightline_blender.files import Busy, Stop, if_whole, own, patient, read_json, sha256, write_json

BY_HAND = "You changed this scene by hand, so it is drawn on this PC only."
PICTURES = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".exr": b"\x76\x2f\x31\x01", ".hdr": b"#?"}
MOST_FRAMES, MOST_FILES, MOST_FOLDERS, MOST_PARTS, MOST_PIXELS, MOST_JOB = 100_000, 20_000, 2_000, 8, 8192 * 4320, 4_000_000
STEAM_ID = rb"7656119\d{10}"


def drawing():
    """Stands for all code that can change a picture. The program that draws elsewhere has a copy and works it out in the same way
    (`addon_sum` in its drawer.py), so neither side changes this alone. tests/share_test.py holds a folder and its sum."""
    return sum_of(Path(__file__).resolve().parent / "sightline_blender")


def sum_of(folder):
    h = hashlib.sha256()
    for name, path in sorted((p.relative_to(folder).as_posix(), p) for p in folder.rglob("*.py") if p.is_file()):
        if not any(part.startswith(".") for part in name.split("/")):
            text = patient(path.read_bytes, path.name).replace(b"\r\n", b"\n")
            h.update(f"{name}\0{len(text)}\0".encode() + text)
    return h.hexdigest()


def finished(version):
    return if_whole(version / "receipt.json").get("status") == "done"


def may_leave(folder, into):
    """What is known before anything is made: a map's first import takes long."""
    if not into.is_dir() or any(into.iterdir()):
        raise Stop("The folder to pack into isn't there, or isn't empty.")
    if folder.shot_doc["time"]["frames"] > MOST_FRAMES:
        raise Stop(f"A shot of more than {MOST_FRAMES:,} frames is drawn on this PC only.")
    names_looked_for(folder)


def names_looked_for(folder):
    """A player's view is made from a recording full of names, and only while that is there can anybody look for them in the scene."""
    base = world.info_of(folder.root / "base")
    if base and pov.wanted(folder.shot_doc) and base.get("names_looked_for") is not True:
        raise Stop("This player's view was made by an earlier version of the add-on, so it is drawn on this PC only.")


def of_the_player(folder, version):
    """Did somebody work on this scene? One that a run put there and didn't get to write down is the add-on's."""
    blend = version / "scene.blend"
    return blend.is_file() and folder.by_hand(version) and not own(folder.root).mine(blend)


def begin(folder, version, way, done, code=None):
    """Before a version goes to other computers, all of which draw in this `way`: which pictures of it still count. Returns its state. It stays that
    way, also when this PC draws the next one before any came back. One with no picture that counts takes the way, whatever it had; then late pictures
    of the way before don't fit any more. `done`: it is finished, so there is nothing to draw."""
    frames, state = folder.shot_doc["time"]["frames"], read_json(version / "scene.json")
    if state.get("shared") and state.get("way") != way and not have(version, frames, state["frames_id"]):
        write_json(version / "scene.json", {k: v for k, v in state.items() if k != "shared"})

    def same(kept):
        if kept not in (None, way) and not (done and kept == "eevee"):      # "eevee": 0.3.3 didn't note which card
            raise other_way(kept, way)
        return way
    state = folder.go_on(version, frames, None if done else code, same)
    same(state.get("way"))          # one with every picture there wasn't asked
    if not done and not state.get("shared"):
        write_json(version / "scene.json", state := {**state, "shared": True})
    return state


def other_way(kept, way):
    if kept == "optix":
        return Stop("This version was begun with NVIDIA's OptiX, and the other computers don't draw with that, so it is drawn on this PC only. "
                    f"To share it, make a new version with {render.CAREFUL} as its graphics card.")
    return Stop(f"This version has pictures drawn with {render.NAMES.get(kept, kept)}, and the computers you chose draw with {render.NAMES.get(way, way)}. "
                "The two can differ a little, so one clip never holds both. Choose a computer of the same kind, or make a new version.")


def pack(folder, version, into, way, local, job):
    """Make the version's scene if there is none, and write packed.json and job/ into the empty folder `into`, to be drawn in this `way`. Returns the job."""
    if of_the_player(folder, version):
        raise Stop(BY_HAND)
    state, _ = folder.scene(version, local, job)
    if state["by_hand"]:
        raise Stop(BY_HAND)
    names_looked_for(folder)
    job.step("pack", "Getting the clip ready for the other computers")
    job.places.append(into)
    code, frames, done = drawing(), folder.shot_doc["time"]["frames"], finished(version)
    state = begin(folder, version, way, done, code)
    try:
        packed = write_job(folder, version, {**state, "way": way}, into / "job", job)
        there = have(version, frames, state["frames_id"])
        missing = [] if done else [f for f in packed["frames"] if there.get(f, {}).get("drawing", code) != code or f not in there]
        if not if_whole(version / "receipt.json"):
            folder.receipt(version, len(there))
        write_json(into / "packed.json", {"format": "sightline-share-packed", "version": 2, "drawing": code, "way": way, "missing": missing})
    except BaseException:
        shutil.rmtree(into / "job", ignore_errors=True)
        raise
    return packed


def have(version, frames, frames_id):
    """The records of the frames the version holds whole."""
    return {f: r for f in range(1, frames + 1) if (r := render.is_done(version, f, frames_id))}


def write_job(folder, version, state, out, job):
    """The scene that is open now, as a job. The same version gives the same job.json, byte for byte."""
    root, shot, r = folder.root, folder.shot_doc, bpy.context.scene.render
    size = render.size_of(bpy.context.scene)
    if size[0] > shot["size"][0] or size[1] > shot["size"][1]:
        raise Stop("This version is drawn larger than the shot, so it is drawn on this PC only.")
    if size[0] * size[1] > MOST_PIXELS:
        raise Stop("This version's pictures are too large for the other computers, so it is drawn on this PC only.")
    names_nobody(folder, version / "scene.blend")
    here, number = version.relative_to(root).as_posix() + "/", version.name[:3]
    places = {}                 # where it is here: where the job has it. The version goes by its number, because its name can hold the player's words
    for p in sorted(parcel.files_used(root) | {f"{here}scene.blend"}):
        if p.startswith("versions/") and not p.startswith(here):
            raise Stop("The scene reads a file of another version, so it is drawn on this PC only.")
        places[p] = f"inputs/versions/{number}/{p.removeprefix(here)}" if p.startswith(here) else f"inputs/{p}"
    for p, to in places.items():
        if not parcel.good_path(to) or to.count("/") >= MOST_PARTS:
            raise Stop(f"{Path(p).name} has a name another computer may not take, so this version is drawn on this PC only.")
        if p != f"{here}scene.blend" and not is_picture(root / p):
            raise Stop(f"The scene needs {Path(p).name}, which isn't a picture other computers can be given, so it is drawn on this PC only.")
    if max(len(str(out / to)) for to in places.values()) > short.MOST:
        raise Stop(short.too_long(out, "The folder in which Sightline gets a clip ready for the other computers"))
    if len(places) > MOST_FILES or len({up for to in places.values() for up in Path(to).parents}) > MOST_FOLDERS:
        raise Stop("The scene needs too many files for the other computers, so it is drawn on this PC only.")
    room_for(out.parent, sum((root / p).stat().st_size for p in places))
    known, inputs = (world.info_of(root / "base") or {}).get("textures", {}), []
    for p, to in places.items():
        job.check()
        source, target = root / p, out / to
        if source.resolve() != root.resolve() / p:
            raise Stop(f"The scene reads a link, which other computers can't be given: {source.name}.")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        found = sha256(target)
        if p == f"{here}scene.blend" and found != state["sha256"]:
            raise Stop(f"{version.name}'s scene was saved again just now. {BY_HAND}")
        if p.startswith("base/") and found != known.get(p.removeprefix("base/"), {}).get("sha256", found):
            raise Stop(f"{p} was changed. It must stay as it was made: put the original back.")
        inputs.append({"path": to, "size": target.stat().st_size, "sha256": found})
    scene = f"inputs/versions/{number}/scene.blend"
    write_json(out / "job.json", {
        "format": parcel.FORMAT, "version": 2, "blender": state["blender"], "engine": "cycles" if r.engine == "CYCLES" else "eevee", "way": state["way"],
        "scene": scene, "frames_id": state["frames_id"], "frames": render.order(list(range(1, shot["time"]["frames"] + 1)), [k["frame"] for k in shot["kills"]]),
        "fps": shot["time"]["fps"], "size": size, "inputs": inputs})
    if (out / "job.json").stat().st_size > MOST_JOB:
        raise Stop("This shot's list of files is too long for the other computers, so it is drawn on this PC only.")
    packed = parcel.read(out)
    parcel.check_inputs(out, packed)
    parcel.open_scene(out / scene)          # as the other computer does: everything it reads is there, and it brings no code
    parcel.check_scene(out / "inputs", {i["path"].removeprefix("inputs/") for i in inputs})
    return packed


def is_picture(path):
    """One of the four kinds, by its name and by how it begins."""
    begins = PICTURES.get(path.suffix)
    with path.open("rb") as f:
        return begins is not None and f.read(len(begins)) == begins


def names_nobody(folder, blend):
    """No SteamID, no name the player gave the shot, and no folder of this PC: a render's folder is called after the shot. Players' names were looked for
    while the recording was there. Nobody can take one out here, because the scene goes as it is."""
    if "sightline_shot" in bpy.context.scene:
        raise Stop("This version's scene was made by an earlier version of the add-on, so it is drawn on this PC only. A new version can be shared.")
    roots = {s.encode() for s in (str(folder.root), folder.root.as_posix())}
    pattern = re.compile(STEAM_ID + rb"|(?:" + rb"|".join(map(re.escape, sorted(roots))) + rb")[\\/]")
    if files.texts_in(blend, pattern, (b"7656119", *sorted(roots))):
        raise Stop("The scene still names a player or a folder of this PC, so it is drawn on this PC only.")


def room_for(into, size):
    free, need = files.free_disk(into), size + files.FLOOR_GB * 1e9
    if free is not None and free < need:
        raise Stop(f"There isn't enough room on {into.resolve().anchor.rstrip(chr(92))} to get this clip ready for the other computers: "
                   f"{(need - free) / 1e9:.1f} GB more is needed.")


# ---- What comes back


MOST_RECORD = 64 * 1024
COLOURS = {b"cICP": 4, b"sRGB": 1, b"gAMA": 4, b"cHRM": 32, b"pHYs": 9}      # which colours are meant; every other note is left out


def record_of(path, frame, state, code):
    """What it says if its six fields fit, else None. Nothing else in it is looked at. Busy if it can't be read right now."""
    data = patient(lambda: path.read_bytes() if path.stat().st_size <= MOST_RECORD else b"", f"A record from another computer, {path.name},")
    try:
        r = json.loads(data)
    except (ValueError, RecursionError):
        return None
    ok = (isinstance(r, dict) and type(r.get("frame")) is int and r["frame"] == frame and r.get("frames_id") == state["frames_id"] and r.get("drawing") == code
          and isinstance(r.get("way"), str) and r["way"] == state.get("way")
          and all(isinstance(r.get(k), str) and parcel.SUM.fullmatch(r[k]) for k in ("sha256", "drawn_with")))
    return {k: r[k] for k in ("sha256", "drawing", "way", "drawn_with")} if ok else None


def clean_picture(data, size):
    """The same picture with nothing beside it, or None if it isn't one whole PNG of 8-bit RGB, not interlaced, of just this size. It comes from another
    computer, so it is looked at before anything of Blender's opens it."""
    w, h = size
    head = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    if data[:8] != PICTURES[".png"]:
        return None
    at, rows, out, seen = 8, [], [data[:8]], []
    while at < len(data) and seen[-1:] != [b"IEND"]:
        length, kind = struct.unpack(">I4s", data[at:at + 8]) if at + 12 <= len(data) else (len(data), b"")
        whole = data[at:at + 12 + length]
        body = whole[8:-4]
        if len(whole) != 12 + length or zlib.crc32(whole[4:-4]) != struct.unpack(">I", whole[-4:])[0] or (at == 8) != (kind == b"IHDR"):
            return None
        if kind == b"IHDR" and body != head or kind == b"IEND" and body or kind in COLOURS and (kind in seen or rows):
            return None
        if kind == b"IDAT":
            if rows and seen[-1] != b"IDAT":
                return None
            rows.append(body)
        elif kind[:1].isupper() and kind not in (b"IHDR", b"IEND"):
            return None             # needed to show it, and nothing we know
        if kind in (b"IHDR", b"IDAT", b"IEND") or COLOURS.get(kind) == length:
            out.append(whole)
        seen.append(kind)
        at += 12 + length
    row, unpack = 1 + 3 * w, zlib.decompressobj()
    try:
        raw = unpack.decompress(b"".join(rows), h * row + 1)
    except zlib.error:
        return None
    if at != len(data) or seen[-1:] != [b"IEND"] or len(raw) != h * row or not unpack.eof or unpack.unused_data or max(raw[::row]) > 4:
        return None
    return b"".join(out)


def drew(record):
    """What drew a frame elsewhere; None for one of this PC's own. `draws` is from before this way of sharing."""
    return record.get("drawn_with") or record.get("draws")


def as_packed(folder, version):
    """The version's state if its scene is still the one that was packed, else None. Busy if that can't be known right now: with None, Sightline
    throws away what the other computers drew."""
    def look():
        try:
            state = read_json(version / "scene.json")
            same = sha256(version / "scene.blend") == state["sha256"] and not state["by_hand"] and not folder.changed(version, state)
            return state if same and state.get("size") else None
        except Busy:
            raise
        except (Stop, FileNotFoundError, LookupError, TypeError):
            return None
    return patient(look, f"The scene of {version.name}")


def take_in(folder, version, source, job):
    """Put the pictures in `source` that fit into the version, whose receipt then counts them. Returns (how many it took, how many didn't fit).
    Busy when something can't be read right now: the run then fails, Sightline keeps the pictures, and the next one goes on with them."""
    if finished(version):
        return 0, 0
    frames, state, code = folder.shot_doc["time"]["frames"], as_packed(folder, version), drawing()
    pairs = {f: (source / "frames" / f"{f:06}.png", source / "records" / f"{f:06}.json") for f in range(1, frames + 1)}
    pairs = {f: p for f, p in pairs.items() if all(x.is_file() and not x.is_symlink() for x in p)}
    if state is None:
        return 0, len(pairs)
    told = {f: r for f, (_, note) in pairs.items() if (r := record_of(note, f, state, code))}
    there = have(version, frames, state["frames_id"])
    before = {f: r for f, r in there.items() if drew(r)}
    # A version never holds pictures from elsewhere that two kinds of code drew. If two came together, the one with more pictures goes in.
    wanted = {f: r for f, r in told.items() if f not in there or drew(there[f])}
    count = collections.Counter(r["drawn_with"] for r in wanted.values())
    for r in before.values():
        if drew(r) in count:
            count[drew(r)] += 1
    by = max(sorted(count), key=count.get) if count else None
    todo = [f for f, r in wanted.items() if r["drawn_with"] == by and not (f in there and drew(there[f]) == by and there[f].get("drawing") == code)]
    odd = len(pairs) - len(told) + sum(r["drawn_with"] != by for r in wanted.values())
    ours, new = own(folder.root), 0
    for kind in ("frames", "records"):
        (version / kind).mkdir(exist_ok=True)
    job.step("collect", "Taking in the pictures from the other computers", done=0, total=len(todo))
    try:
        for f in todo:
            job.check()
            part = version / "frames" / f".{f:06}-{os.getpid()}.part.png"
            try:
                looked = looked_at(pairs[f][0], told[f]["sha256"], state["size"], part)
                if looked is None:
                    odd += 1
                    continue
                if not new:         # not before one is known to be good
                    for old in (n for n, r in before.items() if drew(r) != by):
                        drop(version, old)
                put(ours, version, f, part, {"drawing": code, "drawn_with": by, "way": told[f]["way"], "blender": state["blender"], "recipe": state["frames_id"],
                                             "brightness": looked[0], "spread": looked[1], "device": "another computer"})
            finally:
                part.unlink(missing_ok=True)
            new += 1
            job.tell(done=new, total=len(todo))
    except BaseException:       # a cancel too: what is taken in is kept, and counted
        count_them(folder, version, state)
        raise
    count_them(folder, version, state)
    return new, odd


def count_them(folder, version, state):
    """In the receipt, which stays at `partial` also with every frame there: `finish` alone writes that it is done, because it makes the clip."""
    if there := have(version, folder.shot_doc["time"]["frames"], state["frames_id"]):
        folder.recount(version, there)


def looked_at(picture, digest, size, part):
    """(brightness, spread) of a picture that is whole and is what its record says; it is then in `part`. Else None. Busy if it can't be read right now."""
    most, name = size[1] * (1 + 3 * size[0]) * 11 // 10 + (1 << 20), f"A picture from another computer, {picture.name},"
    data = patient(lambda: picture.read_bytes() if picture.stat().st_size <= most else b"", name)       # once: what is summed is what is kept
    clean = clean_picture(data, size) if hashlib.sha256(data).hexdigest() == digest else None
    if clean is None:
        return None
    part.write_bytes(clean)
    try:
        mean, spread = patient(lambda: render.look_at(part, size), name)
    except Busy:
        raise
    except Stop:
        return None
    except RuntimeError as error:       # Blender's word for a file it can't open: the picture itself was just found whole
        raise Busy(f"{name} can't be opened right now. Nothing was lost. Start this again in a minute. ({str(error).strip()[:120]})") from None
    return (mean, spread) if spread >= render.FLAT else None


def put(ours, version, frame, part, record):
    picture = version / "frames" / f"{frame:06}.png"
    size = part.stat().st_size
    digest = ours.put(part, picture, render.drawn(version, frame))
    ours.write_json(version / "records" / f"{frame:06}.json", {"frame": frame, "size": size, "sha256": digest, **record}, by_name=True)


def drop(version, frame):
    """The record first: without it the picture doesn't count, whatever happens next."""
    try:
        (version / "records" / f"{frame:06}.json").unlink(missing_ok=True)
        (version / "frames" / f"{frame:06}.png").unlink(missing_ok=True)
    except OSError as error:
        raise Stop(f"frames/{frame:06}.png can't be replaced: another program has it open. Close it and start this again. ({type(error).__name__})") from None
