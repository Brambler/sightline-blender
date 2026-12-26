"""A recording's false bones, read past a model's last one, never move the real ones.
Run: python tests/bones_test.py"""
import runpy
from pathlib import Path

F = runpy.run_path(str(Path(__file__).resolve().parents[1] / "addon/pov/fix_viewmodel2.py"))


def at(x):
    return [x, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0]


def rows(names, *bones, role="weapon"):
    return [{"assets": [{"id": 7, "bones": list(names)}] if i == 0 else [], "entities": [{"asset": 7, "role": role, "bones": list(b)}]} for i, b in enumerate(bones)]


def cleaned(o):
    F["real_bones"](o)
    return o[0]["assets"][0]["bones"], [e["bones"] for r in o for e in r["entities"]]


# the USP-S as version 1 of the recorder writes it: its gun bone again, at the map's origin
names, bones = cleaned(rows(("weapon", "slide", "weapon"), [at(5), at(6), at(0)], [at(7), at(8), at(0)]))
assert names == ["weapon", "slide"] and bones == [[at(5), at(6)], [at(7), at(8)]]
# a last name without a position, or with numbers that are none
for junk in ([], [float("nan")] * 8, [1.0, 2.0, 3.0, 0.0, 0.0, 0.0, 0.0, 1.0]):
    assert cleaned(rows(("weapon", "m_hulls"), [at(5), junk]))[0] == ["weapon"]
# a real bone that is missing for a moment stays on a gun lying about; in view the last one must always be there
assert cleaned(rows(("weapon", "slide"), [at(5), at(6)], [at(5), []]))[0] == ["weapon", "slide"]
assert cleaned(rows(("weapon", "m_hulls"), [at(5), at(6)], [at(5), []], role="viewWeapon"))[0] == ["weapon"]
# somebody without bones (a grenade) and a sound recording stay as they are
assert cleaned(rows(("weapon",), [at(5)], []))[1] == [[at(5)], []]
assert cleaned(rows(("weapon", "slide"), [at(5), at(6)]))[1] == [[at(5), at(6)]]
# CS2 doesn't show the weapons put away, nor the plain hand under some gloves; a charm on the gun and the gloves themselves stay
hand = "agents/models/shared/arms/glove_cloth_collision/glove_cloth_collision.vmdl"
assert all(F["unseen"]("viewAttachment", m) for m in (hand, "weapons/models/c4/weapon_c4.vmdl"))
assert not any(F["unseen"](r, m) for r, m in (("viewAttachment", "weapons/keychains/a/kc_a.vmdl"), ("viewAttachment", "agents/models/shared/arms/glove_sporty/glove_sporty.vmdl"), ("viewWeapon", "weapons/models/c4/weapon_c4.vmdl"), ("viewArms", hand)))
print("PASSED: false bones are left out, real ones stay")
