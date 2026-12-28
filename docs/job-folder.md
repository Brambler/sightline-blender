# The job folder

How a render leaves the PC it was made on. A job is a folder: what to draw, the scene and its textures, and room for the pictures. It carries data only: no command line, no script, no name of a person or a machine. `addon/worker/sightline_blender/parcel.py` writes, checks, renders and collects it; this page is for whoever builds the machine at the other end.

```
job.json                                   never changed; its SHA-256 is the job's id
inputs/base/textures/<sum>.png             what the scene reads
inputs/versions/001-golden-hour/scene.blend
frames/000001.png                          the pictures
records/000001.json                        one per picture, written after it
progress.json, log.txt                     while it runs (not part of the result)
cancel                                     create it, empty, to stop between frames
```

`inputs/` mirrors the render's own folder, so the scene finds its textures by the same relative paths, and several looks of one shot share them: a machine that keeps inputs by checksum gets each texture once.

## job.json

Every field is required and no other is allowed.

| Field | |
|---|---|
| `format`, `version` | `"sightline-render-job"`, `2`. Version 1 had no `way`, was never published and isn't read any more |
| `blender` | The exact version the scene was made with, `"5.3.1"`. Refuse before taking any input if it isn't there |
| `engine` | `"cycles"` or `"eevee"` |
| `way` | `"cuda"` or `"metal"`: the kind of card **every** picture is drawn with, for Eevee too. Refuse before taking any input if this computer can't |
| `scene` | The input to open |
| `frames_id` | 64 hex digits: which scene a frame is of. Every record carries it |
| `frames` | Frame numbers, in the order to draw them: kills, first, last and middle, then the rest |
| `fps`, `size` | Of the finished clip, `[width, height]` in pixels |
| `inputs` | `[{"path", "size", "sha256"}]`: every file in `inputs/` |

A path starts with `inputs/`, uses `/`, and each part is letters, digits, `.`, `_` and `-`, at most 100, not starting with `.` or `-`, not ending in `.`, and not a Windows device name. No two paths differ only by case.

## Before drawing

1. Every input is there with its size and sum. **A file that isn't listed, or a link, is refused.**
2. The scene is opened with scripts off (`--disable-autoexec`, `--factory-startup`).
3. Every file it reads is a listed input; the one that isn't is named.
4. File Output and Script nodes, cameras with code of their own and Freestyle scripts are refused. Files are found by walking everything the scenes use for properties that name one, so light profiles, mesh caches, libraries and file-importing nodes count too. A picture sequence brings only its own numbered pictures, and links are refused. The compositor stays on: the looks use it for contrast, bloom, lens, vignette and grain. The sequencer is off.
5. Size and engine are as `job.json` says. No graphics card, or a software one, is refused.
6. There is enough free memory, and Windows can still promise enough (`files.enough`; the numbers are in `worker.json`, `needs`).

## A finished frame

It is done when the picture and its record are both there and agree on size and sum, and the record's `recipe` is the job's `frames_id`. The record: `frame`, `recipe`, `size`, `sha256`, `brightness`, `spread`, `seconds`, `device`, `blender`. Asking for a frame that is done draws nothing.

Cycles writes its render time into the PNG, so the same frame never has the same sum twice. Sums say a frame arrived whole; compare renders by their pixels.

## Commands

```
run pack <render folder> <version> --job <new folder> [--way metal]
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python run.py -- job <job folder> [--frames 1-60]
run collect <render folder> <version> --job <job folder>
```

## Through Sightline

Sightline's `docs/addons.md`, "Sharing a render", says how a renderer hands a render over and takes it back; `worker/share.py` is our half; it lies outside `sightline_blender` because nothing in it changes a picture. The program's tasks `pack` and `collect` start

```
run make <render folder> … --into <empty folder> --way cuda          a new version, packed and not drawn
run pack <render folder> <version> --into <empty folder> --way cuda
run collect <render folder> <version> --pictures <folder>
```

`<empty folder>` gets `job\` as above and `packed.json`: `drawing`, a sum of all code in `sightline_blender` (`share.drawing`; the program that draws works it out alike, and `tests/drawing-sample` holds a folder both are tested with), `way`, and `missing`, the frames to draw. What is different from the commands above:

- The version goes by its number, `inputs/versions/001/`, and the scene as it is, byte for byte. Packed again it gives the same `job.json`.
- **Not every scene leaves the PC.** Refused with a sentence of its own: one worked on by hand; one that reads anything but `.png`, `.jpg`, `.exr` and `.hdr`, or a file of another version; one drawn larger than the shot; one that names a SteamID, the shot or a folder of this PC; and a player's view without `names_looked_for` in `base/info.json`, which the import writes after it searched the scene for every name in the recording.
- **One clip, one kind of card.** A version keeps the `way` of its first picture that counts, wherever it was drawn, and `frames_id` stands for it (`folder.pictures_id`). Asked for another one, `pack` refuses before it writes anything. One without such a picture takes the way it is asked for, also when it was packed before; late pictures of that earlier job don't fit any more. This PC adds nothing to a clip drawn with Metal: `finish` only makes the video. If nothing came back at all, drawing it here makes it this PC's. One sent out for CUDA waits until this PC can draw with CUDA again.
- `<folder>` holds `frames/` and `records/`, each record with `frame`, `sha256`, `frames_id`, `drawing`, `way` and `drawn_with`. One of another `way`, or without it, isn't taken. Everything else in one is ignored. A picture has to be one plain PNG of the job's size, and only its colours' notes are kept. What doesn't fit is counted and left.
- A version never holds pictures from elsewhere with two `drawn_with`. This PC's own stay.
- `collect` leaves the receipt at `partial`, also with every frame there. `finish` makes the clip.

## In one go, without it

`run make <render folder> … --job <new folder>` makes a version and packs it without drawing, and `run render <render folder> <version> --job <job folder>` takes the pictures in, draws what is still missing and makes the video.

`job` ends with code 0 (done), 1 or 2 (failed; the reason is in `progress.json`), 3 (cancelled), 4 (out of memory).

The scene and textures hold Valve's files. They go only to machines of the person who rendered the shot. The scene and its pictures are deleted there when the frames are back. Textures may stay for up to 24 hours after their last use, at most 20 GB in all, so the next look starts sooner. *Free it now* deletes them at once, and closing the helper does too.
