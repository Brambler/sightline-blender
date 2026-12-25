# What the gun needs to look like CS2's

Read from the finished AK scene and the scripts on 24 December 2026. Scripts are in `proof/sourcemvm/`. Everything here is done by `recording.finish()`.

## 1. Material

The importer builds it from the gun's own `.vmat`. One Principled BSDF:

| Input | Comes from |
|---|---|
| Base Color | colour picture (sRGB) |
| Metallic | blue channel of the metallic-roughness picture (Non-Color) |
| Roughness | green channel of the same picture |
| Normal | normal picture (Non-Color), strength 1 |
| **Emission Color**, strength 1 | the irradiance group, see 2 |
| IOR 1.5, specular level 0.5, no coat | Blender's defaults |

After it: `Source map fog`, then back faces hidden from the camera. The occlusion picture (red channel) goes **only** into the irradiance group. The gloves, arms and sleeve are built the same way.

## 2. Light samples: the part that matters most

- The soft light on the gun is **not** a Blender light. CS2 stores light samples through the map. Each sample is six colours: +X, +Y, +Z, -X, -Y, -Z in the game's axes.
- They are taken at the camera, per frame, and stored on each gun part as `source_probe_px` ... `source_probe_nz`. The group `Source probe irradiance` mixes them by the surface's direction, takes base colour, metallic and occlusion, and feeds Emission Color.
- `probe_light.apply()` puts them on an imported scene, before `one_scene.join()`. `probe_light.steady(9, 1.0)` smooths them over about 9 frames, or the gun's brightness jumps at the edges of the map's light boxes.
- An unpatched SourceMVM drops these samples on newer maps without saying so and uses the ground's colour (`source_ground_light`). The gun then turns dark or blue indoors. `sourcemvm.patch` fixes the reader.
- **No bounced light on the gun.** The samples already hold the light from the walls; with bounces it is counted twice. Either set the scene's diffuse bounces to 0 (Blender still adds one from glowing walls: use `stored_light.py` as well), or, when the map should have bounces, switch on `light.gun_apart` (`gun_bounce.py`): every surface then looks black to a diffuse ray that started within 1.2 m of the camera. Tested with 4 bounces: gun and glove measure the same as with 0. Run it last, after any new materials.
- A new light setup (dusk, storm) has to replace or scale these six colours. Otherwise the gun keeps the map's daylight whatever the lamps do. `light.gun` scales them all.

## 3. Direct light and reflections

- One Sun, from the map's `light_environment`: strength 7.54 on Nuke, which is the game's value times pi. With the gun in the map's scene, walls shade it by themselves.
- Reflections: the map's own 360-degree reflection picture (`Source cubemap`, 1024 x 512) sits in the World, for rays that hit nothing. Map surfaces near the gun reflect directly. 4 glossy bounces.
- The importer's `Stationary light highlights` lamps are for shine only: diffuse, volume and transmission are off. Cycles ignores the importer's own way of saying that.
- Muzzle flash: a separate small lamp at the muzzle, `flash_light` in `settings.py`. It lights the gun and hands only and casts no shadow. Its place comes from the gun's own effect file; strength, colour and fade were matched beside CS2 on the full map, for the AK and the MP9. In a scene with many lamps turn Cycles' light tree off, or this light is nearly lost.

## 4. Exposure and view transform

- View transform **Standard**, look None, exposure 0, gamma 1. **Not AgX**, which greys the colours.
- CS2's own exposure, tone curve and colour table run in the compositor (`Source post processing - <map>`). Exposure is 1.0 on Nuke; other maps carry their own range.
- That group must run **once**. Without it the gun looks flat; a second tone curve on top washes it out. A scene with its own grade should replace the group, not add to it.

## 5. Place and size

- `one_scene.join()` hangs the gun from the map's camera and squeezes its depth by 1.73 (a 60 degree gun lens in a 90 degree view). Every point stays on its pixel. The gun is therefore shorter than life along the view, which matters for depth of field and close lamps.
- Run `fix_viewmodel2.py` on the recording first, or the gun jitters.

## Quick test

If the gun looks wrong, check in this order: `source_probe_*` on the gun parts, no bounced light on the gun, view transform Standard, one post-processing group.
