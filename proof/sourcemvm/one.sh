#!/bin/bash
# one.sh <blend> <out> <first> <last> [options of bl_one.py]   CAP = GiB
cd "$(dirname "$0")/.."; W=$(cygpath -m "$PWD")
python -u scripts/watch.py ${CAP:-12} 3 ${T:-1500} -- "$(cygpath -m "$LOCALAPPDATA/Microsoft/WindowsApps/blender-launcher.exe")" --background --factory-startup "$W/smvm/bl/$1.blend" --python "$W/smvm/logrun.py" -- "$W/smvm/bl/$2-$3.log" "$W/smvm/bl_one.py" "$W/smvm/bl/$2" "${@:3}"; R=$?
grep "ONE\|LIGHT\|LOGRUN\|Error\|RENDERED" "smvm/bl/$2-$3.log" | grep -v HIP | cut -c1-300 | tail -40; exit $R
