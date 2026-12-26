"""What a Blender starts ends with it, a Blender ends with its program, and no import starts on a disk too full for it.

    python tests/together_test.py [<blender>]      in this Python, or in that Blender"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1] / "addon"
if os.environ.get("TOGETHER_OUT"):       # the one that is watched
    sys.path.insert(0, str(ADDON / "worker"))
    import run
    run.with_its_program()
    run.keep_together()
    child = subprocess.Popen(["ping", "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL, creationflags=0x08000000)
    out = Path(os.environ["TOGETHER_OUT"])
    out.with_suffix(".part").write_text(f"{os.getpid()} {child.pid}")
    out.with_suffix(".part").rename(out)
    time.sleep(float(os.environ["TOGETHER_FOR"]))
    os._exit(0)


def alive(pid):
    return f'"{pid}"' in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout


me = [sys.argv[1], "--background", "--factory-startup", "--disable-autoexec", "--python", __file__] if len(sys.argv) > 1 else [sys.executable, __file__]
with tempfile.TemporaryDirectory() as d:
    for case, seconds in (("it ends itself", 2), ("its program is gone", 60)):
        out = Path(d) / f"{seconds}"
        program = subprocess.Popen(["ping", "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL, creationflags=0x08000000)
        subprocess.Popen(me, env={**os.environ, "TOGETHER_OUT": str(out), "TOGETHER_FOR": str(seconds), "SIGHTLINE_BLENDER_PROGRAM": str(program.pid)},
                         stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        for _ in range(200):
            if out.exists():
                break
            time.sleep(.1)
        its, child = map(int, out.read_text().split())
        assert alive(its) and alive(child)
        if seconds == 60:
            program.kill()
        time.sleep(seconds if seconds < 60 else 1)
        time.sleep(1)
        assert not alive(its) and not alive(child), (case, alive(its), alive(child))
        program.kill()
        print(case + ": nothing goes on")

sys.path.insert(0, str(ADDON / "worker"))
from sightline_blender import files  # noqa: E402
from sightline_blender.files import Stop, room  # noqa: E402
room([(ADDON, 0), (ADDON, 0)])
try:
    room([(ADDON, 50_000), (ADDON, 50_000)])
except Stop as e:
    assert "about 100002 GB of free space on C:" in str(e) or os.name != "nt" or not str(ADDON).startswith("C:"), e
else:
    raise AssertionError("a full disk was let through")
real = files.free_disk
for free, full in ((0, True), (.9e9, True), (1.1e9, False), (None, False)):
    files.free_disk = lambda folder: free
    assert files.nearly_full(ADDON) is full, free
try:
    room([(ADDON, 0)])
except Stop as e:
    assert "can't be read" in str(e)
else:
    raise AssertionError("an import was started on a disk nobody can read")
files.free_disk = real
print("together: all passed")
