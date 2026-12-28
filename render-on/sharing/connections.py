"""The computers this add-on is connected to, and nothing about anybody else's: one file for each in `connections/helpers`, in the
add-on's own data folder. The keys of the program that threads start by hand lie elsewhere and are never looked for here.

    connections/sightline-render-on.json     says that the folder is this add-on's; without it nothing here is touched
    connections/helpers/<id>.json            one connection: its key, its address, the name SSH knows it by, and how far it is
    connections/pending.json                 the SSH name that was typed, until its code is

A file that is there and can't be read is never taken for one that isn't.
"""
import contextlib
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path

import drawer
import sender
import wire
from shared import sure
from wire import Refused

MARK, ONE, PENDING = "sightline-render-on connections 1", "sightline-render-on connection 1", "sightline-render-on pending 1"
MARK_FILE = "sightline-render-on.json"
MOST = 5            # computers. One that is leaving needs two of the twelve rows Sightline shows
FORGET = "Forget it on this PC"
PATIENCE = 0.5      # seconds a file may be held open by somebody else
ID, KEY = re.compile(r"[0-9a-f]{16}"), re.compile(r"[0-9a-f]{64}")


class CantRead(Refused):
    def __init__(self, what):
        super().__init__("unreadable", f"{what} can't be read just now. Nothing was changed. Try again in a moment.")


def shown(path):
    """For words that can end up in a render folder: Explorer opens it as it is, and the Windows user name isn't in it."""
    try:
        return "%LOCALAPPDATA%\\" + str(Path(path).relative_to(Path(os.environ["LOCALAPPDATA"]).resolve()))
    except (KeyError, ValueError, OSError):
        return f"The folder {Path(path).name}"


def read(path, form, what="A connection"):
    """The file's fields; None only if it isn't there."""
    end = time.monotonic() + PATIENCE
    while True:
        try:
            data = Path(path).read_bytes()
            break
        except FileNotFoundError:
            return None
        except OSError:
            if time.monotonic() > end:
                raise CantRead(what) from None
            time.sleep(0.02)
    try:
        v = json.loads(data)
    except (ValueError, RecursionError):
        raise CantRead(what) from None
    if not isinstance(v, dict) or v.get("format") != form:      # a newer version's, perhaps
        raise CantRead(what)
    return v


def for_us_alone(folder):
    """Nobody else on this PC may look into it."""
    if os.name == "nt" and subprocess.run([sender.ICACLS, str(folder), "/inheritance:r", "/grant:r", f"{os.environ['USERNAME']}:(OI)(CI)F"], capture_output=True,
                                          stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW).returncode:
        raise Refused("keys", "This PC couldn't keep the folder for its keys to you alone, so nothing was connected.")


def called(data):
    """What this PC is called on the other computer. The ending tells it apart from the program threads start by hand, and a copy that is
    only being tried from an installed one. It has to survive there, where a name is cut at 40 characters."""
    ending = " (add-on, trial)" if Path(data).name.startswith("local-") else " (add-on)"
    return (wire.plain(socket.gethostname(), 40 - len(ending)) or "PC") + ending


