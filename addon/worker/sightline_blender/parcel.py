"""A render job as a folder another machine can take: what to draw, the scene, and nothing else.

    job.json                          never changed; its SHA-256 is the job's name
    inputs/base/textures/...          as in the render folder, so the scene finds them
    inputs/versions/001-x/scene.blend
    frames/000001.png                 what comes back
    records/000001.json               written after its picture

docs/job-folder.md describes it for whoever builds the machine at the other end.
"""

import os
import re
import shutil
from collections import Counter
from pathlib import Path

import bpy

from . import render
from .files import Stop, file_of, blocks, from_sightline, open_scene, own, read_json, sha256, texts_in, write_json

FORMAT = "sightline-render-job"
WAYS = ("cuda", "metal")        # how other computers draw. Not OptiX: it can draw a picture differently (render.optix_first)
FIELDS = {"format", "version", "blender", "engine", "way", "scene", "frames_id", "frames", "fps", "size", "inputs"}
PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}")
DEVICES = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)
SUM = re.compile(r"[0-9a-f]{64}")


def good_path(path):
    """A path a job may name: inside `inputs/`, and one every system reads the same way."""
    parts = path.split("/") if isinstance(path, str) else []
    return (len(parts) > 1 and parts[0] == "inputs"
            and all(PART.fullmatch(p) and not p.endswith(".") and not DEVICES.fullmatch(p) for p in parts))


def whole(v, low=1, high=10**7):
    return isinstance(v, int) and not isinstance(v, bool) and low <= v <= high


def read(root):
    """job.json with every field checked."""
    job = read_json(root / "job.json")
    if not isinstance(job, dict) or job.get("format") != FORMAT or job.get("version") != 2:
        raise Stop("This isn't a render job this version can read.")
    if set(job) != FIELDS:
        raise Stop(f"job.json has missing or unknown fields: {', '.join(sorted(set(job) ^ FIELDS))}.")
    listed = job["inputs"]
    if not isinstance(listed, list) or not listed or not all(
            isinstance(i, dict) and set(i) == {"path", "size", "sha256"} and good_path(i["path"])
            and whole(i["size"], 0, 2**40) and isinstance(i["sha256"], str) and SUM.fullmatch(i["sha256"]) for i in listed):
        raise Stop("job.json has an input that isn't written as it should be.")
    if len({i["path"].lower() for i in listed}) != len(listed):
        raise Stop("job.json names a file twice.")
    if job["scene"] not in {i["path"] for i in listed} or not job["scene"].endswith(".blend"):
        raise Stop("job.json's scene isn't one of its inputs.")
    frames, size = job["frames"], job["size"]
    if (not isinstance(frames, list) or not frames or not all(whole(f) for f in frames) or len(set(frames)) != len(frames)
            or not whole(job["fps"], 1, 1000) or not isinstance(size, list) or len(size) != 2
            or not all(whole(v, 1, 16384) for v in size) or job["engine"] not in ("cycles", "eevee") or job["way"] not in WAYS
            or not isinstance(job["blender"], str) or not re.fullmatch(r"\d+\.\d+\.\d+", job["blender"])
            or not isinstance(job["frames_id"], str) or not SUM.fullmatch(job["frames_id"])):
        raise Stop("job.json has a value that isn't allowed.")
    return job


def check_inputs(root, job):
    """Every input is there as listed, and nothing else is."""
    listed = {i["path"]: i for i in job["inputs"]}
    found = set()
    for p in (root / "inputs").rglob("*"):
        if p.is_symlink():
            raise Stop(f"{p.name} is a link. A job holds its files itself.")
        if p.is_file():
            found.add(p.relative_to(root).as_posix())
    if extra := sorted(found - set(listed)):
        raise Stop(f"{len(extra)} files aren't listed in job.json, among them {extra[0]}.")
    if gone := sorted(set(listed) - found):
        raise Stop(f"{len(gone)} files are missing, among them {gone[0]}.")
    for path, i in listed.items():
        f = root / path
        if f.stat().st_size != i["size"] or sha256(f) != i["sha256"]:
            raise Stop(f"{path} isn't the file that was sent.")


