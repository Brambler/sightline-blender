# load.sh <folder with the six files>: the real hook in a small program, with a good folder and without one
X=$(cygpath -w "$(cd "$1" && pwd)"); cd "$(dirname "$0")"; U=$PWD/l$$; mkdir "$U"; T=$(cygpath -w "$U")
list(){ ls -laR --time-style=full-iso "$APPDATA/HLAE" | sha256sum; ls -la --time-style=full-iso "$TEMP/hlae_schema_econ.txt"; }; a=$(list)
echo "== good folder"; SIGHTLINE_RECORDING_DIR="$T" timeout 20 ./loadtest.exe "$X\\AfxHookSource2.dll" -insecure; echo "exit $?"; find "$U" -type f | sed "s|$U|.|"; sed "s/$USERNAME/user/g" "$U/hook.json"; [ -e "$U/hook-refused.txt" ] && cat "$U/hook-refused.txt"
rm -r "$U"; mkdir "$U"; echo "== no folder"; env -u SIGHTLINE_RECORDING_DIR timeout 20 ./loadtest.exe "$X\\AfxHookSource2.dll" -insecure; echo "exit $?, files: $(find "$U" -type f | wc -l)"; rm -r "$U"
[ "$a" = "$(list)" ] && echo "the real HLAE folder and the temp file are unchanged" || echo "CHANGED outside"