class Connections(sender.Known):
    def __init__(self, data):
        self.data = Path(data).resolve()
        self.home = self.data / "connections"
        self.born, self.port = {}, wire.PORT
        if not os.path.lexists(self.home):
            self.make()
        self.check_mark()

    @classmethod
    def there(cls, data):
        """Only if there is something to read: asking how things stand changes nothing."""
        return cls(data) if os.path.lexists(Path(data).resolve() / "connections") else None

    # ---- the folder

    @contextlib.contextmanager
    def making(self):
        """One program at a time makes the folder or takes it away."""
        with self.holding(self.data / "connections.lock", 10):
            yield

    @contextlib.contextmanager
    def holding(self, file, seconds):
        end = time.monotonic() + seconds
        while True:
            try:
                mine = wire.own(file)
                break
            except Refused:
                if time.monotonic() > end:
                    raise
                time.sleep(0.05)
        try:
            yield
        finally:
            mine.close()

    def make(self):
        """Under another name first, so that a crash leaves no folder that would be refused later."""
        with self.making():
            for old in self.data.glob(".connections-*"):        # nobody else is at it now, so that's what a crash left
                drawer.drop(old, self.data)
            if os.path.lexists(self.home):
                return
            part = self.data / f".connections-{secrets.token_hex(4)}"
            part.mkdir(mode=0o700)
            for_us_alone(part)
            for d in ("helpers", "in-use"):
                (part / d).mkdir(mode=0o700)
            # Flushed: after a power cut a damaged one would make the whole folder unusable.
            sure(part / MARK_FILE, json.dumps({"format": MARK, "id": secrets.token_hex(16)}).encode())
            part.rename(self.home)

    def check_mark(self):
        if not drawer.true_folder(self.home) or not drawer.true_folder(self.home / "helpers"):
            raise Refused("link", f"{shown(self.home)} is a link to another folder, so it was left alone.")
        if not read(self.home / MARK_FILE, MARK, "The folder with the connections"):
            raise Refused("not-ours", f"{shown(self.home)} wasn't made by this add-on, so it was left alone. Move it away first.")

    def take_away(self):
        """Once no connection is left."""
        with self.making(), self.alone():
            if any((self.home / "helpers").iterdir()):
                return
            (self.home / "pending.json").unlink(missing_ok=True)
            (self.home / "speeds.json").unlink(missing_ok=True)
        with self.making(), contextlib.suppress(OSError):       # held open just now: a folder of ours without any key stays
            gone = self.data / f".connections-{secrets.token_hex(4)}"
            self.home.rename(gone)
            if any((gone / "helpers").iterdir()):       # another program connected one in this very moment
                gone.rename(self.home)
            else:
                drawer.drop(gone, self.data)

    # ---- the files in it

    def ids(self):
        """Of all that are there, also those that can't be read. A file with another name isn't one of ours."""
        return [i for i in super().ids() if ID.fullmatch(i)]

    def read(self, i):
        """None only if it isn't there."""
        k = read(self.place(i), ONE)
        if k and not (k.get("id") == i and ID.fullmatch(i) and KEY.fullmatch(str(k.get("key"))) and isinstance(k.get("name"), str)
                      and isinstance(k.get("confirmed"), bool) and isinstance(k.get("address"), str) and wire.whole(k.get("port"), 1, 65535)):
            raise CantRead("A connection")
        return k

    def entries(self):
        """Every connection, also those that are leaving. One that can't be read has no name."""
        found = []
        for i in self.ids():
            try:
                k = self.read(i)
            except CantRead:
                k = {"id": i, "name": None}
            if k:       # else it went just now
                found.append(k)
        return found

    def by_id(self, i):
        if not ID.fullmatch(i) or not (k := self.read(i)):
            raise Refused("no-such", "That computer isn't connected any more.")
        return k

    def add(self, k):
        with self.alone():
            self.room()
            k.update(self.born, format=ONE, leaving=False, checked=False)
            self.write(k)

    def room(self):
        if len(self.ids()) >= MOST:
            raise Refused("full", f"{MOST} computers are connected, and more aren't possible. Disconnect one first.")

    # ---- connecting

    def pending(self):
        p = read(self.home / "pending.json", PENDING, "The name you typed")
        return p["ssh"] if p and isinstance(p.get("ssh"), str) and sender.SSH_NAME.fullmatch(p["ssh"]) else None

    def expect_code(self, host):
        """The first half: the name SSH knows it by. It is asked there and then, so that a slip shows before a code is used up."""
        self.room()
        if not sender.SSH_NAME.fullmatch(host):
            raise Refused("ssh", "That isn't a name SSH could use.")
        if any(str(k.get("ssh")).lower() == host.lower() for k in self.entries()):
            raise Refused("twice", "That computer is connected already.")
        try:
            sender.over_ssh(host, "look", sender.LOOK)
        except sender.NET:
            raise Refused("ssh", f"SSH doesn't find Sightline Render on {host}. Is it switched on and awake, and does ssh {host} work in a terminal here without a question?") from None
        wire.write_json(self.home / "pending.json", {"format": PENDING, "ssh": host})

    def start_again(self):
        (self.home / "pending.json").unlink(missing_ok=True)

    def connect_with(self, code):
        """The second half. The code goes nowhere but into the connection it opens."""
        host = self.pending()
        if not host:
            raise Refused("no-name", "Type the computer's SSH name first.")
        self.room()
        _, address = wire.read_code(code)
        # It listens only to itself, so the way there goes through SSH.
        through = host if ipaddress.ip_address(address).is_loopback else None
        name = called(self.data)
        self.born = {"ssh": host, "called": name}
        try:
            k = super().connect(code, through, self.port, name)
        finally:
            self.born = {}
            # It is used up, or it was wrong. After a wrong one the name stays.
            if any(e.get("ssh") == host for e in self.entries()):
                self.start_again()
        return k

    def check(self, k):
        """Whether it opens, knows the new key and closes, the way a clip will use it."""
        name = k["name"]
        try:
            said = self.look(k)     # which also tells in which folder there the key lies: proof, later, that it is gone
        except sender.NET:
            raise Refused("away", f"{name} doesn't answer. Is it switched on and awake? If it is, try ssh {k['ssh']} in a terminal. Then press Check again.") from None
        try:
            head = self.try_out(k, said)
        except ssl.SSLError:
            raise Refused("unproven", f"{name} didn't prove that it's the computer you connected. Press Check again. If it stays like this, disconnect it here and connect it again.") from None
        except sender.NET:
            raise Refused("line", f"SSH gets to {name}, but Sightline Render there doesn't answer. Press Check again.") from None
        if head.get("closing") is not True:
            raise Refused("by-hand", f"{k['name']} answers, but Sightline Render is still open there from before. Type stop there, then press Check again.")
        if not self.change(k["id"], checked=True):
            raise Refused("removed", f"{k['name']} was disconnected.")

    def try_out(self, k, said):
        if k["id"] not in (said["ids"] or []) and (said["ids"] is not None or said["folder"]):
            raise Refused("other", f"The computer SSH finds as {k['ssh']} has no key from this PC. Is that the name of another one? Then disconnect it here and connect again.")
        self.open(k)
        if not k["confirmed"]:
            self.confirm(k)
        line = self.dial(k, sender.GOODBYE)
        try:
            line.ask("hello")
            return line.ask("bye")[0]
        finally:
            line.close()

    # ---- disconnecting

    def mark_leaving(self, k):
        """From here on no clip uses it, and a crash changes nothing about that."""
        with self.alone():
            now = self.read(k["id"])
            if not now:
                raise Refused("no-such", "That computer isn't connected any more.")
            if not now.get("leaving"):
                self.write({**now, "leaving": True})
        return {**now, "leaving": True}

    def disconnect(self, k, seconds=80):
        """The key here goes only after the other computer has said that its half is gone."""
        unmarked = None
        try:
            k = self.mark_leaving(k)
        except Refused as no:
            if no.code != "not-saved":
                raise
            unmarked = no       # a full disk, perhaps. The other computer can still be asked, and deleting works then too
        try:
            with self.holding(self.home / "in-use" / f"{k['id']}.lock", seconds):       # a clip that uses it ends there first
                said = self.ask_to_leave(k)
                if said == "gone":
                    try:
                        return super().forget(k)
                    except Refused as no:
                        no.there = True
                        raise
        except Refused as no:
            if getattr(no, "there", False):
                raise Refused("not-saved", f"{k['name']} has deleted its key. This PC couldn't delete its own half just now: press Try again or {FORGET} in a moment.") from None
            if no.code != "in-use":
                raise
            raise Refused("in-use", f"A clip still uses {k['name']}. Press Try again in a moment.") from None
        if unmarked:
            raise Refused("not-saved", f"This PC couldn't save that {k['name']} is to go. Is its disk full? {k['name']} still has a key for this PC.")
        if said == "not-gone":
            raise Refused("not-gone", f"{k['name']} couldn't delete everything yet. Press Try again in a moment.")
        raise Refused("away", f"{k['name']} didn't answer, so it may still have a key for this PC.")

    def forget(self, k):
        """The player's own decision, for one that never answers, or that can't be read here."""
        with contextlib.suppress(CantRead):
            now = self.read(k["id"])
            if now and not now.get("leaving"):
                raise Refused("not-leaving", "Press Disconnect first.")
        try:
            super().forget(k)
        except Refused:
            raise Refused("not-saved", "This PC couldn't delete the connection just now. Try again in a moment.") from None

    def remove(self, k):
        self.disconnect(k)
        return True

    def disconnect_all(self):
        """All are marked first, then all are asked at the same time. What is left is in the files."""
        known = [e for e in self.entries() if e["name"] is not None]
        for e in known:
            with contextlib.suppress(Refused):      # `disconnect` tries again, and asks all the same
                self.mark_leaving(e)

        def one(k):
            with contextlib.suppress(Exception):        # whatever happens with one, the others are asked
                self.disconnect(k)
        asked = [threading.Thread(target=one, args=(k,), daemon=True) for k in known]
        for t in asked:
            t.start()
        for t in asked:
            t.join()