def trees(scene):
    """Every node tree there is, with the scene's own first."""
    yield from (t for t in [scene.compositing_node_group] if t)
    yield from bpy.data.node_groups
    for kind in ("materials", "worlds", "lights", "linestyles"):
        yield from (i.node_tree for i in getattr(bpy.data, kind) if i.node_tree)


# Pictures have rules of their own below. The rest name where something is written (a render, a bake) or where a text came from.
NO_READ = {"Image", "ImageUser", "RenderSettings", "BakeSettings", "ImageFormatSettings", "Text", "AssetMetaData", "LibraryWeakReference", "Depsgraph"}
# Tools, never drawn. Blender keeps its own brushes in a library outside the job.
TOOLS = {"BRUSH", "PALETTE", "PAINTCURVE", "WINDOWMANAGER", "SCREEN", "WORKSPACE"}
# Their points and faces hold no file names, and there are millions of them.
POINTS = {"MESH", "CURVES", "POINTCLOUD", "LATTICE", "KEY", "GREASEPENCIL", "ACTION"}


def named_files():
    """(what names it, the path) for every file or folder the scenes use, found through Blender's own property kinds, so what a new Blender adds is found too."""
    seen, kinds, todo = set(), {}, list(bpy.data.scenes)
    while todo:
        item = todo.pop()
        kind = item.bl_rna.identifier
        if (key := (item.as_pointer(), kind)) in seen or kind in NO_READ:
            continue
        seen.add(key)
        if isinstance(item, bpy.types.ID):
            if item.id_type in TOOLS:
                continue
            if item.id_type in POINTS:
                todo += [item.library] if item.library else []
                continue
        if kind not in kinds:
            props = [p for p in item.bl_rna.properties if p.identifier not in ("rna_type", "original")]
            kinds[kind] = (
                [p.identifier for p in props if p.type == "STRING" and p.subtype in ("FILE_PATH", "DIR_PATH")],
                [(p.identifier, p.type) for p in props if p.type in ("POINTER", "COLLECTION")])
        if kind == "PointCache" and item.use_disk_cache:
            raise Stop("The scene keeps a simulation in files of its own, which a job can't hold. Turn Disk Cache off, or make it into keyframes.")
        paths, parts = kinds[kind]
        for name in paths:
            if value := getattr(item, name, ""):
                yield item, value
        for name, how in parts:
            if (value := getattr(item, name, None)) is not None:
                todo += [p for p in (value if how == "COLLECTION" else (value,)) if isinstance(p, bpy.types.bpy_struct)]


def of_sequence(path):
    """The pictures `path` is one of: the same name but for its last number. Nothing else in the folder."""
    name = re.fullmatch(r"(.*?)(\d+)(\D*)", path.name)
    if not name:
        return [path]
    same = re.compile(re.escape(name[1]) + r"\d+" + re.escape(name[3]), re.IGNORECASE if os.name == "nt" else 0)
    return sorted(f for f in path.parent.iterdir() if same.fullmatch(f.name))


