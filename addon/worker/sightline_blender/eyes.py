"""The players' eyes: iris, pupil and the wet shine, which CS2 draws in its shader and a model file doesn't hold.

A face's own picture shows a plain white eye. `csgo_character.vfx` with F_EYEBALLS lays another one over it, as if on a ball around
the bone eyeball_l or eyeball_r, wherever the face's eye mask is white. The formulas are those of Source2Viewer's
`csgo_character_eyes_ps.slang` and `_vs.slang` (MIT, commit 549c8410). Two things differ. The ball is reached from the eye's own
surface instead of from the camera: in CS2's agents the two are within 0.1 unit. And the eyes look where the model at rest looks,
straight ahead from the head. Faces without the setting (gas masks, helmets) are left alone, and glasses are meshes of their own.
"""

import math
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

PLACE = "eye place"
BALLS = ("eyeball_l", "eyeball_r")
SHINE = 0.1                         # the game's roughness of an eye
LUMA = (0.2125, 0.7154, 0.0721)


def loader(mvm, local, vpk):
    """Reads one of the game's pictures through the importer and its cache."""
    csgo = Path(local["game"])
    return lambda resource: mvm.load_source_texture(resource, vpk, Path(local["source2viewer"]).resolve(), Path(local["cache"]).resolve(),
                                                    csgo / "gameinfo.gi", "eyes")


def settings(material):
    """The eye settings of a face's material, or None for every other material."""
    source = material.get("vmat") if material else None
    if not source or source.get("ShaderName") != "csgo_character.vfx" or source.get("IntParams", {}).get("F_EYEBALLS") != 1:
        return None
    pictures, numbers = source.get("TextureParams", {}), source.get("FloatParams", {})
    ball, mask = pictures.get("g_tEyeAlbedo1"), pictures.get("g_tEyeMask1")
    if not isinstance(ball, str) or not isinstance(mask, str):
        return None

    def number(name, default):
        return float(numbers.get(f"g_flEye{name}1", default))
    return {"ball": ball, "mask": mask, "iris": number("IrisSize", 1), "pupil": number("PupilSize", 0.15), "hue": number("HueShift", 0),
            "saturation": number("Saturation", 1), "outward": (number("BallWalleyeL", 0), number("BallWalleyeR", 0))}


def looks(rest, outward):
    """Per eye its middle, and the directions right, up and ahead as its picture has them. `rest` is the model at rest, z up."""
    middles, up = [rest[b] for b in BALLS], Vector((0, 0, 1))
    aside = (middles[0] - middles[1]).normalized()
    made = []
    for middle, turn in zip(middles, (outward[0], -outward[1])):
        ahead = (rest["eye_target"] - middle if "eye_target" in rest else aside.cross(up)).normalized()
        ahead = Matrix.Rotation(math.radians(turn), 3, up) @ ahead
        right = up.cross(ahead).normalized()
        made.append((middle, right, ahead.cross(right), ahead))
    return made


def place(mesh, to_rest, eyes):
    """Writes on every vertex where it lies from the middle of its eye."""
    kept = mesh.attributes.get(PLACE) or mesh.attributes.new(PLACE, "FLOAT_VECTOR", "POINT")
    for v, out in zip(mesh.vertices, kept.data):
        at = to_rest @ v.co
        middle, *axes = min(eyes, key=lambda e: (at - e[0]).length_squared)
        # As a direction times its distance: near an eye it runs evenly over a face.
        out.vector = [(at - middle).dot(a) for a in axes]


