#!/bin/bash
# anim.sh <blend> <out> <samples> <percent> <first> <last> [cap GiB] [timeout]
cd "$(dirname "$0")/.."; W=$(cygpath -m "$PWD")
python -u scripts/watch.py ${7:-9.5} 3 ${8:-300} -- "$(cygpath -m "$LOCALAPPDATA/Microsoft/WindowsApps/blender-launcher.exe")" --background --factory-startup "$W/smvm/bl/$1.blend" --python "$W/smvm/logrun.py" -- "$W/smvm/bl/$2-$5.log" "$W/smvm/bl_world.py" "$W/smvm/bl/$2" $3 $4 $5 $6
grep "STEADY\|LOGRUN\|Error\|RENDERED" "smvm/bl/$2-$5.log" | tail -8
