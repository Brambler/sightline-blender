# The add-on: Render in Blender

A Sightline renderer add-on. Its program is the only thing Sightline starts, and the contract between the two is Sightline's `docs/addons.md`. The program finds Blender, starts `worker/run.py` in it, passes on what it says and writes no picture itself. Everything about pictures happens in the worker, so a render folder can be changed and drawn again without Sightline.

| Part | What it does |
|---|---|
| `addon.json` | What Sightline reads: name, version, the program, the shots it takes, its buttons |
| `../program/` | The program (Rust): `setup`, `render run`, `render action`. One file, no installer |
| `worker.json` | What only the worker needs: the Blender versions it runs in, its own version |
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

`python tools/package.py <new folder> [--zip]` builds the program and puts the package together.

The program ends its Blender with itself: `--factory-startup` and `--disable-autoexec` on every start in the background, and the worker watches the program (`with_its_program`), because the Microsoft Store's Blender steps out of Windows' job objects. `python tests/program_test.py <package> <render folder with an imported map> <new folder> [--window]` checks the whole contract in about 40 seconds.

What the worker starts, such as a map's converter, ends with it too (`keep_together`, `tests/together_test.py`).

**Disk space:** a map's first import writes 9 to 11 GB of converted files to the add-on's cache folder and up to 2 GB to the render folder. It isn't started without that and 2 GB more (`files.room`), and stops when a drive has less than 1 GB left. The cache is kept under 12 GB, oldest out first, and Settings > Add-ons shows its size with a Clear button.

Tests, in Blender, with a made-up shot and no game files:

```
blender --background --factory-startup --python tests/in_blender.py -- <empty folder> <log file>
```
