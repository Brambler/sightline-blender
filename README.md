# Render in Blender, an add-on for Sightline

[Sightline](https://github.com/Brambler/sightline) plans camera work on CS2 demos. This add-on renders its camera paths and follow shots in Blender, with other light, weather, lenses and materials.

## What it does

- **Looks:** twelve moods (golden hour, night, thunderstorm, snowy evening and more), five camera styles and four materials to mix. Every setting behind them can be changed, and a look you like can be saved for other shots.
- **Previews:** one shows the look within minutes and says how long the whole shot will take.
- **Everything is kept:** each version has its own scene, settings and pictures. Change a scene in Blender yourself, or let an AI assistant do it: the guide in each render folder ([START_HERE.md](addon/folder/START_HERE.md)) explains how.
- **Cancelling:** a cancelled render goes on where it stopped.

## Install it

It is installed from Sightline 0.2.0 or newer: **Settings > Add-ons**. Nothing has to be downloaded from this page.

## What it needs

- **Windows, CS2 and Source2Viewer-CLI**, as Sightline shows them under Settings > Paths. The add-on reads the map from your own CS2.
- **Blender 5.3** from [blender.org](https://www.blender.org/download/) or the Microsoft Store. Not 5.4 or newer yet.
- **Memory:** 32 GB is comfortable. A map's first import takes about 8 GB of free memory, a render about 6 GB.
- **Disk space:** about 13 GB for a map's first import.
- **A graphics card:** NVIDIA is tested. AMD and Intel are used when Blender supports them, but haven't been tested. Without one the processor draws, which takes many times longer.

## Its limits

- A finished picture at 1920x1080 takes about 30 seconds on a fast card, so a few seconds of video take hours.
- A map's first preparation takes from several minutes to half an hour.
- Players walk, run and crouch by an estimate. They don't shoot, jump or fall, because a demo doesn't hold that.
- A player's own view can't be rendered.
- On Nuke a white glass door has the wrong colour, and a floor grating shines too little. With NVIDIA's OptiX, which draws the previews, two spots on Mirage come out wrong.

What it starts, reads and writes on your PC is in [the package's own README](public/README.md). It has no network code. A render folder holds the map's textures, which are Valve's: share the pictures and the video, not the folder. Never start `run.cmd` in a render folder from somebody you don't trust.

## Build it

You need Windows, [Rust](https://rustup.rs/) with Visual Studio's C++ build tools, and Python 3.

```
python tools/package.py <new folder> --public --zip
```

This builds the program in `program/`, puts the package together in `<new folder>` and writes `<new folder>.sightline-addon.zip` beside it. `addon/tools/MapDataTool.exe` is in the repository, built from SOURCE:MVM's source with a patch; [its README](addon/tools/README.md) says how to build it yourself.

Your build won't have the released package's checksum, because build times are in it. Built again from a fresh clone on the same PC (rustc 1.99.0), 125 of 0.3.5's 126 files were the same, and `sightline-blender.exe` differed only in the time and the build number the linker writes.

The tests need Blender but no game files:

```
blender --background --factory-startup --python tests/in_blender.py -- <empty folder> <log file>
```

| Folder | Holds |
|---|---|
| `addon/` | The add-on: its settings, looks, and the Python that runs in Blender. [How it fits together](addon/README.md) |
| `program/` | The small program Sightline starts (Rust) |
| `public/` | The README, notices and licences that go into the package |
| `tools/`, `tests/` | Building the package, and the tests |
| `docs/` | [What was measured and learned](docs/findings.md), and [the proof it began with](docs/proof.md) |
| `proof/`, `edits/` | Scripts from before the add-on, kept as they were run |

**Not part of the add-on:** `recorder/` and `render-on/` are unfinished work. Neither is in the package, and neither is supported.

## Never commit

Valve's maps, models or textures, `.blend` files that contain them, demos, recordings, or anything with player names or SteamIDs. `.gitignore` is a backstop.

## Licences

The add-on's own code is under the [MIT licence](LICENSE). Its Python runs inside Blender, and may also be used under the GNU General Public License, version 3 or later. [NOTICE.md](public/NOTICE.md) lists the parts by others, SOURCE:MVM and ValveResourceFormat among them, with their licences.

This add-on isn't made or endorsed by Blender or Valve.