def files_used(root):
    """The files the open scene reads, as paths inside `root`. Stop at one outside it."""
    given, root, used = root, root.resolve(), set()

    def use(named, sequence=False):
        path = named.resolve()
        if not path.is_relative_to(root):
            raise Stop(f"The scene reads a file from outside the job: {named.name}.")
        if path != (root / named.relative_to(given) if named.is_relative_to(given) else named):
            raise Stop(f"The scene reads a link, which a job can't hold: {named.name}.")
        if path.is_dir():
            raise Stop(f"The scene keeps a folder of its own, which a job can't hold: {path.name}.")
        if not path.is_file():
            raise Stop(f"A file the scene reads is missing: {path.name}.")
        for f in of_sequence(path) if sequence else [path]:
            if f.resolve() != f:
                raise Stop(f"The scene reads a link, which a job can't hold: {f.name}.")
            used.add(f.relative_to(root).as_posix())

    for i in bpy.data.images:
        if i.filepath and not i.packed_file and i.source in ("FILE", "SEQUENCE", "MOVIE", "TILED"):
            use(file_of(i), i.source == "SEQUENCE")
    for item, value in named_files():
        if value == "<builtin>" or getattr(item, "packed_file", None):
            continue
        value = value if os.name == "nt" else value.replace("\\", "/")
        owner = item.id_data.library if item.id_data else None
        use(Path(os.path.normpath(bpy.path.abspath(value, library=owner))), getattr(item, "is_sequence", False) is True)
    return used


def writes_inside(root):
    """A scene somebody else made could write its pictures over the user's own files: its output nodes keep to the render folder."""
    root = Path(root).resolve()
    for t in trees(bpy.context.scene):
        for n in t.nodes:
            if n.bl_idname == "CompositorNodeOutputFile" and not n.mute:
                names = [n.file_name, *(i.name for i in n.file_output_items)]
                into = Path(os.path.normpath(bpy.path.abspath(n.directory)))
                if into.drive.lower() == root.drive.lower():        # asking for another computer's folder would already tell it who is here
                    into = into.resolve()
                if not into.is_relative_to(root) or any(re.search(r"(^|[\\/])\.\.([\\/]|$)|^[\\/]|:", name) for name in names):
                    raise Stop(f"The scene's node {n.name} writes files outside this render's folder. Point it into the folder, or mute it.")
    for o in bpy.data.objects:      # smoke, fire and water: the simulation is written while the pictures are drawn
        for m in o.modifiers:
            if m.type == "FLUID" and m.domain_settings:
                into = Path(os.path.normpath(bpy.path.abspath(m.domain_settings.cache_directory, library=o.library)))
                if into.drive.lower() == root.drive.lower():
                    into = into.resolve()
                if not into.is_relative_to(root):
                    raise Stop(f"The simulation of {o.name} in this scene writes its files outside this render's folder. Point its cache into the folder.")


# A computer with a dot in its name, or its number, and a share of any length: \\pc.example\s or //pc.example/s. Not https://, nor //textures/x.png, nor
# C:\\my.files\\x with every backslash written twice. And Windows' own ways around its rules for names, \\?\UNC\pc\share and \??\UNC\pc\share, whatever
# comes after them: Blender follows the first, and no scene needs them. Not //./textures/x.png.
MORE = rb"[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}|[\xf0-\xf4][\x80-\xbf]{3}"       # a letter that isn't ASCII, as UTF-8
PC = rb"(?:[\w-]|" + MORE + rb"){1,63}\.(?:[\w.@-]|" + MORE + rb"){2,250}"
SHARE = rb"(?:[^\x00-\x1f\\/:*?\"<>|\x7f-\xff]|" + MORE + rb")"
ROOTS = rb"[\\/]+(?:[A-Za-z]:|[\w $.{}-]{2,}[\\/])"
OTHER_PC = re.compile(rb"(?:\\\\|\\/|/\\|(?<![:\w])//)(?:" + PC + rb"[\\/]" + SHARE + rb"|\?" + ROOTS + rb"|\.[\\/]+(?:UNC|GLOBALROOT)[\\/])"
                      rb"|(?<![:\w])[\\/]{2}" + PC + rb"[\\/]{2,}" + SHARE + rb"|(?:\\\\|\\/|/\\)\." + ROOTS + rb"|[\\/]\?\?" + ROOTS, re.I)
OTHER_PC_STARTS = b"\\\\", b"\\/", b"/\\", b"//", b"\\??", b"/??"


