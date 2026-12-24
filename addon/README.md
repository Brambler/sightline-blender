# The add-on: Render in Blender

What Sightline starts when someone presses *Render in Blender*. Sightline writes a shot down (`shot/` in the render folder), starts Blender with `worker/run.py` and follows `progress.json`. Everything else happens here, so a render folder can be changed and drawn again without Sightline.

| Part | What it does |
|---|---|
| `addon.json` | Name, version, which shot files it reads, the Blender it needs |
| `settings.json` | Every setting. Sightline draws its panel from this file |
| `presets/` | Moods, camera styles and materials |
| `worker/` | The program: imports the map, applies a look, draws, makes the video, packs jobs for other computers (`docs/job-folder.md`) |
| `pov/` | Builds a player's view from a CS2 recording. A copy of files in `proof/sourcemvm`; change them there and copy them again |
| `sourcemvm/` | SOURCE:MVM's map importer with our changes named, MIT |
| `tools/` | `MapDataTool.exe`, MIT |
| `textures/` | Painted skies and surface pictures, made with an image generator for this add-on. None come from CS2 |
| `folder/` | The guide (`START_HERE.md`) and scripts copied into each render folder |

`local.json` beside `addon.json` says where things are on one PC (`map_data_tool`, `cache`, and for POV shots `recorder`, `smoke_reader`, `bullet_reader`). It is never committed.

**Not here:** the recorder POV shots need inside CS2 (SOURCE:MVM's hook). Without it Sightline offers camera paths only.

Tests, in Blender, with a made-up shot and no game files:

```
blender --background --factory-startup --python tests/in_blender.py -- <empty folder> <log file>
```
