#!/bin/bash
# import.sh <take> <in tick> <out tick> <output name> [importer options]   SOURCEMVM = folder with src/, takes/ and cache/
TAG=$1; IN=$2; OUT=$3; N=$4; shift 4; cd "$(dirname "$0")/.."; W=$(cygpath -m "$PWD"); M=$(cygpath -m "$SOURCEMVM"); G="C:/Program Files (x86)/Steam/steamapps/common/Counter-Strike Global Offensive/game/csgo"; T=$(ls -d "$M"/takes/fixed-$TAG/Blender_*)
python -u scripts/watch.py ${CAP:-12} 2 2400 -- "$(cygpath -m "$LOCALAPPDATA/Microsoft/WindowsApps/blender-launcher.exe")" --background --factory-startup --python "$W/smvm/logrun.py" -- "$W/smvm/import-$N.log" "$W/smvm/importer.py" --take "$T" --output "$W/smvm/bl/$N.blend" --gameinfo "$G/gameinfo.gi" --vrf "$(cygpath -m "$LOCALAPPDATA")/Sightline/tools/vrf-cli-21.2/Source2Viewer-CLI.exe" --cache "$M/cache" --in-tick $IN --out-tick $OUT --map-data-tool "$M/src/build/source2-release/bin/x64/MapDataTool.exe" --baked-lighting --engine cycles --max-texture 1024 "$@"
R=$?; echo "watch exit $R"; grep "EARLY\|SourceMVM:\|LOGRUN\|Error" "smvm/import-$N.log" | tail -30 | cut -c1-300
exit $R
