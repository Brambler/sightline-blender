"""What Sightline sends and what it is told, with stand-ins for the program that hands a clip out. No network, no Blender.

    set RENDER_HELPER=<the folder with sender.py>
    python test_clips.py            needs Python 3.13 or newer
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), os.environ.get("RENDER_HELPER", str(HERE.parent.parent))]
sys.dont_write_bytecode = True
import clips  # noqa: E402
import sender  # noqa: E402
from wire import Refused  # noqa: E402

A, B, RUN = "a" * 64, "b" * 64, "run-1-2-0"


class Tests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="render-on-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.data, self.out = self.root / "local-render-on", self.root / "out"
        self.data.mkdir()
        self.out.mkdir()
        self.request = {
            "format": "sightline-share-request", "request": 1, "job": str(self.root / "job"), "job_sha256": A,
            "files": [{"path": "inputs/versions/001/scene.blend", "size": 5, "sha256": B}], "drawing": A, "out": str(self.out),
            "frames": [2, 1, 3], "on": {"this_pc": True, "computers": ["1f0c9a7be2d34456"]}}

    def draw(self, how, request=None):
        """With `how` in place of the program; returns what it was given too."""
        given = []

        def draw(known, request, run, stopped):
            given.append((known, request, run))
            return how() if callable(how) else how
        sys.modules["shared"] = types.SimpleNamespace(draw=draw)
        self.addCleanup(sys.modules.pop, "shared", None)
        file = self.root / "request.json"
        file.write_text(json.dumps(request or self.request) if not isinstance(request, bytes) else request.decode(), encoding="utf-8")
        return clips.draw(str(file), str(self.data), RUN), given

    def test_a_request_goes_on_as_it_is(self):
        for end, code in (("done", 0), ("cancelled", 0), ("failed", 1)):
            answer, [(known, request, run)] = self.draw(end)
            self.assertEqual((answer, request, run), ((code, ""), self.request, RUN))
            self.assertEqual(known.all(), [])

    def test_anything_unknown_is_refused(self):
        def but(**changes):
            r = copy.deepcopy(self.request)
            for name, v in changes.items():
                at, _, last = name.rpartition("__")
                (r[at] if at else r)[last] = v
            return r
        file = self.request["files"][0]
        missing = copy.deepcopy(self.request)
        del missing["drawing"]
        twice = json.dumps(self.request).replace('"request": 1', '"request": 1, "request": 1').encode()
        for bad in (missing, twice, b"[]", b"{", b"[" * 100_000, but(new=1), but(request=2), but(request=True), but(format="x"), but(job="job"), but(out=5),
                    but(job_sha256=A.upper()), but(drawing="a"), but(files=[]), but(files=[file, file]), but(files=[file | {"more": 1}]),
                    but(files=[file | {"path": "inputs/../x.blend"}]), but(files=[file | {"size": -1}]), but(frames=[]), but(frames=[0]), but(frames=[1, 1]),
                    but(frames=[1.0]), but(on__this_pc=1), but(on__computers=["X"]), but(on__computers=["a", "a"]), but(on__computers=["this-pc"]),
                    but(on__more=1), but(on={"this_pc": False, "computers": []})):
            (code, words), given = self.draw("done", bad)
            self.assertEqual((code, given), (2, []), bad)
            self.assertTrue(words)
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertEqual(list(self.data.iterdir()), [])

    def test_a_failure_has_a_last_word_without_paths(self):
        def refuse():
            raise Refused("x", "Nobody is left.")

        def fault():
            raise OSError(f"no {self.root}")
        for how, words in ((refuse, "Nobody is left."), (fault, "Something went wrong (OSError). The pictures that came are kept.")):
            answer, _ = self.draw(how)
            self.assertEqual(answer, (1, ""))
            status = json.loads((self.out / "status.json").read_bytes())
            self.assertEqual((status["run"], status["state"], status["text"], status["of"]), (RUN, "failed", words, 3))

    def connect(self, *names):
        known = clips.Connections(self.data)
        for n, name in enumerate(names):
            known.add({"id": f"{n:016x}", "key": A, "name": name, "address": "127.0.0.1", "port": 1, "confirmed": True})
        return known

    def look(self, *found):
        self.addCleanup(setattr, sender, "look", sender.look)
        sender.look = lambda known, stopped, sums: list(found)
        return json.loads(clips.look(str(self.data)))["computers"]

    def test_nobody_is_connected(self):
        self.assertEqual(self.look(), [])
        self.assertEqual(list(self.data.iterdir()), [])     # asking changes nothing

    def test_how_the_computers_are(self):
        self.connect("Studio")
        found = [{"id": str(n), "name": "S" * 60, "state": s, "text": "a\nb"} for n, s in enumerate(("ready", "busy", "update", "not answering"))]
        seen = self.look(*found)
        self.assertEqual([c["state"] for c in seen], ["ready", "busy", "update", "asleep"])
        self.assertEqual((seen[0]["name"], seen[0]["text"]), ("S" * 40, "a b"))

    def test_a_list_that_cant_be_read_isnt_an_empty_one(self):
        known = self.connect("Studio", "Laptop")
        files = sorted((known.home / "helpers").glob("*.json"))
        files[0].write_text("{")
        self.assertEqual(len(self.look({"id": "1", "name": "Laptop", "state": "ready", "text": ""})), 1)
        files[1].write_text("{")
        with self.assertRaises(Refused):
            self.look()


if __name__ == "__main__":
    unittest.main()
