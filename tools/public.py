"""What the package for everybody holds, for tools/package.py --public: which files stay out, the words that change with them, where every
file comes from, and the search for anything private or of Valve's."""
import json
import re
import struct
from fnmatch import fnmatch

# What only a player's own view, a shared render or measuring the importer needs. The scene of a camera path uses four files of pov/.
PLAYER_VIEWS = ("clock", "custom_gun", "explosion", "fire", "fix_viewmodel2", "flash_fx", "fx_sim", "gun_bounce", "hits", "impacts", "one_scene", "private",
                "probe_light", "recording", "settings", "shots", "smoke_shape", "steady_light", "streaks", "sun_shadows")
LEFT_OUT = {*(f"pov/{n}.py" for n in PLAYER_VIEWS), "worker/share.py", "README.md",
            *(f"sourcemvm/Python/blender/{n}.py" for n in ("blender_map_library", "blender_take_benchmark", "blender_take_compare", "blender_take_foreground"))}
LEFT_OUT_FOLDERS = ("sourcemvm/Python/blender/third_party/",)


def stays(name):
    return name not in LEFT_OUT and not name.startswith(LEFT_OUT_FOLDERS)



# The presets set these too, so the settings stay; their words say that they do nothing here.
NOT_HERE = "Without effect here: it is for a player's own view, which this add-on can't render yet."
WORDS = {
    "settings.json": [
        ("Player views only; other shots don't speckle.", NOT_HERE),
        ("Player views only. 1 is the limit, or quick shots would strobe.", NOT_HERE),
        (" Player views only.", " " + NOT_HERE),
        ("How much of the sun reaches your own gun and hands. Less keeps their colours when a strong sun stands behind you. Not with the map's own sun.",
         "How much of the sun reaches your own gun and hands. " + NOT_HERE),
        ("On a camera path they move by an estimate: walking, running and crouching, without shooting, jumping or falling. A player view has their real movement.",
         "They move by an estimate: walking, running and crouching, without shooting, jumping or falling."),
        ("In a player view they have their real shape; on a camera path the shape is a guess.", "Their shape is a guess.")],
    "folder/START_HERE.md": [("6 to 10 GB of free memory, a player view the most; so does a preview", "6 to 10 GB of free memory, and so does a preview"),
                             ("The scenes the renderer makes, and those it packs for another computer, don't.", "The scenes the renderer makes don't.")],
    "worker/run.py": [("""    pack     a version as a job for another machine: --job is the new folder (docs/job-folder.md)
    job      render a job's folder (the machine at the other end; <render folder> is the job)
    collect  put a job's finished frames into the version they are of

Through Sightline (docs/addons.md there, "Sharing a render"), into and from folders of its own:
    make --into <empty folder> --way cuda, pack <version> --into <empty folder> --way cuda, collect <version> --pictures <folder>

""", "\n"),
                      ('help="with make: the CS2 recording a POV shot is made from; only its folder work is written to"', "help=argparse.SUPPRESS"),
                      ('help="how many ticks its frames are named ahead of what they show; looked for when left out"', "help=argparse.SUPPRESS")],
    "worker/sightline_blender/pov.py": [("""\"\"\"A shot through a player's own eyes: from a recording made in CS2 to the open scene.

The gun, hands, casings, flashes, smoke, fire and bullet marks come from `pov/`, a copy of the scene builder in the
`sightline-blender` repository. This file is the only place that calls it.

A recording holds SteamIDs, names and pictures of the game. Its files are only read, and copies of them stay in its own
folder `work`; the builder takes the names out of its copy before the import and searches the scene for them afterwards.
\"\"\"""", '"""A player\'s own view. This add-on renders camera paths and follow shots, so all it does here is say so."""')],
    "worker/sightline_blender/folder.py": [("""\"CS2 recorded this view, so the players, their weapons, the gun and hands, smoke, fire and hits move as they did in the game."
         " They are in the scene, not in `players.json`, which holds only where the players were.\"""", '""')],
    "folder/run.ps1": [("$files = '--settings', '--change', '--local', '--recording', '--job', '--into'", "$files = '--settings', '--change', '--local', '--into'")],
    "sourcemvm/README.md": [(" `third_party/map_library` keeps its own licence beside it.", "")],
}
NO_LONGER = re.compile(r"player views?\b(?! can't)", re.I)

