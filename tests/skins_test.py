"""Plain Python: python tests/skins_test.py

A skin is painted in small pieces, several side by side: the picture is the same as in whole strips, and memory that is short means fewer at once."""
import sys
import threading
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ADDON = HERE.parent / "addon"
for part in ("worker", "sourcemvm/Python/blender"):
    sys.path.insert(0, str(ADDON / part))
sys.dont_write_bytecode = True
for name in ("bpy", "mathutils", "bmesh"):
    sys.modules.setdefault(name, mock.MagicMock())
import numpy as np  # noqa: E402
import blender_take_skins as skins  # noqa: E402

VERTEX = """layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec2 where_;
void main()
{
where_ = vTexCoord;
}"""
PIXEL = """uniform texture2D g_tPattern;
uniform sampler g_sPoint;
uniform sampler g_sAniso;
layout(location = 0) in vec2 where_;
layout(location = 0) out vec4 colour;
void main()
{
vec4 a = texture(sampler2D(g_tPattern, g_sAniso), where_ * 3.0);
vec4 b = texture(sampler2D(g_tPattern, g_sPoint), where_ * 7.0);
if (a.x > 0.5)
{
a.x = b.y * where_.x;
}
else
{
a.y = b.z * where_.y;
}
colour = vec4(a.xyz + abs(dFdy(a.xyz)), where_.y);
}"""


def by_the_book(pixels, at, modes):
    """What `sample` has to give to the last bit, written the plain way."""
    h, w = pixels.shape[:2]
    x, y = at[:, 0] * w - 0.5, at[:, 1] * h - 0.5
    fx, fy = ((v - np.floor(v)).astype(np.float32)[:, None] for v in (x, y))

    def texel(i, j):
        def put(v, n, mode):
            v = np.floor(v).astype(int)
            return v % n if mode == "wrap" else np.where(v % (2 * n) < n, v % (2 * n), 2 * n - 1 - v % (2 * n)) if mode == "mirror" else np.clip(v, 0, n - 1)
        return pixels[put(y + j, h, modes[1]), put(x + i, w, modes[0])]
    top, bottom = (texel(0, j) * (1 - fx) + texel(1, j) * fx for j in (0, 1))
    return top * (1 - fy) + bottom * fy


dice = np.random.default_rng(5)
for shape in ((64, 128, 4), (30, 70, 4), (1, 1, 4), (16, 9, 3), (8, 8, 1)):
    for modes in (("wrap", "wrap"), ("mirror", "clamp"), ("clamp", "mirror")):
        for n in (0, 1, 40_000):
            pixels, at = dice.random(shape, dtype=np.float32), dice.random((n, 2)) * 9 - 4
            got, want = skins.sample(skins.Texture(pixels, modes), at), by_the_book(pixels, at, modes)
            assert got.dtype == want.dtype == np.float32 and got.shape == want.shape and got.tobytes() == want.tobytes(), (shape, modes, n)


class Plain:
    """Parameters without defaults, formulas or colour spaces."""
    default = expression = declaration = lambda self, *_: None
    reads_srgb = lambda self, *_: False


def paint(at_once, rows=32, load=None, size=512):
    pattern = np.random.default_rng(3).random((64, 64, 4), dtype=np.float32)
    with mock.patch.object(skins, "PIECE_TEXELS", rows * size), mock.patch.object(skins, "pieces_at_once", at_once if callable(at_once) else lambda *_: at_once):
        return skins.evaluate_shader(VERTEX, PIXEL, {"g_tPattern": "a.vtex"}, Plain(), load or (lambda _: pattern), size, 32)


one = paint(1)
assert len(np.unique(one)) > 100 and one.shape == (512, 512, 4)
for many in (2, 8, 16):
    assert (paint(many) == one).all(), many
assert (paint(skins.pieces_at_once) == one).all()
# A strip's last row looks at the change above it, every other one at the row below: a piece's edge must not show.
for rows in (1, 2, 3, 7, 16, 31, 500):
    assert (paint(3, rows) == one).all(), rows
assert (paint(1, 1, size=33) == paint(1, 32, size=33)).all()    # a strip of one row

# A change of a change looks two rows down.
with mock.patch.dict(globals(), PIXEL=PIXEL.replace("abs(dFdy(a.xyz))", "abs(dFdy(dFdy(a.xyz)))")):
    twice = paint(1, 500)
    assert (twice != one).any()
    for rows in (1, 2, 3, 7, 31):
        assert (paint(3, rows) == twice).all(), rows

# One strip that can't be painted stops the whole skin, with its own reason.
real, tried = skins.Program.run, []


def fails(self, *given):
    tried.append(threading.get_ident())
    if len(tried) == 9:
        raise skins.Unsupported("this one")
    return real(self, *given)


with mock.patch.object(skins.Program, "run", fails):
    try:
        paint(4)
    except skins.Unsupported as reason:
        assert str(reason) == "this one"
    else:
        raise AssertionError("it was painted all the same")

GB, texels = 1024 ** 3, 1024 * 34
with mock.patch("os.cpu_count", lambda: 16):
    for free, most, want in ((None, 16, 1), (0, 16, 1), (4 * GB, 16, 1), (6 * GB, 16, None), (64 * GB, 16, skins.PIECES), (64 * GB, 3, 3)):
        with mock.patch("sightline_blender.files.free_memory", lambda: free):
            got = skins.pieces_at_once(texels, most)
            assert got == want if want else 1 <= got <= 2 * GB // (texels * skins.TEXEL_BYTES), (free, most, got)
with mock.patch("os.cpu_count", lambda: 2), mock.patch("sightline_blender.files.free_memory", lambda: 64 * GB):
    assert skins.pieces_at_once(texels, 16) == 1
print("skins: passed")
