"""Whole-file writes, hashes, the log, the progress file and the memory guard."""

import contextlib
import ctypes
import gc
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

LOW_MEMORY = 2 * 2**30
LOW_SECONDS = 10


class Stop(Exception):
    """A plain reason to stop, shown to the user as it is. `details`, with files and commands, is for whoever works in the folder: it goes into the output."""

    def __init__(self, reason, details=""):
        super().__init__(reason)
        self.details = details


class NoRecording(Stop):
    """The shot's scene has to be made from a CS2 recording, and none came with the request."""


class Cancelled(Stop):
    pass


def swap(part, path):
    for wait in (0, .05, .2, .5, 1):
        time.sleep(wait)
        try:
            os.replace(part, path)
            return
        except PermissionError:    # someone is reading it this instant (Windows)
            last = sys.exc_info()[1]
    raise last


def write_text(path, text):
    """For the add-on's own notes. What the user may change goes through `Own`."""
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="utf-8", newline="\n")
    swap(part, path)


def as_text(value):
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


def write_json(path, value):
    write_text(path, as_text(value))


PROGRAM = ""        # the number of the program that started this Blender, set by run.py
MOST_MB = 256       # of one JSON file: ten players for minutes take a few dozen


def move(path, to, seconds=20):
    """Rename a file or folder. Windows refuses that while a virus scanner or the search has a file in it open, so it is tried for a while."""
    until = time.monotonic() + seconds
    while True:
        try:
            return path.rename(to)
        except PermissionError:
            if time.monotonic() > until or not path.exists() or to.exists():
                raise
            time.sleep(0.5)


def nobodys(path):
    """A file that programs leave behind: Python's, the system's own notes on a folder, or a picture this add-on was cut off in."""
    name = path.name.lower()
    return (path.suffix == ".pyc" and path.parent.name == "__pycache__" or name in ("thumbs.db", "desktop.ini", ".ds_store")
            or re.fullmatch(r"\..+-\d+\.part(\.\w+)?", name) is not None or name.endswith(".part"))


def stamp(path):
    """Changes when somebody writes the file."""
    try:
        s = path.stat()
        return s.st_size, s.st_mtime_ns
    except FileNotFoundError:
        return None


