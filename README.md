# sightline-blender

A CS2 player's view, from a [Sightline](https://github.com/Brambler/sightline) recording, in Blender: the map re-rendered through the player's own camera, with CS2's gun, hands, crosshair and kill feed back on top.

**Status:** a working proof on one 4-second clip (243 frames, 1080p60). There is no add-on yet. [docs/findings.md](docs/findings.md) has what was measured, what doesn't work, and what the 3D gun ([proof/sourcemvm](proof/sourcemvm)) can do. The owner chose the 3D gun, built on SourceMVM, for the first version.

Finished edits made from flat layers (space, toy bricks, Paper recoil) are in [edits](edits/README.md), with what we learned in [docs/creative-edits.md](docs/creative-edits.md).

## How the proof works

1. Sightline records a POV shot in CS2 with the extra commands in [proof/layer-commands.cfg](proof/layer-commands.cfg). HLAE writes the gun, players, particles, HUD and depth as separate videos, and Sightline logs the camera for every frame.
2. Source2Viewer-CLI exports the map with textures.
3. Blender imports the map, plays the logged camera back and renders the restyled map.
4. The layers go back over the render.

## Running it

The scripts in `proof/scripts` are the proof as it was run: written for one clip, with its frame count, map name and player index in the code. Run them from a work folder that has a copy of `scripts/`, in this order:

| Script | Does |
|---|---|
| `export_cam.py` | Camera log to `camera.json` (run `demo_cam.py` first: it writes the demo-only camera this also exports) |
| `crop.py` | Cuts the map export down to what the clip sees |
| `build.py` | Makes `proof.blend`: map plus animated camera |
| `plain.py`, `bl_cmp.py`, `px_err.py` | Renders depth and measures it against CS2's |
| `candy.py`, `shot.py` | Restyles the map and renders the frames |
| `finish.py` | Puts CS2's layers over the frames and writes the videos |

`blrun.sh` runs a Blender script under `watch.py`, which stops it if it uses too much memory. The other scripts are the checks behind the findings. Needs Python with numpy, OpenCV and numba, FFmpeg, and Blender 5.3.

## Never commit

Valve's maps, models or textures, `.blend` files that contain them, demos, recordings, or anything with player names or SteamIDs. `.gitignore` is a backstop. Copy a demo before working on it; originals are read-only.
