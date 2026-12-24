#!/bin/sh
# Runs the renderer on this folder. START_HERE.md, one folder up, says how.
# Set BLENDER to a blender program to choose one.
here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
blender=${BLENDER:-$(command -v blender || true)}
if [ -z "$blender" ] && [ -x /Applications/Blender.app/Contents/MacOS/Blender ]; then
    blender=/Applications/Blender.app/Contents/MacOS/Blender
fi
if [ -z "$blender" ]; then echo "Blender was not found. Install Blender 5.3, or set BLENDER to it."; exit 2; fi
if [ $# -eq 0 ]; then echo "Say what to do: new, preview, render or check. See $root/START_HERE.md"; exit 2; fi
what=$1
shift
code=0
"$blender" --background --factory-startup --disable-autoexec --python-exit-code 1 \
    --python "$here/worker/run.py" -- "$what" "$root" "$@" >/dev/null 2>&1 || code=$?
if [ "$code" -eq 5 ]; then echo "Another job is working in this folder. progress.json says how far it is."; exit 5; fi
grep -E '^ "(status|message)":' "$root/progress.json"
exit "$code"
