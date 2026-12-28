"""Connecting, checking and disconnecting, with made-up keys and helpers of this test's own on 127.0.0.1. No SSH, no Blender, no other
computer, and never the folder with real connections.

    set RENDER_HELPER=<the folder with sender.py and door.py>
    python test_connections.py            needs Python 3.13 or newer, for its shared-key TLS
"""
import contextlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), os.environ.get("RENDER_HELPER", str(HERE.parent.parent))]
sys.dont_write_bytecode = True
import connections  # noqa: E402
import door  # noqa: E402
import drawer  # noqa: E402
import opener  # noqa: E402
import sender  # noqa: E402
import setup_rows  # noqa: E402
import wire  # noqa: E402

door.UNCONFIRMED = 600
sender.GOODBYE = 3


class Helper:
    """Another computer: Sightline Render there, opened by hand or over SSH."""

    def __init__(self, root, name, port):
        self.home, self.name, self.port, self.door = root / name, name, port, None
        self.away, self.gate, self.lose_yes, self.opened = False, None, False, 0

    def open(self, by_hand=False):
        d = door.Door(self.home, self.name, drawer.Kit(locked=False), say=lambda text: None, for_clip=not by_hand, tidy=lambda: None)
        d.open("127.0.0.1", self.port)
        d.ended.clear()
        self.door, self.opened = d, self.opened + 1
        threading.Thread(target=self.end, args=(d,), daemon=True).start()
        return d

    def end(self, d):
        d.ended.wait()
        self.close()

    def close(self):
        d, self.door = self.door, None
        if d:
            d.close()

    def keys(self):
        return list((self.home / "keys").glob("*.json"))

    def ssh(self, word):
        if self.gate:
            self.gate.wait()
        if self.away:
            raise ConnectionError("SSH didn't get through")
        # As it answers there, whatever it was asked.
        said = {"text": "", "draws": "", **opener.known_here(self.home)}
        if self.door:
            return {**said, "state": "open"}
        if word == "look":
            return {**said, "state": "ready"}
        if not self.keys():
            return {**said, "state": "nobody", "text": "No computer is connected here."}
        self.open()
        return {**said, "state": "open"}


