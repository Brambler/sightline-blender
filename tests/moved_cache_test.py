"""Inside Blender: blender --background --factory-startup --python tests/moved_cache_test.py. A map kept from an earlier import still finds its pictures after its folder was moved."""
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "addon" / p) for p in ("worker", "sourcemvm/Python/blender")]
import blender_take as mvm


def pictures():
    return {i.name: Path(bpy.path.abspath(i.filepath)) for i in bpy.data.images if i.source == "FILE"}


with TemporaryDirectory() as root:
    root = Path(root).resolve()
    first, second, other = root / "first", root / "second", root / "elsewhere"
    first.mkdir()
    other.mkdir()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for folder, name in ((first, "wall"), (other, "own")):
        i = bpy.data.images.new(name, 4, 4)
        i.filepath_raw, i.file_format = str(folder / f"{name}.png"), "PNG"
        i.save()
        i.source = "FILE"
    bpy.ops.mesh.primitive_plane_add()
    m = bpy.data.materials.new("wall")
    m.use_nodes = True
    for i in list(bpy.data.images):
        if i.source == "FILE":
            m.node_tree.nodes.new("ShaderNodeTexImage").image = i
    bpy.context.object.data.materials.append(m)
    bpy.ops.export_scene.gltf(filepath=str(first / "place.glb"))
    version = "-".join(str(v) for v in bpy.app.version[:2])
    bpy.ops.wm.save_as_mainfile(filepath=str(first / f"place-blender-{version}.blend"), copy=True, relative_remap=False)

    mvm.load_cached_map(first / "place.glb")
    assert pictures() == {"wall": first / "wall.png", "own": other / "own.png"}, pictures()
    shutil.copytree(first, second)              # with the first folder still there, its copy must not lean on it
    mvm.load_cached_map(second / "place.glb")
    assert pictures() == {"wall": second / "wall.png", "own": other / "own.png"}, pictures()
    bpy.ops.wm.read_factory_settings(use_empty=True)
print("moved cache: all passed")
