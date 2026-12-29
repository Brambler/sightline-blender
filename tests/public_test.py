"""tools/public.py finds what may not be handed on: python tests/public_test.py"""
import struct
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import public  # noqa: E402


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


PNG = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"\0\0")) + chunk(b"IEND", b"")
ID = "7656119" + "0" * 10
GOOD = {"worker/run.py": b"print('C:\\\\Users\\\\<name>', '1.2.3.4', '%USERPROFILE%')", "textures/sky.png": PNG, "tools/MapDataTool.exe": b"MZ" + "Windows".encode("utf-16-le")}
BAD = {
    "a name nobody wrote down": ("worker/deep/thing.bin", b"x"), "a scene": ("textures/sky.blend", b"BLENDER"), "a sound": ("textures/shot.wav", b"RIFF"),
    "a SteamID": ("worker/run.py", ID.encode()), "one in two-byte letters": ("tools/MapDataTool.exe", b"\1" + ID.encode("utf-16-le")),
    "a user's folder": ("folder/run.cmd", rb"C:\Users\someone\x"), "one in a program": ("tools/MapDataTool.exe", "C:\\Users\\someone\\x".encode("utf-16-le")),
    "one as Python writes it": ("worker/run.py", rb"'C:\\Users\\someone'"), "one with slashes": ("worker/run.py", b"d:/users/someone/x"),
    "a Mac's": ("worker/run.py", b"/Users/someone/x"), "a home address": ("worker/run.py", b"192.168.1.20"), "a tailnet's": ("worker/run.py", b"100.101.2.3"),
    "its name": ("worker/run.py", b"pc.tail1234.ts.net"), "a mail address": ("worker/run.py", b"some.one@mail.com"), "a demo": ("presets/mood/x.json", b'"match-1.dem"'),
    "a private word": ("worker/run.py", b"on MY-PC there"), "a player": ("worker/run.py", "ÜberSpieler".encode()),
    "a picture with a note": ("textures/sky.png", PNG[:33] + chunk(b"tEXt", b"Comment\0hi") + PNG[33:]), "more behind a picture": ("textures/sky.png", PNG + b"more"), "a file of the game under another name": ("presets/mood/x.json", b"\x34\x12\xaa\x55\2\0"),
    "a key": ("worker/run.py", b"AKIA" + b"A" * 16),
    "a mark nobody filled in": ("tools/README.md", b"SHA-256: @SHA@"), "where a program was built": ("tools/MapDataTool.exe", b"\0D:\\Projects\\someone\\x.pdb\0"),
    "the recorder": ("worker/run.py", b"AfxHookSource2.dll"),
}


def tried(files):
    with tempfile.TemporaryDirectory() as t:
        for name, data in files.items():
            (Path(t) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(t) / name).write_bytes(data)
        try:
            return len(public.check(Path(t), ["my-pc", "ÜberSpieler"]))
        except SystemExit:
            return None


assert tried(GOOD) == len(GOOD)
missed = [what for what, (name, data) in BAD.items() if tried({**GOOD, name: data}) is not None]
assert not missed, missed
print(f"all passed: {len(BAD)} kinds found")
