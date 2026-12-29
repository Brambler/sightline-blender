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
- **Arms and gun parts off the gun.** Every bone reading SourceMVM takes is either from the current frame or from exactly the one before (0 of 1,242 frames across three takes fit neither). Read against the wrong frame, the arms sat up to 3.7 inches off. `fix_viewmodel2.py` decides which it was and puts each reading in its own frame, so it assumes nothing about how the hands hold the gun and works through reloads and weapon switches.
  - The arms' root bone against the camera tells the two apart. While the view stands still both fit, and the hands' own movement decides.
  - Each moving part (slide, bolt, magazine, trigger) has to be decided separately: a Glock's slide can be current while its trigger is a frame old.
- **Gun jitter.** The importer works out the gun's camera by unprojecting a rounded (float32) matrix at two points only 2 inches apart, so its zoom and sideways shift wobbled every frame: the gun's on-screen motion changed by 5.4 px a frame on average (18 at worst, 960 px wide, first 60 frames). The recording itself is smooth. `sourcemvm.patch` uses the player camera and the recorded `viewFov` instead: 0.22 px, against 0.18 in CS2 (`steady.py`). `steady_cam.py` repairs a scene imported before the fix. Stills don't show this; check consecutive frames.
- **Stray light on the gun.** With `--baked-lighting` the importer also lights the gun with 13 map highlight lights (`light_barn highlight`). The gun's scene has no walls to block them, so a speckled blue-white patch showed on the metal in many frames. `bl_gun.py` takes them out and re-renders only the gun layer (under 1 s a frame at 540p); `over.py` lays it over finished frames.
- **Gun colour jumps** (now fixed generally, see [lighting](#lighting-the-gun)). The importer lights the gun by the map's baked light on the ground under the player (`source_ground_light`), which can switch in one frame between two pieces of ground: twice in this take, about 15 levels of 255, where CS2 doesn't change. `steady_light.py` reads that light's colour per frame and smooths it over time.
- **Gun position over the whole take**, after both fixes: within 1.6 px of CS2's own gun in all 255 frames (960 px wide), firing included, wobbling 1.1 px at most from one frame to the next (`steady_match.py`).
- **Importer stops on Nuke's water** (a 3-value colour for a 4-value input). `sourcemvm.patch`.
- **Slow shader bundle.** The build spent over 13 minutes on SourceMVM's own fog and sky shaders without finishing; the patch leaves them out. It also retargets two small .NET tools.
- **Not in the import as run:** smoke, muzzle flash and blood. Smoke needs [one more file from the demo](#smoke-and-fire-come-from-the-demo).

### Reloads, a second gun and other guns (24 December)

One more CS2 launch recorded two takes with `cl_demo_predict 0`: an MP9 firing, reloading, switching to a flashbang and back (398 frames, indoors), and a Scout player who switches to a Glock, fires, reloads and picks up an AK (512 frames, mostly outdoors).

Distance between the 3D gun and CS2's own, 960 px wide (`match.py`):

| | Median | 95% | Worst |
|---|---|---|---|
| MP9 firing | 0.37 | 0.61 | 0.79 |
| MP9 reload | 0.54 | 0.81 | 1.02 |
| MP9 to flashbang and back | 0.45 | 1.49 | 13.07 |
| Glock drawn from the Scout | 0.31 | 0.51 | 9.15 |
| Glock firing | 0.27 | 0.52 | 0.64 |
| Glock reload | 0.26 | 0.74 | 0.99 |

- **Field of view differs per player.** The AK and MP9 player's gun view was 60, the Scout player's 68. Always take `viewFov` from the recording. `steady_cam.py` assumes 60 and is only for scenes imported before `sourcemvm.patch`.
- **Two bad frames, not fixed:** one frame as the flashbang comes up (13 px, blend frame 234 of the MP9 take) and one as the Glock is drawn (9 px, frame 62). Both are arm readings put in the wrong frame just after a new weapon appears.
- Muzzle flash, smoke, blood and shell casings are still missing, as in the first take.

### Custom and modified guns (24 December)

**Both work, with nothing changed in the recording.** `custom_gun.py` swaps the gun's mesh for another one on the same bones. A replacement only has to sit where the original sits and say which bone each part follows (`weapon_offset`, `bolt` or `slide`, `clip` or `magazine`, `trigger`); recoil, slide, magazine and hands then come from the recording.

- Modelled from scratch: a sci-fi rifle on the AK, and a pistol on the Glock.
- CS2's own model changed: an AK with a drum magazine, suppressor, sight and new paint, and an MP9 with a clear magazine of lit rounds.
- The hands keep the original gun's grip, so a replacement needs its grip, handguard and magazine in about the same places.
- The original gun's show and hide keys must be copied to the new one, lights on it included, or it stays in view after a weapon switch.

### Lighting the gun

The importer renders the gun in a scene of its own with no map in it. Indoors nothing blocked the sun or sky, so black gloves looked like chrome; and one spot of floor lit the whole gun, which made it flat and sometimes blue.

1. `skyvis.py` traces from the gun to the sun and sky through the whole map (about 25 s a take).
2. `pano.py` renders a 64x32 all-round picture of the map from the gun's place every 12 frames (about 6 s each).
3. `steady_light.py` lights the gun with those pictures and the traced sun. Where the cut-down map has a hole in it, it uses the room's average colour.

The result is close to CS2 indoors and out. Indoors it is a little browner and the highlights on the gloves are weaker.

### What we'd do again, and what we wouldn't (24 December)

- **Check motion, not stills.** The jitter, the one-frame-late hands and the colour jumps were all invisible in single frames. `match.py` measures every frame against CS2's own picture; run it on every new take.
- **Compare with CS2's outline first, then look at light.** An outline that is off by a constant scale means the wrong field of view; off for a few frames means a late reading.
- **Render the map once and the gun separately.** The map takes 3-5 s a frame and the gun about 1-3 s, so a new gun or a lighting fix doesn't need the map again.
- **Memory decides how much runs at once.** A 960x540 map layer grows to 7 GB indoors and over 8 GB outdoors, a gun layer to 4 GB. Two outdoor map renders don't fit in 32 GB beside anything else.
- **Don't change a take while an import reads it.** Replacing `scene.jsonl` during an import cost a full import.
- **Test ray tracing through the map on bounding boxes first.** Blender's own scene-wide ray test hadn't finished after 280 s on Nuke's 8,600 objects; checking boxes first took under a minute for all three takes.
- **Keep the recordings.** They are about 70 MB each and everything else can be rebuilt from them without starting CS2.

### Smoke and fire come from the demo

The demo itself holds the shape of every smoke, tick by tick, and every burning molotov cell. SourceMVM's `BlenderSmokeDemo.exe` reads them (`journal.sh`, 8 s for three clips), and the importer turns a `smoke-journal.json` in the take folder into volumes and flames. No extra recording is needed. Its launcher does this step itself, which is why our own launches didn't have it.

**Safety:** the hook replaces HLAE's DLL, reads game memory directly and can break with any CS2 update. CS2 was started through Sightline's `Cs2CommandLine` (`-insecure`), not SourceMVM's launcher, whose `build.bat` force-closes CS2 and HLAE. Bug reports are only sent on request, and a source build has no address to send them to. `scene.jsonl` holds player names and SteamIDs.

## Gun, map and effects in one scene (24 December)

Checked on single frames of the AK and MP9 clips, beside CS2's own picture.

- **One scene works.** `one_scene.py` hangs the gun and hands from the world camera, squeezed in depth by the ratio of the two lenses (1.73 for a 60 degree gun lens in a 90 degree view). Every point stays on its pixel, and the map's light, smoke and fog reach the gun. Blender leaves the gun's own camera stale after the move, so its places are kept in `one_scene.VIEW`.
- **Smoke** comes from `smoke-journal.json`: both clouds sit where CS2 has them. The recording holds a team colour per cloud (orange-brown or blue) that CS2's picture hardly shows in daylight and plainly shows in a room (see "Smoke in a room has its team's colour"). `settings.py` drops it outdoors (`smoke.tint`).
- **Shots.** The take lists every shot, and the muzzle per frame. In CS2 at 64 fps the flash starts on the shot's frame, is brightest 1-3 frames later and gone after 5; the casing shows from frame 2 and leaves the picture after about 5 more; the player's own tracer lasts one frame, starts close to the gun and is as thin at both ends in the picture; blood grows for about 10 frames.
- **Where a bullet landed is not in the recording.** Without an `extras` file a hit goes to the player nearest the aim, and a miss to the middle of the picture. With it, the demo's own bullets are used (see below).
- **Settings.** Every effect has a switch and values in `settings.py`; a JSON file changes only what it names, and unknown names are refused.

- **Light on the gun, players and props.** CS2 stores light samples through the map (94 boxes on Nuke) and lights moving things from them. SourceMVM's importer has code for this, but newer maps write one number as text (`"2"`, quotes included), so it dropped every box without a word and used the ground below: a nearly black or blue gun indoors. `sourcemvm.patch` fixes the reader. `probe_light.py` does the same for a scene that is already imported (33-63 s, no new import); `recording.py` calls it. With the samples the gun, gloves and sleeve match CS2's colours in three indoor frames and one outdoor frame. Bounces from the walls stay off: the samples hold them already, and the importer drops walls the player never sees.
- **Map materials.** `map_fixes.py` puts back what the importer leaves out: tint masks (dark sign panels, container trim), a second texture layer (the radiation signs, which are not projected decals as first written here) and the moving masks of the cooling-tower steam, which the importer drew as plain haze.

### Impacts, blood, scorch marks, blasts and flashes from the game's own files

The recording doesn't say where a bullet landed, but the demo does: every bullet is a message with its start and direction. `tools/extras` reads them, and the grenades that left a mark up to 40 seconds earlier, from a **copy** of the demo. No names or ids go into its file. `recording.finish(..., extras=file)` does the rest.

- **`fx_sim.py`** plays the small particle files of CS2 itself (emitters, forces, fades, colour ramps), so sizes, counts and timing come from the game. **`impacts.py`** turns them into cards in Blender: sparks, dust, chips and bullet holes by the surface that was hit, scorch marks under old grenades, blood in the air, and stains on the wall behind.
- **`flash_fx.py`** plays each gun's own muzzle flash; a gun it doesn't know is looked up in its model. Every shot picks its flames and side streaks anew, as CS2 does, so single shots never match but a row of them does. The AK is matched shot by shot (four bright frames, then a sharp drop, and a wide soft glow); the MP9 frame by frame over a burst; the Glock on a few shots; other guns are only known to find their effect.
- **Not every shot flashes alike.** Of the AK clip's 17 shots, five give only a large, dim, red puff, and the rest the full yellow flame (`weak`, `weak_look`). An MP9 shot is a red or yellow puff for two frames, then pale streaks in an X for frames 1 to 3 (`streak_*`), or only a small wisp (CS2's "primary beam", from the second frame on; `near` sets its size and brightness, and it was four times too small before). Compare every frame of a burst (`strip.py`), not single good ones: ours first drew every AK shot at full strength, and single frames hid that. CS2's weak AK shot starts as a faint tan puff (`weak_first`) and is soft pink for three frames after. The AK's flame was twice CS2's area over all 17 shots (median 2,153 against 912 pixels at 960x540), so its size went from .78 to .57.
- **The flash's light on the gun and hands** starts one frame after the flame and lasts three, for the AK and the MP9 alike (`flash_light.power`). Its place comes from the gun's own effect file (`flash_fx.lamp`): at the MP9's muzzle; for the AK two units behind the muzzle, two above, and up to two to either side, new for each shot. That side decides how much of the AK glows, so strong and faint shots share one strength.
- **Cycles' light tree nearly loses that light.** Among the map's two hundred lamps it tries this one so rarely that a third of the light arrived on the glove and less than a tenth on the thumb. More watts with a weaker node helped only partly. `light.tree` is off now. At 400 samples the rest of the picture is as bright with it as without (0.06 of 255 apart), and at 32 samples a frame takes 5.5 s instead of 6.6.
- **An opponent's streak can last two frames.** CS2's rifle streak flies 20,500 units a second, 8.1 m per frame at 64 fps. The first picture shows it 10 to 15 m from the shooter, the next one from there to past the camera. So a shot from 17 m away shows twice, one from 14 m once. `hits.flight` works out the stretch for each frame (`tracer.others_*`); `flight_test.py` checks it.
- **Other players' shots.** The long bright lines in the MP9 clip are the opponent's bullets passing. `tools/extras` lists every bullet in the demo with its start, direction and possible miss. The miss itself isn't in the demo (the seed it carries doesn't reproduce it), but CS2's own picture in the recording shows the line. `streaks.py <take> <extras> <out>` turns a line about the shooter's gun in each picture, keeps the angle that got brighter for one frame, and writes the miss and the exact frame into the extras. All streaks of a clip get its most common delay: one in front of a bright duct was found a frame early. Eight of ten streaks in the MP9 clip and four in the AK clip were found, all inside the bullet's own spread; a bullet with no streak in CS2's picture gets none. For a shooter outside the picture the miss is still drawn at random. The delay `streaks.py` writes is counted from the demo's tick, so the clip's own offset must not be added again: it was, and every streak came one frame late. The check missed it because the comparison read CS2's video one frame off. Find a clip's offset by comparing whole pictures (the AK clip: 9.9 at the right one, 14.9 on either side).
- **Demo and picture are about one tick apart**, for bullets and grenades alike (three takes: 17 of 17 shots, 20 of 20 shots, and an HE blast). We first assumed 13 to 20 ticks. The shots of a burst come at an even beat, so that also seemed to fit, but each shot then used the bullet of two or three shots earlier, up to 10 degrees off, and the opponent's streaks came 18 frames late. `impacts.line_up` now tries every offset on the whole clip and takes the one whose bullets start nearest the eye. Line up a whole burst and its ends, never single shots. Where the shots can't be paired for certain (the player stands still in the middle of a burst, or most shots have no bullet) nothing is guessed: the import prints a warning and the shots go to the middle of the picture.
- **Flames fade out where they meet the ground** (`impacts.Solid`, `fire.soft`). Every flame's particle file says over how many units (`m_flFeatheringMaxDist`: 10 to 20 for ground flames, 3 for the edge, 20 to 60 for the bottle's burst), and without it each flame ended in a hard line. Blender's Raycast shader node isn't used, because it also stops at the flames behind: two cards gave 0.133 where 0.2 was right. Instead each card near the ground is a grid of up to 4 by 4, and every corner holds how much room is behind it, also below 0 under the ground, so that it is right between corners too. A finer grid (8 by 8, one value per face corner) took 1.6 GB for the AK clip and got the import stopped; this one takes 190 MB and about a minute. Walls and ground only, not players. `fire_ground_test.py` checks it.
- **A burst's flames never sink into the ground** (`fx_sim.Burst.keep`). Their files have a `C_OP_WorldTraceConstraint` with `m_flRadiusScale`: CS2 keeps a particle's middle that many of its own radii off the ground, 1 unless the file says otherwise, 2 for the sprays. We only stopped the middle itself, so half of every two metre card was underground and it ended in a straight line; fading couldn't hide that, because these cards are up to 48 times brighter than white. The 1 is our reading, and it matches the recording (frames 1, 36, 40 and 70). Sparks and chips from bullets are left as they were.
- **A burst cools** (`fire.cooling`, `fire.cools`, `fire.gone`). In the recording the fireball is white-hot for .45 s, yellow at .5, black smoke at .67 and nearly gone at .9. Read as they are, the files leave some cards at full light for up to 1.5 s, and those hung in the air as a white cloud. The times are measured from two bursts in one recording, not read from a file. CS2's cloud is still wider than ours, and one flame in the middle of its fire stands taller.
- **The glow round a fire lies over the ground** (`impacts.drape`). It stands in for CS2's bloom, which the ground doesn't cut.
- **`explosion.py`** draws an HE blast: dark smoke with fire in its cracks.
- **`sun_shadows.py`**: the thin lines on Nuke's ground are **shadows of cables overhead**, not rails as first written here. The importer took sun shadows from the baked light only, which is too coarse for them. Now the map's own meshes block the sun, and the bake is only a rough guide. A fence is a flat card with a picture of the mesh, so for the materials named in `sun_shadows.cutouts` the ray looks up the spot it struck and, through a hole, goes on, up to four times (`through`). It may go on **only through a fence**: past the sky's own cards it met the far scenery, and every sunlit wall went dark, which the small test had not shown. Checked on the full map against CS2 (AK frames 1, 230 and 250): the fence's posts and mesh now show on the wall and the ground; the mesh is a little sharper than CS2's.
- **`absent.py`**: a map file also holds the walls, doors and props of CS2's other modes (Wingman, Retakes), marked `StartDisabled`; a script switches them on. The importer drew them all. On Nuke that put the foot of a second roll-up door, a rough white strip, in the open garage, and a wall behind it that only its inner side shows. Of Nuke's 19 such parts with a model, seven were in the scene, and they are taken out now. Being marked off is not enough: Mirage's window shutters, once broken, and Vertigo's lamps are off at the start too and come on during a normal round. So only parts named for another mode (`2v2`, `brush.blocker`, `retake`) that nothing in the map switches on are taken out; the others stay, and the import's log lists both. The names were checked in the files of nine maps (Ancient, Dust2 and Train have none); the picture only at Nuke's garage. For a Wingman or Retakes recording set `map.absent_parts` to false.

