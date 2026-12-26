"""In Blender: blender --background --factory-startup --python pictures_test.py
Surface pictures are read many at a time, each from the package SourceMVM would take it from, and land where it looks for them."""
import json
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "addon" / "worker"))
import bpy
from sightline_blender import pictures

calls = []


def program(command, **_):
    """Source2Viewer-CLI, made up: the map's package has a and b, the game's b, c and big; nobody has gone."""
    has = {"map.vpk": {"m/a", "m/b"}, "pak01_dir.vpk": {"m/b", "m/c"} | {f"m/n{i}" for i in range(60)}}[Path(command[2]).name]
    calls.append(command)

    class Said:
        returncode, stdout = 0, "\n".join(f"{n}.vtex_c CRC:1" for n in sorted(has))
    if "-l" not in command:
        out = Path(command[command.index("-o") + 1])
        for name in command[command.index("-f") + 1].split(","):
            name = name.removesuffix(".vtex_c")
            if name in has:
                (out / name).parent.mkdir(parents=True, exist_ok=True)
                (out / name).with_suffix(".png").write_text(f"{Path(command[2]).name} {name}")
    return Said


class Job:
    said, pace = [], None

    def step(self, step, message, **more):
        self.said.append((message, more))

    def tell(self, **more):
        self.said.append(("", more))

    def check(self):
        pass


with tempfile.TemporaryDirectory() as t:
    cache = Path(t)
    (cache / "layer-kc.png").write_text("from the last time")
    names = {"g_tColor1": "m/a.vtex", "g_tColor2": "m/b.vtex", "g_tMask": "m/c.vtex", "g_tHeight1": "m/gone.vtex", "g_tColor": "m/plain.vtex",
             "g_nNumber": 3, "g_tOdd": "m/a,b.vtex"}
    for i in range(3):
        m = bpy.data.materials.new(f"m{i}")
        m["vmat"] = {"ShaderName": "x", "TextureParams": {**names, **{f"g_t{i}_{k}": f"m/n{i * 20 + k}.vtex" for k in range(20)}}}
    bpy.data.materials.new("no source")
    pictures.subprocess.run = program
    ahead = pictures.Ahead(cache, lambda name, *_: None if "," in name else "k" + Path(name).stem, Job())
    ask = lambda name, role: ahead.ready(name, cache / "map.vpk", "cli.exe", cache / "pak01_dir.vpk", role)
    ask("m/a.vtex", "glass")
    ask("m/b.vtex", "layer")
    ask("m/b.vtex", "water")
    ask("m/c.vtex", "glass")
    ask("m/gone.vtex", "layer")
    ask("m/a,b.vtex", "layer")
    got = {p.name: p.read_text() for p in cache.glob("*.png")}
    assert got == {"glass-ka.png": "map.vpk m/a", "layer-kb.png": "map.vpk m/b", "water-kb.png": "map.vpk m/b",
                   "layer-kc.png": "from the last time", "glass-kc.png": "from the last time"}, got
    read = [c for c in calls if "-l" not in c]
    asked = [n for c in read for n in c[c.index("-f") + 1].split(",")]
    assert len(asked) == len(set(asked)) == 63 and len(read) == 4, (len(asked), len(read))       # not c, not plain, and each once
    assert Job.said[0] == ("Reading 63 surface pictures", {"done": 0, "total": 63}) and Job.said[-2][1]["done"] == 63, Job.said
    assert not [f for f in ahead.folder.rglob("a.png")] and not [f for f in ahead.folder.rglob("*.part")], "gigabytes, twice"
    ahead.close()
    assert not [p for p in cache.iterdir() if p.is_dir()], "something was left behind"

    # A picture that is open in another program, or gone since it was read, is left to SourceMVM as well, and the import goes on.
    pictures.subprocess.run, name = program, Path(tempfile.mkdtemp(dir=t))
    ahead = pictures.Ahead(name, lambda n, *_: "k" + Path(n).stem, Job())
    ask = lambda n, role: ahead.ready(n, cache / "map.vpk", "cli.exe", cache / "pak01_dir.vpk", role)
    ask("m/n1.vtex", "layer")
    (name / "layer-kn1.png").unlink()
    ask("m/n1.vtex", "glass")
    with open(next(ahead.folder.rglob("n2.png")), "rb"):
        ask("m/n2.vtex", "layer")
    ask("m/n3.vtex", "layer")
    assert [p.name for p in name.glob("*.png")] == ["layer-kn3.png"], list(name.glob("*.png"))
    ahead.close()

    # Whatever goes wrong, a picture is right or it isn't there, and then SourceMVM reads it itself.
    def failing(kind):
        def run(command, **k):
            said = program(command, **k)
            if ("-l" in command) != kind.startswith("list"):
                return said
            if kind.endswith("can't start"):
                raise FileNotFoundError(command[0])
            said.returncode, said.stdout = (0, "") if kind == "list empty" else (1, "")
            return said
        return run

    for kind in ("list fails", "list empty", "list can't start", "read fails", "read can't start"):
        pictures.subprocess.run, name = failing(kind), Path(tempfile.mkdtemp(dir=t))
        ahead = pictures.Ahead(name, lambda n, *_: "k" + Path(n).stem, Job())
        ahead.ready("m/b.vtex", cache / "map.vpk", "cli.exe", cache / "pak01_dir.vpk", "glass")
        assert not list(name.rglob("*.png")), kind
        ahead.close()

    # Memory for as many as may run, then for none once the first are at work: from there one at a time.
    now, most = [], []

    def slow(command, **k):
        if "-l" in command:
            return program(command, **k)
        now.append(1)
        most.append(len(now))
        time.sleep(0.1)
        now.pop()
        return program(command, **k)

    pictures.subprocess.run, pictures.AT_ONCE = slow, 4
    for free, together in (((20,), 2), ((8, 4.2), 1), ((3,), 1), ((None,), 1)):
        said, name = iter(free), Path(tempfile.mkdtemp(dir=t))
        last = [None]

        def memory():
            last[0] = next(said, last[0])
            return last[0] and last[0] * 2**30

        pictures.free_memory = memory
        most.clear()
        ahead = pictures.Ahead(name, lambda n, *_: "k" + Path(n).stem, Job())
        ahead.ready("m/a.vtex", cache / "map.vpk", "cli.exe", cache / "pak01_dir.vpk", "glass")
        assert len(most) > 10 and (max(most) >= together if together > 1 else max(most) == 1), (free, most)
        ahead.close()
print("pictures: all passed")
