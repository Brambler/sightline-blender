# Findings (23-24 December 2026)

## The proof

- **Match with CS2:** picture shift 0.33-0.40 px at six frames, against CS2's own depth layer. Median distance error 0.07-0.16 units (2-4 mm).
- **Layers:** the gun and player mattes are premultiplied. Stacked over CS2's own `world` layer they rebuild its normal frame at 35-47 dB.
  Order: background, players, view model, then `x * (particlesWhite - particlesBlack) + particlesBlack`, then the same with the HUD pair.
- **Axes:** `blender = (y, -x, z) * 0.0254`. Source FOV 90 is 106.26 degrees across at 16:9.
- **Missing over a new background:** player shadows, blood and bullet marks on walls (all in `world`), and dropped weapons (need `weaponsMatte`).
- **Flat layers can't** be relit, reskinned or hidden behind new Blender geometry.

## Why this demo's clock looked about 6 ticks out: TrueView

CS2's view of the spectated player fitted the demo best at -2.00 ticks in four older recordings, and at +4.4 ticks in this one.

- **-2 ticks is normal:** it matches CS2 drawing the world two ticks behind, to smooth movement.
- **The extra 6.4 ticks (0.1 s) is almost certainly TrueView** (`cl_demo_predict`), which re-runs prediction for the watched player so the view matches what they saw live. By default it is off when the demo and the game are different versions ([patch notes](https://allpatchnotes.com/g/counter-strike-2/counter-strike-2-update-8)). This demo is patch 14202, the same as the installed game. The older recordings are 14165 and 14200.
- **Not the file:** this demo has no missing ticks, and its server tick stays exactly 2205 ahead of the demo tick throughout.
- **Only the watched player moves ahead:** the enemies in the same frames fit best between -3.25 and -1.5 ticks, and clearly worse at +4.5. That fit is rough (43 frames, two overlapping players; the two halves disagree).
- **Aim:** average pitch error is 0.03-0.2 degrees in the older recordings and 2.0 here.
- **Not yet tried:** the same clip with `cl_demo_predict 0`, which should read -2. The size of the lead was measured on one clip and may differ per player.

So always take the camera from the recording, never from the demo alone.

## A 3D gun

- **HLAE's scripts aren't enough.** They can read an entity's attachment points, not its bones. That might place a rigid gun, but not fingers, reloads or the bolt.
- **[SourceMVM](https://github.com/Wockstajit/SourceMVM) already does it, on paper.** MIT, built on HLAE's code. Read at commit `75cbf8d`; **not run here**.
  - Its [scene capture](https://github.com/Wockstajit/SourceMVM/blob/75cbf8dd0c519b483f5dd1b5613e18252c687a5e/AfxHookSource2/Filmmaker/Render/RenderSceneCapture.cpp) writes `scene.jsonl`: every frame, every bone of the first-person arms and weapon, the players, their weapons, ragdolls and grenades, plus skins and the gun's own projection.
  - Its [Blender importer](https://github.com/Wockstajit/SourceMVM/blob/75cbf8dd0c519b483f5dd1b5613e18252c687a5e/Docs/features/blender-take.md) builds a scene from that with the map, CS2's baked lighting and the animated models.
  - It landed on 20 December. The latest release (0.4.3, 2 December) is older, so trying it means building from source or waiting for a release.
  - It replaces HLAE's DLL with its own, reads game memory directly, and can break with any CS2 update. `scene.jsonl` holds player names and SteamIDs.
- **Consequence:** real 3D players and guns would also fix the relighting, reskinning and "new walls don't cover enemies" limits. Try SourceMVM on the proof clip before writing an importer here.
