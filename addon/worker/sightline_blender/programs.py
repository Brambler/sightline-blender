"""One lasting place for what NVIDIA's OptiX prepares before the first picture (Windows only).

OptiX turns Cycles' programs into ones for this card, two and a half minutes for a map's scene, and keeps them under LOCALAPPDATA.
A Sightline that is being tried out has that point at a folder of its own, so every copy waited again. Here the folder is asked from
Windows, and there is one for each Blender and driver: OptiX can't use what another driver prepared.

OPTIX_CACHE_PATH is NVIDIA's (optixDeviceContextSetCacheLocation in its OptiX guide). With a path it can't use OptiX keeps nothing,
so the folder is tried first, and when anything is wrong with it the setting is left out and all is as without this file. The unit of
its OPTIX_CACHE_MAXSIZE isn't written down there, so the limit is kept here.
"""

import contextlib
import ctypes
import os
import re
import time
from pathlib import Path

NAME = "blender-programs"
SETTING = "OPTIX_CACHE_PATH"
FILES = re.compile(r"optix\d*cache\.db(-journal|-wal|-shm)?|ready-(blur|still)", re.I)       # the last two are notes of `prepared`
OURS = re.compile(r"blender-(.+)-driver-(\d+(?:\.\d+){3})")
MOST = 512 * 2**20          # one map's scene takes 13 MB
UNUSED = 30 * 86400
FILLED = 8 * 2**20


def local_data():
    """The user's own local data folder, from Windows and not from LOCALAPPDATA."""
    class Guid(ctypes.Structure):
        _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    which = Guid(0xF1B32785, 0x6FBA, 0x4FCF, (ctypes.c_ubyte * 8)(0x9D, 0x55, 0x7B, 0x8E, 0x7F, 0x15, 0x70, 0x91))   # LocalAppData
    text = ctypes.c_wchar_p()
    ask = ctypes.WinDLL("shell32").SHGetKnownFolderPath
    ask.argtypes = (ctypes.POINTER(Guid), ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p))
    try:
        return Path(text.value) if ask(ctypes.byref(which), 0, None, ctypes.byref(text)) == 0 and text.value else None
    finally:
        free = ctypes.WinDLL("ole32").CoTaskMemFree
        free.argtypes, free.restype = (ctypes.c_void_p,), None
        free(ctypes.cast(text, ctypes.c_void_p))


def driver():
    """The NVIDIA driver's version, such as 32.0.16.2147, or None without one."""
    file = str(Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "nvcuda.dll")
    api = ctypes.WinDLL("version")
    size = api.GetFileVersionInfoSizeW(file, None)
    if not size:
        return None
    info, at, length = ctypes.create_string_buffer(size), ctypes.c_void_p(), ctypes.c_uint()
    if not (api.GetFileVersionInfoW(file, 0, size, info) and api.VerQueryValueW(info, "\\", ctypes.byref(at), ctypes.byref(length))):
        return None
    high, low = ctypes.cast(at, ctypes.POINTER(ctypes.c_uint32))[2:4]      # VS_FIXEDFILEINFO: dwFileVersionMS, dwFileVersionLS
    return f"{high >> 16}.{high & 0xFFFF}.{low >> 16}.{low & 0xFFFF}"


def linked(path):
    return path.is_symlink() or path.is_junction()


def empty(folder):
    """Delete OptiX's own files in one of these folders, nothing else. A file another Blender has open stays."""
    for file in list(folder.iterdir()):
        if FILES.fullmatch(file.name) and file.is_file() and not linked(file):
            with contextlib.suppress(OSError):
                file.unlink()


def tidy(place, mine, now=None):
    """Remove what no Blender here can use any more: another driver's, and another Blender's that was left alone for a month."""
    now = now or time.time()
    blender = OURS.fullmatch(mine.name)[1]
    for folder in list(place.iterdir()):
        found = OURS.fullmatch(folder.name)
        if folder == mine or not found or linked(folder) or not folder.is_dir():
            continue
        last = max((f.stat().st_mtime for f in folder.iterdir()), default=0)
        if found[1] == blender or now - last > UNUSED:
            empty(folder)
            with contextlib.suppress(OSError):
                folder.rmdir()
    if sum(f.stat().st_size for f in mine.iterdir() if f.is_file()) > MOST:
        empty(mine)


def keep(blender, data=None, version=None):
    """Have OptiX keep its programs in the lasting folder, in this process only. Returns the folder, or None when all stays as it was.
    Call it before Cycles looks for cards."""
    if os.name != "nt" or SETTING in os.environ:
        return None
    try:
        version = version or driver()
        data = data or local_data()
        if not version or not data or not data.is_dir() or str(data).startswith("\\\\"):    # not on a network drive, says NVIDIA
            return None
        place = data / "Sightline" / NAME
        mine = place / f"blender-{re.sub(r'[^0-9A-Za-z.]+', '-', blender)}-driver-{version}"
        mine.mkdir(parents=True, exist_ok=True)
        if any(linked(p) for p in (place.parent, place, mine)):
            return None
        trial = mine / f"trial-{os.getpid()}"
        trial.write_bytes(b"1")
        trial.unlink()
        with contextlib.suppress(OSError):
            tidy(place, mine)
    except (OSError, ValueError, AttributeError) as error:
        print("Prepared programs stay where NVIDIA keeps them:", type(error).__name__, flush=True)
        return None
    os.environ[SETTING] = str(mine)
    return mine


def ours():
    """The lasting folder, when it is the one in use."""
    mine = Path(os.environ.get(SETTING) or "")
    return mine if OURS.fullmatch(mine.name) else None


def note(blur):
    return "ready-blur" if blur else "ready-still"


def prepared(blur):
    """OptiX has drawn a picture, with or without blur of what moves. It has other programs for each."""
    if mine := ours():
        with contextlib.suppress(OSError):
            (mine / note(blur)).touch()


def to_prepare(blur):
    """Will OptiX prepare its programs before the first picture? It takes 2 to 3 GB more while it does. False where that can't be known."""
    mine = ours()
    if not mine:
        return False
    try:
        if not (mine / note(blur)).is_file():
            return True
        return sum(f.stat().st_size for f in mine.iterdir() if FILES.fullmatch(f.name)) < FILLED
    except OSError:
        return False
