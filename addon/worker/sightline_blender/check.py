"""Compares a render's files with their records."""

from .files import Stop, if_whole, inside, sha256
from .render import is_done
from .world import info_of


def check(folder):
    problems, files, older = [], 0, 0
    info = folder.root / "base" / "info.json"
    if base := info_of(info.parent):
        for name, want in [("scene.blend", base["scene"]), *base["textures"].items()]:
            path = inside(info.parent, name)
            files += 1
            if not path.is_file():
                problems.append(f"base/{name} is missing")
            elif path.stat().st_size != want["size"] or sha256(path) != want["sha256"]:
                problems.append(f"base/{name} was changed")
        for name, want in base.get("shot", {}).items():
            path = inside(folder.root / "shot", name)
            files += 1
            if not path.is_file() or sha256(path) != want:
                problems.append(f"shot/{name} was changed or is missing")
    else:
        problems.append("base/info.json can't be used" if info.is_file() else "there is no base scene yet")
    for v in folder.versions():
        state, receipt = v / "scene.json", v / "receipt.json"
        if not state.is_file():
            continue
        state = if_whole(state)
        files += 1
        if not {"sha256", "frames_id"} <= state.keys():
            problems.append(f"{v.name}/scene.json is damaged")
            continue
        if not (v / "scene.blend").is_file() or sha256(v / "scene.blend") != state["sha256"]:
            problems.append(f"{v.name}/scene.blend was changed or is missing")
        for picture in sorted((v / "frames").glob("[0-9]*.png")):
            if not picture.stem.isdigit():       # kept because it was changed by hand
                continue
            files += 1
            if is_done(v, int(picture.stem), state["frames_id"]):
                continue
            # From before the add-on was updated, in a clip that isn't finished (folder.go_on): it is drawn again.
            old = v / "records" / f"{picture.stem}.json"
            of = if_whole(old).get("recipe")
            finished = if_whole(receipt).get("status") == "done"
            if of and not finished and is_done(v, int(picture.stem), of):
                older += 1
            else:
                problems.append(f"{v.name}/frames/{picture.name} doesn't match its record")
        if (video := (made := if_whole(receipt)).get("video") or made.get("details", {}).get("video")):
            files += 1
            try:
                path = inside(v, video["file"])
            except Stop as error:
                problems.append(f"{v.name}/receipt.json: {error}")
                continue
            if not path.is_file() or sha256(path) != video["sha256"]:
                problems.append(f"{v.name}/{video['file']} was changed or is missing")
    return {"files": files, "problems": problems, "older_pictures": older}
