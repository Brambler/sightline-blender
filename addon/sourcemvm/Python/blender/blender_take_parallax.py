"""Rebuild Source 2's three-layer glass (csgo_simple_3layer_parallax.vfx). Added by Sightline.

The glTF conversion shows only the inner layer of these materials, which on most windows is a picture of a lit frame, so
they came out as glowing white panels. The game draws a dirty surface over two layers that lie deeper and shift with the
view, and lets the surface's mask decide which one is seen. The formulas follow the reference port of the shader in Source
2 Viewer (ValveResourceFormat, csgo_simple_3layer_parallax.frag.slang).

Not rebuilt: the blur of the inner layers on rough glass (Blender has no mip level to ask for), the second layer's cubemap
(its colour is used alone) and light through the back of the glass.
"""

import bpy

from blender_take_images import set_alpha, set_space
from blender_take_layers import UV_MAPS, Graph, Params, layer_normal, srgb_to_linear, tint_chain

SHADER = "csgo_simple_3layer_parallax.vfx"
LAYERS = "mvm_parallax_layers"


def axis(graph, color):
    """The surface's tangent or bitangent: what the normal map node makes of a normal that lies along it."""
    node = graph.node('ShaderNodeNormalMap', uv_map=UV_MAPS[1])
    node.inputs['Color'].default_value = (*color, 1.0)
    return node.outputs['Normal']


