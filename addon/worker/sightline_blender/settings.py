"""The settings list (settings.json), presets, and one version's values. No Blender here."""

import copy
import json
import math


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


def load_presets(schema, *folders):
    """{id: preset} from presets/<kind>/<id>.json, in the order they are shown. Every id is used once."""
    found = []
    for folder in folders:
        for f in sorted(folder.glob("*/*.json")):
            if f.parent.name in schema.kinds:
                found.append({**json.loads(f.read_text(encoding="utf-8")), "id": f.stem, "kind": f.parent.name})
    kinds = list(schema.kinds)
    found.sort(key=lambda p: (kinds.index(p["kind"]), p.get("order", 100), p["id"]))
    out = {}
    for p in found:
        if p["id"] in out:
            raise BadSetting(f"Two presets are called {p['id']}.")
        out[p["id"]] = p
    return out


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
