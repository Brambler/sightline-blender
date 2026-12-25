#!/bin/bash
# Builds the recording hook from SOURCE:MVM 75cbf8d with the patches in this folder. See README.md.
#   build.sh <folder that holds src> configure|build
# Downloads nothing: what CMake, cargo and NuGet need has to be there already, and the proxy below
# makes any attempt fail. Doesn't start, stop or install anything. (SOURCE:MVM's own build.bat and
# build-source2.bat close CS2 and HLAE first: don't use those.)
set -e
w() { cygpath -w "$1"; }
real=$(cd "$1" && pwd -W); [ -d "$real/src" ] || { echo "no src in $real"; exit 2; }
# The compiler makes some names from the source's path, and orders functions by them. So the source is
# always at R:\src while building, whatever folder it is in: a drive letter for this folder, taken away
# at the end. LETTER=X uses another one, which gives a file with a few functions in another order.
L=${LETTER:-R}; if [ -e "/${L,,}" ] || [ -e "$L:/" ]; then echo "drive $L: is in use"; exit 3; fi
MSYS2_ARG_CONV_EXCL='*' subst "$L:" "$(w "$real")"; trap 'MSYS2_ARG_CONV_EXCL="*" subst "$L:" /d' EXIT
src="$L:/src"; out="$src/build/hook"
export HTTP_PROXY=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 ALL_PROXY=http://127.0.0.1:9
export CARGO_NET_OFFLINE=true GIT_TERMINAL_PROMPT=0
cargo_home=$(w "${CARGO_HOME:-$HOME/.cargo}"); rustup_home=$(w "${RUSTUP_HOME:-$HOME/.rustup}")
# No folder names of this computer in the file, and the same bytes from the same source.
export RUSTFLAGS="--remap-path-prefix=$cargo_home=cargo --remap-path-prefix=$rustup_home=rustup --remap-path-prefix=$(w "$real/src")=src --remap-path-prefix=$L:\\src=src"
vs=$("/c/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe" -latest -products '*' -version '[17.0,18.0)' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath | tr -d '\r')
cmake="$vs/Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe"
# The small shader tool wants .NET Framework 4.6.2's reference files. Without that pack, the ones
# from the NuGet package for 4.7.1 do.
net="$(cygpath -m "$HOME")/.nuget/packages/microsoft.netframework.referenceassemblies.net471/1.0.3/build/.NETFramework/v4.7.1"
if [ ! -d "/c/Program Files (x86)/Reference Assemblies/Microsoft/Framework/.NETFramework/v4.6.2" ] && [ -d "$net" ]; then export FrameworkPathOverride="$net"; fi
case $2 in
configure)
  export CXXFLAGS="-Brepro -experimental:deterministic -pathmap:$L:\\src=src" CFLAGS="-Brepro -experimental:deterministic -pathmap:$L:\\src=src"
  export LDFLAGS="-Brepro -PDBALTPATH:AfxHookSource2.pdb"
  "$cmake" -S "$src" -B "$out" -G "Visual Studio 17 2022" -A x64 -T v143 \
    -DCMAKE_BUILD_TYPE=Release -DAFX_SOURCE2_ONLY=TRUE -DAFX_RUST_CARGO_LOCKED=TRUE \
    -DFETCHCONTENT_FULLY_DISCONNECTED=ON -DGO_EXECUTABLE=GO_EXECUTABLE-NOTFOUND ;;
build)
  "$cmake" --build "$out" --config Release --target AfxHookSource2 --parallel "${JOBS:-12}" ;;
esac
