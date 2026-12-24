# Findings (23-24 December 2026)

## The proof

- **Match with CS2:** picture shift 0.33-0.40 px at six frames, against CS2's own depth layer. Median distance error 0.07-0.16 units (2-4 mm).
- **Layers:** the gun and player mattes are premultiplied. Stacked over CS2's own `world` layer they rebuild its normal frame at 35-47 dB.
  Order: background, players, view model, then `x * (particlesWhite - particlesBlack) + particlesBlack`, then the same with the HUD pair.
- **Axes:** `blender = (y, -x, z) * 0.0254`. Source FOV 90 is 106.26 degrees across at 16:9.
- **Missing over a new background:** player shadows, blood and bullet marks on walls (all in `world`), and dropped weapons (need `weaponsMatte`).
- **Flat layers can't** be relit, reskinned or hidden behind new Blender geometry. The 3D gun below can.

## Clock difference: TrueView (confirmed 24 December)

CS2's view of the watched player fitted the demo best at -2.00 ticks in four older recordings, and at +4.4 ticks in the proof clip. The same clip recorded twice in one CS2 session:

| `cl_demo_predict` | Best fit | Mean / max position error |
|---|---|---|
| on (the default when demo and game versions match) | +4.85 ticks | 0.050 / 1.2 u |
| 0 ("TrueView inactive") | -1.75 ticks | 0.009 / 0.027 u |

A second Nuke clip recorded with it off, in another thread, fits at -2.00 ticks (mean 0.003 u).

- **Record with `cl_demo_predict 0`** when anything has to line up with demo ticks.
- **Recoil isn't in the demo's view angles.** The recorded pitch equals the demo's before and after the spray, and is up to 5.6 degrees away during it. (An earlier version of this file blamed the clock for that.) So take the camera from the recording, not from the demo alone.

## A 3D gun: SourceMVM, run on the proof clip (24 December)

[SourceMVM](https://github.com/Wockstajit/SourceMVM) (MIT, built on HLAE's code), commit `75cbf8d`, built from source: its latest release, 0.4.3, predates the Blender export. HLAE's own scripts read attachment points only, not bones.

**It works.** One CS2 launch recorded the clip twice (288 frames each, 17-39 s). Its importer built a Blender scene with the map, the players, bodies and dropped weapons, and the first-person arms and AK as animated meshes.

- **Position:** with TrueView on and the arms not yet repaired, the 3D gun's outline overlapped CS2's own gun layer by 93% and 96% (intersection over union) in two firing frames.
- **Look:** with `--baked-lighting` two frames look close to CS2's own; without it the picture is darker and bluer. The radiation sign on the red container is missing either way.
- **Restyling:** swapping the AK's material for gold took a few lines.
- **Time:** 80 s to import without baked lighting, 10 min with it. A 1080p frame takes about 25 s without and 35-40 s with it (RTX 4070 Ti, 32-64 samples), and the baked version peaked at 7.9 GiB alone and over 10 GiB in another run.

**Problems, and what fixed them** (scripts in `proof/sourcemvm`):

- **Carried items in front of the camera.** With TrueView on, the player's whole inventory is recorded as attached to the arms (6 extra models a frame). With `cl_demo_predict 0` there are none.
- **Arms off the gun.** In 174 of 288 frames the arms sit up to 3.7 inches from the gun, as one rigid piece. `fix_viewmodel.py` moves them so the right hand keeps its firing position; the left hand then lands within 0.06 inches. Only tested while the AK is held: a reload or a weapon switch may need something better.
- **Bolt, trigger and magazine release off the gun** in 141 frames, by 3.4 inches. The release never moves on an AK, so its error is subtracted from the others. The bolt then travels 5.6 inches along one axis, only while firing.
- **Gun jitter.** The importer works out the gun's camera by unprojecting a rounded (float32) matrix at two points only 2 inches apart, so its zoom and sideways shift wobbled every frame: the gun's on-screen motion changed by 5.4 px a frame on average (18 at worst, 960 px wide, first 60 frames). The recording itself is smooth. `sourcemvm.patch` uses the player camera and the recorded `viewFov` instead: 0.22 px, against 0.18 in CS2 (`steady.py`). `steady_cam.py` repairs a scene imported before the fix. Stills don't show this; check consecutive frames.
- **Stray light on the gun.** With `--baked-lighting` the importer also lights the gun with 13 map highlight lights (`light_barn highlight`). The gun's scene has no walls to block them, so a speckled blue-white patch showed on the metal in many frames. `bl_gun.py` takes them out and re-renders only the gun layer (under 1 s a frame at 540p); `over.py` lays it over finished frames.
- **Gun colour jumps.** The importer lights the gun by the map's baked light on the ground under the player (`source_ground_light`), which can switch in one frame between two pieces of ground: twice in this take, about 15 levels of 255, where CS2 doesn't change. `bl_gun.py ... hold=<frame>` renders the frames around a jump with the other sample and `gun_fade.py` crossfades over 30 frames. The two jump frames are typed in by hand; an importer should find and blend them.
- **Gun position over the whole take**, after both fixes: within 1.6 px of CS2's own gun in all 255 frames (960 px wide), firing included, wobbling 1.1 px at most from one frame to the next (`steady_match.py`).
- **Importer stops on Nuke's water** (a 3-value colour for a 4-value input). `sourcemvm.patch`.
- **Slow shader bundle.** The build spent over 13 minutes on SourceMVM's own fog and sky shaders without finishing; the patch leaves them out. It also retargets two small .NET tools.
- **Not in the import as run:** smoke, muzzle flash and blood. SourceMVM documents options for smoke and effects; not tried.

**Safety:** the hook replaces HLAE's DLL, reads game memory directly and can break with any CS2 update. CS2 was started through Sightline's `Cs2CommandLine` (`-insecure`), not SourceMVM's launcher, whose `build.bat` force-closes CS2 and HLAE. Bug reports are only sent on request, and a source build has no address to send them to. `scene.jsonl` holds player names and SteamIDs.
