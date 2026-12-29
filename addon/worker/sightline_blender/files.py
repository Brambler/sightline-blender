"""Whole-file writes, hashes, the log, the progress file and the memory guard."""

import contextlib
import ctypes
import errno
import gc
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

LOW_MEMORY = 2 * 2**30
LOW_PROMISED = 2**30
LOW_SECONDS = 10


class Stop(Exception):
    """A plain reason to stop, shown to the user as it is. `details`, with files and commands, is for whoever works in the folder: it goes into the output."""

    def __init__(self, reason, details=""):
        super().__init__(reason)
        self.details = details


class NoRecording(Stop):
    """The shot's scene has to be made from a CS2 recording, and none came with the request."""


class Busy(Stop):
    """A file is there but can't be read right now. That says nothing about what is in it."""


class Cancelled(Stop):
    pass


class CardFailed(Stop):
    """The graphics card can't draw in the way this clip needs."""


class Again(Exception):
    """The scene is made and saved. The add-on's program starts a new Blender that draws it: this one still holds gigabytes of what the import needed."""


def sync(f):
    """An open file's contents onto the drive. Some network drives and sticks can't be asked for that; then it goes on without. Windows says so with
    EBADF whatever went wrong, but a drive that is full has said it when the file was written."""
    try:
        os.fsync(f.fileno())
    except OSError as error:
        if error.errno in (errno.ENOSPC, errno.EIO):
            raise


def flush(path):
    """Have the drive hold what is in the file. Without that, a PC that goes off can leave a file of the right length and name with nothing but zeros in it."""
    for wait in (0, .2, 1):
        time.sleep(wait)
        with contextlib.suppress(PermissionError):      # a virus scanner has it: worth a wait, but not the work that is in the file
            with path.open("r+b") as f:
                sync(f)
            return


def swap(part, path, lasting=True):
    """Give a finished file its place. After a power cut there is then the old one or the new one, whole. `lasting`: not for one that is only looked at
    while it is new."""
    if lasting:
        flush(part)
    for wait in (0, .05, .2, .5, 1):
        time.sleep(wait)
        try:
            os.replace(part, path)
            return
        except PermissionError:    # someone is reading it this instant (Windows)
            last = sys.exc_info()[1]
    raise last


def write_text(path, text, lasting=True):
    """For the add-on's own notes. What the user may change goes through `Own`."""
    part = path.with_name(path.name + ".part")
    try:
        part.write_text(text, encoding="utf-8", newline="\n")
        swap(part, path, lasting)
    except PermissionError as error:
        raise Busy(f"{path.name} can't be written right now ({type(error).__name__}). Another program may have it open. Nothing was lost. "
                   "Start this again in a minute.") from None


def as_text(value):
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


def write_json(path, value, lasting=True):
    write_text(path, as_text(value), lasting)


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
            with patient(lambda: self.file.open("a", encoding="utf-8", newline="\n"), ".made in the render's folder") as f:
                f.write(f"{'' if self.whole else chr(10)}{digest} {name}\n")
                f.flush()
                sync(f)        # before the file it tells of gets its place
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
            raise Busy(f"{self.name(path)} can't be read right now ({why}). Another program may have it open. Nothing was lost. Start this again in a minute.")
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
    """What the file says. Stop if it is missing or damaged, Busy if it can't be read right now."""
    def look():
        try:
            return small(path).read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            raise Stop(f"{path.name} is missing from {path.parent.name}.") from None
    try:
        return json.loads(patient(look, path.name))
    except ValueError as error:
        raise Stop(f"{path.name} can't be read: {error}") from None


def if_whole(path):
    """What a note of the add-on's own says, or {} if it is missing or damaged. For what the add-on can do without, or write anew. Still Busy if it can't
    be read right now: that says nothing about what is in it."""
    try:
        found = read_json(path)
    except Busy:
        raise
    except Stop:
        return {}
    return found if isinstance(found, dict) else {}


def patient(read, name):
    """What `read()` returns. While Windows doesn't let it, it is tried again for a few seconds; then Busy."""
    for wait in (0, .2, 1, 3):
        time.sleep(wait)
        try:
            return read()
        except OSError as error:
            why = type(error).__name__
    raise Busy(f"{name} can't be read right now ({why}). Another program may have it open. Nothing was lost. Start this again in a minute.")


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


