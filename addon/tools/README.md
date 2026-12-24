# MapDataTool.exe

Reads a CS2 map's baked light, grass and lamps from the player's own CS2 for the map importer. It reads the game's files and writes to the folder it is given. It has no network code and never touches a running CS2.

- **From:** [SOURCE:MVM](https://github.com/Wockstajit/SourceMVM), a fork of HLAE (advancedfx), `src/Automation/tools/map-data-tool.cpp` and `src/AfxHookSource2/Filmmaker/MapData`. Commit `75cbf8d`, unchanged for this tool, built here on 2026-12-24 (Release, x64, Visual Studio). It has no version number of its own.
- **SHA-256:** `625252505e744dac7482ae8bf21eaffb310e433e9e1f485f0f8da4b93213806e`, 919,552 bytes.
- **Licence:** MIT (`licences/SourceMVM.txt`). Built in: lz4, zstd, meshoptimizer and bcdec, each with its licence in `licences/`.
- **Needs:** Microsoft's Visual C++ runtime, which CS2 installs too.

Without it a camera path still renders, with less exact light. A POV shot needs it.
