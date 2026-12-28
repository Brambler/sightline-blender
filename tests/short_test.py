"""Plain Python: python tests/short_test.py. No path that the add-on opens may be longer than Blender's Python can, however long the names above it are.

This Python can open longer ones, so each path it opens, makes, moves or hands to a program is counted."""
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

ADDON = Path(__file__).resolve().parents[1] / "addon"
sys.path[:0] = [str(ADDON / "worker"), str(ADDON / "pov")]
sys.dont_write_bytecode = True
package = sys.modules["sightline_blender"] = types.ModuleType("sightline_blender")
package.__path__ = [str(ADDON / "worker" / "sightline_blender")]
for name in ("bpy", "bmesh", "mathutils", "mathutils.bvhtree", "zstandard"):
    sys.modules.setdefault(name, mock.MagicMock())
import game_files  # noqa: E402
from sightline_blender import absent, files, pictures, short  # noqa: E402

GAME = "materials/models/props/de_train/hr_train_s2/train_windows/train_window_old_factory_glass_01_broken_opaque_vmat_g_ttransmissivecolor_e6db66fc.vtex"
assert len(GAME) + 2 == 147
SEEN = []


def heard(event, args):
    if event in ("open", "os.mkdir", "os.rename", "os.remove"):
        SEEN.extend(str(a) for a in args[:2 if event == "os.rename" else 1] if isinstance(a, (str, os.PathLike)))


sys.addaudithook(heard)


def folder(top, length):
    """One with a path as long as that, with letters from outside English in it."""
    path = os.path.join(str(top), "Zoë Łukasz 名前")
    path = os.path.join(path, "x" * (length - len(path) - 1))
    os.makedirs(path)
    return path