class Own:
    """What the add-on wrote into a render folder: `.made` there has a line with the sum and the name of every such file, added before
    the file gets its place. Whatever else is found at a place the add-on writes to or clears was put there or changed by the user, or
    nobody can know: it is moved aside under a name of its own, never written over or deleted."""

    def __init__(self, root):
        self.root, self.file, self.sums, self.kept = Path(root), Path(root) / ".made", {}, []
        text, last = "", None
        for wait in (0, .05, .2, .5, 1, 2):
            time.sleep(wait)
            try:
                text, last = self.file.read_text(encoding="utf-8", errors="replace"), None
                break
            except FileNotFoundError:       # a folder from before there was one, or a new one: nothing is known to be the add-on's
                last = None
                break
            except OSError as error:
                last = error
        if last:        # "nothing is known" would move aside every single file
            raise Stop(f".made in the render's folder, the list of what was written there, can't be read ({type(last).__name__}). Another program may "
                       "have it open. Nothing was changed. Start this again in a minute.")
        self.whole = text.endswith("\n") or not text        # the PC may have gone off in the middle of a line
        for line in text.splitlines():
            digest, _, name = line.partition(" ")
            self.sums.setdefault(name, set()).add(digest)

    def name(self, path):
        return path.relative_to(self.root).as_posix()

    def note(self, name, digest):
        if digest not in self.sums.setdefault(name, set()):
            with self.file.open("a", encoding="utf-8", newline="\n") as f:
                f.write(f"{'' if self.whole else chr(10)}{digest} {name}\n")
            self.whole = True
            self.sums[name].add(digest)

    def mine(self, path, also=(), name=None):
        """Is this file just as the add-on wrote it? One that only can't be read right now is no answer: Stop. `also`: sums known from elsewhere, for folders from before there was a `.made`."""
        for wait in (0, .05, .2, .5, 1, 2):
            time.sleep(wait)
            try:
                found = sha256(path)
                break
            except FileNotFoundError:
                return False
            except OSError as error:
                why = type(error).__name__
        else:
            raise Stop(f"{self.name(path)} can't be read right now ({why}). Another program may have it open. Nothing was lost. Start this again in a minute.")
        return found in self.sums.get(name or self.name(path), ()) or found in also

    def aside(self, path, like=None):
        """Move a file or folder out of the way, to a free name beside it: scene-kept-1.blend."""
        like = like or path
        to = next(p for n in range(1, 10**6) if not (p := like.with_name(f"{like.stem}-kept-{n}{like.suffix}")).exists())
        try:
            move(path, to)
        except OSError as error:
            raise Stop(f"{self.name(like)} has to be moved aside, and Windows doesn't let it: another program has it open. Close it and "
                       f"start this again. ({type(error).__name__})") from None
        self.kept.append(self.name(to))
        print(f"{self.name(like)} isn't as the add-on made it, so it was kept as {to.name}", flush=True)
        return to

    def put(self, part, path, also=(), by_name=False):
        """Give a finished file its place. Returns its sum. `by_name`: a note of the add-on's own, whatever is in it."""
        digest = sha256(part)
        self.note(self.name(path), digest)
        if path.exists() and not by_name:
            if self.mine(path, also):
                path.chmod(0o666)       # the scene of a finished version is kept read-only
            else:
                self.aside(path)
        try:
            swap(part, path)
        except PermissionError as error:
            raise Stop(f"{self.name(path)} can't be replaced: another program has it open. Close it and start this again. ({type(error).__name__})") from None
        return digest

    def write_text(self, path, text, by_name=False):
        part = path.with_name(path.name + ".part")
        part.write_text(text, encoding="utf-8", newline="\n")
        self.put(part, path, by_name=by_name)

    def write_json(self, path, value, by_name=False):
        self.write_text(path, as_text(value), by_name)

    def copy(self, source, path):
        part = path.with_name(path.name + ".part")
        shutil.copyfile(source, part)
        self.put(part, path)

    def whole_folder(self, folder, name=None, seen=None):
        """Is everything in this folder just as the add-on wrote it? `name`: where it was then. `seen` gets each file's size and time."""
        name = name or self.name(folder)
        for f in folder.rglob("*"):
            inside = f.relative_to(folder).as_posix()
            if f.is_symlink() or f.is_junction():
                return False
            if seen is not None and f.is_file():
                seen[f] = stamp(f)
            if f.is_file() and not nobodys(f) and not self.mine(f, name=f"{name}/{inside}"):
                return False
        return True

    def clear(self, folder, like=None):
        """Delete a folder of the add-on's, or move it aside if anything in it isn't. `like`: the place it had. Returns where it is then."""
        like = like or folder
        if not folder.exists():
            return None
        seen = {}
        if not folder.is_dir() or not self.whole_folder(folder, self.name(like), seen):
            return self.aside(folder, like)
        for f in sorted(folder.rglob("*"), reverse=True):       # what is in a folder before the folder
            if f.is_file() and seen.get(f) != stamp(f):         # the user saved it since it was looked at
                return self.aside(folder, like)
            with contextlib.suppress(OSError):
                f.chmod(0o777 if f.is_dir() else 0o666)         # some are kept read-only, and Windows then doesn't delete them
                f.rmdir() if f.is_dir() else f.unlink()
        with contextlib.suppress(OSError):
            folder.rmdir()
        return None


_OWN = {}


def own(root):
    """The one `Own` of a render folder."""
    found = _OWN.get(root := Path(root))
    if found is None or found.sums and not found.file.is_file():
        found = _OWN[root] = Own(root)
    return found


def read_json(path):
    try:
        small(path)
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise Stop(f"{path.name} is missing from {path.parent.name}.") from None
    except ValueError as error:
        raise Stop(f"{path.name} can't be read: {error}") from None


def small(path):
    """`path`, if it isn't too big to be read as a whole."""
    if path.stat().st_size > MOST_MB * 1e6:
        raise Stop(f"{path.name} is too big to be a file of this add-on.")
    return path


def inside(folder, name):
    """The file `name` in `folder`, for every name that was read from a file in a render folder: somebody else may have written it. Only asking whether
    \\\\pc\\share\\x is there already tells that computer who is signed in here, and one with .. leads out of the folder."""
    parts = name.split("/") if isinstance(name, str) else [""]
    if not plain_name(name):
        raise Stop(f"A file of this render folder names a file outside of it, {str(name)[:80]!r}, so it isn't used.")
    return Path(folder).joinpath(*parts)


