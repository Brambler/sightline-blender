# Making a recording, and what a good one looks like

Measured on 15 takes from 24 December 2026, all of Nuke. Scripts are in `proof/sourcemvm/`.

## Who builds what

| Part | Owner |
|---|---|
| Button, starting CS2, playing and recording the right ticks, checking the recording, deleting it afterwards | Sightline add-on ("Render in Blender") |
| From a finished recording to a scene: gun, hands, casings, flash, smoke, fire, impacts, players | this repo, `recording.import_recording()` and `finish()` |

The add-on sets the camera, light, look and quality after that. Everything this repo adds has to be saved with the scene, so that every look, the thunderstorm included, works on it.

## Starting CS2 (`launcher-main.rs`)

- HLAE's own loader, with its `-hookDllPath` pointing at SourceMVM's `AfxHookSource2.dll`: commit `75cbf8d` plus `sourcemvm.patch`, built from source.
- The command line comes from `Cs2CommandLine` (always `-insecure`), plus `+sv_lan 1 -netconport 29010 -afxFixNetCon -afxFreeMouse`.
- `APPDATA` points at a work folder, so SourceMVM leaves nothing in the user's own.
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
- For bullet holes, blood and scorch marks: `tools/extras <demo copy> <first tick> <last tick> <out.json>`.

## Names

`scene.jsonl` holds SteamIDs, and SourceMVM's importer keeps **player names in the scene's action slots**, even after objects are renamed. `import_recording()` does **not** remove them yet. Until it does, treat its scene as holding names.

## Keep the raw recording until the scene is checked

It is about 70 MB as MP4, and everything can be rebuilt from it without opening CS2. The smoke volumes are separate files (`scene-volumes`, returned in `folders`) and must stay with the scene.
