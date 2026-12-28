"""Runs inside the Store's Blender: starts its Python with main.py, and closes Blender again."""
import os
import subprocess
import sys
from pathlib import Path
rest = sys.argv[sys.argv.index("--") + 1:]
subprocess.Popen([str(Path(sys.prefix) / "bin" / "python.exe"), "-I", "-B", str(Path(__file__).with_name("main.py")), *rest],
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
os._exit(0)
