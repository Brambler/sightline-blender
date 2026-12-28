# What is written over or deleted, and what is kept

Nothing a user made or changed in a render folder is ever written over or deleted. One helper sees to that, `files.Own`, and every place below that can hold something of theirs goes through it.

**How it knows.** `.made`, in the render folder, has a line with the sum and the name of every file the add-on wrote there. The line is added before the file gets its place, so a run that is cut off never leaves a file of the add-on's that the list doesn't know. A file is the add-on's own only if its sum stands there under its name. When that can't be known (no list, a broken one, a link), it counts as the user's. A list or a file that only can't be read right now, because a virus scanner or another program holds it, is waited for; then the run stops and says so, and nothing is moved. Leftovers that are nobody's work don't count: Python's `.pyc`, `Thumbs.db`, `desktop.ini`, `.DS_Store`, and what a run was cut off in (`.name-123.part.png`, `name.part`).

**When the PC goes off.** Every file is written through to the drive before it gets its name (`files.swap`, `files.flush`), and so is its line in `.made`. Without that, Windows can leave a file of the right name and length that holds only zeros. Only `progress.json` isn't, because it is written all the time. A `receipt.json` that is damaged all the same is made anew from the version's pictures at the next run (`Folder.mend`), and any other damaged note stops only its own version. A file that is only busy says nothing about what is in it, so a run then stops with `Busy` ("can't be read right now") and changes nothing.

**What happens then.** The file or folder is moved aside, to a free name beside it: `scene-kept-1.blend`, `base-kept-1`. If Windows doesn't let it be moved, the run stops and says what to close. The last message of the run names what was kept.

**The test.** `tests/random_series_test.py` plays runs of the add-on's real code in random order against a stand-in for Blender, with a user who changes, saves and deletes things, also between any two things a run does, power cuts at any write, rename or delete, and files that are held for a moment. After each step all the user's bytes have to be there, a folder nobody touched has no kept copies, and there has to be a way on. `tests/orders_test.py` plays the orders that once lost something, one by one.

## In a render folder