Traps:

- Many effect pictures keep their shape in their **brightness**, not in alpha (`RGBALPHA` in the file). Read as alpha, a blast is a black square.
- Blender draws only **one** of several see-through cards at the same depth. Give each layer its own.
- Layers marked "only in the bloom pass" are blurred widely by CS2. Drawn sharp they are far too strong; one soft round glow stands in for them.
- Fit the flash light through CS2's tone curve and in the full scene. Our first fit compared raw light in an empty scene and came out too yellow, and in the map it was nearly invisible.
- The AK's light fades more softly along the gun than Blender's own (`fade` Linear); for the MP9 Blender's own is the better match.

### Stored light was counted one bounce too many (24 December)

Shaded walls came out up to 1.65 times as bright as CS2's. The map's stored light already holds the light going from wall to wall, so bounces were set to 0. **Blender still adds one:** a diffuse ray at the last allowed bounce goes on to the next surface and picks up its glow, and every wall lit by stored light glows. Finding it took one frame split into its kinds of light (`passes.py`), next to CS2's picture taken back through the tone curve.

`stored_light.py` has two fixes, both on by default and only for what is lit by stored light:
- **`light.once`**: that glow is dark to diffuse rays, and walls no longer count as lamps. Drawing got faster too: frame 117 went from 13.9 to 10.8 s on an RTX 4070 Ti.
- **`light.sun_shine`**: the importer keeps the sun off surfaces whose stored light has it, which also took its shine away and left asphalt too dark. A second sun gives them the shine alone. It reaches exactly the 1,671 meshes the first sun leaves out.

Brightness before the tone curve, with CS2 as 1.00:

| Place | Frame | Before | After |
|---|---|---|---|
| Garage back wall, right wall | 230 | 1.35, 1.65 | 1.05, 1.07 |
| Red container, front and side | 230 | 1.29, 1.34 | 1.07, 1.15 |
| Asphalt in the sun | 230, 117 | 0.87 to 0.91, 0.90 | 0.97, 0.97 |
| Garage wall | 117 | 1.43 | 1.17 |
| Red container, front | 117 | 1.37 | 1.24 |
| Blue wall in the sun | 230, 117 | 0.99, 1.01 | 0.91, 0.92 |
| Gun side | 230, 117 | 0.98, 1.10 | 0.98, 1.07 |
| Whole picture, typical difference in stops | 230, 117 | 0.124, 0.160 | 0.076, 0.094 |

The gun needed no lift. One cost: very rough surfaces mirror glowing walls less than they should, clear in `stored_light_test.py`'s made-up corner and not visible on Nuke. `lightpair.py` draws frames before and after.

### Smoke: its outline, its sun and its colour (24 December)

Our clouds were white, round and hard, like cauliflower. CS2's are grey-blue, bright on top, and dark where a roof keeps the sun off. Four causes:

- **Outline.** The recording doesn't hold the smoke. It holds the map around it: a cube of 32 cells a side (12 units each), sent in blocks of 4x4x4 as the smoke reaches them, and a block's bits are its *solid* cells. Checked on the AK clip's demo: none of 175 smoke middles lies in such a cell, the cells never change once sent, and above the ground they sit on map surfaces 3 to 6 times as often as open cells do. SourceMVM's importer reads the bits as smoke, so it drew a dome around pieces of floor and wall. `smoke_shape.py` lets the smoke spread from its middle through the open cells instead, up to `reach` (16) cells along the way, with up and down counting 1.7 times as far (`flat`). Walls stop it, also its soft rim. `flat` and `reach` were fitted to CS2's outline in two throws; clouds in small rooms and the first moments after a throw are untested.
- **Sun.** The importer's cloud mostly glows by itself, and that hides the sun's shading. The smoke now has its own copy of the sun, 1.65 times as strong as the walls' sun, and far less glow. The sharp diagonal line under the garage roof comes from that.
- **Top.** What glow is left stays at the very top (`smoke.top`). CS2's top is about twice as bright as its middle.
- **A ceiling above.** Such a cloud must not get a white top. `open_sky` looks straight up from 25 points; with less than half of them free, the glow goes down, to `smoke.indoors` at least.

