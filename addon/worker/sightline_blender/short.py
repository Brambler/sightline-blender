"""Room for the game's long file names. Blender opens no path of more than 259 characters, whatever Windows allows, and the game has names of 147, such as
materials/models/props/de_train/hr_train_s2/train_windows/train_window_old_factory_glass_01_broken_opaque_vmat_g_ttransmissivecolor_e6db66fc.vtex_c.
The folder of what is kept can be a hundred long before that. So what the converter makes under the game's own names goes to a folder that is short."""
import contextlib
import errno
import os
import re
import shutil
import tempfile
from pathlib import Path

MOST = 259          # characters in a path, for a folder it is 247
NAME = 150          # the longest of the game's, and a little
KEPT = 144          # the longest path inside the folder of what is kept
MADE = 100          # and inside a render folder: a version's own folder can have 44
OURS, MARK = re.compile(r"slb-[a-z0-9_]{8}"), "sightline-blender"
DRIVE = re.compile(r"[A-Za-z]:[\\/][^\n\"'<>|*?]*")
SHORT = tempfile.gettempdir()           # as Windows has it: while a recording is imported, Python's own is changed to a folder in it


def too_long(folder, what):
    return (f"{what} has too long a path for Blender: {len(str(folder))} characters. Move it to a folder nearer to the start of its drive, "
            "or give the folders above it shorter names, and try again.")


def _stop(text):
    from .files import Stop
    return Stop(text)


@contextlib.contextmanager
def room(near, prefix="part-"):
    """An empty folder that goes again: in `near` where names fit there, otherwise in Windows' folder for such things."""
    make = lambda place, prefix: tempfile.TemporaryDirectory(dir=place, prefix=prefix, ignore_cleanup_errors=True)
    if fits(near, len(prefix) + 8):
        with make(near, prefix) as folder:
            yield folder
        return
    if not fits(SHORT, 14):
        raise _stop(too_long(SHORT, "Windows' folder for temporary files"))
    with make(SHORT, "slb-") as folder, open(os.path.join(folder, MARK), "x"):      # open for as long as the folder is in use
        inside = os.path.join(folder, "f")
        os.mkdir(inside)
        yield inside
    if os.path.isdir(folder):       # something in it is still held: the next import clears it away
        with contextlib.suppress(OSError):
            open(os.path.join(folder, MARK), "x").close()


def fits(folder, more, name=NAME):
    return len(str(folder)) + 1 + more + 1 + name <= MOST


def elsewhere(kept):
    """Windows' folder, if what is made for `kept` goes there first and it is on another drive. None otherwise."""
    longest = len("material-texture-ahead-") + 8
    return SHORT if not fits(kept, longest) and Path(SHORT).resolve().anchor.lower() != Path(kept).resolve().anchor.lower() else None


def left_over():
    """Clear away what programs that were ended left. Only a folder with our mark in it, and Windows doesn't delete a mark that a program still holds."""
    with contextlib.suppress(OSError):
        for each in os.scandir(SHORT):
            with contextlib.suppress(OSError):
                if OURS.fullmatch(each.name) and each.is_dir(follow_symlinks=False) and not each.is_junction():
                    os.unlink(os.path.join(each.path, MARK))
                    shutil.rmtree(each.path, ignore_errors=True)
                    if os.path.isdir(each.path):        # something in it is still held, so the next import tries again
                        open(os.path.join(each.path, MARK), "x").close()


def put(made, to):
    """Move a file to where it is kept, whole or not at all, from another drive too."""
    try:
        os.replace(made, to)
    except OSError as error:
        if error.errno != errno.EXDEV and getattr(error, "winerror", None) != 17:
            raise
        part = f"{to}.{os.getpid()}"
        try:
            shutil.copyfile(made, part)
            os.replace(part, to)
        finally:
            with contextlib.suppress(OSError):
                os.unlink(part)
        os.unlink(made)


def check(kept, made):
    """Stop before anything is read when even the short names don't fit. `kept`: the folder of what is kept, if any. `made`: the render folder."""
    left_over()
    if kept and not fits(kept, -1, KEPT):
        raise _stop(too_long(kept, "The folder in which Sightline keeps this add-on's files"))
    if not fits(made, -1, MADE):
        raise _stop(too_long(made, "This render folder"))


def said(error):
    """What to tell the player when a path was too long after all, or None. Windows only says that the file isn't there."""
    if isinstance(error, FileNotFoundError) or getattr(error, "winerror", None) == 206:
        names, most = [str(n) for n in (error.filename, error.filename2) if n], MOST
        if getattr(error, "winerror", None) == 206:     # Windows' own word for it; a folder's limit is lower
            most = 0
    elif isinstance(error, RuntimeError):       # Blender's own word for a file it can't open names it in the text
        names, most = [n.strip() for n in DRIVE.findall(str(error))], MOST
    else:
        return None
    if any(len(os.path.abspath(n)) > most for n in names):
        return ("A file's path got too long for Blender. Move Sightline's render folder, or this copy of Sightline, to a folder nearer to the start of its "
                "drive and try again. The path is in log.txt.")
    return None
