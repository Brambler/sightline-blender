# The 3D gun with SourceMVM

The scripts behind the 3D gun results in [docs/findings.md](../../docs/findings.md), as they were run. They expect a work folder with `scripts/watch.py` and, in `smvm/`, these files, and scratch folders `bl/` and `fx/`. `SOURCEMVM` points at a folder with the build in `src/` (commit `75cbf8d` plus `sourcemvm.patch`), recordings in `takes/capture-<take>/`, repaired copies in `takes/fixed-<take>/` and the importer's `cache/`.

| Step | Script |
|---|---|
| Find moments worth recording (reloads, weapon switches) | `clips/` |
| Start CS2 through Sightline, record takes ([how](../../docs/recording.md)) | `launcher-main.rs`, `record3.py` |
| Put every bone reading in the frame it belongs to | `fix_viewmodel2.py` |
| Read smoke and fire from a demo copy | `journal.sh` |
| Read bullets and earlier grenades from a demo copy | `tools/extras` |
| Import into Blender | `import.sh` |
| Add gun, light and effects to an imported scene | `recording.py` with `settings.py`; effects in `shots.py`, `flash_fx.py`, `hits.py`, `impacts.py`, `explosion.py`, `sun_shadows.py` (particles: `fx_sim.py`) |
| Make the video, with sound and right colours | `makevideo.py` |
| Give smoke CS2's outline, sun and colour | `smoke_shape.py` (settings under `smoke`); `smoke_shape_test.py` needs only Python, `open_sky_test.py` Blender |
| Give metal, floors and gloves the shine of the map's lamps | `lamp_shine.py` (`light.lamp_shine`); `lamp_shine_test.py` needs only Python. Metal, floor arrows, parts that glow or keep their own colour: `map_fixes.py`; `map_fixes_test.py` and `overlay_test.py` in Blender |
| Part fences and grass whose two sides lie in one place | `doubles.py`, the add-on's own file, copied (`map.doubled_cards`) |
| Take out what only Wingman or Retakes show | `absent.py` (`map.absent_parts`); test: `absent_test.py` (in Blender, 1 s). Compared with CS2 only at Nuke's garage; a map could also switch such a part on when a round starts |
| Use the map's stored light once, with the sun's shine | `stored_light.py` (switches `light.once`, `light.sun_shine`); `stored_light_test.py` checks it without a map, `lightpair.py` draws frames before and after, `passes.py` splits a frame into its kinds of light |
| Try values on one loaded scene | `vary.py` |
| Lay every frame of a burst under CS2's | `strip.py`, `starts.py` |
| Find the way other players' bullets passed, from the recording's picture | `streaks.py` (run before the import, on the `extras` file) |
| Check that every shot gets its own bullet | `line_up_test.py` |
| Check how far an opponent's streak gets in each frame | `flight_test.py` (needs only Python) |
| Check that a fence's shadow is a mesh | `sun_shadows_test.py` (in Blender, 5 s) |
| Get a scene ready for another computer | `onescene.py` (one scene, no user folder names: `userpaths.py`), `sendable.py` (refuses those names and a texture limit; `sendable_test.py`), `search.py` |
| Test one effect in an empty scene beside CS2 | `flash_test.py`, `wall_test.py`, `boom_test.py` (`FXCACHE`: a folder for the game's effect files, never committed) |
| Work out the light around the gun | `cams.py`, `skyvis.py` (on the importer's cached map), `pano.py`, `steady_light.py` |
| Render the map without the gun | `run_worlds.py` (uses `world.sh`, `bl_world.py`) |
| Render the gun, optionally another one | `gun.sh` (uses `bl_gun.py`, `custom_gun.py`): `BLEND=mp9-baked bash gun.sh <out> 64 1 398 vis=mp9 around custom=parts_mp9` |
| Check it against CS2 | `match.py`, `sheet2.py` |
| Put layers together with sound | `over.py`, `stack.py` |

`scene.jsonl` and the SteamID files the recorder reads hold names and SteamIDs. Never commit them.
