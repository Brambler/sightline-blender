#!/bin/bash
# bl.sh <blend or -> <script> <timeout> args... (args get W first)
b=$1; s=$2; t=$3; shift 3; W=$(cygpath -m "$PWD"); B=(); [ "$b" != - ] && B=("$W/$b")
python scripts/watch.py 11 2.5 $t -- "${BLENDER:-blender-launcher.exe}" --background --factory-startup "${B[@]}" --python "$W/scripts/$s" -- "$W" "$@"
