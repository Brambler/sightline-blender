"""Where OptiX's prepared programs are kept. Runs without Blender, on Windows."""
import os, sys, tempfile, time
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon" / "worker"))
from sightline_blender import programs as p

if os.name != "nt":
    print("PASSED (nothing to do here)")
    raise SystemExit
V = "32.0.16.2147"
os.environ.pop(p.SETTING, None)


def fresh(base, *a, **k):
    os.environ.pop(p.SETTING, None)
    return p.keep(*(a or ("5.3.1",)), data=k.pop("data", base), version=k.pop("version", V))


with tempfile.TemporaryDirectory(prefix="sightline-programs-") as t:
    base = Path(t) / "Café ü"
    base.mkdir()
    place = base / "Sightline" / p.NAME
    mine = fresh(base)
    assert mine == place / f"blender-5.3.1-driver-{V}" and os.environ[p.SETTING] == str(mine) and not list(mine.iterdir())
    assert fresh(base, "5.4.0 Alpha").name == f"blender-5.4.0-Alpha-driver-{V}"

    # Another driver's go at once, another Blender's after a month, and nothing that isn't OptiX's.
    def put(name, *files, age=0):
        (place / name).mkdir(exist_ok=True)
        for f in files:
            (place / name / f).write_bytes(b"x")
            os.utime(place / name / f, (time.time() - age,) * 2)
    put("blender-5.3.1-driver-31.0.1.1", "optix7cache.db", "optix7cache.db-journal")
    put("blender-5.3.0-driver-31.0.1.1", "optix7cache.db", age=40 * 86400)
    put("blender-5.2.0-driver-31.0.1.1", "optix7cache.db", age=5 * 86400)
    put("blender-5.3.1-driver-30.0.1.1", "optix7cache.db", "somebody's.txt")
    put("mine alone", "optix7cache.db", age=400 * 86400)
    put(mine.name, "optix7cache.db")
    fresh(base)
    left = {f.relative_to(place).as_posix() for f in place.rglob("*") if f.is_file()}
    assert left == {"blender-5.2.0-driver-31.0.1.1/optix7cache.db", "blender-5.3.1-driver-30.0.1.1/somebody's.txt",
                    "mine alone/optix7cache.db", f"{mine.name}/optix7cache.db"}, left
    assert not (place / "blender-5.3.1-driver-31.0.1.1").exists() and not (place / "blender-5.3.0-driver-31.0.1.1").exists()

    # Over the limit it starts anew; a file that is open stays, and that is no reason to stop.
    with mock.patch.object(p, "MOST", 0):
        with (mine / "optix7cache.db").open("rb"):
            assert fresh(base) == mine and (mine / "optix7cache.db").exists()
        assert fresh(base) == mine and not (mine / "optix7cache.db").exists()

    # While they aren't there yet, the first picture asks for more memory. Nobody knows about a folder of the user's own.
    assert p.to_prepare(True)
    (mine / "optix7cache.db").write_bytes(b"x"), (mine / "optix7cache.db-wal").write_bytes(bytes(p.FILLED))
    p.prepared(True)        # with blur of what moves there are other programs than without
    assert not p.to_prepare(True) and p.to_prepare(False)
    p.prepared(False)
    assert not p.to_prepare(True) and not p.to_prepare(False)
    with mock.patch.dict(os.environ, {p.SETTING: str(place / "mine alone")}):
        p.prepared(True)
        assert not p.to_prepare(True) and not (place / "mine alone" / "ready-blur").exists()
    del os.environ[p.SETTING]
    p.prepared(True)
    assert not p.to_prepare(True)

    # When the folder can't be used, or the user chose one, nothing is set.
    (Path(t) / "no").mkdir()
    (Path(t) / "no" / "Sightline").write_bytes(b"a file in the way")
    import _winapi
    (Path(t) / "link").mkdir()
    (Path(t) / "elsewhere").mkdir()
    _winapi.CreateJunction(str(Path(t) / "elsewhere"), str(Path(t) / "link" / "Sightline"))
    for wrong in ("no", "nowhere", "link"):
        assert fresh(base, data=Path(t) / wrong) is None and p.SETTING not in os.environ, wrong
    with mock.patch.object(Path, "write_bytes", side_effect=PermissionError):
        assert fresh(base) is None and p.SETTING not in os.environ
    with mock.patch.object(p, "driver", return_value=None):
        assert p.keep("5.3.1", data=base) is None and p.SETTING not in os.environ
    os.environ[p.SETTING] = "the user's"
    assert p.keep("5.3.1", data=base, version=V) is None and os.environ.pop(p.SETTING) == "the user's"

# The real answers of this computer, only read.
with mock.patch.dict(os.environ, {"LOCALAPPDATA": r"C:\nowhere"}):
    assert p.local_data().is_dir() and p.local_data() != Path(r"C:\nowhere")
assert p.driver() is None or p.OURS.fullmatch("blender-1-driver-" + p.driver())
print("PASSED")
