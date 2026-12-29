"""The worker's command line. Runs inside Blender:

    blender --background --factory-startup --disable-autoexec --python run.py -- <command> <render folder> [options]

Commands
    make     a new version from a preset, rendered (what Sightline's button runs)
    new      a new version's folder, not rendered: edit its settings.json and change.py, then render
    render   render a version (only the frames it still lacks)
    preview  a few quick frames of a version
    save-look  a version's look as a mood for other shots, into an empty folder: --name "Red dawn" --id my-red-dawn --into <folder>
    check    compare every file of the render with its record
    pack     a version as a job for another machine: --job is the new folder (docs/job-folder.md)
    job      render a job's folder (the machine at the other end; <render folder> is the job)
    collect  put a job's finished frames into the version they are of

Through Sightline (docs/addons.md there, "Sharing a render"), into and from folders of its own:
    make --into <empty folder> --way cuda, pack <version> --into <empty folder> --way cuda, collect <version> --pictures <folder>

The result is in <render folder>/progress.json; everything printed goes to <render folder>/log.txt.
"""

import argparse
import contextlib
import faulthandler
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import weakref
from pathlib import Path

HERE = Path(__file__).resolve().parent
LONGEST = 2 * 3600       # seconds a program started from here may take; the slowest map takes minutes
SHARES = (HERE / "share.py").is_file()     # not in the package for everybody
ALONE = "This add-on doesn't share a render with other computers."
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from sightline_blender import short  # noqa: E402


