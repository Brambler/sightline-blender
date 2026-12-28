"""Packs the add-on for Sightline.

    python -I package.py <render-on.exe> <the render program's folder> <folder with sightline_blender> <new file>.sightline-addon.zip

Only the files named here go in; what is missing, or a folder with more Python in it than expected, ends it. The same input gives the same zip.
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# What runs on this PC. The other computers get theirs with an update of Sightline Render, never with a clip.
PROGRAM = ("door.py", "draw.py", "drawer.py", "sender.py", "shared.py", "wire.py")
SHARING = ("boot.py", "clips.py", "connections.py", "main.py", "setup_rows.py", "starter_line.py")
DRAWING = "sightline_blender"
WORDS = {".py", ".json", ".toml", ".glsl", ".osl"}


def text(path):
    """The same bytes, whichever system it was written on."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def true_files(folder):
    for p in sorted(folder.rglob("*")):
        if p.is_symlink() or p.is_junction():
            sys.exit(f"{p.name} is a link")
        name = p.relative_to(folder)
        if p.is_file() and "__pycache__" not in name.parts:
            if any(part.startswith(".") for part in name.parts) or p.suffix not in WORDS:
                sys.exit(f"{name} isn't drawing code. Look at it before it goes into a package")
            yield name.as_posix(), p


def main():
    if len(sys.argv) != 5 or not sys.argv[4].endswith(".sightline-addon.zip"):
        sys.exit(__doc__)
    exe, program, drawing, out = map(Path, sys.argv[1:])
    if drawing.name != DRAWING:
        sys.exit(f"The third is the folder {DRAWING}")
    manifest = text(HERE / "addon.json")
    files = {"addon.json": manifest, json.loads(manifest)["program"]: exe.read_bytes()}
    files |= {f"program/{n}": text(program / n) for n in PROGRAM}
    files |= {f"program/sharing/{n}": text(HERE.parent / "sharing" / n) for n in SHARING}
    code = {f"program/{DRAWING}/{n}": text(p) for n, p in true_files(drawing)}
    if not code:
        sys.exit(f"{drawing} is empty")
    files |= code
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as z:      # "x": never over one that is there
        for name, data in sorted(files.items(), key=lambda f: (f[0] != "addon.json", f[0])):
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    print(f"{out.name}: {len(files)} files, {out.stat().st_size} bytes, SHA-256 {hashlib.sha256(out.read_bytes()).hexdigest()}")


main()
