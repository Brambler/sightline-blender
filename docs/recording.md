# Making a recording, and what a good one looks like

This is about a player's own view, which the public add-on can't render. The recorder it needs is unfinished and not in the package.

Measured on 15 takes from 24 December 2026, all of Nuke. Scripts are in `proof/sourcemvm/`.

## Who builds what

| Part | Built in |
|---|---|
| Button, starting CS2, playing and recording the right ticks, checking the recording, deleting it afterwards | Sightline add-on ("Render in Blender") |
| From a finished recording to a scene: gun, hands, casings, flash, smoke, fire, impacts, players | this repo, `recording.import_recording()` and `finish()` |

The add-on sets the camera, light, look and quality after that. Everything this repo adds has to be saved with the scene, so that every look, the thunderstorm included, works on it.

## Starting CS2 (`launcher-main.rs`)

- HLAE's own loader, with its `-hookDllPath` pointing at SourceMVM's `AfxHookSource2.dll`: commit `75cbf8d` plus `sourcemvm.patch`, built from source.
- The command line comes from `Cs2CommandLine` (always `-insecure`), plus `+sv_lan 1 -netconport 29010 -afxFixNetCon -afxFreeMouse`.
- **Back up the user's `%APPDATA%\HLAE` before the start and put it back after CS2 closes.** The hook writes to the real folder whatever `APPDATA` is set to: `filmmaker_settings.json`, `filmmaker_demo_organizer.txt`, `easter_eggs.json`, `bugreports\session.log` and `source_mvm\environment` (28 MB of lighting caches after one Nuke recording). Pointing `APPDATA` at a work folder, as our launcher does, does not stop it. Our own recordings of 24 December ran without this backup.
- Settings are saved before the start and put back after CS2 closes (`SettingsGuard`).

## Recording (`record3.py`, over the local console port)

1. `mirv_filmmaker mouse free`, then `playdemo "<copy of the demo>"`. Repeat `mirv_filmmaker demoprobe` until it says `IsPlayingDemo=1` and names a level.
2. `cl_demo_predict 0`. Without it the view runs about 5 ticks ahead and the player's whole inventory hangs in front of the camera.
3. For each take, each with `mirv_filmmaker` in front:
   `editor on`, `render open`, `render output path "<new folder>"`, `render output project Blender`, `render output format tga`, `render output fps 64`, `render pass hud none`, `render pass killfeed 0`, `render pass clear`, `render pass add beauty all`, `render camera pov`, `render range custom <first tick> <last tick>`
4. Player: `render scenedata 1 <SteamID64>`. The answer contains `scenedata=1`.
5. `render start`. To stop early: `render cancel`. When done: `quit`.

**TGA or MP4.** At start SourceMVM runs `ffmpeg -version` and gives up after 5 seconds, and then MP4 takes fail. TGA jobs skip that check; all four TGA takes completed. TGA needs far more disk space, and the importer still wants `beauty/everything.mp4`, so `record3.py` makes it from the pictures after the take.

## Ticks and frames

**Never work out a frame's tick from its number. Read it from the recording** (`tick` in `scene.jsonl`, `demo_tick` in `frames.csv`).

- The first recorded frame is not the tick that was asked for: it was between 5 ticks early and 50 ticks late.
- **The tick a frame is named by isn't always the tick it shows.** In the two recordings Sightline made the names run 55 and 53 ticks ahead; in others about 1. Bullets, fires and smoke from the demo then sit that much too late, and the clip ends before its shot does. `pov/clock.py` lays the recorded view over Sightline's `camera.csv`, measures the number for each recording and puts the names right in the working copy. A recording that fits nowhere is refused. What starts the difference isn't known.
- The first few frames stand still on one tick (3 frames at 64 fps, up to 9 at 256).
- After that it runs evenly to the end, and ticks never go back.

So ask for **at least 64 ticks before** the first frame you need, and drop everything before it. Our takes asked for 32, which was too few for some. Then check that the first tick you need is really there. SourceMVM adds its own warm-up of 64 ticks before the range.

**Frame rates:** recorded at 64, 128 and 256 fps. Imported into Blender at **64 only**; anything else is untested. Above 64 several frames share a tick, so the start is exact to a tick, not to a frame.

## Is it a good recording?

All of these, or refuse it:

- `manifest.json`: `status` is `completed` and `framesWritten` equals `framesExpected`. Its `notes` say why a take failed.
- `scene.jsonl` has one line with a `tick` per frame, and covers the first and last tick you need.
- `viewedSteamId` is the wanted player on **every** line. This is the check for "the right eyes".
- Every line has an entity with role `viewWeapon` and one with `viewArms`, unless the player is dead or holds nothing.
- `camera.json` and `beauty/everything.mp4` exist.
- `smoke-journal.json` is **not** made by the recording. SourceMVM's `BlenderSmokeDemo.exe` writes it from the demo (`journal.sh`). Without it there is no smoke or fire.
- **A fire's first patch is missing from that journal**: where the bottle broke, with the tallest flames. `tools/extras` writes every patch with its first and last tick, and which fires came from an incendiary grenade (CS2 draws those with files of their own). `pov/fire.py` uses these; without them it falls back on the journal.
- For fires, bullet holes, blood and scorch marks: `tools/extras <demo copy> <first tick> <last tick> <out.json>`.

