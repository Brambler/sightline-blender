# Render in Blender

An add-on for [Sightline](https://sightline.brambler.tools/). It renders your camera paths and follow shots of a CS2 demo in Blender, with other light, weather, lenses and materials.

## What you need

- **Blender 5.3** from [blender.org](https://www.blender.org/download/) or the Microsoft Store. Not 5.4 or newer yet. If it isn't found, choose its `blender.exe` under Settings > Add-ons.
- **CS2** and **Source2Viewer-CLI**, as Sightline shows them under Settings > Paths. The add-on reads the map from your own CS2.
- **Free memory:** about 8 GB for a map's first import and 6 GB for a render. 32 GB in the PC is comfortable.
- **Free disk space:** about 13 GB for a map's first import. Up to 12 GB of it is kept so that the next render starts sooner; Settings > Add-ons shows its size with a Clear button.
- **A graphics card.** NVIDIA is tested. AMD and Intel are used when Blender supports them, but haven't been tested. Without one the processor draws, which takes many times longer.

## What it does on your PC

- It starts Blender, Source2Viewer-CLI, its own `tools\MapDataTool.exe` and, to end a render, Windows' `taskkill`. It never starts CS2.
- It reads CS2's map and texture packages, and the player models Sightline exported. It changes nothing there.
- It writes to the render folder, to the two folders Sightline gives it, and to `%LOCALAPPDATA%\Sightline\blender-programs`, where NVIDIA's driver keeps what it prepared for OptiX. For a moment it also uses Windows' folder for temporary files.
- It has no network code and downloads nothing.
- It opens Blender scenes with their scripts switched off, and never runs code somebody wrote for a version (`change.py`) from a button in Sightline.
- Each render folder has a copy of the renderer, `tools\run.cmd`, to work in the folder by hand. It starts Windows PowerShell and Blender with that folder's own code. **Never start it in a folder from somebody you don't trust.**
- Before Sightline goes on with a render folder that wasn't made on this PC, it asks. Say yes only if you trust whoever made it: the add-on's checks catch known tricks, not all.

A render folder holds the map and its textures, which are Valve's. Share the pictures and the video, not the folder.

## Known faults

- A finished picture at 1920x1080 takes about 30 seconds on a fast card, so a shot of a few seconds takes hours. A preview shows the look within minutes.
- A map's first preparation takes from several minutes to half an hour.
- Players move by an estimate: they walk, run and crouch, but don't shoot, jump or fall, because a demo doesn't say how.
- A player's own view can't be rendered.
- On Nuke a white glass door looks different from CS2, and a floor grating shines too little.
- With OptiX, two spots on Mirage are drawn wrongly. OptiX is used for previews, and for finished pictures only if you choose it.

## Licences

`NOTICE.md` says where every part comes from and under which licence. The add-on's own code is under the MIT licence.
