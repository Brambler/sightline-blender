"""The worker's command line. Runs inside Blender:

    blender --background --factory-startup --python run.py -- <command> <render folder> [options]

Commands
    make     a new version from a preset, rendered (what Sightline's button runs)
    new      a new version's folder, not rendered: edit its settings.json and change.py, then render
    render   render a version (only the frames it still lacks)
    preview  a few quick frames of a version
    save-look  a version's look as a mood for other shots: --name "Red dawn"
    check    compare every file of the render with its record
    pack     a version as a job for another machine: --job is the new folder (docs/job-folder.md)
    job      render a job's folder (the machine at the other end; <render folder> is the job)
    collect  put a job's finished frames into the version they are of

The result is in <render folder>/progress.json; everything printed goes to <render folder>/log.txt.
"""

import argparse
import faulthandler
import json
import os
import re
import shutil
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))


def frame_list(text, last):
    found = set()
    for part in text.split(","):
        a, dash, b = part.partition("-")
        try:
            a, b = int(a), int(b) if dash else int(a)
        except ValueError:
            raise ValueError(f"Write frames as 1-60 or 1,30,90, not {text!r}.") from None
        found.update(range(a, b + 1))
    if not found or min(found) < 1 or max(found) > last:
        raise ValueError(f"The shot has frames 1 to {last}.")
    return sorted(found)


def arguments(argv):
    p = argparse.ArgumentParser(prog="run", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("make", "new", "render", "preview", "measure", "save-look", "check", "pack", "job", "collect"))
    p.add_argument("folder", type=Path)
    p.add_argument("version", nargs="?", default="latest", help="a version's number, for render, preview and measure")
    p.add_argument("--local", type=Path, help="JSON with this PC's paths; kept out of the render folder")
    p.add_argument("--recording", type=Path, help="with make: the CS2 recording a POV shot is made from; only read")
    p.add_argument("--preset", action="append", default=[], help="a mood, a camera style or a material; one of each")
    p.add_argument("--quality", choices=("draft", "good", "best"))
    p.add_argument("--settings", type=Path, help="JSON: {group: {setting: value}}")
    p.add_argument("--set", action="append", default=[], metavar="GROUP.SETTING=VALUE")
    p.add_argument("--from", dest="parent", help="start from this version's settings and change.py")
    p.add_argument("--copy-scene", action="store_true",
                   help="with new --from: copy its scene too, to change by hand in Blender")
    p.add_argument("--change", type=Path, help="a change.py to use; with measure: the script to run")
    p.add_argument("--name")
    p.add_argument("--note", default="")
    p.add_argument("--by", default="")
    p.add_argument("--frames", help="1-60 or 1,30,90")
    p.add_argument("--preview", action="store_true", help="with make: only a preview")
    p.add_argument("--job", type=Path, help="with pack and collect: the job's folder; with make: a new folder to pack the version "
                                             "into, not drawn here; with render: take that job's frames in first")
    p.add_argument("--to", type=Path, help="with save-look: another folder of presets than Sightline's own")
    p.add_argument("--no-video", action="store_true")
    return p.parse_args(argv)


def own_looks():
    """Where Sightline keeps this user's own presets, if it is installed here."""
    data = Path(os.environ.get("LOCALAPPDATA") or "-") / "Sightline" / "blender"
    return data / "presets" if data.is_dir() else None


def spoken(seconds):
    if seconds < 90:
        return f"{seconds:.0f} seconds"
    return f"{seconds / 60:.0f} minutes" if seconds < 5400 else f"{seconds / 3600:.1f} hours"