| Place | What could be lost | How it's known to be the add-on's | When it isn't, or can't be known |
|---|---|---|---|
| `base/`, made again (`world.replace`, `world.settle`) | a changed or added scene, picture or note | every file in it, `info.json` too, by `.made` | the whole folder becomes `base-kept-N`. That is also what happens to a base folder that was changed or lost a picture, as soon as a new version needs it and this PC can make it again. The verdict is in the name it has meanwhile (`.base-before`, `.base-before-to-keep`), so a cut-off run keeps it too |
| `versions/N/scene.blend`, made again (`Folder.scene`) | work done by hand in Blender | by `.made`, or by the sum in `scene.json` if that doesn't say `by_hand` | with `scene.json`: the run stops, says that the scene was changed by hand and where it is, and nothing is made. The file stays as it was saved, to the last byte. A copy goes on from there (`new --from N --copy-scene`). Without: `scene-kept-N.blend` Its sum is written down before anything else is done with it, and compared once more after it is opened and when it is packed (`parcel.still`): saved in Blender at that moment, it is the user's, and the run stops and says so |
| `versions/N/frames/*.png` (`render.render`, `parcel.collect`) | a picture touched up by hand | by `.made`, or by the sum in its record | `000011-kept-1.png` |
| `versions/N/frames/*.png` and its record, deleted by `parcel.collect` | the same | its sum and its record's were compared just before (`render.is_done`) | it isn't deleted |
| `versions/N/clip.mp4`, `sheet.png` | an edited clip or sheet | by `.made`; the clip also by the sum in `receipt.json` | `clip-kept-N.mp4`, `sheet-kept-N.png` |
| `versions/N/early.png`, the grey picture shown while a map is prepared, gone once the real ones are there | a picture of that name | by `.made` | `early-kept-N.png`, or where it is |
| `versions/N/preview/`, cleared for the next preview | pictures added or changed there | every file in it, by `.made` | `preview-kept-N`. Each file's size and time are looked at again just before it is deleted (`files.stamp`). |
| `versions/N`, removed after a run that made it and failed or was cancelled (`run.unmake`) | settings changed while the map was imported | made by this very run, only the files it starts with, and all of them as they were written, by `.made` | it stays where it is, and the message names it |
| What the scene's File Output nodes write (`render.Passes`) | a picture of the user's, or a finished frame's pass | by `.made` | `name-kept-N.png`. Blender writes into `.work-passes-*` and each file is put in its place from there, with the frame's number. A preview, and the tries for its time, mute these nodes in the open scene, which isn't saved. They always go into the version that is drawn: a node that points anywhere else in the render folder, or at `//preview`, `//frames` or `//records`, writes into `passes/<that folder's name>`, so a copy of a scene never replaces what the finished version's nodes wrote |
| `tools/worker`, `folder`, `pov`, and the files beside them | changed code | every file in them, by `.made` | `tools/worker-kept-N`. In a folder without `.made`: `tools-kept-1` as a whole, and its pictures are copied back because scenes read them, also by a later run if this one is cut off |
| `tools/presets` | a look changed or added there, or the last copy of one this PC's Sightline no longer has | by `.made`, file by file | never cleared: only the looks the add-on has are written, the others stay. A changed one becomes `tools/presets-mood-night-kept-N.json`, out of the way of the new one. So does a look of the user's (`my-…`) when this PC has another one of its name: the one there may have come with the folder |
| `tools/textures/*` | - | never replaced, only added to | - |
| `START_HERE.md` | notes in it | by `.made` | `START_HERE-kept-N.md` |
| `settings.json`, `change.py`, `sky.blend` of a version | - | written once, into `.work-version-*`, which gets its place once it is whole | - |
| `version.json` | - | read, one entry changed, written | broken: the run stops |

**A shot prepared again.** With `"anew": true` in a request (`run.py make --anew`) the shot is imported again although its scene is fine, for a new version. `base/` is then replaced as in the table. The versions that
are there don't change: each has a whole scene of its own, and the pictures it reads are carried over into the new `base/`. A player's view needs its recording for this; without one the run ends as it does
when a first import has none, and nothing is touched. `"anew": 1` in `addon.json` tells Sightline that the add-on knows the field.

## The add-on's own notes, by their names

These hold nothing a user would work on, and are written over whatever is in them: `progress.json`, `receipt.json`, `scene.json`, `records/*.json`, `log.txt` (cut at 64 MB, and this user's folders taken out), `cancel`, `.busy`, whatever ends in `.part`, `.part.png` or `.part.mp4`, `.scene-*.blend`, `.work-*`, `.imported`.

## Names read from a render folder

It may come from somebody else, so a name from `base/info.json`, a receipt, a look or the shot's files is only used if it is a plain one inside its folder (`files.plain_name`, `files.inside`): no drive, no other computer, no way up. Even asking whether a file on another computer is there tells it who is signed in.

## Outside a render folder

| Place | Whose it is |
|---|---|
| The cache (`run-*`, half-made exports, whatever is oldest; "Empty" in the add-on's window) | Sightline made the folder for the add-on: only where its `sightline-folder.json` is |
| `work` in a recording, `smoke-journal.json`, `extras.json` | Sightline made the recording for this one run |
| A job's folder (`run.py job`) | the sender made it, and it holds nothing of anybody's. Its pictures are replaced without a look |
| A look being saved (`keep_look.save`) | an empty folder Sightline gave; anything in it stops the run |
| Blender's temporary folder of this run | its name begins with `blender_`, and Blender made it for this run |

## Folders from before `.made`

Nobody can know what was changed in those, so the first run in one keeps `tools/` and `START_HERE.md` once, a preview once when the next is drawn, `sheet.png` once, and `base/` if it has to be made again. Pictures, clips and scenes are known by the sums in their records.
