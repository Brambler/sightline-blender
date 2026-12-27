"""Spares Cycles the shadow work that a picture does not need. In a player's view that was more than half of a frame's time.

Solid walls. The importer hides a wall's back from the camera, as CS2 does, with a see-through shader that only the camera's own rays get to
see. Cycles only knows that there is a see-through shader. So every shadow ray stops at every wall between a surface and a lamp, works out the
wall's whole material, and then finds it solid after all. A map has some two hundred lamps, most of them behind walls. Blender has a switch for
it on each material. Off, a shadow ray simply ends at the wall.

Rays towards the sun. Every spot with baked light sends up to five rays towards the sun (sun_shadows.py), indoors as well, where the map's own
light says that no sun arrives: what the rays find is then multiplied by nothing. Cycles does not send a ray of no length and answers that
nothing was hit (kernel/svm/raycast.h, svm_raycast). So the first ray gets its length only where there is sunlight to take away, and each of
the others only where the one before it met a fence.
"""

import bpy

from .look import curves

SUNLIT, SUN_RAY, CASTS = "Sun past players and props", "Sun shadows", "casts_sun"      # what sun_shadows.py calls its nodes and its mark
HIDES_BACKS = "Source back faces"       # what the importer calls the node (blender_take_overlays.BACK_FACES)
# With one of these in it a material can let light through in other ways, so it is left alone.
LETS_THROUGH = {"ShaderNodeHoldout", "ShaderNodeBsdfGlass", "ShaderNodeBsdfRefraction", "ShaderNodeBsdfRayPortal", "ShaderNodeScript",
                "ShaderNodeVolumePrincipled", "ShaderNodeVolumeScatter", "ShaderNodeVolumeAbsorption", "ShaderNodeVolumeCoefficients",
                "ShaderNodeEeveeSpecular", "ShaderNodeBsdfHairPrincipled"}


def as_built(tree):
    """False if somebody muted a part of it: Cycles then joins the rest differently."""
    return not any(n.mute for n in tree.nodes) and not any(link.is_muted for link in tree.links)


def changing(tree):
    """The nodes with a value that changes with time, by name. `settle` runs once, so what it sees there holds for one picture only."""
    moves = tree.animation_data
    if not moves:
        return set()
    if moves.nla_tracks:
        return {n.name for n in tree.nodes}
    paths = [c.data_path for c in (*curves(tree), *moves.drivers)]
    return {n.name for n in tree.nodes if any(p.startswith(f'nodes["{bpy.utils.escape_identifier(n.name)}"]') for p in paths)}


def fed_by(socket, kind):
    """The node of this kind that a socket is linked to, or None."""
    node = socket.links[0].from_node if socket.is_linked else None
    return node if node and node.bl_idname == kind else None


def only_from_the_camera(mix, moving):
    """True if a mix node shows its first shader, the see-through one, to nothing but a camera ray that meets a back: 1 - back * camera ray."""
    take = fed_by(mix.inputs[0], "ShaderNodeMath")
    if not take or take.operation != "SUBTRACT" or take.inputs[0].is_linked or take.inputs[0].default_value != 1.0:
        return False
    both = fed_by(take.inputs[1], "ShaderNodeMath")
    if not both or both.operation != "MULTIPLY":
        return False
    names = {s.links[0].from_socket.name for s in both.inputs[:2] if s.is_linked}
    return not moving & {mix.name, take.name, both.name} and names == {"Backfacing", "Is Camera Ray"}


def solid(material):
    """True if the only see-through thing in a material is that its back is hidden from the camera."""
    todo, seen, hides = [material.node_tree], set(), False
    while todo:
        tree = todo.pop()
        if tree is None or tree in seen:
            continue
        seen.add(tree)
        if not as_built(tree):
            return False
        moving = changing(tree)
        for n in tree.nodes:
            if n.bl_idname in LETS_THROUGH:
                return False
            if n.bl_idname == "ShaderNodeGroup":
                todo.append(n.node_tree)
            elif n.bl_idname == "ShaderNodeBsdfTransparent":
                for link in n.outputs[0].links:
                    mix = link.to_node
                    if not (tree is material.node_tree and mix.bl_idname == "ShaderNodeMixShader" and mix.label == HIDES_BACKS
                            and link.to_socket == mix.inputs[1] and only_from_the_camera(mix, moving)):
                        return False
                    hides = True
            elif n.bl_idname == "ShaderNodeBsdfPrincipled":
                alpha, through = n.inputs["Alpha"], n.inputs["Transmission Weight"]
                if n.name in moving or alpha.is_linked or alpha.default_value < 1 or through.is_linked or through.default_value > 0:
                    return False
    return hides


def spare_sun_rays(tree):
    """Give the rays towards the sun a length only where their answer counts. Returns how many it did."""
    result = next((n for n in tree.nodes if n.label == SUNLIT), None)
    if result is None or not result.inputs[0].is_linked or not as_built(tree):
        return 0
    done = 0
    for ray in [n for n in tree.nodes if n.bl_idname == "ShaderNodeRaycast" and n.label == SUN_RAY]:
        length, start = ray.inputs["Length"], ray.inputs["Position"]
        if length.is_linked or not start.is_linked:
            continue
        before = [s.links[0].from_node for s in start.links[0].from_node.inputs if s.is_linked and s.links[0].from_node.bl_idname == ray.bl_idname]
        if before and CASTS not in before[0].outputs:
            continue
        # A face's mark is 1 if it is solid and 2 or more if a picture cuts it out. A ray that hit nothing, or was not sent, has 0.
        counts, limit = (before[0].outputs[CASTS], 1.5) if before else (result.inputs[0].links[0].from_socket, 0.0)
        asks, reach = tree.nodes.new("ShaderNodeMath"), tree.nodes.new("ShaderNodeMath")
        asks.operation, asks.inputs[1].default_value = "GREATER_THAN", limit
        reach.operation, reach.inputs[1].default_value = "MULTIPLY", length.default_value
        tree.links.new(counts, asks.inputs[0])
        tree.links.new(asks.outputs[0], reach.inputs[0])
        tree.links.new(reach.outputs[0], length)
        done += 1
    return done


def settle(scene):
    """Just before drawing, and never saved: so it also helps scenes made before, and a finished version stays as it is.

    Returns how many materials are solid to shadows now, and how many rays are spared where they can be."""
    if scene.render.engine != "CYCLES":
        return 0, 0
    found = [m for m in bpy.data.materials if m.node_tree and m.use_transparent_shadow and solid(m)]
    for m in found:
        m.use_transparent_shadow = False
    return len(found), sum(spare_sun_rays(t) for t in bpy.data.node_groups if t.bl_idname == "ShaderNodeTree")
