#!/bin/bash
# runblend.sh <blend> <script> <log> args...
cd "$(dirname "$0")/.."; W=$(cygpath -m "$PWD")
python -u scripts/watch.py ${CAP:-6} 1.8 ${T:-900} -- "$(cygpath -m "$LOCALAPPDATA/Microsoft/WindowsApps/blender-launcher.exe")" --background --factory-startup "$W/smvm/bl/$1.blend" --python "$W/smvm/logrun.py" -- "$W/smvm/bl/$3.log" "$W/smvm/$2" "${@:4}"
grep "INFO\|LIGHT\|LOGRUN\|Error" "smvm/bl/$3.log" | grep -v HIP
