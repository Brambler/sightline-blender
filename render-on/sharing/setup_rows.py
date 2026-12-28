"""`setup list`, `setup do <row>` and `setup undo` (docs/addons.md, "Setup"): the connected computers as rows in Settings > Add-ons.

`list` only reads files here and never asks a computer. The others end by themselves after 90 seconds with how things stand then:
Sightline waits 2 minutes, and after that it would only have its last list.
"""
import threading

from connections import FORGET, ID, MOST, Connections
from wire import Refused

LIMIT = 90
STAYS = "Its key stays there. To take it away: open Sightline Render there, type list, then remove with the number of this PC."
OWN = "Only for your own computers: a clip sends its scene there, with the map and textures from your CS2."


def row(i, label, state, detail, action=None, ask=None):
    r = {"id": i, "label": label[:40], "state": state, "detail": detail[:200], "blocks": False}
    return r | ({"action": action} if action else {}) | ({"ask": ask} if ask else {})


def rows(known):
    """(rows, registered) from the files alone."""
    out, registered, entries = [], [], known.entries() if known else []
    for k in entries:
        i, name = k["id"], k["name"]
        if name is None:
            out.append(row(f"unread-{i}", "A computer", "problem", "Its connection can't be read just now, or a newer version wrote it. It was left as it is."))
            out.append(row(f"forget-{i}", "That computer: forget it", "todo", STAYS, FORGET))
            registered.append({"app": "A computer", "what": "a key for this PC. Its connection here can't be read"})
            continue
        registered.append({"app": name, "what": f"a key for \"{k.get('called', 'this PC')}\". Open Sightline Render there, type list, then remove with its number"})
        if k.get("leaving"):
            out.append(row(f"again-{i}", name, "problem", f"{name} hasn't said yet that its key for this PC is gone.", "Try again"))
            out.append(row(f"forget-{i}", f"{name[:28]}: forget it", "todo", STAYS, FORGET))
        elif k.get("checked"):
            out.append(row(f"disconnect-{i}", name, "ok", "Opens for a clip and closes after it.", "Disconnect"))
        else:
            what = "Connected. Type stop there, then press Check." if k.get("confirmed") else "The line was cut before both were sure. Press Check within ten minutes."
            out.append(row(f"check-{i}", name, "todo", what, "Check"))
            out.append(row(f"disconnect-{i}", f"{name[:28]}: disconnect", "todo", "Takes this PC's key away there and here.", "Disconnect"))
    if len(entries) < MOST:
        if host := known.pending() if known else None:
            out.append(row("connect-code", f"Connect {host}", "todo", f"On {host}, open Sightline Render by hand and type code. {OWN}", "Connect", "Code from the other computer"))
            out.append(row("connect-other", "Another computer instead", "todo", "", "Start again"))
        else:
            out.append(row("connect-name", "Connect another computer", "todo", f"Its name for SSH. {OWN}", "Next", "SSH name of the other computer"))
    if len(entries) > 1:
        out.append(row("disconnect-all", "All computers", "ok", "", "Disconnect all"))
    return out, registered


def do(data, what, typed):
    """Presses one row's button. Returns what the player should read about it, by its row, or nothing."""
    known = Connections(data)
    text = (typed or "").strip()
    if what in ("connect-name", "connect-code"):
        if not text:
            raise Refused("empty", "This Sightline is too old to type something here. Update it first.")
        known.expect_code(text) if what == "connect-name" else known.connect_with(text)
    elif what == "connect-other":
        known.start_again()
    elif what == "disconnect-all":
        undo(data)
    else:
        word, _, i = what.partition("-")
        act = {"check": known.check, "disconnect": known.disconnect, "again": known.disconnect, "forget": known.forget}.get(word)
        if not act:
            raise Refused("unknown", "This add-on doesn't know that button.")
        act({"id": i} if word == "forget" and ID.fullmatch(i) else known.by_id(i))


def undo(data):
    known = Connections.there(data)
    if not known:
        return
    known.disconnect_all()
    left(known)
    known.take_away()


def left(known):
    names = [k["name"] or "a computer" for k in known.entries()]
    if names:
        many = len(names) > 1
        raise Refused("left", f"{', '.join(names)} couldn't be reached and still {'have' if many else 'has'} a key for this PC.")


def answer(args, data, typed=None, limit=LIMIT):
    """What goes to Sightline, whatever happens. Without `registered` it keeps the list it has: what can't be read isn't gone."""
    error = []

    def work():
        try:
            if args[:1] == ["do"] and len(args) == 2:
                do(data, args[1], typed)
            elif args == ["undo"]:
                undo(data)
            elif args != ["list"]:
                raise Refused("unknown", "This add-on doesn't know that command.")
        except Refused as no:
            error.append(str(no))
        except Exception as fault:          # its words could hold a path or what was typed
            error.append(f"Something went wrong ({type(fault).__name__}). Nothing else was changed.")
    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(limit)
    if t.is_alive():
        error.append("That took too long, so it was stopped. Try again.")
    out = {"format": "sightline-setup", "rows": []}
    try:
        out["rows"], out["registered"] = rows(Connections.there(data))
    except Refused as no:
        error.append(str(no))
    except OSError:
        error.append("The connections can't be read just now. Nothing was changed.")
    if t.is_alive() and args == ["undo"] and out.get("registered"):
        error[:] = [f"{', '.join(r['app'] for r in out['registered'])} didn't answer in time and may still have a key for this PC."]
    if error:
        out["error"] = error[0][:300]
    return out
