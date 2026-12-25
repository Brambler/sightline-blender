"""The settings list (settings.json), presets, and one version's values. No Blender here."""

import copy
import json
import math
import re


class BadSetting(ValueError):
    """A value the list doesn't allow. The message says what is allowed."""


class Schema:
    def __init__(self, path):
        self.doc = json.loads(path.read_text(encoding="utf-8"))
        self.groups = {g["id"]: {s["id"]: s for s in g["settings"]} for g in self.doc["groups"]}
        self.kinds = {k["id"]: k["label"] for k in self.doc["kinds"]}
        self.owner = {(g["id"], s["id"]): s.get("kind", g.get("kind")) for g in self.doc["groups"] for s in g["settings"]}

    def defaults(self):
        return {g: {k: copy.deepcopy(s["default"]) for k, s in items.items()} for g, items in self.groups.items()}

    def check(self, group, key, value):
        """The value as it will be used, or BadSetting."""
        spec = self.groups.get(group, {}).get(key)
        if spec is None:
            known = ", ".join(self.groups.get(group, self.groups))
            raise BadSetting(f"There is no setting {group}.{key}. There are: {known}.")
        kind, name = spec["type"], f"{group}.{key}"
        if kind == "bool":
            if not isinstance(value, bool):
                raise BadSetting(f"{name} is true or false, not {value!r}.")
            return value
        if kind == "choice":
            options = [o[0] for o in spec["options"]]
            if value not in options:
                raise BadSetting(f"{name} is one of {', '.join(options)}, not {value!r}.")
            return value
        if kind == "colour":
            if not (isinstance(value, list) and len(value) == 3 and all(number(v) and 0 <= v <= 1 for v in value)):
                raise BadSetting(f"{name} is three numbers from 0 to 1: red, green, blue. Not {value!r}.")
            return [float(v) for v in value]
        if not number(value) or not spec["min"] <= value <= spec["max"]:
            raise BadSetting(f"{name} is a number from {spec['min']} to {spec['max']}, not {value!r}.")
        if kind == "int":
            if value != int(value):
                raise BadSetting(f"{name} is a whole number, not {value!r}.")
            return int(value)
        return float(value)

    def merge(self, base, changes):
        """`base` with `changes` ({group: {key: value}}) on top, every value checked."""
        out = copy.deepcopy(base)
        if not isinstance(changes, dict):
            raise BadSetting("Settings are written as {group: {setting: value}}.")
        for group, items in changes.items():
            if group not in self.groups:
                raise BadSetting(f"There is no group {group}. There are: {', '.join(self.groups)}.")
            if not isinstance(items, dict):
                raise BadSetting(f"{group} holds settings: {{setting: value}}.")
            for key, value in items.items():
                out[group][key] = self.check(group, key, value)
        return out

    def with_preset(self, base, preset):
        """`base` with everything of the preset's kind replaced by it, and the rest left alone."""
        out, plain = copy.deepcopy(base), self.defaults()
        for (group, key), kind in self.owner.items():
            if kind == preset["kind"]:
                out[group][key] = plain[group][key]
        for group, items in preset["settings"].items():
            for key in items:
                if self.owner.get((group, key)) != preset["kind"]:
                    raise BadSetting(f"The preset {preset['id']} can't set {group}.{key}: it isn't part of "
                                     f"{self.kinds[preset['kind']]}.")
        return self.merge(out, preset["settings"])

    def quality(self, name):
        found = next((q for q in self.doc["qualities"] if q["id"] == name), None)
        if found is None:
            raise BadSetting(f"There is no quality {name}. There are: {', '.join(q['id'] for q in self.doc['qualities'])}.")
        return found["settings"]

    def listing(self):
        """Every setting on a line, for START_HERE.md."""
        lines = []
        for g in self.doc["groups"]:
            lines += [f"**{g['label']}**", ""]
            for s in g["settings"]:
                takes = {"bool": "true or false", "colour": "[red, green, blue], 0 to 1"}.get(s["type"])
                if s["type"] == "choice":
                    takes = ", ".join(f"`{value}` ({label})" for value, label in s["options"])
                elif not takes:
                    takes = f"{s['min']} to {s['max']}{s.get('unit', '')}"
                default = json.dumps(s["default"]).strip('"')
                lines.append(f"- `{g['id']}.{s['id']}`: {s['help']} {takes}. Default {default}.")
            lines.append("")
        return "\n".join(lines).rstrip()


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


MINE = "my-"      # how the name of every look saved by the user begins, so it never meets one that comes with the add-on


