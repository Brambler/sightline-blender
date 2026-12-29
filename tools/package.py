"""The add-on's folder as Sightline installs it: python tools/package.py <new folder> [--zip] [--public [<words>]] [--recorder <parts>]

Builds program/ and puts it beside a copy of addon/, without this PC's own files. With --zip also the package,
<folder>.sightline-addon.zip. A local copy for trying out is <folder> itself, inside the folder `addons_dir` names.

--public makes the package for everybody (tools/public.py): camera paths and follow shots, nothing for player views or shared renders, with notices for
every part. It stops at anything private; <words> is a file outside the repository with more words to look for, one a line, such as computers' names.
Beside the package it writes <folder>.files.md: every file and where it comes from.

Without --recorder the package has no player views: CS2's recording hook isn't in this repository and isn't approved for
anybody yet. <parts> is a folder on this PC with `recorder` (the hook and its libraries, nothing else) and `tools`
(BlenderSmokeDemo.exe, extras.exe). Such a package is for trying out on this PC only, so it can't be zipped."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import public

ROOT = Path(__file__).resolve().parents[1]
READERS = ("BlenderSmokeDemo.exe", "extras.exe")


def with_recorder(out, parts):
    hook, tools = parts / "recorder", parts / "tools"
    libraries = sorted(p.name for p in hook.iterdir())
    if "AfxHookSource2.dll" not in libraries or not all(n.endswith(".dll") for n in libraries):
        raise SystemExit(f"{hook} has to hold AfxHookSource2.dll and its libraries, and nothing else.")
    shutil.copytree(hook, out / "recorder")
    for name in READERS:
        shutil.copyfile(tools / name, out / "tools" / name)
    shutil.copytree(ROOT / "recorder" / "licences", out / "tools" / "licences" / "recorder")
    file = out / "addon.json"
    addon = json.loads(file.read_text(encoding="utf-8"))
    addon["uses"]["recorder"] = 1
    addon["renderer"]["shots"].append("pov")
    addon["recorder"] = {"hook": "recorder/AfxHookSource2.dll", "needs": ["vcruntime"]}
    file.write_text(json.dumps(addon, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def names_somebody(files, user):
    """The files that hold the user's folder on this PC, as programs write it: C:\\Users\\<name>, in either kind of text, whatever comes after it."""
    looked = [re.compile(re.escape(f"{slash}{user}".lower().encode(code)) + (rb"(?![a-z0-9])" if code == "utf-8" else rb"(?![a-z0-9]\0)"))
              for slash in ("\\", "/") for code in ("utf-8", "utf-16-le")]
    return [p for p in files if any(word.search(data) for data in [p.read_bytes().lower()] for word in looked)]


def needs_runtime(program):
    """Not on every PC, and Windows would also take one from the render's folder. The program's own setup row has the name in small letters."""
    return re.search(rb"VCRUNTIME140|MSVCP140|api-ms-win-crt", program.read_bytes())


def main(out, pack, parts, for_all, words):
    out = Path(out).resolve()
    if parts and pack:
        raise SystemExit("A package with the recorder isn't handed on.")
    if parts and for_all:
        raise SystemExit("The package for everybody has no recorder.")
    if out.exists():
        raise SystemExit(f"{out} is there already. Name a new folder.")
    # Rust writes into a program where its source lay, and that names whoever built it.
    cargo = Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo")
    flags = ["-C", "target-feature=+crt-static", f"--remap-path-prefix={cargo}=cargo", f"--remap-path-prefix={ROOT}=sightline-blender"]
    subprocess.run(["cargo", "build", "--release", "--offline", "-j", "4", "--manifest-path", ROOT / "program" / "Cargo.toml",
                    *(["--features", "recorder"] if parts else []),
                    "--config", f"target.x86_64-pc-windows-msvc.rustflags={json.dumps(flags)}"], check=True)
    # Only what git knows of, so nothing of this PC comes along; the new files of a change in progress too.
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "addon"], cwd=ROOT, check=True,
                            capture_output=True).stdout.decode().split("\0")
    for name in filter(None, listed):
        inside = Path(name).relative_to("addon")
        if (ROOT / name).is_file() and (not for_all or public.stays(inside.as_posix())):
            to = out / inside
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, to)
    target = Path(os.environ.get("CARGO_TARGET_DIR") or ROOT / "program" / "target")
    built = target / "release" / "sightline-blender.exe"
    shutil.copyfile(built, out / "sightline-blender.exe")
    shutil.copyfile(ROOT / "LICENSE", out / "LICENSE")
    if parts:
        with_recorder(out, Path(parts).resolve())
    if bad := [p.name for p in out.rglob("*.exe") if p.name not in READERS and needs_runtime(p)]:
        raise SystemExit(f"{', '.join(bad)} needs Microsoft's runtime, which a user may not have.")
    if for_all:
        shutil.copytree(ROOT / "public", out, dirs_exist_ok=True)
        public.change(out)
        rows = public.check(out, [w for line in words for w in [line.strip()] if w])
        out.with_name(out.name + ".files.md").write_text("| File | Bytes | From | Licence |\n|---|---|---|---|\n" + "".join(
            f"| {' | '.join(map(str, row))} |\n" for row in rows), encoding="utf-8", newline="\n")
    files = [p for p in out.rglob("*") if p.is_file()]
    if not parts and (named := names_somebody(files, Path.home().name)):        # with the recorder it stays on this PC
        raise SystemExit("These files name you: " + ", ".join(str(p.relative_to(out)) for p in named))
    if pack:
        subprocess.run([Path(os.environ["SystemRoot"]) / "System32" / "tar.exe", "-a", "-c", "-f",
                        out.with_name(out.name + ".sightline-addon.zip"), "-C", out, *sorted(p.name for p in out.iterdir())], check=True)
    print(f"{out}: {len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.0f} MB")


def after(option):
    at = sys.argv.index(option) + 1 if option in sys.argv else len(sys.argv)
    return sys.argv[at] if at < len(sys.argv) and not sys.argv[at].startswith("--") else None


if __name__ == "__main__":
    more = after("--public")
    main(sys.argv[1], "--zip" in sys.argv, after("--recorder"), "--public" in sys.argv, Path(more).read_text(encoding="utf-8").splitlines() if more else [])
