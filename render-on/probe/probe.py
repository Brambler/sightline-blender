"""The starter's side, with the same Windows calls the .exe will make. See README.txt."""
import ctypes
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
SECRET = "blue-otter-4711"
k = ctypes.WinDLL("kernel32", use_last_error=True)
a = ctypes.WinDLL("advapi32", use_last_error=True)
k.CreateNamedPipeW.restype = wintypes.HANDLE
k.CreateNamedPipeW.argtypes = (wintypes.LPCWSTR, *[wintypes.DWORD] * 6, wintypes.LPVOID)
k.ConnectNamedPipe.argtypes = (wintypes.HANDLE, wintypes.LPVOID)
k.OpenProcess.restype = wintypes.HANDLE
k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
k.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
k.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
k.GetNamedPipeClientProcessId.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG))
a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.LPVOID), wintypes.LPVOID)
k.CreateFileW.restype = wintypes.HANDLE
k.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
k.CloseHandle.argtypes = (wintypes.HANDLE,)
k.GetCurrentProcess.restype = wintypes.HANDLE
k.DuplicateHandle.argtypes = (wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
DUPLEX, FIRST, NO_REMOTE = 3, 0x00080000, 8


class Security(ctypes.Structure):
    _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", wintypes.LPVOID), ("bInheritHandle", wintypes.BOOL)]


def sid():
    out = subprocess.run([os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe"), "/user", "/fo", "csv", "/nh"], capture_output=True, text=True)
    return out.stdout.strip().split(",")[-1].strip('"')


def pipe():
    name = rf"\\.\pipe\sightline-render-on-{secrets.token_hex(16)}"
    sd = wintypes.LPVOID()
    assert a.ConvertStringSecurityDescriptorToSecurityDescriptorW(f"D:P(A;;GA;;;{sid()})", 1, ctypes.byref(sd), None), ctypes.get_last_error()
    s = Security(ctypes.sizeof(Security), sd, False)
    h = k.CreateNamedPipeW(name, DUPLEX | FIRST, NO_REMOTE, 1, 65536, 65536, 0, ctypes.byref(s))
    assert h != wintypes.HANDLE(-1).value, ctypes.get_last_error()
    return name, h


def alive(pid):
    h = k.OpenProcess(0x00100000, False, pid)
    return bool(h) and k.WaitForSingleObject(h, 0) == 0x102


def gone(pid, within):
    end = time.monotonic() + within
    while alive(pid):
        if time.monotonic() > end:
            return False
        time.sleep(0.05)
    return True


def alone(path, make=False):
    """The file opened so that nobody else can open it, or None when somebody has it."""
    h = k.CreateFileW(str(path), 0xC0000000, 0, None, 1 if make else 3, 0, None)
    return None if h == wintypes.HANDLE(-1).value else h


def hand_over(pid, h):
    """A second handle to the same open file, in that program."""
    p, there = k.OpenProcess(0x40, False, pid), wintypes.HANDLE()
    ok = p and k.DuplicateHandle(k.GetCurrentProcess(), h, p, ctypes.byref(there), 0, False, 2)
    return bool(ok)


def launch(name, ordinary):
    if ordinary:
        cmd = [sys.executable, "-I", "-B", str(HERE / "client.py"), name]
    else:
        cmd = [str(Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WindowsApps/blender-launcher.exe"), "--background", "--factory-startup", "--disable-autoexec",
               "--python", str(HERE / "boot.py"), "--", name]
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


def ask(what, data, ordinary):
    import msvcrt
    name, h = pipe()
    start = time.monotonic()
    launch(name, ordinary)
    late = threading.Timer(60, lambda: (print("nothing came within a minute"), os._exit(1)))
    late.daemon = True
    late.start()
    assert k.ConnectNamedPipe(h, None) or ctypes.get_last_error() == 535, ctypes.get_last_error()
    came = time.monotonic() - start
    pid = wintypes.ULONG()
    assert k.GetNamedPipeClientProcessId(h, ctypes.byref(pid))
    f = os.fdopen(msvcrt.open_osfhandle(h, os.O_BINARY), "r+b", buffering=0)
    f.write(json.dumps({"format": "sightline-render-on starter 1", "args": [what], "data": str(data), "local": os.environ["LOCALAPPDATA"], "run": "", "typed": SECRET}).encode() + b"\n")
    got = bytearray()
    while got.count(b"\n") < 3:
        got += f.read(4096) or b"\n"
    late.cancel()
    r = json.loads(got.split(b"\n", 2)[2])
    assert r["pid"] == pid.value and r["sum"] == hashlib.sha256(SECRET.encode()).hexdigest()
    return r, f, came


def main():
    ordinary = "ordinary" in sys.argv
    if "starter" in sys.argv:       # the one that will be ended
        r, f, _ = ask("starter-goes", HERE, ordinary)
        print(json.dumps(r), flush=True)
        time.sleep(120)
        return
    r, f, came = ask("plain", HERE, ordinary)
    print(f"1. pipe: read and answered, {came:.1f} s after the start, by Python {r['python']} at {r['exe']}")
    f.close()

    data = Path(os.environ["LOCALAPPDATA"]) / "Sightline/plans/addon-framework/render-on" / f"probe-{secrets.token_hex(4)}"
    data.mkdir()
    try:
        import msvcrt
        first = open(data / "held.lock", "ab")
        msvcrt.locking(first.fileno(), msvcrt.LK_NBLCK, 1)
        (data / "free.lock").write_bytes(b"")
        r, f, _ = ask("write", data, ordinary)

        def refused(file):
            with open(file, "ab") as g:
                g.seek(0)
                try:
                    msvcrt.locking(g.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    return True
        seen, made = refused(data / "free.lock"), (data / "missing.lock").is_file()
        local = Path(os.environ["LOCALAPPDATA"])
        private = [p for p in local.glob("Packages/BlenderFoundation.Blender_*/LocalCache/Local") if (p / data.relative_to(local) / "missing.lock").exists()]
        (data / "looked").write_bytes(b"")
        first.close()
        f.close()
        gone(r["pid"], 5)       # it holds the lock until then
        print(f"6. a lock file that is there: held by the program, an ordinary one is {'refused' if seen and r['took'][0] else 'NOT refused'}; "
              f"held by an ordinary one, the program is {'refused' if r['refused'] else 'NOT refused'}. One that is missing, made by the program: "
              f"{'where an ordinary one finds it' if made else 'NOT where an ordinary one finds it'}{', in the private place' if private else ''}")
        there = data / "connections" / "one.json"
        ok = there.is_file() and there.read_bytes() == b"made up"
        who = subprocess.run([os.path.join(os.environ["SystemRoot"], "System32", "icacls.exe"), str(there)], capture_output=True, text=True).stdout if ok else ""
        print(f"3. files: {'found where they should be' if ok else 'NOT where they should be'}; icacls {r['icacls']}; accounts that may read it: {who.count(':(')}; "
              f"the program itself sees it {'at the same place' if Path(r['real']) == there.resolve() else 'at ' + r['real']}")
    finally:
        shutil.rmtree(data, ignore_errors=True)

    program = next((Path(a) for a in sys.argv[1:] if Path(a, "sender.py").is_file()), HERE)
    if program != HERE:
        r, f, _ = ask("alone", program, ordinary)
        assert alive(r["pid"]) and alive(r["child"])
        k.TerminateProcess(k.OpenProcess(1, False, r["pid"]), 9)
        print(f"2c. only the render program's own way, ended by force: it is {'gone' if gone(r['pid'], 5) else 'STILL THERE'}, ssh is {'gone' if gone(r['child'], 5) else 'STILL THERE'}")
        f.close()
    r, f, _ = ask("child", program, ordinary)
    assert alive(r["pid"]) and alive(r["child"])
    held = HERE / f"held-{secrets.token_hex(4)}"
    mine = alone(held, make=True)
    given = hand_over(r["pid"], mine)
    k.CloseHandle(mine)         # as when the starter is gone
    still = alone(held) is None
    k.TerminateProcess(k.OpenProcess(1, False, r["pid"]), 9)
    gone(r["pid"], 5)
    time.sleep(0.2)
    free = alone(held)
    print(f"4. Sightline's file handed on to the program: {'yes' if given else 'NO'}; held by it when the starter has let go: {'yes' if still else 'NO'}; free once it has ended: {'yes' if free else 'NO'}")
    if free:
        k.CloseHandle(free)
    held.unlink()
    print(f"2a. the program ended by force: it is {'gone' if gone(r['pid'], 5) else 'STILL THERE'}, what it started is {'gone' if gone(r['child'], 5) else 'STILL THERE'}"
          f"{' (put into both groups)' if program != HERE else ''}")
    f.close()

    starter = subprocess.Popen([sys.executable, "-B", __file__, "starter", *(["ordinary"] if ordinary else [])], stdout=subprocess.PIPE, text=True)
    r = json.loads(starter.stdout.readline())
    assert alive(r["pid"]) and alive(r["child"])
    starter.kill()
    print(f"2b. the starter ended by force: the program is {'gone' if gone(r['pid'], 5) else 'STILL THERE'}, what it started is {'gone' if gone(r['child'], 5) else 'STILL THERE'}")

    if not ordinary:
        r, f, _ = ask("blender", HERE, ordinary)
        fine, child = r["says"].startswith("inside"), r.get("child")
        still = bool(child) and alive(child)
        k.TerminateProcess(k.OpenProcess(1, False, r["pid"]), 9)
        ended = gone(r["pid"], 5) and bool(child) and gone(child, 5)
        print(f"5. a second Blender by its own path ({r['blender']}): {'answers through the pipe' if fine else 'NO: ' + (r['says'] or 'it said nothing')}, {r['seconds']} s; "
              f"{'it runs on as our child' if still else 'it RETURNED at once'}; ended with the program: {'yes' if ended else 'NO'}")
        f.close()


main()