class Tests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="render-on-test-")).resolve()
        self.addCleanup(self.clear, self.root)
        self.data = self.root / "local-render-on"
        self.data.mkdir()
        self.helpers = {}
        real = sender.over_ssh, sender.Tunnel.port, connections.for_us_alone, connections.socket.gethostname
        self.addCleanup(self.put_back, *real)
        self.addCleanup(lambda: [h.close() for h in self.helpers.values()])

        def over_ssh(host, word, seconds):
            if host not in self.helpers:
                raise ConnectionError("no such computer")
            return self.helpers[host].ssh(word)
        sender.over_ssh = over_ssh
        sender.Tunnel.port = classmethod(lambda cls, host, port: port)

    @staticmethod
    def clear(root):
        """A stand-in that is just closing may hold a file for a moment."""
        for _ in range(50):
            shutil.rmtree(root, True)
            if not root.exists():
                return
            time.sleep(0.1)

    @staticmethod
    def put_back(ssh, port, alone, name):
        sender.over_ssh, connections.for_us_alone, connections.socket.gethostname = ssh, alone, name
        sender.Tunnel.port = port

    def helper(self, name):
        with contextlib.closing(connections.socket.socket()) as s:
            s.bind(("127.0.0.1", 0))
            h = Helper(self.root, name, s.getsockname()[1])
        self.helpers[name] = h
        return h

    def say(self, *args, typed=None, port=None, limit=30):
        if port:
            wire.PORT = port
        a = setup_rows.answer(list(args), str(self.data), typed, limit)
        self.assertLessEqual(len(a["rows"]), 12)
        self.assertEqual(len({r["id"] for r in a["rows"]}), len(a["rows"]))
        for r in a["rows"]:
            self.assertRegex(r["id"], r"^[a-z0-9][a-z0-9_-]{0,39}$")
            self.assertTrue(0 < len(r["label"]) <= 40 and len(r["detail"]) <= 200 and len(r.get("action", "")) <= 24 and len(r.get("ask", "")) <= 40, r)
        for g in a.get("registered", []):
            self.assertTrue(len(g["app"]) <= 40 and len(g["what"]) <= 200, g)
        return a

    def row(self, a, begins):
        return next(r for r in a["rows"] if r["id"].startswith(begins))

    def connect(self, name, check=True):
        h = self.helpers.get(name) or self.helper(name)
        self.assertNotIn("error", self.say("do", "connect-name", typed=name))
        d = h.open(by_hand=True)
        a = self.say("do", "connect-code", typed=d.new_code(), port=h.port)
        self.assertNotIn("error", a)
        if check:
            h.close()
            a = self.say("do", self.row(a, "check-")["id"])
            self.assertNotIn("error", a)
            self.wait(lambda: not h.door)
        return h, a

    def wait(self, what):
        end = time.monotonic() + 10
        while not what():
            self.assertLess(time.monotonic(), end)
            time.sleep(0.02)

    def store(self):
        return connections.Connections(self.data)

    def test_asking_makes_nothing(self):
        a = self.say("list")
        self.assertEqual([r["id"] for r in a["rows"]], ["connect-name"])
        self.assertEqual(a["registered"], [])
        self.assertEqual(list(self.data.iterdir()), [])
        self.say("undo")
        self.assertEqual(list(self.data.iterdir()), [])

    def test_from_the_name_to_the_end(self):
        self.assertIn("isn't a name", self.say("do", "connect-name", typed="-oProxyCommand=x")["error"])
        self.assertIn("doesn't find", self.say("do", "connect-name", typed="nowhere")["error"])
        h = self.helper("studio")
        a = self.say("do", "connect-name", typed="studio")
        self.assertIn("ask", self.row(a, "connect-code"))
        d = h.open(by_hand=True)
        code = d.new_code()
        self.assertIn("doesn't look right", self.say("do", "connect-code", typed="ABCD-EFGH", port=h.port)["error"])
        a = self.say("do", "connect-code", typed=code, port=h.port)
        self.assertNotIn("error", a)
        self.assertEqual([g["app"] for g in a["registered"]], ["studio"])        # from the first moment
        self.assertRegex(json.loads(h.keys()[0].read_text())["name"], r"\(add-on, trial\)$")
        i = self.row(a, "check-")["id"]
        # Still the one opened by hand: that isn't proof that it opens by itself.
        self.assertIn("Type stop there", self.say("do", i)["error"])
        h.close()
        a = self.say("do", i)
        self.assertNotIn("error", a)
        self.assertEqual(self.row(a, "disconnect-")["state"], "ok")
        self.wait(lambda: not h.door)
        secret = json.loads(next((self.data / "connections/helpers").iterdir()).read_text())["key"]
        self.assertNotIn(secret, json.dumps(a))
        a = self.say("do", self.row(a, "disconnect-")["id"])
        self.assertNotIn("error", a)
        self.assertEqual((a["registered"], h.keys()), ([], []))
        self.wait(lambda: not h.door)
        for f in self.root.rglob("*"):
            if f.is_file() and f.suffix != ".lock":
                self.assertNotIn(code.replace("-", "").encode(), f.read_bytes().replace(b"-", b""), f)

    def test_the_ending_survives_a_long_name(self):
        connections.socket.gethostname = lambda: "W" * 60
        self.assertEqual(connections.called("x/local-a"), "W" * 24 + " (add-on, trial)")
        self.assertEqual(connections.called("x/render-on"), "W" * 31 + " (add-on)")
        self.assertEqual(wire.plain(connections.called("x/render-on"), 40), "W" * 31 + " (add-on)")

    def test_one_that_doesnt_answer_keeps_its_row(self):
        h, a = self.connect("studio")
        h.away = True
        a = self.say("do", self.row(a, "disconnect-")["id"])
        self.assertIn("didn't answer", a["error"])
        self.assertEqual((len(h.keys()), len(a["registered"])), (1, 1))
        self.assertEqual(self.store().all(), [])        # and no clip uses it any more
        self.row(a, "forget-")
        h.away = False
        a = self.say("do", self.row(a, "again-")["id"])
        self.assertNotIn("error", a)
        self.assertEqual((h.keys(), a["registered"]), ([], []))

    def test_a_check_says_when_a_computer_is_off(self):
        h, a = self.connect("studio", check=False)
        h.close()
        del self.helpers["studio"]
        self.addCleanup(h.close)
        i = self.row(a, "check-")["id"]
        a = self.say("do", i)
        self.assertIn("studio doesn't answer. Is it switched on and awake?", a["error"])
        self.assertEqual(self.row(a, "check-")["id"], i)
        self.helpers["studio"] = h
        self.assertNotIn("error", self.say("do", i))

    def test_a_check_says_when_a_key_is_wrong(self):
        h, a = self.connect("studio", check=False)
        h.close()
        there = h.keys()[0]
        k = json.loads(there.read_text())
        there.write_text(json.dumps({**k, "key": "0" * 64}))
        i = self.row(a, "check-")["id"]
        a = self.say("do", i)
        self.assertIn("studio didn't prove that it's the computer you connected", a["error"])
        self.assertEqual(self.row(a, "check-")["id"], i)        # still not checked, so no clip uses it

    def test_a_check_says_when_only_the_line_is_missing(self):
        h, a = self.connect("studio", check=False)
        h.close()
        sender.Tunnel.port = classmethod(lambda cls, host, port: 1)
        a = self.say("do", self.row(a, "check-")["id"])
        self.assertIn("SSH gets to studio, but Sightline Render there doesn't answer", a["error"])
        self.row(a, "check-")

    def test_a_lost_yes(self):
        h, a = self.connect("studio")
        real = sender.wire.Line.ask

        def ask(line, what, *more, **named):
            r = real(line, what, *more, **named)
            if what == "leave":
                raise ConnectionError("cut")
            return r
        sender.wire.Line.ask = ask
        try:
            a = self.say("do", self.row(a, "disconnect-")["id"])
        finally:
            sender.wire.Line.ask = real
        self.assertIn("didn't answer", a["error"])
        self.wait(lambda: not h.door)
        self.assertEqual(h.keys(), [])
        # That folder held the key at the check, and doesn't any more.
        a = self.say("do", self.row(a, "again-")["id"])
        self.assertNotIn("error", a)
        self.assertEqual(a["registered"], [])

    def failing(self, name):
        """This PC's `name` ("write" or "delete" of a connection) doesn't work until the test's end, or until it's called."""
        def no(*_):
            raise wire.Refused("not-saved", "made up")
        setattr(connections.Connections, name, no)
        back = lambda: name in vars(connections.Connections) and delattr(connections.Connections, name)
        self.addCleanup(back)
        return back

    def test_a_full_disk_here_doesnt_keep_the_key_there(self):
        h, a = self.connect("studio")
        i = self.row(a, "disconnect-")["id"]
        works = self.failing("write")
        h.away = True
        a = self.say("do", i)
        self.assertIn("couldn't save", a["error"])
        self.assertEqual((len(h.keys()), len(a["registered"])), (1, 1))
        h.away = False
        a = self.say("do", i)
        self.assertNotIn("error", a)
        self.assertEqual((h.keys(), a["registered"]), ([], []))
        works()
        h, a = self.connect("other")
        self.failing("write")
        self.assertNotIn("error", self.say("undo"))
        self.assertEqual(h.keys(), [])

    def test_gone_there_but_not_here(self):
        h, a = self.connect("studio")
        works = self.failing("delete")
        a = self.say("do", self.row(a, "disconnect-")["id"])
        self.assertIn("has deleted its key", a["error"])
        self.assertEqual((h.keys(), len(a["registered"])), ([], 1))
        works()
        h.away = True       # nobody has to be asked again
        a = self.say("do", self.row(a, "forget-")["id"])
        self.assertNotIn("error", a)
        self.assertEqual(a["registered"], [])

    def test_nobody_is_no_proof_without_a_look_before(self):
        h, a = self.connect("studio", check=False)
        h.close()
        for f in h.keys():
            f.unlink()
        a = self.say("do", self.row(a, "disconnect-")["id"])
        self.assertIn("error", a)
        self.assertEqual(len(a["registered"]), 1)
        a = self.say("do", self.row(a, "forget-")["id"])
        self.assertEqual(a["registered"], [])

    def test_another_computer_is_no_proof(self):
        h, a = self.connect("studio")
        self.helpers["studio"] = other = self.helper("other")       # that SSH name leads somewhere else now
        h.close()
        other.port = h.port
        self.assertIn("didn't answer", self.say("do", self.row(a, "disconnect-")["id"])["error"])
        self.assertEqual((len(h.keys()), len(self.say("list")["registered"])), (1, 1))

    def test_a_check_sees_the_wrong_computer(self):
        h, a = self.connect("studio", check=False)
        h.close()
        self.helpers["studio"] = self.helper("other")
        self.assertIn("has no key from this PC", self.say("do", self.row(a, "check-")["id"])["error"])

    def test_a_key_that_went_there_by_hand(self):
        h, a = self.connect("studio")
        k = json.loads(h.keys()[0].read_text())
        h.keys()[0].unlink()
        (h.home / "keys" / ("0" * 16 + ".json")).write_text(json.dumps({**k, "id": "0" * 16}))       # another PC's
        a = self.say("do", self.row(a, "disconnect-")["id"])
        self.assertNotIn("error", a)
        self.assertEqual(a["registered"], [])

    def test_what_cant_be_read_isnt_gone(self):
        self.connect("studio")
        f = next((self.data / "connections/helpers").iterdir())
        good = f.read_bytes()
        for bad in (b"", b"{", b"[]", json.dumps({**json.loads(good), "format": "sightline-render-on connection 2"}).encode(),
                    json.dumps({**json.loads(good), "id": "0" * 16}).encode(), json.dumps({x: v for x, v in json.loads(good).items() if x != "confirmed"}).encode()):
            f.write_bytes(bad)
            for args in (["list"], ["undo"], ["do", f"disconnect-{f.stem}"]):
                a = self.say(*args)
                self.assertEqual((len(a["registered"]), f.read_bytes()), (1, bad), args)
                self.row(a, "unread-")
            self.assertEqual(self.say("do", f"forget-{f.stem}")["registered"], [])      # the player's own decision
        f.write_bytes(good)
        self.assertIn("Press Disconnect first", self.say("do", f"forget-{f.stem}")["error"])
        mark = self.data / "connections" / connections.MARK_FILE
        kept = mark.read_bytes()
        mark.unlink()
        for args in (["list"], ["undo"], ["do", "connect-other"]):
            a = self.say(*args)
            self.assertIn("wasn't made by this add-on", a["error"])
            self.assertNotIn(str(self.data), a["error"])
            self.assertNotIn("registered", a)       # so Sightline keeps its list
        self.assertEqual(f.read_bytes(), good)
        mark.write_bytes(kept)

    def test_no_more_than_five(self):
        for n in range(5):
            self.connect(f"pc{n}", check=False)[0].close()
        a = self.say("list")
        self.assertEqual(len(a["rows"]), 11)
        sixth = self.helper("sixth")
        self.assertIn("5 computers", self.say("do", "connect-name", typed="sixth")["error"])
        wire.write_json(self.data / "connections/pending.json", {"format": connections.PENDING, "ssh": "sixth"})
        d = sixth.open(by_hand=True)
        code = d.new_code()
        self.assertIn("5 computers", self.say("do", "connect-code", typed=code, port=sixth.port)["error"])
        self.assertEqual(d.code["tries"], 0)        # and its code isn't used up

    def test_undo_asks_all_at_once_and_ends_in_time(self):
        a, b, c = (self.connect(n)[0] for n in ("a", "b", "c"))
        b.gate = threading.Event()
        self.addCleanup(b.gate.set)
        c.away = True
        begun = time.monotonic()
        said = self.say("undo", limit=6)
        self.assertLess(time.monotonic() - begun, 9)
        self.assertEqual({g["app"] for g in said["registered"]}, {"b", "c"})
        self.assertIn("b", said["error"])
        self.assertEqual((a.keys(), len(b.keys()), len(c.keys())), ([], 1, 1))
        b.gate.set()
        self.wait(lambda: not b.keys())
        c.away = False
        said = self.say("undo")
        self.assertNotIn("error", said)
        self.assertEqual((said["registered"], c.keys()), ([], []))
        self.assertEqual([p.name for p in self.data.iterdir()], ["connections.lock"])

    def test_a_clip_ends_before_its_computer_goes(self):
        h, a = self.connect("studio")
        k = self.store().all()[0]
        held = wire.own(self.data / "connections/in-use" / f"{k['id']}.lock")
        done = []
        t = threading.Thread(target=lambda: done.append(self.say("do", self.row(a, "disconnect-")["id"])), daemon=True)
        t.start()
        self.wait(lambda: not self.store().here(k))     # which is how the clip hears of it
        self.assertEqual(len(h.keys()), 1)
        self.assertFalse(self.store().change(k["id"], address="10.0.0.9"))      # and what it still writes doesn't bring it back
        self.assertFalse(self.store().change(k["id"], folder="1" * 16, address="10.0.0.9"))
        self.assertTrue(self.store().change(k["id"], folder=k["folder"]))       # this alone may still be learned
        held.close()
        t.join(10)
        self.assertNotIn("error", done[0])
        self.assertEqual(h.keys(), [])

    def test_only_its_own_field_is_written(self):
        self.connect("studio", check=False)
        s = self.store()
        i = s.all()[0]["id"]
        self.assertTrue(s.change(i, checked=True) and s.change(i, address="10.0.0.9", folder="0" * 16))
        now = s.all()[0]
        self.assertEqual((now["address"], now["confirmed"], now["checked"], now["folder"], now["format"]), ("10.0.0.9", True, True, "0" * 16, connections.ONE))

    def test_a_crash_while_the_folder_is_made(self):
        def crash(folder):
            raise KeyboardInterrupt
        real, connections.for_us_alone = connections.for_us_alone, crash
        with self.assertRaises(KeyboardInterrupt):
            self.store()
        connections.for_us_alone = real
        self.assertFalse((self.data / "connections").exists())
        self.store()
        self.assertEqual(sorted(p.name for p in self.data.iterdir()), ["connections", "connections.lock"])


if __name__ == "__main__":
    unittest.main()
