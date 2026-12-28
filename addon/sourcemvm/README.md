# The map importer

`Python/blender` is a copy of the Blender importer from SOURCE:MVM, a fork of HLAE (advancedfx), under the MIT licence in `LICENSE`. `third_party/map_library` keeps its own licence beside it. Nothing else of SOURCE:MVM is here.

Changed by Sightline:

- `blender_take_images.py` is new. An image's colour space and alpha mode are only set when they differ from what they are; setting them again made Blender re-read the image and search every material, which took most of a big map's import. The lines that set them call `set_space` and `set_alpha` instead.
- `batch_world_geometry` in `blender_take.py` removes the pieces it joined all at once instead of one by one, for the same reason.
- `authored` in `blender_take_stationary.py` reads numbers a map writes as text (`"2"`, quotes included). They didn't parse, and every light sample of newer maps was dropped, which left players and props lit from the ground. The importer says so when it finds none.
- `blender_take_sketch.py` is new, and `blender_take_layers.py` uses it. Each paint-blended material used to get its own copy of about 340 nodes (190,000 on one map, over half of the scene file). The formulas are now written down first, and materials with the same pattern share one group and pass their own numbers in. The results are identical.
- `blender_take_parallax.py` is new: three-layer glass (`csgo_simple_3layer_parallax.vfx`) shows all its layers instead of only the inner one, which made windows glow white.
- `blender_take_rays.py` is new, and `blender_take_lightmaps.py` uses it. Decals and props take their light from the surface beside them, found with short rays. Blender's own test tries every object of the map for each ray; this one keeps the objects' boxes and asks only the few nearby. On a map of 8,600 objects the step went from over 26 minutes to under one. For each decal it first keeps only what is near it (`NearRays.around`), with the same faces hit.
- `LightmapLayout` in `blender_take_lightmaps.py` finds the stored light of more triangles: it looks for the light's UV layer beyond the second one, and by position where rounding gave two equal triangles different keys. They were black before.
- `blender_take_hlsl.py` is new, and `blender_take_skins.py` uses it. Source 2 Viewer prints some paint shaders as HLSL and the others as GLSL; only GLSL could be read, and a skin that used one kept the weapon's plain paint. `1.0.xxx`, a number spread over a vector, works too.
- `evaluate_shader` in `blender_take_skins.py` paints its strips of 128 rows in pieces, up to four side by side, as many as the free memory and the cores allow (`pieces_at_once`), and `sample` reads textures about twice as fast. The picture is the same to the last bit.
- Players, their guns and the other moving models are lit from the ground below them only where the map's light probes don't reach (`ready_models_for_light`, `missed`). The ground was looked up for every model in every frame first, a minute on a big map, and the probes then replaced it.
- What the converter makes under the game's own long names goes to a short folder first (`room` and `put` in `sightline_blender/short.py`): Blender opens no path of more than 259 characters.
- `MapDataTool.exe` is started inside its output folder and gets only a file's name: it quits when that folder has letters outside Windows' own language (`convert_baked_lighting`).
- `images_beside` in `blender_take.py` finds a saved map's pictures next to it when its folder was moved or copied.

`MapDataTool.exe` (baked light and grass) is in `../tools`. Without it the import goes on with less.
