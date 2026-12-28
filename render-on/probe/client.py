"""The program's side. What it does is the request's first word."""
import hashlib
import json
import msvcrt
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sharing"))
import starter_line

s = starter_line.Starter(sys.argv[1])
r = s.request()
what, data = r["args"][0], Path(r["data"])
ends_with_us = lambda p: p
if what in ("child", "alone") and (data / "sender.py").is_file():      # the render program's own way
    sys.path.insert(0, str(data))
    from sender import ends_with_us
if what != "alone":
    job = starter_line.end_together()
out = {"pid": os.getpid(), "python": sys.version.split()[0], "exe": sys.executable, "sum": hashlib.sha256((r["typed"] or "").encode()).hexdigest()}
if what == "write":
    # As the connections will be made: under another name, for this account alone, then renamed.
    part = data / "connections.part"
    part.mkdir()
    out["icacls"] = subprocess.run([os.path.join(os.environ["SystemRoot"], "System32", "icacls.exe"), str(part), "/inheritance:r", "/grant:r",
                                    f"{os.environ['USERNAME']}:(OI)(CI)F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).returncode
    (part / "one.json.part").write_bytes(b"made up")
    os.replace(part / "one.json.part", part / "one.json")
    part.rename(data / "connections")
    def own(path):      # as wire.own does it, for the lock both programs take
        f = open(path, "ab")
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            return f
        except OSError:
            f.close()
    out["refused"] = own(data / "held.lock") is None
    ours = own(data / "free.lock"), own(data / "missing.lock")
    out["took"] = [f is not None for f in ours]
    out["real"] = os.path.realpath(data / "connections" / "one.json")
if what in ("child", "alone", "starter-goes"):
    # Windows' own SSH, as the program starts it, but to a port here that never says a word, and without anybody's settings or keys.
    silent = socket.create_server(("127.0.0.1", 0))
    child = subprocess.Popen([os.path.join(os.environ["SystemRoot"], "System32", "OpenSSH", "ssh.exe"), "-F", "none", "-N", "-o", "BatchMode=yes",
                              "-o", "IdentityAgent=none", "-p", str(silent.getsockname()[1]), "127.0.0.1"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    ends_with_us(child)
    line, _ = silent.accept()       # so it is at it
    out["child"] = child.pid
if what == "blender":
    # As This PC draws: Blender by its own path, read through a pipe.
    exe = Path(sys.prefix).parent.parent / "blender.exe"
    out["blender"] = str(exe)
    start = time.monotonic()
    try:
        child = subprocess.Popen([str(exe), "--background", "--factory-startup", "--disable-autoexec", "--python-expr",
                                  "import bpy, time; print('inside', bpy.app.version_string, flush=True); time.sleep(600)"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        out["child"] = child.pid
        out["says"] = next((line.decode(errors="replace").strip() for line in child.stdout if line.startswith(b"inside")), "")
    except OSError as e:
        out["says"] = f"not started: {e}"
    out["seconds"] = round(time.monotonic() - start, 1)
if what == "starter-goes":
    s.end_with_it()
s.answer(json.dumps(out).encode() + b"\n")
if what == "write":     # the lock is held until the other side has looked
    end = time.monotonic() + 10
    while not (data / "looked").exists() and time.monotonic() < end:
        time.sleep(0.05)
if what in ("child", "alone", "starter-goes", "blender"):
    time.sleep(120)
s.close()
