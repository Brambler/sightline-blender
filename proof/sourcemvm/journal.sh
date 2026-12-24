#!/bin/bash
# journal.sh <demo copy> <in tick> <out tick> <take folder>   Reads the real smoke shapes and molotov cells out of a demo (no CS2 needed).
# SOURCEMVM = folder with src/. Work on a copy of the demo, never the original.
"$SOURCEMVM/src/build/source2-release/bin/x64/FilmmakerDemoInfo/BlenderSmokeDemo.exe" "$1" "$2" "$3" > "$4/smoke-journal.json"
