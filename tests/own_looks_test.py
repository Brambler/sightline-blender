"""Plain Python: python own_looks_test.py. The user's own looks: damaged ones, copies in a render's tools, and their skies."""
import json
import sys
import tempfile
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1] / "addon"
sys.path.insert(0, str(ADDON / "worker"))
from sightline_blender.settings import BadSetting, Schema, load_presets

schema = Schema(ADDON / "settings.json")
ships = load_presets(schema, ADDON / "presets")


def put(folder, kind, ident, doc, encoding="utf-8"):
    f = folder / kind / f"{ident}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(doc if isinstance(doc, str) else json.dumps({"settings": {}, **doc}), encoding=encoding)
    return f


def refused(what, call):
    try:
        call()
    except BadSetting as e:
        return str(e)
    raise SystemExit(f"{what} was taken")


with tempfile.TemporaryDirectory() as t:
    own, tools = Path(t) / "own", Path(t) / "tools"

    # Damaged ones are left out and named; the rest, and what ships, still load.
    put(own, "mood", "my-good", {"label": "Good"}, "utf-8-sig")
    bad = {"my-cut": '{"label": "Cut', "my-list": "[]", "my-nameless": {}, "my-blank": {"label": " "}, "my-text": "",
           "my-order": {"label": "A", "order": "x"}, "my-gone": {"label": "A", "settings": {"light": {"no_such": 1}}},
           "my-much": {"label": "A", "settings": {"light": {"height": 9999}}}, "my-flat": {"label": "A", "settings": {"light": 3}},
           "my-kind": {"label": "A", "settings": {"finish": {"contrast": 1.1}}}, "my-with": {"label": "A", "with": 3}, "my-half": {"label": "A", "order": 200.5}, "my-about": {"label": "A", "about": None},
           "my-huge": '{"label": "A", "settings": {}, "order": 1' + "0" * 400 + "}", "my-vast": '{"label": "A", "settings": {"light": {"height": 1' + "0" * 400 + "}}}",
           "my-odd": '{"label": "A", "settings": {"\\ud800": {}}}', "my-text2": '{"label": "A \\ud800", "settings": {}}', "my-deep": "[" * 100000, "my-wore": {"label": "A", "with": {"camera": []}}, "night": {"label": "A"}}
    for ident, doc in bad.items():
        put(own, "mood", ident, doc)
    put(own, "mood", "my-latin", "x").write_bytes(b'{"label": "\xe9"}')
    put(own, "camera", "my-good", {"label": "Same file name, another kind"})
    out = {}
    got = load_presets(schema, ADDON / "presets", own, out)
    assert set(got) == {*ships, "my-good"} and set(out) == {*bad, "my-latin", "my-good"}, (set(got) ^ set(ships), out)
    assert got["night"]["label"] == ships["night"]["label"] and list(ships) == [i for i in got if i != "my-good"]

    # A render's tools hold copies of them. The user's own win, and a damaged copy stops nothing.
    put(tools, "mood", "plain", {"label": "Plain"})
    put(tools, "mood", "my-good", {"label": "Older"})
    put(tools, "mood", "my-torn", "{")
    assert load_presets(schema, tools)["my-good"]["label"] == "Older"
    assert load_presets(schema, tools, own)["my-good"]["label"] == "Good"
    put(tools, "mood", "broken", "{")
    assert "mood/broken.json" in refused("a damaged preset of the add-on", lambda: load_presets(schema, tools, own))

with tempfile.TemporaryDirectory() as t:
    own = Path(t)
    # A look's sky is named in it. One that isn't there, or isn't its own, makes it damaged; others say nothing of it.
    put(own, "mood", "my-sky", {"label": "Sky", "file": "my-sky.blend"})
    put(own, "mood", "my-sky.blend", "x").rename(own / "mood" / "my-sky.blend")
    put(own, "mood", "my-lost", {"label": "Lost", "file": "my-lost.blend"})
    put(own, "mood", "my-thief", {"label": "Thief", "file": "my-sky.blend"})
    put(own, "mood", "my-out", {"label": "Out", "file": "../mood/my-sky.blend"})
    put(own, "mood", "my-list", {"label": "List", "file": ["my-sky.blend"]})
    # A field of ours that Sightline doesn't check counts as not there when it isn't what it should be.
    put(own, "mood", "my-sun", {"label": "Sun", "sun_from_camera": "left"})
    put(own, "mood", "my-sun2", {"label": "Sun", "sun_from_camera": -12.5})
    out = {}
    got = load_presets(schema, None, own, out)
    assert set(got) == {"my-sky", "my-sun", "my-sun2"} and set(out) == {"my-lost", "my-thief", "my-out", "my-list"}, (set(got), out)
    assert got["my-sky"]["sky"] == own / "mood" / "my-sky.blend" and got["my-sun"]["sky"] is None
    assert "sun_from_camera" not in got["my-sun"] and got["my-sun2"]["sun_from_camera"] == -12.5
print("own looks: ok")
