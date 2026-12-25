"""Stars as small round discs far away, for the dark night sky.

Stars painted on the sky turn into dashes when the camera turns while the shutter is open, as in a real camera. At this size the dashes read as
scratches. These discs hold still in the picture for as long as one frame's shutter is open, and stand still in the world from frame to frame.
"""

import math

import bpy
import numpy as np

NAME = "Stars"
FAR = 6000.0            # metres; behind everything in the map and its distant scenery
COUNT = 5200            # over the whole upper half
SMALLEST, LARGEST = 0.018, 0.047        # half their width in degrees: under half a pixel to one at 1920 wide
SEED = 11
LEAST = 0.7             # half a star's width in pixels, at least: a smaller one is hit by a few samples or by none, and flickers
LOWEST = 0.03           # height above the horizon


def places():
    """(direction, half width in degrees, colour with its brightness) of each star. The same sky every time."""
    chance = np.random.default_rng(SEED)
    up = chance.uniform(LOWEST, 1.0, COUNT)
    turn = chance.uniform(0, 2 * math.pi, COUNT)
    flat = np.sqrt(1 - up * up)
    way = np.stack([flat * np.cos(turn), flat * np.sin(turn), up], 1)
    # Few bright ones and many faint, as in the real sky.
    bright = np.minimum(0.06 * chance.uniform(0.0004, 1.0, COUNT) ** -0.62, 6.0)
    size = SMALLEST + (LARGEST - SMALLEST) * np.clip(np.log(bright / 0.06) / math.log(100), 0, 1)
    warm = chance.uniform(0, 1, COUNT)[:, None]
    colour = np.array([1.0, 0.80, 0.62]) * (1 - warm) + np.array([0.68, 0.82, 1.0]) * warm
    haze = np.clip((up - LOWEST) / 0.25, 0.0, 1.0)
    return way, size, colour * (bright * haze)[:, None]


def pixel(scene, width):
    """Degrees across one pixel in the middle of a picture this wide."""
    return math.degrees(2 * math.tan(scene.camera.data.angle_x / 2) / width)


def drawn(size, colour, pixel):
    """As big as it takes to be seen in every frame, and dimmer by as much: the same light in all."""
    big = np.maximum(size, LEAST * pixel)
    return big, colour * ((size / big) ** 2)[:, None]


def discs(strength, pixel=0.0):
    way, size, colour = places()
    size, colour = drawn(size, colour, pixel)
    side = np.cross(way, [0.0, 0.0, 1.0])
    side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-9)
    top = np.cross(side, way)
    corners = 8
    angles = np.arange(corners) * 2 * math.pi / corners
    reach = (FAR * np.tan(np.radians(size)))[:, None, None]
    points = way[:, None] * FAR + reach * (side[:, None] * np.cos(angles)[None, :, None] + top[:, None] * np.sin(angles)[None, :, None])
    mesh = bpy.data.meshes.new(NAME)
    mesh.from_pydata(points.reshape(-1, 3).tolist(), [], np.arange(COUNT * corners).reshape(COUNT, corners).tolist())
    tone = mesh.attributes.new("star", "FLOAT_COLOR", "FACE")
    tone.data.foreach_set("color", np.concatenate([colour, np.ones((COUNT, 1))], 1).astype(np.float32).ravel())
    m = bpy.data.materials.new(NAME)
    m.use_nodes = True
    m.cycles.emission_sampling = "NONE"
    tree = m.node_tree
    tree.nodes.clear()
    given, light, out = (tree.nodes.new(f"ShaderNode{t}") for t in ("Attribute", "Emission", "OutputMaterial"))
    given.attribute_name = "star"
    light.inputs["Strength"].default_value = strength
    tree.links.new(given.outputs["Color"], light.inputs["Color"])
    tree.links.new(light.outputs[0], out.inputs["Surface"])
    mesh.materials.append(m)
    return mesh


def camera_turns(camera, frames):
    """The camera's rotation at each frame, asked in a scene that holds nothing else, which takes no time."""
    alone = bpy.data.scenes.new("Camera alone")
    try:
        o = camera
        while o:
            alone.collection.objects.link(o)
            o = o.parent
        turns = []
        for f in range(1, frames + 1):
            alone.frame_set(f)
            turns.append(camera.evaluated_get(alone.view_layers[0].depsgraph).matrix_world.to_quaternion())
        return turns
    finally:
        bpy.data.scenes.remove(alone)


def add(scene, frames, strength, into, width=1920):
    stars = bpy.data.objects.new(NAME, discs(strength, pixel(scene, width)))
    into.objects.link(stars)
    for ray in ("diffuse", "shadow", "volume_scatter"):
        setattr(stars, f"visible_{ray}", False)
    stars.parent = scene.camera
    stars.rotation_mode = "QUATERNION"
    # They follow the camera, less the way it looks in the middle of the frame. A key holds from half a frame before to half a frame after.
    for f, turn in enumerate(camera_turns(scene.camera, frames), 1):
        stars.rotation_quaternion = turn.inverted()
        stars.keyframe_insert("rotation_quaternion", frame=f - 0.5)
    for layer in stars.animation_data.action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for curve in bag.fcurves:
                    for key in curve.keyframe_points:
                        key.interpolation = "CONSTANT"
    scene.camera.data.clip_end = max(scene.camera.data.clip_end, FAR * 1.2)
    return stars