def build(vmat, images, factor, attribute):
    p = Params(vmat)
    tree = bpy.data.node_groups.new("Source glass layers", 'ShaderNodeTree')
    for name, kind in (("Color", 'NodeSocketColor'), ("Emission", 'NodeSocketColor'), ("Metallic", 'NodeSocketFloat')):
        tree.interface.new_socket(name=name, in_out='OUTPUT', socket_type=kind)
    g = Graph(tree)
    uv = g.uv(1)
    color, color_alpha = g.texture(images["g_tColor"], uv, "Surface")
    mask = g.separate(g.texture(images["g_tLayer0Mask"], uv, "Surface mask")[0])[0]
    bend = layer_normal(g, g.texture(images["g_tNormal"], uv, "Surface normal")[0], 0, 1)

    # The view across the surface, over how squarely it is seen. Blender's V runs up where the game's runs down, and so
    # does its bitangent, so the game's signs hold.
    geometry = g.node('ShaderNodeNewGeometry')
    view = geometry.outputs['Incoming']
    facing = g.min(g.max(g.dot(view, geometry.outputs['Normal']), 0.0001), 1.0)
    slope = g.div(g.math('POWER', facing, 0.7), facing)
    across = g.vscale(g.combine(g.dot(view, axis(g, (1.0, 0.5, 0.5))), g.dot(view, axis(g, (0.5, 1.0, 0.5))), 0.0), slope)

    def deeper(n):
        moved = g.vadd(uv, g.vscale(across, p.f(f"g_flLayer{n}Offset", 0.0) / 1024.0))
        refraction = p.f(f"g_flLayer{n}RefractionAmount", 0.0)
        return g.texture(images[f"g_tLayer{n}Color"], g.vadd(moved, g.vscale(bend, refraction)) if refraction else moved,
                         f"Layer {n}")

    first, first_alpha = deeper(1)
    second, _ = deeper(2)
    albedo = g.vmix(g.vmix(second, first, first_alpha), color, mask)

    tint = tuple(factor)
    if attribute is not None:
        tint = g.vmul(tint, g.node('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name=attribute).outputs['Color'])
    if p.i("F_TINT_MASK") == 1:
        if "g_tTintMask" in images:
            amount = g.separate(g.texture(images["g_tTintMask"], uv, "Tint mask")[0])[0]
            tint = g.vmix((1.0, 1.0, 1.0), tint, amount)
        else:
            tint = (1.0, 1.0, 1.0)
    albedo = g.vmul(albedo, tint)

    def glow(n, layer):
        level = p.f(f"g_flLayer{n}EmissiveLevel", 0.0)
        shade = tuple(srgb_to_linear(c) * level for c in p.v(f"g_vLayer{n}EmissiveTint", (1.0, 1.0, 1.0)))
        return g.vmul(layer, shade) if level > 0 else (0.0, 0.0, 0.0)

    glow1, glow2 = glow(1, first), glow(2, second)
    fresnel = p.f("g_flLayer2EmissiveFresnel", 0.0)
    if fresnel and not g.constant(glow2):
        glow2 = g.vscale(glow2, g.math('POWER', facing, fresnel))
    lit = not g.constant(glow1, glow2)
    emission = g.vmul(g.vscale(g.vmix(glow2, glow1, first_alpha), g.sub(1.0, mask)), tint) if lit else (0.0, 0.0, 0.0)
    metal = g.mul(color_alpha, mask) if p.i("F_METALNESS_TEXTURE") == 1 else g.mul(mask, p.f("g_flMetalness", 0.0))

    out = g.node('NodeGroupOutput')
    for name, value in (("Color", albedo), ("Emission", emission), ("Metallic", metal)):
        g.set(out.inputs[name], value)
    tree["mvm_glows"] = lit
    return tree


def restore_parallax_glass(materials, load_texture):
    """Show every layer of three-layer glass. Returns the number of rebuilt materials."""
    groups, adjusted = {}, 0
    for material in materials:
        vmat = material.get("vmat")
        if not vmat or vmat.get("ShaderName") != SHADER or not material.node_tree or LAYERS in material:
            continue
        tree = material.node_tree
        shader = next((node for node in tree.nodes if node.type == 'BSDF_PRINCIPLED'), None)
        if shader is None:
            continue
        base = shader.inputs['Base Color']
        multiplies, factor, attribute = [], (1.0, 1.0, 1.0), None
        for texture in (node for node in tree.nodes if node.type == 'TEX_IMAGE' and node.outputs['Color'].is_linked):
            found, end, by, painted = tint_chain(texture.outputs['Color'])
            if any(link.to_socket == base for link in end.links):
                multiplies, factor, attribute = found, by, painted
                break
        key = (vmat.get("Name"), tuple(round(c, 4) for c in factor), attribute)
        if key not in groups:
            params, images = Params(vmat), {}
            for name in ("g_tColor", "g_tLayer0Mask", "g_tNormal", "g_tLayer1Color", "g_tLayer2Color", "g_tTintMask"):
                image = load_texture(params.t(name)) if params.t(name) else None
                if image is not None:
                    set_space(image, 'sRGB' if name.endswith("Color") else 'Non-Color')
                    set_alpha(image, 'CHANNEL_PACKED')
                    images[name] = image
            whole = all(name in images for name in ("g_tColor", "g_tLayer0Mask", "g_tNormal", "g_tLayer1Color", "g_tLayer2Color"))
            groups[key] = build(vmat, images, factor, attribute) if whole else None
        if groups[key] is None:
            continue
        node = tree.nodes.new('ShaderNodeGroup')
        node.node_tree = groups[key]
        node.label = "Source glass layers"
        node.location = (shader.location.x - 400, shader.location.y + 350)
        tree.links.new(node.outputs['Color'], base)
        for multiply in multiplies:
            tree.nodes.remove(multiply)
        tree.links.new(node.outputs['Metallic'], shader.inputs['Metallic'])
        if groups[key]["mvm_glows"]:
            color, strength = shader.inputs['Emission Color'], shader.inputs['Emission Strength']
            glow = node.outputs['Emission']
            if color.is_linked and strength.default_value > 0:
                # Baked light is already there: the glass's own light comes on top.
                glow = Graph(tree).vadd(color.links[0].from_socket, glow)
            else:
                strength.default_value = 1.0
            tree.links.new(glow, color)
        material[LAYERS] = True
        adjusted += 1
    return adjusted