def read_preset(schema, file):
    """A preset's file, checked. Raises BadSetting saying what is wrong with it."""
    try:
        p = json.loads(file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError) as e:
        raise BadSetting(f"it can't be read ({e})") from None
    if not isinstance(p, dict) or not isinstance(p.get("label"), str) or not p["label"].strip():
        raise BadSetting("it has no label")
    if not isinstance(p.get("settings"), dict) or not isinstance(p.get("with", {}), dict) or not all(
            isinstance(i, str) for i in p.get("with", {}).values()):
        raise BadSetting("its settings aren't written as {group: {setting: value}}")
    if type(p.get("order", 100)) is not int or abs(p.get("order", 100)) >= 2 ** 63 or not number(p.get("sun_from_camera", 0)):
        raise BadSetting("its order isn't a whole number, or its sun_from_camera isn't a number")
    if not isinstance(p.get("about", ""), str):
        raise BadSetting("its about isn't text")
    try:
        (json.dumps(p, ensure_ascii=False) + file.name).encode("utf-8")
    except UnicodeEncodeError:
        raise BadSetting("it holds text that can't be written") from None
    p.update(id=file.stem, kind=file.parent.name, file=file)
    schema.merge(schema.defaults(), p["settings"])
    schema.with_preset(schema.defaults(), p)
    return p


def load_presets(schema, built_in, own=None, left_out=None):
    """{id: preset} from <folder>/<kind>/<id>.json, in the order they are shown. Every id is used once.

    `own` holds the user's own looks. One of those that is damaged, or has a name that is in use, is left out and goes
    into `left_out` as {id: why}; it never stops the others. A render's tools hold copies of them: the user's own win.
    """
    found, left_out = {}, {} if left_out is None else left_out
    for folder in filter(None, (built_in, own)):
        for file in (f for kind in schema.kinds for f in sorted((folder / kind).glob("*.json"))):
            mine = folder is own or file.stem.startswith(MINE)
            try:
                p, other = read_preset(schema, file), found.get(file.stem)
                if other and not (folder is own and other["id"].startswith(MINE) and own not in other["file"].parents):
                    raise BadSetting(f"another one is called {file.stem} too")
            except Exception as e:      # whatever is wrong with it, it is one file of the user's
                if not mine:
                    raise BadSetting(f"The preset {file.parent.name}/{file.name} can't be used: {e}") from None
                left_out[file.stem] = str(e).encode("ascii", "backslashreplace").decode()
                print(f"Left out the saved look {file.parent.name}/{ascii(file.name)}: {left_out[file.stem]}")
                continue
            found[file.stem] = p
    kinds = list(schema.kinds)
    return {p["id"]: p for p in sorted(found.values(), key=lambda p: (kinds.index(p["kind"]), p.get("order", 100), p["id"]))}


def own_id(schema, folder, mine, wanted):
    """A name for a new look's file in `folder` that nothing there has, or is still asked for by."""
    asked = {i for p in mine.values() for i in p.get("with", {}).values()}
    n, ident = 1, wanted
    while ident in asked or any((folder / kind / f"{ident}{end}").exists() for kind in schema.kinds for end in (".json", ".blend")):
        n, ident = n + 1, f"{wanted}-{n + 1}"
    return ident


def look_to_save(schema, folder, mine, others, label):
    """Where a look called `label` goes: (its id, the user's own look it replaces or None).

    It replaces one only when that is what the user sees by this name now. The name of its file says nothing: a renamed
    look keeps its file, and "Red dawn!" is another look than "Red dawn". `others` are all the presets there are.
    """
    def named(p):
        return p["kind"] == "mood" and p["label"].strip().lower() == label.lower()

    old = next((p for p in mine.values() if named(p) and p["id"].startswith(MINE)), None)
    if old:
        return old["id"], old
    if any(named(p) and not p["id"].startswith(MINE) for p in (*others.values(), *mine.values())):
        raise BadSetting(f"There already is a look called {label}. Choose another name.")
    slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:40].strip("-")
    if not slug:
        raise BadSetting("Give the look a name with letters or numbers in it.")
    return own_id(schema, folder, mine, MINE + slug), None


def style_label(presets, label, was):
    """What the camera style made for a look is called: like the look, unless another style has that name."""
    taken = any(p["kind"] == "camera" and p["id"] != (was or {}).get("id") and p["label"].strip().lower() == label.lower()
                for p in presets)
    return f"{label} (look)" if taken else label


def made_style(mine, old):
    """The camera style that was made for the look `old`, unless another look wears it too."""
    style = mine.get((old or {}).get("with", {}).get("camera"))
    if style and style.get("made_for") == old["id"] and not any(
            style["id"] in p.get("with", {}).values() for p in mine.values() if p["id"] != old["id"]):
        return style
    return None


def parse_set(schema, text):
    """`group.setting=value` from the command line to {group: {setting: value}}."""
    name, eq, raw = text.partition("=")
    group, dot, key = name.strip().partition(".")
    if not eq or not dot:
        raise BadSetting(f"Write a setting as group.setting=value, not {text!r}.")
    try:
        value = json.loads(raw)
    except ValueError:
        value = raw.strip()
    return {group: {key: schema.check(group, key, value)}}


def differences(schema, before, after):
    """Plain lines saying what changed, for a version's notes."""
    lines = []
    for g in schema.doc["groups"]:
        for s in g["settings"]:
            a, b = before[g["id"]][s["id"]], after[g["id"]][s["id"]]
            if a != b:
                lines.append(f"{g['label']}, {s['label']}: {a} to {b}")
    return lines