OURS = "Written for this add-on", "MIT; the Python also GPL-3.0-or-later"
MVM = "SOURCE:MVM (github.com/Wockstajit/SourceMVM), changed as sourcemvm/README.md says"
# The first pattern that fits. A file that fits none stops the package.
ORIGINS = [
    ("licences/*", "Licence texts, as their owners publish them", "their own"),
    ("tools/licences/*", "Licence texts, as their owners publish them", "their own"),
    ("*/LICENSE", "Licence texts, as their owners publish them", "their own"),
    ("LICENSE", *OURS),
    ("sourcemvm/README.md", *OURS),
    ("sourcemvm/Python/blender/blender_take_sketch.py", *OURS), ("sourcemvm/Python/blender/blender_take_images.py", *OURS),
    ("sourcemvm/Python/blender/blender_take_hlsl.py", *OURS), ("sourcemvm/Python/blender/blender_take_rays.py", *OURS),
    ("sourcemvm/Python/blender/blender_take_parallax.py", "Written for this add-on, after ValveResourceFormat's shader", "MIT"),
    ("worker/sightline_blender/eyes.py", "Written for this add-on, with ValveResourceFormat's formulas", "MIT; the Python also GPL-3.0-or-later"),
    ("pov/map_fixes.py", "Written for this add-on, with ValveResourceFormat's formulas", "MIT; the Python also GPL-3.0-or-later"),
    ("sourcemvm/*.py", MVM, "MIT; parts after ValveResourceFormat, MIT"),
    ("tools/MapDataTool.exe", "Built from SOURCE:MVM's source with tools/map-data-tool.patch",
     "MIT; inside: ValveResourceFormat MIT, lz4 BSD-2, zstd BSD-3, meshoptimizer MIT, bcdec MIT, Microsoft's C++ runtime"),
    ("sightline-blender.exe", "Built from program/", "MIT; inside: Rust libraries MIT, Rust's standard library MIT or Apache-2.0, Microsoft's C++ runtime"),
    ("textures/*.png", "Made with an image generator for this add-on; nothing of CS2's was given to it", "MIT"),
    *((p, *OURS) for p in ("addon.json", "worker.json", "settings.json", "README.md", "NOTICE.md", "tools/README.md", "folder/*", "presets/*.json", "worker/*.py", "pov/*.py")),
]
PLAIN = {"json", "md", "py", "txt", "html", "cmd", "ps1", "sh", "png", "exe", ""}


# In small letters. Each begins with something rare: a program or a long notice is a megabyte of word after word.
PRIVATE = {
    "a SteamID": rb"(?<!\d)7656119\d{10}(?!\d)",
    "a user's folder": rb"[a-z]:[\\/]+(users|documents and settings)[\\/]+(?!public\b|all users\b|default\b|<|\{|%)[\w.\-]",
    "a folder of a home": rb"(?<![\w.])/(home|users)/[a-z][\w.\-]*/",
    "an address in a home network": rb"(?<![\d.])(192\.168|172\.(1[6-9]|2\d|3[01])|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d{1,3}\.\d{1,3}(?![\d.])",
    "a network's name": rb"(?<=\w)\.ts\.net\b",
    "a mail address": rb"(?<=\w)@[\w\-]+\.(com|net|org|de|dev|gg|io)\b",
    "a demo": rb"(?<=\w)\.dem\b",
    "a key": rb"-----begin [a-z ]*private key|\bgh[pousr]_\w{30,}|\bsk-[\w\-]{20,}|\bakia[0-9a-z]{16}\b",
}


