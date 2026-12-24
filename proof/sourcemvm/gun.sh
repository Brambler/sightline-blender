#!/bin/bash
# gun.sh <out> <samples> <first> <last> [keep]
cd "$(dirname "$0")/.."; W=$(cygpath -m "$PWD")
python -u scripts/watch.py 6 1.8 1500 -- "$(cygpath -m "$LOCALAPPDATA/Microsoft/WindowsApps/blender-launcher.exe")" --background --factory-startup "$W/smvm/bl/${BLEND:-baked}.blend" --python "$W/smvm/logrun.py" -- "$W/smvm/bl/$1-$3.log" "$W/smvm/bl_gun.py" "$W/smvm/bl/$1" $2 ${PC:-50} $3 $4 "${@:5}"
grep "STEADY\|LIGHT\|LOGRUN\|Error\|RENDERED" "smvm/bl/$1-$3.log" | grep -v HIP