def keep_together():
    """What this Blender starts, such as a map's converter, ends with it: Windows closes the job they are all in.

    Each is put into it by hand. The Microsoft Store's Blender could be in a job itself, but what it starts would not be."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    class Limits(ctypes.Structure):       # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD), ("sizes", ctypes.c_size_t * 2), ("processes", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("classes", wintypes.DWORD * 2), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD
    kernel.AssignProcessToJobObject.argtypes = wintypes.HANDLE, wintypes.HANDLE
    limits, extended, kill_on_close = Limits(), 9, 0x2000
    limits.flags = kill_on_close
    job = kernel.CreateJobObjectW(None, None)     # never closed here: it goes with this process
    if not (job and kernel.SetInformationJobObject(job, extended, ctypes.byref(limits), ctypes.sizeof(limits))):
        raise ctypes.WinError(ctypes.get_last_error())
    start, there = subprocess.Popen.__init__, weakref.WeakKeyDictionary()

    def started(self, *args, **more):
        start(self, *args, **more)
        there[self] = time.monotonic()
        kernel.AssignProcessToJobObject(job, int(self._handle))      # fails only for one that has ended already

    def watch():        # a damaged map can keep a converter busy for ever; the import then says what couldn't be read
        while True:
            time.sleep(10)
            with contextlib.suppress(OSError, RuntimeError):       # one was started, or ended, this very moment: the next look sees it
                for p, began in list(there.items()):
                    if time.monotonic() - began > LONGEST and p.returncode is None:
                        p.kill()

    subprocess.Popen.__init__ = started
    threading.Thread(target=watch, daemon=True).start()


def with_its_program():
    """End this Blender at once when the program that started it is gone, even in the middle of a frame."""
    from sightline_blender import files
    program = files.PROGRAM = os.environ.pop("SIGHTLINE_BLENDER_PROGRAM", "")
    if os.name != "nt" or not program.isdecimal():
        return
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes, kernel.OpenProcess.restype = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD), wintypes.HANDLE
    kernel.RegisterWaitForSingleObject.argtypes = (ctypes.POINTER(wintypes.HANDLE), wintypes.HANDLE, ctypes.c_void_p,
                                                   ctypes.c_void_p, wintypes.ULONG, wintypes.ULONG)
    synchronize, forever, once = 0x00100000, 0xFFFFFFFF, 0x8
    its = kernel.OpenProcess(synchronize, False, int(program))
    if not its:
        os._exit(1)
    # Windows calls TerminateProcess(this process, 0) itself, so it doesn't wait for Python, which a render can hold for minutes.
    end = ctypes.cast(kernel.TerminateProcess, ctypes.c_void_p)
    this_process = ctypes.c_void_p(-1)
    if not kernel.RegisterWaitForSingleObject(ctypes.byref(wintypes.HANDLE()), its, end, this_process, forever, once):
        raise ctypes.WinError(ctypes.get_last_error())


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
    p.add_argument("--recording", type=Path, help="with make: the CS2 recording a POV shot is made from; only its folder work is written to")
    p.add_argument("--recording-ahead", type=int, help="how many ticks its frames are named ahead of what they show; looked for when left out")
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
    p.add_argument("--anew", action="store_true", help="with make: import the shot again, for a new version; the versions there are stay as they are")
    p.add_argument("--job", type=Path, help="with pack and collect: the job's folder; with make: a new folder to pack the version "
                                             "into, not drawn here; with render: take that job's frames in first")
    p.add_argument("--id", help="with save-look: what its file is called")
    p.add_argument("--into", type=Path, help="with save-look, make and pack: the empty folder it is written to")
    p.add_argument("--way", choices=("cuda", "metal"), default="cuda", help="with make --into and pack: the kind of card every picture is drawn with")
    p.add_argument("--pictures", type=Path, help="with collect: the folder Sightline put the checked pictures in")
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
    from sightline_blender.files import Stop, refuse_links
    try:
        refuse_links(root)
    except Stop as error:
        raise SystemExit(str(error)) from None
    log = (root / "log.txt").open("a", buffering=1, encoding="utf-8")
    # The Store's Blender has no console: everything goes to the log.
    os.dup2(log.fileno(), 1)
    os.dup2(log.fileno(), 2)
    sys.stdout = sys.stderr = log
    print(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {args.command} {args.version if args.command != 'make' else ''}",
          flush=True)
    if os.environ.get("SIGHTLINE_BLENDER_STACKS"):    # for finding out what a slow step does
        faulthandler.dump_traceback_later(20, repeat=True, file=log)
    from sightline_blender.files import Again, Busy, Cancelled, Job, NoRecording, Stop, enough, if_whole, peak_memory, read_json, refuse_projects
    from sightline_blender.settings import parse_set
    progress, before = root / "progress.json", None
    if progress.is_file():
        try:
            old = if_whole(progress)
        except Busy as error:       # whether another job works here can't be known
            print(error, flush=True)
            return 5
        mine = old.get("run") and old["run"] == os.environ.get("SIGHTLINE_ADDON_RUN")    # by the program that started this one
        if old.get("status") == "working" and not mine and old.get("pid") != os.getpid() and running(old.get("pid", 0)):
            print("Another job is working in this folder.", flush=True)
            return 5
        before = old if mine and old.get("again") else None
    for left in [*root.glob(".work-*"), *root.glob("versions/*/.work-*")]:    # a job that was stopped halfway
        shutil.rmtree(left, ignore_errors=True)
    job, made = Job(root, before), None
    try:
        refuse_projects(root)       # before any scene is opened
        if any(root.glob(".base-before*")):
            from sightline_blender import world
            world.settle(root)
        if args.command == "job":    # a job's own folder: no versions, no shot
            from sightline_blender import parcel
            if not SHARES:
                raise Stop(ALONE)
            needs = read_json(HERE.parent / "worker.json")["needs"]
            enough(root, needs["render_gb"], 2, needs["render_promised_gb"])
            records = parcel.run(root, frame_list(args.frames, 10**7) if args.frames else None, job)
            job.finish("done", f"Rendered {len(records)} frames.", peak_memory_gb=peak_memory())
            return 0
        from sightline_blender.folder import Folder
        local = read_json(args.local) if args.local else {}
        if args.recording:
            local.update(recording=str(args.recording.resolve()), recording_ahead=args.recording_ahead)
        folder = Folder(root, HERE.parent, local.get("presets") or own_looks())
        folder.blender_fits()
        folder.guide(job)
        frames = frame_list(args.frames, folder.shot_doc["time"]["frames"]) if args.frames else None
        if args.command == "check":
            from sightline_blender.check import check
            return finish_check(job, check(folder))
        shared = args.into if args.command in ("make", "pack") else None
        if (shared or args.command in ("pack", "collect") or args.job) and not SHARES:
            raise Stop(ALONE)
        if shared:
            import share
            share.may_leave(folder, shared)
        if args.command in ("make", "new"):
            changes = [read_json(args.settings)] if args.settings else []
            changes += [parse_set(folder.schema, text) for text in args.set]
            by = args.by or ("Sightline" if args.command == "make" else "you")
            had = folder.versions()
            version = folder.new(args.preset, args.quality, changes, args.parent, args.change, args.name, by, args.note,
                                 args.copy_scene, no_scene=bool(shared) or args.anew)
            folder.anew = args.anew and args.command == "make"
            job.tell(version=version.name)
            made = version if args.command == "make" and version not in had else None
            if args.command == "new" and args.copy_scene:
                job.finish("done", f"{version.name} is a copy to change by hand. Save it in Blender, then go on with it here.",
                           version=version.name)
                return 0
            if args.command == "new":
                job.finish("done", f"Made {version.name}. Edit its settings.json and change.py, then: preview "
                                   f"{version.name[:3]}", version=version.name)
                return 0
        else:
            version = folder.version(args.version)
            job.tell(version=version.name)
        from sightline_blender import early
        if args.command == "save-look":
            if not (args.name and args.id and args.into and args.into.is_dir() and not any(args.into.iterdir())):
                raise Stop("Saving a look takes --name, --id and --into with an empty folder.")
            told = folder.save_look(version, args.name, args.id, args.into, local, job)
            early.done_with(version, root)
            job.finish("done", " ".join([f"Saved the look {args.name}.", *told]), version=version.name)
            return 0
        if args.command == "measure":
            if args.change is None or not args.change.is_file():
                raise Stop("Say which script to run with --change. It has the same change(scene, shot, tools).")
            folder.measure(version, local, job, args.change)
            early.done_with(version, root)
            job.finish("done", "The script ran; what it printed is at the end of log.txt. Nothing was saved.")
            return 0
        if shared:
            packed = share.pack(folder, version, shared, args.way, local, job)
            early.done_with(version, root)
            size = sum(i["size"] for i in packed["inputs"])
            job.finish("done", f"{version.name} is ready for the other computers: {len(packed['inputs'])} files, {size / 1e9:.2f} GB.", version=version.name)
            return 0
        if args.command == "collect" and args.pictures:
            import share
            new, odd = share.take_in(folder, version, args.pictures, job)
            early.done_with(version, root)
            job.finish("done", f"Took in {new} pictures from the other computers." + (f" {odd} didn't fit and will be drawn again." if odd else ""),
                       version=version.name)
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
                import share
                share.begin(folder, version, args.way, share.finished(version))
                packed = parcel.pack(folder, version, args.job)
                early.done_with(version, root)
                size = sum(i["size"] for i in packed["inputs"])
                job.finish("done", f"Packed {version.name}: {len(packed['inputs'])} files, {size / 1e9:.2f} GB.")
            else:
                new = parcel.collect(root, version, args.job)
                early.done_with(version, root)
                job.finish("done", f"{new} new frames for {version.name}.")
            return 0
        quick = args.command == "preview" or args.preview
        receipt = folder.make(version, local, job, preview=quick, frames=frames, make_video=not args.no_video)
        early.done_with(version, root)
        if quick:
            message = f"Preview ready: versions/{version.name}/{receipt['picture']}. " \
                      f"The whole shot would take about {spoken(receipt['details']['seconds_for_all'])}."
        elif receipt["status"] == "done":
            message = f"Rendered {version.name}: {receipt['frames']['done']} frames, " \
                      f"versions/{version.name}/{receipt.get('clip', 'frames')}"
        else:
            f = receipt["frames"]
            message = f"{f['done']} of {f['of']} frames of {version.name} are done"
        from sightline_blender.world import info_of
        if (info_of(root / "base") or {}).get("unpaired"):
            message += (". The shots couldn't be matched to the demo's bullets for certain, so bullet marks are where "
                        "the player aimed")
        if job.slowly:
            from sightline_blender.render import SLOWLY
            message += f"{'' if message.endswith('.') else '.'} {SLOWLY}."
        job.finish("done", message, version=version.name, result=receipt)
        return 0
    except Again:
        print("The scene is saved. A new Blender draws it.", flush=True)
        for left in reversed(range(10)):       # without this word the program would call a whole import a failure
            try:
                job.tell(again=True, kept=job.moved_aside(), message="Opening the scene")
                break
            except Busy:
                if not left:
                    raise
        return 0
    except Cancelled:
        unmake(made, root)
        job.finish("cancelled", "Cancelled. Finished frames are kept.")
        return 3
    except (Stop, ValueError) as error:
        traceback.print_exc()
        unmake(made, root)
        if details := getattr(error, "details", ""):
            print(details)
        job.finish("failed", str(error), **({"needs_recording": True} if isinstance(error, NoRecording) else {}))
        return 2
    except Exception as error:
        traceback.print_exc()
        unmake(made, root)
        job.finish("failed", short.said(error) or f"Something went wrong: {type(error).__name__}: {error}. The details are in log.txt.")
        return 1


def tidy(log):
    """The render folder may be handed to somebody else, so its log says ~ for this user's own folder."""
    from sightline_blender.files import homeless
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
        clean = homeless(text)
        if clean != text:
            log.write_text(clean, encoding="utf-8")
    except OSError:
        pass


