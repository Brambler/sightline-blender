#!/bin/bash
# blrun.sh <script> <timeout> args...: run Blender on proof.blend under the memory watchdog
s=$1; t=$2; shift 2; WM=$(cygpath -m "$PWD")
python scripts/watch.py 11 2.5 $t -- "$(cygpath -m "$LOCALAPPDATA/Microsoft/WindowsApps/blender-launcher.exe")" --background --factory-startup "$WM/${BLEND:-proof.blend}" --python "$WM/scripts/$s" -- "$WM" "$@"
