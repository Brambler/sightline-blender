"""In Blender: blender --background --factory-startup --python recording_test.py
A CS2 recording as Sightline hands it over: whole or broken off, with its working copies in a folder of its own."""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "addon" / "pov"), str(HERE.parent / "addon" / "worker")]
import bpy
import clock
import private
from sightline_blender import pov, world
from sightline_blender.files import NoRecording

COLUMNS = "frame_index,demo_tick,demo_time,camera_x,camera_y,camera_z,pitch,yaw,roll,fov"


def recording(d, status, rows, scenes, tail="", ahead=6, first=100):
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"status": status, "framesWritten": rows + 1, "startTick": first, "width": 1920,
                                                 "height": 1080}), encoding="utf-8")
    line = "{0},{1},0,{0},20,64,10,{2},0,90\n".format
    (d / "frames.csv").write_text(COLUMNS + "\n" + "".join(line(i, first + ahead + i, -i) for i in range(rows)) + tail, encoding="utf-8")
    (d / "scene.jsonl").write_text('{"format":"x"}\n' + "".join(json.dumps({"frame": i, "tick": first + ahead + i}) + "\n"
                                                                for i in range(scenes)) + ('{"frame":' if tail else ""), encoding="utf-8")


with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    # Broken off at the death: half a line at the end of both files, and a scene line more than there are rows.
    recording(t / "died", "failed", 40, 41, tail="40,146,0,1")
    assert clock.settle(t / "died") == 40
    told = json.loads((t / "died" / "manifest.json").read_text(encoding="utf-8"))
    assert (told["status"], told["framesWritten"]) == ("completed", 40), told
    assert len((t / "died" / "scene.jsonl").read_text(encoding="utf-8").splitlines()) == 41 and len(clock.rows(t / "died")) == 40
    clock.whole(t / "died", 100, 139, 6)
    for first, last, ahead in ((100, 140, 6), (99, 120, 6), (100, 139, 7)):
        try:
            clock.whole(t / "died", first, last, ahead)
        except ValueError as e:
            assert "the recording lacks" in str(e)
        else:
            raise AssertionError((first, last, ahead))

    # The camera, worked out from the rows: what is straight ahead lands in the middle, what is up and right lands there.
    recording(t / "whole", "completed", 5, 5)
    c = clock.cameras(t / "whole")[3]
    assert c["tick"] == 109 and c["origin"] == (3, 20, 64)

    def seen(p):
        q = [sum(a * b for a, b in zip(c["view"][i * 4:i * 4 + 4], [*p, 1])) for i in range(3)]
        return c["projection"][0] * q[0] / -q[2], c["projection"][5] * q[1] / -q[2]

    yaw, pitch = math.radians(-3), math.radians(10)
    ahead = (math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), -math.sin(pitch))
    right = (math.sin(yaw), -math.cos(yaw), 0)
    at = [o + 100 * a for o, a in zip(c["origin"], ahead)]
    assert max(map(abs, seen(at))) < 1e-6, seen(at)
    edge = [p + 100 * 4 / 3 * r for p, r in zip(at, right)]       # 90 degrees across a 4:3 picture is 4/3 of the height
    assert abs(seen(edge)[0] - 1) < 1e-6 and abs(seen(edge)[1]) < 1e-6, seen(edge)
    assert seen([at[0], at[1], at[2] + 5])[1] > 0

    # Working copies: in `work` and nowhere else, emptied first, and everything as before afterwards.
    take = t / "whole"
    (take / "work").mkdir()
    (take / "work" / "old").write_text("x")
    before = os.environ.get("TEMP"), tempfile.gettempdir(), bpy.app.tempdir
    with pov.workroom(take) as work:
        assert work == take / "work" and not (work / "old").exists()
        assert Path(tempfile.gettempdir()) == work and os.environ["TEMP"] == str(work)
        assert work in Path(bpy.app.tempdir).parents, bpy.app.tempdir
    assert (os.environ.get("TEMP"), tempfile.gettempdir()) == before[:2]
    assert work not in Path(bpy.app.tempdir).parents, bpy.app.tempdir
    assert Path(bpy.app.tempdir).is_dir()

    # The working copy's manifest says nothing the importer doesn't read.
    m = take / "manifest.json"
    m.write_text(json.dumps({"tool": "t", "status": "completed", "demo": "C:/x/some-match.dem", "map": "de_x", "notes": "by Somebody 76561197960265728",
                             "streams": [{"name": "Somebody"}], "passes": {"by Somebody": ["Somebody", 1]}, "sceneData": ["Somebody"], "width": 1920}), encoding="utf-8")
    private.blank(take)
    assert json.loads(m.read_text(encoding="utf-8")) == {"tool": "t", "status": "completed", "demo": "demo.dem", "map": "de_x", "notes": "",
                                                         "streams": [], "passes": {}, "sceneData": [], "width": 1920}

    # No recording and no scene: Sightline has to know that it needs a new one.
    try:
        pov.import_shot(t, {"kind": "pov"}, {}, None, None, None)
    except NoRecording:
        pass
    else:
        raise AssertionError("made a scene from nothing")
# At a shot's end CS2's camera is behind a dead player a tick too early: the view before that stays. Anywhere else nothing changes.
def dying(d, at, leap=30.0, kind="player_death"):
    recording(d, "failed", 40, 40, ahead=0)
    R, L = clock.rows(d), [json.loads(x) for x in open(d / "scene.jsonl", encoding="utf-8")]
    for i, (r, l) in enumerate(zip(R, L[1:])):
        l.update(entities=[i], events=[{"kind": kind, "eventTick": 100 + i}] if i == at else [], assets=[])
        if i >= at:
            r["camera_x"] = float(r["camera_x"]) + leap
    clock.write(d, R)
    (d / "scene.jsonl").write_text("".join(json.dumps(x) + "\n" for x in L), encoding="utf-8")
    held = clock.hold(d, 130)
    return held, [float(r["camera_x"]) for r in clock.rows(d)], [json.loads(x) for x in open(d / "scene.jsonl", encoding="utf-8")][1:]


with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    held, x, L = dying(t / "a", 30)
    assert held == 1 and x[:30] == list(range(30)) and set(x[30:]) == {29}, (held, x)
    assert [l["entities"][0] for l in L] == [*range(30), *[29] * 10] and [l["tick"] for l in L] == list(range(100, 140))
    assert L[30]["events"][0]["kind"] == "player_death", "what happened stays"
    assert [int(r["demo_tick"]) for r in clock.rows(t / "a")] == list(range(100, 140))
    assert dying(t / "b", 27)[0] == 4 and [dying(t / n, *a)[0] for n, a in {
        "far from the end": (20,), "after it": (31,), "someone else": (30, 3.0), "no death": (30, 30.0, "player_hurt")}.items()] == [0] * 4
print("recording: all passed")
