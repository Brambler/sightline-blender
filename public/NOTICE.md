# Where the parts come from

This add-on isn't made or endorsed by Blender, Valve or the projects below. No file of CS2 is in it: maps, models and textures are read from the player's own game.

## The add-on's own code

`addon.json`, `settings.json`, `presets/`, `folder/`, `worker/`, `pov/` and `sightline-blender.exe` are copyright (c) 2026 Brambler, under the MIT licence in `LICENSE`.

**The Python runs inside Blender,** which is under the GNU General Public License. The MIT licence allows that. You may also use, change and pass on this Python (`worker/`, `pov/` and what a version's `change.py` starts from) under the GNU General Public License, version 3 or, at your option, any later version: `licences/GPL-3.0.txt`. It is here as readable source. `sightline-blender.exe` and `tools/MapDataTool.exe` are programs of their own; they don't contain or load any part of Blender.

`textures/` holds pictures made with an image generator for this add-on, under the same MIT licence. None was made from a picture of CS2.

## Parts by others

| Part | From | Licence |
|---|---|---|
| `sourcemvm/` | [SOURCE:MVM](https://github.com/Wockstajit/SourceMVM), copyright 2021 advancedfx.org and 2026 Wockstajit. Changed for this add-on; `sourcemvm/README.md` lists the changes | MIT, `sourcemvm/LICENSE` |
| Shading and geometry in `sourcemvm/`, `pov/map_fixes.py` and `worker/sightline_blender/eyes.py` that follow Source 2 Viewer | [ValveResourceFormat](https://github.com/ValveResourceFormat/ValveResourceFormat), copyright 2015 ValveResourceFormat Contributors | MIT, `tools/licences/ValveResourceFormat.txt` |
| `tools/MapDataTool.exe` | SOURCE:MVM, as above, with code ported from ValveResourceFormat. Changed for this add-on: `tools/README.md` says how | MIT, `tools/licences/` |
| Built into `MapDataTool.exe` | lz4 (BSD 2-Clause), zstd (BSD 3-Clause), meshoptimizer (MIT), bcdec (MIT or public domain) | `tools/licences/` |
| Built into `sightline-blender.exe` | serde_json, serde_core, itoa, memchr, zmij, windows-sys, windows-link | MIT, `licences/Rust-libraries.txt` |
| Built into `sightline-blender.exe` | Rust's standard library | MIT or Apache 2.0 and those of its parts, `licences/Rust-standard-library.html`, `licences/Apache-2.0.txt` |

Both programs also contain Microsoft's Visual C++ runtime, as Visual Studio builds it in.

## Not in here

Blender, Source2Viewer-CLI and CS2 are the player's own and are only started or read.
