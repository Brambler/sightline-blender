# {name}

A Counter-Strike 2 camera shot ({map}, {frames} frames at {fps} fps, {width}x{height}), rendered in Blender by Sightline.
This folder holds everything needed to change it and render it again. Nothing outside it is needed except Blender {blender}.

## The rules

1. **Never change anything in `shot/`, `base/` or a version that already has frames.** Make a new version instead. `check` finds out if something was changed.
2. Every look is a numbered version. A version is just `settings.json` (values) and, if needed, `change.py` (code). The scene and the pictures are made from those two.
3. **Look at the pictures before you say it's done.** Preview first: it says how long the whole render will take, from half an hour for a draft to many hours at full quality.
4. The `.blend` files and textures hold Valve's game files. Don't publish them. The rendered pictures and video are fine.

## Change it, step by step

On Windows run `tools\run.cmd`, elsewhere `sh tools/run.sh`. Each command waits until it's finished and prints one line saying what happened.

```
tools\run.cmd new --from {latest} --name "Red dawn" --by "your name" --note "what you wanted"
```

makes `versions/NNN-red-dawn/` with a copy of version {latest}'s settings and a `change.py` to write in. Edit `settings.json` there (every setting is listed below). For anything the settings can't do, write Blender Python in `change.py`; its first lines say what you're given.

```
tools\run.cmd preview NNN                    four quick frames, kills first: look at versions/NNN-.../preview/sheet.png
tools\run.cmd preview NNN --frames 60,81     the frames you pick, with commas and ranges as you like
tools\run.cmd preview NNN --frames 40-70     a short moving clip: versions/NNN-.../preview/clip.mp4
tools\run.cmd measure NNN --change find.py   run a script on the scene, rendering nothing: to print where walls are
tools\run.cmd render NNN                     every frame and clip.mp4; goes on where it stopped
tools\run.cmd check                          whether the shot, the base and finished frames are as they were made
```

`preview`, `measure` and `render` first build the version's scene when it has none yet, or when its settings or code changed. That takes from seconds to a minute.
Sightline itself never runs a `change.py`: after changing one, run `preview` here before pressing Finish there.

Each preview replaces the one before it: copy `preview/` if you want to compare. A clip is made from eight frames in a row or more; the sheet shows the first twelve.

A preview is drawn at half the version's own size with at most 16 samples, so a draft's preview is small. To judge fine things such as snow or rain, set `quality.scale` to 200 while previewing a draft, and back before the render.

Change `settings.json` or `change.py` and preview again as often as you like. Previews don't count, but once `render` has drawn a frame the version is fixed: to change it more, make a new one from it. The same goes for a version whose `scene.blend` was changed by hand: other settings can't be put on that.

Nothing that was changed by hand is written over or deleted. Where the renderer needs the place, it moves the file or folder aside, as `scene-kept-1.blend` or `base-kept-1`, and says so at the end. `.made` lists what the renderer itself wrote, so leave that file alone.

Before you give this folder to somebody: a scene you saved in Blender yourself notes where it was saved, and with that your user name on this computer. The scenes the renderer makes, and those it packs for another computer, don't.

A look can be kept for other shots, but only in Sightline: "Save this look…" on the version's card. It keeps the version's settings, its sky, its sun and its picture finish. The sun and sky keep their place beside the way the camera looks. Lamps and objects placed in one spot, and surfaces changed by `change.py`, stay behind: they belong to this shot.

A look is three choices that go together freely, one of each kind. {presets}.

Shortcuts for `new`: `--preset night --preset film` swaps the mood and the camera style and keeps the rest, `--quality draft` ({qualities}), `--set light.height=10` sets one value (repeat it for more).

If something fails, the reason is in the printed line and the details are at the end of `log.txt`.
To stop a running job, create an empty file called `cancel` here. `render` goes on where it stopped.
`progress.json` says what a running job is doing: its step, the frame, and about how many seconds are left. If it doesn't change for several minutes, look at the end of `log.txt`.
A render needs 6 to 10 GB of free memory, a player view the most; so does a preview. It stops by itself when the computer runs out; close something and run `render` again.

## What is where

| | |
|---|---|
| `shot/shot.json` | What happens: length, players, kills, smokes and grenades, by frame |
| `shot/camera.csv` | The camera on every frame |
| `shot/players.json` | Every player on every frame |
| `base/scene.blend` | The map, players and camera before any look |
| `versions/` | Numbers may have gaps where a version was deleted |
| `versions/NNN-name/settings.json` | This version's values |
| `versions/NNN-name/change.py` | This version's own code, if it has any |
| `versions/NNN-name/scene.blend` | The finished scene, made from the two above |
| `versions/NNN-name/frames/`, `clip.mp4`, `sheet.png` | The result |
| `versions/NNN-name/receipt.json` | What it was rendered with, how long it took |
| `tools/` | The renderer and the list of settings |

Positions in `shot/` are CS2's: inches, x and y flat, z up. Blender's scene is in metres and turned: `tools.place(xyz)` in `change.py` converts.
Players are numbered and have no names. {moves}

## Settings

Written `group.setting`. A value left out of `settings.json` is its default.

{settings}