def unmake(version, root):
    """A version that never got as far as a scene leaves nothing behind, unless its settings were changed meanwhile: a map's first import takes long."""
    if version is None or not version.is_dir():
        return
    from sightline_blender import files
    try:
        own = files.own(root)
    except files.Stop:      # its list can't be read, so nobody knows
        return
    there = [p for p in version.iterdir() if not files.nobodys(p)]
    if not {p.name for p in there} <= {"receipt.json", "settings.json", "version.json", "sky.blend", "early.png"}:
        return
    try:
        whole = all(p.name == "receipt.json" or own.mine(p) for p in there)
    except files.Stop:
        whole = False
    gone = root / f".work-gone-{version.name}-{os.getpid()}"
    try:        # moved first: Windows refuses that while a file in it is open, and then all of it stays, not half
        if whole:
            version.rename(gone)
    except OSError:
        whole = False
    if whole:
        shutil.rmtree(gone, ignore_errors=True)
    else:
        own.kept.append(own.name(version))


def finish_check(job, found):
    print(json.dumps(found, indent=1), flush=True)
    bad = found["problems"]
    job.finish("failed" if bad else "done", f"{len(bad)} problems: {bad[0]}" if bad else
               f"All {found['files']} files are as they were made." + (f" {n} pictures of unfinished versions are from before an update "
               "and will be drawn again." if (n := found["older_pictures"]) else ""), result=found)
    return 2 if bad else 0


if __name__ == "__main__":
    with_its_program()
    keep_together()
    import bpy
    from sightline_blender import programs
    programs.keep(bpy.app.version_string)      # before Cycles looks for cards
    asked = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    code = main(asked)
    sys.stdout.flush()
    tidy(arguments(asked).folder.resolve() / "log.txt")
    mine = Path(bpy.app.tempdir)        # Blender's own for this run; ended like this it would stay behind
    if mine.name.startswith("blender_"):
        shutil.rmtree(mine, ignore_errors=True)
    os._exit(code)