def refuse_projects(root):
    """Blender reads the project (.blender_project/project.toml) beside a scene, or the next one above it, and then asks for the colour settings file named
    there, on another computer too. So none in the render folder, and above it only one that names nothing. By hand it is the user's own business."""
    if not from_sightline():
        return
    where = ".blender_project"
    if root.name.lower() == where or any(name.lower() == where for _, folders, names in os.walk(root) for name in folders + names):
        raise Stop("This render folder holds a Blender project, .blender_project, which Sightline doesn't open. Remove it and try again.")
    for above in root.parents:
        if not os.path.lexists(above / where):
            continue
        try:
            plain = set(tomllib.loads((above / where / "project.toml").read_text(encoding="utf-8"))) <= {"schema_version", "name"}
        except FileNotFoundError:
            plain = True
        except (OSError, ValueError):
            plain = False
        if not plain:
            raise Stop(f"There is a Blender project in {above}, and Blender would use its settings for this render. Keep your renders in another folder, "
                       "or remove .blender_project there.")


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


def memory_status():
    """What Windows says about its memory (MEMORYSTATUSEX), or None."""
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("total", "free", "limit", "promised", "tv", "fv", "fe")]
    s = Status()
    s.length = ctypes.sizeof(Status)
    return s if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else None


def page_files(ram, wanted=None, disk=None):
    """Windows' page files as [(path, how large each may become, in bytes)]. One it looks after itself: three times the RAM or 4 GB, whichever is more, but no
    more than an eighth of the drive (Microsoft, "How to determine the appropriate page file size"). `wanted`: its setting, one line a file: path, least and
    most MB."""
    if wanted is None:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management") as key:
            wanted = winreg.QueryValueEx(key, "PagingFiles")[0]
    found = []
    for line in filter(str.strip, wanted):
        path, _, last = line.rsplit(None, 2) if re.search(r"\s\d+\s+\d+$", line) else (line.strip(), "0", "0")
        if not path[:1].isalpha():      # "?:": Windows chooses the drive
            path = os.environ.get("SystemDrive", "C:") + path[2:]
        found.append((path, int(last) * 2**20 or min(max(3 * ram, 4 * 2**30), (disk or shutil.disk_usage)(path[:2] + "\\").total // 8)))
    return found


def page_growth(ram, there, wanted=None, disk=None, size=os.path.getsize):
    """How much larger the page files can still become, in bytes, each on its own drive with 1 GB left over there. `there`: how large they are in all."""
    grow, left = {}, there
    for path, most in page_files(ram, wanted, disk):
        try:
            now = size(path)
        except OSError:         # it can't be asked, or isn't made yet: then it is what the others aren't
            now = left
        left = max(0, left - now)
        grow[path[:2].upper()] = grow.get(path[:2].upper(), 0) + max(0, most - now)
    return sum(min(more, max(0, (disk or shutil.disk_usage)(drive + "\\").free - 2**30)) for drive, more in grow.items())


def promised_memory():
    """How much more memory Windows can promise to programs, in bytes, with its page files grown as far as they may; None where that isn't known. A graphics
    card's memory counts in it too. Beyond it a program gets none, and Blender then ends without a word, with RAM still free."""
    try:
        if os.name != "nt" or not (s := memory_status()):
            return None
        return s.promised + page_growth(s.total, max(0, s.limit - s.total))
    except (OSError, ValueError):
        return None


def free_memory():
    """Free RAM in bytes (on a Mac, with what the system gives back when asked), or None where it can't be read."""
    if os.name == "nt":
        return s.free if (s := memory_status()) else None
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


def enough(folder, memory_gb, disk_gb, promised_gb=0):
    """Stops before a job this machine has no room for. `promised_gb`: what Blender asks Windows for in all, the graphics card's part included."""
    free, more = free_memory(), promised_memory()
    if more is not None and more < promised_gb * 1e9:
        raise Stop(f"This needs about {promised_gb} GB of memory, and Windows can give programs only {more / 1e9:.1f} GB more. Close other programs and try "
                   "again. If that isn't enough, let Windows manage the size of its paging file, or make room on its drive.")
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
    bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False)


def places(text, word):
    at = text.find(word)
    while at >= 0:
        yield at
        at = text.find(word, at + 1)


def unpacked(blend):
    """A saved scene's bytes in pieces, as Blender reads them. Where a packed scene ends with a table of its parts, as Blender's own do, it finds the parts by
    that table (source/blender/blenlib/intern/filereader_zstd.cc) and passes over what the table calls empty. So a table that doesn't fit its parts is
    refused: Blender would read another scene than the one looked at here. Without a table, as `pack_scene` leaves it, both read from start to end."""
    import zstandard
    strange = Stop(f"{blend.name} isn't a scene this Blender saves.")
    with blend.open("rb") as f:
        head = f.read(7)
        if head == b"BLENDER":
            f.seek(0)
            yield from iter(lambda: f.read(1 << 22), b"")
            return
        size = f.seek(0, 2)
        f.seek(max(0, size - 9))
        end = f.read(9)
        if not head.startswith(b"\x28\xb5\x2f\xfd") or len(end) < 9:
            raise strange
        if end[5:] != b"\xb1\xea\x92\x8f":
            f.seek(0)
            stream = zstandard.ZstdDecompressor().stream_reader(f, read_across_frames=True)
            try:
                yield from iter(lambda: stream.read(1 << 22), b"")
            except zstandard.ZstdError:
                raise strange from None
            return
        count, flags = struct.unpack("<IB", end[:5])
        row = 12 if flags & 0x80 else 8
        start = size - 9 - count * row - 8
        if flags & 0x7f or start < 8 * count:
            raise strange
        f.seek(start)
        table = f.read(8 + count * row)
        rows = [struct.unpack_from("<II", table, at) for at in range(8, len(table), row)]
        if struct.unpack_from("<II", table) != (0x184D2A5E, count * row + 9) or sum(packed for packed, _ in rows) != start:
            raise strange
        f.seek(0)
        for packed, whole in rows:
            part = zstandard.ZstdDecompressor().stream_reader(f.read(packed), read_across_frames=True)
            try:
                data = part.read(whole + 1) if 0 < whole <= 1 << 28 else b""        # no more than that: a small part can unpack to many GB
            except zstandard.ZstdError:
                raise strange from None
            if not data or len(data) != whole:
                raise strange
            yield data


def blocks(blend):
    """The kind of each block of a saved scene, in the file's order, as Blender 5 writes them: 17 bytes, then for each block its kind, a number, an address,
    its length and a count (source/blender/blenloader/BLO_core_bhead.hh, LargeBHead8). A shape inside a material or a scene isn't a block of its own kind."""
    pieces, piece, at = unpacked(blend), b"", 0

    def take(n, keep=True):
        nonlocal piece, at
        got = b""
        while n:
            if at == len(piece):
                piece, at = next(pieces, b""), 0
                if not piece:
                    raise Stop(f"{blend.name} isn't whole.")
            step = min(n, len(piece) - at)
            if keep:
                got += piece[at:at + step]
            at, n = at + step, n - step
        return got

    if not re.fullmatch(rb"BLENDER17-01v\d{4}", take(17)):
        raise Stop(f"{blend.name} isn't a scene this Blender saves.")
    while True:
        kind, _, _, size, _ = struct.unpack("<4siQqq", take(32))
        if kind == b"ENDB":
            return
        yield kind
        if size < 0:
            raise Stop(f"{blend.name} isn't whole.")
        take(size, keep=False)


def texts_in(blend, pattern, starts=None):
    """What `pattern` (bytes) finds in a saved scene, packed or not, without opening it. starts: the few ways a match can begin; looking for those first
    takes a few seconds for a big scene instead of a minute."""
    found, tail = [], b""
    for block in unpacked(blend):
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

    def __init__(self, folder, before=None):
        """`before`: what this run said last in an earlier Blender (`Again`)."""
        self.folder = folder
        self.file = folder / "progress.json"
        self.cancel_file = folder / "cancel"
        self.run = os.environ.get("SIGHTLINE_ADDON_RUN")    # Sightline's name for this run, if it started it
        if not self.run:        # else the program that started this one cleared it, and a new one counts
            self.cancel_file.unlink(missing_ok=True)
        self.state = {"format": "sightline-blender-progress", "version": 1, "pid": os.getpid(), "run": self.run,
                      "status": "working", "step": "Starting", "message": "Starting Blender", "started": time.time()}
        for said in ("started", "version", "recording_used", "kept") if before else ():
            if said in before:
                self.state[said] = before[said]
        self.kept = self.state.pop("kept", [])      # what the earlier Blender moved aside
        self.places = [folder]      # whose drives must not fill up
        self.slowly = False         # whether the processor draws, for want of a graphics card
        self.pace = None            # pace.Pace, until the frames tell the time left themselves
        self.lock = threading.Lock()
        self.tell()
        threading.Thread(target=self.guard, daemon=True).start()

    def tell(self, **changes):
        with self.lock:
            if "message" in changes:
                changes["message"] = homeless(changes["message"])
            self.state.update(changes, updated=time.time())
            try:
                write_json(self.file, self.state, lasting=False)
            except Busy:        # the next one says it, and hours of drawing don't end for it; how a run ended has to be told
                if self.state["status"] != "working" or "again" in changes:
                    raise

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

    def moved_aside(self):
        """Only what this run kept: the list of all files may be what can't be read."""
        known = _OWN.get(Path(self.folder))
        return [*self.kept, *(known.kept if known else ())]

    def finish(self, status, message, **more):
        if kept := self.moved_aside():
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
            now, free, more = time.time(), free_memory(), promised_memory()
            try:
                if (pace := self.pace) and now - self.state["updated"] > 5:
                    self.tell(seconds_left=round(pace.left()))
            except Exception:       # only a number to look at, and this thread watches over the PC's memory and disk
                pass
            low = low or now if free is not None and free < LOW_MEMORY or more is not None and more < LOW_PROMISED else None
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