def plain_name(name):
    """`name` or `folder/name`: no drive, no other computer, no way up, nothing Windows reads in its own way."""
    return isinstance(name, str) and all(
        part.strip(". ") and not part.endswith((".", " ")) and not re.search(r'[\\:*?"<>|\0-\x1f]', part)
        and not re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", part, re.I) for part in name.split("/"))


def from_sightline():
    """Did a button in Sightline start this, and not somebody in the render's own folder?"""
    return "SIGHTLINE_ADDON_RUN" in os.environ


def homeless(text):
    """~ for this user's own folder: a render folder may be handed to somebody else."""
    home = [re.escape(part) for part in re.split(r"[\\/]+", str(Path.home())) if part]
    return re.sub(("" if os.name == "nt" else "/") + r"[\\/]+".join(home), "~", text, flags=re.I)


def refuse_links(root):
    """A link or junction inside a render folder leads out of it, and what is written or cleared there would be somebody's own files."""
    for where, folders, names in os.walk(root):
        for name in folders + names:
            path = os.path.join(where, name)
            if os.path.islink(path) or os.path.isjunction(path):
                raise Stop(f"{os.path.relpath(path, root)} in this render folder is a link that leads somewhere else. Remove it and try again.")


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def free_memory():
    """Free RAM in bytes (on a Mac, with what the system gives back when asked), or None where it can't be read."""
    if os.name == "nt":
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (n, ctypes.c_ulonglong) for n in ("total", "free", "tp", "fp", "tv", "fv", "fe")]
        s = Status()
        s.length = ctypes.sizeof(Status)
        return s.free if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else None
    if sys.platform == "darwin":
        try:
            told = subprocess.run(["/usr/bin/vm_stat"], capture_output=True, text=True, timeout=10).stdout
            page = int(re.search(r"page size of (\d+) bytes", told).group(1))
            return page * sum(int(n) for n in re.findall(r"^Pages (?:free|inactive|speculative):\s+(\d+)", told, re.M))
        except (OSError, AttributeError, subprocess.SubprocessError):
            return None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except OSError:
        pass
    return None


def peak_memory():
    """The most RAM this process has used, in GB (10^9 bytes), or None."""
    if os.name == "nt":
        class Counters(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
                (n, ctypes.c_size_t) for n in ("peak", "now", "a", "b", "c", "d", "pagefile", "peak_pagefile")]
        c = Counters()
        c.size = ctypes.sizeof(Counters)
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        found = kernel.K32GetProcessMemoryInfo(ctypes.c_void_p(kernel.GetCurrentProcess()), ctypes.byref(c), c.size)
        return round(c.peak / 1e9, 2) if found else None
    import resource
    most = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(most * (1 if sys.platform == "darwin" else 1024) / 1e9, 2)


def free_disk(folder):
    """Free space on the folder's drive in bytes, or None where it can't be read. Every check asks here, so a test can answer."""
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


def enough(folder, memory_gb, disk_gb):
    """Stops before a job this machine has no room for."""
    free = free_memory()
    if free is not None and free < memory_gb * 1e9:
        raise Stop(f"This needs about {memory_gb} GB of free memory, and {free / 1e9:.1f} GB is free. "
                   "Close other programs and try again.")
    disk = free_disk(folder)
    if disk is not None and disk < disk_gb * 1e9:
        raise Stop(f"This needs about {disk_gb} GB of free disk space, and {disk / 1e9:.1f} GB is free.")


RESERVE_GB, FLOOR_GB = 2, 1       # free disk space to start a map's import with, beside what it needs; and while it runs


def nearly_full(folder):
    free = free_disk(folder)
    return free is not None and free < FLOOR_GB * 1e9


def room(needs):
    """Stops before a map's import that the disks have no room for. `needs` is [(folder, GB it will write there)]."""
    drives = {}
    for folder, gb in needs:
        name = Path(folder).resolve().anchor
        drives[name] = drives.get(name, 0) + gb
    for name, gb in drives.items():
        free = free_disk(name)
        if free is None:
            raise Stop(f"The free space on {name.rstrip(chr(92))} can't be read, so a map's import isn't started there.")
        free /= 1e9
        if free < gb + RESERVE_GB:
            raise Stop(f"The first render of a map needs about {gb + RESERVE_GB} GB of free space on {name.rstrip(chr(92))}, and {free:.1f} GB is free. "
                       "Free some space and try again. Later renders of the same map need less.")


def open_scene(blend):
    """Open a saved scene. What is open is dropped first: a big map takes gigabytes, and Blender would hold both."""
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name in [n for n in sys.modules if n.startswith("blender_take")]:    # the importer's own tables
        del sys.modules[name]
    gc.collect()
    bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False)


def places(text, word):
    at = text.find(word)
    while at >= 0:
        yield at
        at = text.find(word, at + 1)


