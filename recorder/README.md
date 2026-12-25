# The recording hook without network code

SOURCE:MVM's CS2 hook (https://github.com/Wockstajit/SourceMVM, a fork of HLAE), built from commit
`75cbf8dd0c519b483f5dd1b5613e18252c687a5e` with the three small patches here. It records a player's
view for the Blender add-on. CS2 must always run with `-insecure`; the hook refuses to work without.

| Patch | What it does |
|---|---|
| `01-no-network.patch` | Takes every part that opens a connection out of the build |
| `02-files.patch` | Every folder the hook picks itself follows the `APPDATA` variable |
| `03-build.patch` | Finds Visual Studio's Build Tools; weather shaders and script snippets not built; no build date in the file, so builds can be compared |

The built files are not in this repository, and publishing them hasn't been approved.

**Tried in CS2** on 25 December 2026, five player views in one launch, with `APPDATA` pointing at the
recording's folder. Compared with the unchanged hook: the same picture, models and shots; the camera's
median difference is 0.003 units and 0.005 degrees. No TCP connection beyond this PC was seen (looked
every 0.7 s; UDP and very short connections weren't watched). The real `%APPDATA%\HLAE` didn't change.
Three files in CS2's folder got a new time; that looks like CS2's own doing, but wasn't compared with a
start without the hook.

**Built twice** on one PC, in two folders. The five smaller files are the same byte for byte.
`AfxHookSource2.dll` has the same size, and 11,268 of its 26.6 million bytes differ: the compiler makes
some names from the source folder's path and orders functions by them. The compiled parts hold the same
functions and data, compared one by one. Built in the same folder path, that cause is gone; version 2's
script always uses one path. The tested file's SHA-256 is
`f1bd58b564dd4acb7a19a27c856a4a638aae8f194a09feaa89d08ba458cd8ae4`.

**Known:** at every start the hook looks through CS2's folder for demos and reads them for its demo list.
Version 2 leaves that out.

## Connections: what was there

| In the source | What it did | When | Now |
|---|---|---|---|
| `Community/HcTrackerFeed.cpp`, two calls in `CommunityHud.cpp` | list of contests from hctracker.com | by itself, at the main menu | not compiled |
| `Community/CommunityJs.h` | logo picture from raw.githubusercontent.com | by itself, when its own copy is missing | not compiled |
| `Community/BugReportSend.cpp` | sends bug and crash reports to Discord | only on Send, and the address is empty in the source | not compiled |
| `Community/BugReport.cpp`, `CrashReport.cpp` | write the reports; read Windows' event log and the Steam name | crash handling by itself | not compiled |
| `Platform/HttpRequest.cpp` | the WinHTTP code the three above use | | not compiled |
| `Platform/LocalImageServer.cpp` | a picture server on 127.0.0.1, random port | osu game, alternative environment, converted demos | not compiled |
| `Lib/afx_hook_source2/src/lib.rs`, `mirv.connect_async` | a web-socket client for scripts, to any address | only if a script calls it | removed, with 32 crates |
| `Platform/ShellOpen.cpp`, `OpenUrlAsync` | opens web pages in the browser | on a click | empty |
| `main.cpp`, `-afxFixNetCon` | starts Windows' socket library (opens nothing) | with that launch option | removed |

No update check was found: the "What's new" window reads a file on this PC. `AfxHookSource2/Deadlock`
has a listener too, but it belongs to another program and isn't in this build.

Not the hook's own, so still there: CS2 itself connects to Steam and listens on port 29000; the hook's
Play page asks CS2 for its list of workshop maps. A video decal is opened through Windows' media
library by the path the user types, which would also take a web address.

With the reports gone, the hook no longer catches crashes; CS2 writes its own crash file.

`Community/LeftOut.cpp` holds the few empty functions the rest of the hook still calls.

## Files

Start CS2 with `APPDATA` pointing at the recording's folder: settings, logs and caches go to
`<that folder>\HLAE`. Without the variable the hook uses the real `%APPDATA%\HLAE`. A new folder starts
with the hook's default settings.

- Asked Windows, now read `APPDATA` first: `hlaeFolder.cpp`, `World/SkyboxLibrary.cpp` (two places).
- `SchemaSystem.cpp` wrote `%TEMP%\hlae_schema_econ.txt` at every start: removed.
- `RenderHdrCapture.cpp`: a picture without a path went to `%TEMP%`; now beside the other files.
- `RenderBlender.cpp`: its cache and output went to `%LOCALAPPDATA%` and Documents; now beside the other
  files. Used only by its own Blender command.
- `BugReport.cpp`: used the user's folder name only to blank it out. Not compiled now.

Left as it is, because only a command or a click does it: files saved where the user says, and the
tools that make a changed copy of a demo (they need helper programs that aren't shipped). The osu game
looks for an installed osu!. HLAE.exe, which starts CS2, is a separate program with its own settings
in the real `%APPDATA%\HLAE`.

## Build

Needs Windows, Visual Studio 2022 Build Tools (C++, CMake, MSBuild), Rust (stable, x64 MSVC), Git for
Windows, and .NET Framework 4.6.2's reference pack. It takes 10 to 20 minutes. Don't use SOURCE:MVM's own
`build.bat` or `build-source2.bat`: they close CS2 and HLAE.

```bash
git clone --recurse-submodules https://github.com/Wockstajit/SourceMVM.git src
git -C src checkout 75cbf8dd0c519b483f5dd1b5613e18252c687a5e
git -C src submodule update --init --recursive
for p in patches/*.patch; do git -C src apply "../$p"; done
bash build.sh src configure
bash build.sh src build
python check.py src/build/hook/AfxHookSource2/Release/AfxHookSource2.dll
```

`build.sh` downloads nothing. On a computer that has never built it, get the parts first: run
`cargo fetch --locked` in `src`, and put Corrosion, Imath, OpenEXR, libdeflate and HLAE's injector in
`src/build/hook/_deps/<name>-src` (addresses and versions are in `src/CMakeLists.txt` and
`src/Deps/release/*/CMakeLists.txt`), or configure once without `FETCHCONTENT_FULLY_DISCONNECTED` and
the proxy lines.

`check.py` lists the libraries the file uses, the network calls and web addresses in it, and compares it
with another build.

## Licences

SOURCE:MVM and HLAE are MIT. The texts for everything compiled in are in `licences`; the Rust parts are
listed in `licences/rust-crates.txt`, their texts are in `licences/rust-licences.txt`. As in HLAE's own hook, files from Valve's Source SDK are compiled in
(`src/Deps/release/prop`); those aren't covered by the MIT licence.
