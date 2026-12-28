"""Reads a map's surface pictures many at a time. SourceMVM starts Source2Viewer-CLI once or twice for each, and nearly all of that
time is the program opening CS2's package, so a map's 400 pictures took seven minutes."""
import os
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import bpy

from . import short
from .files import free_memory

AT_ONCE = 24        # names to a program: starting one costs half a second, and a Windows command line ends at 32,767 letters
PROGRAMS = 6        # at most; each takes up to 0.7 GB
LEFT = 4            # GB: what a guard leaves alone, and some for Blender itself
# The map's own file brings these along already. The few that are asked for all the same are read one by one.
THERE = {"g_tColor", "g_tNormal", "g_tAmbientOcclusion"}


def listed(materials):
    """The pictures these materials name, once each, in a fixed order."""
    found = set()
    for material in materials:
        source = material.get("vmat")
        params = source.get("TextureParams") if source else None
        found.update(v for k, v in (params.items() if params else ()) if k not in THERE and isinstance(v, str) and v.endswith(".vtex"))
    return sorted(found)


def parts(names):
    """Groups for one program each. It takes a name as the beginning of a path, and a comma parts two of them."""
    names = [n for n in names if re.fullmatch(r"[\w./+-]+", n)]
    return [names[i:i + AT_ONCE] for i in range(0, len(names), AT_ONCE)]


class Ahead:
    """Reads what the materials name when the first picture is asked for. Whatever isn't among it is read one by one, as before."""

    def __init__(self, cache, key, job):
        self.cache, self.key, self.job = Path(cache), key, job
        self.folder, self.read = None, {}       # {a picture's key: its file}

    def ready(self, name, package, converter, gameinfo, role):
        """Put a picture where SourceMVM looks for it. The same one can be asked for under several roles."""
        if self.folder is None:
            self.room = short.room(self.cache, "material-texture-ahead-")
            self.folder = Path(self.room.__enter__())
            self.read = {f.stem.rpartition("-")[2]: f for f in self.cache.glob("*.png")}     # from the last time
            keys = {n: self.key(n, package, converter, gameinfo) for n in listed(bpy.data.materials)}
            self.fetch({n: k for n, k in keys.items() if k and k not in self.read}, package, gameinfo.with_name("pak01_dir.vpk"), converter)
            self.job.step("map", "Building the surfaces")
        key = self.key(name, package, converter, gameinfo)
        to = self.cache / f"{role}-{key}.png"
        if key in self.read and not to.is_file():
            part = self.read[key]
            try:
                if part.parent == self.cache:       # it stands there under another role already
                    part = shutil.copyfile(part, self.folder / f"{role}.part")
                short.put(part, to)                # a map's pictures are gigabytes: they aren't kept twice
                self.read[key] = to
            except OSError:             # open somewhere, or gone: SourceMVM reads this one itself
                self.read.pop(key)

    def fetch(self, keys, package, shared, converter):
        """What the map's own package has comes from there, and the rest from the game's."""
        if not keys:
            return
        self.job.step("map", f"Reading {len(keys)} surface pictures", done=0, total=len(keys))
        try:
            said = subprocess.run([str(converter), "-i", str(package), "-l", "-e", "vtex_c"], capture_output=True, encoding="utf-8",
                                  errors="replace", check=False)
        except OSError:
            return
        own = set(re.findall(r"\S+\.vtex(?=_c)", said.stdout or ""))
        if said.returncode or not own:      # not knowing what the map has of its own, the game's could be taken for it
            return
        jobs = [(source, group) for source, some in ((package, [n for n in keys if n in own]), (shared, [n for n in keys if n not in own]))
                for group in parts(some)]

        busy, turn = [], threading.Lock()

        def run(number, source, group):
            out = self.folder / str(number)
            with turn:          # memory can get short while they run: then the next one waits, but one always goes on
                while busy and (free_memory() or 2**40) < (LEFT + 1) * 2**30:
                    time.sleep(0.2)
                busy.append(number)
            try:
                whole = read(out, source, group)
            finally:
                busy.remove(number)
            if not whole:       # the last picture can be half a one; SourceMVM reads these itself
                shutil.rmtree(out, ignore_errors=True)
                return {}
            return {keys[n]: p for n in group if (p := out / Path(n).with_suffix(".png")).is_file()}

        def read(out, source, group):
            try:
                return subprocess.run([str(converter), "-i", str(source), "-d", "-f", ",".join(n + "_c" for n in group), "-o", str(out),
                                       "--quiet"], capture_output=True, check=False).returncode == 0
            except OSError:
                return False

        done = 0
        spare = (free_memory() or 0) / 2**30 - LEFT
        with ThreadPoolExecutor(max(1, min(PROGRAMS, (os.cpu_count() or 2) // 2, int(spare)))) as pool:
            waiting = {pool.submit(run, i, *job): job for i, job in enumerate(jobs)}
            try:
                for ready in as_completed(waiting):
                    self.read.update(ready.result())
                    done += len(waiting[ready][1])
                    left = {"seconds_left": round(self.job.pace.left())} if self.job.pace else {}
                    self.job.tell(done=done, total=len(keys), **left)
                    self.job.check()
            except BaseException:
                pool.shutdown(cancel_futures=True)
                raise

    def close(self):
        if self.folder:
            self.room.__exit__(None, None, None)