On the full map, five frames of the AK clip: the cloud is as wide as CS2's, and the middle and foot of its sunlit side average 9 % from CS2's brightness (worst: the foot in frame 190, 32 % too bright). The colour (`smoke.white`) is within 3 % in red and 5 % in blue, except the shaded side of frame 230 (7 %). `smoke.shape.on` false gives the importer's dome back.

### Indoors: metal and lamps without shine (24 December)

Indoors, on the MP9 clip, CS2's ceiling, door trim, sills, gloves and gun shine, and ours were dull. Three causes, all measured next to CS2:

- **Metal given as a number.** A CS2 material is metal by a picture (`F_METALNESS_TEXTURE`) or by one number (`g_flMetalness`). The map converter (Source 2 Viewer's glTF export) writes no metal for the second kind: 0 in the blue of its roughness picture. On Nuke that is 51 materials, among them the corrugated ceiling, the vents and the door trim. `map_fixes.metal()` sets the number. The surface's share of stored light goes down by itself.
- **Lamps that only exist in the reflections.** What most lamps light is stored in the map. For the shine CS2 also paints each one as a bright rectangle into the pictures its surfaces reflect (`bakespeculartocubemaps` in the map's list of parts). SourceMVM's importer adds shine only for lamps the game works out live, 13 on Nuke. `lamp_shine.py` puts a glowing rectangle, seen only by reflections, at each of the 93 others. Size and brightness come from the map's own numbers. A `light_rect` also lists candelas and nits, and their ratio gives the area, so the sizes are half widths. At the strength the numbers give (1) the shine is too strong; .4 looks like CS2 in four frames (`light.lamp_shine`). We don't know where the factor comes from. The lamp's housing is left out of reflections, or it would hide the lamp from the ceiling above.
- **Tinted overlays that darken.** Nuke's floor arrows were nearly invisible: 7 % darker than the floor, where CS2's are 65 % darker. The importer takes the tint through the gamma curve; twice the tint as it is gives CS2's value (0.37, measured 0.32 to 0.35). `map_fixes.overlay_tint()`.

Three more, found on the finished MP9 clip:

- **Parts that glow got no other light.** The importer gives stored light only to materials without a glow of their own. A tube lamp's end caps don't glow, so they were black. On Nuke this concerns 16 materials: lamps, windows, vending machines, control room screens. `map_fixes.self_lit()` adds the stored light to the glow.
- **Parts that must keep their colour got painted.** `F_NOTINT` marks them. The concrete foot of Nuke's yellow posts came out brown. `map_fixes.no_tint()`.
- **A white patch on the ceiling above each lamp.** Our lamp rectangles glowed on both sides. CS2 takes its reflection pictures from inside the room, below the lamps, so the ceiling right above one never mirrors it. Hiding their backs altogether also took the bright lines off the ceiling's ribs, which come from lamps further off. So a back is hidden only from closer than 1 to 2 m, the best of five versions in three frames.

Inferno, Train and Vertigo have such lamps too (19, 58 and 12). Ancient, Dust2, Mirage, Overpass and Cobblestone have none. Only Nuke was looked at in a picture.

**Two lamps in one place are one that glows as both** (27 December, `lamp_shine.together`). On Nuke a bluish and a warm lamp cover the same row of windows in exactly the same plane. As two rectangles only one was seen, and which one was up to the graphics card: the top of a steel bolt was blue with OptiX and yellowish with CUDA. Its colour of 255 in one picture: CS2 211, 211, 202; both together 190, 191, 188; the warm one alone 182, 180, 170; the bluish one alone 148, 159, 164. No other map has such a pair (Ancient, Anubis, Cache, Cobblestone, Dust2, Inferno, Mirage, Overpass, Train, Vertigo, Italy, Office).

### Not right yet

- Garage floors are too bright: about 1.35 times CS2's picture value on the left of the floor in frame 230 of the AK clip (1.5 before the Wingman door was taken out); the right side matches. Cause of the rest unknown.
- In the sun, blue walls are 8 to 9 % too dark, and the front of the red container is still 7 to 24 % too bright.
- Smoke: our cloud's top is a little higher than CS2's, and its dark side under a roof ends more steeply. The flash of a shot turns the whole cloud beige; in CS2 only the smoke near the muzzle gets orange.
- A shut yellow door on Nuke is darker than CS2's, and the hall's metal roof much darker: CS2's sheets are nearly white where ours are brown.
- The shine of lamps on floors is smoother than CS2's, which shows the floor's small bumps.
- Leaves cast no mesh shadow: the sun's ray in `sun_shadows.py` stops at the card and lets the light through. Only fences and gratings have their picture read (`sun_shadows.cutouts`).
- The second shot of an AK burst throws its casing a little lower than CS2's. Casing paths after the first shot are measured for the AK only.
- Other players' guns: no muzzle flash is drawn on them.
- A chain-link fence seen from afar has about two thirds of CS2's contrast (frame 230 of the AK clip, 8.6 against 12.6).
- The cloud's side inside a doorway should be much darker.
- An HE blast's tall streaks and the wide glow round its first flash are missing.
- A flashbang's white screen is left out on purpose: it blinds the player, not the place.
- Molotovs: the fire is imported, but was never in view in the three clips, and the burn mark on the ground is missing.
- Indoor surfaces look a little too matte, and the teal doors slightly too strong.
- Blood: how far it flies, how wide it spreads and how large it is on a wall are estimates. The spot is random in CS2 too, so it never matches exactly.
- Two bad gun frames: MP9 234 and Glock 62.
- Indoors an opponent's streak is up to twice as wide as CS2's and about a quarter too bright against the wall behind it. Outdoors it matches.
- CS2 picks one of several kinds of flash at random for each shot; ours picks too, but not the same one.
- The edge of CS2's picture turns red when the player is hit; ours doesn't.
- Indoors the whole picture is about 10 % darker than CS2's.
- CS2's flash also lights the floor a little; ours lights the gun and hands only.

### Memory: never use Blender's own texture limit

Simplify's texture limit also shrinks the map's baked light, two pictures of 8192 pixels. At 512, Nuke's domes came out 9 % too dark and the container orange; at 256 the domes had dark stripes. It was easy to miss by eye in crops and obvious in numbers (`samepic.py`). Later it caught us again: blue shine on pipes and doors indoors, a blue spot in the garage and a grey roller all came from a leftover 512 in a test's settings, not from the lamps or the map. If blue turns up indoors, check this limit first (`render.textures`, 0 by default).

`fit.py` and `fit_pictures.py` make pictures smaller by kind instead: the map's ordinary textures and the baked light each get their own size, and gun, hands and effects stay whole. The AK clip at 960x540, frames 87 and 117:

| Baked light | Ordinary textures | Memory for a frame | Blocks of 2,040 visibly unlike whole light |
|---|---|---|---|
| 8192 (whole) | 512 | 11.5 GiB | |
| **4096** | **512** | **9.9 GiB** | **0 and 0** |
| 2048 | 512 | 9.8 GiB | 5 and 25 |
| 4096 | 1024 | 11.4 GiB | 1 and 7 |

Leaving out map parts that never come into view saved nothing: this camera turns so much that, shadows counted, 3 of 4,291 could go. `pack.sh` makes the folder for another computer.

### A picture could hold blur of the one drawn before it

With `use_persistent_data` Blender 5.3.1 keeps a mesh's old blur when the mesh itself didn't change for the new picture, and a thing that has just appeared starts from where it was in the picture before. In "Two kills" a flying cartridge was smeared in picture 86 when 90 was drawn before it, and the gun's blur was wrong in 87 even when drawn straight through. `render.nothing_kept` turns it off for finished pictures with motion blur. On one Mac, at a quarter of the size, that costs about 3 s a picture. At full size on an RTX 3060 it is about 8 s, most of it for loading the scene's pictures again.

**Previews and drafts still keep the data**, so a gun, a hand or a flying cartridge can be blurred wrongly in them, and a frame drawn alone can differ from the same one drawn in a row. Good and Best never do. Checked on two real clips (27 December, 1920x1080, Good, RTX 4070 Ti):
"Two kills" 80 to 90 in one go against 86 and 87 drawn alone, and a clip with cartridges in the air, 64 to 73 against 66, 68 and 72 alone. In all five the largest difference was 1 of 255. Marking the meshes as changed before each picture doesn't help: with it, 12 of 24 pictures were still wrong.

### A falling player one could see through (27 December)

In "Two kills" 84 and 85 the killed player was drawn over several poses at once, so thinly that the wall behind showed. The graphics card, kept data and the moment the body appears had nothing to do with it. A body's first recorded pose is still that of the living player and its second one is already falling, and motion blur drew everything between the two.

Now a jump is no movement (`blender_take.jumps`, `key_jump`): the old pose is held until half way to the next picture and the new one from there on. One rule covers a body's second picture, whatever was gone for a while (a dropped weapon, a player who comes back) and whatever is more than 200 units (about 5 m) from where it was one picture earlier; at fewer than 35 pictures a second the limit grows, to twice the fastest speed the game allows. A thing in its first picture has no pose before it, so nothing is drawn on the way there.

- The jump must lie where no shutter is open. `look.camera` keeps the shutter centred on the picture and open for at most 0.98 of the time between two, whatever blur a person chooses; the jump sits in the 0.02 that are left.
- Blender takes two keys that are 0.01 apart for one and drops the other, so they are 0.02 apart.
- `tests/jump_test.py` draws a figure that jumps, with the most blur one can choose: solid with the rule, 0.31 of it smeared without.

It acts while a scene is made. A scene that exists keeps the fault.

### Shadow work that a picture doesn't need

"Two kills" (a player's view on Nuke, 1920x1080, 48 samples) took 110 s a picture on an RTX 3060, and 100 s of that was drawing. `shadows.settle` takes two needless things out just before drawing, never saved:

- **Every shadow ray worked out every wall's whole material.** The importer hides a wall's back from the camera with a Transparent BSDF. That alone makes Cycles treat the wall as see-through for shadows, and a wall's material has about 250 nodes. Where that is the only see-through part, `use_transparent_shadow` goes off: 386 of 498 materials there. Fences, glass, leaves and overlays stay as they were.
- **Every baked-lit spot sent five rays towards the sun**, indoors too, where the map's light says that no sun arrives. They now get their length only where there is sunlight to take away. A ray of no length isn't sent (`svm_raycast`).

| Scene, picture | Computer | Before | After | Largest difference | Drawn twice |
|---|---|---|---|---|---|
| "Two kills" 86 | RTX 3060 | 109.4 s | 53.7 s | 1 | |
| "Two kills" 90 | RTX 3060 | 110.3 s | 50.9 s | 1 | |
| Outdoor path on Cache 226 | M1 Pro | 39.8 s | 14.8 s | 4 | 4 |
| Outdoor path on Cache 232 | M1 Pro | 39.8 s | 14.9 s | 3 | 32 |
| Fence in the storm 150 | M1 Pro | 27.6 s | 17.6 s | 5 | 5 |
| Fence in daylight 150 | M1 Pro | 9.9 s | 7.4 s | 1 | 1 |
| Smoke cloud 215 | M1 Pro | 18.8 s | 15.1 s | **22** | 9 |
| Smoke cloud 230 | M1 Pro | 18.0 s | 14.7 s | 2 | 1 |

Differences in steps of 255, whole pictures, nothing kept from the one before. RTX 3060: CUDA, held at 120 W, full size and 48 samples. M1 Pro: 16 samples, Cache and the daylight fence at 480x270, the others at 960x540.

**The one real difference:** in smoke cloud 215, 17 of 518,400 pixels change by more than 2 every time, most of them at one roll-up door, and most get a little darker. It comes from the walls' switch, not from the sun rays. The cause isn't known; perhaps Cycles used to miss a wall that lies exactly where the fourth see-through surface is, because it goes on just behind that. Enlarged side by side it can't be seen. In the other pictures that were drawn twice, the new one differs by at most 1 step more than the old one from itself. No picture had a large chain-link shadow in the sun; `shadows_test` checks that case.

**What didn't help:** a bounding tree of its own for every mesh (drawing got 2.5 times slower with CUDA), the finishing effects on the Mac's card, the quick haze (7 % at most). Letting Cycles stop early never happens at 48 samples: its own minimum at the limit of 0.02 is 52. With a minimum of 16 it saved 9 % on the Mac, but fine detail got softer and the picture a little darker, so all 48 are drawn.

### Surfaces that lie in the same place

De_nuke holds many pairs of surfaces in exactly the same place: the two sides of a fence, a railing's halves, floor markings on each other, fire marks on the ground and on each other. Which one a ray meets is up to the graphics card, and OptiX can miss both and show what is behind. `doubles.py` parts the two sides of a card where both are the very same triangles with corners of their own. `stacked.py` does the rest, **only while a scene is being made**; nothing changes in a scene that exists, and nothing at drawing time.

| What | What it does | How it knows which is in front |
|---|---|---|
| Two sides of one card, one material (or the importer's "(prop)" copy of it on one side, since 0.3.4) | each moves 0.2 mm to its own front | the way each side faces |
| An overlay on a wall or floor | the overlay moves up 0.4 mm, because what it lies on can rise by 0.2 mm as one side of a card. Around an edge it goes so far along the middle direction that each of its faces rises by that much | an overlay is put on something |
| Two overlays | the higher one moves up 0.2 mm more | `m_nOverlayRenderOrder` in the map's world node (`blender_take_clutter.parse_overlay_orders`) |
| The marks a fire leaves | each lies above the ground, the overlays that were lifted there and the earlier marks it can touch. Under an overlay that lay further in front it stays, as before | the order the importer has them in |
| A triangle that one mesh holds twice | the second one goes | only if known to be solid (no glass, water, overlay or blend mode) and equal in everything: normals, paint, tint, texture places |

Far from the middle of the map the step is larger than 0.2 mm, because numbers are coarser there. Before anything moves, no overlay on de_nuke lies closer than 1 mm to its ground without touching it (only this map was measured), so a lifted one doesn't pass another that was already in front.

**Overlays on walls and floors** share no place with them in scenes of de_nuke: the importer puts them about 10 mm in front (median of 27,660 triangles). Only overlays of different orders lift each other there, 0 to 18 triangles a scene. (These three scenes were made before the importer read the orders and got them afterwards, from the same map. The importer's own code, run on two of them, gives every overlay its order: 90 of 90 and 97 of 97. The newly imported room has no two overlays of different orders in one place, so nothing was lifted there.) That an overlay in its ground's place rises is tested on made-up places only.

**What stays as it is, and is counted**, because moving it would decide which of two is in front:

- a side of a card that would come in front of something else facing the same way, in the same place or up to about a step ahead, such as a poster on a board, or reach its place, or sink behind it; and a wall that would go along with it. The card's other side still moves, so the two are parted anyway;
- an overlay whose faces look too far apart for one direction, or whose mesh two objects use, and what lies under it;
- two overlays of one order: they rise together if one of them lies on something. Beside one without an order neither moves.

Not counted, because the search can miss them far from the middle of the map: narrow slivers, and things of up to some 10 cm that lie just in front of a card and are a little tilted. Anywhere, a card can still pass the near edge of something that isn't quite parallel to it (made-up case: a poster of 1 m, 0.6 steps in front at one edge and 3 at the other). None was found on squares of Ancient, Mirage, Dust2 and Nuke.

**Known, left:** only what faces the same way is compared. A card's back can sink into the place of a wall just behind it, which looks the other way. On a square of Mirage 111 such pairs (0.13 m² together) were 0.12 mm apart and are now 0.02 to 0.03. The card's own front normally hides the spot; through a fence's holes it could show. No picture of it is known.

**A step that stays.** Where a neighbour has a corner in the middle of an edge that moves, it can't go along, and a step of 0.2 mm is left. A reviewer found 7 in 9,000 edges on Nuke, mostly on metal crates.

**What the first step couldn't do.** `doubles.py` found 350 pairs of sides in "Two kills", 354 in the smoke cloud and 296 in the storm that it couldn't part: both sides use the same corners, so moving one moves the other. `stacked.py` gives them corners of their own first. The fence strip in the smoke cloud was something else: its two sides are cut into triangles along different diagonals, so no two triangles were the same.

**What it did** (triangles):

| Scene | Copies dropped | Copies that differ, left | Sides parted | Sides left | Overlays lifted | Overlays of one order, left | Fire marks |
|---|---|---|---|---|---|---|---|
| "Two kills" | 480 | 2,806 | 31,564 | 8,119 | 18 | 7,229 | 0 |
| Smoke cloud | 680 | 4,001 | 35,107 | 7,261 | 6 | 7,339 | 0 |
| Storm with fire | 560 | 4,103 | 33,182 | 6,217 | 0 | 5,105 | 20 |

The sides that are left nearly all belong to small solid parts that touch (joists, pipe ends, ladder rungs), where there is no way forward for every face at a corner. The step takes 25 to 30 s on an M1 Pro and 50 to 62 s on a slower Linux computer. In a real import on the PC (another room of de_nuke, 129 pictures) the stage it runs in ("Merging materials that look the same") took 72 s instead of 9. How long the two imports took as a whole says nothing: 747 s without it and 572 s with it, but the one with it ran second. The most memory stayed the same, 6.2 GB.

**Four times as fast since then, with the same outcome** (27 December). A whole import of "Two kills" on the PC: that stage took 24 s, of which about 15 s are this step, with the same counts as in the table. The surfaces of four whole maps, sorted out without Blender, gave the same checksum of every move before and after: Mirage 20 to 7 s, de_nuke 103 to 25 s, Dust2 49 to 27 s, Ancient 79 to 44 s. The time had gone into large triangles, which are filed under many places, so the same two were compared up to 16 times. Now each two are compared once, in the first place they share, pairs whose boxes don't meet are dropped before anything is worked out, and several processor cores share the work. Cutting the map into slices made it slower, because the large triangles reach into all of them. After that comparison a reviewer found that dropping by boxes was too strict far from the middle of the map; put right, a few more sides are parted there (Ancient 25,069 instead of 25,005), and the checksums are new ones.

**What CUDA and OptiX see** in each of 2,073,600 pixels, one sample, RTX 3060, pixels with another object or material:

| Scene, picture | Before | After |
|---|---|---|
| Storm with fire 138 | 1,038 | 156 |
| Smoke cloud 230 | 1,608 | 34 |
| "Two kills" 90 | 1 | 1 |

That newly imported room, one finished picture at 1920x1080 and 48 samples, CUDA against OptiX: largest difference 76 before and 28 after, mean 0.18 and 0.08 of 255. The bolt under the two joined lamps was 181, 181, 174 with CUDA and 151, 164, 170 with OptiX; now it is 196, 198, 194 with both. The largest patch that is left is a dark line in a corner of the wall that only CUDA draws; not solved.

Of the storm's 156, 95 are a flame that touches the ground, and about 45 are two floor markings of one order.

**What changes in the picture** (M1 Pro, 960x540, 16 samples, before against after, steps of 255):

| Scene, picture | Mean | Largest | Pixels over 30 of 518,400 | Where |
|---|---|---|---|---|
| "Two kills" 90, 91 | 0.08, 0.09 | 159, 164 | 121, 128 | a black pipe clip is now light |
| Smoke cloud 230, 231 | 0.13, 0.13 | 52, 54 | 20, 12 | the wire of the fence strip on the right |
| Storm with fire 138, 139 | 0.39, 0.38 | 74, 70 | 86, 93 | the wire of the fence strip beside the post |

The pipe clip was black with CUDA and light with OptiX: the map holds it twice, equal in everything, and a shadow ray from the one ended at the other. Drawing takes as long as before. Over 24 pictures in a row (smoke cloud 215 to 238, "Two kills" 80 to 103) nothing blinks more than before: the mean change from one picture to the next went from 5.109 to 5.105 and from 9.020 to 8.996. Those were drawn before the last changes to this step; the same pictures since then differ from them by 6 of 255 at most, in the storm by 38 at single points.

**Random check.** Over 5,000 made-up places (boards, boxes and overlays that overlap, fold, share corners or can't move, turned any way and up to 90 m out; nearly 3,000 of them with gaps of up to three steps): afterwards no two that face the same way had changed places, and no overlay was behind what it lies on.

**Not decided: copies that differ.** A mesh often holds a triangle twice with only another place in the map's baked light. Which one CS2 shows couldn't be read from its own pictures: only a coat hook's handles show the two clearly apart, and there the fit said nothing (share of the first 0.40 ± 0.25, of the second -0.33 ± 0.37). So they stay and are counted, as do overlays of one order.

### Draw with CUDA, not OptiX

On an RTX 4070 Ti, Cycles through OptiX left out parts of a chain-link fence and the wires above it. CUDA, on the same card and from the same file, drew them, and matched a Mac. Whole frames took about as long either way (frame 117 at 960x540: 16.1 s with OptiX, 13.9 s with CUDA), but those times include preparing the scene and removing noise, and other work ran on the PC. The drawing alone may be slower with CUDA: the add-on once measured 4.5 s against 6.6 s. `graphics_card.py` picks CUDA first. Checked on one full frame of the map. The likely cause is surfaces in the same place (see above): in the smoke cloud on Nuke that was it.

**OptiX is a choice again since 0.3.3** ("NVIDIA card": Quick), for scenes whose doubled surfaces are parted. "auto" still draws finished pictures with CUDA (`render.AUTO_OPTIX`).

- A clip has one way of drawing (`render.WAYS`), decided with its first finished picture and kept in the version, also when it is continued another day. A computer that can't draw that way stops and says so. If OptiX can't draw the very first picture, CUDA draws the clip and the result says so; not when memory was short, because CUDA needs as much.
- OptiX prepares its programs once for each mix of features in a scene, driver and Blender. Ours come in two: with and without blur of what moves. The progress line says it when that takes longer than 4 seconds (`render.Preparing`).
- Other computers draw with CUDA or Metal, never OptiX, and a clip that was packed for them stays that way, whatever the version's setting says. Never both in one clip: since 0.3.4 a job says which (`way`, `docs/job-folder.md`). Whether a mix would show in motion hasn't been measured.
- "Two kills", Good, 1920x1080, RTX 4070 Ti (27 December, 80 to 90 and 122 to 126): 11 s a picture with OptiX, 14 to 29 with CUDA. Mean difference 0.06 of 255, the largest single pixel 56, no patch of 40x40 pixels more than 2 apart.
- **It isn't always the same picture** (same day, scenes made with 0.3.3). Storm with fire, 138: a thin railing far behind the chain-link fence is there with CUDA and gone with OptiX (364 pixels over 30 of 255); 60 and 139 differ by 6 and 7 such pixels. Mirage, 20 views close to fences and crates: 18 without such a pixel, two where OptiX shows another one of two surfaces in one place, or its light. Smoke cloud: the shadow of a thin cable stops halfway with CUDA and is whole with OptiX, as before. In the storm a picture took 16 to 19 s against 20 to 23, on Mirage 7 against 7.7. So "auto" stays CUDA.
- **The railing, solved** (28 December, for 0.3.4). Its two sides lie in the same place, but one had the importer's own copy of the material, "… (prop)", so they weren't taken for one card and weren't parted (`stacked.ink_of`). OptiX met the back first, which the camera doesn't see, and then missed the front. CUDA was wrong too: it showed the front, but black, because the back lay on it and shaded it. Parted, CUDA, OptiX and the processor all draw a thin light railing: CUDA and OptiX 1.05 of 255 apart on average in that crop, no pixel over 30.
- **What else the parting changes: nothing that shows** (28 December, 0.3.3's scene against the same with 0.3.4's parting, CUDA, Good). Cache, eight pictures in two places with leaves, grass and railings: 0.36 of 255 apart on average, three pixels over 30 in all, and from one picture to the next as calm as before (4.71 against 4.72). The storm's chain-link fence, eight in a row: the same, but for the railing.
- **A jump, beside CS2's own pictures** (28 December): 19 pictures of a player's view with a knife stroke and two jumps, every sixth. Each fits CS2's picture of its own tick best and no other one's, and hand, knife and view lie on each other. Every picture in between wasn't looked at. Two differences, not looked into (Draft): a glass door is white where CS2 shows turquoise, and a floor grating shines less.
- **Where a picture's seconds go** (28 December, RTX 4070 Ti, Good, 1920x1080, the second picture of each):

| | Storm, CUDA | Storm, OptiX | Mirage, CUDA | Mirage, OptiX |
|---|---|---|---|---|
| Drawing | 17.3 | 13.1 | 3.6 | 2.9 |
| Reading the textures again | 1.5 | 1.4 | 1.6 | 1.6 |
| Sorting the surfaces for the rays | 1.1 | 1.6 | 0.3 | 0.3 |

OptiX helps only with the first line. In the storm the haze is about half of it: at half size, drawing took 5.6 s with CUDA and 4.2 with OptiX, without the haze 3.0 and 2.0. Without rain, fire, fences, lamps, noise removal or further bounces hardly less.
- When OptiX can't start, Blender raises an error with and without `write_still`, and CUDA draws in the same Blender right after. Tried with a copy of Blender without `kernel_optix*`.

The noise removal is OpenImageDenoise (prefilter Fast), because every computer has it. OptiX's own needs an NVIDIA card, and `denoise_test.py` showed no difference in smoke, flame or gun.

### The finished video

`makevideo.py` joins frames and the recording's own `audio.wav`, which starts with the recorded video, so the first drawn frame's place there lines them up: all 17 shots sound on their flash's frame. The recording is quiet; one fixed gain brings its loudest peak to -3 dB. Whether a demo holds players' voices can be asked of the demo itself (`demoparser2`'s `parse_voice`; ours has none).

Convert the colours to bt709 and tag them so. FFmpeg's default for pictures is the older bt601, which put parts of a frame up to 11 of 255 off; done right, 99% of small patches are within 2.

### Working faster, and sharing the PC

- `quick.sh` imports a clip onto a plain ground instead of the map: 40 seconds instead of 14 minutes, and a few seconds a frame. Tune effects there, then check them on the map.
- `importer.py` saves an early copy before the last texture steps.
- `watch.py` matches processes by id and start time. By id alone it could stop a stranger's process, because Windows reuses ids; that stopped one of our renders. `test_watch.py` covers it.

## Moods: what was wrong with six of them (25 December)

Checked on one frame of the AK shot (a player's view with 186 lamps in the map) and on the Red box camera path.

- **Speckles in haze came from how a lamp is picked.** With the light tree off, which a player's view needs for the muzzle flash, every lamp has the same chance, so a point in the haze asks the sun once in 186 tries and that dot is 186 times too bright. Raw noise in the sky fell from 30 to 3 with the tree on, to 5 without the map's lamps, and to 4-5 with the sun cut into many weak ones. The sky picture, the haze shader and motion blur made no difference. In Thunderstorm it was the lightning's own sun. `render.steady` cuts suns into many just before drawing (setting `air.clean`); nothing of it is saved in the scene.
- **The old way was also too dark**: the clipping of very bright dots left that sky about a fifth darker. So hazy moods get a little brighter with `air.clean`, which is why it is a setting, off by default.
- **A wide sun must be cut into small ones side by side.** Whole copies on top of each other speckle again where light scattered in the haze hits them.
- **Night's dashes were motion blur**: the stars are painted on the sky and the camera turns. Round with blur off. `stars.py` makes them small discs that hold still while one frame's shutter is open.
- **The sun was aimed at the gun.** Rays that look for what the camera sees hit the player's own gun, hands, flashes and flames 220 times out of 324. `sun_side` counts only the map. The old choice stays for looks made with it.
- **The pale gun is the sun's strength**: a sun of 20 behind the camera, where the map's own is 7.5 and stands to the side. Not the haze, the players' light or the light on the gun. `players.gun_sun` gives the gun and hands a share.
- **Lifelike never reached the light CS2 stored in the map.** That light takes the surface's colour from before the weathering, and under the map's own sun it is nearly all the light there is. `world.weathering_shade` gives it the weathered colour. The Red box camera path has no such stored light in its scene, and there Lifelike always showed.
- **Still there:** in Thunderstorm a few dark specks, a few pixels each, where rain crosses the haze. Without the rain or without the haze they are gone; more see-through steps don't help. The blotches hid them before.
- Totality and Fog, drawn with the add-on before and after these changes, come out the same.
- The same scene drawn twice on this card differs by up to 2 of 255 in 5% of the pixels (0.02 on average). A smaller difference means nothing.

### Fire in daylight

- **The flames were not too weak, and the haze did not hide them.** With the haze out, the Golden hour flames were just as pale; three times stronger they were whiter still; a frame 1.5 stops darker kept them pale. Recorded flames mostly *add* their light to what is behind them, as CS2 draws them. On ground in the sun that sum is past where the film curve keeps a colour.
- `effects.fire_cover` lets a flame hide what is behind it, the brighter the more, and `effects.fire_colour` gives it a colour. Cutting the cover off at "all" gave hard, cartoonish edges; an exponential keeps them soft. More than about 5 turns the faint outer flames into black smoke. The bloom card round the fire ("Soft glow") is left out: it is light in the air, and covering with it stained the container behind.
- **The molotov's burst is a little green in the recorded particles**, which a yellow tint made lime. A coloured flame's red is raised to at least its green, and its green kept to 0.7 of that. Without the second half the burst was lemon; at 0.4 it was pink.
- **Pale flakes at a fire's edge were its edge flames** (`groundfire_outline`), whose first layer is blended and not added in the file, but adds itself on top (`m_flAddSelfAmount`). As solid cards they looked like leaves. They now only add their light, at a tenth (`fire.edge_strength`): in CS2 they are a faint cyan, and the colour we read from their ramp comes out yellow, so they are faded and not matched.
- **A deep tint turns flames pink, not orange**, in the sunny looks: below about 0.5 green the picture's own film curve bleaches them to salmon. A little less strength does more for the orange than more tint.
- Golden hour, Low sun, After the rain and Clearing storm use 3 and (1, 0.75, 0.15); with less green the film curve turns them coral. Both settings are off by default, so As played and every older version draw as before.

### Fire in the dark

Night, Dusk, Thunderstorm, Snowy evening and Fog use a flame colour without the cover, since fire that only adds light suits the dark. The colour brings the cap on green, which had left pale green shards and a greenish burst. Salmon instead of orange means too little green for the film curve, not too much red: (1, 0.7, 0.25) was salmon, (1, 0.75, 0.12) is orange. White cores need less light: `fire_strength` 0.12 in Night, 0.5 in Dusk, Thunderstorm and Snowy evening.

### What only shows in motion

Both clips are the AK shot, 161 frames at 64 a second and 1280 wide, looked at in rows of frames and measured.

- **Night's stars flickered.** They kept their places, but the smallest were a third of a pixel wide, so of 48 samples a few hit one or none did. From frame to frame the brightest third varied by 31%, the faintest by 84%. `stars.drawn` makes each at least 1.4 pixels wide at the size the version is drawn at, and dimmer by as much: 4% and 19%. A single frame shows nothing of this.
- **Night's glow had an edge**, a disc round the burst and the muzzle flash. Not the camera style's bloom and not the haze: with either gone it stayed. It is the round card CS2's own bloom is drawn with, which reaches nothing at its rim while still falling; 2.3 stops of exposure show that last step. `effects.glow_fade` raises it to a power, so it runs out gently. Off by default.
- **Golden hour** has no flicker in the haze and the sun stays where it is.
- **Thunderstorm's dark specks**, eleven frames in a row: a few pixels each, a handful a frame, in other places every frame. Hard to see even in stills. The cause is still unknown.

### Quality set twice (put right for new versions)

With a change.py in the version, `folder.scene` set the quality a second time and forgot two things `look.apply` knew: that the map's stored light is used (no diffuse bounces then) and that there is lightning (haze the slow way then). A preview did the same for every version. Versions made by Sightline's button have no change.py, so their finished frames are set once.

One frame each, drawn as it is, again as a control, and without the second pass (1920x1080, of 255):

| Frame | Control | Without the second pass | By eye |
| --- | --- | --- | --- |
| Red box, Thunderstorm, at a strike | mean 0.02, max 2 | mean 1.4, max 105 in single pixels; same brightness | the noise falls differently, nothing else |
| AK shot, Totality | mean 0.03, max 2 | mean 0.02, max 2 | the same: it has its own sun and no lightning |
| AK shot, As played | mean 0.02, max 2 | mean 1.5; about 1% darker, most on shaded parts of the gun (59 to 51) | nothing to see side by side |

Indoors it is more. Nuke's hall, As in CS2, is 5% brighter with the second pass in draft quality and 7% in Good (94.1 to 100.6 of 255 on average, max 55), evenly over the picture: the bounces that come back light a room that already has its stored light. Two draws of either differ by 0.02. So a preview, or a version with a change.py, was that much brighter indoors than what Sightline's button finishes, in looks that use the map's stored light.

The second pass now leaves both as the scene has them (`look.quality(…, again=True)`). A preview always does, so it shows what the finished frames will be. A version with a change.py does if its `version.json` says `keeps_light`, which every version made from now on does. One without it is drawn as before, so nothing already saved changes. In the hall a preview was 6.2% brighter than the finished frame; now it is within 0.1%. `moods_test.py` and `in_blender.py` check it.

## Moods in a room, and in a second place outdoors (25 December)

Two camera paths of two seconds: inside Nuke's hall at A, with skylights, a row of windows and four players; and the statue yard on Cache. One frame per mood on each, draft quality on CUDA.

### What a room showed

- **Daylight moods came out black.** After the rain, Golden hour, Low sun, Fog and Studio left 70% of the picture under 16 of 255. With another sun than the map's, the light CS2 stored in the map is off, and what comes in through a few windows is a tenth of what is outside. A real camera opens up, so ours does: `finish.indoors` (stops, off by default) adds exposure where most of what the camera sees is under a roof (`rooms.py`). It is keyed over the shot, eased over about half a second, and nothing outdoors: up to half the picture under a roof it does nothing. Where the sun lies in the room it opens less, none at an eighth of the picture in the sun: Low sun and Clearing storm (10% in the sun) burn the wall and the player in front of it white beyond about 1 stop, Golden hour (3%) is still dark at 1.6. The rays that look for the sun must pass the haze, which stands around the map as a box; before they did, the room always counted as out of the sun.
- **Opened up, the far wall turned blue.** The map's own distance haze shines by itself, as bright as its sky. It goes down by as much as the picture goes up (`rooms.dim_haze`).
- **The sun stood where nothing got in.** With no direction that lights a tenth of the view, `sun.place` fell back on the prettiest angle and lit 0%. `light.any_light` takes the direction that lights the most instead. In the hall Low sun went from 0% to 17% of the walls.
- **Wet floors and puddles indoors**, and with skylights **snow on the floor, flakes and rain in the hall**: Wet ground never looked for a roof, and rain and snow counted glass as no roof at all. `world.dry_inside` ends both. Lifelike's own wet asphalt follows it too.
- **Fine as they were:** Night, As in CS2, Lifelike. Lifelike's dirt isn't too much close up; its streaks run down painted walls indoors too, which is a matter of taste.

All four settings are off by default, so a version made before draws as it did; As in CS2 differs by at most 1 of 255 between two runs, as two runs always do.

### What it showed that had nothing to do with moods

- **A player standing still lay flat on their back.** Sightline's player models hold 81 clips, and three names twice: `idle_rifle`, `idle_pistol` and `idle_knife`, once under `world/` for the body and once under `viewmodel/` for the hands in first person. `clips.py` kept the last, which is the hands'. It now prefers `world/`. Only shots on a camera path or over a shoulder were affected, not recorded player views; a finished import keeps its players, so such a shot needs importing again. `clips_test.py` checks it.
- **A moved import cache lost its pictures.** The prepared map is a scene that names its textures by full path, so in a copied or moved cache folder they pointed at the old one, and the import stopped at the very end with "missing file textures". `blender_take.images_beside` points them at the files next to it. `moved_cache_test.py` checks it.
- **Black patches on walls that use the map's stored light** (As played, As in CS2, Film, Lifelike): a row of dark wedges on Cache's concrete fence. Where two triangles share their corners (the front and the back of a wall), the importer tells their light charts apart by the mesh's own UV layer, but it only looked at the second one. Where a material blends two textures the chart is in the third, so nothing matched and the triangle got no stored light. `LightmapLayout.match` now tries every layer but the first. That mended two thirds of them; the other wedges were a second fault: triangles are looked up by corners rounded to 1 cm, and a corner at -76.83499 m is rounded one way in the map and the other way in its light data. `match_by_place` looks for what the keys missed (373 triangles on this map, one second). In new imports only. `stored_light_test.py` checks it.

- **Guns floated beside the hand.** On a camera path or over a shoulder, a player's gun could be up to 35 cm from the right hand that should hold it, most when they looked aside, up or down, or changed weapon. In Sightline's player models the weapon's bone hangs from the root, not from the arm. Bending the back to where the player looks, and fading one clip into the next, moves the hand and left the gun where it was. `bodies.hold` gives it the place in the hand that the frame's own clip has. Measured over all 16 players of both places, every frame: 34.7 cm off at worst before, 0.0 after. In new imports only. `held_test.py` checks it. Recorded player views were never affected: CS2 places the gun there.

### Left as it is

- At Night, Dusk and in the snow the hall's own windows shine white, as if it were day outside: the map's glass lights itself.
- In a room that is opened up, a muzzle flash keeps its shape and colour (one recorded view, Golden hour, 3.5 stops). At draft quality the darkest parts, here the player's own gun and door, get black blotches from the denoiser, most in a cellar lit by a few lamps; at Good (48 samples) they are gone. Smoke and grenades indoors haven't been looked at: there is no recording of any.

## Eyes (25 December)

Close up, every agent's eyes were plain white. The model file isn't missing anything: CS2 draws the iris, the pupil and the shine in its shader. A face's material (`csgo_character.vfx` with `F_EYEBALLS` 1) names a picture of an eyeball (`g_tEyeAlbedo1`, the iris in its alpha), a mask over the face that says where the eyes are (`g_tEyeMask1`, red channel), the size of the iris and the pupil, a turn of the iris's hue, its saturation, and how far each eye looks outward. The shader lays the picture on a ball around the bones `eyeball_l` and `eyeball_r`, looking at the bone `eye_target`.

`eyes.py` does the same in Blender, with the formulas of Source2Viewer's shader (MIT, commit 549c8410, `features/csgo_character_eyes_ps.slang` and `_vs.slang`). Every vertex of the face carries where it lies from the middle of its eye, measured on the model at rest, so the eyes follow the head. Roughness is 0.1 there, as in the game: that is the wet shine.

- **Differences from CS2:** the eyes look straight ahead from the head; they don't move or blink. The ball is reached from the eye's own surface and not from the camera, which in these models is within 0.1 unit of the same place.
- **Stored light has its own use of the face's picture**, beside the shader's own colour. The first try changed only one of the two and showed nothing in a real scene. `over()` changes both.
- **Seen close up:** a face without a mask, two balaclavas, a painted mask with open eyes (all with iris and pupil now); two pairs of glasses and a gas mask (as they were: at most 2 of 255 apart). Glasses are meshes of their own, and a gas mask's material has no eyes.
- New imports only: a finished import keeps the faces it has. `eyes_test.py` checks it.

## Totality as settings (25 December)

Totality began as a version's own script: a black sun in red dust, wet ground, copper light on blue steel. It is a built-in mood now, with a camera style of its own. The sky became a choice under Light, Eclipse (`eclipse.py`); everything else already was a setting. Two things had to change for other places than the one it was made in:

- **The dust turns with the sun.** It was painted for one direction, and the sun of a look stands beside the camera (`sun_from_camera`).
- **`world.dry_inside` is on**, as in every other wet mood.

## Five more recorded views in one start of CS2 (25 December)

A fire at a wall, smoke with a flash and a grenade indoors, faces at arm's length, a flash indoors, and the AK headshot again to test the recording hook without network code. One start of CS2, about four minutes for all five.

- **Whose shots are they?** A teammate beside the camera with the same gun was taken for the player themselves: "only 1 of 5 shots has a bullet". `recording.whose` now picks the player whose bullets in the demo start at the camera's own eye, and goes by the gun's name only when the demo holds no bullets. On four recordings the shots now match CS2's own film.
- **Flames take long to build.** 32 patches of fire over 231 frames: about 150 seconds to simulate and 2 seconds a frame to draw into volumes, 10 minutes in all. It isn't stuck; it says "Building the flames, frame N of M" now. Leaving out patches the camera can't see saved nothing.
- **Doors.** The demo holds Nuke's four swinging doors (`CPropDoorRotating`) at the places the map's own list has them, and Cache's one. Only their yaw changes, 3.125 degrees a tick; a door that breaks is gone from the demo until the next round. `doors` in shot.json carries that (`doors.py`). Without the field they are drawn shut and the version's note says so.
- **A shut door stood open on Nuke, in every picture so far.** The map's export draws a model with bones in its bind pose; the game holds it in the model's first animation, `ref`, where this door's bone is a quarter turn away. `doors.resting` reads the turn from the door's own model (Source2Viewer with `--gltf_export_animations`), so nothing is assumed for other doors. Checked against CS2's picture in the indoor clip: the leaf now fills its frame as it does there. Few other map parts have bones. Nine of those models were checked: eight (two vents, a fan, a pot, cans, a stool) rest as exported, and a hanging cloth on Mirage sways and is drawn still. About ten more small props on Inferno and Mirage (bottles, a shoe, buckets) were not checked.
- A door that swings during a shot has no picture of CS2's beside it yet: none of the recordings shows one. The way round and the timing are the demo's numbers.
- **The USP-S was missing from the world.** The recorder reads a model's bone names until one looks invalid, which can be past the last real one. For the USP-S it wrote "weapon" twice, the second time at 0,0,0, and the importer took the later of two equal names: every USP-S another player carried or dropped was drawn at the map's origin. `fix_viewmodel2.real_bones` keeps the first of equal names and drops last ones without a usable position; other names a model doesn't have are passed over by the importer. What is read past the end differs from one start of CS2 to the next. Scenes imported before 25 December, 14:10 still lack those guns; importing the shot again brings them back.
- **A grenade's blast, from two in one CS2 film** (one 10 m away in the open, one 6 m away behind a wall's end). Four things were wrong:
  - *Size on screen.* An effect's `m_flMinSize`, `m_flMaxSize`, `m_flStartFadeSize` and `m_flEndFadeSize` are radius by distance to the camera, whatever the lens: Valve's own `spritecard_vsxx.fxc` in source-sdk-2013 and Source 2 Viewer's `particle_spritecard.vert.slang` agree. We also divided by the picture's width, 2.7 at CS2's lens, so cards near the camera hardly faded.
  - *Fading before walls.* Fire had it, blasts didn't. CS2 also asks for more room towards a card's edge and where its picture is thin (`ApplyFeathering` in Source 2 Viewer's fragment shader): `Solid.WIDEN`, for blasts only, since fire was matched without it.
  - *Holes in the smoke.* Each smoke layer has a second picture, `smoke_wisp_breakup_01`, that is taken away from it more and more in the first second (`fx_sim.wisps`). An earlier version thinned the smoke by times measured from the near blast alone; that was the size fade, and the far blast, still black at 0.7 s, shows it. `explosion.thins` is off now.
  - *The first moments.* The fire is white-hot, orange at 0.2 s, dark red at 0.5 s and out at 0.7 s. The files' own brightness doesn't say so; `explosion.hot` and `explosion.cools` are measured, and so is `explosion.light`, the light it throws on the room.
  - Each blast's shape is chance, in CS2 as well. With six other seeds the near one went from a faint puff to a big fireball; the default is one close to the film. CS2 also draws its glow layers a little through the wall in front; ours stop at it.
- **A fire is one tall plume and many low flames.** `*_groundfire.vpcf` holds the tall gas flames (`child_flame01a`, `child_flame03a`) once, on the fire as a whole; only the low flames and the outline sit on each burning patch. The add-on drew the plume on every patch, which made a big fire an even bank of fog (`fire.plume`). To hide that, every flame had been made less than half its size; with one plume the files' own sizes fit both a molotov outdoors and an incendiary indoors.
- **Flames shrink as the fire ages.** Their files scale the radius by a curve over the fire's own life (`C_OP_SetAttributeToScalarExpression`, attribute 27). That was skipped, so flames grew. A fire lives 5.5 s (incendiary) or 7 s (molotov), measured from when patches go out in the demos (`fire.LASTS`).
- **Fire looked too dim indoors, and that was the same mistake.** Three times the brightness helped while the flames were too small; at their own size the same strength fits daylight and lamplight. `fire.indoors` is still there for a look that wants more (`smoke_shape.lamplit` says how much of it a place gets).
- Still missing: the bluish tongues that climb a wall beside an incendiary's fire (`*_groundfire_climbingset`).

### Flames and a blast's glow, a second time

Fire was one white mass, larger and higher than CS2's, and a grenade's blast threw no orange light on the walls. Read from the files, with CS2's picture of the same ticks beside it:

- **The low flames hang on three lists of points**, not on the patches: `groundfire_filltest` and `groundfire_outlineset` take them from the fire's snapshots. CS2's own example (`fire_core`, `fire_filler`, `fire_edge.vsnap`) has 71 points round each patch, evenly far from 0 to 60 units, and about 70 on the edge. `fire.spots` lays them the same way, on the ground, and leaves out those behind a wall.
- **`incendiary_groundfire_main_fancy` isn't used by the game**, though it is in the package: nothing in `incendiary_groundfire`'s tree names it. It drew the largest flames.
- **They don't rise.** `groundfire_filltest` throws its points up at 100 units a second and puts them on the ground after that. With the speed kept, the flames hung in a band half a metre over the floor; without it they stand where CS2's stand.
- **Every point faces the way its ground does.** Facing them away from the fire's middle pulled all flames together there and half into the floor.
- **The edge is drawn on the near side only** (`outlineset`: life goes to nothing where its normal faces along the view).
- **Orange turns pink and then white in AgX**, which CS2 doesn't use. `fire.tint` makes up for it.
- **The blast's light has no shadows.** `explosion_hegrenade_light` uses `C_OP_RenderStandardLight` with `m_bCastShadows` left at false, so it shines through walls for 160 units (4 m), evenly, for 0.225 s. A light with shadows was blocked by a grating half a metre above the blast.
- **The sunny moods needed less.** Golden hour, Low sun, After rain and Clearing storm gave flames a cover of 3 and a strong orange, made for the old pale flames. On the new ones that drew hard-edged pink flakes. Now cover 0.2, strength 0.8 and a weaker orange; Night and Thunderstorm fit as they were.
- Not drawn: the burning layer flat on the ground (`fire_onsurface.vtex`, `snapshot_child_base`).
- **Smoke came too early and too big.** The demo names a cloud from the moment the grenade goes off, with its full size. In CS2 nothing is seen for half a second, then a small ball grows and spreads for about a second. `smoke.shape.opens` does that for a cloud that starts during the shot; one that was there already is left alone.
- **Smoke indoors was blue, then black.** Its colours were measured outdoors. `smoke_shape.light_here` multiplies them by the light CS2 stores where the cloud is, against the daylight they were measured in (`smoke.local`, `smoke.daylight`); outdoors that is 1. Looking for a roof stopped after 12 cards of foliage or glass and called a cloud in a room open to the sky. With that right, the cloud got neither sun nor sky and went black, because its glow is meant for the top of a cloud under the sky. An even glow alone made it flat as paper. A soft light from the ceiling that only the cloud gets, and shadows itself, gives back the puffs (`smoke.room`).
- **Some skins stayed plain** ("paint kit ... was not rebuilt (shader declaration ...)" in the log). Source 2 Viewer writes a paint shader as HLSL and only falls back to GLSL when that fails, and the importer read only GLSL: 6 of 40 pixel shaders seen. `blender_take_hlsl.py` puts the first into the second.
- **Smoke in a room has its team's colour.** Measured in CS2's own picture of two clouds indoors: bluish for one side, sandy for the other, and each close to (team colour x the light stored there) to the power .8. Daylight hides it. `smoke_shape.indoors` fades from one to the other by how bright the stored light is (`smoke.team`). The light from the ceiling is much weaker there than we had it (`smoke.room.lamplit`): CS2's cloud is nearly flat.
- **Inside a cloud CS2 still shows the player's own gun.** `smoke_shape.pocket` clears the smoke close round the camera (`smoke.pocket`, metres). It has to thin the glow too: Blender's Principled Volume doesn't scale its emission by its density, so a pocket with only the density thinned came out nearly white.
- **Smoke's own lights and the moods.** Recorded smoke has its own copy of the sun. A mood without the map's stored light removed the limits of every sun, so that copy would have lit the whole scene as a second sun; and at night the smoke kept the glow of the day. `look.light` now switches smoke's own lights off under any other light, and `smoke_glow` dims it with the day. New versions only.
- **The hook without network code records the same.** Same picture, models and shots as the old one; the camera is a median 0.003 units and 0.005 degrees away.


## Where a first render's time goes

Measured on 25 December 2026: de_cache, never imported before, a follow shot of 46 frames in draft at 960x540, 27 minutes in all. Not worked on yet.

| Part | First time | The same map again |
|---|---|---|
| Converting the map (Source2Viewer-CLI) | 169 s | 4 s |
| Reading its geometry and light | 118 s | 113 s |
| Players and weapons, 7 models | about 30 s | in the line above |
| **Surfaces and their pictures, one after another, about 4,500** | **813 s** | **448 s** |
| From the last picture until the importer is done (its step says "recorded effects", which a follow shot has none of) | 189 s | 194 s |
| Copying pictures, merging alike surfaces, saving twice | 99 s | about 170 s, with setting up |
| Drawing | 204 s for 46 frames | not compared |

The second column is another shot on the same map, a few hours earlier. So the cache saves about 9 minutes, and the same map in a new
render folder still takes a quarter of an hour. A new look for a shot that was imported before skips all of this.

**Since then (26 December).** The pictures are read many at a time, and a plain grey picture shows the framing while the map is still being prepared. The same map
from an empty cache, a camera path of 248 frames in draft: 47 minutes, 20 of them before the first frame. Tests ran beside parts of it.

| Part | Seconds |
|---|---|
| Converting the map | 133 |
| Its geometry and light, players, weapons. **The grey picture is there after 4.5 minutes** | 126 |
| Surfaces: their light 186, 497 pictures 53, building them 331 | 570 (was 813) |
| From there until the importer is done | 209 |
| Copying, merging, saving, applying the look | 144 |
| Drawing 248 frames, and the video | 1,627 |

On the disk it took 11.4 GB at most: 9.6 in the cache, which stays for the next shot on that map, and 1.8 in the render's folder. `worker.json` asks for 15 before a
map's first import (`folder_gb`, `cache_gb` and 2 to spare), so the check in `files.room` fits. An earlier state of this change kept 3.2 GB of pictures twice.

**A known map's first preview (27 December).** Everything already in the cache, a follow shot of 121 frames, 5,467 meshes with 3.7 million faces, a preview of four
pictures: 517 seconds.

| Part | Seconds |
|---|---|
| The importer. The grey picture is there at 118 s | 259 |
| Of that: baked light | 59 |
| Of that: looking for the ground below 22 moving models in every frame | 65 |
| Of that: joining 16, light probes 22, which pictures are needed at what size 14 | 52 |
| Mending, copying, doubled surfaces, merging, saving twice, applying the look | about 80 |
| Drawing four pictures; the first took 157 | 164 |

Two of these were waits for nothing:

- **The ground below moving models.** The importer looked it up for every model in every frame, and built a list of all the map's boxes anew each time. Then the map's light
  probes replaced what it had found. Now the probes are read first and the ground is looked up only for a model that no probe volume reaches
  (`ready_models_for_light`, `tests/model_light_test.py`).
- **OptiX prepares its programs before the first picture.** The same finished scene took 187 s with an empty store and 31 s with a filled one. NVIDIA's driver keeps
  the store under LOCALAPPDATA, and a Sightline that is being tried out has that point at its own folder, so every copy waited again. The add-on now has a lasting
  store of its own, one for each Blender and driver version (`programs.py`), for its own Blender only. One map's scene takes 13 MB. A new driver still means
  one long wait.

### Two Blenders for a first render, and the memory it needs

Importing a map and drawing its first picture in one Blender promised it more than 15.3 GB (de_nuke, a follow shot, 1920x1080, OptiX) and left a PC with 32 GB
with 1 GB to promise. What Blender asks Windows for counts, not only what it uses: a program that asks for more than there is ends, and it need not be Blender.

| Drawing the same finished scene | Most memory asked for |
|---|---|
| In the Blender that imported the map, graphics card not prepared yet | over 15.3 GB (stopped) |
| In a new Blender, graphics card not prepared yet | 14.6 GB |
| In a new Blender, graphics card prepared | 11.8 to 12.5 GB |
| The import itself | 6.5 GB |

- About 5.4 GB of it is the graphics card's own memory. Windows promises that too.
- Where nothing is kept from one picture to the next (Good and Best), Windows takes a moment to get the card's memory back. "Two kills", eleven pictures in a row, took 11 GB
  while it drew and up to 13 GB between two pictures; twice it was briefly more than 15.
- About 3 GB is there only while OptiX prepares its programs.
- Blender keeps about 2.7 GB of an import after the finished scene is opened again: 4.4 GB, against 1.6 GB in a new one.

So the program stops the first Blender when the version is made and lets a second one draw it (`work.rs`, `stages`; `files.Again`). The render stays `working` with the
same `run` all along, the program holds the folder's lock, and a second Blender starts only when the first is gone.

**A whole first preview through the program (27 December, `tests/first_render_test.py`):** a shot new to the add-on, on a map whose files were in the cache and with the
card prepared: 429 seconds. The import and the look took 379 of them, the second Blender 6 to have the scene open, four pictures 44. An earlier one took 680.

**Before it starts, the add-on looks at free memory** (`files.enough`), both the free RAM and what Windows can still promise, and says what is needed, what is there and to close other
programs. Windows can make its paging file larger, so what it could still grow by counts too, as far as Microsoft describes it: up to three times the RAM, at most an
eighth of the drive, and no more than is free there (`files.page_growth`, each file on its own drive).
The numbers are in `worker.json`, `needs`; a preview whose OptiX programs aren't prepared yet is asked for 2 GB more. A run that draws nothing, such as packing a clip for other computers or making the video of pictures that are all there, isn't asked for
what drawing takes.

Still open: the same frame with its own surfaces a few minutes later, if the pictures of what the camera sees were read first, and what the importer does in the
three minutes after the last surface.

## Five player's views beside CS2's own pictures (26 December)

Two kills, a knife, a flashbang in hand, the bomb in hand and a view up to the player's death, all de_nuke, each laid frame by frame over the pictures CS2
recorded with it. Camera, hands, weapons and timing fit in all five. What didn't:

- **Blood was three times too large, too bright and too slow to go.** `blood.brightness`, `cloud_size` and `cloud_time` were 6, 1.6 and 1.5. With 2, 1 and 1,
  the size and time the game's files say, area and colour fit in the first tenth of a second and it thins out as fast. Red pixels of 420 x 330, 0, 3, 6, 12, 18 and 24 frames after
  a hit: CS2 5212, 9512, 6243, 2515, 2882, 1591; before 10027, 13565, 15118, 11090, 5982, 3799; now 4476, 4613, 5194, 1958, 845, 1427 (a player in front covers
  part of the second). A helmet hit 48 m away shows no red in CS2 at all.
- **White gloves.** With some gloves the recording holds a second, plain hand (`glove_cloth_collision.vmdl`) that keeps a sleeve's cloth off the hand. CS2
  never draws it. `fix_viewmodel2.unseen` leaves it out, like the weapons put away.
- **The first smoke of a recording stood there at full size at once.** The journal's first row is its first cloud's, so that cloud always passed for one
  that was there before. The recording's own `smokegrenade_detonate` now says when it went off, also for one that went off a moment before the first picture.
- **One frame of the player's own back at the end of a view up to a death.** At the last tick the demo has the player alive, CS2's camera has left the body
  already. `clock.hold` keeps the view before it for the last frames, four at most, and only where somebody dies as the camera leaps.

Still different: blood that was on the walls before the clip, a flashbang's white-out, how CS2's exposure follows a walk out of a dark room, and the sparks off a helmet.

## Lamps that light nothing (26 December, tried and left out)

A player's view asks every lamp of the map equally often, 173 on Nuke, and most of them are behind walls. A search for lamps that no wall-free line joins to anything in the picture left out 115 of them in about 7 s, and it was safe: with 1,024 samples a wall under a lamp was equally bright with and without them (60.8 and 61.2 of 255).

It gained little. Smudges on walls and ceilings got 10 to 20% weaker, and **the small white specks under lamps didn't get fewer**. An earlier frame with only the lamps within 12 m had almost none, but there lamps that do light the picture were missing as well. What makes the specks is still unknown. Not worth 270 lines and 8 s a render.

## Reading a scene before Blender opens it (25 December)

Opening a scene that names a file on another computer makes Windows sign in there, so `parcel.before_opening` reads a scene from somebody else for such names first. The whole scene has to be unpacked for that: 0.75 GB in 2.7 s and 1.64 GB in 5.6 s, a bit less than half of it the unpacking. One regular expression over the same bytes took 26 to 82 s; looking for the ways a name can begin with `bytes.find`, and trying the expression only there, made the difference. Real scenes and 8 GB of random bytes gave no false alarm. It catches the known ways to write such a name and can't be complete: a name put together from pieces, or one without a dot, isn't found. **The real guard is Sightline's question** before it goes on with a render folder that wasn't made on this PC.

**Blender works a scene out while it opens it (29 December, 5.3.1, in the background).** Opening alone ran a fluid domain in Replay mode, which wrote `config` and `data` files into its cache folder, wherever that was, and read the file an import node names, also when the name is joined from pieces. `parcel.check_opened` comes too late for both. So `before_opening` links all that the scene holds into the open scene first (`bpy.data.libraries.load(link=True)`): linked data is there to be looked at, and Blender doesn't work it out. A pipe under the node's file name saw no visit, and nothing was written. What that look depends on, each with a test in `guards_test.py`:

- **The same bytes as Blender.** A packed scene from Blender ends with a table of its parts, and Blender passes over a part the table calls empty. `files.unpacked` reads by the same table and refuses one that doesn't fit. Scenes the add-on packs have no table, and both read them from start to end.
- **No second thing of one name.** Linking goes by name. With two objects of one name Blender 5.3.1 linked one, or gave up altogether; opened, both are there. So the names are compared first, and the number of objects, shapes and scenes with the file's own list of blocks.
- **No other Blender file.** One that is linked leaves places kept for it (blocks of kind `ID`), and is refused: nobody has looked at it. Blender's own assets, as with Shade Auto Smooth, are packed into the scene: a library block without such places. Its path was replaced by a pipe's, and Blender never asked there.
- **Simulations that keep files** (Disk Cache, External) are refused, since the cache's name may lead out of the folder. For rigid bodies this is only read, not tested: Blender 5.3.1 itself crashes when a script turns Disk Cache on for them.
- **A Blender project** (`.blender_project/project.toml`) beside a scene or above it: Blender 5.3.1 asks for the colour settings file it names, in the background too (a pipe named there saw the visit; the file needs `schema_version = 1` as a number, or Blender drops it). `files.refuse_projects` runs before anything is opened: none in the render folder, and above it only one that names nothing.

On Mirage's scene (58 MB packed, 270,000 blocks) all of it takes 4.2 s instead of 1.2 s and no more memory than opening it. 130 scenes from the add-on's own tests were looked through, and none was refused.

Which of them Blender 5.3.1 follows when it opens a scene (a linked library, 26 December): `\\pc\share`, `\\pc\\share`, `\\?\UNC\pc\share` and `\\?\D:\…` yes; `//?/UNC/…`, `\\.\…` and `\??\…` no. All are refused.

## Paths Blender can't open (27 December)

Blender 5.3.1 opens no path of more than 259 characters, also where Windows allows longer ones: `blender.exe` doesn't say it can (`longPathAware`), so its
Python and its picture reader both answer "file not found". A Python of its own can open them, so a test outside Blender has to count.

The game's own names take 147 characters of that (`materials/…/train_window_old_factory_glass_01_broken_opaque_vmat_g_ttransmissivecolor_e6db66fc.vtex_c`),
and Sightline's folder for what an add-on keeps is about 100 long on an ordinary PC, longer for a copy in a deep folder. 0.3.1 laid textures under both and
stopped at the first import of a new copy. Since 0.3.2:

- What is kept has short names made from a sum of the long one, so nothing in the folder is longer than `short.KEPT`.
- What a converter writes under the game's names goes to `short.room`: beside its target where that fits, otherwise in Windows' temporary folder, in a folder with our
  mark that is held open while it is in use. What an ended run leaves there goes at the next import.
- `short.check` counts before anything is read and says what to do. `short.said` does the same for a path that got too long after all.
- A `\\?\` in front was no way out: Blender, Source2Viewer-CLI and FFmpeg each take it differently.

**Letters outside English.** The same runs showed that `MapDataTool.exe` quits when its output folder has a letter such as ë or ł. The import then went on
without the map's own light, and Nuke came out nearly black with only a line in the log. It starts inside the folder now and gets a plain file name, with the
same bytes as a result, and a version's card says so when that light is missing (`world.unlit`). Source2Viewer-CLI, `extras.exe` and `BlenderSmokeDemo.exe`
take such folders.
