# The recording hook without network code

**Unfinished work: not part of the add-on, not in its package, not supported.**

SOURCE:MVM's CS2 hook (https://github.com/Wockstajit/SourceMVM, a fork of HLAE), built from commit
`75cbf8dd0c519b483f5dd1b5613e18252c687a5e` with the four small patches here. It records a player's
view for the Blender add-on. CS2 must always run with `-insecure`; the hook refuses to work without.

| Patch | What it does |
|---|---|
| `01-no-network.patch` | Takes every part that opens a connection out of the build |
| `02-files.patch` | Every folder the hook picks itself follows the `APPDATA` variable |
| `03-build.patch` | Finds Visual Studio's Build Tools; weather shaders and script snippets not built; no build date in the file, so builds can be compared |
| `04-recorder.patch` | Version 2: writes only below `SIGHTLINE_RECORDING_DIR`, starts no program, opens only local videos, and leaves out the osu! game, the Play page and the search for demos |

## Tested in CS2

Version 2, 25 December 2026: three starts in a row, without the hook, with it, and without it again.

- **Files, connections, open ports (UDP too), programs:** no difference between the starts. Which names were
  looked up isn't known; Windows shows that only to an administrator. The starts without the hook had no HLAE
  either.
- **`hook.json`** came and named the recording's folder and the hook's own five libraries. Nothing was refused.
- `%APPDATA%\HLAE`, CS2's settings and the demo were unchanged.
- **Against version 1, four views:** the same view. The camera is 0.07 to 1.5 units apart on average, because
  two starts catch a different part of a tick.
- **Several views in one start:** a second, short start recorded three of three. In the first test one view of
  five was lost. The likely reason, not seen itself: the manifest says "completed" before the demo is back
  where it was, and `render start` is refused while the demo is seeking. So whoever drives the hook has to
  ask again until the recording begins.

The tested file's SHA-256 is `66249ab788064c7d1fa01cc40aaa32d72465f1e25ebdb419f56875a1e7f18da1`. Two clean
builds in different folders gave this same file, and the same five libraries.

**Known:** a recording can list bones a model doesn't have. `DefineAsset` in `Render/RenderSceneCapture.cpp`
reads names until one looks wrong, without the model's own count, so it can read past the end. What it finds
there differs from start to start. A reader has to pass over bones it doesn't know.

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

Not the hook's own, so still there: CS2 itself connects to Steam and listens on port 29000. The Play
page, for whose workshop maps CS2 asks Steam, isn't compiled. A video decal takes only a video file on a
drive of this PC. The guard below refuses to open files on other computers. Two things pass it by, both
only with a path somebody gives by hand: a picture for a lens or a material (Windows' picture reader opens
it), and asking whether a file exists. Sightline's recording uses neither.

With the reports gone, the hook no longer catches crashes; CS2 writes its own crash file.

`Community/LeftOut.cpp` holds the few empty functions the rest of the hook still calls.

## The recording's folder

Whoever starts CS2 sets `SIGHTLINE_RECORDING_DIR` to a full path to an existing folder on a drive of this
PC (not a whole drive). Without a valid one the hook does nothing at all (no commands, no files) and
says why in CS2's console: `[sightline] The recording hook does nothing: ...`.

- **`hook.json`** appears in the folder within seconds of CS2's start: the hook's version, the folder it
  uses, and where Windows loaded the OpenEXR libraries and the Visual C++ runtime from. No file means
  the hook didn't accept the folder, or isn't in.
- **Everything the hook writes goes below the folder.** `AfxHookSource2/RecordingFolder.cpp` stands in
  front of every function by which this module and its OpenEXR libraries make, change, move or delete a
  file. It follows links, so a junction doesn't lead out. A refused file is listed in `hook-refused.txt`.
  `check.py` lists any such function in the finished files that isn't guarded; there has to be none.
  `imports.py` lists everything else a file or setting could be written with: in these files only calls on
  files that are already open, and nothing that writes the registry.
- Settings, logs and caches go to `<folder>\HLAE`. The hook finds them through `APPDATA`, which it sets to
  the folder for CS2's process. A new folder starts with the hook's default settings.
