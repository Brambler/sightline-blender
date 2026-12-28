"""Plain Python: python tests/effects_test.py

CS2's effect files are read in a few runs of the reader, whole, and nothing depends on that having worked."""
import os
import re
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ADDON = HERE.parent / "addon"
for part in ("worker", "pov"):
    sys.path.insert(0, str(ADDON / part))
sys.dont_write_bytecode = True
for name in ("bpy", "mathutils", "bmesh"):
    sys.modules.setdefault(name, mock.MagicMock())
# The importer's own reader of these files needs Blender; Python's literals do here.
sys.modules["blender_take_skins"] = types.SimpleNamespace(parse_kv3=lambda text: eval(text, {}))
import game_files  # noqa: E402
import impacts  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"picture" + b"\0\0\0\0IEND\xaeB`\x82"
picture = lambda name, **more: {"_class": "C_OP_RenderSprites", "m_vecTexturesInput": [{"m_hTexture": name, **more}]}
GAME = {
    "particles/a.vpcf": {"m_Children": [{"m_ChildRef": "particles/b.vpcf"}, {"m_ChildRef": "particles/smoke.vpcf"}, {"m_ChildRef": "particles/b_cheap.vpcf"},
                                        {"m_ChildRef": "particles/off.vpcf", "m_bDisabled": True}]},
    "particles/b.vpcf": {"m_Renderers": [picture("materials/b.vtex"), picture("materials/normal.vtex", m_nTextureType="NORMAL"), {
        "_class": "C_OP_RenderSprites", "m_vecTexturesInput": [{"m_hTexture": "materials/sheet.vtex"}, {"m_hTexture": "materials/breakup.vtex"}]}],
        "m_Children": [{"m_ChildRef": "particles/a.vpcf"}]},
    "particles/smoke.vpcf": {"m_Renderers": [picture("materials/smoke.vtex")]},
    "particles/alone.vpcf": {"m_Renderers": [picture("materials/alone.vtex")], "m_Children": [{"m_ChildRef": "particles/unread.vpcf"}]},
    "particles/unread.vpcf": {}, "particles/b_cheap.vpcf": {}, "particles/off.vpcf": {}, "materials/decal.vmat": {},
    **{f"particles/many{i}.vpcf": {"m_Renderers": [picture(f"materials/many{i}.vtex")]} for i in range(60)},
}


class Reader:
    """Source2Viewer's converter, as far as this goes."""

    def __init__(self, broken=()):
        self.runs, self.broken = [], broken

    def __call__(self, command, **_):
        out = Path(command[command.index("-o") + 1])
        names = [n.removesuffix("_c") for n in command[command.index("-f") + 1].split(",")]
        self.runs.append(names)
        if any(n in self.broken for n in names):
            raise subprocess.TimeoutExpired(command, 600)
        for n in names:
            to = out / n
            to.parent.mkdir(parents=True, exist_ok=True)
            if n.endswith(".vpcf"):
                to.write_text(repr(GAME[n]), encoding="utf-8")
            elif n.endswith("sheet.vtex"):
                to.with_suffix(".mks").write_text("sequence 0\n")
                (to.parent / "sheet_0.png").write_bytes(PNG)
            elif n.endswith(".vmat"):       # every decal brings the same picture along
                to.write_text("decal")
                (to.parent / "shared.png").write_bytes(PNG)
            else:
                to.with_suffix(".png").write_bytes(PNG)
        return types.SimpleNamespace(returncode=0)


def files(where, reader):
    return impacts.Files(str(where), "cli", "pak")


def asked(reader):
    return sorted(n for run in reader.runs for n in run)


def test_a_few_runs(t):
    with mock.patch.object(subprocess, "run", reader := Reader()):
        f = files(t, reader)
        f.ahead(["particles/a.vpcf"], ["materials/decal.vmat"], ("smoke",), ["particles/alone.vpcf"])
        assert asked(reader) == ["materials/alone.vtex", "materials/b.vtex", "materials/breakup.vtex", "materials/decal.vmat", "materials/sheet.vtex",
                                 "particles/a.vpcf", "particles/alone.vpcf", "particles/b.vpcf", "particles/smoke.vpcf"], asked(reader)
        assert len(reader.runs) == 3, reader.runs
        assert f.tree("particles/a.vpcf") == ["particles/a.vpcf", "particles/b.vpcf", "particles/smoke.vpcf"]
        f.ahead(["particles/a.vpcf"], ["materials/decal.vmat"], ("smoke",), ["particles/alone.vpcf"])
        assert len(reader.runs) == 3, "it is all there"
        assert not list(t.glob("part-*"))


def test_side_by_side(t):
    with mock.patch.object(subprocess, "run", reader := Reader()):
        files(t, reader).ahead([f"particles/many{i}.vpcf" for i in range(60)], ["materials/decal.vmat"])
        assert len(reader.runs) == 6 and max(map(len, reader.runs)) <= game_files.AT_ONCE, [len(r) for r in reader.runs]
        assert len(list((t / "materials").glob("many*.png"))) == 60
        assert all(game_files.whole(str(p)) for p in t.rglob("*.png"))


def test_the_same_picture_from_two(t):
    names = [f"materials/d{i}.vmat" for i in range(game_files.AT_ONCE * 6)]
    with mock.patch.object(subprocess, "run", Reader()):
        game_files.exports("cli", "pak", names, str(t))
    assert (t / "materials/shared.png").read_bytes() == PNG and len(list((t / "materials").glob("d*.vmat"))) == len(names)


def test_short_of_memory(t):
    for free in (None, 0, 5 * 2**30):
        with mock.patch.object(subprocess, "run", reader := Reader()), mock.patch.object(game_files, "free_memory", lambda: free):
            game_files.exports("cli", "pak", [f"materials/m{free}-{i}.vtex" for i in range(50)], str(t))
        assert len(reader.runs) == 3


def test_it_may_fail(t):
    """The one that can't be read is asked for again when it is needed, and only then is it an error."""
    with mock.patch.object(subprocess, "run", Reader(broken=["materials/b.vtex"])):
        f = files(t, None)
        f.ahead(["particles/a.vpcf"])
        assert f.read("particles/b.vpcf")
    with mock.patch.object(subprocess, "run", reader := Reader()):
        f.fetch(["materials/b.vtex"])
        assert (t / "materials/b.png").is_file() and re.fullmatch(r"materials/b\.vtex", reader.runs[0][0])


failed = 0
for name, test in [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]:
    with tempfile.TemporaryDirectory(prefix="effects-", ignore_cleanup_errors=True) as where:
        try:
            test(Path(where))
        except Exception as error:
            failed += 1
            import traceback
            print("FAILS", name, traceback.format_exc()[-700:])
print("effects:", f"{failed} FAILED" if failed else "passed")
sys.exit(bool(failed))
