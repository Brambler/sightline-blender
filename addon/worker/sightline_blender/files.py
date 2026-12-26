"""Whole-file writes, hashes, the log, the progress file and the memory guard."""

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
    """A plain reason to stop, shown to the user as it is."""


class Cancelled(Stop):
    pass


def write_text(path, text):
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="utf-8", newline="\n")
    for wait in (0, .05, .2, .5, 1):
        time.sleep(wait)
        try:
            os.replace(part, path)
            return
        except PermissionError:    # someone is reading it this instant (Windows)
            last = sys.exc_info()[1]
    raise last


def write_json(path, value):
    write_text(path, json.dumps(value, indent=1, ensure_ascii=False) + "\n")


PROGRAM = ""        # the number of the program that started this Blender, set by run.py
MOST_MB = 256       # of one JSON file: ten players for minutes take a few dozen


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
            else:
                hits = filter(None, (pattern.match(text, at) for s in starts for at in places(text, s)))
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
        self.tell(step=step, message=message, **more)
        self.check()

    def check(self):
        if self.cancel_file.exists():
            raise Cancelled("Cancelled.")

    def finish(self, status, message, **more):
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