## When Sightline made it

Since the add-on's package, Sightline records and checks, and hands the folder over with each request (`recording`, `recording_ahead`). Its side is written down in its `docs/addons.md`, "Recorder". Here:

- `sightline-blender recorder read <demo> <first> <last> <recording>` runs both readers above and writes `smoke-journal.json` and `extras.json` into the recording.
- **`status` doesn't count.** A shot that ends at the player's death ends the recording too: it says `failed`, has no `camera.json`, and its last lines can be half written. `clock.settle()` puts that right in the working copy, `clock.whole()` checks that every tick of the shot is there, and `clock.cameras()` works the camera out from `frames.csv` (the same as `camera.json` in eleven recordings: angles to 0.00001, places to 0.02 units).
- **`recording_ahead`** is how many ticks the frames are named ahead. Sightline has found it; `clock.measure()` is only for a recording that comes without.
- **Working copies stay in `<recording>/work`,** also what Blender and Python put aside for a moment (`pov.workroom`). Once the scene is saved and opened from the render folder, `progress.json` says `"recording_used": true`, and Sightline deletes the recording.
- **No scene and no recording:** `"needs_recording": true`, and Sightline asks for CS2 again.

A package with the hook is built only on request and only for this PC: `python tools/package.py <new folder> --recorder <parts>`.

## Names

`scene.jsonl` holds SteamIDs and player names, and SourceMVM's importer writes the names into the scene, action slots included. `import_recording()` replaces them in its working copy **before** the import ("Player 1", "Player 2", ...), then searches the open scene and stops if one is left (`private.py`). `search.py <scene.blend> <recording>` searches a saved file, uncompressed; it prints counts, never a name.

- **A nickname can be an ordinary word.** So `private.Check` first takes out of a text what is known to come from somewhere else, and looks for the nickname in the rest: the game's list of files, the names in the importer's own copy of this map and these models, the files in its cache, the recording's list of models and weapons, and the fixed texts in this add-on's program. A known name counts only if the nickname is a part of it.
- **What it doesn't know stops the shot.** So does a text that is the nickname and nothing else, even where the add-on wrote it: a player called "Impacts" can't have a player's view. Notes, tracks and file names are never excused, and a marker only if it is exactly the name of a weapon or an event of the recording. Names of two letters are looked for as a whole text only. Only Blender's own window layouts, and nodes named after their kind ("Math"), are left out.
- This PC's folders aren't kept: file paths are checked by file name only, and the sky's is cut down to that.
- The importer's notes on where models were copied from hold this PC's user folder (`C:\Users\...`). They are not used for drawing, and no player's name is in them.
- Scenes imported before this still hold names. Import them again.

## A folder that draws on another computer

`full_import.py` makes `scene.blend` with `textures/` and one `smoke-N/` folder per cloud, all with relative paths. The smoke is one picture **per frame**: copying only the file the scene names loses the cloud. It stops if a picture would be missing. The folder holds Valve's files.

Checked on the full AK clip on Nuke (255 frames), 24 December:

- `search.py`: 492 MB of saved scene, no player name and no SteamID. `sendable.py`: no scripts, linked files, absolute picture paths or Python drivers.
- Import, save and all: 7 minutes, 3.4 GiB at the most. The folder is 662 MB without `work/`.
- **Run `onescene.py` on the copy you send.** The importer also saves a scene called "CS2 replay reference", whose video and sound strips point at the recording outside the folder. A careful sender refuses that, and the video shows names. `sendable.py` now checks every scene and every path.
- **Never send `work/`**: it is the raw recording, SteamIDs included.
- Those times need the faster ray code from "Render in Blender" (`blender_take_rays.py` and the changed `blender_take_lightmaps.py`, passed in as `local['importer_fixes']`). SourceMVM's own asks every object for every ray, and that step ran for more than 26 minutes. Against a scene made the old way, 98.9 % of decal faces and 96.6 % of props take their light from the same place. For the others the light is nearly always equal: 3 faces and 24 props differ by more than half a stop, 0.58 at the most (`lightuv.py`, `lightuv_diff.py`, `lightuv_light.py`).

## Where things are in the scene

`Gun`: gun, hands, sleeves, muzzle flash and its lamp. `Effects`: `Casings`, `Smoke`, `Fire`, `Impacts`, beside the importer's own groups.

## Keep the raw recording until the scene is checked

It is about 70 MB as MP4, and everything can be rebuilt from it without opening CS2. The smoke volumes are separate files (`scene-volumes`, returned in `folders`) and must stay with the scene.

## Fire

`pov/fire.py` draws a molotov from CS2's own particle files: three kinds of flame on every patch and between them, the edge, and the burst when the bottle breaks. Settings are under `fire`.

- A look through a whole fire crosses hundreds of flames. Cycles draws black past `transparent_max_bounces`, so a scene with fire has 512.
- The flames are hidden from shiny surfaces, as in CS2. Left visible there, a 1080p frame took 36 seconds instead of 13.
- Not there yet: burn marks on the ground, and the teal rim of an incendiary fire is too weak.