class Sheet:
    """Short words for the nodes of one material."""

    def __init__(self, tree, x, y):
        self.tree, self.x, self.y, self.count = tree, x, y, 0

    def node(self, kind, **options):
        n = self.tree.nodes.new(kind)
        n.location = (self.x + self.count % 8 * 180, self.y - self.count // 8 * 220)
        self.count += 1
        for name, value in options.items():
            setattr(n, name, value)
        return n

    def put(self, value, socket):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def math(self, operation, *values):
        n = self.node("ShaderNodeMath", operation=operation)
        for value, socket in zip(values, n.inputs):
            self.put(value, socket)
        return n.outputs[0]

    def vector(self, operation, *values, scale=None):
        n = self.node("ShaderNodeVectorMath", operation=operation)
        for value, socket in zip(values, n.inputs):
            self.put(value, socket)
        if scale is not None:
            self.put(scale, n.inputs["Scale"])
        return n.outputs["Value" if operation in ("LENGTH", "DOT_PRODUCT") else "Vector"]

    def mix(self, share, a, b, kind="VECTOR"):
        n = self.node("ShaderNodeMix", data_type=kind)
        # Every kind has its own sockets, which don't say so until Blender has looked at the tree again.
        end = {"FLOAT": "Float", "VECTOR": "Vector", "RGBA": "Color"}[kind]
        sockets = {s.identifier: s for s in (*n.inputs, *n.outputs)}
        for value, name in ((share, "Factor_Float"), (a, "A_" + end), (b, "B_" + end)):
            self.put(value, sockets[name])
        return sockets["Result_" + end]

    def smooth(self, value, low, high):
        n = self.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        for v, name in ((value, "Value"), (low, "From Min"), (high, "From Max")):
            self.put(v, n.inputs[name])
        return n.outputs["Result"]


def draw(material, eye, ball, mask):
    """Lays the eye over the face. `ball` and `mask` are its two pictures."""
    tree = material.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    s = Sheet(tree, shader.location.x - 1600, shader.location.y + 1100)
    base = shader.inputs["Base Color"]
    on = s.node("ShaderNodeTexImage", image=mask, label="Where the eyes are")
    face = next((n for n in tree.nodes if n.type == "TEX_IMAGE" and n != on and n.inputs["Vector"].is_linked), None)
    if face:
        tree.links.new(face.inputs["Vector"].links[0].from_socket, on.inputs["Vector"])
    white = s.node("ShaderNodeSeparateColor")
    tree.links.new(on.outputs["Color"], white.inputs["Color"])

    at = s.vector("NORMALIZE", s.node("ShaderNodeAttribute", attribute_name=PLACE).outputs["Vector"])
    ahead = s.vector("DOT_PRODUCT", at, (0, 0, 1))
    flat = s.vector("MULTIPLY", at, (1, 1, 0))
    out = s.vector("LENGTH", flat)
    where = s.mix(out, s.vector("SCALE", flat, scale=2 - eye["iris"]), flat)
    picture = s.node("ShaderNodeTexImage", image=ball, extension="EXTEND", label="Eyeball")
    tree.links.new(s.vector("MULTIPLY_ADD", where, (0.5, 0.5, 0), (0.5, 0.5, 0)), picture.inputs["Vector"])
    colour, iris = picture.outputs["Color"], picture.outputs["Alpha"]
    if eye["hue"]:
        grey, c = (0.57735,) * 3, math.cos(eye["hue"])
        turned = s.vector("ADD", s.vector("SCALE", colour, scale=c),
                          s.vector("SCALE", s.vector("CROSS_PRODUCT", grey, colour), scale=math.sin(eye["hue"])))
        whole = s.math("MULTIPLY", s.vector("DOT_PRODUCT", grey, colour), 1 - c)
        turned = s.vector("ADD", turned, s.vector("SCALE", grey, scale=whole))
        colour = s.mix(iris, colour, s.vector("MAXIMUM", turned, (0, 0, 0)))
    if eye["saturation"] != 1:
        plain = s.vector("SCALE", (1, 1, 1), scale=s.vector("DOT_PRODUCT", colour, LUMA))
        colour = s.mix(s.math("MULTIPLY", iris, 1 - eye["saturation"]), colour, plain)
    facing = s.math("MAXIMUM", ahead, 0)
    shade = s.math("MULTIPLY", s.smooth(out, eye["pupil"], eye["pupil"] + 0.03), facing)
    colour = s.vector("SCALE", colour, scale=shade)
    share = s.math("MULTIPLY", white.outputs[0], s.smooth(facing, 0.1, 0.3))

    def over(socket, value, kind="FLOAT"):
        """Puts `value` over what the socket gets, and over the same thing wherever else it goes: a map's stored light has its own use of it."""
        if not socket.is_linked:
            old = tuple(socket.default_value) if kind == "RGBA" else socket.default_value
            tree.links.new(s.mix(share, old, value, kind), socket)
            return
        under = socket.links[0].from_socket
        goes = [k.to_socket for k in under.links]
        made = s.mix(share, under, value, kind)
        for to in goes:
            tree.links.new(made, to)
    over(base, colour, "RGBA")
    over(shader.inputs["Roughness"], SHINE)
    if shader.inputs["Sheen Weight"].is_linked:
        over(shader.inputs["Sheen Weight"], 0.0)
    material[PLACE] = True


def read_as(image, space):
    """The channels are separate, so alpha mustn't scale them. Setting what is already set would read the picture again."""
    if image.colorspace_settings.name != space:
        image.colorspace_settings.name = space
    if image.alpha_mode != "CHANNEL_PACKED":
        image.alpha_mode = "CHANNEL_PACKED"


def apply(objects, load):
    """Gives every player's face its eyes. `load(picture's name in the game)` returns an image or None. Returns the faces done."""
    done, meshes = 0, set()
    for o in objects:
        faces = [(m, settings(m)) for m in o.data.materials] if o.type == "MESH" else []
        faces = [(m, eye) for m, eye in faces if eye and m.node_tree and any(n.type == "BSDF_PRINCIPLED" for n in m.node_tree.nodes)]
        body = next((m.object for m in o.modifiers if m.type == "ARMATURE" and m.object), None) if faces else None
        rest = {b.name: b.head_local.copy() for b in body.data.bones if b.name in (*BALLS, "eye_target")} if body else {}
        if not all(b in rest for b in BALLS):
            continue
        for material, eye in faces:
            if PLACE not in material:
                ball, mask = load(eye["ball"]), load(eye["mask"])
                if ball is None or mask is None:
                    continue
                read_as(ball, "sRGB")
                read_as(mask, "Non-Color")
                draw(material, eye, ball, mask)
                done += 1
            if o.data not in meshes:
                place(o.data, body.matrix_world.inverted() @ o.matrix_world, looks(rest, eye["outward"]))
                meshes.add(o.data)
    return done
