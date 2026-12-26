"""Inside Blender: blender --background --factory-startup --python tests/guards_test.py. What a stranger's render folder, look or cache can't make the add-on do."""
import _winapi
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon/worker"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import made_up_shot
from sightline_blender import files, folder, parcel, take, world


def refused(what, call):
    try:
        call()
    except files.Stop as e:
        return str(e)
    raise SystemExit(f"{what} was taken")


def put(path, size=10):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


with TemporaryDirectory() as t:
    t = Path(t).resolve()

    # Links and junctions, at any depth, named by their place in the folder.
    mine, render = put(t / "elsewhere/mine.txt"), t / "render"
    (render / "versions/001").mkdir(parents=True)
    files.refuse_links(render)
    for place in ("tools", "versions/001/frames"):
        _winapi.CreateJunction(str(mine.parent), str(render / place))
        assert str(Path(place)) in refused("a junction", lambda: files.refuse_links(render))
        os.rmdir(render / place)
    files.refuse_links(render)
    assert mine.is_file()

    # The cache is kept small only where it is the add-on's, and only by what no run needs.
    cache = t / "cache"
    old, new = put(cache / "maps/a.glb", 3_000_000), put(cache / "newer/b.glb", 1_000_000)
    note, half = put(cache / "run-1"), put(cache / "map-export-7/c.glb", 3_000_000)
    os.utime(old.parent, (1, 1))
    os.utime(old, (1, 1))
    os.environ["SIGHTLINE_BLENDER_PROGRAM"] = "1"
    world.trim_cache(cache, .002)
    assert old.exists(), "a folder without Sightline's file was cleared"
    mark = put(cache / world.MARK)
    os.utime(mark, (1, 1))
    other = put(cache / "run-2")
    world.trim_cache(cache, .002)
    assert old.exists(), "cleared while another run was at work"
    other.unlink()
    _winapi.CreateJunction(str(mine.parent), str(cache / "linked"))
    world.trim_cache(cache, .002)
    assert not old.exists() and all(f.exists() for f in (new, note, half, mark, mine)), list(cache.iterdir())
    world.trim_cache(cache, 0)
    assert not new.exists() and all(f.exists() for f in (note, half, mark, mine)), list(cache.iterdir())
    os.rmdir(cache / "linked")

    # A scene's output nodes keep to the render folder.
    tree = bpy.data.node_groups.new("out", "CompositorNodeTree")
    bpy.context.scene.compositing_node_group = tree
    n = tree.nodes.new("CompositorNodeOutputFile")
    n.directory, n.file_name = str(render / "passes"), "depth"
    parcel.writes_inside(render)
    n.file_output_items.new("RGBA", "C:/out")
    refused("a slot on another drive", lambda: parcel.writes_inside(render))
    n.file_output_items.clear()
    for name in ("../x", "C:/x", "/x", "a/../../x"):
        n.file_name = name
        refused(name, lambda: parcel.writes_inside(render))
    n.file_name = "depth"
    for where in (t / "elsewhere", render.parent, Path(str(render) + "-2")):
        n.directory = str(where)
        refused(str(where), lambda: parcel.writes_inside(render))
    n.mute = True
    parcel.writes_inside(render)

    # Sizes, and names that become paths.
    big = t / "big.json"
    with big.open("wb") as f:
        f.truncate(300_000_000)
    refused("a huge file", lambda: files.read_json(big))
    made_up_shot.write(t / "whole/shot")
    addon, shot = Path(__file__).resolve().parents[1] / "addon", t / "whole/shot/shot.json"
    folder.Folder(t / "whole", addon)
    doc = json.loads(shot.read_text(encoding="utf-8"))
    for change in ({"map": "../../x"}, {"map": "a" * 65}, {"map": None}, *({"time": {**doc["time"], "frames": n}} for n in (0, 10**9, "16", 1.5, True))):
        shot.write_text(json.dumps({**doc, **change}), encoding="utf-8")
        refused(change, lambda: folder.Folder(t / "whole", addon))

for good in ("agents/models/a.glb", "a.glb", r"agents\a.glb"):
    assert take.inside(good), good
for bad in ("//pc/share/a.glb", r"\\pc\share\a.glb", "C:/a.glb", "C:a.glb", "../a.glb", "a/../../b.glb", "/a.glb", "", "a.glb:x"):
    assert not take.inside(bad), bad

home = str(Path.home())
for text in (home, home.upper(), home.replace("\\", "/"), home.replace("\\", "\\\\")):
    assert files.homeless(f"No {text}/x here") == "No ~/x here", text
print("guards: all passed")
