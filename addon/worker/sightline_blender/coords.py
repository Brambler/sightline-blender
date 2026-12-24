"""The only place in the add-on that converts coordinates.

Source: x forward, y left, z up, inches. Angles in degrees: pitch looks down, yaw turns left.
Blender: metres, z up. blender = (y, -x, z) * 0.0254, the same axes SourceMVM's importer uses.
Model files from Source2Viewer (glTF): metres, y up, source = (z, x, y) / 0.0254.
"""

import math

import numpy as np

UNIT = 0.0254
SOURCE_TO_BLENDER = np.array(((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))
GLTF_TO_SOURCE = np.array(((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)))


def to_blender(points):
    """Source position(s) to Blender metres."""
    return np.asarray(points, float) @ SOURCE_TO_BLENDER.T * UNIT


def to_source(points):
    """Blender position(s) to Source units."""
    return np.asarray(points, float) @ SOURCE_TO_BLENDER / UNIT


def lens_mm(fov, aspect, sensor=36.0):
    """CS2's fov is across a 4:3 picture; the height it gives is kept and the width follows."""
    tall = math.tan(math.radians(fov) / 2) * 0.75
    return sensor / (2 * tall * aspect)


def yaw_matrix(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array(((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)))