def texts_in(blend, pattern, starts=None):
    """What `pattern` (bytes) finds in a saved scene, packed or not, without opening it. starts: the few ways a match can begin; looking for those first
    takes a few seconds for a big scene instead of a minute."""
    import zstandard
    found, tail = [], b""
    with blend.open("rb") as f:
        head = f.read(7)
        f.seek(0)
        if head != b"BLENDER" and not head.startswith(b"\x28\xb5\x2f\xfd"):
            raise Stop(f"{blend.name} isn't a scene this Blender saves.")
        data = f if head == b"BLENDER" else zstandard.ZstdDecompressor().stream_reader(f, read_across_frames=True)
        while block := data.read(1 << 22):
            text = tail + block
            if starts is None:
                hits = pattern.finditer(text)
            else:       # what stands before a match may be needed to judge it; the block before saw all of the first ones
                hits = filter(None, (pattern.match(text, at) for s in starts for at in places(text, s) if at >= 500 or not tail))
            found += [m[0][:120].decode("utf-8", "replace") for m in hits]
            tail = text[-1100:]
    return found


def file_of(item):
    """Where a picture, sound or volume of the open scene is. A scene saved on Windows names it with backslashes."""
    import bpy
    name = item.filepath if os.name == "nt" else item.filepath.replace("\\", "/")
    return Path(os.path.normpath(bpy.path.abspath(name, library=item.library)))


class Job:
    """What Sightline watches while Blender works: `progress.json` here, and `cancel` it may create."""

    def __init__(self, folder):
        self.folder = folder
        self.file = folder / "progress.json"
        self.cancel_file = folder / "cancel"
        self.run = os.environ.get("SIGHTLINE_ADDON_RUN")    # Sightline's name for this run, if it started it
        if not self.run:        # else the program that started this one cleared it, and a new one counts
            self.cancel_file.unlink(missing_ok=True)
        self.state = {"format": "sightline-blender-progress", "version": 1, "pid": os.getpid(), "run": self.run,
                      "status": "working", "step": "Starting", "message": "Starting Blender", "started": time.time()}
        self.places = [folder]      # whose drives must not fill up
        self.pace = None            # pace.Pace, until the frames tell the time left themselves
        self.lock = threading.Lock()
        self.tell()
        threading.Thread(target=self.guard, daemon=True).start()

    def tell(self, **changes):
        with self.lock:
            if "message" in changes:
                changes["message"] = homeless(changes["message"])
            self.state.update(changes, updated=time.time())
            write_json(self.file, self.state)

    def step(self, step, message, **more):
        print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)
        for old in ("done", "total", "seconds_left"):
            if old not in more:
                self.state.pop(old, None)
        if self.pace:
            self.pace.step(message)
            more.setdefault("seconds_left", round(self.pace.left()))
        self.tell(step=step, message=message, **more)
        self.check()

    def check(self):
        if self.cancel_file.exists():
            raise Cancelled("Cancelled.")

    def finish(self, status, message, **more):
        if (known := _OWN.get(Path(self.folder))) and (kept := known.kept):      # only what this run kept: the list may be what can't be read
            message += f" What wasn't as Sightline made it was kept: {', '.join(kept[:3])}{f' and {len(kept) - 3} more' if len(kept) > 3 else ''}."
        print(f"[{time.strftime('%H:%M:%S')}] {status}: {message}", flush=True)
        self.tell(status=status, message=message, **more)
        self.cancel_file.unlink(missing_ok=True)

    def guard(self):
        """Stops this process, and what it started, when the PC is about to run out of memory or disk space, or when a
        cancel is asked for during a step that can't stop by itself."""
        low = cancel = None
        while self.state["status"] == "working":
            time.sleep(1)
            now, free = time.time(), free_memory()
            try:
                if (pace := self.pace) and now - self.state["updated"] > 5:
                    self.tell(seconds_left=round(pace.left()))
            except Exception:       # only a number to look at, and this thread watches over the PC's memory and disk
                pass
            low = None if free is None or free >= LOW_MEMORY else low or now
            cancel = cancel or now if self.cancel_file.exists() else None
            why = None
            if low and now - low > LOW_SECONDS:
                why = "failed", "Stopped: this PC was almost out of memory. Close other programs and try again."
            elif full := next((p for p in self.places if nearly_full(p)), None):
                why = "failed", f"Stopped: {Path(full).resolve().anchor.rstrip(chr(92))} is almost full. Free some space and try again."
            elif cancel and now - cancel > 5:
                why = "cancelled", "Cancelled."
            if why:
                try:
                    self.finish(*why)
                finally:
                    sys.stdout.flush()
                    os._exit(4 if why[0] == "failed" else 3)