def before_opening(blend, root):
    """Blender looks for a scene's files while it opens it, so a scene from somebody else is read for other computers' names first. A name put together
    from pieces isn't found, nor one without a dot, which only this network knows: this catches the known ways to write one, no more. What keeps a
    stranger's scene from being opened unasked is Sightline's question before it goes on with a render folder that wasn't made here."""
    if not from_sightline():
        return
    if texts_in(blend, OTHER_PC, OTHER_PC_STARTS):
        raise Stop(f"{blend.parent.name}/{blend.name} names another computer, so Sightline doesn't open it. "
                   "Only do so yourself, in Blender, if you know who made it.")
    runs_nothing(blend, root)


def runs_nothing(blend, root):
    """Blender runs simulations and reads what import nodes name while it opens a scene, too early for check_opened. So all that the scene holds is linked
    into this one first: linked, it is there to be looked at, and Blender works nothing out for it."""
    count = Counter(blocks(blend))
    if count[b"ID\0\0"]:           # a place kept for something in another file, which nobody has looked at. Blender's own assets are packed: a library without one
        raise Stop(f"{blend.parent.name}/{blend.name} links another Blender file, which isn't allowed when Sightline starts the render. "
                   "Make what it links local in Blender, or run tools\\run.cmd in the render's folder yourself.")
    kinds = {"objects": b"OB\0\0", "node_groups": b"NT\0\0", "scenes": b"SC\0\0"}
    hidden = Stop(f"{blend.parent.name}/{blend.name} holds something that can't be looked at before it is opened, so Sightline doesn't open it. "
                  "Save it again in Blender, or run tools\\run.cmd in the render's folder yourself.")
    had, were = {k: set(getattr(bpy.data, k)) for k in kinds}, set(bpy.data.libraries)
    try:
        with bpy.data.libraries.load(str(blend), link=True) as (there, into):
            for name in dir(there):             # Blender never saves two of a kind with one name, links only one of them, and may give up on the other
                if len(set(names := getattr(there, name))) != len(names):
                    raise hidden
            for name in dir(there):
                setattr(into, name, getattr(there, name))
        if any(len(set(getattr(bpy.data, name)) - had[name]) != count[kind] for name, kind in kinds.items()):       # packed ones too
            raise hidden
        writes_inside(root)
        imports_nothing()
        keeps_no_files()
    finally:
        while new := set(bpy.data.libraries) - were:        # one by one: those with packed assets go with the file they came from
            bpy.data.libraries.remove(new.pop())


def keeps_no_files():
    """Cloth, particles and the like can keep their simulation in files, whose name may lead anywhere."""
    def caches():
        for o in bpy.data.objects:
            for m in o.modifiers:
                yield getattr(m, "point_cache", None)
                yield from (s.point_cache for s in m.canvas_settings.canvas_surfaces) if m.type == "DYNAMIC_PAINT" and m.canvas_settings else ()
            yield from (p.point_cache for p in o.particle_systems)
        yield from (s.rigidbody_world.point_cache for s in bpy.data.scenes if s.rigidbody_world)
    for cache in filter(None, caches()):
        each = [cache, *cache.point_caches]
        if any(c.use_disk_cache or c.use_external or c.filepath or re.search(r"[\\/:]", c.name) for c in each):       # a key may turn it on later; words have none
            raise Stop(f"A simulation of {cache.id_data.name} keeps its files on the disk, which isn't allowed when Sightline starts the render. "
                       "Turn Disk Cache and External off in Blender, and bake it into the scene.")


def reads_no_other_pc(root):
    """Opening a file on another computer tells that computer who is signed in here, so a scene somebody else made may not name one."""
    for name in bpy.utils.blend_paths(absolute=True):
        path = os.path.normpath(name)
        if path.startswith(("\\\\", "\\??\\")) and not Path(path).is_relative_to(root):
            raise Stop(f"The scene reads a file from another computer: {Path(path).name}. Copy it into this render's folder, or pack it into the scene.")


