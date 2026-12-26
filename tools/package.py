"""The add-on's folder as Sightline installs it: python tools/package.py <new folder> [--zip]

Builds program/ and puts it beside a copy of addon/, without this PC's own files. With --zip also the package,
<folder>.sightline-addon.zip. A local copy for trying out is <folder> itself, inside the folder `addons_dir` names."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(out, pack):
    out = Path(out).resolve()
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
    if b"vcruntime" in built.read_bytes().lower():       # not on every PC, and Windows would also take one from the render's folder
        raise SystemExit("The program needs Microsoft's runtime, which a user may not have.")
    shutil.copyfile(built, out / "sightline-blender.exe")
    shutil.copyfile(ROOT / "LICENSE", out / "LICENSE")
    if pack:
        subprocess.run([Path(os.environ["SystemRoot"]) / "System32" / "tar.exe", "-a", "-c", "-f",
                        out.with_name(out.name + ".sightline-addon.zip"), "-C", out, *sorted(p.name for p in out.iterdir())], check=True)
    files = [p for p in out.rglob("*") if p.is_file()]
    print(f"{out}: {len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.0f} MB")


if __name__ == "__main__":
    main(sys.argv[1], "--zip" in sys.argv)
