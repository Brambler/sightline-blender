"""Compares a render's files with their records."""

from .files import read_json, sha256
from .render import is_done


def check(folder):
    problems, files = [], 0
    info = folder.root / "base" / "info.json"
    if info.is_file():
        base = read_json(info)
        for name, want in [("scene.blend", base["scene"]), *base["textures"].items()]:
            path = info.parent / name
            files += 1
            if not path.is_file():
                problems.append(f"base/{name} is missing")
            elif path.stat().st_size != want["size"] or sha256(path) != want["sha256"]:
                problems.append(f"base/{name} was changed")
        for name, want in base.get("shot", {}).items():
            path = folder.root / "shot" / name
            files += 1
            if not path.is_file() or sha256(path) != want:
                problems.append(f"shot/{name} was changed or is missing")
    else:
        problems.append("there is no base scene yet")
    for v in folder.versions():
        state, receipt = v / "scene.json", v / "receipt.json"
        if not state.is_file():
            continue
        state = read_json(state)
        files += 1
        if not (v / "scene.blend").is_file() or sha256(v / "scene.blend") != state["sha256"]:
            problems.append(f"{v.name}/scene.blend was changed or is missing")
        for picture in sorted((v / "frames").glob("[0-9]*.png")):
            files += 1
            if not is_done(v, int(picture.stem), state["frames_id"]):
                problems.append(f"{v.name}/frames/{picture.name} doesn't match its record")
        if receipt.is_file() and (video := (made := read_json(receipt)).get("video") or made.get("details", {}).get("video")):
            files += 1
            path = v / video["file"]
            if not path.is_file() or sha256(path) != video["sha256"]:
                problems.append(f"{v.name}/{video['file']} was changed or is missing")
    return {"files": files, "problems": problems}
