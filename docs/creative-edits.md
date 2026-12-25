# Creative edits: what we learned (24 December 2026)

Three finished edits of the same clip, a round on Nuke with two R8 kills, seen by the player who got them. 490 frames, 1080p60, 8.17 s. The gun, hands and players are CS2's own layers; the map is re-rendered in Blender.

| Edit | Idea | Page |
|---|---|---|
| Space | Nuke as a moon base; a star falls and lands on the first kill | <https://claude.ai/artifact/UTVBTQn4n7z8sdYUEjtwZw> |
| Toy bricks (**the owner's favourite of these two**) | Nuke in plastic bricks; the second shot bursts the front of mini | same page |
| Paper recoil (made by a second agent, Astra) | A moving woodblock print; the first kill floods the map with colour, the second tears a paper screen and origami cranes fly out | <https://claude.ai/artifact/QcH2ZhPbyihE7GFUrtG5Ws> |

The owner liked both toy bricks and Paper recoil. Scripts, the recording commands and how to run them are in [`edits/`](../edits/README.md). Accuracy, TrueView and the 3D gun are in [findings.md](findings.md).

## What made them work

- **Tie one big event to each kill, on the exact frame.** The shot connects at frames 191 and 373. Everything else (star, ink, wall) is timed backwards from those.
- **Change the world, keep the game.** The original gun, hands, player movement and sound keep it recognisable as CS2.
- **One idea per look.** Every material, the sky, the effects and the sound follow it.
- **Hold something back.** Paper recoil drains the colour before the first kill, so the ink wave has something to change.
- **The player who gets hit must stay visible.** This was the hardest part of the wall break (below).

## Recording

- One CS2 launch gives every layer. The commands are in [`edits/recording.cfg`](../edits/recording.cfg).
- **`cl_demo_predict 0`.** The camera then fits the demo at -2.00 ticks with a mean error of 0.003 units, so demo positions and events line up.
- **Record `playersOpen` when anything will be broken open.** It is a second players layer with the world and sky not drawn, so it includes players behind walls. Use it with `depthPlayers` to hide them again wherever Blender's scene is in front. It can't be made afterwards without another CS2 launch.
- **Leave the HUD out** unless the edit needs it. That also keeps player names out of the frames.
- **Voice chat is already off:** Sightline sets `snd_voipvolume 0` while it records, so the game sound can go straight into the edit.
- **Red screen edges in the particle layers are real:** CS2's damage effect, matched to the hits in the demo (about frames 150-162). Not a compositing fault.

## Restyling the map

- **Pick materials by name.** A short table of words (`crate`, `silo`, `concrete`...) to looks restyles the whole map: `RULE` in `toy.py`, `rules` in `fold.py`. Give anything unmatched a sensible default.
- **Use world position, not the map's UVs.** Bricks, studs and panel lines made from position line up across separate meshes.
- **Hide what fights the look:** trees, clouds, the skybox, steam cards, and the `blocker` brushes, which are invisible in the game but render as solid walls.
- **Crop the map to what the camera sees** (`crop2.py`), plus nearby pieces that cast shadows.
- **Players need shadows.** CS2's are in the `world` layer, which is replaced. Simple bodies at the demo's positions, invisible to the camera, cast new ones (`cast_players`).

## Compositing

Order: map, players (tested against depth), effects, gun, particles, then bloom, tone curve and camera shake.

- Work in linear light for realistic looks. Paper recoil works directly in display colours, like ink on paper.
- **Effects need depth too.** Sparks, puffs, petals and shockwaves are placed in 3D and tested against the frame's depth, so they pass behind crates.
- Blender frames are saved as colour plus depth in one small file (`zf.py`), so the look can change without rendering again.
- **Paper recoil gets its look after Blender,** not in it: flat colours from Blender, then ink outlines, wood grain, paper fibre and limited colour palettes for the gun and players (`print.py`).
- A push-in around each kill reads better on a phone, where players are tiny (`finish.py`).

## Breaking a wall

1. Cut the wall's faces out of the map (`bmesh`, faces inside a box, floor kept).
2. Rebuild it from 237 real bricks, with 150 loose pieces inside.
3. Simulate with Blender's rigid bodies, then save every pose as keyframes so all render runs match.

Problems and fixes:

- **Bricks dropped straight down.** The launch speed was lost when a brick changed from keyframed to simulated. Keep the keyframed movement going for 2-3 frames before the switch.
- **The burst hid the player it hit.** The first version covered them completely, and small contact sheets didn't show it. What fixed it:
  - work out where the line of sight crosses the wall (`corr.py`);
  - throw those bricks sideways and up, like an iris opening, not at the camera;
  - stop those bricks colliding with each other;
  - put an unseen, frictionless ridge along the line of sight so rubble slides off it;
  - thin the dust there.
- **Measure it.** `clear.py` works out how much of the player bricks leave uncovered. The final version is 64% at its lowest (frames 378-380), 83% at frame 382 and 92-100% after that. It counts bricks only, not dust, so look at the frames too.

## Speed and memory (RTX 4070 Ti)

| Edit | Samples | Blender, per frame | Whole Blender run |
|---|---|---|---|
| Space | 32 | 3.6 s | 1,791 s |
| Toy bricks | 32 | 3.3 s | 1,608 s |
| Paper recoil | 6 | 1.1 s | 551 s |

- **Flat, slightly glowing materials need very few samples.** That made Paper recoil about three times faster.
- **Compositing used the most memory, not Blender.** Each worker opens five layer videos, and FFmpeg decodes with many threads by default. With five workers, free memory fell to 1.9 GiB and `watch.py` stopped the render. Use `-threads 1` per decoder and three workers at most.
- **Or unpack the layers once** (`mattes.py`) and have workers read single frames. Paper recoil did this, and could then composite while Blender was still rendering (`press.py`).
- **Make every step resumable.** Write to a temporary name and rename, or check the PNG is complete (`IEND`) before skipping it. One half-written frame was caught this way.
- **Render the important frames first** (kills, reveals), check them, then do the rest.

## Sound

- Toy and space: the game sound plus made-up effects placed on the kill frames (`sound.py`).
- Paper recoil: only the game's own recording. It dips just before each kill, leaves the shot itself clean, then adds short echoes (`finish.py`).

## Checking

- **Look at full-size crops around each kill.** Thumbnails hid the biggest mistake.
- Check consecutive frames for jumps, and read every frame back from the finished video. `verify.py` does this for Paper recoil: frame count, sound, no frozen frames, and that the muzzle flash starts on frames 191 and 373.
- Check frames for names and HUD before publishing.

## Publishing with a save button

Ordinary download links don't work inside a Claude artifact. The page has to declare the `downloads` capability and call `save()`; see [`edits/publish/`](../edits/publish/).

- `save-button.html` is the button and its messages. The button stays hidden when saving isn't available.
- The normal `publish-artifact.ps1` can't declare capabilities. `downloads.patch` is the small change that lets it. It was only applied to copies: the installed script is unchanged.
- **Existing page:** declare, then publish. **New page:** publish, then declare. Read the declaration back both times.
- Both pages' declarations were confirmed. Saving hasn't been tested on a real phone.

## Not solved

- Flat layers can't be relit or restyled in 3D. The space and paper guns are only recoloured. The 3D gun in [findings.md](findings.md) is the way past that.
- Blood and bullet marks on walls are lost with the `world` layer.
- The scripts are written for this one clip: kill frames, wall position, map name and player number are in the code.

## A saved render folder, given to two models (24 December, evening)

The same brief to Astra 6.3 and Muse 1.3: this folder and nothing else, a look of your own, three rounds of previews. Both managed it and changed nothing they shouldn't.

| | Look | How | Time |
|---|---|---|---|
| Astra | Totality: a black sun in a red sky, cold blue buildings, copper light on the gun | its own sky and lights in `change.py` | 53 min, 39 of them waiting for the graphics card |
| Muse | Blood moon: the yard at night, lit by the fire | settings alone | 20 min |

What stopped them, and what changed because of it:

- **The folder's own tools lacked a file every look needs** (`stored_light.py`). Nothing new could be built from a folder alone. `folder.guide` copies it now, and a test loads it from the folder.
- **Far scenery and steam glowed at night.** The map's fog and steam shine by themselves, as bright as its own day. `look.daylight` works out how light the look is and dims both.
- **`tools.player(3)` found nobody in a player view**: a recording names its models by CS2's handles. `pov.number_players` gives them the shot's numbers, by where they walk.
- **Fire turned into white blobs** at a night's exposure: `effects.fire_strength`. **The gun went black**: `players.gun_light`. **A red moon had to be guessed at**: `light.sun_colour`, `light.sky_tint`.
- **Both read our code** to learn how to name single frames and whether a preview locks a version. The guide says both now.

## A look for other shots

`tools\run.cmd save-look 002 --name "Totality"` turns a version into a mood (`keep_look.py`):

- its settings, with whatever `change.py` did to the sun written back as settings;
- the sky, if it made its own, as a small `.blend` holding a world and nothing else. A sky with a picture of the map's, or one that follows an object of the shot, isn't saved;
- its picture finish as a camera style of the same name. The mood names it under `with`, so one pick sets both. A style made this way says for which mood (`made_for`): only that one is replaced, renamed or deleted along with it, and only while no other mood wears it. If another style already has the look's name, it is listed as "Red dawn (look)".

The name typed is what counts, not the file's: saving under the name of one of your looks replaces that look, wherever its file is, and any other name makes a new file (`my-red-dawn-2.json` if the first is taken). A damaged look is left out with a line in the log; it stops nothing else.

Lamps, objects and changed surfaces stay behind: they were made for one spot. The sun and sky keep their angle to the way the camera looks over the shot, not their compass direction, so an eclipse in view stays in view.
