# Creative edit scripts

The code behind the space, toy-brick and Paper recoil edits. What we learned from them is in [docs/creative-edits.md](../docs/creative-edits.md).

These are the scripts as run for one clip, with personal paths taken out. After that change, the camera, body, render, toy compositing and paper compositing steps were re-run on sample frames and matched the originals. The other steps were not re-run. Kill frames (191 and 373), the wall's position, `de_nuke` and player number 3 are in the code.

## Work folder

Never work on an original demo: copy it. Keep the work folder outside this repo. It needs:

- `scripts/`: a copy of `edits/scripts`
- `timeline.txt`: path of a **copy** of the demo's Sightline timeline cache (`.sltimeline`, format 6)
- `take.txt`: path of the recorded shot's `take` folder, made with [`recording.cfg`](recording.cfg)
- `maptex/de_nuke.gltf`: the map exported with textures by Source2Viewer-CLI

Needs Python with numpy, OpenCV, numba and psutil, FFmpeg, and Blender 5.3. Set `BLENDER` if `blender-launcher.exe` isn't on the path. Give the work folder a unique name: `watch.py` finds its own Blender by it.

## Steps

`bl.sh <blend or -> <script> <timeout s> [args]` runs a Blender script and stops it if memory runs low. Run it from Git Bash; plain `bash` from Python can start WSL instead.

| Step | Command | Makes |
|---|---|---|
| Camera | `python scripts/cam2.py` | `camera.json`, and prints the fit to the demo |
| Bodies | `python scripts/bodies.py` | `bodies.json`, for shadows |
| Map triangles | in Python: `X,I,info=geo.load()`, then save as `tris.npy`, `triI.npy`, `prims.json` | input for the crop |
| Crop | `python scripts/crop2.py` | `maptex/crop2.gltf` |
| Base scene | `bash scripts/bl.sh - build2.py 600` | `base.blend` |
| Depth check | render frames 0,191,373,489 to `chk`, then `python scripts/dcmp.py` | distance error against CS2 |
| Targets | `python scripts/plan.py`, `python scripts/corr.py` | `hit.json`, `fall.json`, `vic2.json` |

**Space:** `nebula.py`, then `space.py` (in Blender). **Toy bricks:** `toy.py` (in Blender), then `clear.py`. Then for both:

```bash
bash scripts/bl.sh toy.blend render.py 5400 fty 0-489 32
python scripts/comp.py toy fty cfty 0 489        # split into at most three ranges to run side by side
python scripts/sound.py toy 490 toy.wav
bash scripts/enc.sh cfty toy.wav bricks.mp4 00384 bricks.jpg
```

`run_all.sh` is the run that rendered toy while compositing space.

**Paper recoil:** `mattes.py`, `fold.py` (in Blender), `render.py` with 6 samples to `block`, `press.py` (composites with `print.py`), `finish.py` (push-in, sound, video; needs a `page` folder), `verify.py`.

Looking at results: `quick.py` (Blender frames), `grid.py` (finished frames), `layer_sheet.py` (CS2 layers), `sheet.py` (Paper recoil).

`facts/` prints a demo's kills, damage and shots as JSON lines. **Its output has player names and SteamIDs:** keep it in the work folder.

## Never commit

The same rules as the [main README](../README.md): no Valve files, `.blend` files, demos, recordings, frames, names or SteamIDs.
