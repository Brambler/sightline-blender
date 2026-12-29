# MapDataTool.exe

Reads a CS2 map's baked light, grass and lamps from the player's own CS2 for the map importer. It reads the game's files and writes to the folder it is given. It has no network code and never touches a running CS2.

- **From:** [SOURCE:MVM](https://github.com/Wockstajit/SourceMVM), a fork of HLAE (advancedfx), `src/Automation/tools/map-data-tool.cpp` and `src/AfxHookSource2/Filmmaker/MapData`. Commit `75cbf8d`, with small changes: it refuses a map file whose sizes don't fit together or whose lists are nested without end, instead of reading or writing past its memory. Built here with Visual Studio 2022 (x64). It has no version number of its own.
- **SHA-256:** `f4c94653a558b82fd2200eed8feabd3d877745d46a25a5ee334da53f75a678a9`, 1,238,528 bytes.
- **Licence:** MIT (`licences/SourceMVM.txt`). Parts are ported from ValveResourceFormat (MIT). Built in: lz4, zstd, meshoptimizer and bcdec. Each has its licence in `licences/`.
- **Needs:** nothing but Windows. Microsoft's Visual C++ runtime is built in.

Without it a render still works, with less exact light.
