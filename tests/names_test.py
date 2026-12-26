"""In Blender: blender --background --factory-startup --python names_test.py
No player's name may get into a scene, and a name that is also a word of the map, the game or the add-on must not stop a shot."""
import contextlib
import json
import struct
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "addon" / "pov"), str(HERE.parent / "addon" / "worker")]
import bpy
import private
from sightline_blender import pov
from sightline_blender.files import Stop

ID = "76561197960265728"


def package(path, files):
    """One of the game's packages: only its list of contents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tree = b""
    for f in files:
        folder, name = f.rsplit("/", 1)
        name, ext = name.rsplit(".", 1)
        tree += b"\0".join(x.encode() for x in (ext, folder, name)) + b"\0" + struct.pack("<IHHIIH", 0, 3, 0, 0, 0, 0xffff) + b"abc" + b"\0\0"
    path.write_bytes(struct.pack("<III", 0x55aa1234, 2, len(tree) + 1) + bytes(16) + tree + b"\0")


def recording(folder, names):
    folder.mkdir()
    (folder / "manifest.json").write_text(json.dumps({"map": "de_x", "demo": "C:/demos/cup-final.dem"}), encoding="utf-8")
    lines = [{"viewedSteamId": ID, "entities": [{"label": n, "role": "player"} for n in names],
              "assets": [{"model": "agents/models/tm_wolf/tm_wolf.vmdl"}], "events": [{"kind": "player_death", "weapon": "smokegrenade"}, {"kind": "weapon_fire"}]}]
    (folder / "scene.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    return private.blank(folder)


def empty():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def thing(name):
    o = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(o)
    return o


with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    local = {"game": str(t / "game"), "cache": str(t / "cache")}
    package(t / "game" / "pak01_dir.vpk", ["agents/models/tm_wolf/tm_wolf.vmdl_c", "materials/metal/metalroof01.vmat_c", "lighting/sky_post.vpost_c"])
    package(t / "game" / "maps" / "de_x.vpk", ["maps/de_x/entities/default_ents.vents_c"])
    assert private.packed(t / "game" / "pak01_dir.vpk")[1:] == ["materials/metal/metalroof01.vmat", "lighting/sky_post.vpost"]
    # What the importer keeps of this map and this model, and of another map, which proves nothing here.
    for folder, name in (("de_x-12ab", "concrete_stairs_mesh"), ("tm_wolf-12ab", "tm_wolf.thirdperson_body"), ("de_other-12ab", "harbour_crane_mesh")):
        empty()
        thing(name)
        (t / "cache" / folder).mkdir(parents=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(t / "cache" / folder / (folder.split("-")[0] + "-blender-5-3.blend")))
    (t / "cache" / "skins").mkdir()
    (t / "cache" / "skins" / "12ace34-color.png").write_bytes(b"")
    count = 0

    def left(names, fill):
        """What the check finds with players of these names, in a scene that `fill` made after the check was set up."""
        global count
        empty()
        count += 1
        take = t / f"take-{count}"
        check = private.Check(recording(take, names), lambda: private.known(take, local))
        thing("concrete_stairs_mesh")      # in every one of these scenes
        thing("concrete_stairs_mesh.001")
        thing("tm_wolf.thirdperson_body.002")["asset"] = "agents/models/tm_wolf/tm_wolf.vmdl"
        thing("Gun space").animation_data_create().action = bpy.data.actions.new("Gun spaceAction")
        thing("Player 1")
        thing("tm wolf")
        for mark in ("smokegrenade", "weapon fire"):
            bpy.context.scene.timeline_markers.new(mark)
        bpy.data.images.new("12ace34-color.png", 4, 4)
        bpy.context.scene["mvm_post_processing"] = "lighting/sky_post.vpost"
        tree = bpy.data.node_groups.new("Source map fog", "ShaderNodeTree")
        tree.nodes.new("ShaderNodeMath")
        tree.nodes.new("ShaderNodeMath")
        fill()
        return check.left()

    def nothing():
        pass

    # Words that are in the scene without the player: of the map, a model, a file, a skin, the add-on, Blender, and a stand-in.
    for word in ("stairs", "concrete", "wolf", "thirdperson", "body", "agents", "models", "light", "post", "ace", "Gun", "space", "fog", "Source", "Math",
                 "Layout", "Player", "tm_wo", "smoke", "weapon"):
        assert left([word], nothing) == {}, word

    # The same names where they really leak: as the importer writes a player's things, and anywhere else.
    def label(text):
        n = bpy.data.node_groups["Source map fog"].nodes[0]
        n.label = text

    def track(text):
        bpy.data.objects["Gun space"].animation_data.nla_tracks.new().name = text

    leaks = {
        "objects": lambda n: thing(f"{n} (viewmodel)"),
        "actions": lambda n: bpy.data.actions.new(f"{n}: Action"),
        "action slot": lambda n: bpy.data.actions.new("x").slots.new("OBJECT", f"{n} legs"),
        "marker": lambda n: bpy.context.scene.timeline_markers.new(f"{n} kills Player 2"),
        "texts": lambda n: bpy.data.texts.new(f"of {n}"),
        "text": lambda n: bpy.data.texts.new("notes").from_string(f"1. {n}"),
        "node": lambda n: label(f"{n} smoke"),
        "scenes property": lambda n: bpy.context.scene.__setitem__("who", f"by {n}"),
        "track": lambda n: track(f"{n}, first"),
    }
    for word in ("stairs", "wolf", "smoke", "light", "ace", "Gun", "Math", "Some  Body", "\u0416\u0443\u043a", "a.b*c"):
        shown = " ".join(word.split())     # as the importer writes it
        for place, leak in leaks.items():
            assert left([word], lambda: leak(shown)) == {place: 1}, (word, place)
    assert left(["stairs"], lambda: thing("concrete_stairs_mesh stairs")) == {"objects": 1}      # beside a name that is known
    assert left(["stairs"], lambda: thing("mystairs_mesh")) == {"objects": 1}
    assert left(["metal"], lambda: thing("metalroof01 part")) == {} and left(["metal"], lambda: thing("mymetalroof01")) == {"objects": 1}
    assert left(["crane"], lambda: thing("harbour_crane_mesh")) == {"objects": 1}                 # known, but not from this map

    # A nickname that is a whole text stops, whatever that text is; so does one in a place that is never excused.
    assert left(["concrete_stairs_mesh"], nothing) == {"objects": 2}
    assert left(["tm_wolf"], lambda: thing("tm_wolf.001")) == {"objects": 1}
    assert left(["agents/models/tm_wolf/tm_wolf.vmdl"], nothing) == {"objects property": 1}
    assert left(["Gun space"], nothing) == {"objects": 1, "actions": 1}
    assert left(["stairs"], lambda: bpy.context.scene.timeline_markers.new("concrete_stairs_mesh")) == {"marker": 1}
    assert left(["smokegrenade"], nothing) == {"marker": 1}
    # Two letters: only as a whole text.
    assert left(["un"], nothing) == {} and left(["un"], lambda: thing("un")) == {"objects": 1} == left(["un"], lambda: thing("un.001"))
    # A player who is called like a stand-in: the stand-ins go round that name, so finding it means a leak.
    assert recording(t / "stand-ins", ["Player 1", "x", "Player 3"]) == {ID: "0", "Player 1": "Player 2", "x": "Player 4", "Player 3": "Player 5",
                                                                         "cup-final": "demo"}
    assert left(["Player 2"], nothing) == {} and left(["Player 2"], lambda: thing("Player 2")) == {"objects": 1}
    # IDs and the demo's name.
    assert left(["x"], lambda: thing(f"id {ID}")) == {"objects": 1} and left(["x"], lambda: thing("cup-final part")) == {"objects": 1}
    # Without the names that are known, everything counts.
    empty()
    check = private.Check({"stairs": "Player 1"})
    assert check.left() == {}
    thing("concrete_stairs_mesh")
    assert check.left() == {"objects": 1}

    # This computer's folders don't stay in the scene.
    bpy.context.scene["mvm_sky_file"] = "D:\\Some Body\\cache/sky-1.exr"
    private.cut_paths()
    assert bpy.context.scene["mvm_sky_file"] == "sky-1.exr"
    empty()

    # What the player reads when a shot is stopped: what to do, and the places only in the log.
    def still(*args, **kwargs):
        raise private.StillNamed("objects (1)")

    sys.modules["recording"] = types.SimpleNamespace(import_recording=still)
    try:
        pov.import_shot(t, {"kind": "pov", "time": {"start_tick": 1, "end_tick": 2, "frames": 2}},
                        {"recording": str(t / "stand-ins"), "map_data_tool": __file__, "sourcemvm": str(t)}, None, {"texture_size": 1024},
                        lambda root: contextlib.nullcontext())
    except Stop as e:
        assert "follow shot" in str(e) and "objects" not in str(e) and e.details == "Found in: objects (1)", (e, e.details)
    else:
        raise AssertionError("made a scene with a name in it")
print("names: all passed")
