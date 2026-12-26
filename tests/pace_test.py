"""python pace_test.py: the time left, from the first second on and better the next time."""
import json
import sys
import tempfile
from importlib import util
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = util.spec_from_file_location("pace", HERE.parent / "addon" / "worker" / "sightline_blender" / "pace.py")
pace = util.module_from_spec(spec)
spec.loader.exec_module(pace)

now = [0.0]
REAL = {"Working out": 6, "Loading de_x": 160, "Preparing map geometry and lighting": 200, "Loading model 1 of 7": 5, "Preparing surface lighting and materials": 260,
        "Reading 500 surface pictures": 130, "Building the surfaces": 300, "Preparing recorded effects and smoke": 240, "Finalizing project assets": 2,
        "Repairing the map's surfaces": 10, "Copying the textures": 30, "Merging materials": 45, "Saving the scene": 30, "Applying the look": 40,
        "Saving this version's scene": 25, "Rendering 4 frames": 60}
WHOLE = sum(REAL.values())


def run(p):
    """One run on a PC about half slower than the one the first guess comes from. [(seconds since the start, told to be left)]"""
    told = []
    for message, seconds in REAL.items():
        p.step(message)
        for _ in range(5):
            told.append((WHOLE - (now[0] - start), p.left()))
            now[0] += seconds / 5
    return told


with tempfile.TemporaryDirectory() as t:
    file = Path(t) / "pace.json"
    new = lambda had=False, frames=5: pace.Pace(file, "de_x", had, frames, pace.WORK * 0.25 / 3, pace.NAMES[0], lambda: now[0])
    start, p = now[0], new()
    first = run(p)
    assert 0.6 < first[0][1] / first[0][0] < 1.1, first[0]
    late = [told / real for real, told in first if 200 < real < 0.7 * WHOLE]
    assert 0.75 < min(late) and max(late) < 1.25, (min(late), max(late))        # corrected once the first steps ran
    p.keep(8.0)
    start = now[0]
    second = run(new())
    worst = max(abs(told - real) for real, told in second)
    assert worst < 60, worst
    # The same map converted before, and another map: from what this PC is like.
    other = pace.Pace(file, "de_y", False, 5, pace.WORK * 0.25 / 3, pace.NAMES[0], lambda: now[0])
    assert other.left() > 1.2 * pace.Pace(None, "de_y", False, 5, pace.WORK * 0.25 / 3, pace.NAMES[0], lambda: now[0]).left()
    assert new(had=True).left() < new().left()
    # A step that takes far too long never says nothing is left, and a broken file is no file.
    p = new()
    now[0] += 5000
    assert p.left() > 100
    for broken in ("", "[]", '{"frame": "x"}', '{"speed": null}', '{"frame": [1, 0]}', '{"speed": NaN}', '{"speed": 1e999}',
                   '{"speed": -2}', '{"frame": [1e308, 1]}', '{"de_x first": {"Loading": 1e200}}', '{"a": ' + "[" * 200000, '{"frame": [-9, 5]}', '{"de_x first": []}', '{"de_x first": {"Loading": -1e9}}', '{"de_x first": {"Loading": "x"}}'):
        file.write_text(broken, encoding="utf-8")
        assert new().left() > 100, broken
        new().keep()
    # The PC slept during a step: nothing of that is learned.
    file.unlink()
    p = new()
    p.step("Loading de_x")
    now[0] += 30000
    p.step("Preparing map geometry")
    now[0] += 130
    p.step("Preparing surface lighting")
    p.keep()
    assert new().left() < 1.2 * WHOLE and "Preparing map geometry" in file.read_text(encoding="utf-8")
print("pace: all passed")
