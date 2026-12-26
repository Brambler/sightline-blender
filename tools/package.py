"""The add-on's folder as Sightline installs it: python tools/package.py <new folder> [--zip] [--recorder <parts>]

Builds program/ and puts it beside a copy of addon/, without this PC's own files. With --zip also the package,
<folder>.sightline-addon.zip. A local copy for trying out is <folder> itself, inside the folder `addons_dir` names.

Without --recorder the package has no player views: CS2's recording hook isn't in this repository and isn't approved for
anybody yet. <parts> is a folder on this PC with `recorder` (the hook and its libraries, nothing else) and `tools`
(BlenderSmokeDemo.exe, extras.exe). Such a package is for trying out on this PC only, so it can't be zipped."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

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


def main(out, pack, parts):
    out = Path(out).resolve()
    if parts and pack:
        raise SystemExit("A package with the recorder isn't handed on.")
    if out.exists():
        raise SystemExit(f"{out} is there already. Name a new folder.")
    subprocess.run(["cargo", "build", "--release", "--offline", "-j", "4", "--manifest-path", ROOT / "program" / "Cargo.toml",
                    "--config", 'target.x86_64-pc-windows-msvc.rustflags=["-C", "target-feature=+crt-static"]'], check=True)
    # Only what git knows of, so nothing of this PC comes along; the new files of a change in progress too.
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "addon"], cwd=ROOT, check=True,
                            capture_output=True).stdout.decode().split("\0")
    for name in filter(None, listed):
        if (ROOT / name).is_file():
            to = out / Path(name).relative_to("addon")
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, to)
    target = Path(os.environ.get("CARGO_TARGET_DIR") or ROOT / "program" / "target")
    built = target / "release" / "sightline-blender.exe"
    # Not on every PC, and Windows would also take one from the render's folder. Its import is in capitals; the setup row's own words aren't.
    if b"VCRUNTIME140" in built.read_bytes():
        raise SystemExit("The program needs Microsoft's runtime, which a user may not have.")
    shutil.copyfile(built, out / "sightline-blender.exe")
    shutil.copyfile(ROOT / "LICENSE", out / "LICENSE")
    if parts:
        with_recorder(out, Path(parts).resolve())
    if pack:
        subprocess.run([Path(os.environ["SystemRoot"]) / "System32" / "tar.exe", "-a", "-c", "-f",
                        out.with_name(out.name + ".sightline-addon.zip"), "-C", out, *sorted(p.name for p in out.iterdir())], check=True)
    files = [p for p in out.rglob("*") if p.is_file()]
    print(f"{out}: {len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.0f} MB")


if __name__ == "__main__":
    main(sys.argv[1], "--zip" in sys.argv, sys.argv[sys.argv.index("--recorder") + 1] if "--recorder" in sys.argv else None)
