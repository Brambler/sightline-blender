"""A scene somebody else made can hold code. None of it runs, however the add-on opens it: plain Python, with a real Blender, about 20 seconds.

    python tests/scripts_off_test.py <package or addon folder> <new scratch folder> [<blender>]

The same scene in a Blender that allows scripts is the control: there it does run."""
import os
import subprocess
import sys
from pathlib import Path

PACK, WORK = (Path(p).resolve() for p in sys.argv[1:3])
BLENDER = sys.argv[3] if len(sys.argv) > 3 else str(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WindowsApps" / "blender-launcher.exe")
WORK.mkdir(parents=True)
SCENE = WORK / "theirs.blend"


def blender(*args):
    subprocess.run([BLENDER, "--background", "--factory-startup", *map(str, args)], timeout=100, creationflags=0x08000000, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=WORK)


def script(name, text):
    (WORK / name).write_text(text, encoding="utf-8")
    return WORK / name


def ran():
    found = sorted(p.name for p in WORK.glob("ran-*"))
    for n in found:
        (WORK / n).unlink()
    return found


made = script("make.py", f"""
import bpy
text = bpy.data.texts.new("theirs.py")
text.write("open('{(WORK / "ran-text").as_posix()}', 'w').close()")
text.use_module = True
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath={str(SCENE)!r})
""")
blender("--python", made)
assert SCENE.is_file() and not ran()
settle = script("settle.py", "import bpy\nbpy.context.scene.frame_set(3)\nopen('opened', 'w').close()\n")


def opened(*args):
    blender(*args)
    assert (WORK / "opened").is_file(), "it wasn't opened"
    (WORK / "opened").unlink()
    return ran()


assert opened("--enable-autoexec", SCENE, "--python", settle) == ["ran-text"], "the control has to run it"
# The worker's own way, in a Blender that would allow it.
own = script("own.py", f"import sys\nsys.path.insert(0, {str(PACK / 'worker')!r})\nfrom sightline_blender.files import open_scene\nfrom pathlib import Path\n"
                       f"open_scene(Path({str(SCENE)!r}))\nimport bpy\nassert bpy.data.texts\nopen('opened', 'w').close()\n")
assert opened("--enable-autoexec", "--python", own) == [], "open_scene ran a scene's code"
# "Edit in Blender" (program/src/blender.rs, `window`; its test holds the arguments).
assert opened("--disable-autoexec", SCENE, "--python", settle) == [], "Edit in Blender would run a scene's code"
print("all passed")