- `guard-test` tries the guard on its own, with good and bad folders (`build.bat`, `run.sh`), and loads the
  finished hook in a small program (`load.bat`, `load.sh <folder with the six files>`).

Not the hook's: CS2 writes its own files, crash files included. HLAE.exe, which starts CS2, is a separate
program with its own settings in the real `%APPDATA%\HLAE`.

**Reads:** the demo CS2 plays, CS2's own files, the hook's own folder and the recording's folder. Steam's
folder and the processor's name come from the registry. Version 1 also looked through CS2's folder for
demos at every start and read them for its demo list; that is out. Reading isn't guarded, except for
files on other computers (see above).

**Programs:** none is started, and no Explorer or browser window is opened. What needed one (making a
changed copy of a demo, FFmpeg videos, Blender, building a sky) answers that it can't be started.

## To close before anything is published

- **Pictures from another computer.** `LoadMaterialImage` (`Environment/EnvironmentMaterialImage.cpp`; lens dirt,
  iris and material pictures) opens the path it is given through Windows' picture reader, past the guard. It has
  to refuse a path to another computer, as video decals do, and so have the questions whether a file exists.
- **Bones a model doesn't have** (see "Tested in CS2"): read the model's own bone count.

## Build

Needs Windows, Visual Studio 2022 Build Tools (C++, CMake, MSBuild), Rust (stable, x64 MSVC), Git for
Windows, and .NET Framework 4.6.2's reference pack. It takes 10 to 20 minutes. Don't use SOURCE:MVM's own
`build.bat` or `build-source2.bat`: they close CS2 and HLAE.

```bash
git clone --recurse-submodules https://github.com/Wockstajit/SourceMVM.git src
git -C src checkout 75cbf8dd0c519b483f5dd1b5613e18252c687a5e
git -C src submodule update --init --recursive
for p in patches/*.patch; do git -C src apply "../$p"; done
bash build.sh . configure
bash build.sh . build
python check.py src/build/hook/AfxHookSource2/Release/AfxHookSource2.dll
```

`build.sh` takes the folder that holds `src`. While it builds, that folder is also drive `R:`, because the
compiler makes some names from the source's path and orders functions by them: the same path gives the
same file. It has to be free; `LETTER=X` uses another letter, but then the file differs.

`build.sh` downloads nothing. On a computer that has never built it, get the parts first: run
`cargo fetch --locked` in `src`, and put Corrosion, Imath, OpenEXR, libdeflate and HLAE's injector in
`src/build/hook/_deps/<name>-src` (addresses and versions are in `src/CMakeLists.txt` and
`src/Deps/release/*/CMakeLists.txt`), or configure once without `FETCHCONTENT_FULLY_DISCONNECTED` and
the proxy lines.

`check.py` lists the libraries the file uses, the network calls and web addresses in it, and compares it
with another build.

## Licences

SOURCE:MVM and HLAE are MIT. The texts for everything compiled in are in `licences`; the Rust parts are
listed in `licences/rust-crates.txt`, their texts are in `licences/rust-licences.txt` (`rust-licences.py`
writes both). As in HLAE's own hook, files from Valve's Source SDK are compiled in
(`src/Deps/release/prop`); those aren't covered by the MIT licence.

## The two demo readers

What a recording lacks and the demo has. Neither has network code of ours, and neither goes near a running CS2.

| | From | SHA-256 of the one tested |
|---|---|---|
| `BlenderSmokeDemo.exe` | SOURCE:MVM `75cbf8d`, `src/FilmmakerDemoInfoGo/blendersmoke`, unchanged: `go build ./blendersmoke` | `1b81225ba14547ba4c20d142d34fbffa817beafc105bfa81c08e011f5f583e49` |
| `extras.exe` | `tools/extras` here: `cargo build --release` | `e50365b1fbd140f0222205d4c3f249527c6acf9e10c71d820a335951cb3e6bb6` |

Their licences are in `licences/reader-licences.txt` (`reader-licences.py` writes it).