def converter(command, **_):
    """Makes what it is asked for under the game's own names, as Source 2 Viewer does."""
    if "-l" in command:
        return types.SimpleNamespace(returncode=0, stdout=GAME + "_c\n")
    out = Path(command[command.index("-o") + 1])
    for name in command[command.index("-f") + 1].split(","):
        name = re.sub("_c$", "", name)
        made = out / (name if name.endswith(".vents") else name.replace(".vtex", ".png"))
        SEEN.append(str(made))
        made.parent.mkdir(parents=True, exist_ok=True)
        made.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0\0\0\0IEND\xaeB`\x82")
    return types.SimpleNamespace(returncode=0, stdout="", stderr="")


def longest():
    most = max(SEEN, key=len)
    assert len(most) <= short.MOST, (len(most), most)
    SEEN.clear()


def test_the_games_long_names(t):
    """In the longest folder that is let in, and in a short one, where nothing leaves it."""
    windows = os.path.join(str(t), "temp")
    os.makedirs(windows)
    for length in (short.MOST - 1 - short.KEPT, len(str(t)) + 30):
        kept = folder(t / str(length), length)
        with mock.patch.object(short, "SHORT", windows), mock.patch.object(subprocess, "run", converter):
            short.check(kept, t)
            fixes = os.path.join(kept, "map-fixes-0123456789abcdef")
            game_files.export("cli", "pak", [GAME], fixes, flat=True)
            assert os.path.isfile(game_files.kept(fixes, GAME[:-5] + ".png")) and os.listdir(fixes) == [os.path.basename(game_files.kept(fixes, GAME[:-5] + ".png"))]
            assert absent.convert(["cli", "-f", "maps/de_ancient_night_vanity/entities/default_ents.vents_c"], os.path.join(kept, "map-fixes"),
                                  "maps/de_ancient_night_vanity/entities/default_ents.vents", 9)
            ahead = pictures.Ahead(kept, lambda *_: "0" * 24, mock.MagicMock(pace=None))
            with mock.patch.object(pictures, "listed", lambda _: [GAME]):
                ahead.ready(GAME, Path("map.vpk"), "cli", Path("gameinfo.gi"), "texture")
            ahead.close()
            assert (Path(kept) / f"texture-{'0' * 24}.png").is_file()
        assert not os.listdir(windows), "something stayed in Windows' folder"
        longest()


def test_told_in_words(t):
    limit = short.MOST - 1 - short.KEPT
    short.check("C:/" + "k" * (limit - 3), "C:/r")
    for kept, made, word in (("C:/" + "k" * (limit - 2), "C:/r", "keeps this add-on's files"), (None, "C:/" + "r" * 200, "This render folder")):
        try:
            short.check(kept, made)
        except files.Stop as error:
            assert word in str(error) and "too long a path" in str(error)
        else:
            raise AssertionError(word)
    with mock.patch.object(short, "SHORT", "C:/" + "t" * 200):
        try:
            with short.room("C:/" + "k" * 200):
                raise AssertionError
        except files.Stop as error:
            assert "temporary files" in str(error)
    assert "too long" in short.said(FileNotFoundError(2, "No such file", "C:/" + "x" * 260)) and not short.said(FileNotFoundError(2, "No such file", "C:/x"))
    long, there = "C:/" + "x" * 260, "C:/Zoë/wall.png"
    assert "too long" in short.said(RuntimeError(f"Error: Cannot read '{long}': No such file")) and not short.said(RuntimeError(f"Error: Cannot read '{there}'"))
    folder_ = OSError(22, "Too long", "C:/" + "x" * 246, 206)
    assert "too long" in short.said(folder_) and not short.said(FileNotFoundError(2, "No such file", "C:/" + "x" * 247))
    for other in (ValueError("x"), PermissionError(13, "In use", long), OSError(28, "Full", long), RuntimeError("x"), FileNotFoundError()):
        assert short.said(other) is None, other


def test_from_another_drive(t):
    """Windows' folder and the kept one can be on two drives: then it is a copy, whole or not at all."""
    a, b = t / "a", t / "b"
    a.write_bytes(b"new")
    b.write_bytes(b"old")
    real = os.replace

    def replace(x, y):
        if Path(x) == a:
            raise OSError(18, "another drive")
        real(x, y)
    with mock.patch.object(os, "replace", replace):
        with mock.patch.object(shutil, "copyfile", side_effect=OSError(28, "full")):
            try:
                short.put(a, b)
            except OSError:
                pass
        assert b.read_bytes() == b"old" and a.exists() and sorted(p.name for p in t.iterdir()) == ["a", "b"]
        short.put(a, b)
    assert b.read_bytes() == b"new" and [p.name for p in t.iterdir()] == ["b"]


def test_what_an_ended_program_left(t):
    """It goes at the next import. A folder without our mark isn't ours, whatever its name, and one with it that is in use stays."""
    ended, theirs, named = (t / n for n in ("slb-abcdefgh", "slb-projects", "slb-somebody-elses"))
    for p in (ended, theirs, named):
        (p / "f").mkdir(parents=True)
        (p / "f/x").write_bytes(b"x")
        os.utime(p, (1, 1))
    for p in (ended, named):
        (p / short.MARK).write_bytes(b"")
    with mock.patch.object(short, "SHORT", str(t)):
        with short.room("C:/" + "k" * 200) as inside:
            Path(inside, "wall.png").write_bytes(b"x")
            short.check("C:/k", "C:/r")
            assert Path(inside).parents[1] == t and Path(inside, "wall.png").is_file() and not ended.exists()
        assert sorted(p.name for p in t.iterdir()) == ["slb-projects", "slb-somebody-elses"] and (theirs / "f/x").is_file()
        # A file that something else holds stays for now, and the folder keeps its mark, so it goes later.
        with short.room("C:/" + "k" * 200) as inside:
            held = open(Path(inside, "held"), "x")
        top = Path(inside).parent
        for _ in range(2):
            assert held.name and Path(held.name).is_file() and (top / short.MARK).is_file()
            short.check("C:/k", "C:/r")
        held.close()
        short.check("C:/k", "C:/r")
        assert not top.exists()


def test_which_drives_need_room(t):
    with mock.patch.object(short, "SHORT", "C:\\Temp"):
        assert short.elsewhere("D:\\" + "k" * 100) == "C:\\Temp"
        assert short.elsewhere("c:\\" + "k" * 100) is None and short.elsewhere("D:\\k") is None


def test_the_drawing_part_stands_alone(t):
    """Other computers get the folder sightline_blender and nothing else, so nothing in it may ask for a file beside it."""
    known = {*sys.stdlib_module_names, "bpy", "bmesh", "mathutils", "bpy_extras", "bl_ext", "numpy", "zstandard", "gpu", "imbuf", "addon_utils"}
    beside = {p.stem for p in [*(ADDON / "worker").glob("*.py"), *(ADDON / "pov").glob("*.py"), *(ADDON / "sourcemvm").rglob("*.py")]}
    for file in (ADDON / "worker" / "sightline_blender").rglob("*.py"):
        for node in ast.parse(file.read_text(encoding="utf-8")).body:
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) and not node.level else []
            for n in names:
                assert n.split(".")[0] in known and n.split(".")[0] not in beside - known, (file.name, n)


failed = 0
for name, test in [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]:
    with tempfile.TemporaryDirectory(prefix="s-") as where:
        try:
            test(Path(where).resolve())
            print("ok", name)
        except Exception as error:
            import traceback
            failed += 1
            traceback.print_exc()
            print("FAILS", name, type(error).__name__, str(error)[:300])
print(f"short: {failed} FAILED" if failed else "short: passed")
sys.exit(1 if failed else 0)
