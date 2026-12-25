"""What was made with the Blender add-on before it became a Sightline renderer add-on: the player's own looks, and past renders.

    python tools/bring_over.py --looks <old presets folder> --into <the add-on's own presets folder>
    python tools/bring_over.py --renders <the folder with the render folders>

It only copies and adds. A version's old receipt.json stays beside the new one as receipt-1.json. Running it again changes nothing.
Close Sightline first. Not part of the package: it is for the one PC that has such looks.
"""

import argparse
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "addon"
KINDS = ("mood", "camera", "material")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_new(path, doc):
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    part.rename(path)      # refuses to replace a file, on Windows


def looks(old, new):
    built_in = {k: {f.stem: read(f) for f in (HERE / "presets" / k).glob("*.json")} for k in KINDS}
    found = {k: {f.stem: f for f in sorted((old / k).glob("my-*.json"))} for k in KINDS}
    names = {}
    for kind in KINDS:
        for ident, f in found[kind].items():
            name = re.sub(r"^my-", "", ident)[:80]
            names[kind, ident] = f"my-{name}-{hashlib.sha256(f.read_bytes()).hexdigest()[:6]}"
            doc = read(f)
            for i, b in built_in[kind].items():
                if not doc.get("own_sky") and all(b.get(x) == doc.get(x) for x in ("settings", "sun_from_camera")):
                    names[kind, ident] = i
    for (kind, ident), fresh in names.items():
        f, target = found[kind][ident], new / kind / f"{fresh}.json"
        doc = read(f)
        sky = f.with_suffix(".blend") if doc.pop("own_sky", False) else None
        if target.exists():
            print(f"{doc['label']} ({kind}): already there")
            continue
        if fresh in built_in[kind]:
            print(f"{doc['label']} ({kind}): the same as one that comes with the add-on")
            continue
        if any(b["label"].casefold() == doc["label"].casefold() for b in built_in[kind].values()):
            doc["label"] = doc["label"][:33] + " (mine)"
        if "with" in doc:
            doc["with"] = {k: names.get((k, i), i) for k, i in doc["with"].items()}
        if "made_for" in doc:
            doc["made_for"] = names.get(("mood", doc["made_for"]), "")
        target.parent.mkdir(parents=True, exist_ok=True)
        if sky:
            doc["file"] = f"{fresh}.blend"
            shutil.copyfile(sky, target.with_suffix(".blend"))
        write_new(target, doc)
        print(f"{doc['label']} ({kind}): copied as {fresh}")


def renders(root):
    labels = {k: {f.stem: read(f)["label"] for f in (HERE / "presets" / k).glob("*.json")} for k in KINDS}
    ours = read(HERE / "addon.json")
    for about in sorted(root.glob("*/versions/*/version.json")):
        version, shot = about.parent, about.parents[2] / "shot" / "shot.json"
        receipt, old = version / "receipt.json", version / "receipt-1.json"
        try:
            had = read(receipt) if receipt.exists() else {}
            about, of = read(about), read(shot)["time"]["frames"]
        except (OSError, ValueError, KeyError) as e:
            print(f"{version}: left alone, {e}")
            continue
        if had.get("version") == 2:
            continue
        done = len(list((version / "frames").glob("[0-9]*.png")))
        few = not done and any((version / "preview").glob("frames/*.png"))
        have = {k: p for k, p in (("picture", "preview/sheet.png" if few else "sheet.png"), ("clip", "clip.mp4")) if (version / p).is_file()}
        doc = {"format": "sightline-render-receipt", "version": 2, "status": "done" if done >= of else "preview" if few else "partial",
               "producer": {"id": ours["id"], "version": ours["version"]}, "frames": {"done": min(done, of), "of": of}, **have,
               "name": about["name"][:60], "by": "" if about["by"] == "Sightline" else about["by"][:40], "note": about.get("note", "")[:300],
               "look": {k: {"id": i, "label": labels.get(k, {}).get(i, i)} for k, i in about["presets"].items()},
               "actions": ["edit", "save-look"] if (version / "scene.blend").is_file() else ["save-look"],
               "made": about.get("made") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "details": {}}
        if receipt.exists():
            receipt.rename(old)
        write_new(receipt, doc)
        print(f"{version.parents[1].name} / {version.name}: {doc['status']}, {doc['frames']['done']} of {of}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--looks", type=Path)
    p.add_argument("--into", type=Path)
    p.add_argument("--renders", type=Path)
    a = p.parse_args()
    if bool(a.looks) != bool(a.into) or not (a.looks or a.renders):
        p.error("--looks and --into go together; or --renders")
    if a.looks:
        looks(a.looks, a.into)
    if a.renders:
        renders(a.renders)