def imports_nothing():
    """A node that reads a file for itself can be given a name put together from pieces, which nothing above finds."""
    for t in trees(bpy.context.scene):
        for n in t.nodes:
            if n.bl_idname.startswith("GeometryNodeImport"):
                raise Stop(f"The scene's node {n.name} reads a file while it is drawn, which isn't allowed when Sightline starts the render. Apply it in Blender, "
                           "so that the scene holds what it reads.")


def brings_no_code(where):
    for t in trees(bpy.context.scene):
        for n in t.nodes:
            if n.bl_idname == "ShaderNodeScript":
                raise Stop(f"The scene has a node with code of its own, which isn't allowed {where}: {n.name}.")
    if c := next((c for c in bpy.data.cameras if c.type == "CUSTOM"), None):
        raise Stop(f"The scene has a camera with code of its own, which isn't allowed {where}: {c.name}.")
    for s in bpy.data.scenes:
        if any(len(v.freestyle_settings.modules) for v in s.view_layers):
            raise Stop(f"The scene has Freestyle scripts, which aren't allowed {where}.")


def check_opened(root):
    """A render folder may come from somebody else. Whoever works in the folder itself has read what is in it; a button in Sightline hasn't."""
    reads_no_other_pc(root)
    writes_inside(root)
    if from_sightline():
        imports_nothing()
        keeps_no_files()
        brings_no_code("when Sightline starts the render")


def check_scene(root, allowed):
    """The open scene reads only `allowed` files, writes none of its own and brings no code."""
    if missing := sorted(files_used(root) - set(allowed)):
        raise Stop(f"The scene reads files the job doesn't hold, among them {missing[0]}.")
    for t in trees(bpy.context.scene):
        for n in t.nodes:
            if n.bl_idname == "CompositorNodeOutputFile":
                raise Stop(f"The scene has a node that isn't allowed in a job: {n.name}.")
    brings_no_code("in a job")


def still(blend, digest, name=None):
    """After a scene was opened: is it the one that was looked at before? The user may have it open in Blender and save it at any time."""
    if sha256(blend) != digest:
        raise Stop(f"{name or blend.parent.name}'s scene was saved again just now. Start this once more.")


