"""Runs inside the Store's Blender, like the real one: starts its Python with the client, and closes."""
import os
import subprocess
import sys
from pathlib import Path
rest = sys.argv[sys.argv.index("--") + 1:]
subprocess.Popen([str(Path(sys.prefix) / "bin" / "python.exe"), "-I", "-B", str(Path(__file__).with_name("client.py")), *rest],
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
os._exit(0)
