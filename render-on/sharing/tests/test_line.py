"""main.py on the other end of a pipe made as the starter makes it. Ordinary Python in Blender's place, no other computer."""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import unittest
from ctypes import wintypes
from pathlib import Path

ADDON = Path(__file__).resolve().parent.parent
k = ctypes.WinDLL("kernel32", use_last_error=True)
k.CreateNamedPipeW.restype = wintypes.HANDLE
k.CreateNamedPipeW.argtypes = (wintypes.LPCWSTR, *[wintypes.DWORD] * 6, wintypes.LPVOID)
k.ConnectNamedPipe.argtypes = (wintypes.HANDLE, wintypes.LPVOID)


class Tests(unittest.TestCase):
    def ask(self, *args, data, typed=None):
        """(exit code, standard error, standard output) as the starter hands them on."""
        import msvcrt
        name = rf"\\.\pipe\sightline-render-on-{os.urandom(16).hex()}"
        h = k.CreateNamedPipeW(name, 3 | 0x00080000, 8, 1, 65536, 65536, 0, None)
        env = {**os.environ, "PYTHONPATH": os.environ.get("RENDER_HELPER", "")}
        p = subprocess.Popen([sys.executable, "-B", str(ADDON / "main.py"), name], env=env, stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertTrue(k.ConnectNamedPipe(h, None) or ctypes.get_last_error() == 535)
        with os.fdopen(msvcrt.open_osfhandle(h, os.O_BINARY), "r+b", buffering=0) as f:
            f.write(json.dumps({"format": "sightline-render-on starter 1", "args": args, "data": str(data), "local": str(data), "run": "", "typed": typed}).encode() + b"\n")
            got = b""
            try:
                while piece := f.read(4096):
                    got += piece
            except OSError:
                pass        # the end of a pipe is an error, for Windows
        printed = p.communicate(timeout=10)[1]
        self.assertEqual(printed, b"")
        code, error, out = got.split(b"\n", 2)
        return int(code), error.decode(), out

    def test_what_it_answers(self):
        with tempfile.TemporaryDirectory(prefix="render-on-test-") as d:
            code, error, out = self.ask("setup", "list", data=d)
            self.assertEqual((code, error, json.loads(out)["registered"]), (0, "", []))
            code, error, out = self.ask("setup", "do", "connect-code", data=d, typed="not-a-real-code")
            said = json.loads(out)
            self.assertTrue(code == 0 and said["error"] and "not-a-real-code" not in out.decode(), said)
            code, error, out = self.ask("share", "look", data=d)
            self.assertEqual((code, error, json.loads(out)["computers"]), (0, "", []))
            bad = Path(d) / "request.json"
            bad.write_text("{}")
            code, error, out = self.ask("share", "draw", str(bad), data=d)
            self.assertTrue(code == 2 and error and not out, (code, error, out))
            self.assertEqual(self.ask("dance", data=d)[0], 2)
            self.assertEqual([p.name for p in Path(d).rglob("*") if p.is_file() and b"not-a-real" in p.read_bytes()], [])

    def test_what_it_starts_ends_with_it(self):
        """In a program of its own, since the group ends whoever is in it. That it is also so from the Store's Blender, where Windows
        leaves other programs out of the group, only `probe` can show."""
        code = """if True:
            import ctypes, os, subprocess, sys, time
            sys.path.insert(0, sys.argv[1])
            import starter_line
            job, calls = starter_line.end_together(), []
            real = starter_line.kernel.AssignProcessToJobObject
            starter_line.kernel.AssignProcessToJobObject = lambda *a: calls.append(a) or real(*a)
            subprocess.run([sys.executable, "-c", ""], check=True)
            p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            assert len(calls) == 2, calls
            print(p.pid, flush=True)
            time.sleep(60)"""
        p = subprocess.Popen([sys.executable, "-B", "-c", code, str(ADDON)], stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        k.OpenProcess.restype = wintypes.HANDLE
        child = wintypes.HANDLE(k.OpenProcess(0x00100000, False, int(p.stdout.readline())))
        self.assertTrue(child.value)
        self.assertEqual(k.WaitForSingleObject(child, 0), 0x102)
        p.kill()
        self.assertEqual(k.WaitForSingleObject(child, 5000), 0)
        k.CloseHandle(child)
        p.communicate()


if __name__ == "__main__":
    unittest.main()
