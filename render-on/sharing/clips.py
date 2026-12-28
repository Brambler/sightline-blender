"""`share look` and `share draw <request>` (docs/addons.md, "Sharing a render"): between Sightline and the program that hands a clip out.

Here a request is read as strictly as it is written: anything this add-on doesn't know, and nothing is drawn. What the job holds, and that it is the
one Sightline checked, is for `shared.draw`, before it connects to anybody.
"""
import json
import re
import time
from pathlib import Path

import sender
import wire
from connections import CantRead, Connections
from wire import Refused

ASKED = {"format", "request", "job", "job_sha256", "files", "drawing", "out", "frames", "on"}
FORMAT = "sightline-share-request"
LONGEST = 8 * 1024 * 1024
MOST_FILES, MOST_FRAMES, MOST_COMPUTERS = 20_000, 100_000, 8
SUM, ID = re.compile(r"[0-9a-f]{64}"), re.compile(r"[a-z0-9-]{1,40}")
STATES = {"ready": "ready", "busy": "busy", "update": "update", "not answering": "asleep"}
LOOK = 28               # seconds, of the 40 that Sightline waits; Blender's start takes some of the others
DONE, FAILED, UNKNOWN = 0, 1, 2


def line(text, longest):
    """One line, not longer than Sightline shows."""
    return " ".join(str(text).split())[:longest]


# ---- who is there

def look(data, gone=lambda: False):
    """The answer for Sightline, as bytes. Raises Refused if nobody can tell."""
    known = Connections.there(data)
    entries = known.entries() if known else []
    if entries and all(k["name"] is None for k in entries):
        raise CantRead("The list of your computers")
    found = []
    if known and known.all():
        end = time.monotonic() + LOOK
        found = sender.look(known, stopped=lambda: gone() or time.monotonic() > end, sums=True)
    computers = [{"id": c["id"], "name": line(c["name"], 40), "state": STATES[c["state"]], "text": line(c["text"], 200)} for c in found]
    return json.dumps({"format": "sightline-share-computers", "version": 1, "computers": computers}).encode()


# ---- a clip

def once(pairs):
    """A field that is there twice could mean one thing here and another elsewhere."""
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("a field is there twice")
    return d


def is_sum(v):
    return isinstance(v, str) and bool(SUM.fullmatch(v))


def folder(v):
    return isinstance(v, str) and Path(v).is_absolute()


def read_request(path):
    """The request, or None if anything in it isn't known here."""
    with open(path, "rb") as f:
        raw = f.read(LONGEST + 1)
    try:
        r = json.loads(raw, object_pairs_hook=once) if len(raw) <= LONGEST else None
    except (ValueError, RecursionError):
        return None
    return r if isinstance(r, dict) and fits(r) else None


def fits(r):
    if set(r) != ASKED or r["format"] != FORMAT or not wire.whole(r["request"], 1, 1):
        return False
    files, frames, on = r["files"], r["frames"], r["on"]
    if not (folder(r["job"]) and folder(r["out"]) and is_sum(r["job_sha256"]) and is_sum(r["drawing"])):
        return False
    if not (isinstance(files, list) and 1 <= len(files) <= MOST_FILES and all(
            isinstance(f, dict) and set(f) == {"path", "size", "sha256"} and wire.good_path(f["path"]) and wire.whole(f["size"], 0, 2 ** 53) and is_sum(f["sha256"])
            for f in files) and len({f["path"].lower() for f in files}) == len(files)):
        return False
    if not (isinstance(frames, list) and 1 <= len(frames) <= MOST_FRAMES and all(wire.whole(f, 1, 999_999) for f in frames) and len(set(frames)) == len(frames)):
        return False
    if not (isinstance(on, dict) and set(on) == {"this_pc", "computers"} and isinstance(on["this_pc"], bool) and isinstance(on["computers"], list)):
        return False
    ids = on["computers"]
    return (len(ids) <= MOST_COMPUTERS and all(isinstance(i, str) and ID.fullmatch(i) and i != sender.PC_ID for i in ids)
            and len(set(ids)) == len(ids) and bool(ids or on["this_pc"]))


def failed(request, run, text):
    """The last word when the program itself gave none."""
    wanted = len(request["frames"])
    sender.for_panel(Path(request["out"]) / "status.json", {
        "format": "sightline-share-status", "version": 1, "run": run, "at": round(time.time(), 1), "state": "failed", "text": line(text, 300),
        "done": 0, "of": wanted, "left": None, "finish_here": False, "computers": []}, 5)


def draw(path, data, run, gone=lambda: False):
    """Returns (exit code, words for standard error). `gone` says that nobody waits for it any more."""
    try:
        request = read_request(path)
    except OSError:
        return FAILED, "The request can't be read."
    if request is None:
        return UNKNOWN, "This add-on doesn't know that request. Update it, or Sightline."
    try:
        import shared
        end = shared.draw(Connections(data), request, run, stopped=gone)
    except Refused as no:
        failed(request, run, no)
        return FAILED, ""
    except Exception as fault:      # its words could hold a path
        failed(request, run, f"Something went wrong ({type(fault).__name__}). The pictures that came are kept.")
        return FAILED, ""
    return (DONE if end in ("done", "cancelled") else FAILED), ""
