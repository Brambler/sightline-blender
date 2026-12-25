# Runs guardtest.exe with a good folder and with every bad one. Uses a new folder of its own.
cd "$(dirname "$0")"; T=$(cygpath -w "$PWD")\\t$$; U=$(cygpath "$T"); mkdir -p "$U"/{in,in-other,out}; echo keep > "$U/out/keep.txt"; r=0
cmd //c mklink //J "$T\\in\\junction" "$T\\out" > /dev/null
go(){ if [ "$1" = unset ]; then env -u SIGHTLINE_RECORDING_DIR ./guardtest.exe "$T\\in" "$T\\out" $2; else SIGHTLINE_RECORDING_DIR="$1" MSYS2_ENV_CONV_EXCL='*' ./guardtest.exe "$T\\in" "$T\\out" $2; fi; k=$?; echo "  [$3]"; r=$((r+k)); }
go unset no "not set"; go "$T\\nothing" no "no such folder"; go "in" no "relative"; go "$T\\out\\keep.txt" no "a file"; go 'D:\' no "a whole drive"
go '\\192.0.2.1\share' no "another computer"; go "$T\\in\\..\\in" no "with dots"; go "\\\\?\\$T\\in" no "long form"
echo "files made without a folder: $(find "$U" -type f | grep -vc keep.txt)"
go "$T\\in" ok "good"; go "${T//\\//}/in/" ok "good, forward slashes"
echo "in out: $(ls "$U/out" "$U/in-other" | tr '\n' ' ')"; cat "$U/in/hook.json" "$U/in/hook-refused.txt" | sed "s/$USERNAME/user/g"; echo "all: $r wrong"
cmd //c rmdir "$T\\in\\junction"; [ -e "$U/in/junction" ] || rm -r "$U"; exit $r
