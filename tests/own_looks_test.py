"""Plain Python: python own_looks_test.py. The user's own looks: damaged ones, copies in a render's tools, and names."""
import json
import sys
import tempfile
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1] / "addon"
sys.path.insert(0, str(ADDON / "worker"))
from sightline_blender.settings import BadSetting, Schema, load_presets, look_to_save, made_style, own_id, style_label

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
    put(own, "mood", "my-red-dawn", {"label": "Red sky", "with": {"camera": "my-red-dawn-camera"}})      # renamed since
    put(own, "camera", "my-red-dawn-camera", {"label": "Red sky", "made_for": "my-red-dawn"})
    put(own, "camera", "my-film", {"label": "Film of mine"})
    put(own, "mood", "my-torn", "{")
    put(own, "mood", "my-sky", "{").rename(own / "mood" / "my-sky.blend")

    def where(label):
        mine = load_presets(schema, None, own)
        ident, old = look_to_save(schema, own, mine, ships, label)
        return ident, old and old["id"]

    assert where("red SKY") == ("my-red-dawn", "my-red-dawn"), "the one the user sees by this name"
    assert where("Red dawn") == where("Red dawn!") == ("my-red-dawn-2", None), "never the renamed one"
    assert where("Film") == ("my-film-2", None), "the name of a camera style's file"
    assert where("Torn") == ("my-torn-2", None) and where("Sky") == ("my-sky-2", None), "a damaged file, or a sky, is kept"
    assert where("Red dawn camera") == ("my-red-dawn-camera-2", None)
    assert "already" in refused("a shipped mood's name", lambda: where("night"))
    refused("a name without letters", lambda: where("??"))

    # Only the style that was made for a look, and that no other look wears, goes with it.
    def style():
        mine = load_presets(schema, None, own)
        found = made_style(mine, mine["my-red-dawn"])
        return found and found["id"]

    assert style() == "my-red-dawn-camera" and made_style({}, None) is None
    put(own, "mood", "my-late", {"label": "Late", "with": {"camera": "my-red-dawn-camera"}})
    assert style() is None, "worn by another look"
    (own / "mood" / "my-late.json").unlink()
    put(own, "camera", "my-red-dawn-camera", {"label": "Saved by hand"})
    assert style() is None, "saved by the user"
    (own / "camera" / "my-red-dawn-camera.json").unlink()
    assert own_id(schema, own, load_presets(schema, None, own), "my-red-dawn-camera") == "my-red-dawn-camera-2", "still asked for"
    # Two styles of one name couldn't be told apart.
    styles = [{"kind": "camera", "id": "my-a", "label": "Red sky"}, {"kind": "mood", "id": "my-b", "label": "Dusk"}]
    assert style_label(styles, "red sky", None) == "red sky (look)"
    assert style_label(styles, "Red sky", styles[0]) == "Red sky" and style_label(styles, "Dusk", None) == "Dusk"
print("own looks: ok")
