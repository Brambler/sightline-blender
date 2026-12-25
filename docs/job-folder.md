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
| `format`, `version` | `"sightline-render-job"`, `1` |
| `blender` | The exact version the scene was made with, `"5.3.1"`. Refuse before taking any input if it isn't there |
| `engine` | `"cycles"` or `"eevee"` |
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
6. There is enough free memory.

## A finished frame

It is done when the picture and its record are both there and agree on size and sum, and the record's `recipe` is the job's `frames_id`. The record: `frame`, `recipe`, `size`, `sha256`, `brightness`, `spread`, `seconds`, `device`, `blender`. Asking for a frame that is done draws nothing.

Cycles writes its render time into the PNG, so the same frame never has the same sum twice. Sums say a frame arrived whole; compare renders by their pixels.

## Commands

```
run pack <render folder> <version> --job <new folder>
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python run.py -- job <job folder> [--frames 1-60]
run collect <render folder> <version> --job <job folder>
```

In one go, as Sightline does it: `run make <render folder> … --job <new folder>` makes a version and packs it without drawing, and `run render <render folder> <version> --job <job folder>` takes the pictures in, draws what is still missing and makes the video.

`job` ends with code 0 (done), 1 or 2 (failed; the reason is in `progress.json`), 3 (cancelled), 4 (out of memory).

The scene and textures hold Valve's files. They go only to machines of the person who rendered the shot. The scene and its pictures are deleted there when the frames are back. Textures may stay for up to 24 hours after their last use, at most 20 GB in all, so the next look starts sooner. *Free it now* deletes them at once, and closing the helper does too.