def private_in(path, data, words):
    """What in one file may not be handed on, as (what, the text)."""
    narrow = data.replace(b"\0", b"") if path.suffix == ".exe" else data     # two-byte letters lose their zeros
    if path.suffix != ".exe" and (m := re.search(rb"@[A-Z]{3,8}@", data)):
        yield "words still to be filled in", m[0].decode()
    for text in (data.lower(), *([narrow.lower()] if narrow is not data else [])):
        for what, pattern in PRIVATE.items():
            for m in re.finditer(pattern, text):
                # Notices name their authors; the Python and the program shouldn't name anybody.
                if what == "a mail address" and path.suffix in (".txt", ".html", ".md", ""):
                    continue
                yield what, text[max(0, m.start() - 20):m.end() + 10].decode("utf-8", "replace")
        if path.suffix == ".exe":       # where it was built
            for m in re.finditer(rb"(?<![a-z0-9])[a-z]:[\\/][\w .\-]+[\\/][\w .\-]+", text):
                yield "a folder", m[0][:80].decode("utf-8", "replace")
        for word in words:
            if (known := word.encode().lower()) in text and re.search(rb"(?<![a-z0-9])" + re.escape(known) + rb"(?![a-z0-9])", text):
                yield "a private word", word


def picture_is_plain(data):
    at, seen = 8, set()
    while at + 8 <= len(data):
        n, kind = struct.unpack(">I4s", data[at:at + 8])
        seen.add(kind)
        at += n + 12
    return data[:8] == b"\x89PNG\r\n\x1a\n" and at == len(data) and seen <= {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"sRGB", b"gAMA", b"cHRM", b"pHYs", b"tRNS"}


def change(out):
    """The words of what stays, and the manifest of an add-on that takes camera paths and follow shots."""
    for name, pairs in WORDS.items():
        text = (out / name).read_text(encoding="utf-8")
        for old, new in pairs:
            if old not in text:
                raise SystemExit(f"{name} doesn't say {old!r} any more. Look at tools/public.py.")
            text = text.replace(old, new)
        if not name.endswith(".py") and (left := NO_LONGER.findall(text)):
            raise SystemExit(f"{name} still speaks of {left}.")
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    file = out / "addon.json"
    addon = json.loads(file.read_text(encoding="utf-8"))
    addon["renderer"].pop("share")
    addon["about"] = "Renders your camera paths and follow shots in Blender, with other light, weather, lenses and materials."
    file.write_text(json.dumps(addon, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def check(out, words):
    """Stops for a file without an origin and for anything that may not be handed on. Returns (path, size, origin, licence) of each."""
    wrong, rows = [], []
    for p in sorted(p for p in out.rglob("*") if p.is_file()):
        name, data = p.relative_to(out).as_posix(), p.read_bytes()
        found = next((o[1:] for o in ORIGINS if fnmatch(name, o[0])), None)
        if not found or p.suffix[1:] not in PLAIN or not name.isascii():
            wrong.append(f"{name}: nobody wrote down where it comes from")
            continue
        if p.suffix not in (".png", ".exe") and (b"\0" in data or data.decode("utf-8", "replace").encode() != data):
            wrong.append(f"{name}: isn't text")
        if p.suffix != ".png":
            wrong += [f"{name}: {what}, {text}" for what, text in private_in(p, data, words)]
        elif not picture_is_plain(data):
            wrong.append(f"{name}: a picture that holds more than a picture")
        if re.search(rb"afxhook|mirv|extras\.exe|blendersmokedemo|bullet_reader|smoke_reader", data, re.I) and name not in SAYS_SO:
            wrong.append(f"{name}: speaks of the recorder")
        rows.append((name, len(data), *found))
    if wrong:
        raise SystemExit("Not for everybody yet:\n" + "\n".join(sorted(set(wrong))))
    return rows


SAYS_SO = {"tools/README.md"}       # the folder the map tool's own source is in has the word in its name