def pack(folder, version, out):
    """Write a version, its scene made, as a job in the new folder `out`. Returns the job."""
    state = read_json(version / "scene.json")
    if sha256(version / "scene.blend") != state["sha256"]:
        raise Stop(f"{version.name}'s scene was changed. Preview it once more first.")
    before_opening(version / "scene.blend", folder.root)
    open_scene(version / "scene.blend")
    still(version / "scene.blend", state["sha256"])
    scene, root = bpy.context.scene, folder.root
    here = version.relative_to(root).as_posix()
    used = sorted(files_used(root) | {f"{here}/scene.blend"})
    if bad := [p for p in used if not good_path(f"inputs/{p}")]:
        raise Stop(f"{bad[0]} has a name another system may not take.")
    if out.exists() and any(out.iterdir()):
        raise Stop(f"{out.name} isn't empty.")
    inputs, clean = [], version / f".scene-{os.getpid()}.blend"
    try:
        if state.get("by_hand", True):      # Blender's own save names the user's folders in it; the job gets a copy without them
            from . import world
            world.save(clean)
        for p in used:
            target = out / "inputs" / p
            target.parent.mkdir(parents=True, exist_ok=True)
            if (root / p).resolve() != root.resolve() / p:
                raise Stop(f"The scene reads a link, which a job can't hold: {target.name}.")
            source = clean if clean.is_file() and p == f"{here}/scene.blend" else root / p
            shutil.copyfile(source, target)
            if source == version / "scene.blend":
                still(target, state["sha256"], version.name)
            inputs.append({"path": f"inputs/{p}", "size": target.stat().st_size, "sha256": sha256(target)})
    except BaseException:       # a scene nobody took the names out of may be there already, and the next try needs an empty folder
        shutil.rmtree(out / "inputs", ignore_errors=True)
        raise
    finally:
        clean.unlink(missing_ok=True)
    shot = folder.shot_doc
    r = scene.render
    write_json(out / "job.json", {
        "format": FORMAT, "version": 2, "blender": state["blender"], "way": state.get("way", "cuda"),
        "engine": "cycles" if r.engine == "CYCLES" else "eevee", "scene": f"inputs/{here}/scene.blend",
        "frames_id": state["frames_id"],
        "frames": render.order(list(range(1, shot["time"]["frames"] + 1)), [k["frame"] for k in shot["kills"]]),
        "fps": shot["time"]["fps"],
        "size": [r.resolution_x * r.resolution_percentage // 100, r.resolution_y * r.resolution_percentage // 100],
        "inputs": inputs})
    job = read(out)
    check_inputs(out, job)
    open_scene(out / job["scene"])
    check_scene(out / "inputs", used)
    return job


def run(root, only, progress):
    """Render a job's frames, or `only` some of them, into `root`. Returns their records."""
    job = read(root)
    if job["blender"] != bpy.app.version_string:
        raise Stop(f"This job needs Blender {job['blender']}, and this is {bpy.app.version_string}.")
    if only and (strange := [f for f in only if f not in job["frames"]]):
        raise Stop(f"Frame {strange[0]} isn't part of this job.")
    progress.step("check", "Checking the job's files")
    check_inputs(root, job)
    progress.step("open", "Opening the scene")
    open_scene(root / job["scene"])
    check_scene(root / "inputs", {i["path"].removeprefix("inputs/") for i in job["inputs"]})
    r = bpy.context.scene.render
    size = [r.resolution_x * r.resolution_percentage // 100, r.resolution_y * r.resolution_percentage // 100]
    if size != job["size"] or (r.engine == "CYCLES") != (job["engine"] == "cycles"):
        raise Stop("The scene isn't set up as job.json says.")
    device = render.use_gpu(way=job["way"])
    if job["engine"] == "cycles" and bpy.context.scene.cycles.device == "CPU":
        raise Stop("This machine has no graphics card Cycles can use.")
    return render.render(root, only or job["frames"], [], job["frames_id"], progress, device)


def collect(root, version, job_folder):
    """Put a job's finished frames into the version they are of. Returns how many were new.
    A record's `draws` is the sum of the code that drew it elsewhere. When frames arrive that newer code drew, the version's
    older ones from elsewhere count as missing, so that one clip never holds both. A finished version stays as it is."""
    job, state = read(job_folder), read_json(version / "scene.json")
    if job["frames_id"] != state["frames_id"]:
        raise Stop(f"These frames aren't of {version.name} as it is now.")
    (version / "frames").mkdir(exist_ok=True)
    (version / "records").mkdir(exist_ok=True)
    have = {f: r for f in job["frames"] if (r := render.is_done(version, f, state["frames_id"]))}
    if len(have) == len(job["frames"]):
        return 0
    came = {}
    for f in job["frames"]:
        if (job_folder / "frames" / f"{f:06}.png").is_file():
            if record := render.is_done(job_folder, f, state["frames_id"]):
                came[f] = record
            elif f not in have:
                raise Stop(f"Frame {f} didn't arrive whole.")
    codes = {r["draws"] for r in came.values() if r.get("draws")}
    for f, r in have.items():
        if codes and r.get("draws") and r["draws"] not in codes:
            (version / "records" / f"{f:06}.json").unlink()
            (version / "frames" / f"{f:06}.png").unlink()
    new, keep = 0, own(root)
    for f, record in came.items():
        if render.is_done(version, f, state["frames_id"]):
            continue
        part = version / "frames" / f".{f:06}-{os.getpid()}.part.png"
        shutil.copyfile(job_folder / "frames" / f"{f:06}.png", part)
        render.look_at(part, job["size"])
        keep.put(part, version / "frames" / f"{f:06}.png", render.drawn(version, f))
        keep.write_json(version / "records" / f"{f:06}.json", record, by_name=True)
        new += 1
    return new
