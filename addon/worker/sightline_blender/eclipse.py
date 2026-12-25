"""The Eclipse sky: a black sun with a bright rim and streamers, in banks of red dust.

It stands where the sun of the look stands, and the dust turns with it, so it looks the same whichever way a shot faces. What it
shows and what it lights are apart: the light it gives is one plain colour, and what shines in it mirrors a little of the sky.
"""

import math

import bpy
from mathutils import Matrix

from .lifelike import G

DISC = 0.078            # half its width, in radians
DUST_FROM = math.radians(9.5)       # the dust was painted for a sun standing this way


def sky(tree, back, toward, light):
    """Fills the world's node `tree` ending in `back`. `toward`: the way to the sun; `light`: the colour and strength it gives."""
    g = G(tree)
    turn = DUST_FROM - math.atan2(toward.y, toward.x)
    axis = tuple(Matrix.Rotation(turn, 3, "Z") @ toward)
    turned = g.n("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
    g.put(turned.inputs["Vector"], g.n("ShaderNodeTexCoord").outputs["Generated"])
    turned.inputs["Angle"].default_value = turn
    way = turned.outputs[0]

    # Banks of dust: pale at the horizon, then red, nearly black overhead.
    dust = g.noise(g.v("MULTIPLY", way, (1, 1, 6)), 3.0, 6, 0.56, 0.32)
    level = g.m("ADD", g.sep(way)[2], g.m("MULTIPLY_ADD", dust, 0.16, -0.08))
    seen = g.mix(g.ramp(level, 0.02, 0.40), (3.7, 1.06, 0.31), (1.18, 0.042, 0.022))
    seen = g.mix(g.ramp(level, 0.27, 0.71), seen, (0.065, 0.004, 0.032))
    seen = g.v("SCALE", seen, g.ramp(dust, 0.26, 0.70, 0.66, 1.14))

    # Around the disc a wide glow, streamers of uneven length and a thin bright rim.
    aside = g.v("SUBTRACT", way, axis)
    far = g.v("LENGTH", aside)
    uneven = g.noise(g.v("ADD", g.v("NORMALIZE", aside), g.v("SCALE", aside, 1.7)), 7, 5, 0.59, 0.18)
    glow = g.m("POWER", g.ramp(far, 0.34, DISC), 3.5)
    streamers = g.m("POWER", g.ramp(far, g.m("MULTIPLY_ADD", uneven, 0.175, 0.062), DISC), 2.0)
    rim = g.ramp(far, 0.088, 0.082)
    for colour, share in (((1.8, 0.19, 0.022), glow), ((3.8, 0.86, 0.15), streamers), ((13.0, 7.5, 2.7), rim)):
        seen = g.v("ADD", seen, g.v("SCALE", colour, share))
    seen = g.mix(g.ramp(far, DISC, 0.0795), (0.0022, 0.0013, 0.005), seen)

    ray = g.n("ShaderNodeLightPath").outputs
    given = g.mix(ray["Is Glossy Ray"], light, g.mix(0.26, light, seen))
    g.put(back.inputs["Color"], g.mix(ray["Is Camera Ray"], given, seen))
    back.inputs["Strength"].default_value = 1.0