def running(pid):
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return code.value == 259
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def main(argv):
    args = arguments(argv)
    root = args.folder.resolve()
    if not root.is_dir():
        raise SystemExit(f"There is no folder {root}.")
    log = (root / "log.txt").open("a", buffering=1, encoding="utf-8")
    # The Store's Blender has no console: everything goes to the log.
    os.dup2(log.fileno(), 1)
    os.dup2(log.fileno(), 2)
    sys.stdout = sys.stderr = log
    print(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {args.command} {args.version if args.command != 'make' else ''}",
          flush=True)
    if os.environ.get("SIGHTLINE_BLENDER_STACKS"):    # for finding out what a slow step does
        faulthandler.dump_traceback_later(20, repeat=True, file=log)
    from sightline_blender.files import Cancelled, Job, Stop, enough, peak_memory, read_json
    from sightline_blender.settings import parse_set
    progress = root / "progress.json"
    if progress.is_file():
        try:
            old = read_json(progress)
        except Stop:
            old = {}
        if old.get("status") == "working" and old.get("pid") != os.getpid() and running(old.get("pid", 0)):
            print("Another job is working in this folder.", flush=True)
            return 5
    for left in root.glob(".work-*"):    # a job that was stopped halfway
        shutil.rmtree(left, ignore_errors=True)
    job, made = Job(root), None
    try:
        if args.command == "job":    # a job's own folder: no versions, no shot
            from sightline_blender import parcel
            enough(root, read_json(HERE.parent / "addon.json")["needs"]["render_gb"], 2)
            records = parcel.run(root, frame_list(args.frames, 10**7) if args.frames else None, job)
            job.finish("done", f"Rendered {len(records)} frames.", peak_memory_gb=peak_memory())
            return 0
        from sightline_blender.folder import Folder
        local = read_json(args.local) if args.local else {}
        if args.recording:
            local["recording"] = str(args.recording.resolve())
        folder = Folder(root, HERE.parent, local.get("presets") or own_looks())
        folder.blender_fits()
        folder.guide()
        frames = frame_list(args.frames, folder.shot_doc["time"]["frames"]) if args.frames else None
        if args.command == "check":
            from sightline_blender.check import check
            return finish_check(job, check(folder))
        if args.command in ("make", "new"):
            changes = [read_json(args.settings)] if args.settings else []
            changes += [parse_set(folder.schema, text) for text in args.set]
            by = args.by or ("Sightline" if args.command == "make" else "you")
            version = folder.new(args.preset, args.quality, changes, args.parent, args.change, args.name, by, args.note,
                                 args.copy_scene)
            job.tell(version=version.name)
            made = version if args.command == "make" else None
            if args.command == "new":
                job.finish("done", f"Made {version.name}. Edit its settings.json and change.py, then: preview "
                                   f"{version.name[:3]}", version=version.name)
                return 0
        else:
            version = folder.version(args.version)
            job.tell(version=version.name)
        if args.command == "save-look":
            if not args.name:
                raise Stop('Give the look a name: --name "Red dawn".')
            home = args.to or local.get("presets") or own_looks() or HERE.parent / "presets"
            look, told = folder.save_look(version, args.name, home, local, job)
            job.finish("done", " ".join([f"Saved. It is in the list of moods now: {args.name} (--preset {look}).", *told]))
            return 0
        if args.command == "measure":
            if args.change is None or not args.change.is_file():
                raise Stop("Say which script to run with --change. It has the same change(scene, shot, tools).")
            folder.measure(version, local, job, args.change)
            job.finish("done", "The script ran; what it printed is at the end of log.txt. Nothing was saved.")
            return 0
        if args.command == "render" and args.job:
            from sightline_blender import parcel
            parcel.collect(root, version, args.job)
        if args.command in ("pack", "collect") or args.command == "make" and args.job:
            from sightline_blender import parcel
            if args.job is None:
                raise Stop("Say where the job is with --job.")
            if args.command != "collect":
                folder.scene(version, local, job)
                packed = parcel.pack(folder, version, args.job)
                size = sum(i["size"] for i in packed["inputs"])
                job.finish("done", f"Packed {version.name}: {len(packed['inputs'])} files, {size / 1e9:.2f} GB.")
            else:
                job.finish("done", f"{parcel.collect(root, version, args.job)} new frames for {version.name}.")
            return 0
        quick = args.command == "preview" or args.preview
        receipt = folder.make(version, local, job, preview=quick, frames=frames, make_video=not args.no_video)
        if quick:
            message = f"Preview ready: versions/{version.name}/{receipt['sheet']}. " \
                      f"The whole shot would take about {spoken(receipt['seconds_for_all'])}."
        elif receipt["status"] == "done":
            message = f"Rendered {version.name}: {receipt['frames']['done']} frames, " \
                      f"versions/{version.name}/{receipt.get('video', {}).get('file', 'frames')}"
        else:
            f = receipt["frames"]
            message = f"{f['done']} of {f['wanted']} frames of {version.name} are done"
        if read_json(root / "base" / "info.json").get("unpaired"):
            message += (". The shots couldn't be matched to the demo's bullets for certain, so bullet marks are where "
                        "the player aimed")
        job.finish("done", message, version=version.name, result=receipt)
        return 0
    except Cancelled:
        unmake(made)
        job.finish("cancelled", "Cancelled. Finished frames are kept, and Resume goes on from there.")
        return 3
    except (Stop, ValueError) as error:
        traceback.print_exc()
        unmake(made)
        job.finish("failed", str(error))
        return 2
    except Exception as error:
        traceback.print_exc()
        unmake(made)
        job.finish("failed", f"Something went wrong: {type(error).__name__}: {error}. The details are in log.txt.")
        return 1


def tidy(log):
    """The render folder may be handed to somebody else, so its log says ~ for this user's own folder."""
    home = [re.escape(part) for part in re.split(r"[\\/]+", str(Path.home())) if part]
    own = re.compile(("" if os.name == "nt" else "/") + r"[\\/]+".join(home), re.I)
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
        clean = own.sub("~", text)
        if clean != text:
            log.write_text(clean, encoding="utf-8")
    except OSError:
        pass


def unmake(version):
    """A version that never got as far as a scene leaves nothing behind."""
    if version and sorted(p.name for p in version.iterdir()) == ["settings.json", "version.json"]:
        shutil.rmtree(version, ignore_errors=True)


def finish_check(job, found):
    print(json.dumps(found, indent=1), flush=True)
    bad = found["problems"]
    job.finish("failed" if bad else "done", f"{len(bad)} problems: {bad[0]}" if bad else
               f"All {found['files']} files are as they were made.", result=found)
    return 2 if bad else 0


if __name__ == "__main__":
    asked = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    code = main(asked)
    sys.stdout.flush()
    tidy(arguments(asked).folder.resolve() / "log.txt")
    os._exit(code)
